"""Videos at OpenRouter: what each model takes, what one may cost, and the order for it."""

from base64 import b64encode
from decimal import Decimal
from typing import Any

from octoductai.asking.http import download
from octoductai.asking.sound import seconds_of
from octoductai.contract.answers import Model, dollars
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, Part
from octoductai.contract.model_settings import SEED, Form, Setting, taken
from octoductai.contract.prompts import PICTURE, SOUND, VIDEO, WorkPrompt, by_kind, form_of, in_chat
from octoductai.contract.provider import ALSO_FROM, FROM, OWN_PROMPT, Options, Work
from octoductai.providers.openrouter.background import in_background
from octoductai.providers.openrouter.known import takes_sound, takes_video
from octoductai.providers.openrouter.listed import SEEDS, entries, entry
from octoductai.texts import text

PATH = "/v1/videos"
MODELS = f"{PATH}/models"
# The usual length in seconds, or the nearest to it that the model makes.
USUAL_SECONDS = 5
DURATION, RESOLUTION, QUALITY, HEARD = "duration", "resolution", "quality", "generate_audio"
# The settings with a list of their own, and its name.
LISTS = {
    RESOLUTION: "supported_resolutions",
    "aspect_ratio": "supported_aspect_ratios",
    QUALITY: "supported_qualities",
}
FIRST, LAST = "first_frame", "last_frame"
AS_LISTED = {"image": PICTURE, "video": VIDEO, "audio": SOUND}
EDIT = "edit"
CENTS = Decimal("0.01")


def takes(model: dict[str, Any], kind: str) -> bool:
    """Whether a file of this kind can be sent to the model, and not only named by a public address."""
    data = {VIDEO: takes_video, SOUND: takes_sound}.get(kind)
    return not data or data(model["id"])


def abilities(model: dict[str, Any]) -> tuple[str, ...] | None:
    """What the model works from; None when it needs what cannot be sent to it."""
    needed = {AS_LISTED[name] for name in model["required_input_modalities"] or () if name in AS_LISTED}
    listed = {one["type"] for one in model["input_modalities"]}
    given = {AS_LISTED[name] for name in listed if name in AS_LISTED}
    if not all(takes(model, kind) for kind in needed):
        return None
    files = (
        (FROM if kind in needed else ALSO_FROM)[kind]
        for kind in AS_LISTED.values()
        if kind in given and takes(model, kind)
    )
    words = needed and "text" not in model["required_input_modalities"]
    return (VIDEO, *files, *((OWN_PROMPT,) if words else ()))


def models(endpoint: Endpoint) -> list[Model]:
    """What they take is in the same list, by names of its own, and is read for a job."""
    found = ((model["id"], abilities(model)) for model in entries(endpoint, MODELS))
    return [Model(name, can, None) for name, can in found if can]


def lengths(model: dict[str, Any]) -> list[int]:
    """The seconds that a video may have, but for the length that the model chooses, which has no bound."""
    return [one for one in model.get("supported_durations") or () if one > 0]


def settings_of(model: dict[str, Any]) -> list[Setting]:
    found = []
    if seconds := lengths(model):
        usual = min(seconds, key=lambda one: abs(one - USUAL_SECONDS))
        found.append(Setting(DURATION, Form.OPTION, str(usual), options=tuple(map(str, sorted(seconds)))))
    for name, where in LISTS.items():
        if options := tuple(model.get(where) or ()):
            own = (model.get("default_resolution") or options[0]) if name == RESOLUTION else None
            found.append(Setting(name, Form.OPTION, own, options=options))
    if model.get("generate_audio"):
        found.append(Setting(HEARD, Form.YES_NO))
    if model.get("seed"):
        found.append(Setting(SEED, Form.WHOLE, least=0, most=SEEDS))
    return found


def settings(endpoint: Endpoint, name: str) -> list[Setting]:
    return settings_of(entry(endpoint, MODELS, name))


def may_count(parts: set[str], name: str, model: dict[str, Any], chosen: Options) -> bool:
    """Whether the price of this name may be that of the job: not when it names what was not chosen."""
    for setting, where in LISTS.items():
        others = {str(one).lower() for one in model.get(where) or ()} - {str(chosen.get(setting)).lower()}
        if setting in chosen and parts & others:
            return False
    without = "without_audio" in name
    return not ("audio" in parts and HEARD in chosen and without == bool(chosen[HEARD]))


def most(
    model: dict[str, Any], chosen: Options, files: dict[str, list[bytes]], seconds: Decimal | None
) -> Decimal | None:
    """The most that the video may cost; None when it takes something that nobody can count beforehand."""
    rates: list[Decimal] = []
    least = given = Decimal(0)
    for name, told in model["pricing_skus"].items():
        parts = {*name.lower().split("_")}
        cost = dollars(told) * (CENTS if "cents" in parts else 1)
        if "minimum" in parts:
            least = max(least, cost)
        elif parts & {"image", "images"} and not parts & {"second", "seconds", "tokens", "megapixel"}:
            given += cost * len(files[PICTURE])
        elif not parts & {"second", "seconds"} or "megapixel" in parts:
            return None
        elif parts & {"input", "continuation"}:
            # The seconds of a video to work from, which are counted nowhere here.
            if files[VIDEO]:
                return None
        elif "reference" in parts and not any(files.values()):
            continue
        elif may_count(parts, name, model, chosen):
            rates.append(cost)
    if not rates or seconds is None or files[VIDEO]:
        return None
    # Some hosts bill a short video as a longer one, which no list tells.
    return max(least, max(rates) * max(seconds, Decimal(USUAL_SECONDS)) + given)


def with_files(model: dict[str, Any], files: dict[str, list[bytes]]) -> Options:
    """The files as the route takes them: a picture as its first or its last one where it can be."""
    pictures = [in_chat(one) for one in files[PICTURE]]
    places = [one for one in (FIRST, LAST) if one in (model.get("supported_frame_images") or ())]
    if places and len(pictures) > len(places):
        raise EngineError(
            text("files.too_many", model=model["id"], kind=PICTURE, most=len(places)), Part.INPUT
        )
    others = [in_chat(one) for one in files[VIDEO]]
    for one in files[SOUND]:
        address = f"data:audio/{form_of(one, SOUND)};base64,{b64encode(one).decode()}"
        others.append({"type": "audio_url", "audio_url": {"url": address}})
    sent: Options = {}
    if places and pictures:
        sent["frame_images"] = [
            {**one, "frame_type": place} for one, place in zip(pictures, places, strict=False)
        ]
    elif pictures:
        others = [*pictures, *others]
    return {**sent, "input_references": others} if others else sent


def video(endpoint: Endpoint, name: str, prompt: WorkPrompt) -> Work:
    model = entry(endpoint, MODELS, name)
    if not model:
        raise EngineError(text("job.no_host"))
    known = settings_of(model)
    files = by_kind(prompt.files)
    given = taken(known, prompt.settings)
    edits = bool(files[VIDEO]) and EDIT in (model.get("supported_tasks") or ())
    # What is edited has its own length and size.
    chosen = given if edits else {one.name: one.own for one in known if one.own} | given
    seconds = Decimal(str(chosen[DURATION])) if DURATION in chosen else None
    if not lengths(model) and files[SOUND]:
        # The video is as long as what is said in it.
        told = [seconds_of(one) for one in files[SOUND]]
        seconds = None if None in told else sum((one for one in told if one), Decimal(0))
    highest = most(model, chosen, files, seconds)
    body: Options = {"model": name, **chosen, **with_files(model, files)}
    if DURATION in chosen:
        body[DURATION] = int(str(chosen[DURATION]))
    if prompt.text:
        body["prompt"] = prompt.text
    if edits:
        body["task"] = EDIT
    return in_background(
        PATH, body, lambda endpoint, place: download(endpoint, f"{place}/content?index=0"), highest
    )
