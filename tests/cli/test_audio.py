"""audio: music or a sound from a prompt, in a file without the prompt."""

import json
from pathlib import Path

import pytest
from settings_file import write_settings
from stand_in_comfyui import INFOS, PAINT, ComfyUI, info, node, template

from octoductai import jobs
from octoductai.__main__ import main

SOUND = b"fLaC\x80\x00\x00\x03how and the sound"
WITH_WORDS = b"fLaC\x00\x00\x00\x03how\x84\x00\x00\x0ba paper boa and the sound"
SONG = {
    **{number: PAINT[number] for number in ("1", "3", "5", "6")},
    "2": node("SongEncode", tags="pop", lyrics="la la", clip=["1", 0]),
    "4": node("Silence", seconds=["8", 0]),
    "7": node("SaveAudioMP3", audio=["6", 0], filename_prefix="example"),
    "8": node("PrimitiveFloat", value=120),
}
INFOS_OF_SONGS = INFOS | {
    "SongEncode": info("CONDITIONING", tags="STRING", lyrics="STRING", clip="CLIP"),
    "Silence": info("LATENT", seconds=["FLOAT", {"min": 1, "max": 600}]),
    "PrimitiveFloat": info("FLOAT", value="FLOAT"),
    "PreviewAudio": info("AUDIO", audio="AUDIO"),
    "SaveAudioMP3": info("AUDIO", audio="AUDIO", filename_prefix="STRING"),
}


@pytest.fixture
def singer(painter: ComfyUI, comfy_cli: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ComfyUI:
    assert comfy_cli
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(jobs, "LOOK_SECONDS", 0.02)
    painter.engine.answers |= {
        "/object_info": INFOS_OF_SONGS,
        "/templates/index.json": [{"type": "audio", "templates": [{"name": "song"}]}],
        "/templates/song.json": template(SONG),
    }
    painter.file = WITH_WORDS
    write_settings(COMFYUI_BASE_URLS=painter.engine.address, DEFAULT_AUDIO_MODEL="comfyui:song")
    return painter


def test_a_song_is_made_and_nothing_is_kept(singer: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    given = ["--set", "lyrics=sail on", "--set", "value=30", "--seed", "7"]
    assert main(["audio", "slow folk", *given, "--output", "song.flac"]) == 0
    said = capsys.readouterr()
    assert said.out == f"{Path('song.flac').absolute()}\n"
    assert Path("song.flac").read_bytes() == SOUND
    [order] = singer.orders
    graph = order["prompt"]
    assert graph["7"] == node("PreviewAudio", audio=["6", 0])
    assert graph["2"]["inputs"] == {"tags": "slow folk", "lyrics": "sail on", "clip": ["1", 0]}
    assert (graph["4"]["inputs"], graph["5"]["inputs"]["seed"]) == ({"seconds": 30.0}, 7)
    [kept] = singer.uploads
    assert (kept["image"], kept["filename"], kept["type"]) == (SOUND, "made.flac", "temp")


def test_the_file_is_a_flac(singer: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["audio", "rain", "--output", "rain.mp3"]) == 2
    assert "`--output` has to end with `.flac`" in capsys.readouterr().err
    assert singer.orders == []
    assert main(["audio", "rain", "--json"]) == 0
    [file] = json.loads(capsys.readouterr().out)["files"]
    assert Path(file).suffix == ".flac"


def test_an_audio_model_makes_no_images(singer: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["image", "a boat", "--model", "comfyui:song"]) == 1
    assert "has no model `song` for `image`" in capsys.readouterr().err
    assert singer.orders == []
