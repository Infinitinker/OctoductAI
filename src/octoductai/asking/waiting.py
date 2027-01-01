"""The ways to wait for engines: many at once, one, and an answer in pieces, none of which holds up Ctrl+C."""

import math
import time
from collections.abc import Callable, Iterator, Sequence
from threading import Thread

from octoductai.asking.http import unknown_answer
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.texts import text

# Windows lets no Ctrl+C into a wait, so a long one is made of short ones.
WAIT_STEP_SECONDS = 0.2


def answer[T](endpoint: Endpoint, question: Callable[[Endpoint], T]) -> T | EngineError:
    """The endpoint's answer, or what went wrong, so that one engine never stops the others."""
    try:
        return question(endpoint)
    except EngineError as error:
        return error
    except (ArithmeticError, AttributeError, LookupError, TypeError, ValueError):
        # JSON of another shape than this provider's: most often another program at the address.
        return unknown_answer(endpoint)


def ask_each[T](
    endpoints: Sequence[Endpoint], question: Callable[[Endpoint], T], seconds: float
) -> list[T | EngineError]:
    """Every endpoint's answer, in their order, all asked at the same time; one that takes longer has none.

    The threads are daemons, so neither a slow engine nor Ctrl+C has to wait for them. An error that `answer`
    does not know is a fault of the app: it is raised here, as if there were no threads.
    """
    answers: dict[Endpoint, T | EngineError] = {}
    faults: list[Exception] = []

    def keep(endpoint: Endpoint) -> None:
        try:
            answers[endpoint] = answer(endpoint, question)
        except Exception as fault:  # noqa: BLE001 - raised below
            faults.append(fault)

    threads = [Thread(target=keep, args=(endpoint,), daemon=True) for endpoint in endpoints]
    for thread in threads:
        thread.start()
    end = time.monotonic() + seconds
    for thread in threads:
        while thread.is_alive() and (left := end - time.monotonic()) > 0:
            thread.join(min(left, WAIT_STEP_SECONDS))
    if faults:
        raise faults[0]
    # A copy, since one that is late may still come.
    told = answers.copy()
    return [
        told[endpoint] if endpoint in told else EngineError(text("engine.timed_out", seconds=seconds))
        for endpoint in endpoints
    ]


def ask_one[T](endpoint: Endpoint, question: Callable[[Endpoint], T], seconds: float = math.inf) -> T:
    """The endpoint's answer, or its error raised; Ctrl+C ends the wait at once."""
    [told] = ask_each([endpoint], question, seconds)
    if isinstance(told, EngineError):
        raise told
    return told


def as_it_comes[T](endpoint: Endpoint, source: Iterator[T]) -> Iterator[T]:
    """The endpoint's answer in pieces; Ctrl+C ends the wait for the next one at once."""
    while (piece := ask_one(endpoint, lambda _: next(source, None))) is not None:
        yield piece
