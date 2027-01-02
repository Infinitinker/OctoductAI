"""OpenRouter: models of many companies for every kind of result, in the cloud."""

from collections.abc import Generator, Sequence
from dataclasses import replace
from threading import Event
from typing import Any

from octoductai.asking import client
from octoductai.asking.embeddings import embeddings
from octoductai.asking.http import ask
from octoductai.asking.ranking import ranking
from octoductai.contract.answers import End, Model, State
from octoductai.contract.decisions import Decisions, Question
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.model_settings import Setting, taken
from octoductai.contract.prompts import PDF, PICTURE, SOUND, VIDEO, WorkPrompt
from octoductai.contract.provider import (
    AUDIO,
    DECISION,
    EMBEDDING,
    IMAGE,
    RANKING,
    READS,
    SHAPE,
    SPEECH,
    TEXT,
    TRANSCRIPT,
    Messages,
    Options,
    Provider,
    Work,
)
from octoductai.providers.openrouter import images, shapes, sound, videos
from octoductai.providers.openrouter.listed import BATCH, all_that_give, entries
from octoductai.providers.openrouter.prices import limits, price
from octoductai.texts import text

# What the list calls the kinds of file that a model reads.
READ_AS = {"image": PICTURE, "video": VIDEO, "audio": SOUND}
# What the list calls a PDF, for a model that reads one by itself.
OWN_PDF = "file"
# The tokens that a host may put around a question and a text when it ranks them.
AROUND = 200


def status(endpoint: Endpoint) -> State:
    """An answer about the key says that the service runs and takes the key; it has nothing else to tell."""
    ask(endpoint, "/v1/key")
    return State()


def abilities(reads: list[str]) -> tuple[str, ...]:
    """What a text model can do. The service makes a text of a PDF for one that does not read it."""
    return (TEXT, *(READS[kind] for name, kind in READ_AS.items() if name in reads), READS[PDF])


def text_model(model: dict[str, Any]) -> Model:
    """One that gives images too is asked for these by another route, which takes no router and no batch."""
    kinds, told = model["architecture"], price(model.get("pricing"))
    paints = "image" in kinds["output_modalities"] and told and not model["id"].endswith(BATCH)
    can = abilities(kinds["input_modalities"])
    return Model(model["id"], (*can, IMAGE) if paints else can, told)


def text_models(endpoint: Endpoint) -> list[Model]:
    """Those that make songs answer with text too, and are no text models."""
    listed = ask(endpoint, "/v1/models")["data"]
    songs = {model.name for model in sound.song_models(listed)}
    return [
        text_model(model)
        for model in listed
        if "text" in model["architecture"]["output_modalities"] and model["id"] not in songs
    ]


def in_own_list(endpoint: Endpoint, path: str, kind: str) -> list[Model]:
    return [Model(model["id"], (kind,), price(model.get("pricing"))) for model in entries(endpoint, path)]


def embedding_models(endpoint: Endpoint) -> list[Model]:
    return in_own_list(endpoint, "/v1/embeddings/models", EMBEDDING)


def ranking_models(endpoint: Endpoint) -> list[Model]:
    """Of one that is paid by the search nobody tells how it counts them, so its price is not known."""
    listed = in_own_list(endpoint, "/v1/rerank/models", RANKING)
    return [replace(one, price=None) if one.price and one.price.request else one for one in listed]


def decision_models(endpoint: Endpoint) -> list[Model]:
    listed = all_that_give(endpoint, "decisions")
    return [Model(model["id"], (DECISION,), price(model.get("pricing"))) for model in listed]


def speech_models(endpoint: Endpoint) -> list[Model]:
    return sound.speech_models(all_that_give(endpoint, "speech"))


def transcript_models(endpoint: Endpoint) -> list[Model]:
    return sound.transcript_models(all_that_give(endpoint, "transcription"))


def audio_models(endpoint: Endpoint) -> list[Model]:
    """Two lists have them: that of speech, and that of the chats."""
    songs = sound.song_models(all_that_give(endpoint, "audio"))
    return [*songs, *(model for model in speech_models(endpoint) if AUDIO in model.can)]


# The list of each kind. A list of more than one kind is asked for twice, and each time in part used.
LISTS = {
    TEXT: text_models,
    DECISION: decision_models,
    IMAGE: images.models,
    AUDIO: audio_models,
    SPEECH: speech_models,
    VIDEO: videos.models,
    SHAPE: shapes.models,
    TRANSCRIPT: transcript_models,
    EMBEDDING: embedding_models,
    RANKING: ranking_models,
}


def models(endpoint: Endpoint) -> list[Model]:
    """Each once, with all that it gives: some are in the lists of two kinds."""
    found: dict[str, Model] = {}
    for kind, listed in LISTS.items():
        for model in listed(endpoint):
            if kind in model.can:
                before = found.setdefault(model.name, model)
                found[model.name] = replace(before, can=tuple(dict.fromkeys((*before.can, *model.can))))
    return [*found.values()]


def find(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    """Only the list of the kind is asked for."""
    listed = LISTS.get(kind)
    found = listed(endpoint) if listed else []
    return next((model for model in found if model.name == name and kind in model.can), None)


def settings(endpoint: Endpoint, name: str, kind: str, _stop: Event) -> list[Setting]:
    """What the model takes, as its entry in the list says."""
    if kind == TEXT:
        listed = ask(endpoint, "/v1/models")["data"]
        entry = {
            one for model in listed if model["id"] == name for one in model.get("supported_parameters") or ()
        }
        return [setting for setting in client.SETTINGS if setting.name in entry]
    if kind in {AUDIO, SPEECH, TRANSCRIPT}:
        return sound.settings(endpoint, name, kind)
    asked = {IMAGE: images.settings, VIDEO: videos.settings, SHAPE: shapes.settings}
    return asked[kind](endpoint, name) if kind in asked else []


def has_pdf(messages: Messages) -> bool:
    parts = [part for message in messages if isinstance(part := message["content"], list)]
    return any(one["type"] == "file" for part in parts for one in part)


def answer(
    endpoint: Endpoint, model: str, messages: Messages, options: Options, stop: Event
) -> Generator[str | End]:
    """The answer. What reads a PDF is named: unnamed, it would be a reader with a price of its own."""
    if has_pdf(messages):
        listed = ask(endpoint, "/v1/models")["data"]
        own = any(one["id"] == model and OWN_PDF in one["architecture"]["input_modalities"] for one in listed)
        reader = {"id": "file-parser", "pdf": {"engine": "native" if own else "cloudflare-ai"}}
        options = {**options, "plugins": [reader]}
    yield from client.answer(endpoint, model, messages, options, stop)


def held(endpoint: Endpoint, name: str, kind: str) -> tuple[Model, Options]:
    """The model, and what holds a request to the price that the list has now."""
    model = find(endpoint, name, kind)
    if not model:
        raise EngineError(text("job.no_host"))
    return model, limits(model.price) if model.price else {}


def decide(
    endpoint: Endpoint, name: str, about: str, questions: Sequence[Question], stop: Event
) -> Decisions:
    _, others = held(endpoint, name, DECISION)
    return client.decide(endpoint, name, about, questions, stop, others=others)


def rank(endpoint: Endpoint, name: str, prompt: WorkPrompt) -> Work:
    """Each text is read together with the question."""
    taken([], prompt.settings)
    model, others = held(endpoint, name, RANKING)
    work = ranking(prompt, {"model": name, **others})
    pairs = sum(len(f"{prompt.text}{one}".encode()) + AROUND for one in prompt.more)
    return replace(work, most=model.price.prompt * pairs if model.price else None)


def make(endpoint: Endpoint, name: str, prompt: WorkPrompt, _stop: Event) -> Work:
    if prompt.kind == EMBEDDING:
        _, others = held(endpoint, name, EMBEDDING)
        return embeddings(name, prompt, others)
    kinds = {
        RANKING: rank,
        SPEECH: sound.speech,
        AUDIO: sound.audio,
        TRANSCRIPT: sound.transcript,
        IMAGE: images.image,
        VIDEO: videos.video,
        SHAPE: shapes.shape,
    }
    return kinds[prompt.kind](endpoint, name, prompt)


PROVIDER = Provider(
    "openrouter",
    status,
    models,
    find,
    answer,
    decide=decide,
    make=make,
    settings=settings,
    limits=limits,
)
