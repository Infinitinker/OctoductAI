"""Sound by the routes that the engines share: a text read aloud, and what is said in a recording."""

import io
import re
import struct
import wave
from collections.abc import Mapping
from decimal import Decimal
from threading import Event
from typing import Any

from octoductai.asking import client
from octoductai.contract.answers import Made
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.model_settings import SEED
from octoductai.contract.prompts import SOUND, WorkPrompt, form_of, in_chat
from octoductai.contract.provider import Options, Work

SPEECH_PATH = "/v1/audio/speech"
TRANSCRIPT_PATH = "/v1/audio/transcriptions"
# A WAV begins with `RIFF`, its length and `WAVE`. Each part of it begins with a name and a length.
BEGINNING = 12
PART = 8
# What bare samples say of themselves, as in `audio/pcm;rate=24000;channels=1`.
RATES = re.compile(r"(rate|channels)=(\d+)")
# The samples in a second when nobody tells: those of most models.
USUAL_RATE = 24000


def parts_of(wav: bytes) -> dict[bytes, int]:
    """Where each part of a WAV begins, up to the sound itself; one without any sound in it raises."""
    if form_of(wav, SOUND) != "wav":
        raise ValueError
    at, found = BEGINNING, {}
    while b"data" not in found:
        if not (name := wav[at : at + 4]):
            raise ValueError
        found[name] = at
        # A part of an odd length has one more byte after it.
        at += PART + (length := int.from_bytes(wav[at + 4 : at + PART], "little")) + length % 2
    return found


def with_its_length(wav: bytes) -> bytes:
    """The WAV with its real length in it. One that is sent while it is made says that it has no end."""
    at = parts_of(wav)[b"data"]
    begin = at + PART
    there, told = len(wav) - begin, int.from_bytes(wav[at + 4 : begin], "little")
    if not (there and told):
        raise ValueError
    if told <= there:
        return wav
    whole = struct.pack("<I", len(wav) - PART)
    return wav[:4] + whole + wav[PART : at + 4] + struct.pack("<I", there) + wav[begin:]


def seconds_of(recording: bytes) -> Decimal | None:
    """How long it takes at most; None for a form that does not say so at its beginning."""
    match form_of(recording, SOUND):
        case "wav":
            parts = parts_of(recording)
            rate = int.from_bytes(recording[(at := parts[b"fmt "] + PART) + 8 : at + 12], "little")
            length = len(recording) - parts[b"data"] - PART
        case "flac":
            # After its name and its first part's header: 20 bits of the rate, 8 others, 36 of the length.
            told = int.from_bytes(recording[18:26], "big")
            rate, length = told >> 44, told & (1 << 36) - 1
        case _:
            return None
    return Decimal(length) / rate if rate and length else None


def as_wav(samples: bytes, told: Mapping[str, str]) -> bytes:
    """Bare samples of 16 bits as a WAV; how fast they follow each other is told beside them."""
    about = {name: int(number) for name, number in RATES.findall(told.get("content-type", ""))}
    if not samples:
        raise ValueError
    whole = io.BytesIO()
    with wave.open(whole, "wb") as file:
        file.setnchannels(about.get("channels", 1))
        file.setsampwidth(2)
        file.setframerate(about.get("rate", USUAL_RATE))
        file.writeframes(samples)
    return whole.getvalue()


def speech(model: str, prompt: WorkPrompt, values: Options, *, form: str = "wav") -> Work:
    """The text read aloud; `values` is what else goes with the request, such as the voice.

    `form` is `pcm` for a model that gives no WAV.
    """
    body = {"model": model, "input": prompt.text, "response_format": form, **values}
    seed = values.get(SEED)

    def read_aloud(endpoint: Endpoint, stop: Event) -> Made:
        made, told = client.post_for_file(endpoint, SPEECH_PATH, stop, body)
        whole = as_wav(made, told) if form == "pcm" else with_its_length(made)
        return Made([whole], seed=seed if isinstance(seed, int) else None)

    return client.one_request(read_aloud)


def transcript(model: str, prompt: WorkPrompt, values: Options, *, as_json: bool = False) -> Work:
    """What is said in each recording; `values` is what else goes with it, such as the language.

    `as_json` is for a service that takes the recording with its form in the body, and not as a file.
    """

    def write_down(endpoint: Endpoint, stop: Event) -> Made:
        body = {"model": model, **values}

        def one(file: bytes) -> Any:  # noqa: ANN401 - as `post`
            if not as_json:
                return client.post(endpoint, TRANSCRIPT_PATH, stop, body, file)
            heard = {"input_audio": in_chat(file)["input_audio"]}
            return client.post(endpoint, TRANSCRIPT_PATH, stop, body | heard)

        told = [one(file) for file in prompt.files]
        texts = [one["text"] for one in told]
        if not all(isinstance(one, str) for one in texts):
            raise TypeError
        paid = [cost for answer in told if (cost := client.cost_in(answer)) is not None]
        return Made(texts=texts, cost=sum(paid, Decimal(0)) if len(paid) == len(told) else None)

    return client.one_request(write_down)
