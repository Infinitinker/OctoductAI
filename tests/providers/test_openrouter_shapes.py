"""openrouter: 3D objects, and from where they are fetched."""

from pathlib import Path

import pytest
from stand_in_comfyui import PICTURE
from stand_in_engine import Engine
from stand_in_openrouter import sent_to

from octoductai.__main__ import main

GLB = b"glTF" + bytes(20)
SHAPER = {
    "id": "maker/shaper",
    "input_modalities": [{"type": "text"}, {"type": "image"}],
    "pricing": {"request": "1.4", "image_request": "1.3"},
    "supported_parameters": {"face_count": {"type": "range", "min": 3000, "max": 9000}},
}
STORED = "/openrouter-generated-media-us/v1/a.glb"


@pytest.fixture
def shaping(cloud: Engine) -> Engine:
    cloud.answers["/api/alpha/3d/models"] = {"data": [SHAPER]}
    cloud.answers["/api/alpha/3d"] = {"id": "job-1"}
    cloud.answers["/api/alpha/3d/job-1"] = {"status": "completed", "usage": {"cost": 1.3}}
    cloud.answers["/api/alpha/3d/job-1/content"] = 302
    cloud.answers[STORED] = GLB
    cloud.headers = {"Location": f"http://storage.googleapis.com{STORED}?signed=1"}
    return cloud


def test_a_3d_object_comes_from_the_storage_without_the_key(
    shaping: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / "in.png").write_bytes(PICTURE)
    command = ["3d", "--model", "openrouter:maker/shaper", "--output", "a.glb", "--max-cost", "1.35"]
    assert main([*command, "--input", "in.png"]) == 0
    assert "can cost $1.3 at most" in capsys.readouterr().err
    assert Path("a.glb").read_bytes() == GLB
    assert "prompt" not in sent_to(shaping, "/api/alpha/3d")
    assert shaping.asked[-1] == (f"http://storage.googleapis.com{STORED}?signed=1", None)
    Path("a.glb").unlink()
    assert main([*command, "A kettle"]) == 1
    assert "over the limit" in capsys.readouterr().err


@pytest.mark.parametrize(
    "address", ["http://evil.example/a.glb", "http://storage.googleapis.com/someone-else/a.glb", "file:///a"]
)
def test_a_3d_object_anywhere_else_is_not_fetched(
    shaping: Engine, capsys: pytest.CaptureFixture[str], address: str
) -> None:
    shaping.headers = {"Location": address}
    assert main(["3d", "A kettle", "--model", "openrouter:maker/shaper", "--max-cost", "2"]) == 1
    told = capsys.readouterr().err
    assert "does not name, so it was not fetched" in told
    assert "/alpha/3d/job-1/content" in told
    assert shaping.asked[-1][0].endswith("/content")


def test_a_3d_object_is_made_from_one_of_the_two_and_settings_cost_more(
    shaping: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / "in.png").write_bytes(PICTURE)
    command = ["3d", "--model", "openrouter:maker/shaper", "--max-cost", "9"]
    assert main([*command, "A kettle", "--input", "in.png"]) == 1
    assert "not from both" in capsys.readouterr().err
    assert main(command) == 1
    assert "needs a prompt" in capsys.readouterr().err
    assert main([*command, "A kettle", "--set", "face_count=3000"]) == 1
    assert "cannot be known beforehand" in capsys.readouterr().err
    assert not shaping.sent
