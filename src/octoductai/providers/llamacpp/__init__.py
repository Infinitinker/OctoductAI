"""llama.cpp: models in GGUF files on the disk, run by its `llama-server`, which the app starts itself."""

import json
import re
import secrets
from collections.abc import Collection, Generator, Sequence
from dataclasses import replace
from math import isfinite
from threading import Event
from typing import Any

from octoductai.asking import client, sound
from octoductai.asking.embeddings import embeddings
from octoductai.contract.answers import End, Made, Model, State
from octoductai.contract.decisions import Question, Verdict, as_sent
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.model_settings import SEED, Form, Setting, taken
from octoductai.contract.prompts import FORMS, PICTURE, SOUND, WorkPrompt
from octoductai.contract.provider import (
    DECISION,
    EMBEDDING,
    RANKING,
    SPEECH,
    TEXT,
    TRANSCRIPT,
    Load,
    Messages,
    OnCards,
    Options,
    Provider,
    Work,
    nothing,
)
from octoductai.providers.llamacpp.files import OnDisk, models_on_disk, reads_videos
from octoductai.providers.llamacpp.serving import Order, look, program_of, room_for, served, told_by_program
from octoductai.texts import text

VERSION = re.compile(r"version: (\S+)")
RANKING_PATH = "/v1/rerank"
# What a transcript takes: the language that is spoken, and what to do in place of only writing it down.
OF_TRANSCRIPT = (Setting("language", Form.TEXT), Setting("prompt", Form.TEXT))
# The forms that it reads by itself. For a picture in WebP it needs the programs that read videos.
SOUNDS, PICTURES = ("wav", "mp3", "flac"), ("png", "jpeg")
# The most pieces of sound that a speech is made of: some of its own, and more than any voice needs for a
# byte of the text. Without a number the program stops after 40 seconds and does not say so.
PIECES, PIECES_A_BYTE = 512, 8
# A seed by chance is below this, which every model takes.
SEEDS = 2**31


def status(endpoint: Endpoint) -> State:
    """Between two jobs nothing runs, so there is only the version to tell."""
    found = VERSION.search(told_by_program(endpoint, "--version").decode(errors="replace"))
    return State(found[1] if found else None, ())


def models(endpoint: Endpoint) -> list[Model]:
    program_of(endpoint)
    return [Model(name, model.can) for name, model in models_on_disk(endpoint).items()]


def find(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    """Only the files of this name, and those beside them, are opened."""
    model = models_on_disk(endpoint, name).get(name)
    return Model(name, model.can) if model and kind in model.can else None


def model_of(endpoint: Endpoint, name: str) -> OnDisk:
    model = models_on_disk(endpoint, name).get(name)
    if not model:
        raise EngineError(text("llamacpp.gone", model=name))
    return model


def load(endpoint: Endpoint, name: str, _kind: str) -> Load:
    return room_for(endpoint, model_of(endpoint, name))


def forms(kind: str) -> Collection[str]:
    if kind == SOUND:
        return SOUNDS
    return PICTURES if kind == PICTURE and not reads_videos() else FORMS[kind]


def settings(endpoint: Endpoint, name: str, kind: str, stop: Event) -> list[Setting]:
    if kind == SPEECH:
        return [*model_of(endpoint, name).speaks]
    return [*OF_TRANSCRIPT] if kind == TRANSCRIPT else client.settings(endpoint, name, kind, stop)


def only_one(_asked: str, _told: str) -> bool:
    """The program has one model, which it calls by another name."""
    return True


def answer(
    endpoint: Endpoint, name: str, messages: Messages, options: Options, stop: Event
) -> Generator[str | End]:
    """The answer in pieces. The program ends with it, and when nobody takes the next piece."""
    with served(endpoint, Order(name, model_of(endpoint, name), TEXT), stop) as here:
        yield from client.answer(here, name, messages, options, stop, same=only_one)


def decide(
    endpoint: Endpoint, name: str, about: str, questions: Sequence[Question], stop: Event
) -> list[Verdict]:
    given = len(json.dumps([about, *map(as_sent, questions)], ensure_ascii=False).encode())
    with served(endpoint, Order(name, model_of(endpoint, name), DECISION, given), stop) as here:
        return client.decide(here, name, about, questions, stop, same=only_one)


def scores_of(told: dict[str, Any], count: int) -> list[float]:
    """The score of each text, in the order they were given."""
    found = {int(one["index"]): float(one["relevance_score"]) for one in told["results"]}
    if found.keys() != set(range(count)) or not all(map(isfinite, found.values())):
        raise ValueError
    return [found[place] for place in range(count)]


def ranking(prompt: WorkPrompt) -> Work:
    def rank(endpoint: Endpoint, stop: Event) -> Made:
        body = {"query": prompt.text, "documents": [*prompt.more]}
        scores = scores_of(client.post(endpoint, RANKING_PATH, stop, body), len(prompt.more))
        return Made(numbers=[[score] for score in scores])

    return client.one_request(rank)


def work_of(name: str, prompt: WorkPrompt, values: Options) -> Work:
    """The job as the program takes it once it runs."""
    if prompt.kind == RANKING:
        return ranking(prompt)
    if prompt.kind == EMBEDDING:
        return embeddings(name, prompt, {}, same=only_one)
    if prompt.kind == TRANSCRIPT:
        return sound.transcript(name, prompt, values)
    most = PIECES + PIECES_A_BYTE * len(prompt.text.encode())
    # The seed is chosen here, so that it can be told.
    return sound.speech(name, prompt, {"n_predict": most, SEED: secrets.randbelow(SEEDS), **values})


def make(endpoint: Endpoint, name: str, prompt: WorkPrompt, stop: Event) -> Work:
    """The job with the program around it, which is started for it and ends with it."""
    model = model_of(endpoint, name)
    work = work_of(name, prompt, taken(settings(endpoint, name, prompt.kind, stop), prompt.settings))
    # A ranking reads the question together with each text, and an embedding each text alone.
    given = [f"{prompt.text}{one}" for one in prompt.more] if prompt.kind == RANKING else prompt.texts
    longest = max((len(one.encode()) for one in given), default=0)
    order = Order(name, model, prompt.kind, longest)
    hang_up = Event()

    def start(endpoint: Endpoint) -> None:
        with served(endpoint, order, hang_up) as here:
            work.start(here)

    return replace(work, start=start, cancel=lambda _: hang_up.set())


PROVIDER = Provider(
    "llamacpp",
    status,
    models,
    find,
    answer=answer,
    decide=decide,
    make=make,
    settings=settings,
    forms=forms,
    cards=OnCards(look, nothing, load),
    started=True,
)
