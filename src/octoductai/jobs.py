"""The jobs, the same for every way in: find the model, see to the cost and the cards, and run it."""

import json
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import dataclass
from decimal import Decimal
from threading import Event

from octoductai import costs, gpu
from octoductai.asking.waiting import as_it_comes, ask_one
from octoductai.contract.answers import End, Model, Price
from octoductai.contract.caller import Caller
from octoductai.contract.decisions import Question, Verdict
from octoductai.contract.endpoint import Endpoint, addresses_name
from octoductai.contract.errors import CutError, EngineError, told_by
from octoductai.contract.provider import (
    DECISIONS,
    FROM_PICTURE,
    IMAGES,
    READS_PICTURES,
    TEXT,
    Helper,
    ImagePrompt,
    Work,
)
from octoductai.providers import PROVIDERS, provider_of
from octoductai.settings import DEFAULTS, Settings, SettingsError
from octoductai.texts import text

# Unsloth Desktop looks through the disk for its first list of models, which took it more than 10 s.
MODELS_SECONDS = 30
# Between two looks at whether an engine is done.
LOOK_SECONDS = 0.5
CANCEL_SECONDS = 45


class WrongCommandError(Exception):
    """The job or the question cannot be done as it was asked for; the message says what is wrong."""


@dataclass(frozen=True)
class Place:
    """The model of a job, by the name the caller gave, and the endpoint where it runs."""

    endpoint: Endpoint
    model: str
    engines: tuple[Endpoint, ...] = ()
    """Every endpoint of the settings: those on this computer share its graphics cards."""


@dataclass(frozen=True)
class Prompt:
    """What a chat sends: the text, instructions for the model, and pictures as `data:` addresses."""

    text: str
    system: str = ""
    images: Sequence[str] = ()

    def messages(self) -> list[dict[str, object]]:
        pictures = [{"type": "image_url", "image_url": {"url": image}} for image in self.images]
        content = [{"type": "text", "text": self.text}, *pictures] if pictures else self.text
        sent: list[dict[str, object]] = [{"role": "user", "content": content}]
        return [{"role": "system", "content": self.system}, *sent] if self.system else sent


@dataclass(frozen=True)
class Decisions:
    """What a decision model answered, and what that cost in dollars: None, since no service tells it."""

    verdicts: list[Verdict]
    cost: Decimal | None = None


@dataclass(frozen=True)
class Images:
    """The files of an image, the seed it came from, and its cost: None, since this computer takes none."""

    files: list[bytes]
    seed: int | None
    cost: Decimal | None = None


def with_models() -> dict[str, Callable[[Endpoint], list[Model]]]:
    """The providers that have models for the jobs, and how each lists them."""
    return {name: provider.models for name, provider in PROVIDERS.items() if provider.models}


def with_helpers() -> list[Helper]:
    """The separate programs that the providers need."""
    return [provider.helper for provider in PROVIDERS.values() if provider.helper]


def one_endpoint(settings: Settings, provider: str, number: int) -> Endpoint:
    """The provider's endpoint of this number."""
    endpoints = settings.of(provider)
    if not endpoints:
        raise SettingsError(text("settings.no_address", name=addresses_name(provider)))
    count = len(endpoints)
    if not 1 <= number <= count:
        raise WrongCommandError(text("command.no_endpoint", number=number, provider=provider, count=count))
    return endpoints[number - 1]


def place(settings: Settings, named: str | None, number: int | None, service: str) -> Place:
    """Where the job runs: on the model the user named, else on the default one of this computer."""
    setting, default = DEFAULTS[service], settings.models[service]
    if not named and not default:
        raise SettingsError(text("settings.no_model", name=setting))
    provider, _, model = (named or default).partition(":")
    if provider not in with_models() or not model.strip():
        name, providers = "--model" if named else setting, ", ".join(with_models())
        problem = text("command.bad_model", name=name, providers=providers)
        raise WrongCommandError(problem) if named else SettingsError(problem)
    endpoint = one_endpoint(settings, provider, 1 if number is None else number)
    if not (named or endpoint.local):
        raise SettingsError(text("settings.model_elsewhere", name=setting))
    return Place(endpoint, model, settings.endpoints)


@contextmanager
def errors_of(endpoint: Endpoint) -> Iterator[None]:
    """Name the engine in what went wrong with it."""
    try:
        yield
    except EngineError as error:
        raise told_by(endpoint, error) from None


def listed(endpoint: Endpoint, name: str, service: str) -> Model | None:
    """The model of just this name in the provider's own list."""
    models = with_models()[endpoint.provider](endpoint)
    return next((model for model in models if model.name == name and service in model.can), None)


def find(where: Place, service: str, caller: Caller) -> Model:
    """The model as its engine names it. One that is not there is refused, since asking might download it."""
    endpoint = where.endpoint
    if not endpoint.local:
        caller.tell(text("job.leaves", host=endpoint.host))
    look_up = provider_of(endpoint).find or listed
    model = ask_one(endpoint, lambda one: look_up(one, where.model, service), caller.stop, MODELS_SECONDS)
    if model:
        return model
    raise EngineError(text("job.no_model", model=where.model, service=service, provider=endpoint.provider))


@contextmanager
def ready(where: Place, model: str, service: str, caller: Caller) -> Iterator[None]:
    """The endpoint with the model loaded; on this computer, with the graphics cards to itself."""
    endpoint = where.endpoint
    check = provider_of(endpoint).check_loaded
    with gpu.lock(caller) if endpoint.local else nullcontext():
        if endpoint.local:
            gpu.prepare(endpoint, model, where.engines, service, caller)
        if check:
            ask_one(endpoint, lambda one: check(one, model, service), caller.stop, MODELS_SECONDS)
        yield


def chat(
    where: Place,
    prompt: Prompt,
    limit: costs.Limit,
    show: Callable[[str], None],
    caller: Caller,
) -> End:
    """Have the model answer the prompt, and show each piece of the answer as it arrives."""
    endpoint = where.endpoint
    with errors_of(endpoint):
        model = find(where, TEXT, caller)
        if prompt.images and READS_PICTURES not in model.can:
            raise EngineError(text("job.no_images", model=model.name))
        messages = prompt.messages()
        sent = json.dumps(messages, ensure_ascii=False).encode()
        tokens = costs.allow(model.price, sent, limit, caller, bounded=not prompt.images)
        options: dict[str, object] = {"max_tokens": tokens} if tokens else {}
        provider = provider_of(endpoint)
        if model.price:
            options |= provider.limits(model.price)
        with ready(where, model.name, TEXT, caller):
            answer = provider.chat(endpoint, model.name, messages, options, caller.stop)
            return pass_on(model.price, answer, endpoint, show, caller)


def pass_on(
    price: Price | None,
    answer: Iterator[str | End],
    endpoint: Endpoint,
    show: Callable[[str], None],
    caller: Caller,
) -> End:
    """Show the answer and tell its cost. One that broke off may cost too, unlike one that never began."""
    billed, shown, cost = True, False, None
    try:
        for piece in as_it_comes(endpoint, answer, caller.stop):
            if isinstance(piece, End):
                cost = piece.cost
                if shown or piece.limited:
                    return piece
                raise CutError(text("job.empty"))
            show(piece)
            shown = True
    except EngineError as error:
        billed = isinstance(error, CutError)
        raise
    finally:
        if billed:
            costs.report(price, cost, caller)
    raise CutError(text("job.cut"))


def decide(
    where: Place,
    about: str,
    questions: Sequence[Question],
    limit: costs.Limit,
    caller: Caller,
) -> Decisions:
    """Have the decision model answer the questions about a text."""
    endpoint = where.endpoint
    with errors_of(endpoint):
        model = find(where, DECISIONS, caller)
        costs.allow(model.price, about.encode(), limit, caller, bounded=True)
        with ready(where, model.name, DECISIONS, caller):
            ask = provider_of(endpoint).decide
            verdicts = ask_one(
                endpoint, lambda one: ask(one, model.name, about, questions, caller.stop), caller.stop
            )
        costs.report(model.price, None, caller)
        return Decisions(verdicts)


def image(where: Place, prompt: ImagePrompt, caller: Caller) -> Images:
    """Have the model make an image."""
    endpoint = where.endpoint
    with errors_of(endpoint):
        model = find(where, IMAGES, caller)
        if (FROM_PICTURE in model.can) != (prompt.picture is not None):
            needs = FROM_PICTURE in model.can
            said = (
                text("image.picture_needed", model=model.name)
                if needs
                else text("image.picture_unused", model=model.name)
            )
            raise EngineError(said)
        make = provider_of(endpoint).image
        work = ask_one(endpoint, lambda one: make(one, model.name, prompt, caller.stop), caller.stop)
        with ready(where, model.name, IMAGES, caller):
            return Images(finish(endpoint, work, caller.stop), work.seed)


def finish(endpoint: Endpoint, work: Work, stop: Event) -> list[bytes]:
    """Order the work and wait for its files. Whatever ends the wait, Ctrl+C too, stops it in the engine."""
    try:
        ask_one(endpoint, work.start, stop)
        while (made := ask_one(endpoint, work.made, stop)) is None:
            time.sleep(LOOK_SECONDS)
    except BaseException:
        with suppress(EngineError):
            ask_one(endpoint, work.cancel, None, CANCEL_SECONDS)
        raise
    return made
