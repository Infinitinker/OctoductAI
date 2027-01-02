"""cli and reports: what the commands print, on which stream and with which code."""

import errno
import io
import json
import sys
from collections.abc import Buffer
from importlib.metadata import version
from pathlib import Path

import pytest
from settings_file import write_settings
from stand_in_engine import CLOUD_KEY, LOCAL_KEY, Engine

from octoductai.__main__ import main
from octoductai.cli import commands, reports
from octoductai.contract.decisions import Verdict
from octoductai.contract.errors import Part
from octoductai.contract.model_settings import Form, Setting
from octoductai.folders import env_file

CLOUD = "http://cloud.example/api"
NOT_ASKED = "not asked, since it is not on this computer. To ask it, add"


def test_setup_makes_the_settings_file_and_says_where_it_is(capsys: pytest.CaptureFixture[str]) -> None:
    env_file().unlink()
    assert main(["setup"]) == 0
    said = capsys.readouterr()
    assert said.out == ""
    assert f"the settings file is ready: `{env_file()}`" in said.err
    env_file().write_text(f"OLLAMA_API_KEYS={LOCAL_KEY}\n", encoding="utf-8")
    assert main(["setup"]) == 0
    said = capsys.readouterr()
    assert f"`{env_file()}` is already there and stays as it is" in said.err
    assert LOCAL_KEY not in said.err
    assert env_file().read_text(encoding="utf-8") == f"OLLAMA_API_KEYS={LOCAL_KEY}\n"


def test_status_tells_of_every_engine(
    capsys: pytest.CaptureFixture[str], ollama: Engine, comfyui: Engine, openrouter: Engine
) -> None:
    write_settings(
        OLLAMA_BASE_URLS=ollama.address, COMFYUI_BASE_URLS=comfyui.address, OPENROUTER_BASE_URLS=CLOUD
    )
    assert main(["status"]) == 0
    said = capsys.readouterr()
    assert said.err == ""
    assert said.out.splitlines() == [
        f"ollama ({ollama.address}): answers, version 0.40.1, loaded: small:latest",
        f"comfyui ({comfyui.address}): answers, version 0.47.0, jobs running: 1, jobs waiting: 2",
        f"openrouter ({CLOUD}): {NOT_ASKED} `--provider openrouter`",
    ]
    assert openrouter.asked == []


def test_status_for_programs(capsys: pytest.CaptureFixture[str], ollama: Engine, unsloth: Engine) -> None:
    unsloth.code = 401
    write_settings(
        OLLAMA_BASE_URLS=ollama.address,
        UNSLOTH_BASE_URLS=unsloth.address,
        UNSLOTH_API_KEYS=LOCAL_KEY,
        OPENROUTER_BASE_URLS=CLOUD,
    )
    assert main(["status", "--json"]) == 0
    running, refused, not_asked = json.loads(capsys.readouterr().out)
    assert running == {
        "provider": "ollama",
        "endpoint": 1,
        "address": ollama.address,
        "answers": True,
        "version": "0.40.1",
        "loaded": ["small:latest"],
        "queue": None,
        "problem": None,
    }
    assert (refused["answers"], refused["loaded"]) == (False, None)
    assert refused["problem"] == "refuses the key. Correct `UNSLOTH_API_KEYS`"
    assert (not_asked["answers"], not_asked["problem"]) == (None, None)


def test_a_provider_elsewhere_is_asked_only_by_its_name(
    capsys: pytest.CaptureFixture[str], ollama: Engine, openrouter: Engine
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address, OPENROUTER_BASE_URLS=CLOUD, OPENROUTER_API_KEYS=CLOUD_KEY)
    assert main(["models"]) == 0
    said = capsys.readouterr()
    assert said.out.splitlines() == [
        "ollama:small:latest    text, reads-pictures",
        "ollama:judge:latest    decision",
        "ollama:vectors:latest  embedding",
        "ollama:large:cloud     text  in the cloud, at ollama.com",
    ]
    assert (said.err, openrouter.asked) == ("", [])
    assert main(["models", "--provider", "openrouter"]) == 0
    said = capsys.readouterr()
    assert said.out.splitlines() == [
        "openrouter:maker/reader:free  text, reads-pictures, reads-videos, reads-sounds, reads-pdfs",
        "openrouter:maker/writer       text, reads-pdfs",
        "openrouter:maker/vectors      embedding",
    ]
    assert said.err == "octoductai: asking cloud.example: the question leaves this computer\n"
    paths = [path for path, _ in openrouter.asked]
    assert {f"{CLOUD}/v1/models", f"{CLOUD}/v1/embeddings/models", f"{CLOUD}/v1/videos/models"} <= {*paths}
    assert {key for _, key in openrouter.asked} == {f"Bearer {CLOUD_KEY}"}


def test_each_address_of_a_provider_is_shown_and_one_can_be_picked(
    capsys: pytest.CaptureFixture[str], ollama: Engine, unsloth: Engine
) -> None:
    write_settings(OLLAMA_BASE_URLS=f"{unsloth.address};{ollama.address}")
    assert main(["models"]) == 0
    said = capsys.readouterr()
    assert said.out.splitlines()[1] == "ollama:judge:latest    decision  endpoint 2"
    assert said.err.startswith(f"octoductai: ollama 1 ({unsloth.address}): answered with HTTP error 404.")
    asked = len(unsloth.asked)
    assert main(["models", "--provider", "ollama", "--endpoint", "2", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[1] == {
        "name": "ollama:judge:latest",
        "can": ["decision"],
        "provider": "ollama",
        "endpoint": 2,
        "elsewhere": None,
    }
    assert len(unsloth.asked) == asked
    assert main(["status"]) == 0
    assert [line.split(" (")[0] for line in capsys.readouterr().out.splitlines()] == ["ollama 1", "ollama 2"]


def test_models_ends_with_1_when_no_engine_answers(
    capsys: pytest.CaptureFixture[str], ollama: Engine
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    ollama.answers["/api/tags"] = {"models": []}
    assert main(["models"]) == 0
    assert "no model can run now" in capsys.readouterr().err
    ollama.code = 500
    for arguments, printed in ((["models"], ""), (["models", "--json"], "[]\n")):
        assert main(arguments) == 1
        assert capsys.readouterr().out == printed


def test_settings_with_nothing_to_ask_are_said_plainly(capsys: pytest.CaptureFixture[str]) -> None:
    for command in ("status", "models"):
        assert main([command]) == 2
        assert "the settings name no address to ask" in capsys.readouterr().err
    write_settings(OPENROUTER_BASE_URLS=CLOUD)
    assert main(["models"]) == 1
    said = capsys.readouterr()
    assert said.out == ""
    assert "no engine on this computer is in the settings" in said.err


@pytest.mark.parametrize(
    ("arguments", "wrong"),
    [
        (["status", "--endpoint", "1"], "an endpoint needs its provider"),
        (["status", "--provider", "ollama", "--endpoint", "0"], "`ollama` has no endpoint 0"),
        (["models", "--provider", "ollama", "--endpoint", "2"], "Addresses in the settings: 1"),
        (["status", "--provider", "comfyui"], "set `COMFYUI_BASE_URLS`"),
    ],
)
def test_an_endpoint_that_is_not_there_is_an_error(
    capsys: pytest.CaptureFixture[str], ollama: Engine, arguments: list[str], wrong: str
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    assert main(arguments) == 2
    said = capsys.readouterr()
    assert (said.out, ollama.asked) == ("", [])
    assert wrong in said.err


def test_without_arguments_the_whole_help_is_an_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--help"])
    assert stop.value.code == 0
    asked = capsys.readouterr()
    assert asked.err == ""
    monkeypatch.setattr(sys, "argv", ["octoductai"])
    assert main() == 2
    given = capsys.readouterr()
    assert (given.out, given.err) == ("", asked.out)
    assert all(command in given.err for command in ("setup", "status", "models", "--version"))


@pytest.mark.parametrize("command", [[], ["setup"], ["status"], ["models"]])
@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_that_is_asked_for_is_a_result(
    capsys: pytest.CaptureFixture[str], command: list[str], flag: str
) -> None:
    with pytest.raises(SystemExit) as stop:
        main([*command, flag])
    assert stop.value.code == 0
    printed = capsys.readouterr()
    assert printed.out.startswith(" ".join(["usage: octoductai", *command]))
    assert printed.err == ""


def test_the_version_is_the_one_of_the_project(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out == f"octoductai {version('octoductai')}\n"


@pytest.mark.parametrize(
    ("arguments", "wrong", "program"),
    [
        (["modles"], "modles", "octoductai"),
        (["--bad"], "command", "octoductai"),
        (["--env"], "--env", "octoductai"),
        (["--env", " ", "status"], "the path is empty", "octoductai"),
        (["status", "--bad"], "--bad", "octoductai status"),
        (["status", "--provider", "other"], "other", "octoductai status"),
        (["setup", "--install", "other"], "other", "octoductai setup"),
        (["image", "Hi", "--size", "1024"], "width and a height", "octoductai image"),
        (["image", "Hi", "--size", "1024xfive"], "width and a height", "octoductai image"),
        (["image", "Hi", "--seed", "-1"], "from 0 to", "octoductai image"),
        (["image", "Hi", "--seed", "9" * 41], "from 0 to", "octoductai image"),
        (["models", "--endpoint", "one"], "one", "octoductai models"),
        (["text", "Hi", "--max-tokens", "0"], "from 1 to", "octoductai text"),
        (["text", "Hi", "--max-tokens", "9" * 41], "from 1 to", "octoductai text"),
        (["text", "Hi", "--max-cost", "-1"], "amount in dollars", "octoductai text"),
        (["text", "Hi", "--max-cost", "1e41"], "amount in dollars", "octoductai text"),
        (["decision", "Hi"], "--yes-no", "octoductai decision"),
    ],
)
def test_a_wrong_command_says_what_is_wrong_and_names_the_help(
    capsys: pytest.CaptureFixture[str], arguments: list[str], wrong: str, program: str
) -> None:
    with pytest.raises(SystemExit) as stop:
        main(arguments)
    assert stop.value.code == 2
    printed = capsys.readouterr()
    assert printed.out == ""
    assert wrong in printed.err
    assert printed.err.endswith(f". For help, run `{program} --help`\n")


def test_a_stop_with_ctrl_c_is_said_in_a_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def interrupted(*_: object) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(commands, "show_status", interrupted)
    assert main(["status"]) == 130
    assert capsys.readouterr().err == "octoductai: stopped with Ctrl+C\n"


def test_results_are_utf8_even_through_a_pipe(monkeypatch: pytest.MonkeyPatch, ollama: Engine) -> None:
    ollama.answers["/api/tags"] = {"models": [{"name": "zażółć", "capabilities": ["completion"]}]}
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    printed = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(printed, encoding="cp1250", write_through=True))
    assert main(["models"]) == 0
    assert "ollama:zażółć" in printed.getvalue().decode("utf-8")


@pytest.mark.parametrize("arguments", [["status"], ["--version"]])
def test_a_full_disk_is_said_in_a_line(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    ollama: Engine,
    arguments: list[str],
) -> None:
    class FullOnce(io.FileIO):
        """Takes nothing until the app has pointed it elsewhere."""

        told = False

        def write(self, given: Buffer) -> int:
            if self.told:
                return super().write(given)
            self.told = True
            raise OSError(errno.ENOSPC, "No space left on device")

    write_settings(OLLAMA_BASE_URLS=ollama.address)
    with io.TextIOWrapper(io.BufferedWriter(FullOnce(str(tmp_path / "output"), "w"))) as output:
        monkeypatch.setattr(sys, "stdout", output)
        try:
            code = main(arguments)
        except SystemExit as ended:
            code = int(str(ended.code))
    assert code == 1
    said = capsys.readouterr().err
    assert said.startswith(
        "octoductai: the result could not be written out in full: No space left on device."
    )
    assert len(said.splitlines()) == 1
    assert (tmp_path / "output").read_bytes() == b""


def test_every_part_of_a_job_has_a_name_on_the_command_line() -> None:
    assert reports.OPTIONS.keys() == set(Part)


def test_yes_and_no_are_words_of_the_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reports, "text", lambda key: {"answer.yes": "tak", "answer.no": "nie"}[key])
    verdict = Verdict("wet", answer=False, probabilities={"yes": 0.25, "no": 0.75})
    assert reports.verdict_lines([verdict]) == "nie (tak: 25.0%, nie: 75.0%)"
    assert reports.own_value(Setting("loud", Form.YES_NO, own=True)) == "tak"
