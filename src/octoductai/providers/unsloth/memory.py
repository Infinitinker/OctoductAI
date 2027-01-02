"""What Unsloth Desktop has in its memory, and how a model gets there and out again.

It answers with the model it has loaded, whatever a request names, so a text model is loaded first and then
checked. A load by the path of a file never downloads, one by the name of a model may.
"""

from collections.abc import Callable, Sequence
from functools import partial
from typing import Any
from uuid import uuid4

from octoductai.asking.http import ask, order
from octoductai.asking.waiting import at_once
from octoductai.contract.answers import Cards
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import SPEECH, TEXT, Load, same_model
from octoductai.providers.unsloth.disk import (
    TRANSCRIBERS,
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
# What the app is asked to learn whether it is at work, and the answers that say so.
WORK: dict[str, Callable[[Any], bool]] = {
    "/api/inference/active-generations": lambda told: told["count"] > 0,
    "/api/inference/load-progress": lambda told: told["phase"] not in STILL,
    "/api/settings/systemone": lambda told: told["loading_model"] is not None,
    TRANSCRIBERS: lambda told: any(part["loading"] for part in transcribers(told)),
    "/api/train/status": lambda told: told["is_training_running"],
    **{f"/api/inference/{kind}/generate-progress": lambda told: told["active"] for kind in MEDIA},
    **{f"/api/inference/{kind}/load-progress": lambda told: told["phase"] not in STILL for kind in MEDIA},
}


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


def full_names(endpoint: Endpoint) -> list[str]:
    return [*loaded_models(endpoint).values()]


def holds(asked: str, held: str) -> bool:
    """Whether the loaded model is surely the one asked for.

    A name shorter than that one does not tell which quantization is loaded.
    """
    return same_model(asked, held) and len(held) >= len(asked)


def is_loaded(endpoint: Endpoint, model: str) -> bool:
    return any(same_model(model, name) for name in full_names(endpoint))


def loaded_decision_model(endpoint: Endpoint) -> list[str]:
    """The decision model in memory; the app's list of the others does not say which are on the disk."""
    name = ask(endpoint, "/api/settings/systemone")["loaded_model"]
    return [name] if name else []


def loaded_transcribers(endpoint: Endpoint) -> list[str]:
    parts = transcribers(ask(endpoint, TRANSCRIBERS))
    return [part["loaded_model"] for part in parts if part["loaded_model"]]


def loaded_embedder(endpoint: Endpoint) -> list[str]:
    told = ask(endpoint, "/api/settings/embedding-model")
    return [told["embedding_model"]] if told["loaded"] else []


def loaded_media(endpoint: Endpoint, kind: str) -> list[str]:
    told = ask(endpoint, f"/api/inference/{kind}/status")
    return [told["repo_id"]] if told["loaded"] else []


def all_at_once[T](calls: Sequence[Callable[[], T]]) -> list[T]:
    """What each gives. One after the other, they could take longer than a look at an engine may.

    On Windows a connection to `localhost` alone takes two seconds.
    """
    told = at_once(calls, None)
    return [told[place] for place in range(len(calls))]


def loaded(endpoint: Endpoint) -> tuple[str, ...]:
    """Every kind of model counts, since any of them holds the graphics cards."""
    looks = (full_names, loaded_decision_model, loaded_transcribers, loaded_embedder)
    media = [partial(loaded_media, endpoint, kind) for kind in MEDIA]
    found = all_at_once([*(partial(look, endpoint) for look in looks), *media])
    return tuple(name for names in found for name in names)


def works(endpoint: Endpoint, path: str, sign: Callable[[Any], bool]) -> bool:
    return sign(ask(endpoint, path))


def cards(endpoint: Endpoint) -> Cards:
    """What it holds, and whether it answers, makes a picture or a video, trains or loads just now.

    It does not tell whether it writes a transcript, but lets one end before it unloads the model.
    """
    working = any(all_at_once([partial(works, endpoint, path, sign) for path, sign in WORK.items()]))
    return Cards(working, loaded(endpoint))


def unload(endpoint: Endpoint) -> None:
    """Unload every model; the app refuses for one that still answers."""
    for name in loaded_models(endpoint):
        order(endpoint, "/v1/unload", {"model_path": name})
    if loaded_decision_model(endpoint):
        order(endpoint, "/api/settings/systemone/unload", {})
    if loaded_transcribers(endpoint):
        order(endpoint, "/api/inference/audio/stt/unload", {})
    if loaded_embedder(endpoint):
        order(endpoint, "/api/settings/embedding-model/unload", {})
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

    The app loads a model for decisions, transcripts or embeddings by itself.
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
