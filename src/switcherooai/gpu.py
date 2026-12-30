"""The graphics cards of this computer: one heavy job at a time, and the room for it.

Only this module takes the lock and unloads models. It never stops work: an engine that is busy with someone
else's makes the job end with a reason, and so does one that runs but does not tell what it does.
"""

import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from urllib.parse import urlsplit

import psutil
from filelock import FileLock, Timeout

from switcherooai.asking.waiting import ask_each, ask_one
from switcherooai.contract.answers import Cards
from switcherooai.contract.endpoint import Endpoint
from switcherooai.contract.errors import EngineError, JobError, NotRunningError, told_by
from switcherooai.contract.provider import Load, OnCards
from switcherooai.folders import lock_file
from switcherooai.logs import log
from switcherooai.providers import provider_of
from switcherooai.texts import text

STEP_SECONDS = 0.3
# Windows frees the lock of a program that ended a moment late, which is no reason to speak of waiting.
QUIET_SECONDS = 1
LOOK_SECONDS = 30
# Unsloth Desktop may need minutes to unload a large model.
FREE_SECONDS = 180
CANCEL_SECONDS = 10
# What has to stay free beside a model: Unsloth Desktop ended on heavy loads with too little.
SPARE_BYTES = 4 * 1024**3


@contextmanager
def lock() -> Iterator[None]:
    """Hold the lock of the cards, after the job that has it now, if there is one."""
    path = lock_file()
    held = FileLock(path)
    try:
        try:
            held.acquire(timeout=QUIET_SECONDS, poll_interval=STEP_SECONDS)
        except Timeout:
            log.info(text("gpu.waiting"))
            held.acquire(poll_interval=STEP_SECONDS)
    except OSError as error:
        raise JobError(text("gpu.no_lock", path=path, reason=error.strerror)) from None
    try:
        yield
    finally:
        held.release()


def look(engines: Mapping[Endpoint, OnCards]) -> dict[Endpoint, Cards]:
    """What each engine that runs does with the cards; one that runs and does not tell ends the job."""
    found = {}
    answers = ask_each([*engines], lambda one: engines[one].look(one), LOOK_SECONDS)
    for endpoint, told in zip(engines, answers, strict=True):
        if isinstance(told, Cards):
            found[endpoint] = told
        elif not isinstance(told, NotRunningError):
            raise JobError(text("gpu.unsure", problem=told_by(endpoint, told)))
    return found


def make_room(engines: Mapping[Endpoint, OnCards], found: Mapping[Endpoint, Cards]) -> None:
    """Have the engines that were found to hold something unload it, and wait until they did."""
    holding = {endpoint: engines[endpoint] for endpoint, cards in found.items() if cards.held}
    for endpoint in holding:
        log.info(text("gpu.unloading", provider=endpoint.provider, held=", ".join(found[endpoint].held)))
    answers = ask_each([*holding], lambda one: holding[one].unload(one), FREE_SECONDS)
    for endpoint, told in zip(holding, answers, strict=True):
        if isinstance(told, EngineError):
            raise told_by(endpoint, told)
    end = time.monotonic() + FREE_SECONDS
    while left := [endpoint for endpoint, cards in look(holding).items() if cards.held]:
        if time.monotonic() > end:
            raise told_by(left[0], EngineError(text("gpu.not_freed")))
        time.sleep(STEP_SECONDS)


def check_memory(needed: int) -> None:
    free, needed = psutil.virtual_memory().available, needed + SPARE_BYTES
    if free < needed:
        raise JobError(
            text("gpu.no_memory", free=round(free / 1024**3, 1), needed=round(needed / 1024**3, 1))
        )


def load(endpoint: Endpoint, model: str, service: str, order: Callable[[Endpoint, str, str], Load]) -> None:
    """Load the model as its engine says to; Ctrl+C stops the load."""
    ordered = ask_one(endpoint, lambda engine: order(engine, model, service))
    check_memory(ordered.memory)
    try:
        ask_one(endpoint, ordered.start)
    except KeyboardInterrupt:
        with suppress(EngineError):
            ask_one(endpoint, ordered.cancel, CANCEL_SECONDS)
        raise


def prepare(endpoint: Endpoint, model: str, engines: Sequence[Endpoint], service: str) -> None:
    """Make the cards ready for the job, under the lock: only its engine uses them, with its model or none.

    The job's own model stays where it is loaded, and so do all of an engine that swaps its models by itself.
    """
    # One engine may have two addresses, such as those of localhost and 127.0.0.1.
    local = [(one, use) for one in (*engines, endpoint) if one.local and (use := provider_of(one).cards)]
    on_cards = dict({urlsplit(one.address).port: (one, use) for one, use in local}.values())
    found = look(on_cards)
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
    make_room(on_cards, found)
    if loaded:
        return
    log.info(text("gpu.loading", model=model))
    if order:
        load(endpoint, model, service, order)
