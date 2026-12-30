"""The services the app can ask, each in a module of its own, and the ways to wait for their answers."""

import math
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from threading import Thread

from switcherooai.providers import comfyui, ollama, openrouter, unsloth
from switcherooai.providers.engine import Cards, EngineError, Model, State, unknown_answer
from switcherooai.settings import Endpoint
from switcherooai.texts import text

# Windows lets no Ctrl+C into a wait, so a long one is made of short ones.
WAIT_STEP_SECONDS = 0.2

# What to ask, by provider.
type Asks[T] = Mapping[str, Callable[[Endpoint], T]]

STATUS: Asks[State] = {
    "ollama": ollama.status,
    "unsloth": unsloth.status,
    "comfyui": comfyui.status,
    "openrouter": openrouter.status,
}
MODELS: Asks[list[Model]] = {
    "ollama": ollama.models,
    "unsloth": unsloth.models,
    "openrouter": openrouter.models,
}
# The engines that use the graphics cards.
CARDS: Asks[Cards] = {"ollama": ollama.cards, "unsloth": unsloth.cards, "comfyui": comfyui.cards}
UNLOAD: Asks[None] = {"ollama": ollama.unload, "unsloth": unsloth.unload, "comfyui": comfyui.unload}


def answer[T](endpoint: Endpoint, question: Asks[T]) -> T | EngineError:
    """The endpoint's answer, or what went wrong, so that one engine never stops the others."""
    try:
        return question[endpoint.provider](endpoint)
    except EngineError as error:
        return error
    except (ArithmeticError, AttributeError, LookupError, TypeError, ValueError):
        # JSON of another shape than this provider's: most often another program at the address.
        return unknown_answer(endpoint)


def ask_each[T](endpoints: Sequence[Endpoint], question: Asks[T], seconds: float) -> list[T | EngineError]:
    """Every endpoint's answer, in their order, all asked at the same time; one that takes longer has none.

    The threads are daemons, so neither a slow engine nor Ctrl+C has to wait for them.
    """
    answers: dict[Endpoint, T | EngineError] = {}

    def keep(endpoint: Endpoint) -> None:
        answers[endpoint] = answer(endpoint, question)

    threads = [Thread(target=keep, args=(endpoint,), daemon=True) for endpoint in endpoints]
    for thread in threads:
        thread.start()
    end = time.monotonic() + seconds
    for thread in threads:
        while thread.is_alive() and (left := end - time.monotonic()) > 0:
            thread.join(min(left, WAIT_STEP_SECONDS))
    late = EngineError(text("engine.timed_out", seconds=seconds))
    return [answers.get(endpoint, late) for endpoint in endpoints]


def ask_one[T](endpoint: Endpoint, question: Callable[[Endpoint], T], seconds: float = math.inf) -> T:
    """The endpoint's answer, or its error raised; Ctrl+C ends the wait at once."""
    [told] = ask_each([endpoint], {endpoint.provider: question}, seconds)
    if isinstance(told, EngineError):
        raise told
    return told


def as_it_comes[T](endpoint: Endpoint, source: Iterator[T]) -> Iterator[T]:
    """The endpoint's answer in pieces; Ctrl+C ends the wait for the next one at once."""
    while (piece := ask_one(endpoint, lambda _: next(source, None))) is not None:
        yield piece
