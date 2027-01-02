"""image: a picture from a prompt or from another picture, and what is left of the job when it is over."""

import errno
import io
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from settings_file import write_settings
from stand_in_comfyui import EDIT, INFOS, JOB, PAINT, PICTURE, PNG, ComfyUI, info, node, noted, template
from stand_in_engine import LOCAL_KEY, Engine

from octoductai import jobs
from octoductai.__main__ import main
from octoductai.cli import files
from octoductai.contract.errors import EngineError
from octoductai.providers.comfyui import comfy_cli as provider
from octoductai.providers.comfyui import running
from octoductai.providers.comfyui.comfy_cli import COMFY_CLI
from octoductai.providers.comfyui.running import Running

PROMPT = "a secret paper boat"
# As ComfyUI makes it, with the job written into it.
WITH_WORDS = PNG + b"\0\0\0\x04tEXtword\0\0\0\0" + PICTURE[len(PNG) :]


@pytest.fixture(autouse=True)
def in_a_folder_of_its_own(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, comfyui: Engine) -> Path:
    folder = tmp_path / "pictures"
    folder.mkdir()
    monkeypatch.chdir(folder)
    monkeypatch.setattr(jobs, "LOOK_SECONDS", 0.02)
    write_settings(COMFYUI_BASE_URLS=comfyui.address, DEFAULT_IMAGE_MODEL="comfyui:paint")
    return folder


def ordered(painter: ComfyUI) -> dict[str, dict[str, object]]:
    """The inputs of each node of the one job that was ordered."""
    [order] = painter.orders
    return {number: one["inputs"] for number, one in order["prompt"].items()}


def test_an_image_is_made_and_only_its_path_is_the_result(
    painter: ComfyUI, comfy_cli: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COMFY_API_KEY", LOCAL_KEY)
    painter.file = WITH_WORDS
    assert main(["image", PROMPT, "--size", "512x768", "--seed", "7", "--output", "boat.png"]) == 0
    said = capsys.readouterr()
    assert said.out == f"{Path('boat.png').absolute()}\n"
    assert "the seed was 7" in said.err
    assert PROMPT not in said.err
    assert Path("boat.png").read_bytes() == PICTURE
    inputs = ordered(painter)
    assert inputs["2"]["text"] == PROMPT
    assert inputs["3"]["text"] == "ugly"
    assert (inputs["4"], inputs["5"]["seed"]) == ({"width": 512, "height": 768}, 7)
    # Nothing is kept in ComfyUI: no saved file, no job in its list, no words in its own copy.
    [order] = painter.orders
    assert order["prompt"]["7"] == node("PreviewImage", images=["6", 0])
    assert ("/history", {"delete": [order["prompt_id"]]}) in painter.engine.sent
    [kept] = painter.uploads
    assert (kept["image"], kept["filename"], kept["type"]) == (PICTURE, "made.png", "temp")
    calls = noted(comfy_cli)
    assert len(calls) == 2
    for call in calls:
        assert call["arguments"][:3] == ["--json", "--where", "local"]
        assert call["env"]["DO_NOT_TRACK"] == "1"
        assert PROMPT not in json.dumps(call)
        assert LOCAL_KEY not in json.dumps(call)
        assert not Path(call["env"]["HOME"]).exists()


@pytest.mark.usefixtures("comfy_cli")
def test_what_is_not_said_is_left_to_the_model(
    painter: ComfyUI, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(f"{PROMPT}\n".encode())))
    assert main(["image", "-", "--json"]) == 0
    told = json.loads(capsys.readouterr().out)
    [file] = told["files"]
    assert Path(file).parent == Path.cwd()
    assert Path(file).read_bytes() == PICTURE
    inputs = ordered(painter)
    assert inputs["2"]["text"] == PROMPT
    assert inputs["4"] == {"width": 1024, "height": 1024}
    assert told == {
        "model": "comfyui:paint",
        "endpoint": 1,
        "files": [file],
        "texts": [],
        "seed": inputs["5"]["seed"],
        "cost": None,
    }


@pytest.mark.usefixtures("comfy_cli")
def test_a_picture_is_changed_and_a_second_one_is_left_out(painter: ComfyUI) -> None:
    Path("old.png").write_bytes(PICTURE)
    command = ["image", "make it red", "--model", "comfyui:edit", "--input", "old.png", "--output", "new.png"]
    assert main(command) == 0
    picture, _ = painter.uploads
    # In a folder of this instance, apart from what the installed app gives the same ComfyUI.
    assert (picture["image"], picture["type"], picture["subfolder"]) == (PICTURE, "temp", "OctoductAI E2E")
    assert "old" not in picture["filename"]
    inputs = ordered(painter)
    assert inputs["1"] == {"image": f"OctoductAI E2E/{picture['filename']} [temp]"}
    assert inputs["3"] == {"prompt": "make it red", "image1": ["1", 0]}
    assert "2" not in inputs


@pytest.mark.usefixtures("comfy_cli")
def test_every_picture_goes_to_a_place_of_its_own(painter: ComfyUI) -> None:
    for name, end in (("one.png", b"1"), ("two.png", b"2")):
        Path(name).write_bytes(PICTURE + end)
    command = ["image", "put them together", "--model", "comfyui:edit", "--input", "one.png"]
    assert main([*command, "--input", "two.png"]) == 0
    first, second, _ = painter.uploads
    assert (first["image"], second["image"]) == (PICTURE + b"1", PICTURE + b"2")
    inputs = ordered(painter)
    assert inputs["3"] == {"prompt": "put them together", "image1": ["1", 0], "image2": ["2", 0]}
    assert [inputs[number]["image"] for number in ("1", "2")] == [
        f"OctoductAI E2E/{one['filename']} [temp]" for one in (first, second)
    ]


@pytest.mark.usefixtures("comfy_cli")
def test_a_workflow_of_the_user_runs_as_it_was_saved(
    painter: ComfyUI, capsys: pytest.CaptureFixture[str]
) -> None:
    told = {"8": node("Writer", image=["6", 0]), "9": node("PreviewAny", source=["8", 0])}
    painter.engine.answers["/object_info"] = INFOS | {
        "Writer": info("STRING", image="IMAGE"),
        "PreviewAny": info(),
    }
    painter.save(mine=template(EDIT | told, lacks=True))
    painter.said = ["a boat on a lake"]
    Path("old.png").write_bytes(PICTURE)
    command = ["image", "--model", "comfyui:workflows/mine", "--output", "new.png"]
    assert main(command) == 0
    assert capsys.readouterr().out == f"{Path('new.png').absolute()}\na boat on a lake\n"
    inputs = ordered(painter)
    assert inputs["3"] == EDIT["3"]["inputs"]
    assert (inputs["1"], inputs["2"]) == ({"image": "example.png"}, {"image": "other.png"})
    painter.orders.clear()
    assert main([*command[:-1], "other.png", "--input", "old.png"]) == 0
    inputs = ordered(painter)
    assert str(inputs["1"]["image"]).endswith(" [temp]")
    assert inputs["2"] == {"image": "other.png"}


@pytest.mark.usefixtures("comfy_cli")
def test_a_template_may_take_no_prompt(painter: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    upscale = {"1": EDIT["1"], "4": node("Upscale", image=["1", 0]), "7": node("SaveImage", images=["4", 0])}
    painter.engine.answers["/object_info"] = INFOS | {"Upscale": info("IMAGE", image="IMAGE")}
    painter.engine.answers["/templates/upscale.json"] = template(upscale)
    painter.engine.answers["/templates/index.json"] = [{"type": "image", "templates": [{"name": "upscale"}]}]
    Path("old.png").write_bytes(PICTURE)
    command = ["image", "--model", "comfyui:upscale", "--input", "old.png"]
    assert main([*command, "--output", "new.png"]) == 0
    assert "seed" not in capsys.readouterr().err
    assert main([*command, "a boat"]) == 1
    assert "takes no prompt for the model `upscale`" in capsys.readouterr().err
    assert len(painter.orders) == 1


@pytest.mark.usefixtures("comfy_cli")
def test_a_prompt_may_end_like_the_name_of_a_model(painter: ComfyUI) -> None:
    assert main(["image", "a logo for example.pt"]) == 0
    assert ordered(painter)["2"]["text"] == "a logo for example.pt"


@pytest.mark.usefixtures("comfy_cli")
def test_one_length_for_both_sides_takes_no_other_size(
    painter: ComfyUI, capsys: pytest.CaptureFixture[str]
) -> None:
    side = {"4": node("EmptyLatent", width=["8", 0], height=["8", 0]), "8": node("PrimitiveInt", value=1024)}
    painter.engine.answers["/object_info"] = INFOS | {"PrimitiveInt": info("INT", value="INT")}
    painter.engine.answers["/templates/paint.json"] = template(PAINT | side)
    assert main(["image", "Hi", "--size", "512x256"]) == 1
    assert "one length for both sides" in capsys.readouterr().err
    assert painter.orders == []
    assert main(["image", "Hi", "--size", "512x512"]) == 0


@pytest.mark.usefixtures("comfy_cli")
def test_a_value_that_several_nodes_get_is_set_for_all(painter: ComfyUI) -> None:
    graph = PAINT | {
        "5": node("Sampler", seed=["8", 0], positive=["2", 0], negative=["3", 0], latent_image=["4", 0]),
        "6": node("Decode", samples=["9", 0]),
        "8": node("PrimitiveInt", value=3),
        "9": node("Sampler", seed=["8", 0], positive=["2", 0], latent_image=["5", 0]),
    }
    painter.engine.answers["/object_info"] = INFOS | {"PrimitiveInt": info("INT", value="INT")}
    painter.engine.answers["/templates/paint.json"] = template(graph)
    assert main(["image", PROMPT, "--seed", "7"]) == 0
    inputs = ordered(painter)
    assert (inputs["5"]["seed"], inputs["9"]["seed"]) == (7, 7)


@pytest.mark.usefixtures("comfy_cli")
def test_an_image_needs_a_prompt(painter: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["image"]) == 1
    assert "needs a prompt for the model `paint`. Give it one (the prompt)" in capsys.readouterr().err
    assert painter.orders == []


@pytest.mark.usefixtures("comfy_cli")
def test_no_file_is_ever_written_over(painter: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    there = Path("boat.png")
    there.write_bytes(b"old")
    for output, wrong in (
        ("boat.png", "is already there"),
        ("boat.jpg", "has to end with `.png`"),
        ("nowhere/boat.png", "does not exist"),
    ):
        assert main(["image", "Hi", "--output", output]) == 2
        assert wrong in capsys.readouterr().err
    assert painter.orders == []

    # One that comes while the job runs stays as well.
    def come(_: object) -> bytes:
        Path("new.png").write_bytes(b"came")
        return PICTURE

    painter.engine.answers["/view"] = come
    assert main(["image", "Hi", "--output", "new.png"]) == 0
    assert capsys.readouterr().out == f"{Path('new-2.png').absolute()}\n"
    assert (there.read_bytes(), Path("new.png").read_bytes()) == (b"old", b"came")
    assert Path("new-2.png").read_bytes() == PICTURE


class Full(io.BytesIO):
    """A file on a disk that has no more room."""

    def write(self, _: object) -> int:
        raise OSError(errno.ENOSPC, "No space left on device")


@pytest.mark.usefixtures("comfy_cli")
def test_a_folder_that_takes_no_image_is_said_before_the_job(
    painter: ComfyUI, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files, "TemporaryFile", lambda **_: Full())
    assert main(["image", "Hi", "--output", "boat.png"]) == 1
    assert "no file can be written to the folder" in capsys.readouterr().err
    assert painter.orders == []


@pytest.mark.usefixtures("comfy_cli", "painter")
def test_an_image_that_cannot_be_written_leaves_no_part_and_tells_its_seed(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    opened = Path.open

    def full(path: Path, *arguments: Any, **options: Any) -> object:  # noqa: ANN401 - as `Path.open`
        file = opened(path, *arguments, **options)
        if path.name != "boat.png":
            return file
        with file:
            file.write(b"part")
        return Full()

    monkeypatch.setattr(Path, "open", full)
    assert main(["image", "Hi", "--seed", "7", "--output", "boat.png"]) == 1
    said = capsys.readouterr()
    assert said.out == ""
    assert "the seed was 7" in said.err
    assert "could not be written to `boat.png`: No space left on device" in said.err
    assert list(Path.cwd().iterdir()) == []


@pytest.mark.usefixtures("comfy_cli")
@pytest.mark.parametrize(
    ("arguments", "wrong"),
    [
        (["--size", "1000x1024"], "each a multiple of 16"),
        (["--size", "0x1024"], "from 16 to 4096"),
        (["--seed", str(2**32 + 1)], f"`seed`: a whole number, from 0 to {2**32}"),
        (
            ["--model", "comfyui:edit", *("--input", "old.png", "--input", "old.mp4")],
            "takes no file of this kind for the model `edit`: video",
        ),
        (["--input", "old.png"], "takes no file of this kind for the model `paint`: picture"),
        (["--model", "comfyui:edit"], "Give it one (`--input`)"),
        (
            ["--model", "comfyui:edit", "--input", "old.png", "--size", "512x512"],
            "It takes: `seed` (`--size`)",
        ),
        (["--model", "comfyui:chat"], "has no model `chat`"),
        (["--model", "comfyui:credits"], "paid nodes"),
        (["--model", "comfyui:slipped"], "paid nodes"),
        (["--model", "comfyui:unread"], "comfy-cli cannot read"),
        (["--model", "comfyui:two"], "does not say for certain"),
        (
            ["--model", "comfyui:both", "--input", "old.png"],
            "needs one more file of this kind for the model: picture",
        ),
        (
            ["--model", "comfyui:edit", *["--input", "old.png"] * 3],
            "no more files of the kind `picture` than this for the model: 2",
        ),
    ],
)
def test_a_job_that_cannot_be_done_never_begins(
    comfyui: Engine, capsys: pytest.CaptureFixture[str], arguments: list[str], wrong: str
) -> None:
    slipped = PAINT | {"6": node("Partner", prompt="", samples=["5", 0])}
    two = PAINT | {
        "8": node("TextEncode", text="another", clip=["1", 0]),
        "2": node("TextEncode", text="the prompt", clip=["8", 0]),
    }
    both = EDIT | {"6": node("Mix", first=["1", 0], second=["2", 0], samples=["5", 0])}
    painter = ComfyUI(
        comfyui,
        credits=template(PAINT, paid=True),
        # The gallery's nodes tell nothing of what the graph has.
        slipped=template(PAINT) | {"graph": slipped},
        unread={key: value for key, value in template(PAINT).items() if key != "graph"},
        two=template(two),
        both=template(both),
    )
    mix = {"input": {"required": {"first": ["IMAGE"], "second": ["IMAGE"]}}, "output": ["IMAGE"]}
    comfyui.answers["/object_info"] = INFOS | {"Mix": mix}
    Path("old.png").write_bytes(PICTURE)
    Path("old.mp4").write_bytes(b"\0\0\0\x10ftypisom\0\0\0\0")
    assert main(["image", PROMPT, *arguments]) == 1
    said = capsys.readouterr()
    assert said.out == ""
    assert wrong in said.err
    assert PROMPT not in said.err
    assert (painter.orders, painter.uploads) == ([], [])


def test_without_comfy_cli_the_way_to_it_is_said(
    painter: ComfyUI, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["image", "Hi"]) == 1
    assert "needs comfy-cli, which is not installed" in capsys.readouterr().err
    assert painter.orders == []


def without_its_python(_: Path) -> None:
    COMFY_CLI.python.unlink()


def with_its_python_gone_from_the_system(_: Path) -> None:
    # What the environment was made with is removed: the launcher is there, and ends with an error.
    config = COMFY_CLI.folder / "pyvenv.cfg"
    nowhere = COMFY_CLI.folder / "nowhere"
    config.write_text(f"home = {nowhere}\nexecutable = {nowhere / 'python.exe'}\n", encoding="utf-8")


def ending_with_an_error(packages: Path) -> None:
    (packages / "comfy_cli.py").write_text("raise SystemExit(3)", encoding="utf-8")


@pytest.mark.parametrize(
    "broken",
    [
        without_its_python,
        pytest.param(
            with_its_python_gone_from_the_system,
            marks=pytest.mark.skipif(sys.platform != "win32", reason="only Windows has a launcher"),
        ),
        ending_with_an_error,
    ],
)
def test_a_comfy_cli_that_does_not_start_is_not_the_fault_of_the_model(
    painter: ComfyUI, comfy_cli: Path, capfd: pytest.CaptureFixture[str], broken: Callable[[Path], None]
) -> None:
    broken(comfy_cli.parent)
    assert COMFY_CLI.installed()
    assert main(["image", PROMPT]) == 1
    said = capfd.readouterr()
    assert said.out == ""
    [line] = said.err.splitlines()
    assert "comfy-cli, which is installed but does not start" in line
    assert "Run `octoductai setup`, which repairs it" in line
    assert painter.orders == []


def test_a_comfy_cli_that_hangs_ends_the_job_with_a_reason(
    painter: ComfyUI, comfy_cli: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "CONVERT_SECONDS", 1)
    (comfy_cli.parent / "comfy_cli.py").write_text("import time; time.sleep(60)", encoding="utf-8")
    assert main(["image", PROMPT]) == 1
    [line] = capfd.readouterr().err.splitlines()
    assert "comfy-cli did not finish within 1 s, so it was stopped" in line
    assert painter.orders == []


def test_every_run_of_comfy_cli_is_told_not_to_report_on_its_use(comfy_cli: Path) -> None:
    assert COMFY_CLI.sound()
    [call] = noted(comfy_cli)
    assert call["arguments"] == ["--version"]
    assert (call["env"]["DO_NOT_TRACK"], call["env"]["COMFY_NO_TELEMETRY"]) == ("1", "1")


def test_images_are_made_on_this_computer_alone(
    openrouter: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(COMFYUI_BASE_URLS="http://cloud.example")
    assert main(["image", PROMPT, "--model", "comfyui:paint"]) == 1
    assert "is not on this computer" in capsys.readouterr().err
    assert openrouter.asked == []


@pytest.mark.usefixtures("comfy_cli")
def test_a_queue_with_other_work_is_left_alone(painter: ComfyUI, capsys: pytest.CaptureFixture[str]) -> None:
    painter.running = [*JOB]
    assert main(["image", "Hi"]) == 1
    assert "is at work on something else" in capsys.readouterr().err
    assert (painter.orders, painter.running) == ([], JOB)


@pytest.mark.usefixtures("comfy_cli")
@pytest.mark.parametrize("ahead", [[], JOB])
def test_ctrl_c_stops_this_job_and_no_other(
    painter: ComfyUI,
    capsys: pytest.CaptureFixture[str],
    interrupt: Callable[[Callable[[], bool]], None],
    ahead: list[str],
) -> None:
    painter.held = True
    order = painter.order

    def meanwhile(body: dict[str, object]) -> object:
        # Someone else's job came in between the look at the queue and the order.
        painter.running += ahead
        return order(body)

    painter.engine.answers["/prompt"] = meanwhile
    interrupt(lambda: bool(painter.orders))
    assert main(["image", "Hi"]) == 130
    said = capsys.readouterr().err.splitlines()[-2:]
    assert said[0].startswith("octoductai: stopping the job. comfyui may have to finish the step")
    assert said[1] == "octoductai: stopped with Ctrl+C"
    assert (painter.running, painter.waiting) == (ahead, [])
    [job] = painter.orders
    stops = [body for path, body in painter.engine.sent if path == "/interrupt"]
    assert all(body == {"prompt_id": job["prompt_id"]} for body in stops)
    assert bool(stops) != bool(ahead)
    assert list(Path.cwd().iterdir()) == []


@pytest.mark.usefixtures("comfy_cli")
def test_a_job_that_goes_on_after_a_stop_is_told(
    painter: ComfyUI,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    interrupt: Callable[[Callable[[], bool]], None],
) -> None:
    monkeypatch.setattr(running, "STOP_SECONDS", 0.5)
    painter.held = True
    painter.engine.answers["/interrupt"] = {}
    interrupt(lambda: bool(painter.orders))
    assert main(["image", "Hi"]) == 130
    _, told, _ = capsys.readouterr().err.splitlines()[-3:]
    assert told.startswith("octoductai: comfyui did not confirm the stop, so it may still be at work")
    assert painter.running == [painter.orders[0]["prompt_id"]]


@pytest.mark.usefixtures("comfy_cli")
def test_an_error_right_after_the_end_leaves_no_prompt_in_comfyui(
    painter: ComfyUI, monkeypatch: pytest.MonkeyPatch
) -> None:
    painter.file = WITH_WORDS

    def broken(*_: object) -> None:
        raise EngineError("broke off")

    monkeypatch.setattr(Running, "made", broken)
    assert main(["image", "Hi"]) == 1
    [order], [kept] = painter.orders, painter.uploads
    assert (kept["image"], kept["filename"]) == (PICTURE, "made.png")
    assert painter.engine.answers[f"/history/{order['prompt_id']}"] == {}


@pytest.mark.usefixtures("comfy_cli")
def test_an_old_comfyui_that_numbers_the_job_itself_is_followed(painter: ComfyUI) -> None:
    order = painter.order
    painter.engine.answers["/prompt"] = lambda body: order(body | {"prompt_id": "its-own"})
    assert main(["image", "Hi", "--output", "boat.png"]) == 0
    assert ("/history", {"delete": ["its-own"]}) in painter.engine.sent


@pytest.mark.usefixtures("comfy_cli")
def test_a_job_that_fails_or_is_taken_away_is_said(
    painter: ComfyUI, capsys: pytest.CaptureFixture[str]
) -> None:
    painter.status = "error"
    painter.file = WITH_WORDS
    assert main(["image", "Hi"]) == 1
    assert "could not do this job" in capsys.readouterr().err
    # A picture from before the fault had the prompt in it.
    [order], [kept] = painter.orders, painter.uploads
    assert (kept["image"], kept["filename"]) == (PICTURE, "made.png")
    assert painter.engine.answers[f"/history/{order['prompt_id']}"] == {}
    painter.engine.answers["/prompt"] = lambda body: {"prompt_id": body["prompt_id"]}
    history = painter.engine.answers

    class Empty(dict[str, object]):
        """Knows no job by its number."""

        def get(self, path: str, other: object = None) -> object:
            return {} if path.startswith("/history/") else super().get(path, other)

    painter.engine.answers = Empty(history)
    assert main(["image", "Hi"]) == 1
    assert "no longer has this job" in capsys.readouterr().err
    assert list(Path.cwd().iterdir()) == []


@pytest.mark.usefixtures("comfy_cli", "painter")
def test_models_shows_what_can_make_images(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["models"]) == 0
    assert capsys.readouterr().out == ("comfyui:paint  image\ncomfyui:edit   image, from-a-picture\n")


def test_a_model_file_in_a_folder_of_its_own_is_another_file(
    painter: ComfyUI, comfy_cli: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert comfy_cli.parent.exists()
    write_settings(COMFYUI_BASE_URLS=painter.engine.address)
    painter.save(mine=template(PAINT | {"1": node("ModelLoader", name="folder\\painter.safetensors")}))
    painter.engine.answers["/models/checkpoints"] = ["folder\\painter.safetensors"]
    assert main(["models"]) == 0
    # ComfyUI knows it by its folder and name, and would refuse the name alone.
    listed = capsys.readouterr().out
    assert "comfyui:workflows/mine " in listed
    assert "comfyui:paint " not in listed


def test_a_job_that_comfyui_does_not_take_says_to_look_at_what_it_was_given(
    painter: ComfyUI, comfy_cli: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert comfy_cli.parent.exists()
    write_settings(COMFYUI_BASE_URLS=painter.engine.address, DEFAULT_IMAGE_MODEL="comfyui:paint")
    painter.engine.answers["/prompt"] = 400
    assert main(["image", "a boat"]) == 1
    assert "it did not take what it was given" in capsys.readouterr().err
