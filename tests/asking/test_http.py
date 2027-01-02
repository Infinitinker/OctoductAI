"""http: the way of a request, and what is said of an engine that gives no answer to use."""

import pytest
from asked import endpoint, models, status
from stand_in_engine import LOCAL_KEY, Engine

from octoductai.asking.http import download, order
from octoductai.asking.waiting import ask_each
from octoductai.contract.answers import State
from octoductai.contract.errors import EngineError
from octoductai.providers import PROVIDERS


def test_a_request_to_this_computer_never_goes_through_a_proxy(ollama: Engine, openrouter: Engine) -> None:
    [state] = ask_each([endpoint("ollama", ollama)], status, None, 10)
    assert isinstance(state, State)
    assert openrouter.asked == []
    assert ollama.got["User-Agent"] == "client"


def problem(provider: str, engine: Engine) -> str:
    """What is said of an engine that has a made-up key and gives no answer to use."""
    [said] = ask_each([endpoint(provider, engine, LOCAL_KEY)], status, None, 10)
    assert isinstance(said, EngineError)
    assert LOCAL_KEY not in str(said)
    return str(said)


@pytest.mark.parametrize("provider", [name for name, one in PROVIDERS.items() if not one.started])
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
    [said] = ask_each([endpoint("unsloth", unsloth)], status, None, 10)
    assert str(said) == "asks for a key. Set `UNSLOTH_API_KEYS`"


@pytest.mark.parametrize("name", [None, 7, {"a": 1}, "two\nlines", "\x1b[31mred"])
def test_a_name_that_is_no_text_for_one_line_is_no_answer(ollama: Engine, name: object) -> None:
    ollama.answers["/api/ps"] = {"models": [{"name": name}]}
    ollama.answers["/api/tags"] = {"models": [{"name": name, "capabilities": ["completion"]}]}
    asked = [endpoint("ollama", ollama)]
    for answer in (*ask_each(asked, status, None, 10), *ask_each(asked, models, None, 10)):
        assert "cannot be read" in str(answer)


def test_json_too_deep_to_read_is_no_answer(ollama: Engine) -> None:
    ollama.raw = b"HTTP/1.0 200 OK\r\n\r\n" + b"[" * 200_000
    assert "cannot be read" in problem("ollama", ollama)


def test_an_order_that_the_system_gives_up_names_no_time(
    ollama: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def given_up(*_: object, **__: object) -> None:
        raise TimeoutError

    monkeypatch.setattr("http.client.HTTPConnection.getresponse", given_up)
    with pytest.raises(EngineError, match="cannot be read"):
        order(endpoint("ollama", ollama), "/api/generate", {})


def test_a_file_comes_whole(comfyui: Engine) -> None:
    content = bytes(range(256))
    comfyui.answers["/view"] = lambda _: content
    assert download(endpoint("comfyui", comfyui), "/view?filename=kept") == content
