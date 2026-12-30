"""Ollama: the app on a computer, and its cloud at ollama.com."""

from functools import partial
from typing import Any

from switcherooai.asking import client
from switcherooai.asking.http import ask, order
from switcherooai.contract.answers import FREE, Cards, Model, State
from switcherooai.contract.endpoint import Endpoint
from switcherooai.contract.provider import OnCards, Provider

CLOUD = "ollama.com"


def loaded(endpoint: Endpoint) -> tuple[str, ...]:
    return tuple(model["name"] for model in ask(endpoint, "/api/ps")["models"])


def status(endpoint: Endpoint) -> State:
    version = ask(endpoint, "/api/version")["version"]
    # The cloud gives 0.0.0 as its version, and there is no app whose memory it could tell of.
    return State() if endpoint.host == CLOUD else State(version, loaded(endpoint))


def abilities(model: dict[str, Any]) -> tuple[str, ...]:
    """What the model can do here; none for one that only makes embeddings."""
    said = model["capabilities"]
    services = [name for name, word in (("text", "completion"), ("decisions", "decision")) if word in said]
    return (*services, "images") if services and "vision" in said else tuple(services)


def models(endpoint: Endpoint) -> list[Model]:
    """The models on the disk, without the ones that the app would pass on to the cloud.

    The cloud does not say what its own cost.
    """
    listed = ask(endpoint, "/api/tags")["models"]
    price = None if endpoint.host == CLOUD else FREE
    return [
        Model(model["name"], can, price)
        for model in listed
        if not (model.get("remote_model") or model.get("remote_host")) and (can := abilities(model))
    ]


def cards(endpoint: Endpoint) -> Cards:
    """What it holds; it does not tell whether it works, but lets a model finish before it unloads it."""
    return Cards(working=False, held=loaded(endpoint))


def unload(endpoint: Endpoint) -> None:
    for name in loaded(endpoint):
        order(endpoint, "/api/generate", {"model": name, "keep_alive": 0})


def same_model(asked: str, told: str) -> bool:
    """Ollama may leave out the tag `:latest`, and no other."""
    return asked.removesuffix(":latest") == told.removesuffix(":latest")


def find(endpoint: Endpoint, name: str, service: str) -> Model | None:
    """Ollama lists every model with its tag."""
    names = {name, f"{name}:latest"}
    return next((one for one in models(endpoint) if one.name in names and service in one.can), None)


PROVIDER = Provider(
    "ollama",
    status,
    models,
    find,
    chat=partial(client.chat, same=same_model),
    decide=partial(client.decide, same=same_model),
    cards=OnCards(cards, unload),
    same_model=same_model,
)
