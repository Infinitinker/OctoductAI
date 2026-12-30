"""The services the app can ask, each in a module of its own, and which answers which question."""

from switcherooai.asking.waiting import Asks
from switcherooai.contract.answers import Cards, Model, State
from switcherooai.providers import comfyui, ollama, openrouter, unsloth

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
