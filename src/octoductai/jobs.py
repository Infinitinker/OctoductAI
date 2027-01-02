"""The jobs, the same for every way in: find the model, see to the cost and the cards, and run it."""

import json
import time
from collections.abc import Callable, Generator, Iterator, Sequence
from contextlib import closing, contextmanager, nullcontext
from dataclasses import dataclass, replace

from octoductai import costs, gpu
from octoductai.asking.waiting import as_it_comes, ask_one, call_off
from octoductai.contract.answers import FREE, End, Made, Model, Price
from octoductai.contract.caller import Caller
from octoductai.contract.decisions import Decisions, Question, asked
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import CutError, EngineError, Part, StoppedError, WrongInputError, told_by
from octoductai.contract.model_settings import Setting, taken
from octoductai.contract.prompts import MATERIAL, Prompt, WorkPrompt, by_kind, check_text, form_of
from octoductai.contract.provider import (
    ALSO_FROM,
    DECISION,
    FROM,
    MADE_FROM,
    OR_FROM,
    OWN,
    OWN_PROMPT,
    READS,
    TEXT,
    WITHOUT_PROMPT,
    Work,
)
from octoductai.engines import MODELS_SECONDS, one_endpoint, with_models
from octoductai.providers import provider_of
from octoductai.settings import DEFAULTS, Settings, SettingsError
from octoductai.texts import text

# Between two looks at whether an engine is done.
LOOK_SECONDS = 0.5
# Between two notices that a long job still runs.
NOTICE_SECONDS = 120
# The longest wait for an engine to stop a job that makes files: more than any of them gives itself.
CANCEL_SECONDS = 150


@dataclass(frozen=True)
class Place:
    """The model of a job, by the name the caller gave, and the endpoint where it runs."""

    endpoint: Endpoint
    model: str
    engines: tuple[Endpoint, ...] = ()
    """Every endpoint of the settings: those on this computer share its graphics cards."""
    default: str = ""
    """The setting that names the model, when the caller named none."""


def place(settings: Settings, named: str | None, number: int | None, kind: str) -> Place:
    """Where the job runs: on the model the user named, else on the default one of this computer."""
    setting, default = DEFAULTS[kind], settings.models[kind]
    if not named and not default:
        raise SettingsError(text("settings.no_model", name=setting), Part.MODEL, Part.MODELS)
    provider, _, model = (named or default).partition(":")
    if provider not in with_models() or not model.strip():
        providers = ", ".join(with_models())
        if named:
            raise WrongInputError(text("given.bad_model", providers=providers), Part.MODEL, Part.MODELS)
        raise SettingsError(text("settings.bad_model", name=setting, providers=providers), Part.MODELS)
    endpoint = one_endpoint(settings, provider, 1 if number is None else number)
    if not (named or endpoint.local):
        raise SettingsError(text("settings.model_elsewhere", name=setting), Part.MODEL)
    return Place(endpoint, model, settings.endpoints, "" if named else setting)


@contextmanager
def errors_of(endpoint: Endpoint) -> Iterator[None]:
    """Name the engine in what went wrong with it."""
    try:
        yield
    except EngineError as error:
        raise told_by(endpoint, error) from None


def listed(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    """The model of just this name in the provider's own list."""
    models = with_models()[endpoint.provider](endpoint)
    return next((model for model in models if model.name == name and kind in model.can), None)


def find(where: Place, kind: str | None, caller: Caller) -> tuple[Place, Model]:
    """The model as its engine names it, for this kind, or for any, and where its job runs.

    One that is not there is refused, since asking might download it, and so is a default one whose work
    the engine would pass on to a service elsewhere.
    """
    endpoint = where.endpoint
    if not endpoint.local:
        caller.tell(text("job.leaves", host=endpoint.host))
    look_up = provider_of(endpoint).find or listed

    def first(one: Endpoint) -> Model | None:
        found = (look_up(one, where.model, wanted) for wanted in ((kind,) if kind else DEFAULTS))
        return next(filter(None, found), None)

    if model := ask_one(endpoint, first, caller.stop, MODELS_SECONDS):
        if model.elsewhere:
            if where.default:
                raise SettingsError(text("settings.model_elsewhere", name=where.default), Part.MODEL)
            if kind:
                caller.tell(text("job.leaves", host=model.elsewhere))
        return replace(where, endpoint=replace(endpoint, elsewhere=model.elsewhere)), model
    said = (
        text("job.no_model", model=where.model, kind=kind, provider=endpoint.provider)
        if kind
        else text("job.no_model_at_all", model=where.model)
    )
    raise EngineError(said, Part.MODELS, Part.PROVIDER)


def settings_of(where: Place, caller: Caller) -> list[Setting]:
    """What the model lets the user set, for any kind that it gives."""
    endpoint = where.endpoint
    with errors_of(endpoint):
        _, model = find(where, None, caller)
        ask = provider_of(endpoint).settings
        kinds = [kind for kind in DEFAULTS if kind in model.can]

        def every(one: Endpoint) -> list[Setting]:
            return [setting for kind in kinds for setting in ask(one, model.name, kind, caller.stop)]

        # Those that two kinds share are listed once.
        return [*{setting.name: setting for setting in ask_one(endpoint, every, caller.stop)}.values()]


@contextmanager
def ready(where: Place, model: str, kind: str, caller: Caller) -> Iterator[None]:
    """The endpoint with the model loaded; for work on this computer, with the graphics cards to itself."""
    endpoint = where.endpoint
    provider = provider_of(endpoint)
    check = provider.check_loaded
    with gpu.lock(caller) if endpoint.here else nullcontext():
        try:
            if endpoint.here:
                gpu.prepare(endpoint, model, where.engines, kind, caller)
            if check:
                ask_one(endpoint, lambda one: check(one, model, kind), caller.stop, MODELS_SECONDS)
            yield
        except BaseException as error:
            # After Ctrl+C too: a program that was started for the job ends on the sign, before the lock does.
            if provider.started:
                caller.stop.set()
            if endpoint.here and (provider.started or isinstance(error, StoppedError)):
                gpu.settle(endpoint)
            raise


def answer(
    where: Place,
    prompt: Prompt,
    limit: costs.Limit,
    show: Callable[[str], None],
    caller: Caller,
) -> End:
    """Have the model answer the prompt, and show each piece of the answer as it arrives."""
    with errors_of(where.endpoint):
        where, model = find(where, TEXT, caller)
        endpoint = where.endpoint
        for kind, files in by_kind(prompt.files).items():
            if files and READS[kind] not in model.can:
                said = text("job.cannot_read", model=model.name, kind=kind, needs=READS[kind])
                raise EngineError(said, Part.INPUT, Part.MODELS)
        check_forms(endpoint, prompt.files)
        provider = provider_of(endpoint)
        options: dict[str, object] = {}
        if prompt.settings:
            known = ask_one(
                endpoint, lambda one: provider.settings(one, model.name, TEXT, caller.stop), caller.stop
            )
            options |= taken(known, prompt.settings)
        messages = prompt.messages()
        sent = json.dumps(messages, ensure_ascii=False).encode()
        tokens = costs.allow(model.price, sent, limit, caller, bounded=not prompt.files)
        options |= {"max_tokens": tokens} if tokens else {}
        if model.price:
            options |= provider.limits(model.price)
        with ready(where, model.name, TEXT, caller):
            answer = provider.answer(endpoint, model.name, messages, options, caller.stop)
            return pass_on(model.price, answer, endpoint, show, caller)


def pass_on(
    price: Price | None,
    answer: Generator[str | End],
    endpoint: Endpoint,
    show: Callable[[str], None],
    caller: Caller,
) -> End:
    """Show the answer and tell its cost. One that broke off may cost too, unlike one that never began."""
    billed, shown, cost = True, False, None
    try:
        with closing(as_it_comes(endpoint, answer, caller.stop)) as pieces:
            for piece in pieces:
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
    check_text(about)
    if not questions or len({question.name for question in questions}) < len(questions):
        raise WrongInputError(text("given.no_questions"))
    with errors_of(where.endpoint):
        where, model = find(where, DECISION, caller)
        endpoint = where.endpoint
        sent = json.dumps(asked(about, questions), ensure_ascii=False).encode()
        costs.allow(model.price, sent, limit, caller, bounded=True)
        with ready(where, model.name, DECISION, caller):
            ask = provider_of(endpoint).decide
            try:
                told = ask_one(
                    endpoint, lambda one: ask(one, model.name, about, questions, caller.stop), caller.stop
                )
            except CutError as error:
                costs.report(model.price, error.cost, caller)
                raise
        costs.report(model.price, told.cost, caller)
        return told


def check_forms(endpoint: Endpoint, files: Sequence[bytes]) -> None:
    """Refuse a file in a form that the provider does not take, though others do."""
    takes = provider_of(endpoint).forms
    for kind, given in by_kind(files).items():
        if given and not {form_of(one, kind) for one in given} <= {*takes(kind)}:
            forms = ", ".join(takes(kind)).upper()
            raise EngineError(text("job.other_form", kind=kind, forms=forms), Part.INPUT)


def check_given(model: Model, prompt: WorkPrompt) -> None:
    """Refuse a job that lacks what the model works from, or has what the model would leave aside."""
    given = by_kind(prompt.files)
    from_file = MADE_FROM.get(prompt.kind)
    can = {FROM[from_file], WITHOUT_PROMPT} if from_file else {*model.can}
    instead = [kind for kind, name in OR_FROM.items() if name in can]
    if prompt.text and any(given[kind] for kind in instead):
        raise EngineError(text("files.one_of_both", model=model.name), Part.PROMPT, Part.INPUT)
    for kind in MATERIAL:
        files = given[kind]
        if FROM[kind] in can and not files:
            raise EngineError(text("files.input_needed", model=model.name, kind=kind), Part.INPUT)
        if files and not {FROM[kind], OWN[kind], ALSO_FROM[kind], OR_FROM.get(kind)} & can:
            said = text("files.input_unused", model=model.name, kind=kind, needs=FROM[kind])
            raise EngineError(said, Part.INPUT, Part.MODELS)
    if prompt.text and WITHOUT_PROMPT in can:
        raise EngineError(text("files.prompt_unused", model=model.name), Part.PROMPT)
    if not prompt.text and not {WITHOUT_PROMPT, OWN_PROMPT} & can and not any(given[one] for one in instead):
        raise EngineError(text("files.prompt_needed", model=model.name), Part.PROMPT)


def make(where: Place, prompt: WorkPrompt, limit: costs.Limit, caller: Caller) -> Made:
    """Have the model make a result of any kind but a text or a decision."""
    with errors_of(where.endpoint):
        where, model = find(where, prompt.kind, caller)
        endpoint = where.endpoint
        check_given(model, prompt)
        check_forms(endpoint, prompt.files)
        begin = provider_of(endpoint).make
        work = ask_one(endpoint, lambda one: begin(one, model.name, prompt, caller.stop), caller.stop)
        price = model.price
        if work.most is None:
            sent = json.dumps(prompt.texts, ensure_ascii=False).encode()
            costs.allow(price, sent, limit, caller, bounded=not prompt.files)
        else:
            costs.allow_whole(work.most, limit, caller)
            price = price if work.most else FREE
        with ready(where, model.name, prompt.kind, caller):
            # One that was stopped or broke off may cost too, unlike one that the service did not take.
            billed, cost = True, None
            try:
                made = finish(endpoint, work, caller)
                cost = made.cost
            except EngineError as error:
                billed = isinstance(error, CutError)
                cost = error.cost if isinstance(error, CutError) else None
                raise
            finally:
                if billed:
                    costs.report(price, cost, caller)
            return made


def finish(endpoint: Endpoint, work: Work, caller: Caller) -> Made:
    """Order the work and wait for its end. Whatever breaks that off, Ctrl+C too, stops it in the engine."""
    begun = told = time.monotonic()
    try:
        ask_one(endpoint, work.start, caller.stop)
        while (made := ask_one(endpoint, work.made, caller.stop)) is None:
            time.sleep(LOOK_SECONDS)
            if (now := time.monotonic()) - told >= NOTICE_SECONDS:
                told = now
                caller.tell(text("job.runs", minutes=round((now - begun) / 60)))
    except BaseException as error:
        if work.left:
            if said := work.left():
                caller.tell(said)
            raise
        if not isinstance(error, EngineError):
            caller.tell(text("job.stopping", provider=endpoint.provider))
        call_off(endpoint, work.cancel, CANCEL_SECONDS, caller)
        raise
    return made
