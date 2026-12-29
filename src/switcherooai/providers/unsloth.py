"""Unsloth Desktop: text models, and the decision model it has loaded."""

from switcherooai.providers.engine import Model, State, ask
from switcherooai.settings import Endpoint

STATUS_SECONDS = 5
# The app looks through the disk for its first list, which took 4 to 10 s with six models.
MODELS_SECONDS = 60


def loaded_decision_model(endpoint: Endpoint) -> list[str]:
    """The decision model in memory; the app's list of the others does not say which are on the disk."""
    name = ask(endpoint, "/api/settings/systemone", STATUS_SECONDS)["loaded_model"]
    return [name] if name else []


def status(endpoint: Endpoint) -> State:
    """Every kind of model counts as loaded, since any of them holds the graphics cards."""
    version = ask(endpoint, "/api/health", STATUS_SECONDS).get("version")
    loaded = [model["id"] for model in ask(endpoint, "/api/inference/loaded-models", STATUS_SECONDS)["data"]]
    loaded += loaded_decision_model(endpoint)
    for kind in ("images", "video"):
        media = ask(endpoint, f"/api/inference/{kind}/status", STATUS_SECONDS)
        if media["loaded"]:
            loaded.append(media["repo_id"])
    return State(version, tuple(loaded))


def models(endpoint: Endpoint) -> list[Model]:
    """The text models that are whole on the disk, and the loaded decision model.

    The app's list also names models it has only a part of, whose load would download the rest; connected
    models of other services, which have no `loaded`; and models for sound, which have no `capabilities`.
    """
    listed = ask(endpoint, "/v1/models", MODELS_SECONDS)["data"]
    on_disk = ask(endpoint, "/api/models/local", MODELS_SECONDS)["models"]
    in_part = {model["id"] for model in on_disk if model["partial"]}
    found = [
        Model(model["id"], ("text", "images") if model["capabilities"].get("vision") else ("text",))
        for model in listed
        if "loaded" in model and "capabilities" in model and model["id"] not in in_part
    ]
    return found + [Model(name, ("decisions",)) for name in loaded_decision_model(endpoint)]
