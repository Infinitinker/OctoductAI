"""ComfyUI: whether it runs, the jobs in its queue, and the memory its last ones left taken."""

from switcherooai.asking.http import ask, order
from switcherooai.contract.answers import Cards, Queue, State
from switcherooai.contract.endpoint import Endpoint
from switcherooai.contract.errors import EngineError
from switcherooai.contract.provider import OnCards, Provider
from switcherooai.texts import text

# PyTorch keeps a little memory even with no model loaded.
KEPT_BYTES = 512 * 1024**2


def queue(endpoint: Endpoint) -> Queue:
    jobs = ask(endpoint, "/queue")
    return Queue(running=len(jobs["queue_running"]), waiting=len(jobs["queue_pending"]))


def status(endpoint: Endpoint) -> State:
    system = ask(endpoint, "/system_stats")["system"]
    return State(system.get("comfyui_version"), queue=queue(endpoint))


def cards(endpoint: Endpoint) -> Cards:
    devices = ask(endpoint, "/system_stats")["devices"]
    held = tuple(device["name"] for device in devices if device["torch_vram_total"] > KEPT_BYTES)
    return Cards(working=queue(endpoint) != Queue(0, 0), held=held)


def unload(endpoint: Endpoint) -> None:
    """Free the memory, unless a job came meanwhile. The answer comes before the memory is free."""
    if queue(endpoint) != Queue(0, 0):
        raise EngineError(text("engine.working"))
    order(endpoint, "/free", {"unload_models": True, "free_memory": True})


PROVIDER = Provider("comfyui", status, cards=OnCards(cards, unload))
