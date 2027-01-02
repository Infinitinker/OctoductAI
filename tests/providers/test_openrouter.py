"""openrouter: what its answers become, and which price it is held to."""

from decimal import Decimal
from typing import Any

import pytest
from asked import models, status
from stand_in_engine import CLOUD_KEY

from octoductai.asking.waiting import ask_each
from octoductai.contract.answers import FREE, Model, Price, State
from octoductai.contract.endpoint import Endpoint
from octoductai.providers.openrouter.prices import limits, price


@pytest.mark.usefixtures("openrouter")
def test_openrouter() -> None:
    asked = [Endpoint("openrouter", 1, "http://cloud.example/api", CLOUD_KEY)]
    assert ask_each(asked, status, None, 10) == [State()]
    assert ask_each(asked, models, None, 10) == [
        [
            Model(
                "maker/reader:free",
                ("text", "reads-pictures", "reads-videos", "reads-sounds", "reads-pdfs"),
                FREE,
            ),
            Model(
                "maker/writer",
                # The service makes a text of a PDF for it.
                ("text", "reads-pdfs"),
                Price(Decimal("0.000001"), Decimal("0.00001"), Decimal(0), free=False),
            ),
            Model(
                "maker/vectors", ("embedding",), Price(Decimal("0.00001"), Decimal(0), Decimal(0), free=False)
            ),
        ]
    ]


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


def test_a_host_dearer_than_the_list_is_ruled_out() -> None:
    assert limits(paid(request="0.5")) == {
        "provider": {
            "max_price": {"prompt": 1.0, "completion": 10.0, "request": 0.5},
            "require_parameters": True,
        }
    }
