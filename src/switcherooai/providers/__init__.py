"""The services the app can ask, each in a module of its own, and one question to many of them at once."""

import time
from collections.abc import Callable, Mapping, Sequence
from threading import Thread

from switcherooai.providers import comfyui, ollama, openrouter, unsloth
from switcherooai.providers.engine import EngineError, Model, State
from switcherooai.settings import Endpoint, addresses_name
from switcherooai.texts import text

# Windows lets no Ctrl+C into a wait, so a long one is made of short ones.
WAIT_STEP_SECONDS = 0.2

type Question[T] = Mapping[str, Callable[[Endpoint], T]]

STATUS: Question[State] = {
    "ollama": ollama.status,
    "unsloth": unsloth.status,
    "comfyui": comfyui.status,
    "openrouter": openrouter.status,
}
MODELS: Question[list[Model]] = {
    "ollama": ollama.models,
    "unsloth": unsloth.models,
    "openrouter": openrouter.models,
}


def answer[T](endpoint: Endpoint, question: Question[T]) -> T | EngineError:
    """The endpoint's answer, or what went wrong, so that one engine never stops the others."""
    try:
        return question[endpoint.provider](endpoint)
    except EngineError as error:
        return error
    except (AttributeError, LookupError, TypeError):
        # JSON of another shape than this provider's: most often another program at the address.
        return EngineError(text("engine.unknown_answer", addresses=addresses_name(endpoint.provider)))


def ask_each[T](
    endpoints: Sequence[Endpoint], question: Question[T], seconds: float
) -> list[T | EngineError]:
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
