"""text, decision, embedding, speech and transcript, from a stand-in for `llama-server`."""

import json
import struct
import time
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from threading import Event

import pytest
from stand_in_engine import answer_of
from stand_in_llama import (
    DECIDES,
    HEARS,
    LAYERS,
    MEASURES,
    SEES,
    SPEAKS,
    VOICES,
    WRITES,
    LlamaServer,
    gguf,
)

from octoductai import jobs
from octoductai.__main__ import main
from octoductai.contract.caller import Caller
from octoductai.contract.prompts import Prompt
from octoductai.contract.provider import TEXT
from octoductai.costs import Limit
from octoductai.logs import log
from octoductai.settings import load_settings

WAV = b"RIFF" + struct.pack("<I", 44) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 24000, 48000, 2, 16)
WAV += b"data" + struct.pack("<I", 8) + b"12345678"
PICTURE = b"\x89PNG\r\n\x1a\n and a boat"
FILES = {
    "writer/writer.gguf": gguf(WRITES, LAYERS),
    "seer/seer.gguf": gguf(WRITES, LAYERS),
    "seer/mmproj.gguf": gguf(SEES, ("v.weight",)),
    "hearer/hearer.gguf": gguf(WRITES, LAYERS),
    "hearer/mmproj.gguf": gguf(HEARS, ("a.weight",)),
    "speaker/speaker.gguf": gguf(WRITES, LAYERS),
    "speaker/mmproj.gguf": gguf(SPEAKS, VOICES),
    "judge/judge.gguf": gguf(DECIDES, LAYERS),
    "meter/meter.gguf": gguf(MEASURES, LAYERS),
}
JOBS = {
    "text": ["text", "Hi", "--model", "llamacpp:writer"],
    "decision": ["decision", "It rains.", "--yes-no", "Is it wet?", "--model", "llamacpp:judge"],
    "embedding": ["embedding", "Hi", "--model", "llamacpp:meter"],
    "speech": ["speech", "Hi", "--model", "llamacpp:speaker"],
    "transcript": ["transcript", "talk.wav", "--model", "llamacpp:hearer"],
}


@pytest.fixture(autouse=True)
def models(llama: LlamaServer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name, content in FILES.items():
        path = llama.models / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content)
    monkeypatch.chdir(tmp_path)
    Path("talk.wav").write_bytes(WAV)
    Path("boat.png").write_bytes(PICTURE)


def options_of(llama: LlamaServer) -> dict[str, str]:
    started = llama.noted("started")
    assert started
    return dict(pairwise([*started["options"], ""]))


def body_of(llama: LlamaServer, path: str) -> dict[str, object]:
    asked = llama.noted("asked")
    assert asked
    assert (asked["path"], asked["key"]) == (path, True)
    body: dict[str, object] = asked["body"]
    return body


def test_the_list_says_what_each_does(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["models"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "llamacpp:hearer   text, transcript, reads-sounds",
        "llamacpp:judge    decision",
        "llamacpp:meter    embedding",
        "llamacpp:seer     text, reads-pictures",
        "llamacpp:speaker  speech",
        "llamacpp:writer   text",
    ]


def test_an_answer_comes_in_pieces(llama: LlamaServer, capsys: pytest.CaptureFixture[str]) -> None:
    llama.stream(answer_of("writer.gguf", "The boat ", "is blue."))
    assert main([*JOBS["text"], "--set", "temperature=0"]) == 0
    assert capsys.readouterr().out == "The boat is blue.\n"
    body = body_of(llama, "/v1/chat/completions")
    assert body["messages"] == [{"role": "user", "content": "Hi"}]
    assert body["temperature"] == 0
    told = options_of(llama)
    assert Path(told["--model"]).name == "writer.gguf"
    assert "--offline" in told
    # The program finds by itself what the cards have room for.
    assert not {"--mmproj", "--ctx-size", "--gpu-layers", "--embeddings", "--reranking"} & told.keys()
    assert llama.nothing_is_left()


def test_a_file_goes_to_the_model_with_its_projector(llama: LlamaServer) -> None:
    llama.stream(answer_of("seer", "A boat."))
    assert main(["text", "What is it?", "--input", "boat.png", "--model", "llamacpp:seer"]) == 0
    body = json.dumps(body_of(llama, "/v1/chat/completions"))
    assert "data:image/png;base64," in body
    assert Path(options_of(llama)["--mmproj"]).name == "mmproj.gguf"


@pytest.mark.parametrize("file", ["talk.wav", "boat.png"])
def test_a_file_that_it_cannot_read_starts_nothing(
    llama: LlamaServer, capsys: pytest.CaptureFixture[str], file: str
) -> None:
    assert main([*JOBS["text"], "--input", file]) == 1
    assert "writer" in capsys.readouterr().err
    assert llama.noted("started") is None


def test_a_decision_is_read_in_one_go(llama: LlamaServer, capsys: pytest.CaptureFixture[str]) -> None:
    llama.behave(told={"model": "judge.gguf", "answers": {"yes-no": {"type": "noul", "noul": 0.75}}})
    assert main(JOBS["decision"]) == 0
    assert capsys.readouterr().out == "yes (yes: 75.0%, no: 25.0%)\n"
    assert body_of(llama, "/v1/systemone")["state"] == "It rains."
    told = options_of(llama)
    assert told["--ctx-size"] == told["--ubatch-size"]
    assert 512 < int(told["--ctx-size"]) < 2048
    assert llama.nothing_is_left()


def test_an_embedding(llama: LlamaServer, capsys: pytest.CaptureFixture[str]) -> None:
    llama.behave(told={"model": "meter.gguf", "data": [{"index": 0, "embedding": [0.5, -1]}]})
    assert main(JOBS["embedding"]) == 0
    assert capsys.readouterr().out == "0.5 -1.0\n"
    assert body_of(llama, "/v1/embeddings")["input"] == ["Hi"]
    told = options_of(llama)
    assert "--embeddings" in told
    assert told["--ctx-size"] == str(2 + 512)
    assert llama.nothing_is_left()


def test_a_speech_says_which_voice_and_seed(llama: LlamaServer) -> None:
    llama.send(WAV)
    assert main([*JOBS["speech"], "--set", "voice=anna", "--set", "lang=pl", "--output", "said.wav"]) == 0
    assert Path("said.wav").read_bytes() == WAV
    body = body_of(llama, "/v1/audio/speech")
    assert (body["input"], body["voice"], body["lang"]) == ("Hi", "anna", "pl")
    assert isinstance(body["seed"], int)
    # Without a number of its own the program stops a long text in the middle, and does not say so.
    assert body["n_predict"] == 512 + 2 * 8
    assert llama.nothing_is_left()


def test_the_settings_of_a_speech_are_those_of_its_model(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["models", "llamacpp:speaker"]) == 0
    said = capsys.readouterr().out
    assert "anna" in said
    assert "ben.ref_tokens" not in said
    assert main([*JOBS["speech"], "--set", "voice=carl"]) != 0
    assert "one of `anna`, `ben`" in capsys.readouterr().err


def test_a_transcript(llama: LlamaServer, capsys: pytest.CaptureFixture[str]) -> None:
    llama.behave(told={"text": "The boat sails home."})
    assert main([*JOBS["transcript"], "--set", "language=en"]) == 0
    assert capsys.readouterr().out == "The boat sails home.\n"
    assert 'name="language"' in str(body_of(llama, "/v1/audio/transcriptions"))
    assert llama.nothing_is_left()


@pytest.mark.parametrize(("kind", "build"), [("decision", 11253), ("speech", 12238), ("transcript", 8784)])
def test_a_program_that_is_too_old_is_told_plainly(
    llama: LlamaServer, capsys: pytest.CaptureFixture[str], kind: str, build: int
) -> None:
    llama.behave(code=404, told={"error": {"message": "File Not Found"}})
    assert main(JOBS[kind]) == 1
    assert f"since its build b{build}. Update it" in capsys.readouterr().err
    assert llama.nothing_is_left()


@pytest.mark.parametrize("kind", JOBS)
@pytest.mark.parametrize(
    ("behavior", "said"),
    [({"fails": True}, "could not load the model"), ({"ends": True}, "broke off"), ({"code": 500}, "")],
)
def test_a_job_that_fails_leaves_no_program(
    llama: LlamaServer,
    capsys: pytest.CaptureFixture[str],
    kind: str,
    behavior: dict[str, object],
    said: str,
) -> None:
    llama.behave(**behavior)
    assert main(JOBS[kind]) == 1
    told = capsys.readouterr()
    assert (told.out, said in told.err) == ("", True)
    assert llama.nothing_is_left()


@pytest.mark.parametrize("kind", JOBS)
def test_ctrl_c_ends_the_program(
    llama: LlamaServer, interrupt: Callable[[Callable[[], bool]], None], kind: str
) -> None:
    llama.behave(holds=True)
    interrupt((llama.folder / "asked.json").exists)
    begun = time.monotonic()
    assert main(JOBS[kind]) == 130
    assert time.monotonic() - begun < 30
    assert llama.nothing_is_left()


def test_ctrl_c_in_the_middle_of_an_answer(
    llama: LlamaServer,
    interrupt: Callable[[Callable[[], bool]], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    llama.stream(answer_of("writer", "The boat", end=None, held=True))
    shown = Event()

    def show(*_: object, **__: object) -> bool:
        shown.set()
        return True

    monkeypatch.setattr("octoductai.cli.commands.show", show)
    interrupt(shown.is_set)
    assert main(JOBS["text"]) == 130
    assert llama.nothing_is_left()


def test_an_output_that_is_closed_ends_the_program(
    llama: LlamaServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    llama.stream(answer_of("writer", "The boat", end=None, held=True))
    monkeypatch.setattr("octoductai.cli.commands.show", lambda *_, **__: False)
    assert main(JOBS["text"]) == 0
    assert llama.nothing_is_left()


def test_a_reader_that_leaves_ends_the_program(llama: LlamaServer) -> None:
    llama.stream(answer_of("writer", "The boat", end=None, held=True))

    def leave(_: str) -> None:
        raise BrokenPipeError

    where, caller = jobs.place(load_settings(), "llamacpp:writer", None, TEXT), Caller(log.info)
    with pytest.raises(BrokenPipeError):
        jobs.answer(where, Prompt("Hi"), Limit(), leave, caller)
    assert llama.nothing_is_left()
