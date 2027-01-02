"""What OpenRouter takes for a model, as its lists tell it, and what holds a job to that.

The list of the models often has the price of the cheapest host alone. So a job whose route takes no highest
price is held to the hosts that were looked at, and its bound is that of the dearest one.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import quote

from octoductai.asking.http import ask
from octoductai.contract.answers import Price, dollars
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.provider import Options

# What a token of the prompt and of the answer may be billed as.
PROMPT_PRICES = ("prompt", "input_cache_read", "input_cache_write", "input_cache_write_1h")
COMPLETION_PRICES = ("completion", "internal_reasoning")
# When the prices of an entry in `overrides` count.
CONDITIONS = {"min_prompt_tokens", "min_unit_index", "utc_days", "utc_end", "utc_start"}
# The entries that are no price: a share taken off, and the other lists.
NOT_PRICES = {"discount", "overrides"} | CONDITIONS
# Prices outside the bound: `costs` sees to the files of a prompt, and nobody can tell the searches.
OUTSIDE = {"audio", "image", "image_token", "input_audio_cache", "web_search"}
KNOWN = {*PROMPT_PRICES, *COMPLETION_PRICES, "request"} | OUTSIDE


@dataclass(frozen=True)
class Host:
    """One of those that run a model: the name that a request calls it by, and what it takes."""

    tag: str
    price: Price | None
    tokens: int
    """The most that it writes, or 0 when it does not say."""


def price(listed: dict[str, Any] | None) -> Price | None:
    """The most the model takes under any condition; None when that cannot be told, as for a router's -1."""
    if not listed:
        return None
    try:
        prices = [
            {name: dollars(value) for name, value in prices.items() if name not in NOT_PRICES}
            for prices in (listed, *(listed.get("overrides") or []))
        ]
        costly = {name for some in prices for name, value in some.items() if value}
        if not {"prompt", "completion"} <= prices[0].keys() or costly - KNOWN:
            return None
    except (AttributeError, InvalidOperation, TypeError, ValueError):
        return None

    def highest(*names: str) -> Decimal:
        return max((some[name] for some in prices for name in names if name in some), default=Decimal(0))

    return Price(highest(*PROMPT_PRICES), highest(*COMPLETION_PRICES), highest("request"), free=not costly)


def limits(most: Price) -> Options:
    """What keeps a request from a host that is dearer, or that would not hold the answer to its limit.

    The prices of tokens are for a million of them.
    """
    prices = {"prompt": float(most.prompt * 10**6), "completion": float(most.completion * 10**6)}
    most_told = {"max_price": {**prices, "request": float(most.request)}, "require_parameters": True}
    return {"provider": most_told}


def hosts(endpoint: Endpoint, model: str) -> list[Host]:
    told = ask(endpoint, f"/v1/models/{quote(model, safe='/:')}/endpoints")["data"]["endpoints"]
    return [
        Host(str(one["tag"]), price(one["pricing"]), int(one.get("max_completion_tokens") or 0))
        for one in told
    ]


def bounded[T](
    found: Sequence[tuple[str, T]], most: Callable[[T], Decimal | None]
) -> tuple[Decimal | None, Options]:
    """The most that a job may cost at these hosts, and what holds the request to them.

    One whose cost cannot be told is ruled out; when that are all of them, the cost is None.
    """
    known = {tag: cost for tag, host in found if (cost := most(host)) is not None}
    if not known:
        return None, {}
    return max(known.values()), {"provider": {"only": [*known]}}
