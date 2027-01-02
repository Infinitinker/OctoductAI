"""embedding: the numbers that stand for the meaning of texts, from stand-in engines."""

import io
import json
import sys
from typing import Any

import pytest
from settings_file import write_settings
from stand_in_engine import CLOUD_KEY, Engine

from octoductai.__main__ import main

OWN = "/api/embed"
COMMON = "/v1/embeddings"
CLOUD = "/api/v1/embeddings"
NUMBERS = [[0.5, -0.25], [1.0, 2e-08]]


def orders(engine: Engine, path: str) -> list[dict[str, Any]]:
    return [body for asked, body in engine.sent if asked == path]


def listed(*numbers: list[float]) -> list[dict[str, object]]:
    return [{"index": index, "embedding": one} for index, one in enumerate(numbers)]


@pytest.fixture
def measuring(ollama: Engine) -> Engine:
    write_settings(OLLAMA_BASE_URLS=ollama.address, DEFAULT_EMBEDDING_MODEL="ollama:vectors")
    ollama.answers[OWN] = {"model": "vectors:latest", "embeddings": NUMBERS}
    return ollama


@pytest.fixture
def app(unsloth: Engine) -> Engine:
    """Unsloth Desktop with nothing loaded."""
    write_settings(UNSLOTH_BASE_URLS=unsloth.address, DEFAULT_EMBEDDING_MODEL="unsloth:maker/vectors")
    told = {"embedding_model": "maker/vectors", "loaded": False}

    def measure(_: dict[str, Any]) -> object:
        unsloth.answers["/api/settings/embedding-model"] = told | {"loaded": True}
        # In another order than the texts.
        return {"model": "own:maker/vectors", "data": listed(*NUMBERS)[::-1]}

    def unload(_: dict[str, Any]) -> object:
        unsloth.answers["/api/settings/embedding-model"] = told
        return {}

    unsloth.answers |= {
        "/api/inference/loaded-models": {"data": []},
        "/api/settings/systemone": {
            "enabled": False,
            "models": [],
            "loaded_model": None,
            "loading_model": None,
        },
        "/api/inference/images/status": {"loaded": False},
        "/api/settings/embedding-model/unload": unload,
        COMMON: measure,
    }
    return unsloth


def test_each_text_gets_a_line(
    measuring: Engine, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO("łódź\r\n".encode())))
    assert main(["embedding", "a boat", "-"]) == 0
    assert capsys.readouterr().out == "0.5 -0.25\n1.0 2e-08\n"
    # Ollama is told to refuse a text that is too long, which it would cut.
    assert orders(measuring, OWN) == [
        {"model": "vectors:latest", "input": ["a boat", "łódź"], "truncate": False}
    ]


def test_json_holds_the_numbers_on_one_line(measuring: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["embedding", "a boat", "a ship", "--json"]) == 0
    said = capsys.readouterr().out
    assert said.count("\n") == 1
    assert json.loads(said) == {
        "model": "ollama:vectors",
        "endpoint": 1,
        "embeddings": NUMBERS,
        "cost": None,
    }
    assert len(orders(measuring, OWN)) == 1


def test_the_model_of_unsloth_gives_them_in_the_order_of_the_texts(
    app: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["embedding", "a boat", "a ship"]) == 0
    assert capsys.readouterr().out == "0.5 -0.25\n1.0 2e-08\n"
    assert orders(app, COMMON) == [{"model": "maker/vectors", "input": ["a boat", "a ship"]}]
    assert main(["status"]) == 0
    assert "loaded: maker/vectors\n" in capsys.readouterr().out
    # It makes room for another model, which then does not load here.
    app.answers["/v1/load"] = 500
    assert main(["text", "Hi", "--model", "unsloth:maker/plain-GGUF"]) == 1
    assert orders(app, "/api/settings/embedding-model/unload") == [{}]


@pytest.mark.parametrize(
    "found", [{"backend": "own", "cached": False}, {"backend": "connection", "cached": True}]
)
def test_a_model_that_is_not_here_is_never_asked(
    app: Engine, capsys: pytest.CaptureFixture[str], found: dict[str, object]
) -> None:
    app.answers["/api/settings/embedding-model/resolve"] = found
    assert main(["embedding", "a boat"]) == 1
    assert "has no model `maker/vectors` for `embedding`" in capsys.readouterr().err
    assert main(["models"]) == 0
    assert "maker/vectors" not in capsys.readouterr().out
    assert orders(app, COMMON) == []


def test_the_numbers_of_another_model_are_refused(app: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    app.answers[COMMON] = {"model": "other/vectors", "data": listed([0.5])}
    assert main(["embedding", "a boat"]) == 1
    said = capsys.readouterr()
    assert (said.out, "has another model loaded" in said.err) == ("", True)


@pytest.mark.parametrize("numbers", [[], [[0.5]], [[], []], [[0.5], [0.5, 1]], [["a"], ["b"]], [None, None]])
def test_numbers_that_are_not_one_row_for_each_text_are_refused(
    measuring: Engine, capsys: pytest.CaptureFixture[str], numbers: list[object]
) -> None:
    measuring.answers[OWN] = {"model": "vectors:latest", "embeddings": numbers}
    assert main(["embedding", "a boat", "a ship"]) == 1
    said = capsys.readouterr()
    assert (said.out, "gave an answer that cannot be read" in said.err) == ("", True)


@pytest.mark.parametrize("given", [[" "], ["a boat", ""], ["-", "-"]])
def test_no_text_is_empty(measuring: Engine, given: list[str]) -> None:
    assert main(["embedding", *given]) == 2
    assert measuring.sent == []


def test_a_text_that_is_too_long_is_said_to_be(measuring: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    measuring.answers[OWN] = 400
    assert main(["embedding", "word " * 5000]) == 1
    assert "may be too long for the model" in capsys.readouterr().err


def test_a_paid_one_tells_its_price_first(openrouter: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    write_settings(OPENROUTER_BASE_URLS="http://cloud.example/api", OPENROUTER_API_KEYS=CLOUD_KEY)
    openrouter.answers[CLOUD] = {
        "model": "maker/vectors-1",
        "data": listed(*NUMBERS),
        "usage": {"cost": 0.00002},
    }
    command = ["embedding", "a boat", "a ship", "--model", "openrouter:maker/vectors"]
    assert main([*command, "--max-cost", "0.0001"]) == 1
    said = capsys.readouterr().err
    assert "over the limit of $0.0001. Raise the limit, or name another model (`--max-cost`)" in said
    assert orders(openrouter, CLOUD) == []
    # One that the service does not take costs nothing, so nothing is said of it.
    openrouter.answers[CLOUD], answer = 429, openrouter.answers[CLOUD]
    assert main(command) == 1
    assert "what the job cost" not in capsys.readouterr().err
    openrouter.sent.clear()
    openrouter.answers[CLOUD] = answer
    assert main([*command, "--json"]) == 0
    done = capsys.readouterr()
    assert json.loads(done.out)["cost"] == 0.00002
    _, before, after = done.err.splitlines()
    # The 20 bytes of `["a boat", "a ship"]`.
    assert before.endswith("takes $10 for a million tokens read. This job can cost $0.0002 at most")
    assert after.endswith("the job cost $0.00002")
    price = {"prompt": 10.0, "completion": 0.0, "request": 0.0}
    assert orders(openrouter, CLOUD) == [
        {
            "model": "maker/vectors",
            "input": ["a boat", "a ship"],
            "provider": {"max_price": price, "require_parameters": True},
        }
    ]


def test_a_model_that_is_gone_meanwhile_is_not_asked_for_at_any_price(
    openrouter: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(OPENROUTER_BASE_URLS="http://cloud.example/api", OPENROUTER_API_KEYS=CLOUD_KEY)
    lists = iter([openrouter.answers["/api/v1/embeddings/models"]])
    openrouter.answers["/api/v1/embeddings/models"] = lambda _: next(lists, {"data": []})
    assert main(["embedding", "a boat", "--model", "openrouter:maker/vectors"]) == 1
    assert "it is gone, down, or dearer than its list says" in capsys.readouterr().err
    assert orders(openrouter, CLOUD) == []
