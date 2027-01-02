"""A provider made up here and added to the list: the app gives it everything, with no change elsewhere."""

from collections.abc import Generator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest
from asked import CALLER, endpoint
from filelock import FileLock, Timeout
from settings_file import write_settings
from stand_in_comfyui import PICTURE
from stand_in_engine import Engine

from octoductai import gpu, jobs
from octoductai.__main__ import main
from octoductai.contract.answers import FREE, Cards, End, Made, Model, Price, State
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import JobError
from octoductai.contract.model_settings import Form, Setting, taken
from octoductai.contract.prompts import PICTURE as A_PICTURE
from octoductai.contract.prompts import WorkPrompt
from octoductai.contract.provider import (
    FROM,
    IMAGE,
    TEXT,
    WITHOUT_PROMPT,
    Load,
    Messages,
    OnCards,
    Options,
    Provider,
    Work,
)
from octoductai.costs import Limit
from octoductai.folders import lock_file
from octoductai.providers import PROVIDERS
from octoductai.settings import load_settings

SCENT = "scent"
"""A kind of result that the app has never heard of."""


class MadeUp:
    """An engine in the memory of the test, which holds one model at a time."""

    def __init__(self) -> None:
        self.held: tuple[str, ...] = ("old",)
        self.working = False
        self.jobs: list[bytes] = []

    def status(self, _: Endpoint) -> State:
        return State("7.0", self.held)

    def models(self, _: Endpoint) -> list[Model]:
        # It takes 4 cents for each picture.
        price = Price(Decimal(0), Decimal(0), Decimal("0.04"), free=False)
        return [
            Model("tiny", (TEXT,), FREE),
            Model("brush", (IMAGE,), price),
            Model("nose", (SCENT, FROM[A_PICTURE], WITHOUT_PROMPT)),
            Model("far", (IMAGE,), elsewhere="far.example"),
        ]

    def look(self, _: Endpoint) -> Cards:
        return Cards(self.working, self.held)

    def unload(self, _: Endpoint) -> None:
        self.held = ()

    def load(self, _: Endpoint, model: str, kind: str) -> Load:
        def start(_: Endpoint) -> None:
            assert self.held == ()
            self.held = (f"{model} for {kind}",)

        return Load(start=start)

    def answer(
        self, _: Endpoint, model: str, messages: Messages, options: Options, _stop: Event
    ) -> Generator[str | End]:
        with pytest.raises(Timeout):
            FileLock(lock_file()).acquire(timeout=0)
        yield f"{model} got {messages[0]['content']} and {options}"
        yield End(limited=False, cost=None)

    def make(self, _: Endpoint, model: str, prompt: WorkPrompt, _stop: Event) -> Work:
        settings = [
            Setting("seed", Form.WHOLE, 1, 0, 9),
            Setting("strength", Form.OPTION, options=("low", "high")),
        ]
        values = taken(settings, prompt.settings)
        job = f"{prompt.kind} by {model} of {prompt.text or len(prompt.files)}, {values}".encode()

        def start(endpoint: Endpoint) -> None:
            if endpoint.here:
                with pytest.raises(Timeout):
                    FileLock(lock_file()).acquire(timeout=0)
            self.jobs.append(job)

        def made(_: Endpoint) -> Made | None:
            return Made([job], ["a note"], 7, Decimal("0.03")) if job in self.jobs else None

        return Work(start, made, lambda _: self.jobs.remove(job))


@pytest.fixture
def made_up(monkeypatch: pytest.MonkeyPatch, ollama: Engine) -> MadeUp:
    engine = MadeUp()
    cards = OnCards(engine.look, engine.unload, engine.load)
    provider = Provider(
        "made-up", engine.status, engine.models, answer=engine.answer, make=engine.make, cards=cards
    )
    monkeypatch.setitem(PROVIDERS, provider.name, provider)
    names = {"MADE-UP_BASE_URLS": "http://127.0.0.1:9", "MADE-UP_API_KEYS": ""}
    write_settings(OLLAMA_BASE_URLS=ollama.address, **names)
    return engine


@pytest.mark.usefixtures("made_up")
def test_it_is_shown_with_its_models(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["status", "--provider", "made-up"]) == 0
    assert capsys.readouterr().out == "made-up (http://127.0.0.1:9): answers, version 7.0, loaded: old\n"
    assert main(["models"]) == 0
    assert "made-up:tiny" in capsys.readouterr().out


def test_it_answers_with_the_cards_to_itself(
    made_up: MadeUp, ollama: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    held = ["small:latest"]
    ollama.answers["/api/ps"] = lambda _: {"models": [{"name": name} for name in held]}
    ollama.answers["/api/generate"] = lambda body: held.remove(body["model"])
    assert main(["text", "Hi", "--model", "made-up:tiny"]) == 0
    assert capsys.readouterr().out == "tiny got Hi and {}\n"
    assert held == []
    assert made_up.held == ("tiny for text",)


def test_it_makes_files_through_the_command_of_their_kind(
    made_up: MadeUp,
    ollama: Engine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    ollama.answers["/api/ps"] = {"models": []}
    command = ["image", "a boat", "--model", "made-up:brush", "--output", "boat.png"]
    assert main([*command, "--max-cost", "0.01"]) == 1
    assert "could cost $0.04, over the limit of $0.01" in capsys.readouterr().err
    assert made_up.jobs == []
    assert main([*command, "--seed", "7"]) == 0
    said = capsys.readouterr()
    assert said.out == f"{tmp_path / 'boat.png'}\na note\n"
    assert "can cost $0.04 at most" in said.err
    assert "the job cost $0.03" in said.err
    assert Path("boat.png").read_bytes() == b"image by brush of a boat, {'seed': 7}"


def test_it_passes_work_on_to_a_service_elsewhere(
    made_up: MadeUp, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    with gpu.lock(CALLER):
        assert main(["image", "a boat", "--model", "made-up:far"]) == 0
    assert "the work goes to far.example: it leaves this computer" in capsys.readouterr().err
    assert len(made_up.jobs) == 1
    assert made_up.held == ("old",)


def test_it_makes_a_kind_of_its_own(made_up: MadeUp, ollama: Engine) -> None:
    ollama.answers["/api/ps"] = {"models": []}
    [*engines, own] = load_settings().endpoints
    where = jobs.Place(own, "nose", (*engines, own))
    wanted = WorkPrompt(SCENT, files=[PICTURE], settings={"strength": "high"})
    made = jobs.make(where, wanted, Limit(), CALLER)
    assert made.files == [b"scent by nose of 1, {'strength': 'high'}"]
    assert made_up.held == ("nose for scent",)
    for wrong, problem in (
        (WorkPrompt(SCENT), "works from a file of this kind with the model `nose`: picture"),
        (WorkPrompt(SCENT, "roses", [PICTURE]), "takes no prompt"),
        (WorkPrompt(IMAGE, files=[PICTURE]), "has no model `nose` for `image`"),
        (WorkPrompt(SCENT, files=[PICTURE], settings={"size": "1x1"}), "It takes: `seed`, `strength`"),
        (WorkPrompt(SCENT, files=[PICTURE], settings={"strength": "mild"}), "one of `low`, `high`"),
        (WorkPrompt(SCENT, files=[PICTURE], settings={"seed": "10"}), "from 0 to 9"),
    ):
        with pytest.raises(JobError, match=problem):
            jobs.make(where, wrong, Limit(), CALLER)
    assert len(made_up.jobs) == 1


def test_it_says_itself_which_model_it_holds(
    made_up: MadeUp, ollama: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    ollama.answers["/api/ps"] = {"models": []}
    [*_, own] = load_settings().endpoints
    # A name that is shorter than the one asked for, which another engine would not take for the same.
    made_up.held = ("tiny",)
    knowing = replace(PROVIDERS["made-up"], holds=lambda asked, held: asked == f"{held}:newest")
    monkeypatch.setitem(PROVIDERS, "made-up", knowing)
    gpu.prepare(own, "tiny:newest", [own], TEXT, CALLER)
    assert made_up.held == ("tiny",)
    gpu.prepare(own, "tiny:older", [own], TEXT, CALLER)
    assert made_up.held == ("tiny:older for text",)


def test_it_makes_room_for_the_others_but_not_while_it_works(made_up: MadeUp, ollama: Engine) -> None:
    own, engines = endpoint("ollama", ollama), load_settings().endpoints
    made_up.working = True
    with pytest.raises(JobError, match=r"made-up \(.*is at work"):
        gpu.prepare(own, "small:latest", engines, TEXT, CALLER)
    assert made_up.held == ("old",)
    made_up.working = False
    gpu.prepare(own, "small:latest", engines, TEXT, CALLER)
    assert not made_up.held
