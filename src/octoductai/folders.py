r"""Where the app's own files are on each system, who else can read them, and the lock of the cards.

The folders are named after the running instance (`app_name`), so that work from source and tests never touch
the installed app's files: `%LOCALAPPDATA%\<name>` on Windows, for everything. On Linux the settings are in
`~/.config/<name>` and what the app installs for itself in `~/.local/share/<name>`, or where
`XDG_CONFIG_HOME` and `XDG_DATA_HOME` point. The lock is in the system's temporary folder, one for every
instance, since they share the graphics cards.
"""

import os
import sys
import tempfile
from pathlib import Path

from platformdirs import user_config_path, user_data_path

NAME = "OctoductAI"
# The end-to-end tests set it to the folder that holds their own `OctoductAI E2E`.
E2E_KEY = "OCTODUCTAI_E2E"
# The line of the project's own pyproject.toml that no other project has.
PROJECT_LINE = 'name = "octoductai"'


def from_checkout() -> bool:
    """Whether the app runs from the project's checkout, as `src/octoductai` below its `pyproject.toml`.

    An installed package lies elsewhere, or in the folder `src` of another project.
    """
    above = Path(__file__).resolve().parents[1]
    project = above.parent / "pyproject.toml"
    return (
        above.name == "src"
        and project.is_file()
        and PROJECT_LINE in project.read_text(encoding="utf-8", errors="replace").splitlines()
    )


def e2e_folder() -> str:
    """The end-to-end tests' folder, "" outside them; the installed app ignores the variable."""
    return os.environ.get(E2E_KEY, "") if from_checkout() else ""


def app_name() -> str:
    """The name of the running instance: the installed app, the one run from source, or the tests' one."""
    if not from_checkout():
        return NAME
    return f"{NAME} E2E" if e2e_folder() else f"{NAME} Dev"


def settings_dir() -> Path:
    if folder := e2e_folder():
        return Path(folder) / app_name()
    return user_config_path(app_name(), appauthor=False)


def data_dir() -> Path:
    """Where the helpers are installed."""
    if folder := e2e_folder():
        return Path(folder) / app_name()
    return user_data_path(app_name(), appauthor=False)


def env_file() -> Path:
    return settings_dir() / ".env"


def lock_file() -> Path:
    """The file that a heavy job locks; on Linux, where users share the folder, each has their own."""
    name = "octoductai.lock"
    if sys.platform != "win32":
        name = f"octoductai-{os.getuid()}.lock"
    return Path(e2e_folder() or tempfile.gettempdir()) / name


def others_can_read(path: Path) -> bool:
    """Whether the file's mode lets others in; on Windows the rights of the folder keep them out."""
    return sys.platform != "win32" and bool(path.stat().st_mode & 0o077)
