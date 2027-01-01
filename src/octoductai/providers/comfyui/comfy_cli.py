"""comfy-cli, ComfyUI's own command line: a separate program, which turns a template into a graph to run."""

from pathlib import Path

from octoductai.contract.errors import EngineError
from octoductai.contract.provider import Helper
from octoductai.programs import Environment
from octoductai.texts import text

COMFY_CLI = Environment("comfy-cli", "comfy_cli", Path(__file__).with_name("comfy-cli.txt"))
HELPER = Helper(
    COMFY_CLI.name, text("helper.comfy_cli"), COMFY_CLI.installed, COMFY_CLI.sound, COMFY_CLI.install
)


def check_installed() -> None:
    if not COMFY_CLI.installed():
        raise EngineError(text("helper.missing", name=COMFY_CLI.name))
