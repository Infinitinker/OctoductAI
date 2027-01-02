"""The separate programs that a provider needs, run without the app's keys and never left behind.

What runs here gets none of the user's keys: the app's own settings are not in its surroundings, and a command
line, which others can read, never holds a key or a prompt. Each run has an empty folder to work in, which is
removed afterwards with whatever the program left there. That is its home too, so it finds no sign-in and no
settings of the user's, and changes none, unless the provider names another home, as for `llama-server`.
"""

import atexit
import ctypes
import math
import os
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from threading import Event

import psutil

from octoductai.contract.errors import StoppedError

# Windows lets no Ctrl+C into a wait, so a long one is made of short ones.
STEP_SECONDS = 0.2
# The system ends a program at once, or a moment later when it has much to do.
END_SECONDS = 10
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


def python_in(environment: Path) -> Path:
    """The Python of an environment that `venv` made in this folder."""
    return environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


running: dict[subprocess.Popen[bytes], Path] = {}
"""The programs that run now, each with its home."""
together: list[object] = []
"""On Windows, the job object that they are all in."""


def surroundings(kept: set[str]) -> dict[str, str]:
    """The variables of these names, and none of the others: one of them may hold a key."""
    return {name: value for name, value in os.environ.items() if name.upper() in kept}


def end(process: subprocess.Popen[bytes]) -> None:
    """End the program, and the ones it started, and wait until all of them have ended."""
    others: list[psutil.Process] = []
    with suppress(psutil.Error):
        others = psutil.Process(process.pid).children(recursive=True)
    for other in others:
        with suppress(psutil.Error):
            other.kill()
    process.kill()
    process.wait()
    psutil.wait_procs(others, timeout=END_SECONDS)


def end_with_the_app(process: subprocess.Popen[bytes]) -> None:
    """Have Windows end the program when the app ends without a word, as when its terminal is closed.

    The app holds the one handle of a job object, which ends its programs when it is closed. On Linux that
    terminal sends a signal, which `cli/signals` makes an exit.
    """
    if sys.platform == "win32":
        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateJobObjectW.restype = kernel.OpenProcess.restype = ctypes.c_void_p
        if not together:
            job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
            # `JOBOBJECT_EXTENDED_LIMIT_INFORMATION`, with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` in its flags.
            limits = bytes(16) + (0x2000).to_bytes(4, "little") + bytes(124)
            kernel.SetInformationJobObject(job, 9, limits, len(limits))
            together.append(job)
        # With the two rights that this takes, `PROCESS_SET_QUOTA` and `PROCESS_TERMINATE`.
        handle = ctypes.c_void_p(kernel.OpenProcess(0x101, 0, process.pid))
        kernel.AssignProcessToJobObject(together[0], handle)
        kernel.CloseHandle(handle)


@atexit.register
def end_all() -> None:
    """Leave none behind: one that a thread waits for does not end with Ctrl+C by itself."""
    for process, home in [*running.items()]:
        end(process)
        rmtree(home, ignore_errors=True)


@contextmanager
def started(
    home: Path, command: Sequence[str | Path], env: Mapping[str, str], out: int | None, errors: int | None
) -> Iterator[subprocess.Popen[bytes]]:
    """A program that runs while the block does; if it still does at the end of that, it is ended."""
    with subprocess.Popen(  # noqa: S603 - a list of arguments, never a shell, and none of them from an engine
        command,
        cwd=home,
        stdin=subprocess.DEVNULL,
        stdout=out,
        stderr=errors,
        env=env,
        creationflags=NO_WINDOW,
        # On Linux the terminal would send it Ctrl+C as well, and what it says of that is no help.
        start_new_session=True,
    ) as process:
        running[process] = home
        try:
            end_with_the_app(process)
            yield process
        finally:
            if process.poll() is None:
                end(process)
            del running[process]


@contextmanager
def beside(command: Sequence[str | Path], env: Mapping[str, str]) -> Iterator[subprocess.Popen[bytes]]:
    """Have a program run for as long as the block takes, in a folder of its own. What it says is lost.

    That folder is its home too, unless `env` names another.
    """
    with TemporaryDirectory(prefix="octoductai-", ignore_cleanup_errors=True) as folder:
        surrounded = {**dict.fromkeys(HOMES, folder), **env}
        with started(Path(folder), command, surrounded, subprocess.DEVNULL, subprocess.DEVNULL) as process:
            yield process


def run(  # noqa: PLR0913 - each run sets a few of them, by name
    command: Sequence[str | Path],
    *,
    env: Mapping[str, str],
    files: Mapping[str, bytes] | None = None,
    errors: int | None = subprocess.DEVNULL,
    seconds: float = math.inf,
    stop: Event | None = None,
) -> tuple[int, bytes]:
    """Run a program to its end: its exit code, and what it put out.

    Ctrl+C ends it too, and so do its time and the caller's sign to stop.

    It runs in its home, where it finds the `files`. `errors` is where what it says about itself goes, as
    `subprocess` has it: nowhere, None for the app's own standard error, or `STDOUT`.
    """
    with TemporaryDirectory(prefix="octoductai-", ignore_cleanup_errors=True) as folder:
        home = Path(folder)
        for name, content in (files or {}).items():
            (home / name).write_bytes(content)
        surrounded = {**env, **dict.fromkeys(HOMES, folder)}
        last = time.monotonic() + seconds
        with started(home, command, surrounded, subprocess.PIPE, errors) as process:
            while True:
                if stop and stop.is_set():
                    raise StoppedError
                if time.monotonic() > last:
                    raise subprocess.TimeoutExpired([*command], seconds)
                with suppress(subprocess.TimeoutExpired):
                    told, _ = process.communicate(timeout=STEP_SECONDS)
                    return process.returncode, told
