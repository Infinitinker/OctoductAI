"""What a graph makes: which of its nodes give a file of a kind, and which a text beside it.

A node that saves a file never runs: one that only shows the same takes its place, since ComfyUI has what is
shown in a folder that it clears when it starts and ends.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from octoductai.contract.provider import AUDIO, IMAGE


@dataclass(frozen=True)
class Result:
    """How ComfyUI gives a kind of file."""

    saves: frozenset[str]
    """The nodes that save it."""
    shows: str
    """The node that shows it without keeping it."""
    takes: str
    """The input of all of them that takes it, and the name of the files in what ComfyUI tells."""
    from_files: bool = True
    """Whether its command takes files to work from."""


RESULTS = {
    IMAGE: Result(
        frozenset({"SaveImage", "SaveImageAdvanced", "SaveImageWebsocket"}), "PreviewImage", "images"
    ),
    AUDIO: Result(
        frozenset({"SaveAudio", "SaveAudioMP3", "SaveAudioOpus", "SaveAudioAdvanced"}),
        "PreviewAudio",
        "audio",
        from_files=False,
    ),
}
# What saves a file of a kind that has no command yet.
SAVES_OTHERS = {
    *("SaveVideo", "SaveWEBM", "SaveAnimatedWEBP", "SaveAnimatedPNG", "SaveSVGNode", "SaveGLB"),
    *("Save3DAdvanced", "SaveGaussianSplat", "SavePointCloud"),
}
SHOWS_TEXT = "PreviewAny"
# The nodes that give a text, with the input that takes it.
TEXTS = {SHOWS_TEXT: "source", "SaveText": "text"}
# The nodes that save or show what they get and then hand it on, by the input that takes it.
HANDS_ON: Mapping[str, str] = {
    **{name: result.takes for result in RESULTS.values() for name in (*result.saves, result.shows)},
    "SaveText": "text",
    "MaskPreview": "mask",
}


def file_ends(types: Mapping[str, str]) -> dict[str, list[str]]:
    """The nodes that give the files of each kind, by their types: those that save, or else that show."""
    saving = {
        kind: [number for number, name in types.items() if name in result.saves]
        for kind, result in RESULTS.items()
    }
    if any(saving.values()) or SAVES_OTHERS & {*types.values()}:
        return saving
    return {
        kind: [number for number, name in types.items() if name == result.shows]
        for kind, result in RESULTS.items()
    }
