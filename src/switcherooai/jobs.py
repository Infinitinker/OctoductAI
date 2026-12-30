"""The jobs, the same for every way in: find the model, see to the cost and the cards, and run it."""

import json
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from functools import partial

from switcherooai import costs, gpu
from switcherooai.logs import log
from switcherooai.providers import MODELS, as_it_comes, ask_one, client, openrouter, unsloth
from switcherooai.providers.decisions import Question, Verdict
from switcherooai.providers.engine import EngineError, Model, Price, told_by
from switcherooai.settings import (
    DECISION_MODEL,
    TEXT_MODEL,
    Endpoint,
    Settings,
    SettingsError,
    addresses_name,
)
from switcherooai.texts import text

# The services, by the names that `models` shows.
TEXT = "text"
DECISIONS = "decisions"
# Unsloth Desktop looks through the disk for its first list of models, which took it more than 10 s.
MODELS_SECONDS = 30


class WrongCommandError(Exception):
    """The job or the question cannot be done as it was asked for; the message says what is wrong."""


@dataclass(frozen=True)
class Place:
    """The model of a job, by the name the user gave, and the endpoint where it runs."""

    endpoint: Endpoint
    model: str


@dataclass(frozen=True)
class Prompt:
    """What a chat sends: the text, instructions for the model, and pictures as `data:` addresses."""

    text: str
    system: str = ""
    images: Sequence[str] = ()

    def messages(self) -> list[dict[str, object]]:
        pictures = [{"type": "image_url", "image_url": {"url": image}} for image in self.images]
        content = [{"type": "text", "text": self.text}, *pictures] if pictures else self.text
        instructions: list[dict[str, object]] = (
            [{"role": "system", "content": self.system}] if self.system else []
        )
        return [*instructions, {"role": "user", "content": content}]


def one_endpoint(settings: Settings, provider: str, number: int) -> Endpoint:
    """The provider's endpoint of this number."""
    endpoints = settings.of(provider)
    if not endpoints:
        raise SettingsError(text("settings.no_address", name=addresses_name(provider)))
    if not 1 <= number <= len(endpoints):
        raise WrongCommandError(
            text("command.no_endpoint", number=number, provider=provider, count=len(endpoints))
        )
    return endpoints[number - 1]


def place(settings: Settings, named: str | None, number: int | None, service: str) -> Place:
    """Where the job runs: on the model the user named, else on the default one of this computer."""
    setting, default = (
        (TEXT_MODEL, settings.text_model) if service == TEXT else (DECISION_MODEL, settings.decision_model)
    )
    if not named and not default:
        raise SettingsError(text("settings.no_model", name=setting))
    provider, _, model = (named or default).partition(":")
    if provider not in MODELS or not model.strip():
        name = "--model" if named else setting
        problem = text("command.bad_model", name=name, providers=", ".join(MODELS))
        raise WrongCommandError(problem) if named else SettingsError(problem)
    endpoint = one_endpoint(settings, provider, 1 if number is None else number)
    if not (named or number is not None or endpoint.local):
        raise SettingsError(text("settings.model_elsewhere", name=setting))
    return Place(endpoint, model)


@contextmanager
def errors_of(endpoint: Endpoint) -> Iterator[None]:
    """Name the engine in what went wrong with it."""
    try:
        yield
    except EngineError as error:
        raise told_by(endpoint, error) from None


def find(where: Place, service: str) -> Model:
    """The model as its engine names it. One that is not there is refused, since asking might download it."""
    endpoint = where.endpoint
    if not endpoint.local:
        log.info(text("job.leaves", host=endpoint.host))
    if endpoint.provider == "unsloth" and service == DECISIONS:
        one = ask_one(endpoint, partial(unsloth.decision_model, name=where.model), MODELS_SECONDS)
        listed = [one] if one else []
    else:
        listed = ask_one(endpoint, MODELS[endpoint.provider], MODELS_SECONDS)
    for model in listed:
        # Ollama lists every model with its tag.
        if model.name in {where.model, f"{where.model}:latest"} and service in model.can:
            return model
    raise EngineError(text("job.no_model", model=where.model, service=service, provider=endpoint.provider))


@contextmanager
def ready(settings: Settings, endpoint: Endpoint, model: str, service: str) -> Iterator[None]:
    """The endpoint with the model loaded; on this computer, with the graphics cards to itself."""
    chat = service == TEXT
    with gpu.lock() if endpoint.local else nullcontext():
        if endpoint.local:
            gpu.prepare(endpoint, model, settings.endpoints, chat=chat)
        if endpoint.provider == "unsloth" and chat:
            ask_one(endpoint, partial(unsloth.check_loaded, name=model), MODELS_SECONDS)
        yield


def chat(
    settings: Settings, where: Place, prompt: Prompt, limit: costs.Limit, show: Callable[[str], None]
) -> client.End:
    """Have the model answer the prompt, and show each piece of the answer as it arrives."""
    endpoint = where.endpoint
    with errors_of(endpoint):
        model = find(where, TEXT)
        if prompt.images and "images" not in model.can:
            raise EngineError(text("job.no_images", model=model.name))
        messages = prompt.messages()
        sent = json.dumps(messages, ensure_ascii=False).encode()
        tokens = costs.allow(model.price, sent, limit, bounded=not prompt.images)
        options: dict[str, object] = {"max_tokens": tokens} if tokens else {}
        if endpoint.provider == "openrouter" and model.price:
            options |= openrouter.limits(model.price)
        with ready(settings, endpoint, model.name, TEXT):
            return pass_on(model.price, client.chat(endpoint, model.name, messages, options), endpoint, show)


def pass_on(
    price: Price | None, answer: Iterator[str | client.End], endpoint: Endpoint, show: Callable[[str], None]
) -> client.End:
    """Show the answer and tell its cost. One that broke off may cost too, unlike one that never began."""
    billed = True
    cost = None
    try:
        for piece in as_it_comes(endpoint, answer):
            if isinstance(piece, client.End):
                cost = piece.cost
                return piece
            show(piece)
    except EngineError as error:
        billed = isinstance(error, client.CutError)
        raise
    finally:
        if billed:
            costs.tell(price, cost)
    raise client.CutError(text("job.cut"))


def decide(
    settings: Settings, where: Place, about: str, questions: Sequence[Question], limit: costs.Limit
) -> list[Verdict]:
    """Have the decision model answer the questions about a text."""
    endpoint = where.endpoint
    with errors_of(endpoint):
        model = find(where, DECISIONS)
        costs.allow(model.price, about.encode(), limit, bounded=True)
        with ready(settings, endpoint, model.name, DECISIONS):
            return ask_one(
                endpoint, partial(client.decide, model=model.name, about=about, questions=questions)
            )
