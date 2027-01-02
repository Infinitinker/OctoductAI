"""openrouter: speech, songs, sounds and transcripts, and the most that each may cost."""

import json
import struct
from base64 import b64encode
from pathlib import Path

import pytest
from stand_in_comfyui import PICTURE
from stand_in_engine import Engine, Stream, answer_of
from stand_in_openrouter import PER_TOKEN, entry, hosts, listed, sent_to

from octoductai.__main__ import main

WAV = b"RIFF\x2c\0\0\0WAVEfmt \x10\0\0\0\1\0\1\0\x40\x1f\0\0\x80\x3e\0\0\2\0\x10\0data" + struct.pack(
    "<I", 32000
)
WAV += bytes(32000)  # Two seconds of 16,000 bytes.


def speaks(engine: Engine, name: str, **takes: object) -> None:
    given = {"type": "speech", "supported_parameters": takes}
    engine.answers["/api/v1/audio/speech/models"] = {"data": [{"id": name, "output_modalities": [given]}]}


def test_speech_of_bare_samples_becomes_a_wav_at_the_price_of_the_dearest_host(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    listed(cloud, entry("maker/reader", "speech"))
    hosts(cloud, "maker/reader", near=PER_TOKEN, far={"prompt": "0.0004", "completion": "0"})
    voices = {"type": "enum", "values": ["ann", "bob"]}
    speaks(cloud, "maker/reader", voice=voices, response_format={"values": ["mp3", "pcm"]})
    cloud.answers["/api/v1/audio/speech"] = bytes(8)
    cloud.headers = {"Content-Type": "audio/pcm;rate=44100;channels=1"}
    assert main(["speech", "Zażółć", "--model", "openrouter:maker/reader", "--output", "a.wav"]) == 0
    told = capsys.readouterr().err
    # Ten bytes, more than the six characters that a host may count.
    assert "can cost $0.004 at most" in told
    assert "did not say what the job cost" in told
    assert sent_to(cloud, "/api/v1/audio/speech") == {
        "model": "maker/reader",
        "input": "Zażółć",
        "response_format": "pcm",
        "voice": "ann",
        "provider": {"only": ["near", "far"]},
    }
    made = Path("a.wav").read_bytes()
    assert made[:4] == b"RIFF"
    assert struct.unpack("<I", made[24:28]) == (44100,)


def test_speech_billed_by_what_is_made_needs_to_know_how_much_that_may_be(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    by_token = {"prompt": "0.000001", "completion": "0.00001"}
    listed(cloud, entry("maker/reader", "speech", by_token))
    speaks(cloud, "maker/reader")
    hosts(cloud, "maker/reader", one=by_token)
    command = ["speech", "Hi", "--model", "openrouter:maker/reader"]
    assert main(command) == 1
    assert "cannot be known beforehand" in capsys.readouterr().err
    told = cloud.answers["/api/v1/models/maker/reader/endpoints"]
    assert isinstance(told, dict)
    told["data"]["endpoints"][0]["max_completion_tokens"] = 16384
    assert main(command) == 1
    assert "could cost $0.163842, over the limit" in capsys.readouterr().err
    assert not cloud.sent


def test_a_sound_by_the_route_for_speech_is_bounded_by_its_longest(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    by_second = {"prompt": "0", "completion": "0.0025"}
    name = "bytedance-seed/seed-audio-1-0"
    listed(cloud, entry(name, "speech", by_second))
    speaks(cloud, name, response_format={"values": ["mp3", "pcm"]})
    hosts(cloud, name, seed=by_second)
    command = ["audio", "Rain on a roof", "--model", f"openrouter:{name}", "--output", "rain.flac"]
    assert main(command) == 1
    assert "could cost $0.3, over the limit" in capsys.readouterr().err
    cloud.answers["/api/v1/audio/speech"] = bytes(8)
    assert main([*command, "--max-cost", "0.3"]) == 0
    told = capsys.readouterr()
    assert told.out.strip().endswith("rain.wav")
    assert "no `.flac`, so the file ends with `.wav`" in told.err
    assert main(["speech", "Hi", "--model", f"openrouter:{name}"]) == 1


def test_a_song_comes_in_pieces_that_are_encoded_apart(
    cloud: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / "in.png").write_bytes(PICTURE)
    once = {"prompt": "0", "completion": "0", "request": "0.04"}
    song = entry("maker/singer", "audio", once, "text", "image")
    song["architecture"]["output_modalities"] = ["text", "audio"]
    listed(cloud, song)
    parts = [
        b"data: "
        + json.dumps(
            {
                "id": "1",
                "model": "maker/singer",
                "choices": [{"index": 0, "delta": {"audio": {"data": b64encode(piece).decode()}}}],
            }
        ).encode()
        + b"\n\n"
        for piece in (b"ID3", b"\0 song")
    ]
    words = answer_of("maker/singer", "La la", cost=0.04)
    cloud.answers["/api/v1/chat/completions"] = Stream((*parts, *words.parts))
    command = ["audio", "A waltz", "--input", "in.png", "--output", "a.flac"]
    assert main([*command, "--model", "openrouter:maker/singer"]) == 0
    told = capsys.readouterr()
    assert "La la" in told.out
    assert "can cost $0.04 at most" in told.err
    assert Path("a.mp3").read_bytes() == b"ID3\0 song"
    assert "the file ends with `.mp3`" in told.err
    body = sent_to(cloud, "/api/v1/chat/completions")
    assert body["modalities"] == ["audio", "text"]
    assert [part["type"] for part in body["messages"][0]["content"]] == ["text", "image_url"]
    assert body["provider"]["max_price"]["request"] == 0.04
    assert main(["text", "Hi", "--model", "openrouter:maker/singer"]) == 1
    capsys.readouterr()
    cloud.answers["/api/v1/chat/completions"] = words
    assert main([*command, "--model", "openrouter:maker/singer"]) == 1
    told = capsys.readouterr()
    assert "without any sound" in told.err
    assert "the job cost $0.04" in told.err


def test_a_transcript_is_bounded_by_whole_minutes(
    cloud: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    per_second = {"prompt": "0.0001", "completion": "0"}
    listed(cloud, entry("maker/writer", "transcription", per_second))
    hosts(cloud, "maker/writer", one=per_second)
    cloud.answers["/api/v1/audio/transcriptions"] = {"text": "Hello", "usage": {"cost": 0.0002}}
    (tmp_path / "said.wav").write_bytes(WAV)
    (tmp_path / "said.mp3").write_bytes(b"ID3" + bytes(100))
    command = ["transcript", "--model", "openrouter:maker/writer"]
    assert main([*command, "said.mp3"]) == 1
    assert "cannot be known beforehand" in capsys.readouterr().err
    assert main([*command, "said.wav"]) == 0
    told = capsys.readouterr()
    assert told.out == "Hello\n"
    assert "can cost $0.006 at most" in told.err
    assert "the job cost $0.0002" in told.err
    body = sent_to(cloud, "/api/v1/audio/transcriptions")
    assert body["input_audio"] == {"data": b64encode(WAV).decode(), "format": "wav"}
    assert body["provider"] == {"only": ["one"]}
