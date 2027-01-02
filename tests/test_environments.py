"""environments: a helper that is whole or not there."""

import time
import venv
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Thread

import pytest

from octoductai import environments, programs
from octoductai.contract.errors import JobError
from octoductai.environments import Environment
from octoductai.folders import data_dir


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
    monkeypatch.setattr(environments, "INSTALL_SECONDS", 0.3)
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
    monkeypatch.setattr(environments, "INSTALL_SECONDS", 0.3)
    with helper.held(0), ThreadPoolExecutor() as other:
        with pytest.raises(JobError, match="did not become free in time"):
            other.submit(helper.install).result()
        assert helper.python.exists()


def test_a_folder_that_cannot_be_written_is_said(helper: Environment) -> None:
    data_dir().rename(data_dir().with_name("aside"))
    data_dir().touch()
    with pytest.raises(JobError, match="could not be installed in"):
        helper.install()
