"""What OpenRouter's documentation says of some models and its lists do not, from `models.json`.

Each entry is a fact of one model: the longest sound that it makes, which bounds its cost, or that it takes a
video or a sound within the request. All others take these only from a public address.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any

FILE = Path(__file__).with_name("models.json")


@cache
def known() -> dict[str, Any]:
    told: dict[str, Any] = json.loads(FILE.read_text(encoding="utf-8"))
    return told


def longest_sounds() -> dict[str, int]:
    """The models that make any sound a prompt describes, by the route for speech, and how long at most."""
    return {name: int(seconds) for name, seconds in known()["longest-sound-seconds"].items()}


def takes_video(model: str) -> bool:
    return model in known()["takes-video-data"]


def takes_sound(model: str) -> bool:
    return model in known()["takes-sound-data"]
