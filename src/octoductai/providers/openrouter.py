"""OpenRouter: models for text and embeddings of many companies, in the cloud."""

from collections.abc import Generator
from decimal import Decimal, InvalidOperation
from threading import Event
from typing import Any

from octoductai.asking import client
from octoductai.asking.embeddings import embeddings
from octoductai.asking.http import ask
from octoductai.contract.answers import End, Model, Price, State, dollars
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.model_settings import Setting
from octoductai.contract.prompts import PDF, PICTURE, SOUND, VIDEO, WorkPrompt
from octoductai.contract.provider import EMBEDDING, READS, TEXT, Messages, Options, Provider, Work
from octoductai.texts import text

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
# What the list calls the kinds of file that a model reads.
READ_AS = {"image": PICTURE, "video": VIDEO, "audio": SOUND}
# What the list calls a PDF, for a model that reads one by itself.
OWN_PDF = "file"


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


def abilities(reads: list[str]) -> tuple[str, ...]:
    """What a text model can do. The service makes a text of a PDF for one that does not read it."""
    return (TEXT, *(READS[kind] for name, kind in READ_AS.items() if name in reads), READS[PDF])


def text_models(endpoint: Endpoint) -> list[Model]:
    listed = ask(endpoint, "/v1/models")["data"]
    return [
        Model(
            model["id"],
            abilities(kinds["input_modalities"]),
            price(model.get("pricing")),
        )
        for model in listed
        if "text" in (kinds := model["architecture"])["output_modalities"]
    ]


def embedding_models(endpoint: Endpoint) -> list[Model]:
    """They are in a list of their own."""
    listed = ask(endpoint, "/v1/embeddings/models")["data"]
    return [Model(model["id"], (EMBEDDING,), price(model.get("pricing"))) for model in listed]


def models(endpoint: Endpoint) -> list[Model]:
    return [*text_models(endpoint), *embedding_models(endpoint)]


def find(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    """Only the list of the kind is asked for."""
    lists = {TEXT: text_models, EMBEDDING: embedding_models}
    found = lists[kind](endpoint) if kind in lists else []
    return next((model for model in found if model.name == name), None)


def settings(endpoint: Endpoint, name: str, kind: str, _stop: Event) -> list[Setting]:
    """What the model takes, as its entry in the list says."""
    if kind != TEXT:
        return []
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


def has_pdf(messages: Messages) -> bool:
    parts = [part for message in messages if isinstance(part := message["content"], list)]
    return any(one["type"] == "file" for part in parts for one in part)


def answer(
    endpoint: Endpoint, model: str, messages: Messages, options: Options, stop: Event
) -> Generator[str | End]:
    """The answer. What reads a PDF is named: unnamed, it would be a reader with a price of its own."""
    if has_pdf(messages):
        listed = ask(endpoint, "/v1/models")["data"]
        own = any(one["id"] == model and OWN_PDF in one["architecture"]["input_modalities"] for one in listed)
        reader = {"id": "file-parser", "pdf": {"engine": "native" if own else "cloudflare-ai"}}
        options = {**options, "plugins": [reader]}
    yield from client.answer(endpoint, model, messages, options, stop)


def make(endpoint: Endpoint, name: str, prompt: WorkPrompt, _: Event) -> Work:
    """Held to the price that the list has now."""
    model = find(endpoint, name, EMBEDDING)
    if not model:
        raise EngineError(text("job.no_host"))
    return embeddings(name, prompt, limits(model.price) if model.price else {})


PROVIDER = Provider("openrouter", status, models, find, answer, make=make, settings=settings, limits=limits)
