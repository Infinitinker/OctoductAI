"""comfyui: what of a template runs, and where its prompt, size, seed and picture are found."""

from typing import Any
from urllib.parse import quote

import pytest
from asked import endpoint, models
from stand_in_comfyui import EDIT, INFOS, PAINT, ComfyUI, info, node, template
from stand_in_engine import Engine

from octoductai.contract.answers import Model
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.prompts import PICTURE, SOUND, VIDEO
from octoductai.contract.provider import AUDIO, FROM, IMAGE, OWN, OWN_PROMPT, WITHOUT_PROMPT
from octoductai.providers.comfyui.fields import Fields, find_fields
from octoductai.providers.comfyui.graph import cut_down


def fields(graph: dict[str, Any], *known: str) -> Fields:
    return find_fields(cut_down(graph, INFOS, IMAGE).graph, known)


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
    branch = cut_down(graph, INFOS, IMAGE)
    cut = branch.graph
    assert branch.files == ["7"]
    assert cut["7"] == node("PreviewImage", images=["6", 0])
    assert cut["2"]["inputs"]["text"] == "the prompt"
    assert cut["4"]["inputs"] == {"width": 640, "height": 768}
    # What was behind the other side of the switch, a paid node here, does not run.
    assert set(cut) == set(PAINT)


def test_the_prompt_is_the_text_on_the_positive_side() -> None:
    assert fields(PAINT) == Fields(
        (("2", "text"),), ("4",), (("5", "seed"),), {PICTURE: (), VIDEO: (), SOUND: ()}
    )
    assert fields(EDIT) == Fields(
        (("3", "prompt"),), (), (("5", "seed"),), {PICTURE: ("1", "2"), VIDEO: (), SOUND: ()}
    )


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


ABSENT = node("ModelLoader", name="not-there.safetensors")


@pytest.mark.usefixtures("comfy_cli")
def test_a_template_is_a_model_when_it_can_run_now(comfyui: Engine) -> None:
    upscale = {"1": EDIT["1"], "4": node("Upscale", image=["1", 0]), "7": node("SaveImage", images=["4", 0])}
    switch = node("ComfySwitchNode", switch=False, on_true=["9", 0], on_false=["1", 0])
    chosen = PAINT | {"2": node("TextEncode", text="", clip=["8", 0]), "8": switch, "9": ABSENT}
    unsure = chosen | {"8": switch | {"inputs": switch["inputs"] | {"switch": ["4", 0]}}}
    ComfyUI(
        comfyui,
        absent=template(PAINT | {"1": ABSENT}),
        unused=template(PAINT | {"8": ABSENT}),
        chosen=template(chosen),
        unsure=template(unsure),
        unknown=template(PAINT | {"8": node("FromAnExtension")}),
        partner=template(PAINT | {"8": node("Partner", prompt="")}),
        cloud=template(PAINT | {"8": node("Cloud")}),
        upscale=template(upscale),
        off=template(PAINT | {"8": EDIT["1"], "4": node("EmptyLatent", width=["8", 0], height=8)}, n8=2),
        clip=template(PAINT | {"7": node("SaveVideo", video=["6", 0])}),
        broken={"nodes": [{}]},
    )
    others = ("ComfySwitchNode", "Upscale", "SaveVideo")
    comfyui.answers["/object_info"] = (
        INFOS
        | {"Cloud": {"input": {}, "output": [], "category": "Comfy Cloud/image"}}
        | {name: {"input": {}, "output": ["IMAGE"], "category": ""} for name in others}
    )
    assert models(endpoint("comfyui", comfyui)) == [
        Model("paint", (IMAGE,)),
        Model("edit", (IMAGE, FROM[PICTURE])),
        Model("unused", (IMAGE,)),
        Model("chosen", (IMAGE,)),
        Model("upscale", (IMAGE, FROM[PICTURE], WITHOUT_PROMPT)),
        Model("off", (IMAGE,)),
    ]


@pytest.mark.usefixtures("comfy_cli")
def test_what_the_user_saved_is_a_model_too(painter: ComfyUI) -> None:
    lone = {"1": EDIT["1"], "7": node("PreviewImage", images=["1", 0])}
    painter.save(
        **{
            "My painter": template(PAINT),
            "pictures/edit": template(EDIT),
            "lone": template(lone),
            "not\nprintable": template(PAINT),
            "empty": {},
            "list": [],
        }
    )
    painter.engine.answers[f"/userdata/{quote('workflows/empty.json', safe='')}"] = "no page"
    assert models(endpoint("comfyui", painter.engine))[2:] == [
        Model("workflows/My painter", (IMAGE, OWN_PROMPT)),
        Model("workflows/lone", (IMAGE, OWN[PICTURE], WITHOUT_PROMPT)),
        Model("workflows/pictures/edit", (IMAGE, OWN[PICTURE], OWN_PROMPT)),
    ]


def test_what_saves_wins_over_what_shows() -> None:
    shown = {"8": node("PreviewImage", images=["5", 0])}
    assert cut_down(PAINT | shown, INFOS, IMAGE).files == ["7"]
    graph = {**PAINT, "7": shown["8"]}
    assert cut_down(graph, INFOS, IMAGE).files == ["7"]
    # A video is the result here, and the picture only a look at the work.
    assert cut_down(graph | {"9": node("SaveVideo", video=["6", 0])}, INFOS, IMAGE).files == []


def test_a_text_that_a_model_writes_comes_beside_the_files() -> None:
    graph = PAINT | {
        "8": node("Writer", image=["6", 0]),
        "9": node("PreviewAny", source=["8", 0]),
        "10": node("PreviewAny", source=["11", 0]),
        "11": node("PrimitiveString", value="what the user wrote"),
        "12": node("PreviewAny", source=["6", 0]),
    }
    branch = cut_down(graph, INFOS | {"Writer": {"output": ["STRING"]}}, IMAGE)
    assert branch.texts == ["9"]
    assert branch.graph.keys() == {*PAINT, "8", "9"}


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


def test_the_style_of_a_song_is_the_prompt_and_its_words_are_not() -> None:
    song = node("SongEncode", tags="pop", lyrics="la la", clip=["1", 0])
    graph = PAINT | {"2": song, "7": node("SaveAudioMP3", audio=["6", 0])}
    branch = cut_down(graph, INFOS, AUDIO)
    assert branch.graph["7"] == node("PreviewAudio", audio=["6", 0])
    assert find_fields(branch.graph).prompt == (("2", "tags"),)


@pytest.mark.usefixtures("comfy_cli")
def test_a_template_may_work_from_any_kind_of_file(painter: ComfyUI) -> None:
    loads = {"voice": "LoadAudio", "moving": "LoadVideo", "solid": "Load3D"}
    infos = dict.fromkeys(loads.values(), info("*", file="COMBO"))
    infos |= dict.fromkeys(("SaveAudio", "PreviewAudio"), info(audio="AUDIO"))
    infos["Draw"] = info("IMAGE", of="*")
    painter.engine.answers["/object_info"] = INFOS | infos
    templates = {
        name: template(
            {
                "1": node(loader, file="example"),
                "2": node("Draw", of=["1", 0]),
                "3": node("SaveImage", images=["2", 0]),
            }
        )
        for name, loader in loads.items()
    }
    # `audio` takes no files, so a template that works from one is of no use there.
    heard = template({"1": node("LoadAudio", audio="voice.mp3"), "2": node("SaveAudio", audio=["1", 0])})
    templates["heard"] = heard
    painter.engine.answers["/templates/index.json"] = [
        {"type": "image", "templates": [{"name": name} for name in templates]}
    ]
    painter.engine.answers |= {f"/templates/{name}.json": one for name, one in templates.items()}
    painter.save(heard=heard)
    assert models(endpoint("comfyui", painter.engine)) == [
        Model("voice", (IMAGE, FROM[SOUND], WITHOUT_PROMPT)),
        Model("moving", (IMAGE, FROM[VIDEO], WITHOUT_PROMPT)),
        Model("workflows/heard", (AUDIO, OWN[SOUND], WITHOUT_PROMPT)),
    ]


def test_files_of_one_kind_go_in_the_order_of_their_inputs() -> None:
    graph = PAINT | {
        "8": node("LoadAudio", audio="second.mp3"),
        "9": node("LoadAudio", audio="first.mp3"),
        "10": node("Encode", audio=["8", 0]),
        "11": node("Encode", audio=["9", 0]),
        "12": node("Join", audio1=["9", 0], audio2=["8", 0]),
    }
    assert find_fields(graph).files == {PICTURE: (), VIDEO: (), SOUND: ("9", "8")}
    # A video begins with the first picture, and goes on from each to the next.
    frames = {
        "8": node("LoadImage", image="frame 4.png"),
        "9": node("LoadImage", image="frame 3.png"),
        "10": node("LoadImage", image="frame 2.png"),
        "11": node("LoadImage", image="frame 1.png"),
        "12": node("Between", end_image=["8", 0], start_image=["9", 0]),
        "13": node("Between", end_image=["9", 0], start_image=["10", 0]),
        "14": node("Between", end_image=["10", 0], start_image=["11", 0]),
    }
    assert find_fields(frames).files[PICTURE] == ("11", "10", "9", "8")
    # Each may go through a node of its own first, which has the same name for both.
    ends = {
        "8": node("LoadImage", image="a.png"),
        "9": node("LoadImage", image="b.png"),
        "10": node("Resize", image=["8", 0]),
        "11": node("Resize", image=["9", 0]),
        "12": node("Between", end_image=["10", 0], start_image=["11", 0]),
    }
    assert find_fields(ends).files[PICTURE] == ("9", "8")


def test_a_video_is_shown_by_the_node_that_could_cut_it() -> None:
    cut = {"8": node("VideoTrim", video=["6", 0], trim={"trim": {"duration": 2}}, strict_duration=True)}
    graph = PAINT | cut | {"7": node("SaveVideo", video=["8", 0], format="auto")}
    branch = cut_down(graph, INFOS, VIDEO)
    assert branch.files == ["7"]
    assert branch.graph["7"] == node("VideoTrim", video=["8", 0], trim={}, strict_duration=False)
    # One that the template has for cutting stays, and is no result by itself.
    assert branch.graph["8"] == cut["8"]
    assert cut_down(PAINT | cut, INFOS, VIDEO).files == []


@pytest.mark.usefixtures("comfy_cli")
def test_only_a_missing_folder_means_no_workflows(painter: ComfyUI) -> None:
    own = endpoint("comfyui", painter.engine)
    assert [model.name for model in models(own)] == ["paint", "edit"]
    painter.engine.answers["/userdata"] = 500
    with pytest.raises(EngineError, match="HTTP error 500"):
        models(own)


def test_a_paid_node_that_is_switched_off_counts_too(painter: ComfyUI, comfy_cli: object) -> None:
    assert comfy_cli
    paid = {"8": node("Partner", prompt="Hi")}
    painter.save(muted=template(PAINT | paid, n8=2), unknown=template(PAINT | {"8": node("Gone")}, n8=2))
    found = [model.name for model in models(endpoint("comfyui", painter.engine))[2:]]
    assert found == ["workflows/unknown"]


def test_a_template_that_saves_on_its_way_is_left_out(painter: ComfyUI, comfy_cli: object) -> None:
    assert comfy_cli
    kept = {"8": node("SaveLatent", samples=["5", 0], filename_prefix="kept")}
    switch = node("ComfySwitchNode", switch=False, on_false=["5", 0], on_true=["8", 0])
    straight = PAINT | kept | {"6": node("Decode", samples=["8", 0])}
    painter.engine.answers["/object_info"] = INFOS | {
        "SaveLatent": {**info("LATENT", samples="LATENT", filename_prefix="STRING"), "output_node": True},
        "ComfySwitchNode": info("*", switch="BOOLEAN", on_false="*", on_true="*"),
    }
    painter.save(
        straight=template(straight),
        # Nothing comes from the node that saves, so it does not run.
        beside=template(PAINT | kept),
        switched=template(PAINT | kept | {"6": node("Decode", samples=["9", 0]), "9": switch}),
    )
    own = [model.name for model in models(endpoint("comfyui", painter.engine))[2:]]
    assert own == ["workflows/beside", "workflows/switched"]
