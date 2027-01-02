"""Unsloth Desktop: text models, one of which it loads at a time, and decision models.

It answers with the model it has loaded, whatever a request names, so a text model is loaded first and then
checked. A load by the path of a file never downloads, one by the name of a model may.
"""

from dataclasses import replace
from functools import partial
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

from octoductai.asking import client
from octoductai.asking.http import ask, order
from octoductai.contract.answers import Cards, Model, State
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import DECISION, READS_PICTURES, TEXT, Load, OnCards, Provider, same_model
from octoductai.texts import text

MEDIA = ("images", "video")
# A load that is over, or none.
STILL = {None, "ready", "error"}


def full_name(listed: dict[str, Any]) -> str:
    """The name of a model in a list of the app, with its quantization where the list tells that."""
    name: str = listed["id"]
    quant = f":{listed['quant']}" if listed.get("quant") else ""
    return name.removesuffix(quant) + quant


def loaded_text_models(endpoint: Endpoint) -> dict[str, str]:
    """The name the app gives each, and its full name."""
    return {model["id"]: full_name(model) for model in ask(endpoint, "/api/inference/loaded-models")["data"]}


def loaded_decision_model(endpoint: Endpoint) -> list[str]:
    """The decision model in memory; the app's list of the others does not say which are on the disk."""
    name = ask(endpoint, "/api/settings/systemone")["loaded_model"]
    return [name] if name else []


def loaded(endpoint: Endpoint) -> tuple[str, ...]:
    """Every kind of model counts, since any of them holds the graphics cards."""
    names = [*loaded_text_models(endpoint).values(), *loaded_decision_model(endpoint)]
    media = [ask(endpoint, f"/api/inference/{kind}/status") for kind in MEDIA]
    return (*names, *(state["repo_id"] for state in media if state["loaded"]))


def status(endpoint: Endpoint) -> State:
    return State(ask(endpoint, "/api/health").get("version"), loaded(endpoint))


def text_models(endpoint: Endpoint) -> list[tuple[str, Model]]:
    """The text models that are whole on the disk, each with its full name.

    One with several quantizations is listed by its plain name and once more for each of them, so two may
    share a full name. The app's list also names models it has only a part of, whose load would download the
    rest; connected models of other services, which have no `loaded`; and models for sound, which have no
    `capabilities`.
    """
    listed = ask(endpoint, "/v1/models")["data"]
    on_disk = ask(endpoint, "/api/models/local")["models"]
    in_part = {model["id"] for model in on_disk if model["partial"]}
    kept = [
        model
        for model in listed
        if "loaded" in model and "capabilities" in model and model["id"] not in in_part
    ]
    can = [(TEXT, READS_PICTURES) if model["capabilities"].get("vision") else (TEXT,) for model in kept]
    return [(full_name(model), Model(model["id"], can)) for model, can in zip(kept, can, strict=True)]


def models(endpoint: Endpoint) -> list[Model]:
    """The text models on the disk, and the loaded decision model."""
    found = [model for _, model in text_models(endpoint)]
    return found + [Model(name, (DECISION,)) for name in loaded_decision_model(endpoint)]


def decision_model(endpoint: Endpoint, name: str) -> Model | None:
    """The decision model of this name, if it is whole on the disk: a request for another would download it.

    One of the app's connections to other services is none of these: it would take the work elsewhere.
    """
    settings = ask(endpoint, "/api/settings/systemone")
    if not settings["enabled"]:
        raise EngineError(text("engine.decisions_off"))
    if name not in {model["name"] for model in settings["models"]}:
        return None
    plan = ask(endpoint, f"/api/settings/systemone/resolve?{urlencode({'model': name})}")
    return Model(name, (DECISION,)) if plan["cached"] is True else None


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


def cards(endpoint: Endpoint) -> Cards:
    """What it holds, and whether it answers, makes a picture or a video, trains or loads just now."""
    working = (
        ask(endpoint, "/api/inference/active-generations")["count"] > 0
        or ask(endpoint, "/api/inference/load-progress")["phase"] not in STILL
        or ask(endpoint, "/api/settings/systemone")["loading_model"] is not None
        or ask(endpoint, "/api/train/status")["is_training_running"]
        or any(ask(endpoint, f"/api/inference/{kind}/generate-progress")["active"] for kind in MEDIA)
        or any(ask(endpoint, f"/api/inference/{kind}/load-progress")["phase"] not in STILL for kind in MEDIA)
    )
    return Cards(working, loaded(endpoint))


def unload(endpoint: Endpoint) -> None:
    """Unload every model; the app refuses for one that still answers."""
    for name in loaded_text_models(endpoint):
        order(endpoint, "/v1/unload", {"model_path": name})
    if loaded_decision_model(endpoint):
        order(endpoint, "/api/settings/systemone/unload", {})
    for kind in MEDIA:
        state = ask(endpoint, f"/api/inference/{kind}/status")
        if state["loaded"]:
            # With the number of its load, so that no other model is unloaded in its place.
            order(endpoint, f"/api/inference/{kind}/unload", {"expected_load_id": state["resident_load_id"]})


def file_of(endpoint: Endpoint, name: str) -> str:
    """The path of the model's file, the only form of a model that is sure to load without a download."""
    listed, *_ = (one for one in ask(endpoint, "/v1/models")["data"] if name in {one["id"], full_name(one)})
    quant = listed.get("quant") or ""
    asked = urlencode({"repo_id": name.removesuffix(f":{quant}"), "variant": quant})
    path: str = ask(endpoint, f"/api/models/cached-model-path?{asked}")["path"]
    if not path.lower().endswith(".gguf"):
        raise EngineError(text("engine.no_file"))
    return path


def memory_needed(endpoint: Endpoint, path: str) -> int:
    """The bytes that a load takes beyond what the cards have free, so from the computer's own memory."""
    size = ask(endpoint, "/v1/estimate-memory", {"model_path": path})
    if not size["available"]:
        return 0
    on_cards = size["gpu_bytes"]
    # The context shrinks until the model fits the cards, down to this floor.
    floor = size.get("gpu_floor_bytes") or on_cards
    free = sum(device["vram_free_bytes"] for device in ask(endpoint, "/api/system")["gpu"]["devices"])
    return int(size["total_bytes"] - on_cards + max(0, floor - free))


def load(endpoint: Endpoint, model: str, kind: str) -> Load:
    """The load of a text model from its file, and only into an app that has no other and no work.

    The app loads a decision model by itself.
    """
    if kind == DECISION:
        return Load()
    path = file_of(endpoint, model)
    # With the number of the load, a cancel stops this one alone: a model that is already loaded stays.
    attempt = f"octoductai-{uuid4()}"
    ordered: dict[str, object] = {"model_path": path, "require_idle": True, "load_request_id": attempt}
    canceled: dict[str, object] = {"model_path": path, "cancel_load_request_id": attempt}
    return Load(
        memory_needed(endpoint, path),
        start=partial(order, path="/v1/load", body=ordered),
        cancel=partial(order, path="/v1/unload", body=canceled),
    )


def check_loaded(endpoint: Endpoint, model: str, kind: str) -> None:
    """Refuse an answer without this model: the app would answer with another."""
    if kind != TEXT:
        return
    if not any(same_model(model, name) for name in loaded_text_models(endpoint).values()):
        raise EngineError(text("engine.not_loaded", model=model))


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
