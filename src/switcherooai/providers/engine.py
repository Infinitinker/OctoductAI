"""What every provider shares: a request to an engine over HTTP, and what its answers are made into.

The standard library asks: that is all a read or a short order needs, and loading the client package of
`client` would take longer than the answers. Nothing an engine says about an error is shown, since it can
quote the key.
"""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from decimal import Decimal
from http import HTTPStatus
from http.client import HTTPException
from typing import Any

from switcherooai.settings import Endpoint, addresses_name, keys_name
from switcherooai.texts import text

UNAUTHORIZED = {401, 403}
# No question may wait for longer; `ask_each` gives up on one much earlier.
LONGEST_SECONDS = 120
MOST_DOLLARS = 10**6


class EngineError(Exception):
    """The engine gave no answer to use; the message says why, and what to do."""


class NotRunningError(EngineError):
    """Nothing answers at the address."""


class JobError(Exception):
    """The job was not done; the message names the engine, says why, and what to do."""


def told_by(endpoint: Endpoint, error: EngineError) -> JobError:
    """The error with the name of its engine, which ends the job."""
    return JobError(text("status.line", name=endpoint.provider, address=endpoint.address, told=error))


def dollars(told: object) -> Decimal:
    """An amount from an answer; one that no service would take raises, as any other form does."""
    amount = Decimal(str(told))
    if not (amount.is_finite() and 0 <= amount < MOST_DOLLARS):
        raise ValueError
    return amount


def same_model(endpoint: Endpoint, asked: str, told: str) -> bool:
    """Whether two names mean one model: Ollama may leave out `:latest`, Unsloth Desktop the quantization."""
    if endpoint.provider == "ollama":
        return asked.removesuffix(":latest") == told.removesuffix(":latest")
    return asked == told or asked.startswith(f"{told}:") or told.startswith(f"{asked}:")


def check_names(*names: object) -> None:
    """Refuse what is no text for one line: it would break the result, or put lines of its own into it."""
    if not all(isinstance(name, str) and name.isprintable() for name in names):
        raise TypeError


@dataclass(frozen=True)
class Queue:
    """The jobs an engine has: the ones it runs, and the ones that wait."""

    running: int
    waiting: int


@dataclass(frozen=True)
class State:
    """What an engine that answers is doing; None is what it does not tell."""

    version: str | None = None
    loaded: tuple[str, ...] | None = None
    queue: Queue | None = None

    def __post_init__(self) -> None:
        """Hold what will be shown to one line of text."""
        check_names(self.version or "", *(self.loaded or ()))


@dataclass(frozen=True)
class Cards:
    """What an engine does with the graphics cards: whether it works now, and what it holds there."""

    working: bool
    held: tuple[str, ...]

    def __post_init__(self) -> None:
        """Hold what will be shown to one line of text."""
        check_names(*self.held)


@dataclass(frozen=True)
class Price:
    """The most a model takes, in dollars: for a token read, for a token written, and for each request."""

    prompt: Decimal
    completion: Decimal
    request: Decimal
    free: bool
    """Whether everything the provider lists for the model costs nothing."""


FREE = Price(Decimal(0), Decimal(0), Decimal(0), free=True)


@dataclass(frozen=True)
class Model:
    """A model that can run now, and what it can do: `text`, `images` that it reads, `decisions`."""

    name: str
    can: tuple[str, ...]
    price: Price | None = FREE
    """None when it costs money and nobody can tell how much beforehand."""

    def __post_init__(self) -> None:
        """Hold what will be shown to one line of text."""
        check_names(self.name)


class NoRedirects(urllib.request.HTTPRedirectHandler):
    """Another address is another endpoint: a redirect would take the key there."""

    def redirect_request(self, *_: object, **__: object) -> None:
        """Follow none, whatever urllib tells of it, so that the answer counts as an error."""


def http_problem(endpoint: Endpoint, code: int) -> str:
    """What an HTTP error says about the endpoint, and which setting to look at."""
    if code == HTTPStatus.CONFLICT:
        # Something else began after the last look.
        return text("engine.working")
    if code not in UNAUTHORIZED:
        return text("engine.http_error", code=code, addresses=addresses_name(endpoint.provider))
    if endpoint.key:
        return text("engine.key_refused", keys=keys_name(endpoint.provider))
    return text("engine.key_needed", keys=keys_name(endpoint.provider))


def not_running(endpoint: Endpoint) -> NotRunningError:
    return NotRunningError(text("engine.not_running", addresses=addresses_name(endpoint.provider)))


def unknown_answer(endpoint: Endpoint) -> EngineError:
    return EngineError(text("engine.unknown_answer", addresses=addresses_name(endpoint.provider)))


def fetch(endpoint: Endpoint, path: str, body: bytes | None, seconds: float | None) -> bytes:
    """What the engine sends back; `seconds` is the longest silence, None for as long as it takes."""
    headers = {"User-Agent": "switcherooai", "Content-Type": "application/json"}
    request = urllib.request.Request(endpoint.address + path, body, headers)  # noqa: S310 - settings takes only http and https
    if endpoint.key:
        # Not a plain header: urllib would send that on with a redirect, were one ever followed.
        request.add_unredirected_header("Authorization", f"Bearer {endpoint.key}")
    handlers: list[urllib.request.BaseHandler] = [NoRedirects()]
    if endpoint.local:
        # The system's proxy is not on this computer.
        handlers.append(urllib.request.ProxyHandler({}))
    try:
        with urllib.request.build_opener(*handlers).open(request, timeout=seconds) as answer:
            content: bytes = answer.read()
    except urllib.error.HTTPError as error:
        error.close()
        raise EngineError(http_problem(endpoint, error.code)) from None
    except TimeoutError:
        raise EngineError(text("engine.timed_out", seconds=seconds)) from None
    except urllib.error.URLError:
        raise not_running(endpoint) from None
    except (OSError, HTTPException):
        # It runs, or something else does at its address.
        raise unknown_answer(endpoint) from None
    if endpoint.key and endpoint.key.encode() in content:
        # What is shown comes from the answer, so one that repeats the key is not used.
        raise unknown_answer(endpoint)
    return content


def ask(endpoint: Endpoint, path: str, body: dict[str, object] | None = None) -> Any:  # noqa: ANN401 - whatever JSON the engine sends
    """The engine's answer to a question that changes nothing; a few questions need a body."""
    content = None if body is None else json.dumps(body).encode()
    try:
        return json.loads(fetch(endpoint, path, content, LONGEST_SECONDS))
    except (ValueError, RecursionError):
        raise unknown_answer(endpoint) from None


def order(endpoint: Endpoint, path: str, body: dict[str, object]) -> None:
    """Have the engine do something, such as load a model, however long that takes."""
    fetch(endpoint, path, json.dumps(body).encode(), None)
