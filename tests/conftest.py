"""The fixtures of every test: a settings folder of its own, and stand-ins for the engines."""

import _thread
import signal
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from threading import Thread

import pytest
from settings_file import write_settings
from stand_in_comfyui import ComfyUI, install_comfy_cli
from stand_in_engine import COMFYUI, OLLAMA, OPENROUTER, UNSLOTH, Engine, running_engine

from octoductai import folders
from octoductai.logs import log


@pytest.fixture(autouse=True)
def nothing_of_the_user(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep the test, and every program it starts, from the user's settings, engines and proxy.

    The settings name no address until the test sets one: those of the example could reach a real engine.
    """
    monkeypatch.setenv(folders.E2E_KEY, str(tmp_path))
    for name in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.upper(), raising=False)
    write_settings()


@pytest.fixture(autouse=True)
def fresh_logger(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give each test a handler for its own standard error."""
    monkeypatch.setattr(log, "handlers", [])


@pytest.fixture
def ollama() -> Iterator[Engine]:
    with running_engine(dict(OLLAMA)) as engine:
        yield engine


@pytest.fixture
def unsloth() -> Iterator[Engine]:
    with running_engine(dict(UNSLOTH)) as engine:
        yield engine


@pytest.fixture
def comfyui() -> Iterator[Engine]:
    with running_engine(dict(COMFYUI)) as engine:
        yield engine


@pytest.fixture
def painter(comfyui: Engine) -> ComfyUI:
    """ComfyUI with image models."""
    return ComfyUI(comfyui)


@pytest.fixture
def comfy_cli() -> Path:
    """comfy-cli is installed; gives the file where it notes each call."""
    return install_comfy_cli()


@pytest.fixture
def openrouter(monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    """OpenRouter somewhere else: every request to `cloud.example` comes here, as the system's proxy."""
    with running_engine(dict(OPENROUTER)) as engine:
        monkeypatch.setenv("http_proxy", engine.address)
        yield engine


@pytest.fixture
def interrupt() -> Iterator[Callable[[Callable[[], bool]], None]]:
    """Ctrl+C, once something has happened: `interrupt(whether_it_has)`."""
    # Tests that a shell started in the background ignore Ctrl+C.
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    threads = []

    def when(happened: Callable[[], bool]) -> None:
        def press() -> None:
            end = time.monotonic() + 20
            while not happened() and time.monotonic() < end:
                time.sleep(0.05)
            _thread.interrupt_main()

        threads.append(Thread(target=press))
        threads[-1].start()

    yield when
    for thread in threads:
        thread.join()
    signal.signal(signal.SIGINT, before)
