"""`llama-server`, which the app starts for one job and ends after it.

It listens on this computer alone, on a port that was free, and takes only who has the key of the job. It
is given the files of the model and stays offline, so it can fetch nothing.
"""

import os
import re
import secrets
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from http import HTTPStatus
from threading import Event, Thread

from octoductai.asking.http import ask
from octoductai.contract.answers import Cards
from octoductai.contract.endpoint import HERE, Endpoint, program_name
from octoductai.contract.errors import EngineError, StoppedError
from octoductai.contract.provider import DECISION, EMBEDDING, RANKING, SPEECH, TRANSCRIPT, Load
from octoductai.programs import KEPT, beside, end, run, surroundings
from octoductai.providers.llamacpp.files import OnDisk
from octoductai.texts import text

STEP_SECONDS = 0.1
# A look at the version or the cards takes a second.
LOOK_SECONDS = 30
# The most tokens that a model reads in one go, and what it may put around what it is given.
LONGEST = 8192
AROUND = 512
# The home of the user, where the driver of the cards keeps what it has compiled for them. In an empty one it
# compiled all of that anew for each job, which took longer than the rest of the job.
HOME = {"HOME", "USERPROFILE", "XDG_CACHE_HOME"}
# A card in the list of `--list-devices`, with its memory: `CUDA0: NVIDIA … (12287 MiB, 11255 MiB free)`.
CARD = re.compile(rb"^\s+\S+: .*\([1-9]\d* MiB, (\d+) MiB", re.MULTILINE)
# What the program has to be told of a kind that it does not do by itself.
MODES = {RANKING: "--reranking", EMBEDDING: "--embeddings"}
# The kinds for which a model reads all that it is given in one go.
AT_ONCE = {*MODES, DECISION}
# The build of llama.cpp that has the route of a kind first.
SINCE = {TRANSCRIPT: 8784, DECISION: 11253, SPEECH: 12238}


@dataclass(frozen=True)
class Order:
    """What the program is started for."""

    name: str
    model: OnDisk
    kind: str
    longest: int = 0
    """The bytes of the longest text that has to be read in one go, for a kind in `AT_ONCE`."""


at_work: list[Order] = []
"""The jobs that have a program now."""


def program_of(endpoint: Endpoint) -> tuple[str, dict[str, str]]:
    """The program of the settings, and what it finds around itself."""
    program = endpoint.program
    found = program and shutil.which(os.path.expanduser(program.name))  # noqa: PTH111 - it may be a bare name
    if not program or not found:
        raise EngineError(text("llamacpp.missing", setting=program_name(endpoint.provider)))
    return found, surroundings(KEPT | HOME)


def told_by_program(endpoint: Endpoint, question: str) -> bytes:
    """What the program answers to an option that only asks."""
    program, env = program_of(endpoint)
    try:
        return run([program, question], env=env, errors=subprocess.STDOUT, seconds=LOOK_SECONDS)[1]
    except (OSError, subprocess.TimeoutExpired):
        raise EngineError(text("llamacpp.broken", setting=program_name(endpoint.provider))) from None


def look(_: Endpoint) -> Cards:
    """Nothing is held between two jobs. One that was stopped is at work until its program has ended."""
    return Cards(working=bool(at_work), held=())


def room_for(endpoint: Endpoint, model: OnDisk) -> Load:
    """What the model takes of the computer's own memory; the program loads it with the job.

    A program that finds no card is refused: it would run on the processor alone, without a word.
    """
    cards = CARD.findall(told_by_program(endpoint, "--list-devices"))
    if not cards:
        raise EngineError(text("llamacpp.no_card", setting=program_name(endpoint.provider)))
    return Load(memory=max(0, model.size - sum(map(int, cards)) * 1024**2))


def free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        port: int = one.getsockname()[1]
        return port


def options(order: Order) -> list[str]:
    """How the program is told of the model and of the job.

    What is read in one go needs a length for all of it, and a token is never less than a byte; a greater one
    would take gigabytes of the cards for nothing. For the other kinds the program finds by itself a length
    for which the cards have room.
    """
    model, kind = order.model, order.kind
    told = ["--model", str(model.path), "--offline", "--parallel", "1"]
    if model.projector:
        told += ["--mmproj", str(model.projector)]
    if kind in MODES:
        told.append(MODES[kind])
    if kind in AT_ONCE:
        length = str(min(model.length, LONGEST, order.longest + AROUND))
        # All of the model goes on the cards, or it does not load.
        sizes = ("--ctx-size", "--batch-size", "--ubatch-size")
        told += ["--gpu-layers", "999", *(one for size in sizes for one in (size, length))]
    return told


def wait(here: Endpoint, name: str, process: subprocess.Popen[bytes], stop: Event) -> None:
    """Wait until the model is loaded."""
    while True:
        if stop.is_set():
            raise StoppedError
        try:
            ask(here, "/health")
            ready = True
        except EngineError:
            ready = False
        if process.poll() is not None:
            raise EngineError(text("llamacpp.not_loaded", model=name))
        if ready:
            return
        time.sleep(STEP_SECONDS)


@contextmanager
def ended_on(stop: Event, process: subprocess.Popen[bytes]) -> Iterator[None]:
    """End the program on the sign to stop while the block runs.

    One that is hard at work does not notice that the one who asked has hung up, and the request then waits.
    """
    over = Event()

    def watch() -> None:
        while not over.wait(STEP_SECONDS):
            if stop.is_set():
                end(process)
                return

    Thread(target=watch, daemon=True).start()
    try:
        yield
    finally:
        over.set()


@contextmanager
def served(endpoint: Endpoint, order: Order, stop: Event) -> Iterator[Endpoint]:
    """The program with the model loaded, at an address of its own, for as long as the block takes.

    Whatever ends the block, the program is ended with it.
    """
    program, env = program_of(endpoint)
    here = replace(endpoint, address=f"{HERE}:{free_port()}", key=secrets.token_urlsafe())
    place = ["--host", here.host, "--port", here.address.rpartition(":")[2]]
    command: Sequence[str] = [program, *options(order), *place]
    at_work.append(order)
    try:
        with beside(command, {**env, "LLAMA_API_KEY": here.key}) as process, ended_on(stop, process):
            wait(here, order.name, process, stop)
            yield here
    except OSError:
        raise EngineError(text("llamacpp.broken", setting=program_name(endpoint.provider))) from None
    except EngineError as error:
        if error.code == HTTPStatus.NOT_FOUND and order.kind in SINCE:
            setting = program_name(endpoint.provider)
            raise EngineError(text("llamacpp.too_old", build=SINCE[order.kind], setting=setting)) from None
        raise
    finally:
        at_work.remove(order)
