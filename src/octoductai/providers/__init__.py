"""The providers: each a module of its own, which the rest of the app reaches through this list alone."""

from octoductai.contract.endpoint import Endpoint
from octoductai.contract.provider import Provider
from octoductai.providers import comfyui, llamacpp, ollama, openrouter, unsloth

# In the order they are shown.
PROVIDERS = {
    provider.name: provider
    for provider in (
        ollama.PROVIDER,
        unsloth.PROVIDER,
        llamacpp.PROVIDER,
        comfyui.PROVIDER,
        openrouter.PROVIDER,
    )
}


def provider_of(endpoint: Endpoint) -> Provider:
    return PROVIDERS[endpoint.provider]
