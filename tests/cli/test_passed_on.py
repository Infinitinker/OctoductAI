"""A model that an engine on this computer passes on to a service elsewhere, as Ollama does with its cloud."""

import json

import pytest
from asked import CALLER
from settings_file import write_settings
from stand_in_engine import Engine, answer_of

from octoductai import gpu
from octoductai.__main__ import main

CHAT = "/v1/chat/completions"
DECIDE = "/v1/systemone"
EMBED = "/api/embed"
LEAVES = "octoductai: the work goes to ollama.com: it leaves this computer"
REMOTE = {"remote_host": "https://ollama.com:443", "capabilities": ["completion", "decision", "embedding"]}
TEXT = ["text", "Hi", "--model", "ollama:large:cloud"]
DECISION = ["decision", "It rains.", "--yes-no", "Is it wet?", "--model", "ollama:large:cloud"]
EMBEDDING = ["embedding", "Hi", "--model", "ollama:large:cloud"]
JOBS = {CHAT: TEXT, DECIDE: DECISION, EMBED: EMBEDDING}


@pytest.fixture
def app(ollama: Engine) -> Engine:
    """Ollama with a model of its cloud, which answers by the name that the model has there."""
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    ollama.answers |= {
        "/api/tags": {"models": [{"name": "large:cloud", **REMOTE}]},
        CHAT: answer_of("large", "Hello"),
        DECIDE: {"model": "large", "answers": {"yes-no": {"type": "noul", "noul": 0.75}}},
        EMBED: {"model": "large", "embeddings": [[0.5, 1]]},
    }
    return ollama


@pytest.mark.parametrize(
    ("path", "printed"), [(CHAT, "Hello\n"), (DECIDE, "yes (yes: 75.0%, no: 25.0%)\n"), (EMBED, "0.5 1.0\n")]
)
def test_it_says_that_it_leaves_and_needs_no_card(
    app: Engine, capsys: pytest.CaptureFixture[str], path: str, printed: str
) -> None:
    # Another job has the cards, and a model is loaded: neither is any matter.
    with gpu.lock(CALLER):
        assert main([*JOBS[path], "--no-cap"]) == 0
    said = capsys.readouterr()
    assert said.out == printed
    leaves, no_price, cost = said.err.splitlines()
    assert leaves == LEAVES
    assert "cannot be known beforehand" in no_price
    assert "did not say what the job cost" in cost
    assert [asked for asked, _ in app.sent] == [path]
    assert not any(asked == "/api/ps" for asked, _ in app.asked)


@pytest.mark.parametrize("command", JOBS.values())
def test_it_runs_only_without_a_limit(
    app: Engine, capsys: pytest.CaptureFixture[str], command: list[str]
) -> None:
    assert main(command) == 1
    assert "lift its limit (`--no-cap`)" in capsys.readouterr().err
    assert app.sent == []


@pytest.mark.parametrize("name", ["large:cloud", "named-by-me"])
def test_it_is_never_a_default(app: Engine, capsys: pytest.CaptureFixture[str], name: str) -> None:
    app.answers["/api/tags"] = {"models": [{"name": name, **REMOTE}]}
    write_settings(OLLAMA_BASE_URLS=app.address, DEFAULT_TEXT_MODEL=f"ollama:{name}")
    assert main(["text", "Hi", "--no-cap"]) == 2
    said = capsys.readouterr().err
    assert "the model in `DEFAULT_TEXT_MODEL` is not on this computer" in said
    assert LEAVES not in said
    assert app.sent == []


@pytest.mark.parametrize(
    ("code", "said"),
    [
        (401, "is not signed in to its cloud"),
        (402, "has too little credit left on your account"),
        (403, "may not use its cloud"),
        (429, "has used up what your account may use of its cloud"),
        (502, "cannot run the model now"),
    ],
)
@pytest.mark.parametrize("path", JOBS)
def test_what_the_cloud_refuses_is_told_plainly(
    app: Engine, capsys: pytest.CaptureFixture[str], path: str, code: int, said: str
) -> None:
    app.answers[path] = code
    assert main([*JOBS[path], "--no-cap"]) == 1
    told = capsys.readouterr()
    assert (told.out, said in told.err) == ("", True)
    assert "OLLAMA_API_KEYS" not in told.err
    # Refused before it began, so there is no cost to speak of.
    assert "the job cost" not in told.err
    assert len(app.sent) == 1


def test_a_refusal_of_a_model_on_this_computer_is_not_the_clouds(
    ollama: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    ollama.answers[CHAT] = 401
    assert main(["text", "Hi", "--model", "ollama:small"]) == 1
    assert "asks for a key. Set `OLLAMA_API_KEYS`" in capsys.readouterr().err


def test_the_list_marks_it(app: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["models"]) == 0
    assert capsys.readouterr() == (
        "ollama:large:cloud  text, decision, embedding  in the cloud, at ollama.com\n",
        "",
    )
    assert main(["models", "--json"]) == 0
    [told] = json.loads(capsys.readouterr().out)
    assert told["elsewhere"] == "ollama.com"
    # What it lets the user set is known here, so nothing leaves for that.
    assert main(["models", "ollama:large:cloud"]) == 0
    said = capsys.readouterr()
    assert ("temperature" in said.out, said.err, app.sent) == (True, "", [])
