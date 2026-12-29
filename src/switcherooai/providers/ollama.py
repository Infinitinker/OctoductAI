"""Ollama: the app on a computer, and its cloud at ollama.com."""

from typing import Any

from switcherooai.providers.engine import Model, State, ask
from switcherooai.settings import Endpoint

CLOUD = "ollama.com"
STATUS_SECONDS = 5
MODELS_SECONDS = 30


def status(endpoint: Endpoint) -> State:
    version = ask(endpoint, "/api/version", STATUS_SECONDS)["version"]
    if endpoint.host == CLOUD:
        # It gives 0.0.0 as its version, and there is no app whose memory it could tell of.
        return State()
    loaded = ask(endpoint, "/api/ps", STATUS_SECONDS)["models"]
    return State(version, tuple(model["name"] for model in loaded))


def abilities(model: dict[str, Any]) -> tuple[str, ...]:
    """What the model can do here; none for one that only makes embeddings."""
    said = model["capabilities"]
    services = [name for name, word in (("text", "completion"), ("decisions", "decision")) if word in said]
    return (*services, "images") if services and "vision" in said else tuple(services)


def models(endpoint: Endpoint) -> list[Model]:
    """The models on the disk, without the ones that the app would pass on to the cloud."""
    listed = ask(endpoint, "/api/tags", MODELS_SECONDS)["models"]
    return [
        Model(model["name"], can)
        for model in listed
        if not (model.get("remote_model") or model.get("remote_host")) and (can := abilities(model))
    ]
