"""ranking: texts in the order of how well they fit a question, from a stand-in for `llama-server`."""

import io
import json
import sys
import time
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path

import psutil
import pytest
from settings_file import write_settings
from stand_in_engine import LOCAL_KEY, Engine, allow
from stand_in_llama import RANKS, TENSORS, LlamaServer, gguf

from octoductai import programs
from octoductai.__main__ import main
from octoductai.providers.llamacpp import serving

TEXTS = ["The boat is blue.", "Her name is Anna.", "Cats sleep."]
COMMAND = ["ranking", "What is the boat called?", *TEXTS]


@pytest.fixture
def llama(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LlamaServer:
    folder = tmp_path / "models"
    folder.mkdir()
    (folder / "ranker.gguf").write_bytes(gguf(RANKS, TENSORS))
    server = tmp_path / "server"
    server.mkdir()
    found = LlamaServer(server)
    write_settings(
        LLAMACPP_PROGRAM=str(found.program),
        LLAMACPP_MODELS=str(folder),
        DEFAULT_RANKING_MODEL="llamacpp:ranker",
    )
    free_port = serving.free_port

    def allowed_port() -> int:
        port = free_port()
        allow(port)
        return port

    monkeypatch.setattr(serving, "free_port", allowed_port)
    found.score(0.25, 0.9921875, 0.00001)
    return found


def nothing_is_left(llama: LlamaServer) -> bool:
    started = llama.noted("started")
    assert started
    return not programs.running and not psutil.pid_exists(started["number"])


def test_the_best_comes_first_with_its_place(llama: LlamaServer, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(COMMAND) == 0
    assert capsys.readouterr().out.splitlines() == [
        "0.9922  2  Her name is Anna.",
        "0.2500  1  The boat is blue.",
        "0.0000  3  Cats sleep.",
    ]
    body = {"query": "What is the boat called?", "documents": TEXTS}
    assert llama.noted("asked") == {"path": "/v1/rerank", "body": body, "key": True}
    assert nothing_is_left(llama)


def test_json_has_the_whole_texts_and_scores(
    llama: LlamaServer, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    llama.score(-5.5, 2)
    long = "word " * 40 + "\nend"
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(f"{long}\r\n".encode())))
    assert main(["ranking", "ends?", "-", "no", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "model": "llamacpp:ranker",
        "endpoint": 1,
        "ranking": [{"place": 2, "score": 2.0, "text": "no"}, {"place": 1, "score": -5.5, "text": long}],
        "cost": None,
    }


def test_it_serves_this_computer_alone_and_fetches_nothing(
    llama: LlamaServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HF_TOKEN", LOCAL_KEY)
    assert main(COMMAND) == 0
    started = llama.noted("started")
    assert started
    options = started["options"]
    told = dict(pairwise(options))
    assert told["--host"] == "127.0.0.1"
    assert Path(told["--model"]).name == "ranker.gguf"
    assert {"--offline", "--reranking"} <= {*options}
    # As long as the question with the longest text can be, and never longer than what the model reads.
    assert told["--ctx-size"] == told["--batch-size"] == told["--ubatch-size"] == str(24 + 17 + 512)
    assert "HF_TOKEN" not in started["names"]
    # In an empty one the driver of the cards would have to compile all it needs for each job.
    assert started["home"] == str(Path.home())
    # No prompt is where others can read it.
    assert not any("boat" in one for one in options)
    assert main(["ranking", "long?", "word " * 1000]) == 1
    again = llama.noted("started")
    assert again
    assert again["options"][again["options"].index("--ctx-size") + 1] == "2048"


def test_the_list_has_it_and_the_status_the_version(
    llama: LlamaServer, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["models"]) == 0
    assert capsys.readouterr() == ("llamacpp:ranker  ranking\n", "")
    assert main(["status"]) == 0
    assert capsys.readouterr().out == f"llamacpp ({llama.program}): answers, version 1.2.3, loaded: nothing\n"


def test_other_engines_make_room(
    llama: LlamaServer, ollama: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(
        OLLAMA_BASE_URLS=ollama.address,
        LLAMACPP_PROGRAM=str(llama.program),
        LLAMACPP_MODELS=str(llama.folder.parent / "models"),
    )
    ollama.answers["/api/generate"] = lambda _: ollama.answers.update({"/api/ps": {"models": []}}) or {}
    assert main([*COMMAND, "--model", "llamacpp:ranker"]) == 0
    assert "unloading from ollama, to make room: small:latest" in capsys.readouterr().err


def test_without_a_card_nothing_is_started(llama: LlamaServer, capsys: pytest.CaptureFixture[str]) -> None:
    llama.behave(card=False)
    assert main(COMMAND) == 1
    said = capsys.readouterr().err
    assert "finds no graphics card" in said
    assert "built for the cards" in said
    assert llama.noted("started") is None


@pytest.mark.parametrize(
    ("behavior", "said"),
    [
        ({"fails": True}, "could not load the model `ranker`"),
        ({"code": 400}, "may be too long for the model"),
        ({"ends": True}, "broke off in the middle of the answer"),
        ({"told": {"results": [{"index": 0, "relevance_score": 1}]}}, "gave an answer that cannot be read"),
        ({"told": {"results": [{"index": n, "relevance_score": None} for n in range(3)]}}, "cannot be read"),
    ],
)
def test_a_job_that_fails_leaves_no_program(
    llama: LlamaServer, capsys: pytest.CaptureFixture[str], behavior: dict[str, object], said: str
) -> None:
    llama.behave(**behavior)
    assert main(COMMAND) == 1
    told = capsys.readouterr()
    assert (told.out, said in told.err) == ("", True)
    assert nothing_is_left(llama)


@pytest.mark.parametrize(("behavior", "begun"), [({"loads": False}, "started"), ({"holds": True}, "asked")])
def test_ctrl_c_ends_the_program_at_once(
    llama: LlamaServer,
    interrupt: Callable[[Callable[[], bool]], None],
    behavior: dict[str, object],
    begun: str,
) -> None:
    llama.behave(**behavior)
    interrupt((llama.folder / f"{begun}.json").exists)
    start = time.monotonic()
    assert main(COMMAND) == 130
    assert time.monotonic() - start < 30
    assert nothing_is_left(llama)


@pytest.mark.parametrize(
    ("settings", "said"),
    [
        ({"LLAMACPP_PROGRAM": "no-such-program"}, "was not found. Install llama.cpp, or name its program in"),
        ({"LLAMACPP_PROGRAM": ""}, "set `LLAMACPP_PROGRAM` in the settings file"),
        ({"LLAMACPP_MODELS": "no-such-folder"}, "has no folder `no-such-folder`. Correct `LLAMACPP_MODELS`"),
    ],
)
def test_a_setting_that_leads_nowhere_is_named(
    llama: LlamaServer, capsys: pytest.CaptureFixture[str], settings: dict[str, str], said: str
) -> None:
    usual = {"LLAMACPP_PROGRAM": str(llama.program), "LLAMACPP_MODELS": str(llama.folder)}
    write_settings(**(usual | settings))
    assert main(["models", "--provider", "llamacpp"]) != 0
    assert said in capsys.readouterr().err


@pytest.mark.parametrize("given", [["what?", " "], ["", "a text"], ["-", "-"]])
def test_no_text_is_empty(llama: LlamaServer, given: list[str]) -> None:
    assert main(["ranking", *given]) == 2
    assert llama.noted("started") is None


def test_a_question_needs_a_text(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit, match="2"):
        main(["ranking", "what?"])
    assert "required: text" in capsys.readouterr().err
