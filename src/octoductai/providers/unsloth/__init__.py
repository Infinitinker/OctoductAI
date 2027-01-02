"""Unsloth Desktop: text models, one of which it loads at a time, and decision models."""

from dataclasses import replace

from octoductai.asking import client
from octoductai.asking.http import ask
from octoductai.contract.answers import Model, State
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.provider import DECISION, OnCards, Provider
from octoductai.providers.unsloth.disk import decision_model, text_models
from octoductai.providers.unsloth.memory import (
    cards,
    check_loaded,
    load,
    loaded,
    loaded_decision_model,
    unload,
)


def status(endpoint: Endpoint) -> State:
    return State(ask(endpoint, "/api/health").get("version"), loaded(endpoint))


def models(endpoint: Endpoint) -> list[Model]:
    """The text models on the disk, and the loaded decision model."""
    found = [model for _, model in text_models(endpoint)]
    return found + [Model(name, (DECISION,)) for name in loaded_decision_model(endpoint)]


def find(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    """The model of this name. The app is asked for a decision model, which may be on no list.

    A text model may be named in full, as `status` shows it. The job then takes no other quantization.
    """
    if kind == DECISION:
        return decision_model(endpoint, name)
    found = [model for full, model in text_models(endpoint) if name in {model.name, full}]
    # The one listed by just this name comes before one that only has it in full.
    found.sort(key=lambda model: model.name != name)
    return replace(found[0], name=name) if found else None


PROVIDER = Provider(
    "unsloth",
    status,
    models,
    find,
    answer=client.answer,
    decide=client.decide,
    settings=client.settings,
    cards=OnCards(cards, unload, load),
    check_loaded=check_loaded,
)
