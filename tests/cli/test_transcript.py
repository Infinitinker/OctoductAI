"""transcript: what is said in a sound, written down by a stand-in for Unsloth Desktop."""

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from settings_file import write_settings
from stand_in_engine import Engine, Stream

from octoductai import jobs
from octoductai.__main__ import main

WRITER = "maker/sounds/writer-GGUF"
SPOKEN = b"fLaC and what is said"
STATE = "/api/inference/audio/stt/status"
ROUTE = "/v1/audio/transcriptions"


def holding(model: str | None) -> dict[str, object]:
    return {"own": {"loaded_model": model, "loading": False, "downloaded_models": [WRITER]}}


@pytest.fixture
def writer(unsloth: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Engine:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(jobs, "LOOK_SECONDS", 0.02)
    write_settings(UNSLOTH_BASE_URLS=unsloth.address, DEFAULT_TRANSCRIPT_MODEL=f"unsloth:{WRITER}")
    Path("talk.flac").write_bytes(SPOKEN)

    def write(_: dict[str, Any]) -> object:
        unsloth.answers[STATE] = holding(WRITER)
        return {"text": "The boat sails home."}

    def unload(_: dict[str, Any]) -> object:
        unsloth.answers[STATE] = holding(None)
        return {}

    unsloth.answers |= {
        "/api/inference/loaded-models": {"data": []},
        "/api/settings/systemone": {
            "enabled": False,
            "models": [],
            "loaded_model": None,
            "loading_model": None,
        },
        "/api/inference/images/status": {"loaded": False},
        "/api/inference/audio/catalog": {"models": [{"id": WRITER, "languages": ["en", "pl"]}]},
        "/api/inference/audio/stt/unload": unload,
        ROUTE: write,
    }
    return unsloth


def orders(engine: Engine, path: str = ROUTE) -> list[dict[str, Any]]:
    return [body for asked, body in engine.sent if asked == path]


def test_what_is_said_goes_to_standard_output(writer: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["transcript", "talk.flac"]) == 0
    assert capsys.readouterr().out == "The boat sails home.\n"
    assert main(["transcript", "talk.flac", "--set", "language=pl", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "model": f"unsloth:{WRITER}",
        "endpoint": 1,
        "transcript": "The boat sails home.",
        "cost": None,
    }
    sent = {"model": WRITER, "file": SPOKEN, "filename": "file"}
    assert orders(writer) == [sent, {**sent, "language": "pl"}]
    # Nothing is left beside the sound that was given, but for the lock of the cards, which may lie there.
    assert [path.name for path in Path().glob("*.*") if path.suffix != ".lock"] == ["talk.flac"]


def test_a_model_in_memory_is_known_and_makes_room(
    writer: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["transcript", "talk.flac"]) == 0
    capsys.readouterr()
    assert main(["status"]) == 0
    assert f"loaded: {WRITER}\n" in capsys.readouterr().out
    assert orders(writer, "/api/inference/audio/stt/unload") == []
    # A job for another model, which then does not load here.
    writer.answers["/v1/load"] = 500
    assert main(["text", "Hi", "--model", "unsloth:maker/plain-GGUF"]) == 1
    assert orders(writer, "/api/inference/audio/stt/unload") == [{}]


def test_the_languages_are_listed_where_the_model_has_to_be_told(
    writer: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["models", f"unsloth:{WRITER}"]
    assert main(command) == 0
    assert capsys.readouterr().out == "language  one of `en`, `pl`\n"
    # The app would take no notice of another one.
    assert main(["transcript", "talk.flac", "--set", "language=xx"]) == 1
    assert "takes another value for `language`: one of `en`, `pl`" in capsys.readouterr().err
    for languages in (["auto", "en"], [], None):
        known = {"models": [{"id": WRITER, "languages": languages}]}
        writer.answers["/api/inference/audio/catalog"] = known
        assert main(["transcript", "talk.flac", "--set", "language=pl"]) == 1
        assert "has no setting `language` for this model" in capsys.readouterr().err
    assert orders(writer) == []


def test_a_model_that_is_not_on_the_disk_is_never_asked(
    writer: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    for model in ("maker/sounds/absent-GGUF", "maker/sounds/reader-GGUF"):
        assert main(["transcript", "talk.flac", "--model", f"unsloth:{model}"]) == 1
        assert f"has no model `{model}` for `transcript`" in capsys.readouterr().err
    assert orders(writer) == []


def test_only_a_sound_is_sent(writer: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    Path("boat.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    assert main(["transcript", "boat.png"]) == 2
    assert "the file `boat.png` is not a FLAC, WAV, MP3, M4A or Ogg sound" in capsys.readouterr().err
    assert main(["transcript", "missing.wav"]) == 2
    assert orders(writer) == []


def test_silence_is_no_error(writer: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    writer.answers[ROUTE] = {"text": ""}
    assert main(["transcript", "talk.flac"]) == 0
    said = capsys.readouterr()
    assert said.out == "\n"
    assert "nothing that is said was found" in said.err


@pytest.mark.parametrize("told", [{}, {"text": None}, ["text"]])
def test_an_answer_without_a_text_is_refused(
    writer: Engine, capsys: pytest.CaptureFixture[str], told: object
) -> None:
    writer.answers[ROUTE] = told
    assert main(["transcript", "talk.flac"]) == 1
    said = capsys.readouterr()
    assert said.out == ""
    assert "gave an answer that cannot be read" in said.err


@pytest.mark.parametrize(("code", "problem"), [(413, "may be too long"), (501, "could not do the job")])
def test_it_is_said_what_became_of_the_job(
    writer: Engine, capsys: pytest.CaptureFixture[str], code: int, problem: str
) -> None:
    writer.answers[ROUTE] = code
    assert main(["transcript", "talk.flac"]) == 1
    assert problem in capsys.readouterr().err


def test_a_transcript_cannot_steer_the_terminal(
    writer: Engine, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    writer.answers[ROUTE] = {"text": "a\x1b]0;b\x07c"}
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert main(["transcript", "talk.flac"]) == 0
    assert capsys.readouterr().out == "a]0;bc\n"


def test_ctrl_c_hangs_up(writer: Engine, interrupt: Callable[[Callable[[], bool]], None]) -> None:
    writer.answers[ROUTE] = Stream((), held=True)
    interrupt(lambda: bool(orders(writer)))
    assert main(["transcript", "talk.flac"]) == 130
    assert writer.left.wait(5)
