"""Unsloth Desktop: models for text, decisions, speech and transcripts."""

from dataclasses import replace
from threading import Event

from octoductai.asking import client
from octoductai.asking.http import ask
from octoductai.contract.answers import Model, State
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.model_settings import Setting
from octoductai.contract.prompts import WorkPrompt
from octoductai.contract.provider import DECISION, SPEECH, TEXT, TRANSCRIPT, OnCards, Provider, Work
from octoductai.providers.unsloth.disk import decision_model, sound_models, text_models
from octoductai.providers.unsloth.memory import (
    cards,
    check_loaded,
    load,
    loaded,
    loaded_decision_model,
    unload,
)
from octoductai.providers.unsloth.sound import languages, speech, transcript, voice_settings


def status(endpoint: Endpoint) -> State:
    return State(ask(endpoint, "/api/health").get("version"), loaded(endpoint))


def models(endpoint: Endpoint) -> list[Model]:
    """The models for text and sound on the disk, and the loaded decision model."""
    found = [*(model for _, model in text_models(endpoint)), *sound_models(endpoint)]
    return found + [Model(name, (DECISION,)) for name in loaded_decision_model(endpoint)]


def find(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    """The model of this name. The app is asked for a decision model, which may be on no list.

    A text model may be named in full, as `status` shows it. The job then takes no other quantization.
    """
    if kind == DECISION:
        return decision_model(endpoint, name)
    if kind != TEXT:
        return next((one for one in sound_models(endpoint) if one.name == name and kind in one.can), None)
    found = [model for full, model in text_models(endpoint) if name in {model.name, full}]
    # The one listed by just this name comes before one that only has it in full.
    found.sort(key=lambda model: model.name != name)
    return replace(found[0], name=name) if found else None


def make(endpoint: Endpoint, model: str, prompt: WorkPrompt, _: Event) -> Work:
    return speech(model, prompt) if prompt.kind == SPEECH else transcript(endpoint, model, prompt)


def settings(endpoint: Endpoint, model: str, kind: str, stop: Event) -> list[Setting]:
    if kind == SPEECH:
        return voice_settings(endpoint, model)
    if kind == TRANSCRIPT:
        return languages(endpoint, model)
    return client.settings(endpoint, model, kind, stop)


PROVIDER = Provider(
    "unsloth",
    status,
    models,
    find,
    answer=client.answer,
    decide=client.decide,
    make=make,
    settings=settings,
    cards=OnCards(cards, unload, load),
    check_loaded=check_loaded,
)
