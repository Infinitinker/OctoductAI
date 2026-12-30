"""Unsloth Desktop: text models, one of which it loads at a time, and decision models.

It answers with the model it has loaded, whatever a request names, so a text model is loaded first and then
checked. A load by the path of a file never downloads, one by the name of a model may.
"""

from urllib.parse import urlencode

from switcherooai.asking.http import ask, order
from switcherooai.contract.answers import Cards, Model, State
from switcherooai.contract.endpoint import Endpoint, same_model
from switcherooai.contract.errors import EngineError
from switcherooai.texts import text

MEDIA = ("images", "video")
# A load that is over, or none.
STILL = {None, "ready", "error"}


def loaded_text_models(endpoint: Endpoint) -> dict[str, str]:
    """The name the app gives each, and the one with its quantization, where the app tells that."""
    listed = ask(endpoint, "/api/inference/loaded-models")["data"]
    quants = {model["id"]: f":{model['quant']}" if model.get("quant") else "" for model in listed}
    return {name: name.removesuffix(quant) + quant for name, quant in quants.items()}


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


def models(endpoint: Endpoint) -> list[Model]:
    """The text models that are whole on the disk, and the loaded decision model.

    The app's list also names models it has only a part of, whose load would download the rest; connected
    models of other services, which have no `loaded`; and models for sound, which have no `capabilities`.
    """
    listed = ask(endpoint, "/v1/models")["data"]
    on_disk = ask(endpoint, "/api/models/local")["models"]
    in_part = {model["id"] for model in on_disk if model["partial"]}
    found = [
        Model(model["id"], ("text", "images") if model["capabilities"].get("vision") else ("text",))
        for model in listed
        if "loaded" in model and "capabilities" in model and model["id"] not in in_part
    ]
    return found + [Model(name, ("decisions",)) for name in loaded_decision_model(endpoint)]


def decision_model(endpoint: Endpoint, name: str) -> list[Model]:
    """The decision model of this name, if it is whole on the disk: a request for another would download it.

    One of the app's connections to other services is none of these: it would take the work elsewhere.
    """
    settings = ask(endpoint, "/api/settings/systemone")
    if not settings["enabled"]:
        raise EngineError(text("engine.decisions_off"))
    if name not in {model["name"] for model in settings["models"]}:
        return []
    plan = ask(endpoint, f"/api/settings/systemone/resolve?{urlencode({'model': name})}")
    return [Model(name, ("decisions",))] if plan["cached"] is True else []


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
    listed, *_ = (model for model in ask(endpoint, "/v1/models")["data"] if model["id"] == name)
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


def load(endpoint: Endpoint, path: str, attempt: str) -> None:
    """Load the file, but only into an app that has no other model and no work."""
    order(endpoint, "/v1/load", {"model_path": path, "require_idle": True, "load_request_id": attempt})


def check_loaded(endpoint: Endpoint, name: str) -> None:
    """Refuse to go on without this model: the app would answer with another."""
    if not any(same_model(endpoint, name, other) for other in loaded_text_models(endpoint).values()):
        raise EngineError(text("engine.not_loaded", model=name))


def cancel_load(endpoint: Endpoint, path: str, attempt: str) -> None:
    """Stop this load alone: a model that is already loaded stays."""
    order(endpoint, "/v1/unload", {"model_path": path, "cancel_load_request_id": attempt})
