"""costs: what a paid job may cost, and when it is refused."""

from decimal import Decimal

import pytest
from asked import CALLER

from octoductai.contract.answers import FREE, Price
from octoductai.contract.errors import JobError
from octoductai.costs import DEFAULT_TOKENS, Limit, allow, money

ANY = Limit(dollars=None)


def paid(prompt: str = "0.000001", completion: str = "0.00001", request: str = "0") -> Price:
    return Price(Decimal(prompt), Decimal(completion), Decimal(request), free=False)


def test_a_price_nobody_knows_runs_only_without_a_limit() -> None:
    for told, bounded in ((None, True), (paid(), False)):
        with pytest.raises(JobError, match="lift its limit"):
            allow(told, b"", Limit(), CALLER, bounded=bounded)
        assert allow(told, b"", ANY, CALLER, bounded=bounded) is None
        assert allow(told, b"", Limit(None, 7), CALLER, bounded=bounded) == 7


def test_the_highest_cost_counts_every_byte_the_whole_answer_and_the_request() -> None:
    costs = paid("0.001", "0.01", "0.5")  # 3 bytes, 2 tokens: 0.003 + 0.02 + 0.5
    assert allow(costs, b"abc", Limit(Decimal("0.523"), 2), CALLER, bounded=True) == 2
    with pytest.raises(JobError, match=r"\$0\.523, over the limit of \$0\.522"):
        allow(costs, b"abc", Limit(Decimal("0.522"), 2), CALLER, bounded=True)
    assert allow(costs, b"abc", Limit(None, 2), CALLER, bounded=True) == 2


def test_a_paid_answer_has_a_limit_even_when_none_is_given() -> None:
    assert allow(paid(), b"", Limit(), CALLER, bounded=True) == DEFAULT_TOKENS
    assert allow(FREE, b"", Limit(), CALLER, bounded=False) is None


def test_an_amount_is_rounded_up() -> None:
    amounts = {"0": "$0", "0.10": "$0.1", "0.00000001": "$0.000001", "1.231": "$1.24", "20": "$20"}
    assert {given: money(Decimal(given)) for given in amounts} == amounts
