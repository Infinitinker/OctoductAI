"""engines: what a program gets of every engine, without a command line."""

from threading import Timer

import pytest
from settings_file import write_settings
from stand_in_engine import CLOUD_KEY, Engine

from octoductai import engines
from octoductai.contract.answers import Queue, State
from octoductai.contract.caller import Caller
from octoductai.contract.errors import NotRunningError, StoppedError, WrongInputError
from octoductai.settings import load_settings


@pytest.fixture(autouse=True)
def set_up(ollama: Engine, comfyui: Engine, openrouter: Engine) -> None:
    assert openrouter
    write_settings(
        OLLAMA_BASE_URLS=f"{ollama.address};http://127.0.0.1:1",
        COMFYUI_BASE_URLS=comfyui.address,
        OPENROUTER_BASE_URLS="http://cloud.example/api",
        OPENROUTER_API_KEYS=CLOUD_KEY,
    )


def test_an_engine_elsewhere_is_asked_only_when_it_is_named(openrouter: Engine) -> None:
    heard: list[str] = []
    settings, caller = load_settings(), Caller(heard.append)
    runs, missing, comfyui, elsewhere = [told for _, told in engines.status(settings, None, None, caller)]
    assert runs == State("0.40.1", ("small:latest",))
    assert isinstance(missing, NotRunningError)
    assert comfyui == State("0.47.0", queue=Queue(1, 2))
    assert elsewhere is None
    assert (heard, openrouter.asked) == ([], [])
    [(_, told)] = engines.status(settings, "openrouter", None, caller)
    assert told == State()
    assert heard == ["asking cloud.example: the question leaves this computer"]


def test_the_models_of_one_endpoint() -> None:
    [(endpoint, models)] = engines.models(load_settings(), "ollama", 1, Caller(print))
    assert endpoint.number == 1
    assert isinstance(models, list)
    assert [model.name for model in models] == [
        "small:latest",
        "judge:latest",
        "vectors:latest",
        "large:cloud",
    ]


@pytest.mark.parametrize(
    ("provider", "number", "problem"),
    [
        ("nobody", None, "there is no provider `nobody`. Providers: ollama"),
        ("ollama", 3, "has no endpoint 3"),
        (None, 1, "provider"),
    ],
)
def test_what_is_not_there_is_not_asked(provider: str | None, number: int | None, problem: str) -> None:
    with pytest.raises(WrongInputError, match=problem):
        engines.status(load_settings(), provider, number, Caller(print))


def test_the_wait_can_be_stopped(ollama: Engine) -> None:
    ollama.silent = True
    caller = Caller(print)
    Timer(0.3, caller.stop.set).start()
    with pytest.raises(StoppedError):
        engines.status(load_settings(), None, None, caller)
