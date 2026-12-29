"""What every provider shares: a question to an engine over HTTP, and what its answers are made into.

The standard library asks: a read is all that is needed here, and loading a client package would take longer
than the answers. Nothing an engine says about an error is shown, since it can quote the key.
"""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.message import Message
from http.client import HTTPException
from typing import IO, Any

from switcherooai.settings import Endpoint, addresses_name, keys_name
from switcherooai.texts import text

UNAUTHORIZED = {401, 403}
# No request may wait for longer; `ask_each` gives up on one much earlier.
LONGEST_SECONDS = 120


class EngineError(Exception):
    """The engine gave no answer to use; the message says why, and what to do."""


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
class Model:
    """A model that can run now, and what it can do: `text`, `images` that it reads, `decisions`."""

    name: str
    can: tuple[str, ...]

    def __post_init__(self) -> None:
        """Hold what will be shown to one line of text."""
        check_names(self.name)


class NoRedirects(urllib.request.HTTPRedirectHandler):
    """Another address is another endpoint: a redirect would take the key there."""

    def redirect_request(  # noqa: PLR0913, PLR0917 - urllib's own signature
        self,
        req: urllib.request.Request,  # noqa: ARG002
        fp: IO[bytes],  # noqa: ARG002
        code: int,  # noqa: ARG002
        msg: str,  # noqa: ARG002
        headers: Message,  # noqa: ARG002
        newurl: str,  # noqa: ARG002
    ) -> None:
        """Follow none, so that the answer counts as an error."""
        return


def ask(endpoint: Endpoint, path: str) -> Any:  # noqa: ANN401 - whatever JSON the engine sends
    """The engine's answer to a GET."""
    request = urllib.request.Request(endpoint.address + path, headers={"User-Agent": "switcherooai"})  # noqa: S310 - settings takes only http and https
    if endpoint.key:
        # Not a plain header: urllib would send that on with a redirect, were one ever followed.
        request.add_unredirected_header("Authorization", f"Bearer {endpoint.key}")
    handlers: list[urllib.request.BaseHandler] = [NoRedirects()]
    if endpoint.local:
        # The system's proxy is not on this computer.
        handlers.append(urllib.request.ProxyHandler({}))
    addresses = addresses_name(endpoint.provider)
    try:
        with urllib.request.build_opener(*handlers).open(request, timeout=LONGEST_SECONDS) as answer:
            content = answer.read()
        if not (endpoint.key and endpoint.key.encode() in content):
            return json.loads(content)
        # What is shown comes from the answer, so one that repeats the key is not used.
        problem = text("engine.unknown_answer", addresses=addresses)
    except urllib.error.HTTPError as error:
        error.close()
        if error.code not in UNAUTHORIZED:
            problem = text("engine.http_error", code=error.code, addresses=addresses)
        elif endpoint.key:
            problem = text("engine.key_refused", keys=keys_name(endpoint.provider))
        else:
            problem = text("engine.key_needed", keys=keys_name(endpoint.provider))
    except (OSError, HTTPException):
        problem = text("engine.not_running", addresses=addresses)
    except (ValueError, RecursionError):
        problem = text("engine.unknown_answer", addresses=addresses)
    raise EngineError(problem)
