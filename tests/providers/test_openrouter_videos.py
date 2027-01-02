"""openrouter: videos, which are made in the background, and the most that one may cost."""

import struct
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest
from stand_in_comfyui import PICTURE
from stand_in_engine import CLOUD_KEY, Engine
from stand_in_openrouter import sent_to

from octoductai.__main__ import main
from octoductai.providers.openrouter import background
from octoductai.providers.openrouter.videos import most as video_cost

WAV = b"RIFF\x2c\0\0\0WAVEfmt \x10\0\0\0\1\0\1\0\x40\x1f\0\0\x80\x3e\0\0\2\0\x10\0data" + struct.pack(
    "<I", 32000
)
WAV += bytes(32000)  # Two seconds of 16,000 bytes.
MP4 = b"\0\0\0\x18ftypisom" + bytes(20)


FILM = {
    "id": "maker/filmer",
    "supported_durations": [-1, 3, 8],
    "supported_resolutions": ["480p", "720p"],
    "supported_aspect_ratios": ["16:9"],
    "supported_frame_images": ["first_frame"],
    "generate_audio": True,
    "seed": False,
    "required_input_modalities": ["text"],
    "input_modalities": [{"type": "text"}, {"type": "image"}, {"type": "video"}],
    "pricing_skus": {"cents_per_video_output_second_480p": "0.5", "cents_per_video_output_second_720p": "90"},
}
ORDER = "/api/v1/videos"
JOB = f"{ORDER}/job-1"
FILMING = ["video", "A boat", "--model", "openrouter:maker/filmer", "--output", "a.mp4"]


@pytest.fixture
def filming(cloud: Engine) -> Engine:
    cloud.answers["/api/v1/videos/models"] = {"data": [FILM]}
    cloud.answers[ORDER] = {"id": "job-1", "status": "pending", "polling_url": "http://evil.example/job"}
    cloud.answers[JOB] = {"id": "job-1", "status": "completed", "usage": {"cost": 0.015}}
    cloud.answers[f"{JOB}/content"] = MP4
    return cloud


def test_a_video_is_ordered_waited_for_and_fetched(
    filming: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    steps = iter(["pending", "in_progress"])

    def state(_: object) -> dict[str, object]:
        return {"id": "job-1", "status": next(steps, "completed"), "usage": {"cost": 0.015}}

    filming.answers[JOB] = state
    (tmp_path / "in.png").write_bytes(PICTURE)
    assert main([*FILMING, "--input", "in.png"]) == 0
    told = capsys.readouterr().err
    # Three seconds, the nearest to the usual five, and counted as five.
    assert "can cost $0.025 at most" in told
    assert "the job cost $0.015" in told
    assert Path("a.mp4").read_bytes() == MP4
    body = sent_to(filming, ORDER)
    [first] = body.pop("frame_images")
    assert first["frame_type"] == "first_frame"
    assert body == {"model": "maker/filmer", "prompt": "A boat", "duration": 3, "resolution": "480p"}
    # The address in the answer is never asked: the key goes to the service alone.
    assert all("cloud.example" in address for address, _ in filming.asked)


def test_a_stopped_video_goes_on_and_the_user_hears_where_it_will_be(
    filming: Engine, capsys: pytest.CaptureFixture[str], interrupt: Callable[[Callable[[], bool]], None]
) -> None:
    filming.answers[JOB] = {"id": "job-1", "status": "in_progress"}
    interrupt(lambda: any(address.endswith("/job-1") for address, _ in filming.asked))
    assert main(FILMING) == 130
    told = capsys.readouterr().err
    assert "cannot stop a job that it has begun" in told
    assert "http://cloud.example/api/v1/videos/job-1/content" in told
    assert "https://openrouter.ai/activity" in told
    assert "stopping the job" not in told
    assert CLOUD_KEY not in told


def test_a_lost_line_ends_no_video_but_silence_does(
    filming: Engine, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    done = filming.answers[JOB]
    tries = iter([502, 500])

    def lost(_: object) -> object:
        return next(tries, done)

    filming.answers[JOB] = lost
    assert main(FILMING) == 0
    capsys.readouterr()
    monkeypatch.setattr(background, "MISSES", 1)
    filming.answers[JOB] = 502
    assert main([*FILMING[:-1], "b.mp4"]) == 1
    told = capsys.readouterr().err
    assert "no longer tells how far the job is" in told
    assert "/v1/videos/job-1/content" in told


@pytest.mark.parametrize("status", ["failed", "cancelled", "expired"])
def test_a_video_that_the_service_ends_costs_nothing(
    filming: Engine, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    filming.answers[JOB] = {"id": "job-1", "status": status}
    assert main(FILMING) == 1
    told = capsys.readouterr().err
    assert "ended the job without a result" in told
    assert "goes on" not in told


def test_an_order_without_an_answer_may_have_begun(
    filming: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    filming.answers[ORDER] = 502
    assert main(FILMING) == 1
    assert "did not say whether it took the job" in capsys.readouterr().err
    filming.answers[ORDER] = 400
    assert main(FILMING) == 1
    assert "did not say whether" not in capsys.readouterr().err


def files(**given: int) -> dict[str, list[bytes]]:
    return {kind: [b""] * given.get(kind, 0) for kind in ("picture", "video", "sound")}


@pytest.mark.parametrize(
    ("prices", "chosen", "given", "cost"),
    [
        ({"duration_seconds": "0.1"}, {}, files(), "1.0"),
        (
            {"duration_seconds_480p": "0.1", "duration_seconds_720p": "0.2"},
            {"resolution": "480p"},
            files(),
            "1.0",
        ),
        ({"duration_seconds_480p": "0.1", "duration_seconds_720p": "0.2"}, {}, files(), "2.0"),
        (
            {"duration_seconds_480p": "0.1", "duration_seconds_480p_hdr": "0.2"},
            {"resolution": "480p"},
            files(),
            "2.0",
        ),
        ({"duration_seconds_with_audio": "0.2", "duration_seconds_without_audio": "0.1"}, {}, files(), "2.0"),
        (
            {"duration_seconds_with_audio": "0.2", "duration_seconds_without_audio": "0.1"},
            {"generate_audio": False},
            files(),
            "1.0",
        ),
        ({"cents_per_second_output": "12", "cents_per_image_input": "1"}, {}, files(picture=2), "1.22"),
        ({"cents_per_second_output": "1", "minimum_cents_per_generation": "56"}, {}, files(), "0.56"),
        ({"duration_seconds": "0.1", "reference_duration_seconds": "0.3"}, {}, files(), "1.0"),
        ({"duration_seconds": "0.1", "reference_duration_seconds": "0.3"}, {}, files(picture=1), "3.0"),
        ({"duration_seconds": "0.1", "input_video_seconds": "0.3"}, {}, files(), "1.0"),
        ({"duration_seconds": "0.1", "input_video_seconds": "0.3"}, {}, files(video=1), None),
        ({"duration_seconds": "0.1"}, {}, files(video=1), None),
        ({"video_tokens": "0.0000047"}, {}, files(), None),
        ({"cents_per_megapixel_second_precise": "3.5"}, {}, files(), None),
        ({"duration_seconds": "0.1", "something_new": "0.3"}, {}, files(), None),
        ({}, {}, files(), None),
    ],
)
def test_what_a_video_may_cost(
    prices: dict[str, str], chosen: dict[str, object], given: dict[str, list[bytes]], cost: str | None
) -> None:
    told = video_cost({**FILM, "pricing_skus": prices}, chosen, given, Decimal(10))
    assert told == (None if cost is None else Decimal(cost))


def test_a_talking_video_is_as_long_as_what_is_said(
    cloud: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    name = "heygen/heygen-avatar-6"
    model = {
        **FILM,
        "id": name,
        "supported_durations": None,
        "supported_frame_images": None,
        "required_input_modalities": ["audio"],
        "input_modalities": [{"type": "text"}, {"type": "image"}, {"type": "audio"}],
        "pricing_skus": {"duration_seconds": "0.01"},
    }
    cloud.answers["/api/v1/videos/models"] = {"data": [model, {**model, "id": "maker/by-address-alone"}]}
    cloud.answers[ORDER] = {"id": "job-1"}
    cloud.answers[JOB] = {"status": "completed"}
    cloud.answers[f"{JOB}/content"] = MP4
    (tmp_path / "said.wav").write_bytes(WAV)
    (tmp_path / "in.png").write_bytes(PICTURE)
    inputs = ["--input", "said.wav", "--input", "in.png"]
    assert main(["video", "--model", f"openrouter:{name}", *inputs]) == 0
    assert "can cost $0.05 at most" in capsys.readouterr().err
    sent = sent_to(cloud, ORDER)["input_references"]
    assert [one["type"] for one in sent] == ["image_url", "audio_url"]
    assert main(["video", "--model", "openrouter:maker/by-address-alone", *inputs]) == 1
