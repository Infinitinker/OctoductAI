"""openrouter: decisions and rankings, and the most that each may cost."""

import json

import pytest
from stand_in_engine import Engine
from stand_in_openrouter import PER_TOKEN, entry, listed, sent_to

from octoductai.__main__ import main


def test_a_decision_counts_its_questions_and_tells_its_cost(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    listed(cloud, entry("maker/judge", "decisions"))
    answer = {"type": "noul", "noul": 0.9}
    cloud.answers["/api/v1/systemone"] = {
        "model": "maker/judge-1",
        "answers": {"yes-no": answer},
        "usage": {"cost": 0.00002},
    }
    command = ["decision", "It rains.", "--yes-no", "Is it wet?", "--model", "openrouter:maker/judge"]
    assert main(command) == 0
    told = capsys.readouterr()
    asked = {"state": "It rains.", "questions": {"yes-no": {"type": "noul", "instructions": "Is it wet?"}}}
    assert f"can cost ${len(json.dumps(asked)) / 10**6:f} at most" in told.err
    body = sent_to(cloud, "/api/v1/systemone")
    assert body["provider"]["max_price"] == {"prompt": 1.0, "completion": 0.0, "request": 0.0}
    assert "the job cost $0.00002" in told.err


def test_a_model_that_declines_gives_no_decision(cloud: Engine, capsys: pytest.CaptureFixture[str]) -> None:
    listed(cloud, entry("maker/judge", "decisions"))
    answers = {"yes-no": {"type": "refusal"}}
    cloud.answers["/api/v1/systemone"] = {"model": "maker/judge", "answers": answers, "usage": {"cost": 0.01}}
    assert main(["decision", "a", "--yes-no", "b", "--model", "openrouter:maker/judge"]) == 1
    told = capsys.readouterr()
    assert not told.out
    assert "declined to answer" in told.err
    assert "the job cost $0.01" in told.err


def test_a_ranking_counts_the_question_with_each_text(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    cloud.answers["/api/v1/rerank/models"] = {"data": [{"id": "maker/ranker", "pricing": PER_TOKEN}]}
    results = [{"index": 1, "relevance_score": 0.75}, {"index": 0, "relevance_score": 0.5}]
    cloud.answers["/api/v1/rerank"] = {"results": results, "usage": {"cost": 0.000004}}
    command = ["ranking", "ab", "c", "de", "--model", "openrouter:maker/ranker"]
    assert main(command) == 0
    told = capsys.readouterr()
    assert told.out == "0.7500  2  de\n0.5000  1  c\n"
    # Two bytes of the question and 200 tokens around it for each text, and the three bytes of the texts.
    assert "can cost $0.000407 at most" in told.err
    assert "the job cost $0.000004" in told.err
    body = sent_to(cloud, "/api/v1/rerank")
    assert (body["model"], body["query"], body["documents"]) == ("maker/ranker", "ab", ["c", "de"])
    assert body["provider"]["max_price"]["prompt"] == 1.0


def test_a_ranking_paid_by_the_search_has_no_known_price(
    cloud: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    by_search = {"prompt": "0", "completion": "0", "request": "0.002"}
    cloud.answers["/api/v1/rerank/models"] = {"data": [{"id": "maker/ranker", "pricing": by_search}]}
    assert main(["ranking", "a", "b", "--model", "openrouter:maker/ranker", "--max-cost", "5"]) == 1
    assert "cannot be known beforehand" in capsys.readouterr().err
    assert not cloud.sent
