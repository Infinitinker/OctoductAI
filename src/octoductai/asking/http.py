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
from uuid import uuid4

from octoductai.contract.endpoint import Endpoint, addresses_name, keys_name
from octoductai.contract.errors import EngineError, NotRunningError
from octoductai.texts import text

UNAUTHORIZED = {401, 403}
# No question may wait for longer; `ask_each` gives up on one much earlier.
LONGEST_SECONDS = 120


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


def fetch(
    endpoint: Endpoint, path: str, body: bytes | None, seconds: float | None, kind: str = "application/json"
) -> bytes:
    """What the engine sends back; `seconds` is the longest silence, None for as long as it takes."""
    headers = {"User-Agent": "octoductai", "Content-Type": kind}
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
    content = None if body is None else json.dumps(body).encode()
    try:
        return json.loads(fetch(endpoint, path, content, LONGEST_SECONDS))
    except (ValueError, RecursionError):
        raise unknown_answer(endpoint) from None


def order(endpoint: Endpoint, path: str, body: dict[str, object]) -> None:
    """Have the engine do something, such as load a model, however long that takes."""
    fetch(endpoint, path, json.dumps(body).encode(), None)


def download(endpoint: Endpoint, path: str) -> bytes:
    """A file that the engine has made."""
    return fetch(endpoint, path, None, LONGEST_SECONDS)


def upload(endpoint: Endpoint, path: str, name: str, content: bytes, fields: dict[str, str]) -> Any:  # noqa: ANN401 - as in `ask`
    """Send a file as a form does, in the field `image`; gives the engine's answer."""
    edge = uuid4().hex

    def part(described: str) -> bytes:
        return f"--{edge}\r\nContent-Disposition: form-data; {described}".encode()

    given = b"".join(part(f'name="{key}"\r\n\r\n{value}\r\n') for key, value in fields.items())
    kind = "Content-Type: application/octet-stream"
    file = part(f'name="image"; filename="{name}"\r\n{kind}\r\n\r\n') + content
    body = given + file + f"\r\n--{edge}--\r\n".encode()
    try:
        return json.loads(
            fetch(endpoint, path, body, LONGEST_SECONDS, f"multipart/form-data; boundary={edge}")
        )
    except (ValueError, RecursionError):
        raise unknown_answer(endpoint) from None
