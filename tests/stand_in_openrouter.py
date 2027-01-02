"""What a stand-in for OpenRouter says of its models and of those that host them."""

from typing import Any

from stand_in_engine import Engine

PER_TOKEN = {"prompt": "0.000001", "completion": "0"}


def entry(name: str, gives: str, pricing: dict[str, str] | None = None, *takes: str) -> dict[str, Any]:
    kinds = {"input_modalities": [*takes] or ["text"], "output_modalities": [gives]}
    return {"id": name, "architecture": kinds, "pricing": PER_TOKEN if pricing is None else pricing}


def listed(engine: Engine, *models: dict[str, Any]) -> None:
    engine.answers["/api/v1/models"] = {"data": [*models]}


def hosts(engine: Engine, name: str, **prices: dict[str, str]) -> None:
    """The hosts of a model, each by its name with what it takes."""
    told = [{"tag": tag, "pricing": pricing, "max_completion_tokens": 0} for tag, pricing in prices.items()]
    engine.answers[f"/api/v1/models/{name}/endpoints"] = {"data": {"endpoints": told}}


def sent_to(engine: Engine, path: str) -> dict[str, Any]:
    [body] = [body for asked, body in engine.sent if asked == path]
    return body
