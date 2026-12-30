"""OpenRouter: text models of many companies, in the cloud."""

from decimal import Decimal, InvalidOperation
from typing import Any

from switcherooai.providers.engine import Model, Price, State, ask, dollars
from switcherooai.settings import Endpoint

# What a token of the prompt and of the answer may be billed as.
PROMPT_PRICES = ("prompt", "input_cache_read", "input_cache_write", "input_cache_write_1h")
COMPLETION_PRICES = ("completion", "internal_reasoning")
# When the prices of an entry in `overrides` count.
CONDITIONS = {"min_prompt_tokens", "min_unit_index", "utc_days", "utc_end", "utc_start"}
# The entries of a price list that are no price: a share taken off, and the other lists.
NOT_PRICES = {"discount", "overrides"} | CONDITIONS


def status(endpoint: Endpoint) -> State:
    """An answer about the key says that the service runs and takes the key; it has nothing else to tell."""
    ask(endpoint, "/v1/key")
    return State()


def price(listed: dict[str, Any]) -> Price | None:
    """The most the model takes under any condition; None when that cannot be read, as for a router's -1."""
    try:
        prices = [
            {name: dollars(value) for name, value in prices.items() if name not in NOT_PRICES}
            for prices in (listed, *(listed.get("overrides") or []))
        ]
        every = [value for some in prices for value in some.values()]
        if not {"prompt", "completion"} <= prices[0].keys():
            return None
    except (AttributeError, InvalidOperation, TypeError, ValueError):
        return None

    def highest(*names: str) -> Decimal:
        return max((some[name] for some in prices for name in names if name in some), default=Decimal(0))

    return Price(
        highest(*PROMPT_PRICES), highest(*COMPLETION_PRICES), highest("request"), free=not any(every)
    )


def models(endpoint: Endpoint) -> list[Model]:
    """The models that answer with text."""
    listed = ask(endpoint, "/v1/models")["data"]
    return [
        Model(
            model["id"],
            ("text", "images") if "image" in kinds["input_modalities"] else ("text",),
            price(model.get("pricing")),
        )
        for model in listed
        if "text" in (kinds := model["architecture"])["output_modalities"]
    ]


def limits(most: Price) -> dict[str, object]:
    """What keeps a request from a host that is dearer, or that would not hold the answer to its limit.

    The prices of tokens are for a million of them.
    """
    million = 10**6
    prices = {
        "prompt": float(most.prompt * million),
        "completion": float(most.completion * million),
        "request": float(most.request),
    }
    return {"provider": {"max_price": prices, "require_parameters": True}}
