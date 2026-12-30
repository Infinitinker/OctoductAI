"""providers: what each engine's answers become, and what is said when one gives none."""

import socket
import time
from dataclasses import replace
from decimal import Decimal

import pytest
from stand_in_engine import CLOUD_KEY, LOCAL_KEY, Engine

from switcherooai.asking.waiting import ask_each
from switcherooai.contract.answers import FREE, Model, Price, Queue, State
from switcherooai.contract.endpoint import Endpoint
from switcherooai.contract.errors import EngineError
from switcherooai.jobs import with_models
from switcherooai.providers import PROVIDERS, provider_of


def endpoint(provider: str, engine: Engine, key: str = "") -> Endpoint:
    return Endpoint(provider, 1, engine.address, key)


def status(asked: Endpoint) -> State:
    return provider_of(asked).status(asked)


def models(asked: Endpoint) -> list[Model]:
    return with_models()[asked.provider](asked)


def test_the_providers_in_the_order_they_are_shown() -> None:
    assert list(PROVIDERS) == ["ollama", "unsloth", "comfyui", "openrouter"]
    assert list(with_models()) == ["ollama", "unsloth", "openrouter"]


def test_ollama(ollama: Engine) -> None:
    asked = [endpoint("ollama", ollama)]
    assert ask_each(asked, status, 10) == [State("0.40.1", ("small:latest",))]
    # Neither the model for embeddings nor the one that Ollama would pass on to its cloud.
    assert ask_each(asked, models, 10) == [
        [Model("small:latest", ("text", "images")), Model("judge:latest", ("decisions",))]
    ]
    assert {authorization for _, authorization in ollama.asked} == {None}


def test_the_cloud_of_ollama_has_no_memory_to_tell_of(
    ollama: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("http_proxy", ollama.address)
    cloud = Endpoint("ollama", 2, "http://ollama.com", CLOUD_KEY)
    assert ask_each([cloud], status, 10) == [State()]
    assert ollama.asked == [("http://ollama.com/api/version", f"Bearer {CLOUD_KEY}")]


def test_unsloth(unsloth: Engine) -> None:
    asked = [endpoint("unsloth", unsloth, LOCAL_KEY)]
    assert ask_each(asked, status, 10) == [
        State("2026.12.1", ("maker/whole-GGUF", "judge-1b", "maker/painter"))
    ]
    # Not the one that is on the disk in part, the one for sound, the connected one, nor `judge-9b`.
    assert ask_each(asked, models, 10) == [
        [
            Model("maker/whole-GGUF", ("text", "images")),
            Model("maker/plain-GGUF", ("text",)),
            Model("judge-1b", ("decisions",)),
        ]
    ]
    assert {authorization for _, authorization in unsloth.asked} == {f"Bearer {LOCAL_KEY}"}


def test_comfyui(comfyui: Engine) -> None:
    assert ask_each([endpoint("comfyui", comfyui)], status, 10) == [State("0.47.0", queue=Queue(1, 2))]


@pytest.mark.usefixtures("openrouter")
def test_openrouter() -> None:
    asked = [Endpoint("openrouter", 1, "http://cloud.example/api", CLOUD_KEY)]
    assert ask_each(asked, status, 10) == [State()]
    assert ask_each(asked, models, 10) == [
        [
            Model("maker/reader:free", ("text", "images"), FREE),
            Model(
                "maker/writer",
                ("text",),
                Price(Decimal("0.000001"), Decimal("0.00001"), Decimal(0), free=False),
            ),
        ]
    ]


def test_a_request_to_this_computer_never_goes_through_a_proxy(ollama: Engine, openrouter: Engine) -> None:
    [state] = ask_each([endpoint("ollama", ollama)], status, 10)
    assert isinstance(state, State)
    assert openrouter.asked == []


def problem(provider: str, engine: Engine) -> str:
    """What is said of an engine that has a made-up key and gives no answer to use."""
    [said] = ask_each([endpoint(provider, engine, LOCAL_KEY)], status, 10)
    assert isinstance(said, EngineError)
    assert LOCAL_KEY not in str(said)
    return str(said)


@pytest.mark.parametrize("provider", list(PROVIDERS))
def test_no_error_shows_the_key_an_engine_quotes(ollama: Engine, provider: str) -> None:
    quoted = LOCAL_KEY.encode()
    first_asked = ("/api/version", "/api/health", "/system_stats", "/v1/key")
    ollama.answers = {path: {"error": LOCAL_KEY} for path in first_asked}
    ollama.code = 401
    assert f"refuses the key. Correct `{provider.upper()}_API_KEYS`" in problem(provider, ollama)
    ollama.code = 500
    assert "HTTP error 500" in problem(provider, ollama)
    ollama.code, ollama.headers = 302, {"Location": f"{ollama.address}/{LOCAL_KEY}"}
    before = len(ollama.asked)
    assert "HTTP error 302" in problem(provider, ollama)
    assert len(ollama.asked) == before + 1  # the redirect was not followed
    for raw, said in (
        (b"HTTP/1.0 200 OK\r\n\r\n" + quoted, "cannot be read"),
        (b"HTTP/1.0 200 OK\r\n\r\n\xff" + quoted, "cannot be read"),
        (b'HTTP/1.0 200 OK\r\n\r\n{"version": "' + quoted + b'"}', "cannot be read"),
        (b"HTTP/1.0 401 " + quoted + b"\r\n\r\n" + quoted, "refuses the key"),
        (quoted + b"\r\n\r\n", "cannot be read"),
        (b"", "cannot be read"),
    ):
        ollama.raw = raw
        assert said in problem(provider, ollama), raw


@pytest.mark.parametrize("shape", ["[]", "null", '"made-up-local-key"', '{"made-up-local-key": 1}', "7"])
@pytest.mark.parametrize("provider", ["ollama", "comfyui"])
def test_json_of_another_shape_is_said_to_be_no_answer(ollama: Engine, provider: str, shape: str) -> None:
    ollama.raw = f"HTTP/1.0 200 OK\r\n\r\n{shape}".encode()
    assert "cannot be read" in problem(provider, ollama)


def test_an_engine_that_wants_a_key_names_the_setting(unsloth: Engine) -> None:
    unsloth.code = 401
    [said] = ask_each([endpoint("unsloth", unsloth)], status, 10)
    assert str(said) == "asks for a key. Set `UNSLOTH_API_KEYS`"


def test_an_engine_that_does_not_run_or_hangs_leaves_the_others_their_answers(
    ollama: Engine, comfyui: Engine
) -> None:
    ollama.silent = True
    with socket.socket() as taken:
        # Bound and not listening: nothing answers at this port, and no other program can take it.
        taken.bind(("127.0.0.1", 0))
        closed = f"http://127.0.0.1:{taken.getsockname()[1]}"
        endpoints = [endpoint("ollama", ollama), replace(endpoint("unsloth", ollama), address=closed)]
        start = time.monotonic()
        hung, stopped, running = ask_each([*endpoints, endpoint("comfyui", comfyui)], status, 3)
    assert time.monotonic() - start < 5
    assert "did not answer within 3 s" in str(hung)
    assert str(stopped).startswith("does not answer. Start it, or correct its address in `UNSLOTH_BASE_URLS`")
    assert isinstance(running, State)


def test_no_endpoint_is_no_answer() -> None:
    assert ask_each([], status, 10) == []


@pytest.mark.parametrize("name", [None, 7, {"a": 1}, "two\nlines", "\x1b[31mred"])
def test_a_name_that_is_no_text_for_one_line_is_no_answer(ollama: Engine, name: object) -> None:
    ollama.answers["/api/ps"] = {"models": [{"name": name}]}
    ollama.answers["/api/tags"] = {"models": [{"name": name, "capabilities": ["completion"]}]}
    asked = [endpoint("ollama", ollama)]
    for answer in (*ask_each(asked, status, 10), *ask_each(asked, models, 10)):
        assert "cannot be read" in str(answer)


def test_json_too_deep_to_read_is_no_answer(ollama: Engine) -> None:
    ollama.raw = b"HTTP/1.0 200 OK\r\n\r\n" + b"[" * 200_000
    assert "cannot be read" in problem("ollama", ollama)


def test_an_engine_that_never_ends_its_answer_is_late(ollama: Engine) -> None:
    ollama.dripping = True
    start = time.monotonic()
    [late] = ask_each([endpoint("ollama", ollama)], status, 1)
    assert "did not answer within 1 s" in str(late)
    assert time.monotonic() - start < 3
