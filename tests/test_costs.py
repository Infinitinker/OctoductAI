"""costs, and the prices that OpenRouter lists: what a paid job may cost, and when it is refused."""

from decimal import Decimal
from typing import Any

import pytest

from switcherooai.contract.answers import FREE, Price
from switcherooai.contract.errors import JobError
from switcherooai.costs import DEFAULT_TOKENS, Limit, allow, money
from switcherooai.providers.openrouter import limits, price

ANY = Limit(dollars=None)


def paid(prompt: str = "0.000001", completion: str = "0.00001", request: str = "0") -> Price:
    return Price(Decimal(prompt), Decimal(completion), Decimal(request), free=False)


def test_the_highest_price_counts_under_any_condition() -> None:
    listed = {
        "prompt": "0.000001",
        "completion": "0.000002",
        "internal_reasoning": "0.000005",
        "input_cache_write": "0.000003",
        "discount": 0.5,
        "overrides": [{"min_prompt_tokens": 200000, "prompt": "0.000004", "completion": "0.000003"}],
    }
    assert price(listed) == paid("0.000004", "0.000005")


def test_a_model_is_free_only_when_nothing_costs() -> None:
    free = {"prompt": "0", "completion": "0"}
    assert price(free) == FREE
    for more in ({"request": "0.01"}, {"web_search": "0.01"}, {"overrides": [{"prompt": "0.1"}]}):
        told = price({**free, **more})
        assert told
        assert not told.free


@pytest.mark.parametrize(
    "listed",
    [
        None,
        {},
        [],
        {"prompt": "0"},
        {"prompt": "-1", "completion": "-1"},
        {"prompt": "0", "completion": "NaN"},
        {"prompt": "0", "completion": "Infinity"},
        {"prompt": "0", "completion": "cheap"},
        {"prompt": "0", "completion": None},
        {"prompt": "0", "completion": "0", "overrides": [{"prompt": "-1"}]},
        {"prompt": "0", "completion": "0", "something_new": "unclear"},
        {"prompt": "0", "completion": "0", "something_new": "0.1"},
        {"prompt": "0", "completion": "0", "image_output": "0.1"},
    ],
)
def test_a_price_that_cannot_be_read_is_none(listed: Any) -> None:  # noqa: ANN401 - whatever an engine sends
    assert price(listed) is None


def test_a_price_nobody_knows_runs_only_without_a_limit() -> None:
    for told, bounded in ((None, True), (paid(), False)):
        with pytest.raises(JobError, match="--no-cap"):
            allow(told, b"", Limit(), bounded=bounded)
        assert allow(told, b"", ANY, bounded=bounded) is None
        assert allow(told, b"", Limit(None, 7), bounded=bounded) == 7


def test_the_highest_cost_counts_every_byte_the_whole_answer_and_the_request() -> None:
    costs = paid("0.001", "0.01", "0.5")  # 3 bytes, 2 tokens: 0.003 + 0.02 + 0.5
    assert allow(costs, b"abc", Limit(Decimal("0.523"), 2), bounded=True) == 2
    with pytest.raises(JobError, match=r"\$0\.523, over the limit of \$0\.522"):
        allow(costs, b"abc", Limit(Decimal("0.522"), 2), bounded=True)
    assert allow(costs, b"abc", Limit(None, 2), bounded=True) == 2


def test_a_paid_answer_has_a_limit_even_when_none_is_given() -> None:
    assert allow(paid(), b"", Limit(), bounded=True) == DEFAULT_TOKENS
    assert allow(FREE, b"", Limit(), bounded=False) is None


def test_an_amount_is_rounded_up() -> None:
    amounts = {"0": "$0", "0.10": "$0.1", "0.00000001": "$0.000001", "1.231": "$1.24", "20": "$20"}
    assert {given: money(Decimal(given)) for given in amounts} == amounts


def test_a_host_dearer_than_the_list_is_ruled_out() -> None:
    assert limits(paid(request="0.5")) == {
        "provider": {
            "max_price": {"prompt": 1.0, "completion": 10.0, "request": 0.5},
            "require_parameters": True,
        }
    }
