"""`--set` and `models MODEL`: what of a model can be set, and what becomes of it."""

import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from settings_file import write_settings
from stand_in_comfyui import EDIT, INFOS, PAINT, PICTURE, ComfyUI, info, node, template
from stand_in_engine import Engine

from octoductai import jobs
from octoductai.__main__ import main
from octoductai.contract.model_settings import Form, Setting, described, read

STEPS = ["INT", {"min": 1, "max": 50}]
WORK = info(
    "LATENT",
    seed=["INT", {"min": 0, "max": 9}],
    positive="CONDITIONING",
    latent_image="LATENT",
    steps=STEPS,
    strength=["FLOAT", {"min": 0.0, "max": 1.0}],
    way=[["slow", "fast"]],
    tidy="BOOLEAN",
    unsure="ANYTHING",
)
GRAPH = PAINT | {
    "5": node(
        "Work",
        **{**PAINT["5"]["inputs"], "steps": 8, "strength": 0.5, "way": "slow", "tidy": True, "unsure": 1},
    ),
}


@pytest.fixture
def working(painter: ComfyUI, comfy_cli: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ComfyUI:
    assert comfy_cli
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(jobs, "LOOK_SECONDS", 0.02)
    write_settings(COMFYUI_BASE_URLS=painter.engine.address, DEFAULT_IMAGE_MODEL="comfyui:paint")
    offer(painter, GRAPH)
    return painter


def offer(painter: ComfyUI, graph: dict[str, Any], **infos: object) -> None:
    painter.engine.answers["/object_info"] = INFOS | {"Work": WORK} | infos
    painter.engine.answers["/templates/paint.json"] = template(graph)


def test_what_a_template_lets_be_set_is_listed(working: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    assert working
    assert main(["models", "comfyui:paint"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        (
            "size      a width and a height in pixels, such as 1024x768, each a multiple of 16, "
            "from 16 to 4096  (now: 1024x1024)"
        ),
        "seed      a whole number, from 0 to 9",
        "text      a text  (now: ugly)",
        "steps     a whole number, from 1 to 50  (now: 8)",
        "strength  a number, from 0 to 1  (now: 0.5)",
        "way       one of `slow`, `fast`  (now: slow)",
        "tidy      `yes` or `no`  (now: yes)",
    ]
    assert main(["models", "comfyui:paint", "--json"]) == 0
    told = json.loads(capsys.readouterr().out)
    assert told["model"] == "comfyui:paint"
    assert told["settings"][3] == {
        "name": "steps",
        "form": "whole",
        "own": 8,
        "least": 1,
        "most": 50,
        "step": None,
        "options": None,
    }


def test_what_is_set_goes_into_the_job(working: ComfyUI, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(b"two\nlines\n")))
    values = ["steps=4", "strength=1", "way=fast", "tidy=no", "text=-", "size=512x256", "seed=3"]
    assert main(["image", "a boat", *(part for one in values for part in ("--set", one))]) == 0
    [order] = working.orders
    inputs = {number: one["inputs"] for number, one in order["prompt"].items()}
    assert inputs["5"] == GRAPH["5"]["inputs"] | {
        "steps": 4,
        "strength": 1.0,
        "way": "fast",
        "tidy": False,
        "seed": 3,
    }
    assert (inputs["2"]["text"], inputs["3"]["text"]) == ("a boat", "two\nlines")
    assert inputs["4"] == {"width": 512, "height": 256}


@pytest.mark.parametrize(
    ("given", "problem"),
    [
        (
            ["--set", "step=4"],
            "no setting `step` for this model. It takes: `size`, `seed`, `text`, ",
        ),
        (["--set", "steps=51"], "another value for `steps`: a whole number, from 1 to 50"),
        (["--set", "steps=many"], "another value for `steps`"),
        (["--set", "strength=nan"], "another value for `strength`"),
        (["--set", "way=Fast"], "one of `slow`, `fast`"),
        (["--set", "tidy=maybe"], "`yes` or `no`"),
        (["--set", "steps=4", "--set", "steps=5"], "given twice"),
        (["--set", "seed=4", "--seed", "5"], "given twice"),
    ],
)
def test_what_a_model_does_not_take_is_refused(
    working: ComfyUI, capsys: pytest.CaptureFixture[str], given: list[str], problem: str
) -> None:
    assert main(["image", "a boat", *given]) in {1, 2}
    assert problem in capsys.readouterr().err
    assert working.orders == []


def test_a_setting_without_a_value_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["image", "a boat", "--set", "steps"])
    assert "a name and a value, such as `steps=8`" in capsys.readouterr().err


def test_a_switch_that_is_set_changes_what_runs(working: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    graph = GRAPH | {
        "1": node("ComfySwitchNode", switch=["8", 0], on_true=["9", 0], on_false=["10", 0]),
        "8": node("PrimitiveBoolean", value=False),
        "9": node("ModelLoader", name="large.gguf"),
        "10": node("ModelLoader", name="painter.safetensors"),
    }
    page = template(graph)
    next(one for one in page["nodes"] if one["id"] == 8)["title"] = "Use the large one"
    offer(working, graph, ComfySwitchNode=info("*"), PrimitiveBoolean=info("BOOLEAN", value="BOOLEAN"))
    working.engine.answers["/templates/paint.json"] = page
    command = ["image", "a boat", "--set", "use_the_large_one=yes"]
    assert main(command) == 1
    assert "lacks files that the model needs with these settings: large.gguf" in capsys.readouterr().err
    working.engine.answers["/models/checkpoints"] = ["painter.safetensors", "large.gguf"]
    assert main(command) == 0
    [order] = working.orders
    assert order["prompt"]["2"]["inputs"]["clip"] == ["9", 0]


def test_a_switch_that_brings_in_a_node_that_saves_is_refused(
    working: ComfyUI, capsys: pytest.CaptureFixture[str]
) -> None:
    graph = GRAPH | {
        "6": node("Decode", samples=["9", 0]),
        "8": node("SaveLatent", samples=["5", 0], filename_prefix="kept"),
        "9": node("ComfySwitchNode", switch=["10", 0], on_true=["8", 0], on_false=["5", 0]),
        "10": node("PrimitiveBoolean", value=False),
    }
    page = template(graph)
    next(one for one in page["nodes"] if one["id"] == 10)["title"] = "Keep it"
    saving = {**info("LATENT", samples="LATENT", filename_prefix="STRING"), "output_node": True}
    known = {"ComfySwitchNode": info("*"), "PrimitiveBoolean": info("BOOLEAN", value="BOOLEAN")}
    offer(working, graph, SaveLatent=saving, **known)
    working.engine.answers["/templates/paint.json"] = page
    assert main(["image", "a boat", "--set", "keep_it=yes"]) == 1
    assert "would save more than the result" in capsys.readouterr().err
    assert working.orders == []
    assert main(["image", "a boat"]) == 0


def test_the_files_that_comfyui_has_are_never_listed(
    working: ComfyUI, capsys: pytest.CaptureFixture[str]
) -> None:
    private = [["private.png", "other.png"], {"image_upload": True}]
    offer(working, GRAPH, LoadImage=info("IMAGE", image=private), MaskOf=info("IMAGE", file=private))
    mask = {"6": node("Decode", samples=["5", 0], mask=["8", 0]), "8": node("MaskOf", file="other.png")}
    working.engine.answers["/templates/edit.json"] = template(EDIT | mask)
    assert main(["models", "comfyui:edit"]) == 0
    assert ".png" not in capsys.readouterr().out
    Path("old.png").write_bytes(PICTURE)
    command = ["image", "red", "--model", "comfyui:edit", "--input", "old.png", "--set", "file=x.png"]
    assert main(command) == 1
    assert "private" not in capsys.readouterr().err


def test_the_settings_of_a_text_go_with_the_request(
    ollama: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    assert main(["models", "ollama:small"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "temperature        a number, from 0 to 2"
    main(["text", "Hi", "--model", "ollama:small", "--set", "temperature=0.5", "--set", "seed=7"])
    [(_, body)] = [one for one in ollama.sent if one[0] == "/v1/chat/completions"]
    assert (body["temperature"], body["seed"]) == (0.5, 7)
    assert main(["models", "ollama:judge"]) == 0
    assert "nothing to set" in capsys.readouterr().err


def test_openrouter_says_what_each_of_its_models_takes(
    openrouter: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(OPENROUTER_BASE_URLS="http://cloud.example/api")
    price = {"prompt": "0", "completion": "0"}
    kinds = {"input_modalities": ["text"], "output_modalities": ["text"]}
    listed = {"id": "maker/one", "architecture": kinds, "pricing": price}
    openrouter.answers["/api/v1/models"] = {
        "data": [listed | {"supported_parameters": ["top_p", "tools"]}, listed | {"id": "maker/other"}]
    }
    assert main(["models", "openrouter:maker/one"]) == 0
    said = capsys.readouterr()
    assert said.out == "top_p  a number, from 0 to 1\n"
    assert "leaves this computer" in said.err
    assert main(["models", "openrouter:maker/other"]) == 0
    assert "nothing to set" in capsys.readouterr().err


def test_a_model_to_list_is_named_once_and_has_to_be_there(
    ollama: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    assert main(["models", "ollama:small", "--provider", "ollama"]) == 2
    assert "Leave `--provider` out" in capsys.readouterr().err
    assert main(["models", "ollama:gone"]) == 1
    assert "has no model `gone` that can run now" in capsys.readouterr().err


def test_limits_that_are_not_known_are_left_out() -> None:
    assert described(Setting("a", Form.WHOLE)) == "a whole number"
    assert described(Setting("a", Form.NUMBER, least=0.5)) == "a number, at least 0.5"
    assert described(Setting("a", Form.NUMBER, most=2)) == "a number, at most 2"
    assert read(Setting("a", Form.WHOLE), "-5") == -5
