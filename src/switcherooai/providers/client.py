"""The jobs of a model, sent with the `openai` package: a chat as it arrives, and decisions.

Only a job loads the package, which takes over a second. The package takes much from its surroundings that
does not count here, so `connect` holds it to the rules of `engine`: only the address and the key of the
settings, no redirect, no proxy on the way to this computer, no second try, and no word of what the engine
said about an error.
"""

import os
from collections.abc import Iterator, Sequence
from contextlib import suppress
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Any, cast

from switcherooai.providers.decisions import Question, Verdict, as_sent, verdict
from switcherooai.providers.engine import (
    EngineError,
    dollars,
    http_problem,
    not_running,
    same_model,
    unknown_answer,
)
from switcherooai.settings import Endpoint
from switcherooai.texts import text

if TYPE_CHECKING:
    from openai import APIError, OpenAI

CONNECT_SECONDS = 10
# The longest silence of an engine elsewhere. One on this computer has no limit, since it may load a model.
SILENT_SECONDS = 300
# What a request needs to be read. The package adds what it runs on, and headers from variables.
HEADERS = {"accept", "accept-encoding", "connection", "content-length", "content-type", "host"}


class CutError(EngineError):
    """The answer broke off or has nothing in it, so it may have cost money all the same."""


@dataclass(frozen=True)
class End:
    """How an answer ended: whether the limit cut it off, and what it cost in dollars, if that was told."""

    limited: bool
    cost: Decimal | None


def connect(endpoint: Endpoint) -> "OpenAI":
    # With these the package would write prompts to standard error, and change the headers.
    for name in ("OPENAI_LOG", "OPENAI_CUSTOM_HEADERS"):
        os.environ.pop(name, None)
    from openai import DefaultHttpxClient, OpenAI, Timeout  # noqa: PLC0415 - takes over a second to load

    def only_ours(request: Any) -> None:  # noqa: ANN401 - a class of the package's own client package
        for name in set(request.headers) - HEADERS:
            del request.headers[name]
        request.headers["User-Agent"] = "switcherooai"
        if endpoint.key:
            request.headers["Authorization"] = f"Bearer {endpoint.key}"

    return OpenAI(
        base_url=f"{endpoint.address}/v1",
        # Any text, so that the package looks for none itself; `only_ours` puts the right one in its place.
        api_key="none",
        max_retries=0,
        http_client=DefaultHttpxClient(
            follow_redirects=False,
            trust_env=not endpoint.local,
            timeout=Timeout(None if endpoint.local else SILENT_SECONDS, connect=CONNECT_SECONDS),
            event_hooks={"request": [only_ours]},
        ),
    )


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
        case known:
            said = http_problem(endpoint, int(known)) if known.isdecimal() else text("job.failed")
    return EngineError(said)


def chat(
    endpoint: Endpoint, model: str, messages: Sequence[dict[str, object]], options: dict[str, object]
) -> Iterator[str | End]:
    """The answer in pieces, as they arrive, and then how it ended.

    One of another model than asked for, which Unsloth Desktop would give, is refused before its first piece.
    """
    from openai import APIError  # noqa: PLC0415 - as in `connect`

    begun = False
    end: str | None = None
    cost = None
    try:
        with (
            connect(endpoint) as client,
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
                    if endpoint.local and not same_model(endpoint, model, chunk.model):
                        raise EngineError(text("engine.not_loaded", model=model))
                    if choice.delta and choice.delta.content:
                        yield choice.delta.content
                    end = choice.finish_reason or end
    except APIError as error:
        raise CutError(text("job.cut")) if begun else problem(endpoint, error) from None
    except (ArithmeticError, AttributeError, LookupError, TypeError, ValueError):
        raise CutError(text("job.cut")) if begun else unknown_answer(endpoint) from None
    if end not in {"stop", "length"}:
        raise CutError(text("job.cut"))
    yield End(limited=end == "length", cost=cost)


def decide(endpoint: Endpoint, model: str, about: str, questions: Sequence[Question]) -> list[Verdict]:
    """The model's answers, in the order of the questions."""
    from openai import APIError  # noqa: PLC0415 - as in `connect`

    body = {
        "model": model,
        "state": about,
        "questions": {question.name: as_sent(question) for question in questions},
    }
    try:
        with connect(endpoint) as client:
            told: Any = client.post("/systemone", body=body, cast_to=object)
    except APIError as error:
        raise problem(endpoint, error) from None
    except ValueError:
        raise unknown_answer(endpoint) from None
    if endpoint.local and not same_model(endpoint, model, told["model"]):
        raise EngineError(text("engine.not_loaded", model=model))
    return [verdict(question, told["answers"][question.name]) for question in questions]
