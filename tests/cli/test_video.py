"""video: a video from a prompt, a picture or another video, in a file without the prompt."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from settings_file import write_settings
from stand_in_comfyui import EDIT, INFOS, PAINT, PICTURE, ComfyUI, info, node, template

from octoductai import jobs
from octoductai.__main__ import main

FORM = b"\0\0\0\x0cftypisom"
SEEN = b"\0\0\0\x0cmdatseen"
WITH_WORDS = FORM + b"\0\0\0\x0dudtawords" + SEEN
CLEAN = FORM + b"\0\0\0\x0dfree\0\0\0\0\0" + SEEN
SAVED = {"8": node("CreateVideo", images=["6", 0], fps=16)}
SAVED["7"] = node("SaveVideo", video=["8", 0], filename_prefix="video/example", format="auto")
DREAM = PAINT | SAVED
# A video that begins with a picture, and one with another number of frames.
MOVE = {**EDIT, **SAVED}
SMOOTH = {
    "1": node("LoadVideo", file="example.mp4"),
    "6": node("MoreFrames", video=["1", 0], multiplier=2),
} | SAVED
INFOS_OF_VIDEOS = INFOS | {
    "LoadVideo": info("VIDEO", file="COMBO"),
    "MoreFrames": info("IMAGE", video="VIDEO", multiplier=["INT", {"min": 2, "max": 16}]),
    "CreateVideo": info("VIDEO", images="IMAGE", fps=["FLOAT", {"min": 1, "max": 120}]),
    "SaveVideo": info("VIDEO", video="VIDEO", filename_prefix="STRING", format="COMFY_DYNAMICCOMBO_V3"),
    "VideoTrim": info("VIDEO", video="VIDEO", trim="VIDEO_EDIT", strict_duration="BOOLEAN"),
}


@pytest.fixture
def cinema(painter: ComfyUI, comfy_cli: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ComfyUI:
    assert comfy_cli
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(jobs, "LOOK_SECONDS", 0.02)
    templates = {"dream": DREAM, "move": MOVE, "smooth": SMOOTH}
    painter.engine.answers |= {
        "/object_info": INFOS_OF_VIDEOS,
        "/templates/index.json": [{"type": "video", "templates": [{"name": name} for name in templates]}],
        **{f"/templates/{name}.json": template(graph) for name, graph in templates.items()},
    }
    painter.file = WITH_WORDS
    Path("old.png").write_bytes(PICTURE)
    Path("old.mp4").write_bytes(FORM + SEEN)
    write_settings(COMFYUI_BASE_URLS=painter.engine.address, DEFAULT_VIDEO_MODEL="comfyui:dream")
    return painter


def test_a_video_is_made_and_nothing_is_kept(cinema: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    given = ["--size", "832x480", "--seed", "7", "--set", "fps=24"]
    assert main(["video", "a paper boat", *given, "--output", "boat.mp4"]) == 0
    assert capsys.readouterr().out == f"{Path('boat.mp4').absolute()}\n"
    assert Path("boat.mp4").read_bytes() == CLEAN
    [order] = cinema.orders
    graph = order["prompt"]
    assert graph["7"] == node("VideoTrim", video=["8", 0], trim={}, strict_duration=False)
    assert graph["2"]["inputs"]["text"] == "a paper boat"
    assert (graph["4"]["inputs"], graph["8"]["inputs"]["fps"]) == ({"width": 832, "height": 480}, 24.0)
    # ComfyUI shows a video without the job in it, so its own copy is clean already.
    assert cinema.uploads == []


@pytest.mark.parametrize(
    ("model", "prompt", "file", "place"),
    [("move", ["it sails"], "old.png", "image"), ("smooth", [], "old.mp4", "file")],
)
def test_a_video_is_made_from_a_picture_or_a_video(
    cinema: ComfyUI, model: str, prompt: list[str], file: str, place: str
) -> None:
    assert main(["video", *prompt, "--model", f"comfyui:{model}", "--input", file]) == 0
    [given] = cinema.uploads
    assert (given["image"], given["type"]) == (Path(file).read_bytes(), "temp")
    [order] = cinema.orders
    assert order["prompt"]["1"]["inputs"] == {place: f"OctoductAI E2E/{given['filename']} [temp]"}


@pytest.mark.parametrize(
    ("arguments", "wrong"),
    [
        (["--model", "comfyui:smooth"], "works from a file of this kind with the model `smooth`: video"),
        (
            ["--model", "comfyui:smooth", "--input", "old.png"],
            "takes no file of this kind for the model `smooth`: picture",
        ),
        (
            ["--model", "comfyui:move", "--input", "old.mp4"],
            "a file of this kind with the model `move`: picture",
        ),
        (["Hi", "--input", "old.mp4"], "takes no file of this kind for the model `dream`: video"),
    ],
)
def test_a_model_gets_only_the_kind_of_file_it_works_from(
    cinema: ComfyUI, capsys: pytest.CaptureFixture[str], arguments: list[str], wrong: str
) -> None:
    assert main(["video", *arguments]) == 1
    assert wrong in capsys.readouterr().err
    assert (cinema.orders, cinema.uploads) == ([], [])


def test_a_file_that_no_model_reads_is_named(cinema: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    Path("old.avi").write_bytes(b"RIFF\0\0\0\0AVI LIST")
    assert main(["video", "Hi", "--input", "old.avi"]) == 2
    assert "the file `old.avi` is none that a model works from" in capsys.readouterr().err
    assert cinema.orders == []


def test_a_long_job_says_that_it_still_runs(
    cinema: ComfyUI, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    now = 0.0

    def sleep(_: float) -> None:
        """Let 50 seconds go by at each wait."""
        nonlocal now
        now += 50

    monkeypatch.setattr(jobs, "time", SimpleNamespace(monotonic=lambda: now, sleep=sleep))
    cinema.held = True

    def queue(body: dict[str, Any] | None) -> object:
        """Let the job end after five minutes."""
        if cinema.running and now >= 300:
            [order] = cinema.orders
            cinema.running.clear()
            cinema.end(order["prompt_id"], order["prompt"])
        return cinema.queue(body)

    cinema.engine.answers["/queue"] = queue
    assert main(["video", "a paper boat", "--output", "boat.mp4"]) == 0
    printed = capsys.readouterr()
    assert printed.out == f"{Path('boat.mp4').absolute()}\n"
    told = [line for line in printed.err.splitlines() if "still runs" in line]
    assert told == [f"octoductai: the job still runs. Minutes so far: {minutes}" for minutes in (2, 5)]


def test_a_file_that_is_too_large_is_refused_before_the_cards_are_made_ready(
    cinema: ComfyUI, capsys: pytest.CaptureFixture[str]
) -> None:
    cinema.engine.answers["/features"] = {"max_upload_size": 1024**2}
    Path("large.mp4").write_bytes(FORM + SEEN + bytes(1024**2))
    assert main(["video", "--model", "comfyui:smooth", "--input", "large.mp4"]) == 1
    [line] = capsys.readouterr().err.splitlines()
    assert "takes no file larger than 1 MB" in line
    assert (cinema.orders, cinema.uploads) == ([], [])


def test_models_says_what_a_video_is_made_from(cinema: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    assert cinema
    assert main(["models"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "comfyui:dream   video",
        "comfyui:move    video, from-a-picture",
        "comfyui:smooth  video, from-a-video, without-a-prompt",
    ]
