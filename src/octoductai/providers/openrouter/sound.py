"""Speech, other sounds and transcripts at OpenRouter.

Most sounds come by the route for speech. A song comes as the answer of a chat, in pieces, for one price.
"""

from dataclasses import replace
from decimal import Decimal
from threading import Event
from typing import Any

from octoductai.asking import client, sound
from octoductai.contract.answers import End, Made, Model, Price
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import CutError, EngineError
from octoductai.contract.model_settings import SEED, Form, Setting, taken
from octoductai.contract.prompts import PICTURE, SOUND, Prompt, WorkPrompt
from octoductai.contract.provider import ALSO_FROM, AUDIO, SPEECH, TRANSCRIPT, Options, Work
from octoductai.providers.openrouter.known import longest_sounds
from octoductai.providers.openrouter.listed import SEEDS, all_that_give, entry, settings_in
from octoductai.providers.openrouter.prices import Host, bounded, hosts, limits, price
from octoductai.texts import text

SPEECH_MODELS = "/v1/audio/speech/models"
# The forms of a sound that end as a WAV here, the better one first.
FORMS = ("wav", "pcm")
VOICE = "voice"
SETTINGS = (VOICE, "speed", "instructions")
OF_TRANSCRIPT = (Setting("language", Form.TEXT), Setting("temperature", Form.NUMBER, least=0, most=1))
OF_SONG = (Setting(SEED, Form.WHOLE, least=0, most=SEEDS),)
# What the lists call the kinds of file that a model for songs takes.
TAKES = {"image": PICTURE, "audio": SOUND}
# A recording is counted in whole minutes: some hosts bill more than its length for a short one.
MINUTE = 60


def free_or_unknown(model: dict[str, Any]) -> Price | None:
    """What the list tells for sure of a model whose cost needs its hosts and the job itself."""
    told = price(model.get("pricing") or {})
    return told if told and told.free else None


def song_price(model: dict[str, Any]) -> Price | None:
    """What a model for songs takes for each. One that is paid by the token speaks and makes no songs."""
    told = price(model.get("pricing") or {})
    return told if told and told.request and not (told.prompt or told.completion) else None


def song_models(listed: list[dict[str, Any]]) -> list[Model]:
    return [
        Model(
            model["id"],
            (
                AUDIO,
                *(ALSO_FROM[kind] for name, kind in TAKES.items() if name in kinds["input_modalities"]),
            ),
            told,
        )
        for model in listed
        if "audio" in (kinds := model["architecture"])["output_modalities"] and (told := song_price(model))
    ]


def speech_models(listed: list[dict[str, Any]]) -> list[Model]:
    """Those that read a text aloud, and those that make of it any sound that it describes."""
    sounds = longest_sounds()
    return [
        Model(model["id"], (AUDIO if model["id"] in sounds else SPEECH,), free_or_unknown(model))
        for model in listed
    ]


def transcript_models(listed: list[dict[str, Any]]) -> list[Model]:
    return [Model(model["id"], (TRANSCRIPT,), free_or_unknown(model)) for model in listed]


def parameters(endpoint: Endpoint, name: str) -> dict[str, Any]:
    """What the route for speech takes for the model."""
    given = entry(endpoint, SPEECH_MODELS, name).get("output_modalities") or [{}]
    told: dict[str, Any] = given[0].get("supported_parameters") or {}
    return told


def speech_settings(takes: dict[str, Any]) -> list[Setting]:
    """Most models need a voice to be named, so the first one is the usual."""
    found = settings_in(takes, SETTINGS)
    return [
        Setting(VOICE, Form.OPTION, one.options[0], options=one.options)
        if one.name == VOICE and one.options
        else one
        for one in found
    ]


def settings(endpoint: Endpoint, name: str, kind: str) -> list[Setting]:
    if kind == TRANSCRIPT:
        return [*OF_TRANSCRIPT]
    takes = parameters(endpoint, name)
    return speech_settings(takes) if takes or kind == SPEECH else [*OF_SONG]


def speech(endpoint: Endpoint, name: str, prompt: WorkPrompt) -> Work:
    """A text read aloud, or the sound that it describes.

    What is read is billed by the character or the token, of which a byte is never less than one. What is made
    is billed by the token or, where the longest sound is known, by the second. The service tells what
    it did cost only some 15 seconds later, which is too long to wait with what is made.
    """
    takes = parameters(endpoint, name)
    known = speech_settings(takes)
    values = {one.name: one.own for one in known if one.own} | taken(known, prompt.settings)
    read = len(f"{prompt.text}{values.get('instructions', '')}".encode())
    longest = longest_sounds().get(name)

    def most(host: Host) -> Decimal | None:
        written = longest or host.tokens
        if not host.price or (host.price.completion and not written):
            return None
        return host.price.prompt * read + host.price.completion * written + host.price.request

    highest, held = bounded([(host.tag, host) for host in hosts(endpoint, name)], most)
    gives = (takes.get("response_format") or {}).get("values") or FORMS
    form = next((one for one in FORMS if one in gives), FORMS[0])
    work = sound.speech(name, prompt, {**values, **held}, form=form)
    return replace(work, most=highest)


def transcript(endpoint: Endpoint, name: str, prompt: WorkPrompt) -> Work:
    """What is said in a recording. It is billed by the second, unless what is written has a price too."""
    values = taken(OF_TRANSCRIPT, prompt.settings)
    lengths = [sound.seconds_of(file) for file in prompt.files]
    minutes = None if None in lengths else sum(int(one or 0) // MINUTE + 1 for one in lengths)

    def most(host: Host) -> Decimal | None:
        if host.price and host.price.free:
            return Decimal(0)
        if not host.price or host.price.completion or minutes is None:
            return None
        return host.price.prompt * minutes * MINUTE + host.price.request * len(lengths)

    highest, held = bounded([(host.tag, host) for host in hosts(endpoint, name)], most)
    work = sound.transcript(name, prompt, {**values, **held}, as_json=True)
    return replace(work, most=highest)


def song(model: Model, prompt: WorkPrompt) -> Work:
    """A song, and the words that come with it."""
    values: Options = {"modalities": ["audio", "text"], **taken(OF_SONG, prompt.settings)}
    values |= limits(model.price) if model.price else {}
    messages = Prompt(prompt.text, files=prompt.files).messages()
    seed = values.get(SEED)

    def make(endpoint: Endpoint, stop: Event) -> Made:
        heard, words, cost = bytearray(), "", None
        for piece in client.pieces(endpoint, model.name, messages, values, stop):
            match piece:
                case bytes():
                    heard += piece
                case str():
                    words += piece
                case End():
                    cost = piece.cost
        if not heard:
            raise CutError(text("job.no_sound"), cost=cost)
        texts = [words] if words.strip() else []
        return Made([bytes(heard)], texts, seed if isinstance(seed, int) else None, cost)

    work = client.one_request(make)
    return replace(work, most=model.price.request if model.price else None)


def audio(endpoint: Endpoint, name: str, prompt: WorkPrompt) -> Work:
    """By the route for speech, or as a song, whichever the model has."""
    if name in longest_sounds():
        return speech(endpoint, name, prompt)
    found = [model for model in song_models(all_that_give(endpoint, "audio")) if model.name == name]
    if not found:
        raise EngineError(text("job.no_host"))
    return song(found[0], prompt)
