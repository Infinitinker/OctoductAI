"""The jobs of a model, sent with the `openai` package: a text as it arrives, and what one request gives.

Only a job loads the package, which takes over a second. The package takes much from its surroundings that
does not count here, so `connect` holds it to the rules of `http`: only the address and the key of the
settings, no redirect, no proxy on the way to this computer, no second try, and no word of what the engine
said about an error.
"""

import os
import socket
from base64 import b64decode
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager, suppress
from decimal import Decimal
from threading import Event, Thread
from typing import TYPE_CHECKING, Any, cast

from octoductai.asking.http import AGENT, http_problem, not_running, unknown_answer
from octoductai.contract.answers import End, Made, dollars
from octoductai.contract.decisions import Decisions, Question, asked, verdict
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import CutError, EngineError
from octoductai.contract.model_settings import SEED, Form, Setting
from octoductai.contract.provider import TEXT, Messages, Options, Work, same_model
from octoductai.texts import text

if TYPE_CHECKING:
    from openai import APIError, OpenAI

type SameModel = Callable[[str, str], bool]

CONNECT_SECONDS = 10
# The longest silence of an engine elsewhere. One on this computer has no limit, since it may load a model.
SILENT_SECONDS = 300
# Between two looks at the sign to stop.
STEP_SECONDS = 0.2
# What the engines and OpenRouter say they take, in the limits of each.
SETTINGS = (
    Setting("temperature", Form.NUMBER, least=0, most=2),
    Setting("top_p", Form.NUMBER, least=0, most=1),
    Setting("frequency_penalty", Form.NUMBER, least=-2, most=2),
    Setting("presence_penalty", Form.NUMBER, least=-2, most=2),
    Setting(SEED, Form.WHOLE, least=0, most=2**31 - 1),
)
# What stands in the place of an answer that the model declines to give.
REFUSAL = "refusal"
# What a request needs to be read. The package adds what it runs on, and headers from variables.
HEADERS = {"accept", "accept-encoding", "connection", "content-length", "content-type", "host"}


def connect(endpoint: Endpoint, lines: list[socket.socket]) -> "OpenAI":
    """The package's client, which puts its connections into `lines`."""
    # With these the package would write prompts to standard error, and change the headers.
    for name in ("OPENAI_LOG", "OPENAI_CUSTOM_HEADERS"):
        os.environ.pop(name, None)
    from openai import DefaultHttpxClient, OpenAI, Timeout  # noqa: PLC0415 - takes over a second to load

    def only_ours(request: Any) -> None:  # noqa: ANN401 - a class of the package's own client package
        for name in set(request.headers) - HEADERS:
            del request.headers[name]
        request.headers["User-Agent"] = AGENT
        if endpoint.key:
            request.headers["Authorization"] = f"Bearer {endpoint.key}"
        request.extensions["trace"] = keep_the_line

    def keep_the_line(event: str, about: dict[str, Any]) -> None:
        if event.endswith(("connect_tcp.complete", "start_tls.complete")):
            lines.append(about["return_value"].get_extra_info("socket"))

    return OpenAI(
        base_url=f"{endpoint.address}/v1",
        # Any text, so that the package looks for none itself; `only_ours` puts the right one in its place.
        api_key="none",
        max_retries=0,
        http_client=DefaultHttpxClient(
            follow_redirects=False,
            trust_env=not endpoint.local,
            timeout=Timeout(None if endpoint.here else SILENT_SECONDS, connect=CONNECT_SECONDS),
            event_hooks={"request": [only_ours]},
        ),
    )


def settings(_endpoint: Endpoint, _model: str, kind: str, _stop: Event) -> list[Setting]:
    """What every text model of an engine takes; an engine leaves aside what its model cannot use."""
    return [*SETTINGS] if kind == TEXT else []


@contextmanager
def connected(endpoint: Endpoint, stop: Event) -> Iterator["OpenAI"]:
    """The client, whose connection ends when the caller stops the job, so that the engine stops too.

    A thread of its own sees to it: the one that waits for the answer hears of nothing else.
    """
    lines: list[socket.socket] = []
    over = Event()

    def hang_up() -> None:
        while not over.wait(STEP_SECONDS):
            if stop.is_set():
                for line in [*lines]:
                    # Not the method of an encrypted one, which another thread may not use meanwhile.
                    with suppress(OSError):
                        socket.socket.shutdown(line, socket.SHUT_RDWR)

    Thread(target=hang_up, daemon=True).start()
    try:
        with connect(endpoint, lines) as client:
            yield client
    finally:
        over.set()


def problem(endpoint: Endpoint, error: "APIError") -> EngineError:
    """What went wrong, from the kind of the error and its code alone."""
    from openai import APIConnectionError, APIStatusError, APITimeoutError  # noqa: PLC0415 - as in `connect`

    if isinstance(error, APITimeoutError):
        return CutError(text("engine.timed_out", seconds=SILENT_SECONDS))
    if isinstance(error, APIConnectionError):
        from httpx2 import ConnectError  # noqa: PLC0415 - as in `connect`

        return (
            not_running(endpoint) if isinstance(error.__cause__, ConnectError) else CutError(text("job.cut"))
        )
    code = error.status_code if isinstance(error, APIStatusError) else error.code
    match str(code):
        case "400" | "413" | "422":
            said = text("job.not_taken")
        case "402":
            said = text("job.no_credit")
        case "404" | "502" | "503":
            said = text("job.no_host")
        case "429":
            said = text("job.busy")
        case "500" | "501":
            said = text("job.failed")
        case known:
            said = http_problem(endpoint, int(known)) if known.isdecimal() else text("job.failed")
    return EngineError(said, code=error.status_code if isinstance(error, APIStatusError) else None)


def pieces(  # noqa: PLR0913 - what the contract gives, and how the provider compares names
    endpoint: Endpoint,
    model: str,
    messages: Messages,
    options: Options,
    stop: Event,
    *,
    same: SameModel = same_model,
) -> Generator[str | bytes | End]:
    """The answer in pieces, as they arrive, those of a sound as bytes, and then how it ended.

    One of another model than asked for, which Unsloth Desktop would give, is refused before its first piece.
    """
    from openai import APIError  # noqa: PLC0415 - as in `connect`

    begun = False
    end: str | None = None
    cost = None
    try:
        with (
            connected(endpoint, stop) as client,
            client.chat.completions.create(
                model=model, messages=cast("Any", messages), stream=True, extra_body=options
            ) as stream,
        ):
            for chunk in stream:
                begun = True
                usage = chunk.usage
                if usage and (told := (usage.model_extra or {}).get("cost")) is not None:
                    with suppress(ArithmeticError, ValueError):
                        cost = dollars(told)
                for choice in chunk.choices or ():
                    if endpoint.here and not same(model, chunk.model):
                        raise EngineError(text("engine.not_loaded", model=model))
                    if choice.delta and choice.delta.content:
                        yield choice.delta.content
                    if choice.delta and (heard := choice.delta.audio):
                        # Each piece is encoded by itself.
                        yield b64decode(heard.data or "")
                        yield heard.transcript or ""
                    end = choice.finish_reason or end
    except APIError as error:
        raise CutError(text("job.cut")) if begun else problem(endpoint, error) from None
    except (ArithmeticError, AttributeError, LookupError, TypeError, ValueError):
        raise CutError(text("job.cut")) if begun else unknown_answer(endpoint) from None
    if end not in {"stop", "length"}:
        raise CutError(text("job.cut"))
    yield End(limited=end == "length", cost=cost)


def answer(  # noqa: PLR0913 - as in `pieces`
    endpoint: Endpoint,
    model: str,
    messages: Messages,
    options: Options,
    stop: Event,
    *,
    same: SameModel = same_model,
) -> Generator[str | End]:
    """The answer in words alone."""
    with closing(pieces(endpoint, model, messages, options, stop, same=same)) as found:
        yield from (piece for piece in found if not isinstance(piece, bytes))


def cost_in(told: dict[str, Any]) -> Decimal | None:
    """What the job cost, if its answer tells that."""
    with suppress(ArithmeticError, LookupError, TypeError, ValueError):
        return dollars(told["usage"]["cost"])
    return None


def post(  # noqa: PLR0913 - what goes out, and what comes back
    endpoint: Endpoint,
    path: str,
    stop: Event,
    body: object,
    file: bytes | None = None,
    *,
    gives: type = object,
) -> Any:  # noqa: ANN401 - whatever JSON the engine sends
    """What one request gives, however long it takes: JSON, or a class of the package.

    With a file to send it is a form, and the body its fields.
    """
    from openai import APIError  # noqa: PLC0415 - as in `connect`

    try:
        with connected(endpoint, stop) as client:
            return client.post(
                endpoint.address + path,
                body=body,
                files=None if file is None else {"file": ("file", file)},
                options={} if file is None else {"headers": {"Content-Type": "multipart/form-data"}},
                cast_to=gives,
            )
    except APIError as error:
        raise problem(endpoint, error) from None
    except ValueError:
        raise unknown_answer(endpoint) from None


def post_for_file(
    endpoint: Endpoint, path: str, stop: Event, body: object
) -> tuple[bytes, Mapping[str, str]]:
    """The file that one request gives, and what its headers say of it."""
    from openai import HttpxBinaryResponseContent  # noqa: PLC0415 - as in `connect`

    told = post(endpoint, path, stop, body, gives=HttpxBinaryResponseContent)
    return told.content, told.response.headers


def one_request(ask: Callable[[Endpoint, Event], Made]) -> Work:
    """A job that is done when its one request is answered, and ends when that is hung up."""
    made: list[Made] = []
    hang_up = Event()
    return Work(
        lambda endpoint: made.append(ask(endpoint, hang_up)), lambda _: made[0], lambda _: hang_up.set()
    )


def decide(  # noqa: PLR0913 - as in `answer`
    endpoint: Endpoint,
    model: str,
    about: str,
    questions: Sequence[Question],
    stop: Event,
    *,
    same: SameModel = same_model,
    others: Options | None = None,
) -> Decisions:
    """The model's answers, in the order of the questions; `others` goes with the request beside them."""
    body = {"model": model, **asked(about, questions), **(others or {})}
    told = post(endpoint, "/v1/systemone", stop, body)
    if endpoint.here and not same(model, told["model"]):
        raise EngineError(text("engine.not_loaded", model=model))
    answers = [told["answers"][question.name] for question in questions]
    if any(one.get("type") == REFUSAL for one in answers):
        raise CutError(text("job.refused"), cost=cost_in(told))
    return Decisions([*map(verdict, questions, answers)], cost_in(told))
