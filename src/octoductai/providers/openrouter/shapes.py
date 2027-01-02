"""3D objects at OpenRouter, by routes that it calls an alpha: from a prompt or from one picture."""

from contextlib import suppress
from typing import Any
from urllib.parse import urlsplit

from octoductai.asking.http import MovedError, download
from octoductai.contract.answers import Model, dollars
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import CutError, EngineError
from octoductai.contract.model_settings import Setting, taken
from octoductai.contract.prompts import PICTURE, WorkPrompt, in_chat
from octoductai.contract.provider import FROM, OR_FROM, SHAPE, WITHOUT_PROMPT, Options, Work
from octoductai.providers.openrouter.background import in_background
from octoductai.providers.openrouter.listed import entries, entry, settings_in
from octoductai.texts import text

PATH = "/alpha/3d"
MODELS = f"{PATH}/models"
SETTINGS = ("face_count", "enable_pbr")
# Where the service keeps what its models made, as its documentation shows it for images.
STORAGE = "storage.googleapis.com"
FOLDER = "/openrouter-generated-media-"


def abilities(model: dict[str, Any]) -> tuple[str, ...]:
    listed = {one if isinstance(one, str) else one["type"] for one in model["input_modalities"]}
    if "image" not in listed:
        return (SHAPE,)
    return (SHAPE, OR_FROM[PICTURE]) if "text" in listed else (SHAPE, FROM[PICTURE], WITHOUT_PROMPT)


def models(endpoint: Endpoint) -> list[Model]:
    """None when the list is not there: an alpha that is gone must not break those of the other kinds."""
    with suppress(EngineError):
        return [Model(model["id"], abilities(model), None) for model in entries(endpoint, MODELS)]
    return []


def settings(endpoint: Endpoint, name: str) -> list[Setting]:
    return settings_in(entry(endpoint, MODELS, name).get("supported_parameters") or {}, SETTINGS)


def fetch(endpoint: Endpoint, place: str) -> bytes:
    """The object, from the storage that the service sends to: only from one that it is known to have.

    The address opens it by itself, so the key never goes there.
    """
    try:
        return download(endpoint, f"{place}/content")
    except MovedError as moved:
        there, own = urlsplit(moved.address), urlsplit(endpoint.address)
        stored = there.netloc == STORAGE and there.path.startswith(FOLDER)
        if there.scheme != own.scheme or not (stored or there.netloc == own.netloc):
            raise CutError(text("openrouter.other_host", host=there.hostname or "")) from None
        keyless = Endpoint(endpoint.provider, endpoint.number, f"{there.scheme}://{there.netloc}")
        return download(keyless, f"{there.path}?{there.query}")


def shape(endpoint: Endpoint, name: str, prompt: WorkPrompt) -> Work:
    """The object. Its settings cost more, which no list tells, so only without them its cost is known."""
    model = entry(endpoint, MODELS, name)
    if not model:
        raise EngineError(text("job.no_host"))
    chosen = taken(settings_in(model.get("supported_parameters") or {}, SETTINGS), prompt.settings)
    prices = model["pricing"]
    told = prices.get("image_request", prices["request"]) if prompt.files else prices["request"]
    highest = None if chosen else dollars(told)
    body: Options = {"model": name, "output_format": "glb", **chosen}
    if prompt.files:
        [picture] = prompt.files
        address: Any = in_chat(picture)["image_url"]
        body["image_url"] = address["url"]
    else:
        body["prompt"] = prompt.text
    return in_background(PATH, body, fetch, highest)
