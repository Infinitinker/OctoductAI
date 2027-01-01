"""setup: the helpers are installed only when the user says so, and one that is whole stays."""

import io
import sys
from dataclasses import replace

import pytest

from octoductai import engines
from octoductai.__main__ import main
from octoductai.contract.errors import JobError
from octoductai.contract.provider import Helper


class Terminal(io.StringIO):
    """Input or output with someone in front of it."""

    def isatty(self) -> bool:
        return True


@pytest.fixture
def helper(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """One helper, in place of the real ones; gives what was done with it."""
    done: list[str] = []

    def install() -> None:
        done.append("installed")

    one = Helper("comfy-cli", "what it is", lambda: bool(done), lambda: bool(done), install)
    monkeypatch.setattr(engines, "with_helpers", lambda: [replace(one)])
    return done


def test_without_a_terminal_it_never_waits_and_installs_nothing(
    helper: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["setup"]) == 0
    said = capsys.readouterr()
    assert said.out == ""
    assert "what it is" in said.err
    assert "run `octoductai setup --install comfy-cli`" in said.err
    assert helper == []


def test_the_option_is_the_consent_and_a_whole_one_stays(
    helper: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["setup", "--install", "comfy-cli"]) == 0
    assert helper == ["installed"]
    assert "comfy-cli is installed\n" in capsys.readouterr().err
    assert main(["setup", "--install", "comfy-cli"]) == 0
    assert helper == ["installed"]
    assert "comfy-cli is installed and whole" in capsys.readouterr().err


def test_one_that_hangs_can_be_repaired(
    helper: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def hangs() -> bool:
        raise JobError("it hangs")

    [one] = engines.with_helpers()
    monkeypatch.setattr(engines, "with_helpers", lambda: [replace(one, sound=hangs)])
    assert main(["setup", "--install", "comfy-cli"]) == 0
    assert "it hangs" in capsys.readouterr().err
    assert helper == ["installed"]


@pytest.mark.parametrize(("answer", "agreed"), [("y\n", True), ("YES\n", True), ("\n", False), ("", False)])
def test_in_a_terminal_it_asks(
    helper: list[str], monkeypatch: pytest.MonkeyPatch, answer: str, *, agreed: bool
) -> None:
    said = Terminal()
    monkeypatch.setattr(sys, "stdin", Terminal(answer))
    monkeypatch.setattr(sys, "stderr", said)
    assert main(["setup"]) == 0
    assert "Install comfy-cli now? [y/N]" in said.getvalue()
    assert bool(helper) == agreed
    assert ("comfy-cli is not installed" in said.getvalue()) != agreed
