"""A request to an engine over HTTP: a question, or an order such as to load a model.

The standard library asks: that is all these need, and loading the package that `client` uses would take
longer than the answers. Nothing an engine says about an error is shown, since it can quote the key.
"""

import json
import urllib.error
import urllib.request
from http import HTTPStatus
from http.client import HTTPException
from typing import Any

from octoductai.contract.endpoint import Endpoint, keys_name
from octoductai.contract.errors import EngineError, NotRunningError
from octoductai.texts import text

UNAUTHORIZED = {401, 403}
# A service gets no name of the app. One is sent at all since some refuse a request without it.
AGENT = "client"
# No question may wait for longer; `ask_each` gives up on one much earlier.
LONGEST_SECONDS = 120


class MovedError(EngineError):
    """The answer is at another address, which the engine names."""

    def __init__(self, endpoint: Endpoint, code: int, address: str) -> None:
        super().__init__(http_problem(endpoint, code), code=code)
        self.address = address


class NoRedirects(urllib.request.HTTPRedirectHandler):
    """Another address is another endpoint: a redirect would take the key there."""

    def redirect_request(self, *_: object, **__: object) -> None:
        """Follow none, whatever urllib tells of it, so that the answer counts as an error."""


def http_problem(endpoint: Endpoint, code: int) -> str:
    """What an HTTP error says about the endpoint, and which setting to look at."""
    if code == HTTPStatus.CONFLICT:
        # Something else began after the last look.
        return text("engine.working")
    if code == HTTPStatus.BAD_REQUEST:
        return text("engine.bad_request", addresses=endpoint.setting)
    if code not in UNAUTHORIZED:
        return text("engine.http_error", code=code, addresses=endpoint.setting)
    if endpoint.key:
        return text("engine.key_refused", keys=keys_name(endpoint.provider))
    return text("engine.key_needed", keys=keys_name(endpoint.provider))


def not_running(endpoint: Endpoint) -> NotRunningError:
    return NotRunningError(text("engine.not_running", addresses=endpoint.setting))


def unknown_answer(endpoint: Endpoint) -> EngineError:
    return EngineError(text("engine.unknown_answer", addresses=endpoint.setting))


def fetch(
    endpoint: Endpoint, path: str, body: bytes | None, seconds: float | None, kind: str = "application/json"
) -> bytes:
    """What the engine sends back; `seconds` is the longest silence, None for as long as it takes."""
    headers = {"User-Agent": AGENT, "Content-Type": kind}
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
        if address := error.headers.get("Location"):
            raise MovedError(endpoint, error.code, address) from None
        raise EngineError(http_problem(endpoint, error.code), code=error.code) from None
    except TimeoutError:
        if seconds is None:
            # The system gave the connection up, not the app.
            raise unknown_answer(endpoint) from None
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
    return send(endpoint, path, None if body is None else json.dumps(body).encode(), "application/json")


def send(endpoint: Endpoint, path: str, content: bytes | None, kind: str) -> Any:  # noqa: ANN401 - as in `ask`
    """The engine's answer to content of this kind, such as a form with a file."""
    try:
        return json.loads(fetch(endpoint, path, content, LONGEST_SECONDS, kind))
    except (ValueError, RecursionError):
        raise unknown_answer(endpoint) from None


def order(endpoint: Endpoint, path: str, body: dict[str, object]) -> None:
    """Have the engine do something, such as load a model, however long that takes."""
    fetch(endpoint, path, json.dumps(body).encode(), None)


def download(endpoint: Endpoint, path: str) -> bytes:
    """A file that the engine has made."""
    return fetch(endpoint, path, None, LONGEST_SECONDS)
