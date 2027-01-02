"""End to end: the whole `octoductai` command, in a process of its own, against stand-in engines."""

import json
import signal
import subprocess
import sys
import sysconfig
import time
from pathlib import Path
from threading import Event
from typing import Any

import pytest
from settings_file import write_settings
from stand_in_comfyui import PICTURE, ComfyUI
from stand_in_engine import CLOUD_KEY, LOCAL_KEY, Engine, answer_of

from octoductai.folders import env_file

pytestmark = pytest.mark.e2e

COMMAND = Path(sysconfig.get_path("scripts")) / (
    "octoductai.exe" if sys.platform == "win32" else "octoductai"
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
def engines(
    ollama: Engine, unsloth: Engine, painter: ComfyUI, comfy_cli: Path, openrouter: Engine
) -> list[Engine]:
    """Every provider with a stand-in; Ollama has a second address elsewhere, and keys are set."""
    assert comfy_cli.parent.exists()
    comfyui = painter.engine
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
    assert done.stdout.splitlines() == [
        "ollama:small:latest    text, reads-pictures",
        "ollama:judge:latest    decision",
        "ollama:vectors:latest  embedding",
        "ollama:large:cloud     text  in the cloud, at ollama.com",
    ]


def test_a_picture_from_a_prompt_through_a_pipe(painter: ComfyUI, comfy_cli: Path, tmp_path: Path) -> None:
    assert comfy_cli.parent.exists()
    write_settings(COMFYUI_BASE_URLS=painter.engine.address, DEFAULT_IMAGE_MODEL="comfyui:paint")
    made = tmp_path / "boat.png"
    done = subprocess.run(
        [COMMAND, "image", "-", "--output", made],
        input="a boat \N{SAILBOAT}\n",
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=True,
    )
    assert done.stdout == f"{made}\n"
    assert "a boat" not in done.stderr
    assert made.read_bytes() == PICTURE
    [order] = painter.orders
    assert order["prompt"]["2"]["inputs"]["text"] == "a boat \N{SAILBOAT}"


def test_setup_without_a_terminal_installs_nothing() -> None:
    done = run("setup")
    assert (done.returncode, done.stdout) == (0, "")
    assert "octoductai setup --install comfy-cli" in done.stderr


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
        ((), "usage: octoductai [-h]"),
        (("status", "--bad"), "For help, run `octoductai status --help`"),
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
        [sys.executable, "-P", "-m", "octoductai", "--version"], capture_output=True, text=True, check=True
    )
    assert done.stdout == run("--version").stdout


def closed(*arguments: str, both: bool = False) -> tuple[int, str]:
    """Run the command while nobody reads its output, or what it says either; its code and what it said."""
    with subprocess.Popen(
        [COMMAND, *arguments], stdout=subprocess.PIPE, stderr=subprocess.STDOUT if both else subprocess.PIPE
    ) as process:
        assert process.stdout
        process.stdout.close()
        said = process.stderr.read().decode("utf-8") if process.stderr else ""
        return process.wait(30), said


@pytest.mark.parametrize("arguments", [["--help"], ["text", "--help"], ["--version"], ["status"], ["models"]])
def test_a_reader_that_closes_the_output_at_once_is_no_error(ollama: Engine, arguments: list[str]) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    assert closed(*arguments) == (0, "")
    assert closed(*arguments, both=True) == (0, "")


def test_a_closed_output_leaves_the_exit_code_as_it_is(ollama: Engine) -> None:
    ollama.code = 500
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    for arguments, code in (
        (["models", "--json"], 1),
        (["text", "Hi", "--model", "ollama:small"], 1),
        (["text", "--no-such-option"], 2),
        ([], 2),
    ):
        told, said = closed(*arguments)
        assert told == code
        assert said
        assert "Errno" not in said
        assert closed(*arguments, both=True) == (code, "")


def test_a_reader_that_closes_the_output_early_is_no_error(ollama: Engine) -> None:
    listed = [{"name": f"model-{number}", "capabilities": ["completion"]} for number in range(5000)]
    ollama.answers["/api/tags"] = {"models": listed}
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    with subprocess.Popen([COMMAND, "models"], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        assert process.stdout
        assert process.stderr
        assert process.stdout.readline().startswith(b"ollama:model-0 ")
        process.stdout.close()
        assert process.stderr.read() == b""
        assert process.wait(30) == 0


def leave_early(*arguments: str) -> tuple[int, str]:
    """Read the beginning of an answer and close it; the command's code and what it said."""
    with subprocess.Popen(
        [COMMAND, "text", "Hi", *arguments], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as process:
        assert process.stdout
        assert process.stderr
        assert process.stdout.read(3) == b"Hel"
        process.stdout.close()
        said = process.stderr.read().decode("utf-8")
        return process.wait(30), said


# More than a pipe holds, so that the command still writes when its reader leaves.
LONG = ["Hello " * 200] * 200


def test_a_chat_ends_when_its_reader_leaves_and_waits_until_the_engine_is_done(unsloth: Engine) -> None:
    write_settings(UNSLOTH_BASE_URLS=unsloth.address, UNSLOTH_API_KEYS=LOCAL_KEY)
    path_of_text = "/v1/chat/completions"
    # The app needs a moment to see that the one who asked has hung up.
    late = [1, 1, 1]

    def at_work(_: object) -> object:
        if unsloth.left.is_set():
            return {"count": late.pop() if late else 0}
        return {"count": int(any(path == path_of_text for path, _ in unsloth.sent))}

    unsloth.answers |= {
        path_of_text: answer_of("maker/whole-GGUF", *LONG, end=None, held=True),
        "/api/inference/active-generations": at_work,
    }
    assert leave_early("--model", "unsloth:maker/whole-GGUF") == (0, "")
    assert unsloth.left.is_set()
    assert late == []


def test_a_paid_chat_whose_reader_leaves_still_tells_its_cost(openrouter: Engine) -> None:
    write_settings(OPENROUTER_BASE_URLS=CLOUD, OPENROUTER_API_KEYS=CLOUD_KEY)
    openrouter.answers["/api/v1/chat/completions"] = answer_of("maker/writer", *LONG, end=None, held=True)
    code, said = leave_early("--model", "openrouter:maker/writer")
    assert code == 0
    assert "what the job cost" in said.splitlines()[-1]
    assert openrouter.left.wait(30)


@pytest.mark.skipif(sys.platform == "win32", reason="the outputs of a Linux shell")
def test_an_output_that_was_never_there_is_no_error_and_a_full_one_is(ollama: Engine) -> None:
    ollama.answers["/v1/chat/completions"] = answer_of("small:latest", "Hello")
    write_settings(OLLAMA_BASE_URLS=ollama.address, DEFAULT_TEXT_MODEL="ollama:small")
    for arguments in ("--version", "--help", "status", "text Hi"):
        for output, fine in ((">&-", True), (">/dev/full", False)):
            done = subprocess.run(
                ["/bin/sh", "-c", f'"$0" {arguments} {output}', COMMAND],
                capture_output=True,
                timeout=60,
                check=False,
            )
            assert done.returncode == (0 if fine else 1)
            told = b"octoductai: the result could not be written out in full: No space left on device. Free"
            assert (told in done.stderr) != fine
            assert b"Traceback" not in done.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="Windows sends Ctrl+C to a whole console, the tests' too")
def test_ctrl_c_ends_the_wait_at_once(ollama: Engine, request: pytest.FixtureRequest) -> None:
    # Tests that a shell started in the background ignore Ctrl+C, and the command would take that over.
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    request.addfinalizer(lambda: signal.signal(signal.SIGINT, before))
    ollama.silent = True
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    with subprocess.Popen([COMMAND, "models"], stderr=subprocess.PIPE) as process:
        while not ollama.asked:
            time.sleep(0.05)
        start = time.monotonic()
        process.send_signal(signal.SIGINT)
        assert process.stderr
        assert process.stderr.read() == b"octoductai: stopped with Ctrl+C\n"
        assert process.wait(30) == 130
    assert time.monotonic() - start < 3


def test_a_second_job_waits_for_the_first(ollama: Engine) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address, DEFAULT_TEXT_MODEL="ollama:small")
    path = "/v1/chat/completions"
    ollama.answers[path] = answer_of("small:latest", "first", end=None, held=True)
    with subprocess.Popen([COMMAND, "text", "Hi"], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as first:
        while not ollama.sent:
            time.sleep(0.05)
        ollama.answers[path] = answer_of("small:latest", "second")
        with subprocess.Popen(
            [COMMAND, "text", "Hi"], stdout=subprocess.PIPE, stderr=subprocess.PIPE
        ) as second:
            assert second.stderr
            said = second.stderr.readline().decode("utf-8")
            assert "another job is using the graphics cards. This one waits for its turn" in said
            assert len(ollama.sent) == 1
            # The first one answers as it arrives, then ends without freeing anything itself.
            assert first.stdout
            assert first.stdout.read(5) == b"first"
            first.kill()
            assert second.communicate(timeout=60)[0].decode("utf-8").strip() == "second"
            assert second.returncode == 0


@pytest.mark.skipif(sys.platform == "win32", reason="Windows sends Ctrl+C to a whole console, the tests' too")
def test_ctrl_c_ends_a_job(ollama: Engine, request: pytest.FixtureRequest) -> None:
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    request.addfinalizer(lambda: signal.signal(signal.SIGINT, before))
    ollama.answers["/v1/chat/completions"] = answer_of("small:latest", "Hel", end=None, held=True)
    write_settings(OLLAMA_BASE_URLS=ollama.address, DEFAULT_TEXT_MODEL="ollama:small")
    with subprocess.Popen([COMMAND, "text", "Hi"], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        assert process.stdout
        assert process.stdout.read(3) == b"Hel"
        process.send_signal(signal.SIGINT)
        rest, said = process.communicate(timeout=30)
    assert (process.returncode, rest) == (130, b"\n")
    assert said == b"octoductai: stopped with Ctrl+C\n"


def wait_for_the_job(painter: ComfyUI, process: subprocess.Popen[bytes]) -> None:
    while not painter.running:
        assert process.poll() is None, "the command ended before its job began"
        time.sleep(0.05)


@pytest.fixture(params=["SIGTERM", "SIGHUP"])
def ending(request: pytest.FixtureRequest) -> signal.Signals:
    """A signal that ends the command as Ctrl+C does; Windows has neither."""
    if sys.platform == "win32":
        pytest.skip("Windows has no such signals")
    return signal.Signals[request.param]


@pytest.mark.usefixtures("comfy_cli")
def test_a_signal_stops_an_image_in_comfyui_and_leaves_no_prompt(
    painter: ComfyUI, ending: signal.Signals
) -> None:
    painter.held = True
    write_settings(COMFYUI_BASE_URLS=painter.engine.address, DEFAULT_IMAGE_MODEL="comfyui:paint")
    with subprocess.Popen([COMMAND, "image", "Hi"], stderr=subprocess.PIPE) as process:
        wait_for_the_job(painter, process)
        process.send_signal(ending)
        _, said = process.communicate(timeout=30)
    assert process.returncode == 128 + ending
    assert said.decode().endswith(f"octoductai: stopped by the signal {ending.name}\n")
    assert painter.running == []
    [order] = painter.orders
    assert ("/history", {"delete": [order["prompt_id"]]}) in painter.engine.sent


@pytest.mark.usefixtures("comfy_cli")
def test_a_second_signal_does_not_break_the_cleaning_up_off(painter: ComfyUI, ending: signal.Signals) -> None:
    painter.held = True
    write_settings(COMFYUI_BASE_URLS=painter.engine.address, DEFAULT_IMAGE_MODEL="comfyui:paint")
    with subprocess.Popen([COMMAND, "image", "Hi"], stderr=subprocess.PIPE) as process:

        def interrupt(body: dict[str, Any]) -> object:
            process.send_signal(ending)
            time.sleep(0.5)
            return painter.interrupt(body)

        painter.engine.answers["/interrupt"] = interrupt
        wait_for_the_job(painter, process)
        process.send_signal(ending)
        process.communicate(timeout=30)
    assert process.returncode == 128 + ending
    assert painter.running == []
    assert painter.engine.sent[-1][0] == "/history"


def test_a_signal_stops_a_load(unsloth: Engine, ending: signal.Signals) -> None:
    write_settings(UNSLOTH_BASE_URLS=unsloth.address, DEFAULT_TEXT_MODEL="unsloth:maker/plain-GGUF")
    begun, canceled = Event(), Event()

    def load(_: object) -> object:
        begun.set()
        canceled.wait(30)
        return 499

    def unload(body: dict[str, object]) -> object:
        if "cancel_load_request_id" in body:
            canceled.set()
        return {}

    unsloth.answers |= {
        "/api/inference/loaded-models": {"data": []},
        "/api/settings/systemone": {"loaded_model": None, "loading_model": None},
        "/api/inference/images/status": {"loaded": False},
        "/v1/load": load,
        "/v1/unload": unload,
    }
    with subprocess.Popen([COMMAND, "text", "Hi"], stderr=subprocess.PIPE) as process:
        assert begun.wait(30)
        process.send_signal(ending)
        process.communicate(timeout=30)
    assert process.returncode == 128 + ending
    assert canceled.is_set()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows sends Ctrl+C to a whole console, the tests' too")
@pytest.mark.usefixtures("comfy_cli")
def test_ctrl_c_ends_an_image_in_comfyui_too(painter: ComfyUI, request: pytest.FixtureRequest) -> None:
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    request.addfinalizer(lambda: signal.signal(signal.SIGINT, before))
    painter.held = True
    write_settings(COMFYUI_BASE_URLS=painter.engine.address, DEFAULT_IMAGE_MODEL="comfyui:paint")
    with subprocess.Popen([COMMAND, "image", "Hi"], stderr=subprocess.PIPE) as process:
        wait_for_the_job(painter, process)
        process.send_signal(signal.SIGINT)
        _, said = process.communicate(timeout=30)
    assert process.returncode == 130
    assert said.endswith(b"octoductai: stopped with Ctrl+C\n")
    assert painter.running == []
