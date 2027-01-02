"""speech: a text read aloud, by a stand-in for Unsloth Desktop, in a voice that the model has of its own."""

import json
from base64 import b64encode
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from settings_file import write_settings
from stand_in_engine import Engine, Stream

from octoductai import jobs
from octoductai.__main__ import main

READER = "maker/sounds/reader-GGUF"
WAV = b"RIFF\x24\0\0\0WAVEfmt and the sound"


def option(name: str, kind: str, about: str = "", **others: object) -> dict[str, object]:
    limits = {"default": None, "min": None, "max": None, "values": None}
    return {"name": name, "type": kind, "description": about, **limits, **others}


class Reader:
    """Unsloth Desktop with a model for speech on the disk."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.loaded: list[str] = []
        self.said: dict[str, Any] = {
            "audio_options": [
                option("voice", "enum", "Built-in speaker.", default="anna", values=["anna", "bob"]),
                option("speed", "float", min=0.5),
                option("seed", "int", min=0, max=9),
                option("trim", "bool", default=True),
                option("prompt_text", "string", "What the voice reference says."),
                option("ultimate_clone", "bool"),
                option("curve", "list"),
            ],
            "audio_clone": None,
            "audio_required_inputs": [],
        }
        engine.answers |= {
            "/api/inference/loaded-models": lambda _: {
                "data": [{"id": "maker/sounds", "audio_workflows": ["speak"]}] if self.loaded else []
            },
            "/api/settings/systemone": {
                "enabled": False,
                "models": [],
                "loaded_model": None,
                "loading_model": None,
            },
            "/api/inference/images/status": {"loaded": False},
            "/api/models/cached-model-path": {"path": "/models/reader", "is_dir": True},
            "/v1/validate": self.validate,
            "/api/inference/audio/download-plan": {"entries": [], "plan_failed": False},
            "/v1/load": self.load,
            "/v1/unload": {},
            "/api/inference/status": lambda _: self.said,
            "/v1/audio/generate": {"audio": {"data": b64encode(WAV).decode()}, "seed": 7},
        }

    def validate(self, body: dict[str, Any]) -> dict[str, object]:
        file = "/models/reader/voice-Q8.gguf"
        return {"identifier": file, "resident": body["model_path"] in self.loaded}

    def load(self, body: dict[str, Any]) -> dict[str, object]:
        self.loaded.append(body["model_path"])
        return {}

    def orders(self, path: str) -> list[dict[str, Any]]:
        return [body for asked, body in self.engine.sent if asked == path]


@pytest.fixture
def reader(unsloth: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Reader:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(jobs, "LOOK_SECONDS", 0.02)
    write_settings(UNSLOTH_BASE_URLS=unsloth.address, DEFAULT_SPEECH_MODEL=f"unsloth:{READER}")
    return Reader(unsloth)


def test_a_text_is_read_aloud_and_nothing_is_kept(reader: Reader, capsys: pytest.CaptureFixture[str]) -> None:
    settings = ["--set", "voice=bob", "--set", "speed=1.5", "--seed", "7"]
    assert main(["speech", "The boat sails home.", *settings, "--output", "boat.wav"]) == 0
    said = capsys.readouterr()
    assert said.out == f"{Path('boat.wav').absolute()}\n"
    assert "the seed was 7" in said.err
    assert Path("boat.wav").read_bytes() == WAV
    # By the path of its file, so that nothing can be downloaded.
    assert reader.loaded == ["/models/reader/voice-Q8.gguf"]
    assert reader.orders("/v1/audio/generate") == [
        {
            "messages": [{"role": "user", "content": "The boat sails home."}],
            "persist": False,
            "audio_instructions": None,
            "audio_options": {"voice": "bob", "speed": 1.5, "seed": 7},
        }
    ]
    # It is loaded now, and known by its whole name.
    assert main(["speech", "And back.", "--json"]) == 0
    [file] = json.loads(capsys.readouterr().out)["files"]
    assert Path(file).suffix == ".wav"
    assert len(reader.loaded) == 1


def test_its_voices_are_listed_once_it_is_loaded(reader: Reader, capsys: pytest.CaptureFixture[str]) -> None:
    command = ["models", f"unsloth:{READER}"]
    assert main(command) == 1
    assert "such as its voices, only while that model is loaded" in capsys.readouterr().err
    reader.loaded.append("/models/reader/voice-Q8.gguf")
    assert main(command) == 0
    # Neither what would copy a voice, nor what has a form that is not known.
    assert capsys.readouterr().out.splitlines() == [
        "voice  one of `anna`, `bob`  (now: anna)",
        "speed  a number, at least 0.5",
        "seed   a whole number, from 0 to 9",
        "trim   `yes` or `no`  (now: yes)",
    ]
    assert main(["status"]) == 0
    assert f"loaded: {READER}\n" in capsys.readouterr().out


def test_a_voice_can_be_described_where_the_model_takes_that(reader: Reader) -> None:
    given = ["speech", "Hello.", "--set", "instructions=an old man"]
    assert main(given) == 1
    reader.said["audio_clone"] = {"description": True}
    assert main(given) == 0
    [order] = reader.orders("/v1/audio/generate")
    assert (order["audio_instructions"], order["audio_options"]) == ("an old man", {})


@pytest.mark.parametrize(
    ("given", "problem"),
    [
        ("voice=carl", "takes another value for `voice`: one of `anna`, `bob`"),
        ("prompt_text=Hello", "has no setting `prompt_text` for this model"),
        ("reference=me.wav", "has no setting `reference` for this model"),
    ],
)
def test_no_voice_is_guessed_or_copied(
    reader: Reader, capsys: pytest.CaptureFixture[str], given: str, problem: str
) -> None:
    assert main(["speech", "Hello.", "--set", given]) == 1
    assert problem in capsys.readouterr().err
    assert reader.orders("/v1/audio/generate") == []
    assert list(Path().glob("*.wav")) == []


@pytest.mark.parametrize("plan", [{"entries": ["more"]}, {"plan_failed": True}])
def test_a_model_in_part_is_never_loaded(
    reader: Reader, capsys: pytest.CaptureFixture[str], plan: dict[str, object]
) -> None:
    told = {"entries": [], "plan_failed": False} | plan
    reader.engine.answers["/api/inference/audio/download-plan"] = told
    assert main(["speech", "Hello."]) == 1
    assert "has this model only in part" in capsys.readouterr().err
    assert reader.loaded == []


def test_an_answer_that_is_no_sound_is_refused(reader: Reader, capsys: pytest.CaptureFixture[str]) -> None:
    for told in ({"data": "aGk="}, {"data": None}, {}):
        reader.engine.answers["/v1/audio/generate"] = {"audio": told, "seed": 1}
        assert main(["speech", "Hello."]) == 1
        assert "gave an answer that cannot be read" in capsys.readouterr().err
    assert list(Path().glob("*.wav")) == []


def test_ctrl_c_hangs_up_so_that_the_reading_ends(
    reader: Reader, interrupt: Callable[[Callable[[], bool]], None]
) -> None:
    reader.engine.answers["/v1/audio/generate"] = Stream((), held=True)
    interrupt(lambda: bool(reader.orders("/v1/audio/generate")))
    assert main(["speech", "A long story."]) == 130
    assert reader.engine.left.wait(5)
    assert list(Path().glob("*.wav")) == []
