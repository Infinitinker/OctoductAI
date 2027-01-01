"""comfy-cli, ComfyUI's own command line: a separate program, which turns a template into a graph to run.

It is asked for no more than that, and whether the template has paid nodes. It gets the template alone, never
a prompt: the app puts that in afterwards, and orders the job itself. Both calls only read, on this computer.
"""

import json
from pathlib import Path
from threading import Thread
from typing import Any
from urllib.parse import urlsplit

from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import Helper
from octoductai.programs import Environment
from octoductai.providers.comfyui.graph import Graph
from octoductai.texts import text

# It neither reports on its use nor looks anything up on the internet.
QUIET = {"DO_NOT_TRACK": "1", "COMFY_NO_TELEMETRY": "1", "COMFY_CLI_NO_REMOTE_REFRESH": "1"}
COMFY_CLI = Environment("comfy-cli", "comfy_cli", Path(__file__).with_name("comfy-cli.txt"), QUIET)
HELPER = Helper(
    COMFY_CLI.name, text("helper.comfy_cli"), COMFY_CLI.installed, COMFY_CLI.sound, COMFY_CLI.install
)
FILE = "template.json"


def check_installed() -> None:
    if not COMFY_CLI.installed():
        raise EngineError(text("helper.missing", name=COMFY_CLI.name))


def told(endpoint: Endpoint, template: bytes, *command: str) -> dict[str, Any]:
    """What comfy-cli says about the template; nothing when it could not do what it was asked."""
    at = urlsplit(endpoint.address)
    where = ("--host", at.hostname or "", "--port", str(at.port or 80))
    try:
        _, answer = COMFY_CLI.run(*("--json", "--where", "local"), *command, *where, files={FILE: template})
        said = json.loads(answer)
        return dict(said["data"]) if said["ok"] else {}
    except (OSError, LookupError, TypeError, ValueError):
        return {}


def convert(endpoint: Endpoint, name: str, template: object) -> Graph:
    """The template as a graph that ComfyUI runs; one that would cost money is refused."""
    content = json.dumps(template).encode()
    asked = {
        "graph": ("run", "--workflow", FILE, "--print-prompt"),
        "check": ("workflow", "validate", "--workflow", FILE),
    }
    answers: dict[str, dict[str, Any]] = {}

    def keep(part: str) -> None:
        answers[part] = told(endpoint, content, *asked[part])

    # Each call takes about two seconds to start, so both go at once; as daemons, they hold up no Ctrl+C.
    threads = [Thread(target=keep, args=(part,), daemon=True) for part in asked]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    graph, check = answers.get("graph", {}).get("prompt"), answers.get("check", {})
    if not graph or check.get("spends_credits") not in {True, False}:
        # The same look by which `setup` decides to repair it, so the advice always helps.
        if not COMFY_CLI.sound():
            raise EngineError(text("helper.broken", name=COMFY_CLI.name))
        raise EngineError(text("image.not_converted", model=name))
    if check["spends_credits"] or check.get("partner_nodes"):
        raise EngineError(text("image.paid", model=name))
    return dict(graph)
