"""comfyui: what of a template runs, and where its prompt, size, seed and picture are found."""

from typing import Any

import pytest
from asked import endpoint, models
from stand_in_comfyui import EDIT, INFOS, PAINT, ComfyUI, node, template
from stand_in_engine import Engine

from octoductai.contract.answers import Model
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import FROM_PICTURE, IMAGES
from octoductai.providers.comfyui.fields import Fields, find_fields
from octoductai.providers.comfyui.graph import cut_down
from octoductai.providers.comfyui.painting import without_words


def fields(graph: dict[str, Any], *known: str) -> Fields:
    return find_fields(cut_down(graph)[0], known)


def test_a_switch_and_the_nodes_that_hand_a_value_on_are_passed_over() -> None:
    graph = PAINT | {
        "2": node("TextEncode", text=["10", 0], clip=["1", 0]),
        "4": node("EmptyLatent", width=["13", 0], height=768),
        "10": node("ComfySwitchNode", switch=["11", 0], on_true=["14", 0], on_false=["12", 0]),
        "11": node("PrimitiveBoolean", value=False),
        "12": node("PreviewAny", source=["15", 0]),
        "13": node("PrimitiveInt", value=640),
        "14": node("Partner", prompt="make the prompt longer"),
        "15": node("PrimitiveStringMultiline", value="the prompt"),
        "16": node("SaveAudio", audio=["14", 0]),
    }
    cut, ends = cut_down(graph)
    assert ends == ["7"]
    assert cut["7"] == node("PreviewImage", images=["6", 0])
    assert cut["2"]["inputs"]["text"] == "the prompt"
    assert cut["4"]["inputs"] == {"width": 640, "height": 768}
    # What was behind the other side of the switch, a paid node here, does not run.
    assert set(cut) == set(PAINT)


def test_the_prompt_is_the_text_on_the_positive_side() -> None:
    assert fields(PAINT) == Fields((("2", "text"),), ("4",), (("5", "seed"),), ())
    assert fields(EDIT) == Fields((("3", "prompt"),), (), (("5", "seed"),), ("1", "2"))


def test_every_text_encoder_of_one_node_gets_the_prompt() -> None:
    graph = PAINT | {"2": node("TextEncode", clip_l="boat", t5xxl="a boat on a lake", clip=["1", 0])}
    assert fields(graph).prompt == (("2", "clip_l"), ("2", "t5xxl"))


def test_a_prompt_that_is_not_certain_is_not_guessed() -> None:
    joined = node("StringConcatenate", string_a="You are a painter.", string_b="a boat", delimiter="")
    graph = PAINT | {"2": node("TextEncode", text=["8", 0], clip=["1", 0]), "8": joined}
    assert fields(graph).prompt == ()
    assert fields(graph, "8.string_b").prompt == (("8", "string_b"),)
    # A table that no longer fits the template is no help, and no harm.
    assert fields(graph, "9.string_b").prompt == ()
    assert fields(PAINT, "9.string_b").prompt == (("2", "text"),)


def test_a_second_sampler_has_no_size_of_its_own() -> None:
    again = node("Sampler", seed=2, positive=["2", 0], latent_image=["5", 0])
    graph = PAINT | {"8": again, "6": node("Decode", samples=["8", 0])}
    assert fields(graph).size == ("4",)
    assert fields(graph).seeds == (("5", "seed"), ("8", "seed"))


def test_the_size_that_a_picture_gives_is_left_alone() -> None:
    graph = PAINT | {"4": node("EmptyLatent", width=["8", 0], height=["8", 1]), "8": node("SizeOf", of=1)}
    assert fields(graph).size == ()


@pytest.mark.usefixtures("comfy_cli")
def test_a_template_is_a_model_when_it_can_run_now(comfyui: Engine) -> None:
    upscale = {key: value for key, value in EDIT.items() if key not in {"3", "5"}}
    off = template(PAINT)
    off["nodes"].append({"type": "LoadImage", "mode": 4})
    groups = [{"type": "0" * 8 + "-0000-0000-0000-" + "0" * 12}]
    grouped = {"nodes": groups, "definitions": {"subgraphs": [{"nodes": template(EDIT)["nodes"]}]}}
    ComfyUI(
        comfyui,
        absent=template(PAINT, "not-there.safetensors"),
        chosen={"nodes": [*template(PAINT)["nodes"], {"type": "ModelLoader", "widgets_values": ["x.gguf"]}]},
        unknown=template(PAINT | {"8": node("FromAnExtension")}),
        partner=template(PAINT | {"8": node("Partner", prompt="")}),
        cloud=template(PAINT | {"8": node("Cloud")}),
        upscale=template(upscale),
        off=off,
        grouped=grouped,
    )
    comfyui.answers["/object_info"] = INFOS | {
        "Cloud": {"input": {}, "output": [], "category": "Comfy Cloud/image"}
    }
    assert models(endpoint("comfyui", comfyui)) == [
        Model("paint", (IMAGES,)),
        Model("edit", (IMAGES, FROM_PICTURE)),
        Model("off", (IMAGES,)),
        Model("grouped", (IMAGES, FROM_PICTURE)),
    ]


def test_a_template_that_needs_a_service_is_not_even_asked_for(painter: ComfyUI, comfy_cli: object) -> None:
    assert comfy_cli
    painter.engine.answers["/templates/index.json"] = [
        {"type": "image", "templates": [{"name": "paint"}, {"name": "sold", "openSource": False}]}
    ]
    assert [model.name for model in models(endpoint("comfyui", painter.engine))] == ["paint"]
    assert all("sold" not in path for path, _ in painter.engine.asked)


def test_a_comfyui_elsewhere_is_not_asked(openrouter: Engine) -> None:
    with pytest.raises(EngineError, match="is not on this computer"):
        models(Endpoint("comfyui", 1, "http://cloud.example"))
    assert openrouter.asked == []


def test_what_is_no_png_keeps_all_it_has() -> None:
    assert without_words(b"\xff\xd8\xff and the rest") == b"\xff\xd8\xff and the rest"
