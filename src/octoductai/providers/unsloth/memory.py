"""What Unsloth Desktop has in its memory, and how a model gets there and out again.

It answers with the model it has loaded, whatever a request names, so a text model is loaded first and then
checked. A load by the path of a file never downloads, one by the name of a model may.
"""

from functools import partial
from uuid import uuid4

from octoductai.asking.http import ask, order
from octoductai.contract.answers import Cards
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import DECISION, TEXT, Load, same_model
from octoductai.providers.unsloth.disk import file_of, full_name
from octoductai.texts import text

MEDIA = ("images", "video")
# A load that is over, or none.
STILL = {None, "ready", "error"}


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
