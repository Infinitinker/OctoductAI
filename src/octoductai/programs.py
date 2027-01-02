"""The separate programs that a provider needs, run without the app's keys and never left behind.

What runs here gets no key and no prompt: the app's own settings are not in its surroundings, and a command
line, which others can read, never holds either. Each run has an empty folder as its home, which is removed
afterwards with whatever the program left there, so it finds no sign-in and no settings of the user's, and
changes none.
"""

import atexit
import math
import os
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from threading import Event

import psutil

from octoductai.contract.errors import StoppedError

# Windows lets no Ctrl+C into a wait, so a long one is made of short ones.
STEP_SECONDS = 0.2
# Without it, a program for the terminal opens a window when the app itself has none.
NO_WINDOW = 0
if sys.platform == "win32":
    NO_WINDOW = subprocess.CREATE_NO_WINDOW
# What a program needs of the app's own surroundings to start.
KEPT = {
    *("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PROGRAMDATA"),
    *("LANG", "LC_ALL", "LD_LIBRARY_PATH"),
}
HOMES = ("HOME", "USERPROFILE", "TEMP", "TMP", "TMPDIR")


running: dict[subprocess.Popen[bytes], Path] = {}
"""The programs that run now, each with its home."""


def surroundings(kept: set[str]) -> dict[str, str]:
    """The variables of these names, and none of the others: one of them may hold a key."""
    return {name: value for name, value in os.environ.items() if name.upper() in kept}


def end(process: subprocess.Popen[bytes]) -> None:
    """End the program, and the ones it started."""
    with suppress(psutil.Error):
        for started in psutil.Process(process.pid).children(recursive=True):
            with suppress(psutil.Error):
                started.kill()
    process.kill()
    process.wait()


@atexit.register
def end_all() -> None:
    """Leave none behind: one that a thread waits for does not end with Ctrl+C by itself."""
    for process, home in [*running.items()]:
        end(process)
        rmtree(home, ignore_errors=True)


def run(  # noqa: PLR0913 - each run sets a few of them, by name
    command: Sequence[str | Path],
    *,
    env: Mapping[str, str],
    files: Mapping[str, bytes] | None = None,
    shown: bool = False,
    seconds: float = math.inf,
    stop: Event | None = None,
) -> tuple[int, bytes]:
    """Run a program to its end: its exit code, and what it put out.

    Ctrl+C ends it too, and so do its time and the caller's sign to stop.

    It runs in its home, where it finds the `files`. What it says about itself is lost, unless `shown`.
    """
    with TemporaryDirectory(prefix="octoductai-", ignore_cleanup_errors=True) as folder:
        home = Path(folder)
        for name, content in (files or {}).items():
            (home / name).write_bytes(content)
        surrounded = {**env, **dict.fromkeys(HOMES, folder)}
        return run_in(home, command, surrounded, shown=shown, seconds=seconds, stop=stop)


def run_in(  # noqa: PLR0913 - as in `run`
    home: Path,
    command: Sequence[str | Path],
    env: Mapping[str, str],
    *,
    shown: bool,
    seconds: float,
    stop: Event | None,
) -> tuple[int, bytes]:
    with subprocess.Popen(  # noqa: S603 - a list of arguments, never a shell, and none of them from an engine
        command,
        cwd=home,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=None if shown else subprocess.DEVNULL,
        env=env,
        creationflags=NO_WINDOW,
        # On Linux the terminal would send it Ctrl+C as well, and what it says of that is no help.
        start_new_session=True,
    ) as process:
        running[process] = home
        last = time.monotonic() + seconds
        try:
            while True:
                if stop and stop.is_set():
                    raise StoppedError  # noqa: TRY301 - ended below
                if time.monotonic() > last:
                    raise subprocess.TimeoutExpired([*command], seconds)  # noqa: TRY301 - ended below
                with suppress(subprocess.TimeoutExpired):
                    told, _ = process.communicate(timeout=STEP_SECONDS)
                    return process.returncode, told
        except BaseException:
            end(process)
            raise
        finally:
            del running[process]
