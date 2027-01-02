"""jobs, for a caller that is a program: no terminal, several jobs at once, each with its own sign to stop."""

from collections.abc import Callable, Generator, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from threading import Event
from typing import Any

import pytest
from settings_file import write_settings
from stand_in_comfyui import ComfyUI
from stand_in_engine import LOCAL_KEY, Engine, Stream, answer_of

from octoductai import gpu, jobs, programs
from octoductai.contract.answers import End
from octoductai.contract.caller import Caller
from octoductai.contract.decisions import Question
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import StoppedError, WrongInputError
from octoductai.contract.prompts import Prompt, WorkPrompt
from octoductai.contract.provider import DECISION, IMAGE, TEXT
from octoductai.costs import Limit
from octoductai.providers.comfyui.comfy_cli import COMFY_CLI
from octoductai.settings import load_settings

CHAT = "/v1/chat/completions"
DECIDE = "/v1/systemone"
SOON = 20


class Program:
    """A program that has a job done, and keeps what it hears of it."""

    def __init__(self) -> None:
        self.heard: list[str] = []
        self.caller = Caller(self.heard.append)

    def hears(self, words: str) -> bool:
        return any(words in notice for notice in self.heard)


@pytest.fixture
def threads() -> Iterator[ThreadPoolExecutor]:
    with ThreadPoolExecutor() as pool:
        yield pool


@pytest.fixture(autouse=True)
def nothing_printed(capfd: pytest.CaptureFixture[str]) -> Iterator[None]:
    """A program gets everything from the job, and nothing through the terminal."""
    yield
    assert capfd.readouterr() == ("", "")


def until(happened: Callable[[], bool]) -> None:
    never = Event()
    for _ in range(SOON * 20):
        if happened():
            return
        never.wait(0.05)
    pytest.fail("it never happened")


def asked(engine: Engine, path: str) -> bool:
    return any(sent == path for sent, _ in engine.sent)


def answered(model: str, program: Program) -> tuple[str, End]:
    pieces: list[str] = []
    where = jobs.place(load_settings(), model, None, TEXT)
    end = jobs.answer(where, Prompt("Hi"), Limit(), pieces.append, program.caller)
    return "".join(pieces), end


def is_stopped(job: Future[Any]) -> bool:
    return isinstance(job.exception(SOON), StoppedError)


def test_two_jobs_at_once_have_their_own_notices_costs_and_signs_to_stop(
    ollama: Engine, openrouter: Engine, threads: ThreadPoolExecutor
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address, OPENROUTER_BASE_URLS="http://cloud.example/api")
    openrouter.answers["/api/v1/chat/completions"] = answer_of("maker/writer", "Hello", cost=0.002)
    here, away = Program(), Program()
    with gpu.lock(Program().caller):
        waits = threads.submit(answered, "ollama:small", here)
        until(lambda: here.hears("waits for its turn"))
        answer, end = threads.submit(answered, "openrouter:maker/writer", away).result(SOON)
        assert (answer, end.cost) == ("Hello", Decimal("0.002"))
        assert not waits.done()
        here.caller.stop.set()
        assert is_stopped(waits)
    assert not asked(ollama, CHAT)
    assert here.heard == ["another job is using the graphics cards. This one waits for its turn"]
    leaves, before, after = away.heard
    assert "leaves this computer" in leaves
    assert "can cost" in before
    assert after == "the job cost $0.002"


def test_an_unloading_is_over_before_the_cards_are_free(ollama: Engine, threads: ThreadPoolExecutor) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    begun, go_on, unloaded = Event(), Event(), Event()

    def unload(_: object) -> object:
        begun.set()
        go_on.wait(SOON)
        unloaded.set()
        return {}

    ollama.answers["/api/generate"] = unload
    program = Program()
    own = Endpoint("comfyui", 1, "http://127.0.0.1:1")

    def prepare() -> bool:
        with pytest.raises(StoppedError), gpu.lock(program.caller):
            gpu.prepare(own, "paint", load_settings().endpoints, IMAGE, program.caller)
        return unloaded.is_set()

    job = threads.submit(prepare)
    assert begun.wait(SOON)
    program.caller.stop.set()
    with pytest.raises(TimeoutError):
        job.result(1)
    go_on.set()
    assert job.result(SOON)


@pytest.mark.parametrize("pieces", [(), ("Hel",)])
def test_a_chat_is_stopped_before_and_after_its_first_piece(
    ollama: Engine, threads: ThreadPoolExecutor, pieces: tuple[str, ...]
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    ollama.answers[CHAT] = answer_of("small:latest", *pieces, end=None, held=True)
    program = Program()
    job = threads.submit(answered, "ollama:small", program)
    until(lambda: asked(ollama, CHAT))
    assert not ollama.left.wait(0.5)
    program.caller.stop.set()
    assert is_stopped(job)
    # An engine stops its work when the one who asked hangs up.
    assert ollama.left.wait(SOON)
    with gpu.lock(Program().caller):
        pass


def test_the_next_job_is_not_refused_for_one_that_was_stopped(
    unsloth: Engine, threads: ThreadPoolExecutor
) -> None:
    write_settings(UNSLOTH_BASE_URLS=unsloth.address, UNSLOTH_API_KEYS=LOCAL_KEY)
    # The app needs a moment to see that the one who asked has hung up.
    late = [1, 1, 1]

    def at_work(_: object) -> object:
        if unsloth.left.is_set():
            return {"count": late.pop() if late else 0}
        return {"count": int(asked(unsloth, CHAT))}

    unsloth.answers |= {
        CHAT: answer_of("maker/whole-GGUF", "Hel", end=None, held=True),
        "/api/inference/active-generations": at_work,
    }
    first, second = Program(), Program()
    stopped = threads.submit(answered, "unsloth:maker/whole-GGUF", first)
    until(lambda: asked(unsloth, CHAT))
    waits = threads.submit(answered, "unsloth:maker/whole-GGUF", second)
    until(lambda: second.hears("waits for its turn"))
    unsloth.answers[CHAT] = answer_of("maker/whole-GGUF", "Hello")
    first.caller.stop.set()
    assert is_stopped(stopped)
    assert waits.result(SOON)[0] == "Hello"


def test_a_decision_is_stopped(ollama: Engine, threads: ThreadPoolExecutor) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    ollama.answers[DECIDE] = Stream((), held=True)
    where, program = jobs.place(load_settings(), "ollama:judge", None, DECISION), Program()
    questions = [Question("wet", "Is it wet?")]
    job = threads.submit(jobs.decide, where, "It rains", questions, Limit(), program.caller)
    until(lambda: asked(ollama, DECIDE))
    program.caller.stop.set()
    assert is_stopped(job)
    assert ollama.left.wait(SOON)


@pytest.mark.parametrize(
    ("about", "names", "problem"),
    [(" ", ["wet"], "is empty"), ("It rains", [], "no question"), ("It rains", ["wet", "wet"], "same name")],
)
def test_a_decision_about_nothing_is_not_asked(
    ollama: Engine, about: str, names: list[str], problem: str
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    where = jobs.place(load_settings(), "ollama:judge", None, DECISION)
    questions = [Question(name, "Is it wet?") for name in names]
    with pytest.raises(WrongInputError, match=problem):
        jobs.decide(where, about, questions, Limit(), Program().caller)
    assert ollama.asked == []


def test_a_load_is_stopped_in_the_engine(unsloth: Engine, threads: ThreadPoolExecutor) -> None:
    write_settings(UNSLOTH_BASE_URLS=unsloth.address, UNSLOTH_API_KEYS=LOCAL_KEY)
    canceled = Event()

    def load(_: object) -> object:
        canceled.wait(SOON)
        return 499

    def cancel(_: object) -> object:
        canceled.set()
        return {}

    unsloth.answers |= {
        "/api/inference/loaded-models": {"data": []},
        "/api/settings/systemone": {"enabled": True, "loaded_model": None, "loading_model": None},
        "/api/inference/images/status": {"loaded": False},
        "/v1/load": load,
        "/v1/unload": cancel,
    }
    program = Program()
    job = threads.submit(answered, "unsloth:maker/plain-GGUF", program)
    until(lambda: asked(unsloth, "/v1/load"))
    program.caller.stop.set()
    assert is_stopped(job)
    assert canceled.is_set()
    assert program.hears("loading `maker/plain-GGUF`")


@pytest.mark.usefixtures("comfy_cli")
def test_an_image_is_stopped_in_its_queue_and_the_next_one_is_made(
    painter: ComfyUI, threads: ThreadPoolExecutor
) -> None:
    write_settings(COMFYUI_BASE_URLS=painter.engine.address)
    where, program = jobs.place(load_settings(), "comfyui:paint", None, IMAGE), Program()
    painter.held = True
    job = threads.submit(jobs.make, where, WorkPrompt(IMAGE, "a boat"), Limit(), program.caller)
    until(lambda: bool(painter.running))
    program.caller.stop.set()
    assert is_stopped(job)
    assert painter.running == []
    painter.held = False
    made = jobs.make(where, WorkPrompt(IMAGE, "a boat", settings={"seed": "7"}), Limit(), Program().caller)
    assert (len(made.files), made.seed, made.cost) == (1, 7, None)


def test_a_helper_is_stopped(painter: ComfyUI, comfy_cli: Path, threads: ThreadPoolExecutor) -> None:
    write_settings(COMFYUI_BASE_URLS=painter.engine.address)
    begun = comfy_cli.with_name("begun")
    hangs = f"import pathlib, time; pathlib.Path({str(begun)!r}).touch(); time.sleep(60)"
    comfy_cli.with_name("comfy_cli.py").write_text(hangs, encoding="utf-8")
    where, program = jobs.place(load_settings(), "comfyui:paint", None, IMAGE), Program()
    job = threads.submit(jobs.make, where, WorkPrompt(IMAGE, "a boat"), Limit(), program.caller)
    until(begun.exists)
    program.caller.stop.set()
    assert is_stopped(job)
    # It is ended, so nothing has to wait for it.
    with COMFY_CLI.held(SOON / 2):
        assert programs.running == {}


def test_an_answer_is_closed_when_showing_it_breaks_off(ollama: Engine) -> None:
    def answer() -> Generator[str | End]:
        yield "Hel"
        yield End(limited=False, cost=None)

    def show(_: str) -> None:
        raise KeyboardInterrupt

    begun = answer()
    here = Endpoint("ollama", 1, ollama.address)
    with pytest.raises(KeyboardInterrupt) as broken_off:
        jobs.pass_on(None, begun, here, show, Program().caller)
    # The error still holds all that was at work, so nothing is closed by being let go.
    assert broken_off.traceback
    assert list(begun) == []
