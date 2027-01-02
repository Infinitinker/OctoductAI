"""llama.cpp: models in GGUF files on the disk, run by its `llama-server`, which the app starts itself."""

import re
from threading import Event

from octoductai.contract.answers import Model, State
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.model_settings import taken
from octoductai.contract.prompts import WorkPrompt
from octoductai.contract.provider import RANKING, Provider, Work
from octoductai.providers.llamacpp.rankers import rankers
from octoductai.providers.llamacpp.serving import Ranking, check_card, program_of, told_by_program
from octoductai.texts import text

VERSION = re.compile(r"version: (\S+)")


def status(endpoint: Endpoint) -> State:
    """Between two jobs nothing runs, so there is only the version to tell."""
    found = VERSION.search(told_by_program(endpoint, "--version").decode(errors="replace"))
    return State(found[1] if found else None, ())


def models(endpoint: Endpoint) -> list[Model]:
    program_of(endpoint)
    return [Model(name, (RANKING,)) for name in rankers(endpoint)]


def find(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    """Only the files of this name are opened."""
    return Model(name, (RANKING,)) if kind == RANKING and rankers(endpoint, name) else None


def make(endpoint: Endpoint, name: str, prompt: WorkPrompt, stop: Event) -> Work:
    taken([], prompt.settings)
    ranker = rankers(endpoint, name).get(name)
    if not ranker:
        raise EngineError(text("llamacpp.gone", model=name))
    check_card(endpoint, stop)
    job = Ranking(name, ranker, prompt.text, prompt.more)
    return Work(job.start, lambda _: job.made, job.cancel)


PROVIDER = Provider("llamacpp", status, models, find, make=make, started=True)
