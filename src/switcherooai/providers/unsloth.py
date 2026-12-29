"""Unsloth Desktop: text models, and the decision model it has loaded."""

from switcherooai.providers.engine import Model, State, ask
from switcherooai.settings import Endpoint


def loaded_decision_model(endpoint: Endpoint) -> list[str]:
    """The decision model in memory; the app's list of the others does not say which are on the disk."""
    name = ask(endpoint, "/api/settings/systemone")["loaded_model"]
    return [name] if name else []


def status(endpoint: Endpoint) -> State:
    """Every kind of model counts as loaded, since any of them holds the graphics cards."""
    version = ask(endpoint, "/api/health").get("version")
    loaded = [model["id"] for model in ask(endpoint, "/api/inference/loaded-models")["data"]]
    loaded += loaded_decision_model(endpoint)
    for kind in ("images", "video"):
        media = ask(endpoint, f"/api/inference/{kind}/status")
        if media["loaded"]:
            loaded.append(media["repo_id"])
    return State(version, tuple(loaded))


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
