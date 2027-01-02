"""What OpenRouter's lists say of a model: what it takes and gives, and what it lets the user set."""

from collections.abc import Collection
from typing import Any

from octoductai.asking.http import ask
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.model_settings import SEED, SIZE, Form, Setting

SEEDS = 2**31 - 1
# A model of this ending is for many requests that are answered later, and no route here takes it.
BATCH = ":batch"


def entries(endpoint: Endpoint, path: str) -> list[dict[str, Any]]:
    return [model for model in ask(endpoint, path)["data"] if not model["id"].endswith(BATCH)]


def all_that_give(endpoint: Endpoint, kind: str) -> list[dict[str, Any]]:
    """The models that give a result of this kind, by the name that the lists have for it."""
    listed = entries(endpoint, f"/v1/models?output_modalities={kind}")
    return [model for model in listed if kind in model["architecture"]["output_modalities"]]


def entry(endpoint: Endpoint, path: str, name: str) -> dict[str, Any]:
    """What the list says of this model; nothing when it is not there."""
    return next((model for model in entries(endpoint, path) if model["id"] == name), {})


def as_setting(name: str, told: dict[str, Any]) -> Setting:
    if name == SEED:
        return Setting(SEED, Form.WHOLE, least=0, most=SEEDS)
    if name == SIZE:
        return Setting(SIZE, Form.SIZE, least=1)
    match told["type"]:
        case "enum":
            return Setting(name, Form.OPTION, options=tuple(str(one) for one in told["values"]))
        case "range" | "integer" | "number":
            least, most = told.get("min"), told.get("max")
            whole = isinstance(least, int) and isinstance(most, int)
            return Setting(name, Form.WHOLE if whole else Form.NUMBER, least=least, most=most)
        case "boolean":
            return Setting(name, Form.YES_NO)
        case _:
            return Setting(name, Form.TEXT)


def settings_in(takes: dict[str, Any], names: Collection[str]) -> list[Setting]:
    """Of what a model takes, that which the user may set."""
    return [as_setting(name, takes[name]) for name in names if name in takes]
