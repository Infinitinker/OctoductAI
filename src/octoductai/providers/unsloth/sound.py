"""What Unsloth Desktop does with speech: it reads a text aloud, and writes down what is said in a recording.

A text is read in a voice that the model has of its own. The app can copy one from a recording too, and
nothing here offers that: not as a setting either.
"""

import re
from base64 import b64decode
from threading import Event
from typing import Any

from octoductai.asking import client
from octoductai.asking.http import ask
from octoductai.contract.answers import Made
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.model_settings import Form, Setting, taken
from octoductai.contract.prompts import SOUND, WorkPrompt, form_of
from octoductai.contract.provider import Work
from octoductai.providers.unsloth.memory import is_loaded
from octoductai.texts import text

FORMS = {
    "int": Form.WHOLE,
    "float": Form.NUMBER,
    "bool": Form.YES_NO,
    "enum": Form.OPTION,
    "string": Form.TEXT,
}
# What an option for copying a voice speaks of.
COPIES = re.compile("clon|reference|prompt.audio", re.IGNORECASE)
# The description of a voice, which the app takes apart from the options of the model.
INSTRUCTIONS = "instructions"


def as_setting(option: dict[str, Any]) -> Setting:
    return Setting(
        option["name"],
        FORMS[option["type"]],
        option["default"],
        option["min"],
        option["max"],
        options=tuple(option["values"] or ()),
    )


def voice_settings(endpoint: Endpoint, model: str) -> list[Setting]:
    """What the model takes, its voices among it: the app tells that only of the model that it has loaded."""
    if not is_loaded(endpoint, model):
        raise EngineError(text("engine.settings_unloaded", model=model))
    told = ask(endpoint, "/api/inference/status")
    found = [
        as_setting(option)
        for option in told["audio_options"] or ()
        if option["type"] in FORMS and not COPIES.search(f"{option['name']} {option['description']}")
    ]
    described = (told["audio_clone"] or {}).get("description") or told["audio_required_inputs"]
    return [*found, Setting(INSTRUCTIONS, Form.TEXT)] if described else found


def speech(model: str, prompt: WorkPrompt) -> Work:
    """The text read aloud, by a route of the app that keeps nothing of it in the app's history."""

    def read_aloud(endpoint: Endpoint, stop: Event) -> Made:
        # The model is loaded by now, which is when the app tells its voices. One that it does not know it
        # would leave aside, and take another.
        values = taken(voice_settings(endpoint, model), prompt.settings)
        body = {
            "messages": [{"role": "user", "content": prompt.text}],
            "persist": False,
            "audio_instructions": values.pop(INSTRUCTIONS, None),
            "audio_options": values,
        }
        told = client.post(endpoint, "/v1/audio/generate", stop, body)
        sound = b64decode(told["audio"]["data"])
        if form_of(sound, SOUND) != "wav":
            raise ValueError
        return Made([sound], seed=told["seed"])

    return client.one_request(read_aloud)


def languages(endpoint: Endpoint, model: str) -> list[Setting]:
    """The language that is spoken, for a model that does not find it out by itself, as the app tells."""
    known = {
        one["id"]: one["languages"] or () for one in ask(endpoint, "/api/inference/audio/catalog")["models"]
    }
    takes = known.get(model, ())
    return [Setting("language", Form.OPTION, options=tuple(takes))] if takes and "auto" not in takes else []


def transcript(endpoint: Endpoint, model: str, prompt: WorkPrompt) -> Work:
    """What is said in the recording."""
    values = taken(languages(endpoint, model), prompt.settings) if prompt.settings else {}

    def write_down(endpoint: Endpoint, stop: Event) -> Made:
        body = {"model": model, **values}
        told = [client.post(endpoint, "/v1/audio/transcriptions", stop, body, file) for file in prompt.files]
        texts = [one["text"] for one in told]
        if not all(isinstance(one, str) for one in texts):
            raise TypeError
        return Made(texts=texts)

    return client.one_request(write_down)
