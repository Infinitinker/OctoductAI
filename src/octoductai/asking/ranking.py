"""A ranking by the route that the engines share: each text with its score for a question."""

from math import isfinite
from threading import Event
from typing import Any

from octoductai.asking import client
from octoductai.contract.answers import Made
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.prompts import WorkPrompt
from octoductai.contract.provider import Options, Work

PATH = "/v1/rerank"


def scores_of(told: dict[str, Any], count: int) -> list[float]:
    """The score of each text, in the order they were given."""
    found = {int(one["index"]): float(one["relevance_score"]) for one in told["results"]}
    if found.keys() != set(range(count)) or not all(map(isfinite, found.values())):
        raise ValueError
    return [found[place] for place in range(count)]


def ranking(prompt: WorkPrompt, others: Options) -> Work:
    """The job; `others` goes with the request beside the question and the texts."""
    body = {"query": prompt.text, "documents": [*prompt.more], **others}

    def rank(endpoint: Endpoint, stop: Event) -> Made:
        told = client.post(endpoint, PATH, stop, body)
        scores = scores_of(told, len(prompt.more))
        return Made(numbers=[[score] for score in scores], cost=client.cost_in(told))

    return client.one_request(rank)
