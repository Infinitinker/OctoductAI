"""What Unsloth Desktop has in its memory, and how a model gets there and out again.

It answers with the model it has loaded, whatever a request names, so a text model is loaded first and then
checked. A load by the path of a file never downloads, one by the name of a model may.
"""

from functools import partial
from typing import Any
from uuid import uuid4

from octoductai.asking.http import ask, order
from octoductai.contract.answers import Cards
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import SPEECH, TEXT, Load, same_model
from octoductai.providers.unsloth.disk import (
    file_of,
    full_name,
    sound_models,
    speech_file,
    speech_folder,
    transcribers,
)
from octoductai.texts import text

MEDIA = ("images", "video")
# A load that is over, or none.
STILL = {None, "ready", "error"}


def name_of(endpoint: Endpoint, loaded: dict[str, Any]) -> str:
    """The full name of a loaded model. Of one for speech the app tells only a part, which others have too."""
    if "audio_workflows" in loaded:
        for model in sound_models(endpoint):
            if SPEECH in model.can and model.name.startswith(f"{loaded['id']}/"):
                file = speech_file(endpoint, speech_folder(endpoint, model.name))
                if ask(endpoint, "/v1/validate", {"model_path": file})["resident"]:
                    return model.name
    return full_name(loaded)


def loaded_models(endpoint: Endpoint) -> dict[str, str]:
    """The models for text and speech: the name the app gives each, and its full name."""
    listed = ask(endpoint, "/api/inference/loaded-models")["data"]
    return {model["id"]: name_of(endpoint, model) for model in listed}


def is_loaded(endpoint: Endpoint, model: str) -> bool:
    return any(same_model(model, name) for name in loaded_models(endpoint).values())


def loaded_decision_model(endpoint: Endpoint) -> list[str]:
    """The decision model in memory; the app's list of the others does not say which are on the disk."""
    name = ask(endpoint, "/api/settings/systemone")["loaded_model"]
    return [name] if name else []


def loaded_transcribers(endpoint: Endpoint) -> list[str]:
    return [part["loaded_model"] for part in transcribers(endpoint) if part["loaded_model"]]


def loaded(endpoint: Endpoint) -> tuple[str, ...]:
    """Every kind of model counts, since any of them holds the graphics cards."""
    names = [
        *loaded_models(endpoint).values(),
        *loaded_decision_model(endpoint),
        *loaded_transcribers(endpoint),
    ]
    media = [ask(endpoint, f"/api/inference/{kind}/status") for kind in MEDIA]
    return (*names, *(state["repo_id"] for state in media if state["loaded"]))


def cards(endpoint: Endpoint) -> Cards:
    """What it holds, and whether it answers, makes a picture or a video, trains or loads just now.

    It does not tell whether it writes a transcript, but lets one end before it unloads the model.
    """
    working = (
        ask(endpoint, "/api/inference/active-generations")["count"] > 0
        or ask(endpoint, "/api/inference/load-progress")["phase"] not in STILL
        or ask(endpoint, "/api/settings/systemone")["loading_model"] is not None
        or any(part["loading"] for part in transcribers(endpoint))
        or ask(endpoint, "/api/train/status")["is_training_running"]
        or any(ask(endpoint, f"/api/inference/{kind}/generate-progress")["active"] for kind in MEDIA)
        or any(ask(endpoint, f"/api/inference/{kind}/load-progress")["phase"] not in STILL for kind in MEDIA)
    )
    return Cards(working, loaded(endpoint))


def unload(endpoint: Endpoint) -> None:
    """Unload every model; the app refuses for one that still answers."""
    for name in loaded_models(endpoint):
        order(endpoint, "/v1/unload", {"model_path": name})
    if loaded_decision_model(endpoint):
        order(endpoint, "/api/settings/systemone/unload", {})
    if loaded_transcribers(endpoint):
        order(endpoint, "/api/inference/audio/stt/unload", {})
    for kind in MEDIA:
        state = ask(endpoint, f"/api/inference/{kind}/status")
        if state["loaded"]:
            # With the number of its load, so that no other model is unloaded in its place.
            order(endpoint, f"/api/inference/{kind}/unload", {"expected_load_id": state["resident_load_id"]})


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


def whole_speech_model(endpoint: Endpoint, model: str) -> str:
    """The file of a model for speech, if the app has all that its load needs."""
    folder = speech_folder(endpoint, model)
    plan = ask(endpoint, "/api/inference/audio/download-plan", {"model_path": folder})
    if plan["entries"] or plan["plan_failed"]:
        raise EngineError(text("engine.in_part"))
    return speech_file(endpoint, folder)


def load(endpoint: Endpoint, model: str, kind: str) -> Load:
    """The load of a model for text or speech from its file, and only into an app with no other and no work.

    The app loads a model for decisions or transcripts by itself.
    """
    if kind not in {TEXT, SPEECH}:
        return Load()
    path = whole_speech_model(endpoint, model) if kind == SPEECH else file_of(endpoint, model)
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
    if kind in {TEXT, SPEECH} and not is_loaded(endpoint, model):
        raise EngineError(text("engine.not_loaded", model=model))
