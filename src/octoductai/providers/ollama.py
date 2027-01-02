"""Ollama: the app on a computer, which can pass work on to its cloud, and that cloud at ollama.com itself."""

from collections.abc import Collection, Generator, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from threading import Event
from typing import Any
from urllib.parse import urlsplit

from octoductai.asking import client
from octoductai.asking.embeddings import embeddings
from octoductai.asking.http import ask, order
from octoductai.contract.answers import FREE, Cards, End, Model, State
from octoductai.contract.decisions import Question, Verdict
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.prompts import FORMS, PICTURE, SOUND, WorkPrompt
from octoductai.contract.provider import (
    DECISION,
    EMBEDDING,
    READS,
    TEXT,
    Messages,
    OnCards,
    Options,
    Provider,
    Work,
)
from octoductai.texts import text

CLOUD = "ollama.com"
KINDS = {TEXT: "completion", DECISION: "decision", EMBEDDING: "embedding"}
# What Ollama calls a model that reads these files.
READ_BY = {PICTURE: "vision", SOUND: "audio"}
# The form of a sound that its documentation names; of a picture it takes every one.
SOUNDS = ("wav",)


def loaded(endpoint: Endpoint) -> tuple[str, ...]:
    return tuple(model["name"] for model in ask(endpoint, "/api/ps")["models"])


def status(endpoint: Endpoint) -> State:
    version = ask(endpoint, "/api/version")["version"]
    # The cloud gives 0.0.0 as its version, and there is no app whose memory it could tell of.
    return State() if endpoint.host == CLOUD else State(version, loaded(endpoint))


def abilities(model: dict[str, Any]) -> tuple[str, ...]:
    """What the model can do here. For an embedding it gets no file."""
    said = model.get("capabilities") or ()
    kinds = [kind for kind, word in KINDS.items() if word in said]
    reads = [READS[file] for file, word in READ_BY.items() if word in said and kinds != [EMBEDDING]]
    return (*kinds, *reads)


def forms(kind: str) -> Collection[str]:
    return SOUNDS if kind == SOUND else FORMS[kind]


def passed_to(model: dict[str, Any]) -> str:
    """The host to which the app passes the work of the model on, nothing for one that it runs itself.

    The app goes by the name first: with the tag `cloud`, or one that ends so, the work goes to its cloud.
    """
    tag = model["name"].rpartition(":")[2].lower()
    if tag == "cloud" or tag.endswith("-cloud"):
        return CLOUD
    if host := model.get("remote_host"):
        return urlsplit(host).hostname or str(host)
    return CLOUD if model.get("remote_model") else ""


def models(endpoint: Endpoint) -> list[Model]:
    """The models on the disk, and those of the cloud that the app knows; the cloud tells no price."""
    found = []
    for model in ask(endpoint, "/api/tags")["models"]:
        if can := abilities(model):
            elsewhere = "" if endpoint.host == CLOUD else passed_to(model)
            price = None if elsewhere or endpoint.host == CLOUD else FREE
            found.append(Model(model["name"], can, price, elsewhere))
    return found


def cards(endpoint: Endpoint) -> Cards:
    """What it holds; it does not tell whether it works, but lets a model finish before it unloads it."""
    return Cards(working=False, held=loaded(endpoint))


def unload(endpoint: Endpoint) -> None:
    for name in loaded(endpoint):
        order(endpoint, "/api/generate", {"model": name, "keep_alive": 0})


def same_model(asked: str, told: str) -> bool:
    """Ollama may leave out the tag `:latest`, and no other."""
    return asked.removesuffix(":latest") == told.removesuffix(":latest")


def find(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    """Ollama lists every model with its tag."""
    names = {name, f"{name}:latest"}
    return next((one for one in models(endpoint) if one.name in names and kind in one.can), None)


@contextmanager
def passing_on(endpoint: Endpoint) -> Iterator[None]:
    """Say what an error means when it is the cloud's, or the app's own on the way there."""
    try:
        yield
    except EngineError as error:
        match error.code if endpoint.elsewhere else None:
            case 401:
                said = text("ollama.signed_out")
            case 403:
                said = text("ollama.cloud_refused")
            case 429:
                said = text("ollama.cloud_limit")
            case _:
                raise
        raise EngineError(said) from None


def answer(
    endpoint: Endpoint, model: str, messages: Messages, options: Options, stop: Event
) -> Generator[str | End]:
    with passing_on(endpoint):
        yield from client.answer(endpoint, model, messages, options, stop, same=same_model)


def decide(
    endpoint: Endpoint, model: str, about: str, questions: Sequence[Question], stop: Event
) -> list[Verdict]:
    with passing_on(endpoint):
        return client.decide(endpoint, model, about, questions, stop, same=same_model)


def make(_: Endpoint, model: str, prompt: WorkPrompt, _stop: Event) -> Work:
    """By Ollama's own route, which refuses a text that is too long where the other one cuts it."""
    whole: Options = {"truncate": False}
    work = embeddings(
        model, prompt, whole, path="/api/embed", found=lambda told: told["embeddings"], same=same_model
    )

    def start(endpoint: Endpoint) -> None:
        with passing_on(endpoint):
            work.start(endpoint)

    return replace(work, start=start)


PROVIDER = Provider(
    "ollama",
    status,
    models,
    find,
    answer=answer,
    decide=decide,
    make=make,
    settings=client.settings,
    forms=forms,
    cards=OnCards(cards, unload),
    holds=same_model,
)
