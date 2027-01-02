"""Images at OpenRouter: made from a prompt, or from a picture and what is to change in it.

Every host lists what it takes for an image, by its size or its quality where that counts.
"""

from base64 import b64decode
from dataclasses import replace
from decimal import Decimal
from threading import Event
from typing import Any
from urllib.parse import quote

from octoductai.asking import client
from octoductai.asking.http import ask
from octoductai.contract.answers import Made, Model, dollars
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, Part
from octoductai.contract.model_settings import SEED, SIZE, Setting, taken
from octoductai.contract.prompts import PICTURE, WorkPrompt, form_of, in_chat
from octoductai.contract.provider import ALSO_FROM, FROM, IMAGE, WITHOUT_PROMPT, Options, Work
from octoductai.providers.openrouter.listed import entries, entry, settings_in
from octoductai.providers.openrouter.prices import bounded
from octoductai.texts import text

PATH = "/v1/images"
MODELS = f"{PATH}/models"
SETTINGS = ("resolution", "aspect_ratio", "quality", "background", SIZE, SEED)
REFERENCES = "input_references"
FORM = "output_format"
USUAL = "png"
# Drawings made of lines, which are no picture of pixels.
DRAWN = ["svg"]
# A value that leaves the choice to the model, so that any price may count.
AUTO = "auto"
MADE = "output_image"
GIVEN = {"input_image", "input_reference"}
# What is never sent, so that its price does not count.
NEVER = {"input_font"}


def abilities(model: dict[str, Any]) -> tuple[str, ...]:
    takes = model["supported_parameters"].get(REFERENCES) or {}
    pictures = (FROM[PICTURE],) if takes.get("min") else (ALSO_FROM[PICTURE],) if takes.get("max") else ()
    words = () if "text" in model["architecture"]["input_modalities"] else (WITHOUT_PROMPT,)
    return (IMAGE, *pictures, *words)


def models(endpoint: Endpoint) -> list[Model]:
    """Their prices stand in a list for each model, which is read for a job."""
    return [
        Model(model["id"], abilities(model), None)
        for model in entries(endpoint, MODELS)
        if (model["supported_parameters"].get(FORM) or {}).get("values") != DRAWN
    ]


def settings(endpoint: Endpoint, name: str) -> list[Setting]:
    return settings_in(entry(endpoint, MODELS, name).get("supported_parameters") or {}, SETTINGS)


def may_count(variant: str | None, known: list[Setting], chosen: Options) -> bool:
    """Whether a price for this variant, such as `low_2k`, may be that of the job.

    It is not when it names another value of a setting than the user chose.
    """
    parts = {*(variant or "").lower().split("_")}
    for setting in known:
        value = str(chosen.get(setting.name, AUTO)).lower()
        others = {option.lower() for option in setting.options} - {value}
        if value != AUTO and parts & others:
            return False
    return True


def most(
    pricing: list[dict[str, Any]], known: list[Setting], chosen: Options, pictures: int
) -> Decimal | None:
    """The most that one image may cost at a host; None when it takes something that nobody can count."""
    made: list[Decimal] = []
    given, once = [Decimal(0)], Decimal(0)
    everything = [one for one in pricing if dollars(one["cost_usd"]) and one["billable"] not in NEVER]
    for one in everything or pricing:
        cost, unit = dollars(one["cost_usd"]), one["unit"]
        of_given = one["billable"] in GIVEN
        if of_given and not pictures:
            continue
        if unit not in {"image", "request"} or not (of_given or one["billable"] == MADE):
            return None
        if unit == "request":
            once += cost
        elif of_given:
            given.append(cost)
        elif may_count(one.get("variant"), known, chosen):
            made.append(cost)
    return max(made) + max(given) * pictures + once if made else None


def image(endpoint: Endpoint, name: str, prompt: WorkPrompt) -> Work:
    """The image, in the answer itself. One that nobody waits for any more is not billed."""
    takes = entry(endpoint, MODELS, name).get("supported_parameters") or {}
    known = settings_in(takes, SETTINGS)
    chosen = taken(known, prompt.settings)
    pictures = len(prompt.files)
    if pictures > (limit := (takes.get(REFERENCES) or {}).get("max") or 0):
        raise EngineError(text("files.too_many", model=name, kind=PICTURE, most=limit), Part.INPUT)
    listed = ask(endpoint, f"{MODELS}/{quote(name, safe='/')}/endpoints")["endpoints"]
    found = [(str(host["provider_tag"]), host["pricing"]) for host in listed]
    highest, held = bounded(found, lambda pricing: most(pricing, known, chosen, pictures))
    body: Options = {"model": name, **chosen, **held}
    if SIZE in chosen:
        body[SIZE] = prompt.settings[SIZE].strip().lower()
    if prompt.text:
        body["prompt"] = prompt.text
    if pictures:
        body[REFERENCES] = [in_chat(one) for one in prompt.files]
    if USUAL in ((takes.get(FORM) or {}).get("values") or ()):
        body[FORM] = USUAL

    def make(endpoint: Endpoint, stop: Event) -> Made:
        told = client.post(endpoint, PATH, stop, body)
        files = [b64decode(one["b64_json"]) for one in told["data"]]
        if not files or not all(form_of(one, PICTURE) for one in files):
            raise ValueError
        seed = chosen.get(SEED)
        return Made(files, seed=seed if isinstance(seed, int) else None, cost=client.cost_in(told))

    work = client.one_request(make)
    return replace(work, most=highest)
