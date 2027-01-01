"""programs: an environment that is whole or not there, and a program that leaves nothing behind."""

import os
import subprocess
import sys
import time
import venv
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Thread

import pytest
from stand_in_engine import LOCAL_KEY

from octoductai import programs
from octoductai.contract.errors import JobError
from octoductai.folders import data_dir
from octoductai.programs import Environment, run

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


@pytest.fixture
def helper(tmp_path: Path) -> Environment:
    """A program whose list names no package, so that its install needs no network."""
    pins = tmp_path / "pins.txt"
    pins.write_text("# nothing\n", encoding="utf-8")
    return Environment("helper", "this", pins)


def make_quickly(helper: Environment) -> None:
    """What an install comes to, without the seconds that pip takes."""
    venv.create(helper.folder, with_pip=False)
    helper.mark.write_text(helper.made_from, encoding="utf-8")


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


def test_an_install_makes_it_whole_until_its_list_changes(helper: Environment) -> None:
    older = helper.folder / "older"
    older.mkdir(parents=True)
    assert not helper.installed()
    helper.install()
    assert helper.folder == data_dir() / "helper"
    assert helper.installed()
    assert helper.sound()
    assert not older.exists()
    pins = helper.pins.with_name("newer.txt")
    pins.write_text("# another list\n", encoding="utf-8")
    newer = Environment(helper.name, helper.module, pins)
    assert not newer.installed()
    assert not newer.sound()
    # One that has lost a file counts as whole at a quick look alone.
    helper.python.unlink()
    assert helper.installed()
    assert not helper.sound()


@pytest.mark.parametrize(
    ("list_of_packages", "module", "wrong"),
    [
        ("made-up-package==1.0", "this", "its download did not end as it should"),
        ("# nothing", "no_such_module", "does not start"),
    ],
)
def test_an_install_that_breaks_off_leaves_nothing(
    tmp_path: Path, list_of_packages: str, module: str, wrong: str
) -> None:
    pins = tmp_path / "pins.txt"
    # Without a checksum, pip refuses a package before it asks anyone for it.
    pins.write_text(f"{list_of_packages}\n", encoding="utf-8")
    helper = Environment("helper", module, pins)
    with pytest.raises(JobError, match=wrong):
        helper.install()
    assert not helper.installed()
    assert not helper.folder.exists()


def test_ctrl_c_during_an_install_leaves_nothing(
    helper: Environment, interrupt: Callable[[Callable[[], bool]], None]
) -> None:
    interrupt(helper.folder.exists)
    with pytest.raises(KeyboardInterrupt):
        helper.install()
    assert not helper.installed()
    assert not helper.folder.exists()


def test_a_helper_that_hangs_is_ended(helper: Environment) -> None:
    make_quickly(helper)
    [packages] = helper.folder.glob("[Ll]ib/**/site-packages")
    (packages / "hanging.py").write_text("import time; time.sleep(60)", encoding="utf-8")
    start = time.monotonic()
    with pytest.raises(JobError, match="helper did not finish within 1 s"):
        replace(helper, module="hanging").run("--version", seconds=1)
    assert time.monotonic() - start < 30
    assert not programs.running


def test_an_install_that_takes_too_long_leaves_nothing(
    helper: Environment, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(programs, "INSTALL_SECONDS", 0.3)
    with pytest.raises(JobError, match="could not be installed within"):
        helper.install()
    assert not helper.folder.exists()
    assert not programs.running


def test_two_installs_at_once_make_it_once(helper: Environment, monkeypatch: pytest.MonkeyPatch) -> None:
    made = []

    def fill(one: Environment) -> None:
        made.append(one)
        make_quickly(one)

    monkeypatch.setattr(Environment, "fill", fill)
    installs = [Thread(target=helper.install) for _ in range(2)]
    for install in installs:
        install.start()
    for install in installs:
        install.join()
    assert made == [helper]
    assert helper.sound()


def test_an_install_waits_for_a_use_of_the_helper(
    helper: Environment, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_quickly(helper)
    helper.mark.unlink()
    monkeypatch.setattr(programs, "INSTALL_SECONDS", 0.3)
    with helper.held(0), ThreadPoolExecutor() as other:
        with pytest.raises(JobError, match="did not become free in time"):
            other.submit(helper.install).result()
        assert helper.python.exists()


def test_a_folder_that_cannot_be_written_is_said(helper: Environment) -> None:
    data_dir().rename(data_dir().with_name("aside"))
    data_dir().touch()
    with pytest.raises(JobError, match="could not be installed in"):
        helper.install()
