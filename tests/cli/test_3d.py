"""3d: a 3D object from a picture or a prompt, in a GLB without the prompt."""

from pathlib import Path

import pytest
from settings_file import write_settings
from stand_in_comfyui import EDIT, INFOS, PAINT, PICTURE, ComfyUI, info, node, template

from octoductai import jobs
from octoductai.__main__ import main

VIEW = {"viewport_state": "", "width": 1024, "height": 1024}


def glb(described: bytes) -> bytes:
    """A 3D object with this description, whose length is a multiple of 4."""
    rest = b"\x04\0\0\0BIN\0mesh"
    length = (20 + len(described) + len(rest)).to_bytes(4, "little")
    return b"glTF\x02\0\0\0" + length + len(described).to_bytes(4, "little") + b"JSON" + described + rest


WITH_WORDS = glb(b'{"asset":{"version":"2.0","extras":{"prompt":"a pot"}}} ')
CLEAN = glb(b'{"asset":{"version":"2.0"}}' + b" ")
# One template gives a mesh, which is no file yet, and the other a file.
CARVE = {
    "1": EDIT["1"],
    "2": node("Carve", image=["1", 0], detail=5),
    "3": node("SaveGLB", mesh=["2", 0], filename_prefix="3d/example"),
}
MOLD = PAINT | {
    "6": node("Mold", samples=["5", 0]),
    "7": node("Save3DAdvanced", model_3d=["6", 0], filename_prefix="3d/example", **VIEW),
    "8": node("Preview3DAdvanced", model_3d=["6", 0], **VIEW),
}
INFOS_OF_SHAPES = INFOS | {
    "Carve": info("MESH", image="IMAGE", detail=["INT", {"min": 0, "max": 9}]),
    "Mold": info("FILE_3D_GLB", samples="LATENT"),
    "MeshToFile3D": info("FILE_3D_GLB", mesh="MESH"),
    "SaveGLB": info(mesh="MESH,FILE_3D", filename_prefix="STRING"),
    **dict.fromkeys(("Save3DAdvanced", "Preview3DAdvanced"), info("FILE_3D", model_3d="FILE_3D")),
}


@pytest.fixture
def sculptor(painter: ComfyUI, comfy_cli: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ComfyUI:
    assert comfy_cli
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(jobs, "LOOK_SECONDS", 0.02)
    painter.engine.answers |= {
        "/object_info": INFOS_OF_SHAPES,
        "/templates/index.json": [{"type": "3d", "templates": [{"name": "carve"}, {"name": "mold"}]}],
        "/templates/carve.json": template(CARVE),
        "/templates/mold.json": template(MOLD),
    }
    painter.file = WITH_WORDS
    Path("pot.png").write_bytes(PICTURE)
    write_settings(COMFYUI_BASE_URLS=painter.engine.address, DEFAULT_3D_MODEL="comfyui:carve")
    return painter


def test_a_picture_becomes_a_3d_object(sculptor: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["3d", "--input", "pot.png", "--set", "detail=7", "--output", "pot.glb"]) == 0
    assert capsys.readouterr().out == f"{Path('pot.glb').absolute()}\n"
    assert Path("pot.glb").read_bytes() == CLEAN
    [order] = sculptor.orders
    graph = order["prompt"]
    assert graph["2"]["inputs"]["detail"] == 7
    assert graph["3-file"] == node("MeshToFile3D", mesh=["2", 0])
    assert graph["3"] == node("Preview3DAdvanced", model_3d=["3-file", 0], **VIEW)
    # Only the picture was put into ComfyUI: what it shows has no words in it.
    [given] = sculptor.uploads
    assert given["image"] == PICTURE


def test_a_prompt_becomes_one_too(sculptor: ComfyUI) -> None:
    assert main(["3d", "a teapot", "--model", "comfyui:mold", "--seed", "7"]) == 0
    [order] = sculptor.orders
    graph = order["prompt"]
    assert graph["2"]["inputs"]["text"] == "a teapot"
    # What is a file already goes on as it is, and what was only shown beside it does not run.
    assert graph["7"] == node("Preview3DAdvanced", model_3d=["6", 0], **VIEW)
    assert "8" not in graph


def test_models_shows_what_makes_3d_objects(sculptor: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    assert sculptor
    assert main(["models"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "comfyui:carve  3d, from-a-picture, without-a-prompt",
        "comfyui:mold   3d",
    ]
