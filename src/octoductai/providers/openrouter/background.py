"""A job that OpenRouter does in the background, such as a video: ordered, asked about, and then fetched.

Nothing stops one that has begun, and it costs money also when nobody waits for it. So whatever ends the wait,
the user is told where its result will be.
"""

import time
from collections.abc import Callable
from http import HTTPStatus
from threading import Event
from typing import Any
from urllib.parse import quote

from octoductai.asking import client
from octoductai.asking.http import ask
from octoductai.contract.answers import Made
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import CutError, EngineError, NotRunningError
from octoductai.contract.provider import Options, Work, nothing
from octoductai.texts import text

# Between two questions about one job.
POLL_SECONDS = 5
# So many questions in a row may go without an answer: for the job goes on, and it is paid.
MISSES = 24
# How long a stopped job is waited for to tell its number, without which nobody finds it again.
NUMBER_SECONDS = 15
DONE = "completed"
ENDED = {"failed", "cancelled", "expired"}


class InBackground:
    """One job, from its order to its files."""

    def __init__(self, path: str, body: Options, fetch: Callable[[Endpoint, str], bytes]) -> None:
        self.path, self.body, self.fetch = path, body, fetch
        self.ordered, self.answered = False, Event()
        self.address, self.over, self.unsure = "", False, False
        self.next, self.misses = 0.0, 0

    def start(self, endpoint: Endpoint) -> None:
        self.ordered = True
        try:
            told = client.post(endpoint, self.path, Event(), self.body)
            self.place = f"{self.path}/{quote(str(told['id']), safe='')}"
            self.address = f"{endpoint.address}{self.place}/content"
        except EngineError as error:
            # One that it refuses never began. After an error of its own or a broken line nobody knows.
            refused = error.code is not None and error.code < HTTPStatus.INTERNAL_SERVER_ERROR
            self.over = refused or isinstance(error, NotRunningError)
            raise
        finally:
            self.answered.set()

    def made(self, endpoint: Endpoint) -> Made | None:
        if time.monotonic() < self.next:
            return None
        self.next = time.monotonic() + POLL_SECONDS
        try:
            told = ask(endpoint, self.place)
            if told["status"] in ENDED:
                self.over = True
            files = [self.fetch(endpoint, self.place)] if told["status"] == DONE else []
        except CutError:
            raise
        except EngineError:
            self.misses += 1
            if self.misses > MISSES:
                raise CutError(text("openrouter.no_word")) from None
            return None
        self.misses = 0
        if self.over:
            raise EngineError(text("openrouter.ended"))
        return Made(files, cost=client.cost_in(told)) if files else None

    def left(self) -> str:
        """What the user has to know of it when nobody waits for it any more."""
        if not self.ordered or not self.answered.wait(NUMBER_SECONDS):
            return text("openrouter.may_go_on") if self.ordered else ""
        if self.over:
            return ""
        if not self.address:
            return text("openrouter.may_go_on")
        return text("openrouter.goes_on", address=self.address)


def in_background(path: str, body: Options, fetch: Callable[[Endpoint, str], bytes], most: Any) -> Work:  # noqa: ANN401
    job = InBackground(path, body, fetch)
    return Work(job.start, job.made, nothing, most, job.left)
