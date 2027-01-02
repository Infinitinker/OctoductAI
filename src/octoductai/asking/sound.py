"""Sound by the routes that the engines share: a text read aloud, and what is said in a recording."""

import struct
from threading import Event

from octoductai.asking import client
from octoductai.contract.answers import Made
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.model_settings import SEED
from octoductai.contract.prompts import SOUND, WorkPrompt, form_of
from octoductai.contract.provider import Options, Work

SPEECH_PATH = "/v1/audio/speech"
TRANSCRIPT_PATH = "/v1/audio/transcriptions"
# A WAV begins with `RIFF`, its length and `WAVE`. Each part of it begins with a name and a length.
BEGINNING = 12
PART = 8


def with_its_length(wav: bytes) -> bytes:
    """The WAV with its real length in it. One that is sent while it is made says that it has no end.

    One without any sound in it is none, and raises.
    """
    if form_of(wav, SOUND) != "wav":
        raise ValueError
    at = BEGINNING
    while (name := wav[at : at + 4]) != b"data":
        if not name:
            raise ValueError
        # A part of an odd length has one more byte after it.
        at += PART + (length := int.from_bytes(wav[at + 4 : at + PART], "little")) + length % 2
    begin = at + PART
    there, told = len(wav) - begin, int.from_bytes(wav[at + 4 : begin], "little")
    if not (there and told):
        raise ValueError
    if told <= there:
        return wav
    whole = struct.pack("<I", len(wav) - PART)
    return wav[:4] + whole + wav[PART : at + 4] + struct.pack("<I", there) + wav[begin:]


def speech(model: str, prompt: WorkPrompt, values: Options) -> Work:
    """The text read aloud; `values` is what else goes with the request, such as the voice."""
    body = {"model": model, "input": prompt.text, "response_format": "wav", **values}
    seed = values.get(SEED)

    def read_aloud(endpoint: Endpoint, stop: Event) -> Made:
        made = with_its_length(client.post(endpoint, SPEECH_PATH, stop, body, gives=bytes))
        return Made([made], seed=seed if isinstance(seed, int) else None)

    return client.one_request(read_aloud)


def transcript(model: str, prompt: WorkPrompt, values: Options) -> Work:
    """What is said in each recording; `values` is what else goes with it, such as the language."""

    def write_down(endpoint: Endpoint, stop: Event) -> Made:
        body = {"model": model, **values}
        told = [client.post(endpoint, TRANSCRIPT_PATH, stop, body, file) for file in prompt.files]
        texts = [one["text"] for one in told]
        if not all(isinstance(one, str) for one in texts):
            raise TypeError
        return Made(texts=texts)

    return client.one_request(write_down)
