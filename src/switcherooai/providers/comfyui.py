"""ComfyUI: whether it runs, and the jobs in its queue."""

from switcherooai.providers.engine import Queue, State, ask
from switcherooai.settings import Endpoint


def status(endpoint: Endpoint) -> State:
    system = ask(endpoint, "/system_stats")["system"]
    queue = ask(endpoint, "/queue")
    jobs = Queue(running=len(queue["queue_running"]), waiting=len(queue["queue_pending"]))
    return State(system.get("comfyui_version"), queue=jobs)
