"""jobs and client, through `text` and `decision`: what is sent, what is printed, what is refused."""

import io
import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from asked import CALLER
from settings_file import write_settings
from stand_in_engine import CLOUD_KEY, LOCAL_KEY, Engine, Stream, answer_of

from octoductai import gpu
from octoductai.__main__ import main

CLOUD = "http://cloud.example/api"
CHAT = "/v1/chat/completions"
CLOUD_CHAT = "/api/v1/chat/completions"
DECIDE = "/v1/systemone"


@pytest.fixture
def chatting(ollama: Engine) -> Engine:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    ollama.answers[CHAT] = answer_of("small:latest", "Hel", "lo", " świat")
    return ollama


@pytest.fixture
def cloud(openrouter: Engine) -> Engine:
    write_settings(OPENROUTER_BASE_URLS=CLOUD, OPENROUTER_API_KEYS=CLOUD_KEY)
    openrouter.answers[CLOUD_CHAT] = answer_of("maker/writer", "Hello", cost=0.0005)
    return openrouter


def chats(engine: Engine) -> list[dict[str, object]]:
    """The bodies of the chats that the engine got."""
    return [body for path, body in engine.sent if path.endswith(CHAT)]


def test_text_prints_the_answer_and_nothing_else(
    chatting: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["text", "Hi", "--model", "ollama:small"]) == 0
    said = capsys.readouterr()
    assert (said.out, said.err) == ("Hello świat\n", "")
    assert chats(chatting) == [
        {"model": "small:latest", "messages": [{"role": "user", "content": "Hi"}], "stream": True}
    ]


def test_everything_a_text_can_have(
    chatting: Engine, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO("\ufeffCo widać?".encode())))
    (tmp_path / "a.png").write_bytes(b"\x89PNG rest")
    options = ["--system", "Be brief.", "--input", str(tmp_path / "a.png"), "--max-tokens", "5", "--json"]
    chatting.answers[CHAT] = answer_of("small:latest", "Hel", "lo", end="length")
    assert main(["text", "-", "--model", "ollama:small:latest", *options]) == 1
    said = capsys.readouterr()
    assert json.loads(said.out) == {
        "model": "ollama:small:latest",
        "endpoint": 1,
        "answer": "Hello",
        "limited": True,
        "cost": None,
    }
    assert "raise `--max-tokens`" in said.err
    [body] = chats(chatting)
    assert body["max_tokens"] == 5
    assert body["messages"] == [
        {"role": "system", "content": "Be brief."},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Co widać?"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORyByZXN0"}},
            ],
        },
    ]


def test_the_default_model_is_the_one_of_the_settings(
    chatting: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["text", "Hi"]) == 2
    assert "set `DEFAULT_TEXT_MODEL`" in capsys.readouterr().err
    write_settings(OLLAMA_BASE_URLS=chatting.address, DEFAULT_TEXT_MODEL="ollama:small:latest")
    assert main(["text", "Hi"]) == 0
    assert capsys.readouterr().out == "Hello świat\n"
    assert main(["decision", "Hi", "--yes-no", "Is it?"]) == 2
    assert "set `DEFAULT_DECISION_MODEL`" in capsys.readouterr().err
    write_settings(OLLAMA_BASE_URLS=chatting.address, DEFAULT_TEXT_MODEL="small")
    assert main(["text", "Hi"]) == 2
    assert "`DEFAULT_TEXT_MODEL` takes `<provider>:<model>`" in capsys.readouterr().err


def test_a_default_elsewhere_is_used_only_when_the_command_names_it(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(OPENROUTER_BASE_URLS=CLOUD, DEFAULT_TEXT_MODEL="openrouter:maker/writer")
    for more in ([], ["--endpoint", "1"]):
        assert main(["text", "Hi", *more]) == 2
        assert "is not on this computer" in capsys.readouterr().err
    assert cloud.asked == []


@pytest.mark.parametrize(
    ("model", "said"),
    [
        ("ollama:missing", "has no model `missing` for `text` that can run now"),
        ("ollama:judge", "has no model `judge` for `text`"),
        ("ollama:larger:cloud", "has no model `larger:cloud`"),
    ],
)
def test_a_model_that_cannot_run_here_is_never_asked_for(
    chatting: Engine, capsys: pytest.CaptureFixture[str], model: str, said: str
) -> None:
    assert main(["text", "Hi", "--model", model]) == 1
    assert said in capsys.readouterr().err
    assert chats(chatting) == []


@pytest.mark.parametrize(
    ("content", "kind", "word"),
    [
        (b"\xff\xd8\xff rest", "picture", "reads-pictures"),
        (b"RIFF\0\0\0\0WAVEfmt ", "sound", "reads-sounds"),
        (b"\0\0\0\x20ftypisom", "video", "reads-videos"),
    ],
)
def test_a_model_gets_no_file_of_a_kind_that_it_does_not_read(  # noqa: PLR0913, PLR0917 - a table and its fixtures
    cloud: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path, content: bytes, kind: str, word: str
) -> None:
    (tmp_path / "a").write_bytes(content)
    options = ["--input", str(tmp_path / "a"), "--no-cap"]
    assert main(["text", "Hi", "--model", "openrouter:maker/writer", *options]) == 1
    said = capsys.readouterr().err
    assert f"with the model `maker/writer`: {kind}." in said
    assert f"that the list shows with `{word}`" in said
    assert chats(cloud) == []
    assert main(["text", "Hi", "--model", "openrouter:maker/reader:free", *options]) == 0


def test_a_sound_goes_only_in_a_form_that_the_engine_takes(
    chatting: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    chatting.answers["/api/tags"] = {
        "models": [{"name": "small:latest", "capabilities": ["completion", "audio"]}]
    }
    (tmp_path / "a.flac").write_bytes(b"fLaC")
    (tmp_path / "a.wav").write_bytes(b"RIFF\0\0\0\0WAVE")
    command = ["text", "Hi", "--model", "ollama:small", "--input"]
    assert main([*command, str(tmp_path / "a.flac")]) == 1
    assert "only in certain forms: sound as WAV" in capsys.readouterr().err
    assert chats(chatting) == []
    assert main([*command, str(tmp_path / "a.wav")]) == 0


@pytest.mark.parametrize(
    ("model", "engine"), [("maker/reader:free", "native"), ("maker/writer", "cloudflare-ai")]
)
def test_who_reads_a_pdf_is_named_so_that_none_has_a_price_of_its_own(
    cloud: Engine, tmp_path: Path, model: str, engine: str
) -> None:
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.7")
    command = ["text", "Hi", "--model", f"openrouter:{model}"]
    assert main([*command, "--input", str(tmp_path / "a.pdf"), "--no-cap"]) == 0
    assert main([*command, "--no-cap"]) == 0
    [with_it, without] = chats(cloud)
    assert with_it["plugins"] == [{"id": "file-parser", "pdf": {"engine": engine}}]
    assert "plugins" not in without


def test_a_paid_job_tells_its_price_before_and_its_cost_after(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["text", "Hi", "--model", "openrouter:maker/writer", "--max-tokens", "100"]) == 0
    said = capsys.readouterr()
    assert said.out == "Hello\n"
    leaves, before, after = said.err.splitlines()
    assert "the work goes to cloud.example: it leaves this computer" in leaves
    # 100 tokens of answer, and the 35 bytes of `[{"role": "user", "content": "Hi"}]`.
    assert "takes $1 for a million tokens read and $10 for a million written" in before
    assert "can cost $0.001035 at most, with an answer of up to 100 tokens" in before
    assert after.endswith("the job cost $0.0005")
    [body] = chats(cloud)
    assert body["max_tokens"] == 100
    assert body["provider"] == {
        "max_price": {"prompt": 1.0, "completion": 10.0, "request": 0.0},
        "require_parameters": True,
    }


def test_a_paid_job_over_the_limit_or_of_no_known_price_is_not_sent(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["text", "Hi", "--model", "openrouter:maker/writer"]
    assert main([*command, "--max-cost", "0.001"]) == 1
    assert "over the limit of $0.001" in capsys.readouterr().err
    listed = cloud.answers["/api/v1/models"]
    assert isinstance(listed, dict)
    for price in ({"prompt": "-1", "completion": "-1"}, {}, None):
        cloud.answers["/api/v1/models"] = {"data": [{**listed["data"][1], "pricing": price}]}
        assert main(command) == 1
        assert "lift its limit (`--no-cap`)" in capsys.readouterr().err
    assert chats(cloud) == []
    assert main([*command, "--no-cap"]) == 0
    [body] = chats(cloud)
    assert "provider" not in body
    assert "max_tokens" not in body


def test_a_free_model_says_nothing_of_money(cloud: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    command = ["text", "Hi", "--model", "openrouter:maker/reader:free"]
    for cost, lines in ((0, 1), (None, 1), (0.01, 2)):
        cloud.answers[CLOUD_CHAT] = answer_of("maker/reader:free", "Hello", cost=cost)
        assert main(command) == 0
        assert len(capsys.readouterr().err.splitlines()) == lines
    # A host that takes money for it is ruled out.
    assert chats(cloud)[0]["provider"] == {
        "max_price": {"prompt": 0.0, "completion": 0.0, "request": 0.0},
        "require_parameters": True,
    }


@pytest.mark.parametrize(
    ("code", "said"),
    [
        (400, "did not take the job"),
        (401, "refuses the key. Correct `OPENROUTER_API_KEYS`"),
        (402, "has too little credit left"),
        (404, "cannot run the model now"),
        (429, "is too busy"),
        (500, "could not do the job"),
        (503, "cannot run the model now"),
    ],
)
def test_an_error_before_the_answer_says_what_to_do_and_is_not_tried_again(
    cloud: Engine, capsys: pytest.CaptureFixture[str], code: int, said: str
) -> None:
    cloud.answers[CLOUD_CHAT] = code
    cloud.headers = {"x-should-retry": "true", "x-quoted": CLOUD_KEY}
    assert main(["text", "Hi", "--model", "openrouter:maker/writer"]) == 1
    printed = capsys.readouterr()
    assert said in printed.err
    assert CLOUD_KEY not in printed.err
    # Nothing was done, so nothing is said of a cost.
    assert "what the job cost" not in printed.err
    assert len(chats(cloud)) == 1


@pytest.mark.parametrize(
    "answer",
    [
        answer_of("maker/writer", "Hel", end=None),
        answer_of("maker/writer", "Hel", end="error"),
        answer_of("maker/writer", "Hel", end="content_filter"),
        answer_of("maker/writer", "Hel", raw=b'data: {"error": {"code": 502, "message": "made-up"}}\n\n'),
        answer_of("maker/writer", "Hel", raw=b"data: {broken\n\n"),
    ],
)
def test_an_answer_cut_in_the_middle_is_an_error(
    cloud: Engine, capsys: pytest.CaptureFixture[str], answer: object
) -> None:
    cloud.answers[CLOUD_CHAT] = answer
    assert main(["text", "Hi", "--model", "openrouter:maker/writer"]) == 1
    said = capsys.readouterr()
    assert said.out == "Hel\n"
    assert "broke off in the middle" in said.err
    # It may have cost something.
    assert "Your account there shows it" in said.err


def test_an_answer_without_text_is_an_error_that_may_cost(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["text", "Hi", "--model", "openrouter:maker/writer"]
    cloud.answers[CLOUD_CHAT] = answer_of("maker/writer", cost=0.0005)
    assert main(command) == 1
    said = capsys.readouterr()
    assert said.out == ""
    assert "the job cost $0.0005" in said.err
    assert "without any text" in said.err
    # The whole limit went into the thinking.
    cloud.answers[CLOUD_CHAT] = answer_of("maker/writer", end="length", cost=0.0005)
    assert main(command) == 1
    assert "raise `--max-tokens`" in capsys.readouterr().err
    # The connection breaks when the job is already there.
    cloud.answers[CLOUD_CHAT] = Stream((), broken=True)
    assert main(command) == 1
    assert "Your account there shows it" in capsys.readouterr().err


def test_a_cost_that_cannot_be_read_spoils_no_answer(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    cloud.answers[CLOUD_CHAT] = answer_of("maker/writer", "Hello", cost=-1)
    assert main(["text", "Hi", "--model", "openrouter:maker/writer"]) == 0
    said = capsys.readouterr()
    assert said.out == "Hello\n"
    assert "did not say what the job cost" in said.err


def test_an_answer_cannot_steer_the_terminal(
    chatting: Engine, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    chatting.answers[CHAT] = answer_of("small:latest", "a\x1b]0;b\x07\tc\nd")
    command = ["text", "Hi", "--model", "ollama:small"]
    assert main(command) == 0
    assert capsys.readouterr().out == "a\x1b]0;b\x07\tc\nd\n"
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert main(command) == 0
    assert capsys.readouterr().out == "a]0;b\tc\nd\n"


def test_another_tag_of_ollama_is_another_model(chatting: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    chatting.answers["/api/tags"] = {"models": [{"name": "small:e4b", "capabilities": ["completion"]}]}
    assert main(["text", "Hi", "--model", "ollama:small:e4b"]) == 1
    said = capsys.readouterr()
    assert said.out == ""
    assert "loading `small:e4b`" in said.err
    assert "another model" in said.err


def test_a_redirect_is_not_followed(
    cloud: Engine, ollama: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    cloud.answers[CLOUD_CHAT] = 307
    cloud.headers = {"Location": f"{ollama.address}{CHAT}"}
    assert main(["text", "Hi", "--model", "openrouter:maker/writer"]) == 1
    assert "HTTP error 307" in capsys.readouterr().err
    assert ollama.asked == []


def test_a_request_has_only_what_the_settings_say(
    chatting: Engine, openrouter: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("API_KEY", "ADMIN_KEY", "ORG_ID", "PROJECT_ID", "WEBHOOK_SECRET"):
        monkeypatch.setenv(f"OPENAI_{name}", CLOUD_KEY)
    monkeypatch.setenv("OPENAI_BASE_URL", openrouter.address)
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", f"X-Quoted: {CLOUD_KEY}\nAccept: made/up")
    monkeypatch.setenv("OPENAI_LOG", "debug")
    assert main(["text", "Hi", "--model", "ollama:small"]) == 0
    # Not through the proxy either, which the fixture has set.
    assert openrouter.asked == []
    assert chatting.asked[-1] == (CHAT, None)
    assert {name.lower() for name in chatting.got} == {
        "host",
        "accept",
        "accept-encoding",
        "connection",
        "content-type",
        "content-length",
        "user-agent",
    }
    assert chatting.got["User-Agent"] == "client"
    assert "made/up" not in chatting.got.values()
    assert capsys.readouterr().err == ""


def test_a_key_of_the_settings_is_sent(unsloth: Engine) -> None:
    write_settings(UNSLOTH_BASE_URLS=unsloth.address, UNSLOTH_API_KEYS=LOCAL_KEY)
    unsloth.answers[CHAT] = answer_of("maker/whole-GGUF", "Hello")
    assert main(["text", "Hi", "--model", "unsloth:maker/whole-GGUF"]) == 0
    assert unsloth.asked[-1] == (CHAT, f"Bearer {LOCAL_KEY}")


def test_a_model_can_be_named_with_its_quantization(
    unsloth: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(UNSLOTH_BASE_URLS=unsloth.address)
    unsloth.answers |= {
        "/api/inference/loaded-models": {"data": [{"id": "maker/plain-GGUF", "quant": "Q4"}]},
        "/api/settings/systemone": {"loaded_model": None, "loading_model": None},
        "/api/inference/images/status": {"loaded": False},
        CHAT: answer_of("maker/plain-GGUF", "Hello"),
    }
    assert main(["status"]) == 0
    assert "loaded: maker/plain-GGUF:Q4" in capsys.readouterr().out
    assert main(["text", "Hi", "--model", "unsloth:maker/plain-GGUF:Q4"]) == 0
    assert capsys.readouterr().out == "Hello\n"
    assert main(["text", "Hi", "--model", "unsloth:maker/plain-GGUF:Q8"]) == 1
    assert [path for path, _ in unsloth.sent] == [CHAT]


def test_another_model_than_asked_for_never_answers(
    unsloth: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(UNSLOTH_BASE_URLS=unsloth.address)
    unsloth.answers[CHAT] = answer_of("maker/plain-GGUF", "Hello")
    command = ["text", "Hi", "--model", "unsloth:maker/whole-GGUF"]
    assert main(command) == 1
    said = capsys.readouterr()
    assert said.out == ""
    assert "has another model loaded than `maker/whole-GGUF`" in said.err
    # The app says that the load is done, and holds another model than that.
    unsloth.answers |= {
        "/v1/load": {},
        "/v1/unload": {},
        "/api/settings/systemone/unload": {},
        "/api/inference/images/status": {"loaded": False},
        "/api/settings/systemone": {"loaded_model": None, "loading_model": None},
    }
    looks = iter([["maker/other"], ["maker/other"], []])
    unsloth.answers["/api/inference/loaded-models"] = lambda _: {
        "data": [{"id": name} for name in next(looks, ["maker/other"])]
    }
    before = len(chats(unsloth))
    assert main(["text", "Hi", "--model", "unsloth:maker/plain-GGUF"]) == 1
    said = capsys.readouterr()
    assert "has another model loaded than `maker/plain-GGUF`" in said.err
    assert "which can take minutes" in said.err
    assert len(chats(unsloth)) == before


def test_ctrl_c_ends_the_answer_and_frees_the_lock(
    chatting: Engine, capsys: pytest.CaptureFixture[str], interrupt: Callable[[Callable[[], bool]], None]
) -> None:
    chatting.answers[CHAT] = answer_of("small:latest", "Hel", end=None, held=True)
    interrupt(lambda: bool(chats(chatting)))
    assert main(["text", "Hi", "--model", "ollama:small"]) == 130
    said = capsys.readouterr()
    assert said.err.endswith("octoductai: stopped with Ctrl+C\n")
    with gpu.lock(CALLER):
        pass
    assert "another job" not in capsys.readouterr().err


ANSWERS = {
    "yes-no": {"type": "noul", "noul": 0.93},
    "choice": {"type": "choice", "choice": "go", "probabilities": {"wait": 0.25, "go": 0.75}},
    "score": {"type": "score", "score": 1.4, "probabilities": {"0": 0.1, "1": 0.4, "2": 0.5}},
}


@pytest.mark.parametrize(
    ("options", "asked", "printed"),
    [
        (
            ["--yes-no", "Is it?"],
            {"yes-no": {"type": "noul", "instructions": "Is it?"}},
            "yes (yes: 93.0%, no: 7.0%)",
        ),
        (
            ["--choice", "What now?", "--option", "wait", "--option", "go=leave now"],
            {
                "choice": {
                    "type": "choice",
                    "instructions": "What now?",
                    "criteria": {"wait": None, "go": "leave now"},
                }
            },
            "go (wait: 25.0%, go: 75.0%)",
        ),
        (
            ["--score", "How warm?", "--level", "cold", "--level", "mild", "--level", "hot"],
            {"score": {"type": "score", "instructions": "How warm?", "criteria": ["cold", "mild", "hot"]}},
            "1.40 (cold: 10.0%, mild: 40.0%, hot: 50.0%)",
        ),
    ],
)
def test_decide_asks_one_question(
    ollama: Engine,
    capsys: pytest.CaptureFixture[str],
    options: list[str],
    asked: dict[str, object],
    printed: str,
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address, DEFAULT_DECISION_MODEL="ollama:judge")
    ollama.answers[DECIDE] = {"model": "judge", "answers": ANSWERS}
    assert main(["decision", "It is 25 degrees.", *options]) == 0
    assert capsys.readouterr().out == f"{printed}\n"
    assert ollama.sent == [
        (DECIDE, {"model": "judge:latest", "state": "It is 25 degrees.", "questions": asked})
    ]


def test_decide_asks_the_questions_of_a_file(
    ollama: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    ollama.answers[DECIDE] = {"model": "judge", "answers": ANSWERS}
    path = tmp_path / "questions.json"
    questions = {
        "yes-no": {"question": "Is it?"},
        "choice": {"question": "What now?", "options": ["wait", "go"]},
        "score": {"question": "How warm?", "levels": ["cold", "mild", "hot"]},
    }
    path.write_text(json.dumps(questions), encoding="utf-8")
    command = ["decision", "It is 25 degrees.", "--model", "ollama:judge", "--questions", str(path)]
    assert main(command) == 0
    assert capsys.readouterr().out.splitlines()[1] == "choice: go (wait: 25.0%, go: 75.0%)"
    assert main([*command, "--json"]) == 0
    told = json.loads(capsys.readouterr().out)
    assert [one["answer"] for one in told["answers"]] == [True, "go", 1.4]
    assert told["cost"] is None
    assert told["answers"][2]["probabilities"] == {"cold": 0.1, "mild": 0.4, "hot": 0.5}


@pytest.mark.parametrize(
    "told",
    [
        {},
        [],
        {"model": "judge", "answers": {}},
        {"model": "judge", "answers": {"choice": {"choice": "stay", "probabilities": {"wait": 1, "go": 0}}}},
        {"model": "judge", "answers": {"choice": {"choice": "go", "probabilities": {"wait": "1", "go": 0}}}},
        {"model": "judge", "answers": {"choice": {"choice": "go", "probabilities": {"go": 1}}}},
        {"model": "other", "answers": ANSWERS},
    ],
)
def test_an_answer_of_another_form_is_no_decision(
    ollama: Engine, capsys: pytest.CaptureFixture[str], told: object
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address)
    ollama.answers[DECIDE] = told
    options = ["--model", "ollama:judge", "--choice", "What now?", "--option", "wait", "--option", "go"]
    assert main(["decision", "It is late.", *options]) == 1
    said = capsys.readouterr()
    assert said.out == ""
    assert "cannot be read" in said.err or "another model" in said.err


@pytest.mark.parametrize(
    ("arguments", "wrong"),
    [
        (["text", " "], "the text is empty"),
        (["text", "Hi", "--model", "small"], "a model is named as `<provider>:<model>`"),
        (["text", "-", "--system", "-"], "only one part"),
        (["text", "Hi", "--model", "ollama:"], "a model is named as `<provider>:<model>`"),
        (["text", "Hi", "--model", "ollama:small", "--endpoint", "2"], "has no endpoint 2"),
        (["text", "Hi", "--model", "ollama:small", "--input", "missing.png"], "could not be read"),
        (
            ["decision", "a", "--choice", "b", "--option", "c=1", "--option", "c=2", "--option", "d"],
            "cannot be",
        ),
        (["text", "Hi", "--model", "ollama:small", "--input", "a.txt"], "is none that a text model reads"),
        (["decision", "a", "--yes-no", " "], "cannot be asked"),
        (["decision", "a", "--yes-no", "b", "--option", "c"], "`--option` goes with"),
        (["decision", "a", "--choice", "b", "--option", "c"], "cannot be asked"),
        (["decision", "a", "--choice", "b", "--option", "c", "--option", "c=d"], "cannot be asked"),
        (["decision", "a", "--score", "b", "--level", "c", "--level", "c"], "cannot be asked"),
        (["decision", "a", "--score", "b", *["--level", "c"] * 11], "cannot be asked"),
        (["decision", "-", "--questions", "-"], "only one part"),
        (["decision", "a", "--questions", "a.txt"], "cannot be read. They are JSON"),
    ],
)
def test_a_job_asked_for_wrongly_is_not_sent(
    chatting: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path, arguments: list[str], wrong: str
) -> None:
    models = {"DEFAULT_TEXT_MODEL": "ollama:small", "DEFAULT_DECISION_MODEL": "ollama:judge"}
    write_settings(OLLAMA_BASE_URLS=chatting.address, **models)
    (tmp_path / "a.txt").write_text("plain", encoding="utf-8")
    arguments = [str(tmp_path / "a.txt") if one == "a.txt" else one for one in arguments]
    assert main(arguments) == 2
    said = capsys.readouterr()
    assert said.out == ""
    assert wrong in said.err
    assert chatting.asked == []


@pytest.mark.parametrize(
    "content",
    [
        "[]",
        "{}",
        "7",
        '{"a": "b"}',
        '{"a": {}}',
        '{"a": {"question": 7}}',
        '{"a": {"question": "b", "other": 1}}',
        '{"a": {"question": "b", "options": ["c", "c", "d"]}}',
        '{"a": {"question": "b", "options": "cd"}}',
        '{"a": {"question": "b", "options": [["c"], "d"]}}',
        '{"a": {"question": "b", "options": {"c": 1, "d": 2}}}',
        '{"a": {"question": "b", "levels": "cd"}}',
        '{"a": {"question": "b", "levels": {"c": 1, "d": 2}}}',
        '{"a": {"question": "b", "levels": 5}}',
        '{"a": {"question": "b", "options": ["c", "d"], "levels": ["c", "d"]}}',
        '{"a\\nb": {"question": "b"}}',
    ],
)
def test_questions_of_another_form_are_refused(
    ollama: Engine, capsys: pytest.CaptureFixture[str], tmp_path: Path, content: str
) -> None:
    write_settings(OLLAMA_BASE_URLS=ollama.address, DEFAULT_DECISION_MODEL="ollama:judge")
    path = tmp_path / "questions.json"
    path.write_text(content, encoding="utf-8")
    assert main(["decision", "a", "--questions", str(path)]) == 2
    assert capsys.readouterr().out == ""
    assert ollama.asked == []
