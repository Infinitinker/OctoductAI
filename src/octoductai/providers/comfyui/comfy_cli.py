"""comfy-cli, ComfyUI's own command line: a separate program, which turns a template into a graph to run.

It is asked for no more than that, and whether the template has paid nodes. It gets the template alone, never
a prompt: the app puts that in afterwards, and orders the job itself. Both calls only read, on this computer.
"""

import json
from functools import partial
from pathlib import Path
from threading import Event
from typing import Any
from urllib.parse import urlsplit

from octoductai.asking.waiting import at_once
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import Helper
from octoductai.environments import Environment
from octoductai.providers.comfyui.graph import Graph
from octoductai.texts import text

# It neither reports on its use nor looks anything up on the internet.
QUIET = {"DO_NOT_TRACK": "1", "COMFY_NO_TELEMETRY": "1", "COMFY_CLI_NO_REMOTE_REFRESH": "1"}
COMFY_CLI = Environment("comfy-cli", "comfy_cli", Path(__file__).with_name("comfy-cli.txt"), QUIET)
HELPER = Helper(
    COMFY_CLI.name, text("helper.comfy_cli"), COMFY_CLI.installed, COMFY_CLI.sound, COMFY_CLI.install
)
FILE = "template.json"
# It takes two or three seconds, and a cold start on a slow disk many more.
CONVERT_SECONDS = 120


def check_installed() -> None:
    if not COMFY_CLI.installed():
        raise EngineError(text("helper.missing", name=COMFY_CLI.name))


def told(endpoint: Endpoint, template: bytes, stop: Event, *command: str) -> dict[str, Any]:
    """What comfy-cli says about the template; nothing when it could not do what it was asked."""
    at = urlsplit(endpoint.address)
    where = ("--host", at.hostname or "", "--port", str(at.port or 80))
    try:
        _, answer = COMFY_CLI.run(
            *("--json", "--where", "local"),
            *command,
            *where,
            files={FILE: template},
            seconds=CONVERT_SECONDS,
            stop=stop,
        )
        # It also answers where something is wrong in a part that may never run, such as a missing file.
        return dict(json.loads(answer)["data"])
    except (OSError, LookupError, TypeError, ValueError):
        return {}


def convert(endpoint: Endpoint, name: str, template: object, stop: Event) -> Graph:
    """The template as a graph that ComfyUI runs; one that would cost money is refused."""
    asked = partial(told, endpoint, json.dumps(template).encode(), stop)
    # Each call takes about two seconds to start, so both go at once.
    calls = (
        partial(asked, "run", "--workflow", FILE, "--print-prompt"),
        partial(asked, "workflow", "validate", "--workflow", FILE),
    )
    with COMFY_CLI.held(CONVERT_SECONDS, stop):
        # An install that held it until now may have ended without one.
        check_installed()
        # Each looks at the sign to stop, so none is left running when the environment is free again.
        answers = at_once(calls, None)
        graph, check = answers[0].get("prompt") or {}, answers[1]
        converted = bool(graph) and check.get("spends_credits") in {True, False}
        # The same look by which `setup` decides to repair it, so the advice always helps.
        if not converted and not COMFY_CLI.sound():
            raise EngineError(text("helper.broken", name=COMFY_CLI.name))
    if not converted:
        raise EngineError(text("comfyui.not_converted", model=name))
    if check["spends_credits"] or check.get("partner_nodes"):
        raise EngineError(text("comfyui.paid", model=name))
    return dict(graph)
