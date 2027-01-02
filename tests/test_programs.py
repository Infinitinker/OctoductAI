"""programs: one that gets nothing of the app, and leaves nothing behind."""

import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import psutil
import pytest
from stand_in_engine import LOCAL_KEY

from octoductai import programs
from octoductai.programs import run

# Notes its home in a file, then goes on for a minute.
LONG = """
import pathlib, sys, time
begun = pathlib.Path(sys.argv[1])
begun.with_suffix(".new").write_text(str(pathlib.Path.cwd()), encoding="utf-8")
begun.with_suffix(".new").rename(begun)
time.sleep(60)
"""
# Ends while a thread still waits for such a program.
ENDING = """
import pathlib, sys, threading, time
from octoductai import programs
command = [sys.executable, "-I", "-c", *sys.argv[1:]]
env = programs.surroundings(programs.KEPT)
threading.Thread(target=lambda: programs.run(command, env=env), daemon=True).start()
while not pathlib.Path(sys.argv[2]).exists():
    time.sleep(0.05)
"""


def python(code: str, *arguments: str, files: dict[str, bytes] | None = None) -> tuple[int, bytes]:
    env = programs.surroundings(programs.KEPT)
    return run([sys.executable, "-I", "-c", code, *arguments], env=env, files=files)


def test_a_program_gets_its_files_and_an_empty_home_that_is_gone_afterwards() -> None:
    code = (
        "import os, pathlib; print(pathlib.Path.home()); print(sorted(os.listdir()));"
        "pathlib.Path('left').write_text('x')"
    )
    done, told = python(code, files={"given.txt": b"words"})
    home, listed = told.decode().splitlines()
    assert (done, listed) == (0, "['given.txt']")
    assert home != os.path.expanduser("~")  # noqa: PTH111 - as the system tells it
    assert not Path(home).exists()
    assert not programs.running


def test_no_variable_of_the_app_reaches_a_program(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COMFY_API_KEY", LOCAL_KEY)
    _, told = python("import os; print(dict(os.environ))")
    assert LOCAL_KEY not in told.decode()


def test_ctrl_c_ends_the_program_too(tmp_path: Path, interrupt: Callable[[Callable[[], bool]], None]) -> None:
    begun = tmp_path / "begun"
    interrupt(begun.exists)
    start = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        python(LONG, str(begun))
    assert time.monotonic() - start < 30
    assert not programs.running
    assert not Path(begun.read_text(encoding="utf-8")).exists()


def test_the_end_of_the_app_ends_what_a_thread_waits_for(tmp_path: Path) -> None:
    begun = tmp_path / "begun"
    start = time.monotonic()
    subprocess.run([sys.executable, "-P", "-c", ENDING, LONG, begun], check=True, timeout=50)
    assert time.monotonic() - start < 30
    assert not Path(begun.read_text(encoding="utf-8")).exists()


@pytest.mark.skipif(sys.platform != "win32", reason="on Linux a terminal that closes sends a signal")
def test_an_app_that_is_killed_takes_its_programs_with_it(tmp_path: Path) -> None:
    code = ENDING + "import os\n[process] = programs.running\nprint(process.pid, flush=True)\nos._exit(3)\n"
    app = [sys.executable, "-P", "-c", code, LONG, str(tmp_path / "begun")]
    done = subprocess.run(app, check=False, capture_output=True, timeout=50)
    assert done.returncode == 3
    end = time.monotonic() + 10
    while psutil.pid_exists(int(done.stdout)) and time.monotonic() < end:
        time.sleep(0.05)
    assert not psutil.pid_exists(int(done.stdout))
