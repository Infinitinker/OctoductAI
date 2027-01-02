"""waiting: an engine that is late, hangs or does not run never holds up the others."""

import socket
import time
from collections.abc import Generator
from contextlib import nullcontext
from dataclasses import replace
from threading import Event, Thread

import pytest
from asked import endpoint, status
from stand_in_engine import Engine, allow

from octoductai.asking import waiting
from octoductai.asking.waiting import as_it_comes, ask_each, ask_one, call_off
from octoductai.contract.answers import State
from octoductai.contract.caller import Caller
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, NotRunningError, StoppedError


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


def test_ctrl_c_as_the_next_wait_begins_closes_the_answer(
    ollama: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed, kept = Event(), []

    def answer() -> Generator[str]:
        try:
            yield "Hel"
            yield "lo"
        finally:
            closed.set()

    def start(thread: Thread) -> None:
        # Python keeps a thread whose start is broken off until its very end.
        kept.append(thread)
        raise KeyboardInterrupt

    told = as_it_comes(endpoint("ollama", ollama), answer(), Event())
    assert next(told) == "Hel"
    monkeypatch.setattr(Thread, "start", start)
    with pytest.raises(KeyboardInterrupt):
        next(told)
    assert kept
    assert closed.is_set()


def test_an_answer_that_a_thread_still_waits_for_ends_with_it(ollama: Engine) -> None:
    stop, asked, go_on, closed = Event(), Event(), Event(), Event()

    def answer() -> Generator[str]:
        try:
            asked.set()
            go_on.wait(20)
            yield "late"
        finally:
            closed.set()

    def stops() -> None:
        asked.wait(20)
        stop.set()

    Thread(target=stops, daemon=True).start()
    with pytest.raises(StoppedError):
        next(as_it_comes(endpoint("ollama", ollama), answer(), stop))
    assert not closed.is_set()
    go_on.set()
    assert closed.wait(20)


@pytest.mark.parametrize(
    ("ending", "raised", "told"),
    [
        (None, False, False),
        (NotRunningError("gone"), False, False),
        (EngineError("no"), False, True),
        (KeyboardInterrupt(), True, True),
    ],
)
def test_a_stop_that_is_not_confirmed_is_told(
    ollama: Engine, monkeypatch: pytest.MonkeyPatch, ending: BaseException | None, *, raised: bool, told: bool
) -> None:
    def ended(*_: object) -> None:
        if ending:
            raise ending

    monkeypatch.setattr(waiting, "ask_one", ended)
    heard: list[str] = []
    with pytest.raises(KeyboardInterrupt) if raised else nullcontext():
        call_off(endpoint("ollama", ollama), lambda _: None, 1, Caller(heard.append))
    assert ["ollama did not confirm the stop" in line for line in heard] == [True] * told


def test_a_stop_that_takes_too_long_is_told(ollama: Engine) -> None:
    heard: list[str] = []
    release = Event()

    def slow(_: Endpoint) -> None:
        release.wait(10)

    call_off(endpoint("ollama", ollama), slow, 0.3, Caller(heard.append))
    release.set()
    assert len(heard) == 1
