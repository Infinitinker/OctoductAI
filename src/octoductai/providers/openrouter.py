"""OpenRouter: text models of many companies, in the cloud."""

from decimal import Decimal, InvalidOperation
from threading import Event
from typing import Any

from octoductai.asking import client
from octoductai.asking.http import ask
from octoductai.contract.answers import Model, Price, State, dollars
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.model_settings import Setting
from octoductai.contract.provider import READS_PICTURES, TEXT, Provider

# What a token of the prompt and of the answer may be billed as.
PROMPT_PRICES = ("prompt", "input_cache_read", "input_cache_write", "input_cache_write_1h")
COMPLETION_PRICES = ("completion", "internal_reasoning")
# When the prices of an entry in `overrides` count.
CONDITIONS = {"min_prompt_tokens", "min_unit_index", "utc_days", "utc_end", "utc_start"}
# The entries that are no price: a share taken off, and the other lists.
NOT_PRICES = {"discount", "overrides"} | CONDITIONS
# Prices outside the bound: no job sends sound, `costs` sees to pictures, and nobody can tell the searches.
OUTSIDE = {"audio", "image", "image_token", "input_audio_cache", "web_search"}
KNOWN = {*PROMPT_PRICES, *COMPLETION_PRICES, "request"} | OUTSIDE


def status(endpoint: Endpoint) -> State:
    """An answer about the key says that the service runs and takes the key; it has nothing else to tell."""
    ask(endpoint, "/v1/key")
    return State()


def price(listed: dict[str, Any]) -> Price | None:
    """The most the model takes under any condition; None when that cannot be told, as for a router's -1."""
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


def models(endpoint: Endpoint) -> list[Model]:
    """The models that answer with text."""
    listed = ask(endpoint, "/v1/models")["data"]
    return [
        Model(
            model["id"],
            (TEXT, READS_PICTURES) if "image" in kinds["input_modalities"] else (TEXT,),
            price(model.get("pricing")),
        )
        for model in listed
        if "text" in (kinds := model["architecture"])["output_modalities"]
    ]


def settings(endpoint: Endpoint, name: str, _: str, _stop: Event) -> list[Setting]:
    """What the model takes, as its entry in the list says."""
    listed = ask(endpoint, "/v1/models")["data"]
    said = {one for model in listed if model["id"] == name for one in model.get("supported_parameters") or ()}
    return [setting for setting in client.SETTINGS if setting.name in said]


def limits(most: Price) -> dict[str, object]:
    """What keeps a request from a host that is dearer, or that would not hold the answer to its limit.

    The prices of tokens are for a million of them.
    """
    prices = {"prompt": float(most.prompt * 10**6), "completion": float(most.completion * 10**6)}
    most_told = {"max_price": {**prices, "request": float(most.request)}, "require_parameters": True}
    return {"provider": most_told}


PROVIDER = Provider("openrouter", status, models, answer=client.answer, settings=settings, limits=limits)
