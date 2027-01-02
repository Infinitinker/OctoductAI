"""The embeddings of a model: for each text the numbers that stand for its meaning, all from one request."""

from collections.abc import Callable, Iterable, Sequence
from contextlib import suppress
from math import isfinite
from threading import Event
from typing import Any

from octoductai.asking import client
from octoductai.contract.answers import Made, dollars
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.model_settings import taken
from octoductai.contract.prompts import WorkPrompt
from octoductai.contract.provider import Options, Work, same_model
from octoductai.texts import text

PATH = "/v1/embeddings"


def in_order(told: dict[str, Any]) -> list[Sequence[float]]:
    """The embeddings as most engines give them, each with the number of its text."""
    return [one["embedding"] for one in sorted(told["data"], key=lambda one: int(one["index"]))]


def embeddings(  # noqa: PLR0913 - how the provider gives them
    model: str,
    prompt: WorkPrompt,
    others: Options,
    *,
    path: str = PATH,
    found: Callable[[dict[str, Any]], Iterable[Sequence[float]]] = in_order,
    same: client.SameModel = same_model,
) -> Work:
    """The job; `others` goes with the request beside the texts."""
    taken([], prompt.settings)
    body = {"model": model, "input": prompt.texts, **others}

    def measure(endpoint: Endpoint, stop: Event) -> Made:
        told = client.post(endpoint, path, stop, body)
        if endpoint.local and not same(model, told["model"]):
            raise EngineError(text("engine.not_loaded", model=model))
        numbers = [[float(number) for number in one] for one in found(told)]
        whole = len(numbers) == len(prompt.texts) and len({len(one) for one in numbers}) == 1
        if not whole or not all(one and all(map(isfinite, one)) for one in numbers):
            raise ValueError
        cost = None
        with suppress(ArithmeticError, LookupError, TypeError, ValueError):
            cost = dollars(told["usage"]["cost"])
        return Made(numbers=numbers, cost=cost)

    return client.one_request(measure)
