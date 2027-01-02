"""speech and transcript, by a stand-in for Ollama."""

import json
import struct
from pathlib import Path
from typing import Any

import pytest
from settings_file import write_settings
from stand_in_engine import Engine, Stream

from octoductai.__main__ import main

READ_ALOUD = "/v1/audio/speech"
WRITE_DOWN = "/v1/audio/transcriptions"
HEAD = b"RIFF%sWAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 24000, 48000, 2, 16) + b"data%s"
# As Ollama sends it, before it knows how long it gets, and with its real length.
SENT = HEAD % (b"\xff" * 4, b"\xff" * 4) + b"12345678"
KEPT = HEAD % (struct.pack("<I", 44), struct.pack("<I", 8)) + b"12345678"
SPOKEN = b"RIFF\0\0\0\0WAVE and what is said"


@pytest.fixture
def sounding(ollama: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Engine:
    monkeypatch.chdir(tmp_path)
    write_settings(
        OLLAMA_BASE_URLS=ollama.address,
        DEFAULT_SPEECH_MODEL="ollama:reader",
        DEFAULT_TRANSCRIPT_MODEL="ollama:hearer",
    )
    Path("talk.wav").write_bytes(SPOKEN)
    ollama.answers |= {
        "/api/tags": {
            "models": [
                {"name": "reader:latest", "capabilities": ["speech"]},
                {"name": "hearer:latest", "capabilities": ["completion", "audio"]},
                {"name": "vectors:latest", "capabilities": ["embedding", "audio"]},
                {"name": "hearer:cloud", "capabilities": ["completion", "audio"]},
            ]
        },
        "/api/ps": {"models": []},
        "/api/show": {"voices": ["anna", "default"]},
        READ_ALOUD: SENT,
        WRITE_DOWN: {"text": "The boat sails home."},
    }
    return ollama


def orders(engine: Engine, path: str) -> list[dict[str, Any]]:
    return [body for asked, body in engine.sent if asked == path]


@pytest.mark.usefixtures("sounding")
def test_the_list_says_who_speaks_and_who_writes_down(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["models"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "ollama:reader:latest   speech",
        "ollama:hearer:latest   text, transcript, reads-sounds",
        "ollama:vectors:latest  embedding",
        "ollama:hearer:cloud    text, transcript, reads-sounds  in the cloud, at ollama.com",
    ]


def test_a_text_is_read_aloud_into_a_whole_file(sounding: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["models", "ollama:reader"]) == 0
    assert capsys.readouterr().out == "voice  one of `anna`, `default`\n"
    assert main(["speech", "The boat.", "--set", "voice=anna", "--output", "boat.wav"]) == 0
    assert Path("boat.wav").read_bytes() == KEPT
    assert main(["speech", "The boat."]) == 0
    usual = {"model": "reader:latest", "input": "The boat.", "response_format": "wav"}
    assert orders(sounding, READ_ALOUD) == [{**usual, "voice": "anna"}, usual]


@pytest.mark.parametrize(
    ("given", "said"),
    [
        (["The boat.", "--set", "voice=bob"], "takes another value for `voice`: one of `anna`, `default`"),
        (["The boat.", "--seed", "1"], "has no setting `seed`"),
        (["a" * 4097], "no text aloud that is longer than 4096 characters. Give it in parts"),
    ],
)
def test_what_it_would_not_take_is_refused_before(
    sounding: Engine, capsys: pytest.CaptureFixture[str], given: list[str], said: str
) -> None:
    assert main(["speech", *given]) == 1
    assert said in capsys.readouterr().err
    assert orders(sounding, READ_ALOUD) == []


@pytest.mark.parametrize("answer", [b"", b"{}", SENT[:-8], Stream((), broken=True)])
def test_half_a_speech_is_none(
    sounding: Engine, capsys: pytest.CaptureFixture[str], answer: bytes | Stream
) -> None:
    sounding.answers[READ_ALOUD] = answer
    assert main(["speech", "The boat."]) == 1
    assert capsys.readouterr().out == ""
    assert list(Path().glob("*.wav")) == [Path("talk.wav")]


def test_what_is_said_is_written_down(sounding: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["transcript", "talk.wav", "--set", "language=pl", "--set", "prompt=Anna"]) == 0
    assert capsys.readouterr().out == "The boat sails home.\n"
    sent = {"model": "hearer:latest", "file": SPOKEN, "filename": "file", "language": "pl", "prompt": "Anna"}
    assert orders(sounding, WRITE_DOWN) == [sent]


def test_a_recording_in_another_form_is_refused_before(
    sounding: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    Path("talk.mp3").write_bytes(b"ID3 and what is said")
    assert main(["transcript", "talk.mp3"]) == 1
    assert "only in certain forms: sound as WAV" in capsys.readouterr().err
    assert orders(sounding, WRITE_DOWN) == []


def test_a_model_of_the_cloud_runs_by_its_name_and_with_no_cap(
    sounding: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["transcript", "talk.wav", "--model", "ollama:hearer:cloud", "--json"]
    assert main(command) == 1
    assert orders(sounding, WRITE_DOWN) == []
    capsys.readouterr()
    assert main([*command, "--no-cap"]) == 0
    said = capsys.readouterr()
    assert json.loads(said.out)["transcript"] == "The boat sails home."
    assert "the work goes to ollama.com: it leaves this computer" in said.err
    sounding.answers[WRITE_DOWN] = 401
    assert main([*command, "--no-cap"]) == 1
    assert "`ollama signin`" in capsys.readouterr().err
