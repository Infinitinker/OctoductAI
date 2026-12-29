"""End to end: the whole `switcherooai` command, in a process of its own, against stand-in engines."""

import json
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest
from settings_file import write_settings
from stand_in_engine import CLOUD_KEY, LOCAL_KEY, Engine

from switcherooai.folders import env_file

pytestmark = pytest.mark.e2e

COMMAND = Path(sysconfig.get_path("scripts")) / (
    "switcherooai.exe" if sys.platform == "win32" else "switcherooai"
)
CLOUD = "http://cloud.example/api"


def run(*arguments: str) -> subprocess.CompletedProcess[str]:
    """Run the command, and check that it shows no key and no traceback."""
    done = subprocess.run(
        [COMMAND, *arguments], capture_output=True, encoding="utf-8", timeout=60, check=False
    )
    for never in (LOCAL_KEY, CLOUD_KEY, "Traceback"):
        assert never not in done.stdout + done.stderr
    return done


@pytest.fixture
def engines(ollama: Engine, unsloth: Engine, comfyui: Engine, openrouter: Engine) -> list[Engine]:
    """Every provider with a stand-in; Ollama has a second address elsewhere, and keys are set."""
    write_settings(
        OLLAMA_BASE_URLS=f"{ollama.address};{CLOUD}",
        OLLAMA_API_KEYS=f";{CLOUD_KEY}",
        UNSLOTH_BASE_URLS=unsloth.address,
        UNSLOTH_API_KEYS=LOCAL_KEY,
        COMFYUI_BASE_URLS=comfyui.address,
        OPENROUTER_BASE_URLS=CLOUD,
        OPENROUTER_API_KEYS=CLOUD_KEY,
    )
    return [ollama, unsloth, comfyui, openrouter]


def test_from_setup_to_the_list_of_models(ollama: Engine) -> None:
    env_file().unlink()
    done = run("setup")
    assert (done.returncode, done.stdout) == (0, "")
    assert str(env_file()) in done.stderr
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    done = run("models")
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == "ollama:small:latest  text, images\nollama:judge:latest  decisions\n"


def test_nothing_leaves_the_computer_unless_a_provider_is_named(engines: list[Engine]) -> None:
    *local, elsewhere = engines
    for command in ("status", "models"):
        done = run(command, "--json")
        assert (done.returncode, done.stderr) == (0, "")
        assert json.loads(done.stdout)
    assert elsewhere.asked == []
    assert all(engine.asked for engine in local)
    done = run("status", "--provider", "openrouter")
    assert (done.returncode, done.stdout) == (0, f"openrouter ({CLOUD}): answers\n")
    assert "asking cloud.example: the question leaves this computer" in done.stderr
    assert elsewhere.asked == [(f"{CLOUD}/v1/key", f"Bearer {CLOUD_KEY}")]


def test_an_engine_that_quotes_the_key_never_shows_it(engines: list[Engine]) -> None:
    for raw in (
        f"HTTP/1.0 401 {LOCAL_KEY} {CLOUD_KEY}\r\n\r\n{LOCAL_KEY} {CLOUD_KEY}",
        f"HTTP/1.0 200 OK\r\n\r\n{LOCAL_KEY} {CLOUD_KEY}",
        f"{LOCAL_KEY} {CLOUD_KEY}\r\n\r\n",
    ):
        for engine in engines:
            engine.raw = raw.encode()
        assert run("status").returncode == 0
        assert run("models").returncode == 1
        assert run("models", "--provider", "openrouter", "--json").returncode == 1


def test_a_setting_that_cannot_be_used_is_named_without_its_value(tmp_path: Path) -> None:
    write_settings(UNSLOTH_BASE_URLS="http://127.0.0.1:1", UNSLOTH_API_KEYS=f"{LOCAL_KEY} {CLOUD_KEY}")
    done = run("status")
    assert (done.returncode, done.stdout) == (2, "")
    assert "`UNSLOTH_API_KEYS`" in done.stderr
    done = run("--env", str(tmp_path / "typo.env"), "status")
    assert (done.returncode, done.stdout) == (2, "")
    assert str(tmp_path / "typo.env") in done.stderr


def test_a_command_that_does_nothing_leaves_standard_output_empty() -> None:
    for arguments, line in (
        ((), "usage: switcherooai [-h]"),
        (("status", "--bad"), "For help, run `switcherooai status --help`"),
    ):
        done = run(*arguments)
        assert (done.returncode, done.stdout) == (2, "")
        assert line in done.stderr
    for option in ("--help", "--version"):
        done = run(option)
        assert (done.returncode, done.stderr) == (0, "")
        assert done.stdout


def test_the_module_is_the_same_command() -> None:
    done = subprocess.run(
        [sys.executable, "-P", "-m", "switcherooai", "--version"], capture_output=True, text=True, check=True
    )
    assert done.stdout == run("--version").stdout
