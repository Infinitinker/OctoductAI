"""The services the app can ask, each in a module of its own, and one question to many of them at once."""

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor

from switcherooai.providers import comfyui, ollama, openrouter, unsloth
from switcherooai.providers.engine import EngineError, Model, State
from switcherooai.settings import Endpoint, addresses_name
from switcherooai.texts import text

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


def ask_each[T](endpoints: Sequence[Endpoint], question: Question[T]) -> list[T | EngineError]:
    """Every endpoint's answer, in their order, all asked at the same time."""
    if not endpoints:
        return []
    with ThreadPoolExecutor(len(endpoints)) as pool:
        return list(pool.map(lambda endpoint: answer(endpoint, question), endpoints))
