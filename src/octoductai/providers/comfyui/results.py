"""What a graph makes: which of its nodes give a file of a kind, and which a text beside it.

A node that saves a file never runs: one that only shows the same takes its place, since ComfyUI has what is
shown in a folder that it clears when it starts and ends.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from octoductai.contract.prompts import VIDEO
from octoductai.contract.provider import AUDIO, IMAGE, SHAPE


@dataclass(frozen=True)
class Result:
    """How ComfyUI gives a kind of file."""

    saves: Mapping[str, str]
    """The nodes that save it, each with the input that takes it."""
    shows: str
    """The node that shows it without keeping it."""
    takes: str
    """The input of that node that takes it."""
    told: str
    """The name of the files in what ComfyUI tells of a job."""
    others: Mapping[str, object] = field(default_factory=dict)
    """What else the node that shows it has to be given."""
    makes_file: Mapping[str, tuple[str, str]] = field(default_factory=dict)
    """What has to be made into a file first, by its type: the node that does it, and its input."""
    only_shows: bool = True
    """Whether that node does nothing else, so that a template which ends in it makes this kind too."""
    with_words: bool = True
    """Whether that node writes the job into the file."""
    from_files: bool = True
    """Whether its command takes files to work from."""


RESULTS = {
    IMAGE: Result(
        dict.fromkeys(("SaveImage", "SaveImageAdvanced", "SaveImageWebsocket"), "images"),
        "PreviewImage",
        "images",
        "images",
    ),
    AUDIO: Result(
        dict.fromkeys(("SaveAudio", "SaveAudioMP3", "SaveAudioOpus", "SaveAudioAdvanced"), "audio"),
        "PreviewAudio",
        "audio",
        "audio",
        from_files=False,
    ),
    # No node is for showing a video alone. This one shows what it cut, and without a cut that is all of it.
    VIDEO: Result(
        {"SaveVideo": "video"},
        "VideoTrim",
        "video",
        "images",
        {"trim": {}, "strict_duration": False},
        only_shows=False,
        with_words=False,
    ),
    SHAPE: Result(
        {"SaveGLB": "mesh", "Save3DAdvanced": "model_3d"},
        "Preview3DAdvanced",
        "model_3d",
        "3d",
        {"viewport_state": "", "width": 1024, "height": 1024},
        {"MESH": ("MeshToFile3D", "mesh")},
        with_words=False,
    ),
}
# What saves a file of a kind that has no command yet.
SAVES_OTHERS = {
    *("SaveWEBM", "SaveAnimatedWEBP", "SaveAnimatedPNG", "SaveSVGNode"),
    *("SaveGaussianSplat", "SavePointCloud"),
}
SHOWS_TEXT = "PreviewAny"
# The nodes that give a text, with the input that takes it.
TEXTS = {SHOWS_TEXT: "source", "SaveText": "text"}
# The nodes that save or show what they get and then hand it on, by the input that takes it.
HANDS_ON: Mapping[str, str] = {
    **{name: takes for result in RESULTS.values() for name, takes in result.saves.items()},
    **{result.shows: result.takes for result in RESULTS.values() if result.only_shows},
    "SaveText": TEXTS["SaveText"],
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
        kind: [number for number, name in types.items() if result.only_shows and name == result.shows]
        for kind, result in RESULTS.items()
    }
