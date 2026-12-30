"""comfyui: what its answers become."""

from asked import endpoint, status
from stand_in_engine import Engine

from switcherooai.asking.waiting import ask_each
from switcherooai.contract.answers import Queue, State


def test_comfyui(comfyui: Engine) -> None:
    assert ask_each([endpoint("comfyui", comfyui)], status, 10) == [State("0.47.0", queue=Queue(1, 2))]
