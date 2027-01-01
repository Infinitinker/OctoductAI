"""The graphics cards of this computer: one heavy job at a time, and the room for it.

Only this module takes the lock and unloads models. It never stops work: an engine that is busy with someone
else's makes the job end with a reason, and so does one that runs but does not tell what it does.
"""

import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from threading import Event
from urllib.parse import urlsplit

import psutil
from filelock import FileLock, Timeout

from octoductai.asking.waiting import ask_each, ask_one
from octoductai.contract.answers import Cards
from octoductai.contract.caller import Caller
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, JobError, NotRunningError, StoppedError, told_by
from octoductai.contract.provider import Load, OnCards
from octoductai.folders import lock_file
from octoductai.providers import provider_of
from octoductai.texts import text

STEP_SECONDS = 0.3
# Windows frees the lock of a program that ended a moment late, which is no reason to speak of waiting.
QUIET_SECONDS = 1
LOOK_SECONDS = 30
# Unsloth Desktop may need minutes to unload a large model.
FREE_SECONDS = 180
CANCEL_SECONDS = 10
# An engine sees a moment late that the one who asked has hung up.
SETTLE_SECONDS = 10
# What has to stay free beside a model: Unsloth Desktop ended on heavy loads with too little.
SPARE_BYTES = 4 * 1024**3


@contextmanager
def lock(caller: Caller) -> Iterator[None]:
    """Hold the lock of the cards, after the job that has it now, if there is one."""
    path = lock_file()
    held = FileLock(path)
    stopped = caller.stop.is_set
    try:
        try:
            held.acquire(timeout=QUIET_SECONDS, poll_interval=STEP_SECONDS, cancel_check=stopped)
        except Timeout:
            caller.tell(text("gpu.waiting"))
            held.acquire(poll_interval=STEP_SECONDS, cancel_check=stopped)
    except Timeout:
        raise StoppedError from None
    except OSError as error:
        raise JobError(text("gpu.no_lock", path=path, reason=error.strerror)) from None
    try:
        yield
    finally:
        held.release()


def look(engines: Mapping[Endpoint, OnCards], stop: Event) -> dict[Endpoint, Cards]:
    """What each engine that runs does with the cards; one that runs and does not tell ends the job."""
    found = {}
    answers = ask_each([*engines], lambda one: engines[one].look(one), stop, LOOK_SECONDS)
    for endpoint, told in zip(engines, answers, strict=True):
        if isinstance(told, Cards):
            found[endpoint] = told
        elif not isinstance(told, NotRunningError):
            raise JobError(text("gpu.unsure", problem=told_by(endpoint, told)))
    return found


def make_room(engines: Mapping[Endpoint, OnCards], found: Mapping[Endpoint, Cards], caller: Caller) -> None:
    """Have these engines unload what they hold, and wait until they did."""
    holding = {endpoint: engines[endpoint] for endpoint in found}
    for endpoint, cards in found.items():
        if cards.held:
            caller.tell(text("gpu.unloading", provider=endpoint.provider, held=", ".join(cards.held)))
        else:
            caller.tell(text("gpu.freeing", provider=endpoint.provider))
    # Not broken off by the sign to stop: it would go on without the lock, and unload what the next job loads.
    answers = ask_each([*holding], lambda one: holding[one].unload(one), None, FREE_SECONDS)
    for endpoint, told in zip(holding, answers, strict=True):
        if isinstance(told, EngineError):
            raise told_by(endpoint, told)
    end = time.monotonic() + FREE_SECONDS
    while left := [endpoint for endpoint, cards in look(holding, caller.stop).items() if cards.held]:
        if time.monotonic() > end:
            raise told_by(left[0], EngineError(text("gpu.not_freed")))
        time.sleep(STEP_SECONDS)


def check_memory(needed: int) -> None:
    free, needed = psutil.virtual_memory().available, needed + SPARE_BYTES
    if free < needed:
        raise JobError(
            text("gpu.no_memory", free=round(free / 1024**3, 1), needed=round(needed / 1024**3, 1))
        )


def load(
    endpoint: Endpoint,
    model: str,
    service: str,
    order: Callable[[Endpoint, str, str], Load],
    stop: Event,
) -> None:
    """Load the model as its engine says to. Whatever ends the wait, Ctrl+C too, stops the load."""
    ordered = ask_one(endpoint, lambda engine: order(engine, model, service), stop)
    check_memory(ordered.memory)
    try:
        ask_one(endpoint, ordered.start, stop)
    except BaseException:
        with suppress(EngineError):
            ask_one(endpoint, ordered.cancel, None, CANCEL_SECONDS)
        raise


def settle(endpoint: Endpoint) -> None:
    """Wait, after a stopped job, until its engine is done with it: the next job would be refused before."""
    cards = provider_of(endpoint).cards
    end = time.monotonic() + SETTLE_SECONDS
    with suppress(EngineError):
        while cards and ask_one(endpoint, cards.look, None, LOOK_SECONDS).working and time.monotonic() < end:
            time.sleep(STEP_SECONDS)


def prepare(
    endpoint: Endpoint, model: str, engines: Sequence[Endpoint], service: str, caller: Caller
) -> None:
    """Make the cards ready for the job, under the lock: only its engine uses them, with its model or none.

    The job's own model stays where it is loaded, and so do all of an engine that swaps its models by itself.
    """
    # One engine may have two addresses, such as those of localhost and 127.0.0.1.
    local = [(one, use) for one in (*engines, endpoint) if one.local and (use := provider_of(one).cards)]
    on_cards = dict({urlsplit(one.address).port: (one, use) for one, use in local}.values())
    found = look(on_cards, caller.stop)
    for engine, cards in found.items():
        if cards.working:
            raise told_by(engine, EngineError(text("engine.working")))
    provider = provider_of(endpoint)
    held = found[endpoint].held if endpoint in found else ()
    # A name shorter than the model's own does not tell which quantization is loaded.
    loaded = any(provider.same_model(model, name) and len(name) >= len(model) for name in held)
    order = provider.cards.load if provider.cards else None
    if loaded or not order:
        found.pop(endpoint, None)
    # A model that is loaded has its room already, so what may be there beside it is no matter.
    make_room(
        on_cards,
        {one: cards for one, cards in found.items() if cards.held or (cards.unsure and not loaded)},
        caller,
    )
    if loaded:
        return
    caller.tell(text("gpu.loading", model=model))
    if order:
        load(endpoint, model, service, order, caller.stop)
