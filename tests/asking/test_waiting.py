"""waiting: an engine that is late, hangs or does not run never holds up the others."""

import socket
import time
from dataclasses import replace
from threading import Event

import pytest
from asked import endpoint, status
from stand_in_engine import Engine, allow

from octoductai.asking.waiting import ask_each, ask_one
from octoductai.contract.answers import State
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import StoppedError


def test_an_engine_that_does_not_run_or_hangs_leaves_the_others_their_answers(
    ollama: Engine, comfyui: Engine
) -> None:
    ollama.silent = True
    with socket.socket() as taken:
        # Bound and not listening: nothing answers at this port, and no other program can take it.
        taken.bind(("127.0.0.1", 0))
        allow(taken.getsockname()[1])
        closed = f"http://127.0.0.1:{taken.getsockname()[1]}"
        endpoints = [endpoint("ollama", ollama), replace(endpoint("unsloth", ollama), address=closed)]
        start = time.monotonic()
        hung, stopped, running = ask_each([*endpoints, endpoint("comfyui", comfyui)], status, None, 3)
    assert time.monotonic() - start < 5
    assert "did not answer within 3 s" in str(hung)
    assert str(stopped).startswith("does not answer. Start it, or correct its address in `UNSLOTH_BASE_URLS`")
    assert isinstance(running, State)


def test_a_fault_of_the_app_comes_out_as_what_it_is(ollama: Engine) -> None:
    def broken(_: Endpoint) -> None:
        raise RuntimeError("made up")

    asked = endpoint("ollama", ollama)
    with pytest.raises(RuntimeError, match="made up"):
        ask_one(asked, broken, None)
    with pytest.raises(RuntimeError, match="made up"):
        ask_each([asked], broken, None, 10)


def test_no_endpoint_is_no_answer() -> None:
    assert ask_each([], status, None, 10) == []


def test_an_engine_that_never_ends_its_answer_is_late(ollama: Engine) -> None:
    ollama.dripping = True
    start = time.monotonic()
    [late] = ask_each([endpoint("ollama", ollama)], status, None, 1)
    assert "did not answer within 1 s" in str(late)
    assert time.monotonic() - start < 3


def test_what_is_stopped_already_is_not_asked(ollama: Engine) -> None:
    stop, asked = Event(), Event()
    stop.set()
    with pytest.raises(StoppedError):
        ask_one(endpoint("ollama", ollama), lambda _: asked.set(), stop)
    assert not asked.wait(0.5)
