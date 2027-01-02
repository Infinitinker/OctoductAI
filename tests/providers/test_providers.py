"""providers: what each engine's answers become, and what is said when one gives none."""

from octoductai.engines import with_models
from octoductai.providers import PROVIDERS


def test_the_providers_in_the_order_they_are_shown() -> None:
    assert list(PROVIDERS) == ["ollama", "unsloth", "llamacpp", "comfyui", "openrouter"]
    assert list(with_models()) == ["ollama", "unsloth", "llamacpp", "comfyui", "openrouter"]
