"""comfyui: what its answers become."""

import pytest
from asked import endpoint, status
from stand_in_engine import Engine

from octoductai.asking.waiting import ask_each
from octoductai.contract.answers import Queue, State
from octoductai.providers.comfyui.painting import upload


def test_comfyui(comfyui: Engine) -> None:
    assert ask_each([endpoint("comfyui", comfyui)], status, None, 10) == [State("0.47.0", queue=Queue(1, 2))]


@pytest.mark.parametrize("name", ["made.png", 'a".png', "a\r\nX-Made-Up: 1\r\n\r\nb.png", "łódka.png"])
def test_a_picture_goes_as_a_form_that_no_name_can_break(comfyui: Engine, name: str) -> None:
    content = bytes(range(256)) + b"\r\n--\r\n"
    comfyui.answers["/upload/image"] = {"name": "kept"}
    fields = {"type": "temp", "subfolder": name}
    assert upload(endpoint("comfyui", comfyui), name, content, fields) == {"name": "kept"}
    [(_, form)] = comfyui.sent
    assert (form["type"], form["subfolder"], form["image"]) == ("temp", name, content)
    assert form.keys() == {"type", "subfolder", "image", "filename"}
