"""The fixtures of every test: a settings folder of its own, and stand-ins for the engines."""

import _thread
import signal
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from threading import Thread

import address_guard
import own_memory  # noqa: F401 - loading it is all it takes
import pytest
from settings_file import write_settings
from stand_in_comfyui import ComfyUI, install_comfy_cli
from stand_in_engine import (
    CLOUD_KEY,
    COMFYUI,
    NOTHING_RUNS,
    OLLAMA,
    OPENROUTER,
    UNSLOTH,
    Engine,
    allow,
    running_engine,
)
from stand_in_llama import LlamaServer

from octoductai import folders, jobs
from octoductai.logs import log
from octoductai.providers.llamacpp import serving
from octoductai.providers.openrouter import background


@pytest.fixture(autouse=True)
def only_stand_ins(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Path]:
    """Fail a test that asks any address but a stand-in's, in a program that it starts too.

    Gives the file in which the others are written down.
    """
    folder = tmp_path_factory.mktemp("addresses")
    monkeypatch.setenv(address_guard.FOLDER, str(folder))
    monkeypatch.setenv("PYTHONPATH", str(Path(address_guard.__file__).parent))
    allow(NOTHING_RUNS)
    refused = folder / address_guard.REFUSED
    yield refused
    assert not refused.exists(), refused.read_text(encoding="utf-8")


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
    """comfy-cli is installed; gives the folder in which it notes each call."""
    return install_comfy_cli()


@pytest.fixture
def llama(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LlamaServer:
    """llama.cpp is installed, with no model yet."""
    folder = tmp_path / "server"
    folder.mkdir()
    found = LlamaServer(folder)
    write_settings(**found.settings)
    free_port = serving.free_port

    def allowed_port() -> int:
        port = free_port()
        allow(port)
        return port

    monkeypatch.setattr(serving, "free_port", allowed_port)
    return found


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


@pytest.fixture
def cloud(openrouter: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Engine:
    """OpenRouter with a clock that runs faster, and the files of each job in a folder of their own."""
    write_settings(OPENROUTER_BASE_URLS="http://cloud.example/api", OPENROUTER_API_KEYS=CLOUD_KEY)
    monkeypatch.setattr(background, "POLL_SECONDS", 0)
    monkeypatch.setattr(jobs, "LOOK_SECONDS", 0.01)
    monkeypatch.chdir(tmp_path)
    return openrouter
