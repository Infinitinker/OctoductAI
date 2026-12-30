"""A provider made up here and added to the list: the app gives it everything, with no change elsewhere."""

from collections.abc import Iterator

import pytest
from asked import endpoint
from filelock import FileLock, Timeout
from settings_file import write_settings
from stand_in_engine import Engine

from switcherooai import gpu
from switcherooai.cli import main
from switcherooai.contract.answers import FREE, Cards, End, Model, State
from switcherooai.contract.endpoint import Endpoint
from switcherooai.contract.errors import JobError
from switcherooai.contract.provider import TEXT, Load, Messages, OnCards, Options, Provider
from switcherooai.folders import lock_file
from switcherooai.logs import log
from switcherooai.providers import PROVIDERS
from switcherooai.settings import load_settings


class MadeUp:
    """An engine in the memory of the test, which holds one model at a time."""

    def __init__(self) -> None:
        self.held: tuple[str, ...] = ("old",)
        self.working = False

    def status(self, _: Endpoint) -> State:
        return State("7.0", self.held)

    def models(self, _: Endpoint) -> list[Model]:
        return [Model("tiny", (TEXT,), FREE)]

    def look(self, _: Endpoint) -> Cards:
        return Cards(self.working, self.held)

    def unload(self, _: Endpoint) -> None:
        self.held = ()

    def load(self, _: Endpoint, model: str, service: str) -> Load:
        def start(_: Endpoint) -> None:
            assert self.held == ()
            self.held = (f"{model} for {service}",)

        return Load(start=start)

    def chat(self, _: Endpoint, model: str, messages: Messages, options: Options) -> Iterator[str | End]:
        with pytest.raises(Timeout):
            FileLock(lock_file()).acquire(timeout=0)
        yield f"{model} got {messages[0]['content']} and {options}"
        yield End(limited=False, cost=None)


@pytest.fixture
def made_up(monkeypatch: pytest.MonkeyPatch, ollama: Engine) -> MadeUp:
    engine = MadeUp()
    cards = OnCards(engine.look, engine.unload, engine.load)
    provider = Provider("made-up", engine.status, engine.models, chat=engine.chat, cards=cards)
    monkeypatch.setitem(PROVIDERS, provider.name, provider)
    monkeypatch.setattr(log, "handlers", [])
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
    assert main(["chat", "Hi", "--model", "made-up:tiny"]) == 0
    assert capsys.readouterr().out == "tiny got Hi and {}\n"
    assert held == []
    assert made_up.held == ("tiny for text",)


def test_it_makes_room_for_the_others_but_not_while_it_works(made_up: MadeUp, ollama: Engine) -> None:
    own, engines = endpoint("ollama", ollama), load_settings().endpoints
    made_up.working = True
    with pytest.raises(JobError, match=r"made-up \(.*is at work"):
        gpu.prepare(own, "small:latest", engines, TEXT)
    assert made_up.held == ("old",)
    made_up.working = False
    gpu.prepare(own, "small:latest", engines, TEXT)
    assert not made_up.held
