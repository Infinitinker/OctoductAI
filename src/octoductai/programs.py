"""The separate programs that a provider needs: each in a Python environment of its own, installed and run.

An environment is whole when its last file is there: the one that names the list of packages it was made
from, which is written when everything else is done. What runs here gets no key and no prompt: the app's own
settings are not in its surroundings, and a command line, which others can read, never holds either. Each run
has an empty folder as its home, which is removed afterwards with whatever the program left there, so it finds
no sign-in and no settings of the user's, and changes none.
"""

import atexit
import math
import os
import subprocess
import sys
import sysconfig
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from functools import cached_property
from hashlib import sha256
from importlib.metadata import distributions
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from threading import Event

import psutil
from filelock import FileLock, Timeout

from octoductai.contract.errors import JobError, StoppedError
from octoductai.folders import data_dir
from octoductai.texts import text

# Windows lets no Ctrl+C into a wait, so a long one is made of short ones.
STEP_SECONDS = 0.2
# A start takes two or three seconds, and a cold one on a slow disk many more.
START_SECONDS = 60
# For each of the two steps of an install, the download of tens of megabytes too.
INSTALL_SECONDS = 30 * 60
# Without it, a program for the terminal opens a window when the app itself has none.
NO_WINDOW = 0
if sys.platform == "win32":
    NO_WINDOW = subprocess.CREATE_NO_WINDOW
# What a program needs of the app's own surroundings to start, and an install to reach the network.
KEPT = {
    *("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PROGRAMDATA"),
    *("LANG", "LC_ALL", "LD_LIBRARY_PATH"),
}
HOMES = ("HOME", "USERPROFILE", "TEMP", "TMP", "TMPDIR")
NETWORK = {"HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR"}


class TooSlowError(JobError):
    """A helper did not end in its time, so it was ended."""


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


@dataclass(frozen=True)
class Environment:
    """A program from PyPI with all it brings, at the versions and with the checksums of a list."""

    name: str
    module: str
    """What Python runs as the program."""
    pins: Path
    env: Mapping[str, str] = field(default_factory=dict)
    """The variables that every run of it gets."""

    @property
    def folder(self) -> Path:
        return data_dir() / self.name

    @property
    def python(self) -> Path:
        return self.folder / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")

    @property
    def mark(self) -> Path:
        """The last file of an environment that is whole."""
        return self.folder / "installed.txt"

    @cached_property
    def made_from(self) -> str:
        """What the mark holds: the checksum of the list, and the Python that it was installed for."""
        return f"{sha256(self.pins.read_bytes()).hexdigest()} {sysconfig.get_python_version()}"

    def installed(self) -> bool:
        """Whether an install from this very list came to its end here."""
        with suppress(OSError):
            return self.mark.read_text(encoding="utf-8") == self.made_from
        return False

    @contextmanager
    def held(self, seconds: float, stop: Event | None = None) -> Iterator[None]:
        """Keep the environment for an install or for a use, so that neither takes it from under the other."""
        path = self.folder.with_suffix(".lock")
        lock = FileLock(path)
        try:
            lock.acquire(
                timeout=seconds, poll_interval=STEP_SECONDS, cancel_check=stop.is_set if stop else None
            )
        except Timeout:
            if stop and stop.is_set():
                raise StoppedError from None
            raise JobError(text("helper.in_use", name=self.name)) from None
        except OSError as error:
            raise JobError(text("helper.no_lock", path=path, name=self.name, reason=error.strerror)) from None
        try:
            yield
        finally:
            lock.release()

    def sound(self) -> bool:
        """Whether it is installed, has every file it came with, and starts; `TooSlowError` if it hangs."""
        if not self.installed():
            return False
        base = {"base": str(self.folder), "platbase": str(self.folder)}
        packages = distributions(path=[sysconfig.get_path("purelib", "venv", base)])
        if not all(Path(str(file.locate())).exists() for package in packages for file in package.files or ()):
            return False
        try:
            return self.run("--version", seconds=START_SECONDS)[0] == 0
        except OSError:
            return False

    def install(self) -> None:
        """Make the environment anew, unless another install has just done it."""
        try:
            self.folder.parent.mkdir(parents=True, exist_ok=True)
            with self.held(INSTALL_SECONDS):
                with suppress(TooSlowError):
                    if self.sound():
                        return
                self.make()
        except subprocess.TimeoutExpired:
            minutes = INSTALL_SECONDS // 60
            raise JobError(text("helper.install_too_slow", name=self.name, minutes=minutes)) from None
        except OSError as error:
            reason = error.strerror
            raise JobError(
                text("helper.not_written", name=self.name, path=self.folder, reason=reason)
            ) from None

    def make(self) -> None:
        """Make the environment from the list alone. One that breaks off is removed."""
        try:
            self.remove()
            self.fill()
        except BaseException:
            # What could not be written may not let itself be removed either.
            with suppress(OSError):
                self.remove()
            raise

    def fill(self) -> None:
        env = surroundings(KEPT | NETWORK)
        venv: list[str | Path] = [sys.executable, "-I", "-m", "venv", self.folder]
        made, _ = run(venv, env=env, shown=True, seconds=INSTALL_SECONDS)
        if made != 0:
            raise JobError(text("helper.no_environment", name=self.name))
        # Only what the list names, as built files, so that nothing of a package runs during the install. What
        # was downloaded is not kept: it would stay when the app is removed.
        pip = ["-I", "-m", "pip", "--isolated", "--quiet", "--disable-pip-version-check", "--no-input"]
        chosen = ["--no-cache-dir", "--no-deps", "--require-hashes", "--only-binary", ":all:", "-r"]
        install: list[str | Path] = [self.python, *pip, "install", *chosen, self.pins]
        done, _ = run(install, env=env, shown=True, seconds=INSTALL_SECONDS)
        if done != 0:
            raise JobError(text("helper.not_installed", name=self.name))
        self.mark.write_text(self.made_from, encoding="utf-8")
        if not self.sound():
            raise JobError(text("helper.not_sound", name=self.name))

    def remove(self) -> None:
        """Take the environment away, its mark first, so that what may stay never counts as whole."""
        with suppress(FileNotFoundError):
            self.mark.unlink()
        if self.folder.exists():
            rmtree(self.folder, ignore_errors=True)

    def run(
        self,
        *arguments: str,
        files: Mapping[str, bytes] | None = None,
        seconds: float = math.inf,
        stop: Event | None = None,
    ) -> tuple[int, bytes]:
        """Run the program, with these files in its home: its exit code, and what it put out."""
        command: list[str | Path] = [self.python, "-I", "-X", "utf8", "-m", self.module, *arguments]
        env = {**surroundings(KEPT), **self.env}
        try:
            return run(command, env=env, files=files, seconds=seconds, stop=stop)
        except subprocess.TimeoutExpired:
            raise TooSlowError(text("helper.hangs", name=self.name, seconds=seconds)) from None
