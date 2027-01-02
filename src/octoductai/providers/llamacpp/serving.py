"""`llama-server`, which the app starts for one job and ends after it.

It listens on this computer alone, on a port that was free, and takes only who has the key of the job. It
is given the file of the model and stays offline, so it can fetch nothing.
"""

import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import replace
from math import isfinite
from threading import Event
from typing import Any

from octoductai.asking import client
from octoductai.asking.http import ask
from octoductai.contract.answers import Made
from octoductai.contract.endpoint import HERE, Endpoint, libraries_name, program_name
from octoductai.contract.errors import EngineError, StoppedError
from octoductai.programs import KEPT, beside, end, run, surroundings
from octoductai.providers.llamacpp.rankers import Ranker
from octoductai.texts import text

PATH = "/v1/rerank"
STEP_SECONDS = 0.1
# A look at the version or the cards takes a second.
LOOK_SECONDS = 30
# The most tokens of a question with one text, and what a model may put around them.
LONGEST = 8192
AROUND = 512
# A card in the list of `--list-devices`, with its memory: `CUDA0: NVIDIA … (12287 MiB, 11255 MiB free)`.
CARD = re.compile(rb"^\s+\S+: .*\([1-9]\d* MiB,", re.MULTILINE)


def program_of(endpoint: Endpoint) -> tuple[str, dict[str, str]]:
    """The program of the settings, and what it finds around itself: the libraries of the cards first."""
    program = endpoint.program
    found = program and shutil.which(os.path.expanduser(program.name))  # noqa: PTH111 - it may be a bare name
    if not program or not found:
        raise EngineError(text("llamacpp.missing", setting=program_name(endpoint.provider)))
    env = surroundings(KEPT)
    if program.libraries:
        places = "PATH" if sys.platform == "win32" else "LD_LIBRARY_PATH"
        folder = os.path.expanduser(program.libraries)  # noqa: PTH111 - as above
        env[places] = os.pathsep.join(filter(None, [folder, env.get(places)]))
    return found, env


def told_by_program(endpoint: Endpoint, question: str, stop: Event | None = None) -> bytes:
    """What the program answers to an option that only asks."""
    program, env = program_of(endpoint)
    try:
        return run([program, question], env=env, errors=subprocess.STDOUT, seconds=LOOK_SECONDS, stop=stop)[1]
    except (OSError, subprocess.TimeoutExpired):
        raise EngineError(text("llamacpp.broken", setting=program_name(endpoint.provider))) from None


def check_card(endpoint: Endpoint, stop: Event) -> None:
    """Refuse a program that would run on the processor alone, which it does without a word."""
    if not CARD.search(told_by_program(endpoint, "--list-devices", stop)):
        libraries, program = libraries_name(endpoint.provider), program_name(endpoint.provider)
        raise EngineError(text("llamacpp.no_card", libraries=libraries, program=program))


def free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        port: int = one.getsockname()[1]
        return port


def scores_of(told: dict[str, Any], count: int) -> list[float]:
    """The score of each text, in the order they were given."""
    found = {int(one["index"]): float(one["relevance_score"]) for one in told["results"]}
    if found.keys() != set(range(count)) or not all(map(isfinite, found.values())):
        raise ValueError
    return [found[place] for place in range(count)]


class Ranking:
    """One job: its program is started, asked once and ended."""

    def __init__(self, name: str, ranker: Ranker, question: str, texts: Sequence[str]) -> None:
        self.name = name
        self.ranker = ranker
        self.question = question
        self.texts = texts
        self.made: Made | None = None
        self.process: subprocess.Popen[bytes] | None = None
        self.begun, self.hang_up, self.over = Event(), Event(), Event()

    def start(self, endpoint: Endpoint) -> None:
        self.begun.set()
        try:
            self.serve(endpoint)
        finally:
            self.over.set()

    def serve(self, endpoint: Endpoint) -> None:
        program, env = program_of(endpoint)
        here = replace(endpoint, address=f"{HERE}:{free_port()}", key=secrets.token_urlsafe())
        try:
            with beside([program, *self.options(here)], {**env, "LLAMA_API_KEY": here.key}) as process:
                self.process = process
                self.wait(here, process)
                body = {"query": self.question, "documents": [*self.texts]}
                told = client.post(here, PATH, self.hang_up, body)
        except OSError:
            raise EngineError(text("llamacpp.broken", setting=program_name(endpoint.provider))) from None
        scores = scores_of(told, len(self.texts))
        self.made = Made(numbers=[[score] for score in scores])

    def options(self, here: Endpoint) -> list[str]:
        # A question with its text is read in one go, so all three are as long as the longest can be: a token
        # is never less than a byte. A greater length would take gigabytes of the cards for nothing.
        given = max(len(f"{self.question}{one}".encode()) for one in self.texts) + AROUND
        length = str(min(self.ranker.length, LONGEST, given))
        sizes = ["--ctx-size", length, "--batch-size", length, "--ubatch-size", length, "--parallel", "1"]
        place = ["--host", here.host, "--port", here.address.rpartition(":")[2]]
        # All of the model goes on the cards, or it does not load.
        model = ["--model", str(self.ranker.path), "--gpu-layers", "999"]
        return [*model, "--reranking", "--offline", *place, *sizes]

    def wait(self, here: Endpoint, process: subprocess.Popen[bytes]) -> None:
        """Wait until the model is loaded."""
        while True:
            if self.hang_up.is_set():
                raise StoppedError
            try:
                ask(here, "/health")
                ready = True
            except EngineError:
                ready = False
            if process.poll() is not None:
                raise EngineError(text("llamacpp.not_loaded", model=self.name))
            if ready:
                return
            time.sleep(STEP_SECONDS)

    def cancel(self, _: Endpoint) -> None:
        """End the program, and wait until it has ended: only then are the cards free for the next job."""
        self.hang_up.set()
        if self.process:
            end(self.process)
        if self.begun.is_set():
            self.over.wait()
