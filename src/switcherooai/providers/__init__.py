"""The providers: each a module of its own, which the rest of the app reaches through this list alone."""

from switcherooai.contract.endpoint import Endpoint
from switcherooai.contract.provider import Provider
from switcherooai.providers import comfyui, ollama, openrouter, unsloth

# In the order they are shown.
PROVIDERS = {
    provider.name: provider
    for provider in (ollama.PROVIDER, unsloth.PROVIDER, comfyui.PROVIDER, openrouter.PROVIDER)
}


def provider_of(endpoint: Endpoint) -> Provider:
    return PROVIDERS[endpoint.provider]
