"""OpenRouter: text models of many companies, in the cloud."""

from switcherooai.providers.engine import Model, State, ask
from switcherooai.settings import Endpoint

STATUS_SECONDS = 10
MODELS_SECONDS = 30


def status(endpoint: Endpoint) -> State:
    """An answer about the key says that the service runs and takes the key; it has nothing else to tell."""
    ask(endpoint, "/v1/key", STATUS_SECONDS)
    return State()


def models(endpoint: Endpoint) -> list[Model]:
    """The models that answer with text."""
    listed = ask(endpoint, "/v1/models", MODELS_SECONDS)["data"]
    return [
        Model(model["id"], ("text", "images") if "image" in kinds["input_modalities"] else ("text",))
        for model in listed
        if "text" in (kinds := model["architecture"])["output_modalities"]
    ]
