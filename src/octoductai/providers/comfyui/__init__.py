"""ComfyUI: whether it runs, the jobs in its queue, and the memory its last ones left taken.

What it can make is in `gallery`, which reads a template as `page` lays it open. `filling` fills one in by
what `values` lets be set, and
`running` has it made. `comfy_cli` turns a template into the graph that `graph` cuts down to one of the
`results`, and that `fields` reads.
"""

import time

from octoductai.asking.http import ask, order
from octoductai.contract.answers import Cards, Queue, State
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import OnCards, Provider
from octoductai.providers.comfyui.comfy_cli import HELPER
from octoductai.providers.comfyui.filling import make, settings
from octoductai.providers.comfyui.gallery import find, models
from octoductai.texts import text

# PyTorch keeps a little memory even with no model loaded.
KEPT_BYTES = 512 * 1024**2
# The memory comes free in steps, with up to half a second between two.
SETTLED_SECONDS = 1.0
SETTLE_SECONDS = 30
STEP_SECONDS = 0.1


def queue(endpoint: Endpoint) -> Queue:
    jobs = ask(endpoint, "/queue")
    return Queue(running=len(jobs["queue_running"]), waiting=len(jobs["queue_pending"]))


def status(endpoint: Endpoint) -> State:
    system = ask(endpoint, "/system_stats")["system"]
    return State(system.get("comfyui_version"), queue=queue(endpoint))


def cards(endpoint: Endpoint) -> Cards:
    devices = ask(endpoint, "/system_stats")["devices"]
    held = tuple(device["name"] for device in devices if device["torch_vram_total"] > KEPT_BYTES)
    # ComfyUI loads most models in a way of its own, and PyTorch's count, all that it tells, leaves them out.
    return Cards(working=queue(endpoint) != Queue(0, 0), held=held, unsure=True)


def free_bytes(endpoint: Endpoint) -> int:
    return sum(device["vram_free"] for device in ask(endpoint, "/system_stats")["devices"])


def unload(endpoint: Endpoint) -> None:
    """Free the memory, unless a job came meanwhile, and wait until no more of it comes free."""
    if queue(endpoint) != Queue(0, 0):
        raise EngineError(text("engine.working"))
    order(endpoint, "/free", {"unload_models": True, "free_memory": True})
    most, grew = free_bytes(endpoint), time.monotonic()
    end = grew + SETTLE_SECONDS
    while (now := time.monotonic()) < end and now - grew < SETTLED_SECONDS:
        time.sleep(STEP_SECONDS)
        if (free := free_bytes(endpoint)) > most:
            most, grew = free, time.monotonic()


PROVIDER = Provider(
    "comfyui", status, models, find, make=make, settings=settings, cards=OnCards(cards, unload), helper=HELPER
)
