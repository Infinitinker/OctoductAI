"""The ways to wait for engines: many at once, one, and an answer in pieces.

None of them holds up Ctrl+C, nor the caller's sign to stop, which ends each with `StoppedError`. None in its
place is for what has to be done whatever happens.
"""

import math
import time
from collections.abc import Callable, Generator, Sequence
from contextlib import suppress
from functools import partial
from threading import Event, Thread

from octoductai.asking.http import unknown_answer
from octoductai.contract.caller import Caller
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, NotRunningError, StoppedError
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


def at_once[T](
    calls: Sequence[Callable[[], T]], stop: Event | None, seconds: float = math.inf
) -> dict[int, T]:
    """What the calls give, by their place, all made at the same time; one that takes longer is left out.

    The threads are daemons, so nothing has to wait for a slow one. An error in one is
    raised here, as if there were no threads.
    """
    given: dict[int, T] = {}
    faults: list[Exception] = []

    def keep(place: int) -> None:
        try:
            given[place] = calls[place]()
        except Exception as fault:  # noqa: BLE001 - raised below
            faults.append(fault)

    if stop and stop.is_set():
        raise StoppedError
    threads = [Thread(target=keep, args=(place,), daemon=True) for place in range(len(calls))]
    for thread in threads:
        thread.start()
    end = time.monotonic() + seconds
    for thread in threads:
        while thread.is_alive() and (left := end - time.monotonic()) > 0:
            thread.join(min(left, WAIT_STEP_SECONDS))
            if stop and stop.is_set():
                raise StoppedError
    # What is stopped may end by itself a moment before it is looked at, with an error of its own.
    if stop and stop.is_set():
        raise StoppedError
    if faults:
        raise faults[0]
    # A copy, since one that is late may still come.
    return given.copy()


def ask_each[T](
    endpoints: Sequence[Endpoint], question: Callable[[Endpoint], T], stop: Event | None, seconds: float
) -> list[T | EngineError]:
    """Every endpoint's answer, in their order, all asked at the same time; one that takes longer has none.

    An error that `answer` does not know is a fault of the app, and comes out as what it is.
    """
    told = at_once([partial(answer, endpoint, question) for endpoint in endpoints], stop, seconds)
    return [
        told[place] if place in told else EngineError(text("engine.timed_out", seconds=seconds))
        for place in range(len(endpoints))
    ]


def ask_one[T](
    endpoint: Endpoint, question: Callable[[Endpoint], T], stop: Event | None, seconds: float = math.inf
) -> T:
    """The endpoint's answer, or its error raised."""
    [told] = ask_each([endpoint], question, stop, seconds)
    if isinstance(told, EngineError):
        raise told
    return told


def call_off(endpoint: Endpoint, cancel: Callable[[Endpoint], None], seconds: float, caller: Caller) -> None:
    """Have the engine stop what it was ordered to do, and tell the caller when it may go on all the same.

    What ended the work comes out of it, so an error of the stop itself is told and not raised. One that does
    not run any more has nothing to stop.
    """
    try:
        ask_one(endpoint, cancel, None, seconds)
    except NotRunningError:
        return
    except EngineError:
        caller.tell(text("engine.not_stopped", provider=endpoint.provider))
    except BaseException:
        # A second Ctrl+C, which ends the wait for the stop.
        caller.tell(text("engine.not_stopped", provider=endpoint.provider))
        raise


def as_it_comes[T](endpoint: Endpoint, source: Generator[T], stop: Event) -> Generator[T]:
    """The endpoint's answer in pieces. However the wait for them ends, the source is closed.

    Ctrl+C may come while a thread is being started, and Python then keeps that thread, with the source in
    it, until its very end. A source that is only closed there finds its modules gone, and complains of it.
    """
    try:
        while (piece := ask_one(endpoint, lambda _: next(source, None), stop)) is not None:
            yield piece
    finally:
        # One that a thread still waits for cannot be closed from here, and ends with that thread.
        with suppress(ValueError):
            source.close()
