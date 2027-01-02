"""gpu: one heavy job at a time, and what is unloaded, or left alone, to make room for it."""

import subprocess
import sys
import time
from collections.abc import Callable
from threading import Event, Thread
from typing import Any

import psutil
import pytest
from asked import CALLER, endpoint
from stand_in_engine import LOCAL_KEY, Engine

from octoductai import gpu
from octoductai.asking import waiting
from octoductai.contract.caller import Caller
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, JobError
from octoductai.contract.provider import TEXT
from octoductai.folders import lock_file
from octoductai.providers import comfyui as comfyui_provider

HOLDER = """
import sys, time
from octoductai.contract.caller import Caller
from octoductai.gpu import lock
with lock(Caller(print)):
    print("held", flush=True)
    time.sleep(60)
"""


WRITER: dict[str, object] = {"loaded_model": None, "loading": False, "downloaded_models": []}


def holding_unsloth(engine: Engine, *names: str) -> list[str]:
    """Give the stand-in the models it holds, and let it load and unload them as the app does."""
    held = list(names)

    def load(body: dict[str, Any]) -> object:
        if held:
            return 409
        held.append("maker/plain-GGUF")
        return {"model_path": body["model_path"]}

    def unload(body: dict[str, Any]) -> object:
        if "cancel_load_request_id" not in body:
            held.remove(body["model_path"])
        return {}

    engine.answers |= {
        "/api/inference/loaded-models": lambda _: {"data": [{"id": name} for name in held]},
        "/api/settings/systemone": {
            "enabled": True,
            "loaded_model": None,
            "loading_model": None,
            "models": [],
        },
        "/api/inference/images/status": {"loaded": False},
        "/v1/load": load,
        "/v1/unload": unload,
    }
    return held


def holding_ollama(engine: Engine, *names: str) -> list[str]:
    held = list(names)
    engine.answers["/api/ps"] = lambda _: {"models": [{"name": name} for name in held]}
    engine.answers["/api/generate"] = lambda body: held.remove(body["model"])
    return held


def orders(engine: Engine) -> list[str]:
    """What the engine was told to do, without the questions that only have a body."""
    return [path for path, _ in engine.sent if path != "/v1/estimate-memory"]


def test_a_second_program_waits_until_the_first_one_ends(capsys: pytest.CaptureFixture[str]) -> None:
    with subprocess.Popen([sys.executable, "-c", HOLDER], stdout=subprocess.PIPE) as holder:
        assert holder.stdout
        assert holder.stdout.readline().strip() == b"held"
        got = Event()

        def wait_for_it() -> None:
            with gpu.lock(CALLER):
                got.set()

        waiting = Thread(target=wait_for_it)
        waiting.start()
        assert not got.wait(2)
        # Killed, so it frees nothing itself.
        holder.kill()
        assert got.wait(10)
        waiting.join()
    assert capsys.readouterr().out == ""


def test_the_lock_is_free_after_an_error() -> None:
    with pytest.raises(ZeroDivisionError), gpu.lock(CALLER):
        raise ZeroDivisionError
    start = time.monotonic()
    with gpu.lock(CALLER):
        assert time.monotonic() - start < gpu.QUIET_SECONDS


def test_a_lock_that_cannot_be_made_is_said() -> None:
    lock_file().mkdir()
    with pytest.raises(JobError, match="keeps heavy jobs apart"), gpu.lock(CALLER):
        pass


def test_the_other_engines_make_room_and_the_model_is_loaded_from_its_file(
    ollama: Engine, unsloth: Engine, comfyui: Engine
) -> None:
    in_ollama = holding_ollama(ollama, "small:latest", "judge:latest")
    in_unsloth = holding_unsloth(unsloth, "maker/whole-GGUF")
    comfyui.answers |= {
        "/system_stats": {"devices": [{"name": "card", "torch_vram_total": 1, "vram_free": 1}]},
        "/queue": {"queue_running": [], "queue_pending": []},
        "/free": {},
    }
    own = endpoint("unsloth", unsloth, LOCAL_KEY)
    elsewhere = Endpoint("ollama", 2, "http://cloud.example")
    engines = [endpoint("ollama", ollama), own, endpoint("comfyui", comfyui), elsewhere]
    gpu.prepare(own, "maker/plain-GGUF", engines, TEXT, CALLER)
    assert in_ollama == []
    assert in_unsloth == ["maker/plain-GGUF"]
    assert comfyui.sent == [("/free", {"unload_models": True, "free_memory": True})]
    assert orders(unsloth) == ["/v1/unload", "/v1/load"]
    _, order = unsloth.sent[-1]
    assert order["model_path"] == "/models/plain-Q4.gguf"
    assert order["require_idle"] is True
    assert "force_cancel_active" not in str(unsloth.sent)


def test_the_job_waits_until_no_more_memory_of_comfyui_comes_free(
    ollama: Engine, comfyui: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(comfyui_provider, "SETTLED_SECONDS", 0.3)
    monkeypatch.setattr(comfyui_provider, "STEP_SECONDS", 0.01)
    holding_ollama(ollama)
    # ComfyUI counts none of this as its own, and frees it in steps.
    free = iter([1, 1, 2, 2, 3])
    last = [0]

    def stats(_: object) -> object:
        last[0] = next(free, 4)
        return {"devices": [{"name": "card", "torch_vram_total": 1, "vram_free": last[0]}]}

    comfyui.answers |= {
        "/system_stats": stats,
        "/queue": {"queue_running": [], "queue_pending": []},
        "/free": {},
    }
    own = endpoint("ollama", ollama)
    engines = [own, endpoint("comfyui", comfyui)]
    gpu.prepare(own, "small:latest", engines, TEXT, CALLER)
    assert orders(comfyui) == ["/free"]
    assert last == [4]
    # A model that is there has its room, so what ComfyUI may hold stays.
    holding_ollama(ollama, "small:latest")
    gpu.prepare(own, "small:latest", engines, TEXT, CALLER)
    assert orders(comfyui) == ["/free"]


def test_a_model_that_is_loaded_stays(ollama: Engine, unsloth: Engine) -> None:
    holding_ollama(ollama)
    holding_unsloth(unsloth, "maker/whole-GGUF")
    own = endpoint("unsloth", unsloth)
    gpu.prepare(own, "maker/whole-GGUF", [own, endpoint("ollama", ollama)], TEXT, CALLER)
    holding_ollama(ollama, "small:latest", "judge:latest")
    unsloth.answers["/api/inference/loaded-models"] = {"data": []}
    own = endpoint("ollama", ollama)
    # Ollama swaps its models by itself.
    for model in ("small:latest", "other:latest"):
        gpu.prepare(own, model, [own, endpoint("unsloth", unsloth)], TEXT, CALLER)
    assert orders(ollama) == orders(unsloth) == []


@pytest.mark.parametrize(
    ("path", "answer"),
    [
        ("/api/inference/active-generations", {"count": 1}),
        ("/api/inference/load-progress", {"phase": "loading"}),
        ("/api/train/status", {"is_training_running": True}),
        ("/api/inference/images/generate-progress", {"active": True}),
        ("/api/inference/video/load-progress", {"phase": "downloading"}),
        ("/api/settings/systemone", {"loading_model": "judge-9b", "loaded_model": None}),
        ("/api/inference/audio/stt/status", {"own": {**WRITER, "loading": True}}),
    ],
)
def test_an_engine_at_work_is_left_alone(
    ollama: Engine, unsloth: Engine, path: str, answer: dict[str, object]
) -> None:
    holding_ollama(ollama, "small:latest")
    holding_unsloth(unsloth, "maker/whole-GGUF")
    unsloth.answers[path] = answer
    engines = [endpoint("ollama", ollama), endpoint("unsloth", unsloth)]
    # Also when the job is for that engine itself, or its model is there.
    for own in engines:
        with pytest.raises(JobError, match=r"unsloth \(.*is at work on something else"):
            gpu.prepare(own, "maker/whole-GGUF", engines, TEXT, CALLER)
    assert orders(ollama) == orders(unsloth) == []


def test_a_queue_of_comfyui_is_left_alone(ollama: Engine, comfyui: Engine) -> None:
    own = endpoint("ollama", ollama)
    with pytest.raises(JobError, match=r"comfyui \(.*is at work"):
        gpu.prepare(own, "small:latest", [own, endpoint("comfyui", comfyui)], TEXT, CALLER)
    assert comfyui.sent == []


def test_a_job_that_comes_to_comfyui_meanwhile_is_left_alone(ollama: Engine, comfyui: Engine) -> None:
    queues = iter([[], [["job"]]])
    comfyui.answers |= {
        "/system_stats": {"devices": [{"name": "card", "torch_vram_total": 8 * 1024**3}]},
        "/queue": lambda _: {"queue_running": next(queues), "queue_pending": []},
    }
    own = endpoint("ollama", ollama)
    with pytest.raises(JobError, match="is at work"):
        gpu.prepare(own, "small:latest", [own, endpoint("comfyui", comfyui)], TEXT, CALLER)
    assert comfyui.sent == []


def test_an_engine_that_runs_and_does_not_tell_may_hold_the_cards(ollama: Engine, unsloth: Engine) -> None:
    own, other = endpoint("ollama", ollama), endpoint("unsloth", unsloth, LOCAL_KEY)
    unsloth.code = 401
    with pytest.raises(JobError, match=r"Correct `UNSLOTH_API_KEYS`.*the job was not started") as refused:
        gpu.prepare(own, "small:latest", [own, other], TEXT, CALLER)
    assert LOCAL_KEY not in str(refused.value)


@pytest.mark.parametrize("raw", [b"", b"not HTTP\r\n\r\n", b"HTTP/1.0 200 OK\r\nContent-Length: 9\r\n\r\n{"])
def test_an_engine_that_breaks_off_may_hold_the_cards(ollama: Engine, comfyui: Engine, raw: bytes) -> None:
    comfyui.raw = raw
    own = endpoint("ollama", ollama)
    with pytest.raises(JobError, match="the job was not started"):
        gpu.prepare(own, "small:latest", [own, endpoint("comfyui", comfyui)], TEXT, CALLER)


@pytest.mark.parametrize("name", [None, "two\nlines", "\x1b[31mred"])
def test_a_name_that_cannot_be_shown_ends_the_job(ollama: Engine, unsloth: Engine, name: object) -> None:
    unsloth.answers["/api/inference/images/status"] = {"loaded": True, "repo_id": name}
    own = endpoint("ollama", ollama)
    with pytest.raises(JobError, match="the job was not started"):
        gpu.prepare(own, "small:latest", [own, endpoint("unsloth", unsloth)], TEXT, CALLER)


def test_one_engine_with_two_addresses_keeps_the_model_of_the_job(unsloth: Engine) -> None:
    holding_unsloth(unsloth, "maker/whole-GGUF")
    own = endpoint("unsloth", unsloth)
    other = Endpoint("unsloth", 2, unsloth.address.replace("127.0.0.1", "localhost"))
    for one in (own, other):
        gpu.prepare(one, "maker/whole-GGUF", [own, other], TEXT, CALLER)
    assert orders(unsloth) == []


@pytest.mark.parametrize(
    ("asked", "loaded", "stays"),
    [
        ("maker/a:Q8", {"id": "maker/a", "quant": "Q8"}, True),
        ("maker/a", {"id": "maker/a", "quant": "Q8"}, True),
        ("maker/a:Q8", {"id": "maker/a:Q8", "quant": "Q8"}, True),
        ("maker/a:Q8", {"id": "maker/a", "quant": "Q4"}, False),
        ("maker/a:Q8", {"id": "maker/a"}, False),
    ],
)
def test_another_quantization_is_another_model(
    unsloth: Engine, asked: str, loaded: dict[str, str], *, stays: bool
) -> None:
    holding_unsloth(unsloth)
    unsloth.answers["/api/inference/loaded-models"] = {"data": [loaded]}
    unsloth.answers["/v1/unload"] = 409
    own = endpoint("unsloth", unsloth)
    if stays:
        gpu.prepare(own, asked, [own], TEXT, CALLER)
    else:
        # The app refuses to unload for work that began meanwhile.
        with pytest.raises(JobError, match="is at work on something else"):
            gpu.prepare(own, asked, [own], TEXT, CALLER)
    assert orders(unsloth) == ([] if stays else ["/v1/unload"])


def test_an_engine_that_does_not_run_is_not_there(ollama: Engine) -> None:
    own = endpoint("ollama", ollama)
    gpu.prepare(own, "small:latest", [own, Endpoint("comfyui", 1, "http://127.0.0.1:1")], TEXT, CALLER)


def test_an_engine_that_keeps_its_memory_ends_the_job(
    monkeypatch: pytest.MonkeyPatch, ollama: Engine, unsloth: Engine
) -> None:
    monkeypatch.setattr(gpu, "FREE_SECONDS", 1)
    unsloth.answers |= {
        "/v1/unload": {},
        "/api/settings/systemone/unload": {},
        "/api/inference/images/unload": {},
    }
    unsloth.answers["/api/inference/images/status"] = {
        "loaded": True,
        "repo_id": "maker/painter",
        "resident_load_id": 7,
    }
    own = endpoint("ollama", ollama)
    with pytest.raises(JobError, match="did not free the graphics cards in time"):
        gpu.prepare(own, "small:latest", [own, endpoint("unsloth", unsloth)], TEXT, CALLER)
    assert ("/api/inference/images/unload", {"expected_load_id": 7}) in unsloth.sent


def test_a_load_needs_free_memory(monkeypatch: pytest.MonkeyPatch, unsloth: Engine) -> None:
    holding_unsloth(unsloth)
    unsloth.answers["/v1/estimate-memory"] = {
        "available": True,
        "total_bytes": 30 * 1024**3,
        "gpu_bytes": 20 * 1024**3,
        "gpu_floor_bytes": None,
    }
    unsloth.answers["/api/system"] = {"gpu": {"devices": [{"vram_free_bytes": 12 * 1024**3}]}}
    memory = type("Memory", (), {"available": 21 * 1024**3})
    monkeypatch.setattr(psutil, "virtual_memory", lambda: memory)
    own = endpoint("unsloth", unsloth)
    # 10 GB that go to no card, 8 GB that do not fit there, and 4 GB to spare.
    with pytest.raises(JobError, match=r"Needed: 22\.0 GB, free: 21\.0 GB"):
        gpu.prepare(own, "maker/plain-GGUF", [own], TEXT, CALLER)
    assert orders(unsloth) == []


@pytest.mark.parametrize("path", ["/models/folder", "", None])
def test_a_model_in_no_single_file_is_not_loaded(unsloth: Engine, path: str | None) -> None:
    holding_unsloth(unsloth)
    unsloth.answers["/api/models/cached-model-path"] = {"path": path}
    own = endpoint("unsloth", unsloth)
    with pytest.raises((JobError, EngineError)):
        gpu.prepare(own, "maker/plain-GGUF", [own], TEXT, CALLER)
    assert orders(unsloth) == []


@pytest.mark.parametrize("answer", [{}, 404])
def test_ctrl_c_stops_only_the_load_of_this_job(
    unsloth: Engine, interrupt: Callable[[Callable[[], bool]], None], answer: object
) -> None:
    holding_unsloth(unsloth)
    canceled = Event()

    def load(_: object) -> object:
        canceled.wait(10)
        return 499

    def unload(_: object) -> object:
        canceled.set()
        return answer

    unsloth.answers |= {"/v1/load": load, "/v1/unload": unload}
    own = endpoint("unsloth", unsloth)
    interrupt(lambda: "/v1/load" in orders(unsloth))
    told: list[str] = []
    with pytest.raises(KeyboardInterrupt), gpu.lock(CALLER):
        gpu.prepare(own, "maker/plain-GGUF", [own], TEXT, Caller(told.append))
    assert any("unsloth did not confirm the stop" in line for line in told) == (answer == 404)
    (_, loaded), (stopped, body) = unsloth.sent[-2:]
    assert stopped == "/v1/unload"
    assert body == {"model_path": loaded["model_path"], "cancel_load_request_id": loaded["load_request_id"]}
    with gpu.lock(CALLER):
        pass


@pytest.mark.parametrize("ending", [SystemExit(143), RuntimeError()])
def test_a_load_is_stopped_whatever_ends_the_wait(
    unsloth: Engine, monkeypatch: pytest.MonkeyPatch, ending: BaseException
) -> None:
    holding_unsloth(unsloth)
    ask_one = waiting.ask_one

    def ended(*arguments: Any) -> object:  # noqa: ANN401 - as `ask_one`
        told = ask_one(*arguments)
        if orders(unsloth) == ["/v1/load"]:
            raise ending
        return told

    monkeypatch.setattr(gpu, "ask_one", ended)
    own = endpoint("unsloth", unsloth)
    with pytest.raises(type(ending)):
        gpu.prepare(own, "maker/plain-GGUF", [own], TEXT, CALLER)
    assert unsloth.sent[-1][1].keys() == {"model_path", "cancel_load_request_id"}
