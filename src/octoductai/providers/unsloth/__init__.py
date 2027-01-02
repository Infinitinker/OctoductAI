"""Unsloth Desktop: models for text, decisions, speech, transcripts and embeddings."""

from dataclasses import replace
from threading import Event

from octoductai.asking import client
from octoductai.asking.embeddings import embeddings
from octoductai.asking.http import ask
from octoductai.contract.answers import Model, State
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.model_settings import Setting
from octoductai.contract.prompts import WorkPrompt
from octoductai.contract.provider import (
    DECISION,
    EMBEDDING,
    SPEECH,
    TEXT,
    TRANSCRIPT,
    OnCards,
    Provider,
    Work,
)
from octoductai.providers.unsloth.disk import decision_model, embedder, sound_models, text_models
from octoductai.providers.unsloth.memory import (
    cards,
    check_loaded,
    holds,
    load,
    loaded,
    loaded_decision_model,
    unload,
)
from octoductai.providers.unsloth.sound import languages, speech, transcript, voice_settings


def status(endpoint: Endpoint) -> State:
    return State(ask(endpoint, "/api/health").get("version"), loaded(endpoint))


def models(endpoint: Endpoint) -> list[Model]:
    """The models for text, sound and embeddings on the disk, and the loaded decision model."""
    texts = (model for _, model in text_models(endpoint))
    decisions = (Model(name, (DECISION,)) for name in loaded_decision_model(endpoint))
    own = embedder(endpoint)
    return [*texts, *sound_models(endpoint), *decisions, *([own] if own else [])]


def find(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    """The model of this name. The app is asked for a decision model, which may be on no list.

    A text model may be named in full, as `status` shows it. The job then takes no other quantization.
    """
    if kind == DECISION:
        return decision_model(endpoint, name)
    if kind == EMBEDDING:
        own = embedder(endpoint)
        return own if own and own.name == name else None
    if kind != TEXT:
        return next((one for one in sound_models(endpoint) if one.name == name and kind in one.can), None)
    found = [model for full, model in text_models(endpoint) if name in {model.name, full}]
    # The one listed by just this name comes before one that only has it in full.
    found.sort(key=lambda model: model.name != name)
    return replace(found[0], name=name) if found else None


def same_embedder(asked: str, told: str) -> bool:
    """The app answers with the part of it that runs the model before the name."""
    return told == asked or told.endswith(f":{asked}")


def make(endpoint: Endpoint, model: str, prompt: WorkPrompt, _: Event) -> Work:
    if prompt.kind == SPEECH:
        return speech(model, prompt)
    if prompt.kind == TRANSCRIPT:
        return transcript(endpoint, model, prompt)
    return embeddings(model, prompt, {}, same=same_embedder)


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
    holds=holds,
)
