"""comfyui: a file loses the words that ComfyUI wrote into it, and nothing else."""

import json

import pytest

from octoductai.contract.errors import EngineError
from octoductai.providers.comfyui.clean import without_words


def flac(*blocks: tuple[int, bytes]) -> bytes:
    """A sound with these blocks before it: the kind of each and what it holds."""
    last = len(blocks) - 1
    parts = [
        bytes([kind | (0x80 if place == last else 0)]) + len(held).to_bytes(3) + held
        for place, (kind, held) in enumerate(blocks)
    ]
    return b"fLaC" + b"".join(parts) + b"the sound"


@pytest.mark.parametrize(
    ("given", "clean"),
    [
        (flac((0, b"how"), (4, b"the prompt")), flac((0, b"how"))),
        (
            flac((0, b"how"), (4, b"the prompt"), (6, b"a cover"), (3, b"where")),
            flac((0, b"how"), (3, b"where")),
        ),
        (flac((0, b"how")), flac((0, b"how"))),
    ],
)
def test_a_sound_loses_its_words_and_nothing_else(given: bytes, clean: bytes) -> None:
    assert without_words(given) == clean


def part(name: bytes, *held: bytes) -> bytes:
    """A part of an MP4, with its length in front."""
    content = b"".join(held)
    return (len(content) + 8).to_bytes(4) + name + content


def empty(length: int) -> bytes:
    return part(b"free", bytes(length))


FORM = part(b"ftyp", b"isom")
SAID = part(b"udta", part(b"meta", b"the prompt"))


@pytest.mark.parametrize(
    ("given", "clean"),
    [
        # Where the video begins does not change, since the file tells of places in it.
        (
            FORM + part(b"moov", part(b"mvhd", b"how"), SAID) + part(b"mdat", b"the video"),
            FORM + part(b"moov", part(b"mvhd", b"how"), empty(18)) + part(b"mdat", b"the video"),
        ),
        (
            FORM + part(b"moov", part(b"trak", part(b"tkhd", b"how"), part(b"meta", b"words"))),
            FORM + part(b"moov", part(b"trak", part(b"tkhd", b"how"), empty(5))),
        ),
        (FORM + part(b"uuid", b"words") + part(b"free", b"words"), FORM + empty(5) * 2),
        # A long part has its length in another place, and the last one may have none.
        (
            FORM + b"\0\0\0\1mdat" + (20).to_bytes(8) + b"seen" + part(b"meta", b"words"),
            FORM + b"\0\0\0\1mdat" + (20).to_bytes(8) + b"seen" + empty(5),
        ),
        (FORM + b"\0\0\0\0mdatthe video", FORM + b"\0\0\0\0mdatthe video"),
    ],
)
def test_a_video_loses_its_words_and_stays_as_long(given: bytes, clean: bytes) -> None:
    assert without_words(given) == clean


def glb(described: str, rest: bytes) -> bytes:
    told = described.encode()
    told += b" " * (-len(told) % 4)
    sizes = (20 + len(told) + len(rest)).to_bytes(4, "little") + len(told).to_bytes(4, "little")
    return b"glTF\x02\0\0\0" + sizes + b"JSON" + told + rest


def test_a_3d_object_loses_what_was_added_to_its_description() -> None:
    told = {"asset": {"version": "2.0"}, "meshes": [{"primitives": []}]}
    words = {"extras": {"prompt": "the prompt"}}
    given = {"asset": {"version": "2.0", **words}, "meshes": [{"primitives": [], **words}]}
    shape = b"\x04\0\0\0BIN\0mesh"
    clean = without_words(glb(json.dumps(given), shape))
    assert clean == glb(json.dumps(told, separators=(",", ":")), shape)


@pytest.mark.parametrize(
    "content",
    [
        b"\xff\xd8\xff and the rest",
        b"ID3 and the rest",
        b"fLaC\x04",
        # A video in pieces, and ones that break off.
        FORM + part(b"moof", b"a piece"),
        FORM + b"\0\0\xff\xffmoov",
        FORM + b"\0\0\0\2moov",
        FORM + b"moo",
        b"glTF\x02\0\0\0",
        b"glTF\x02\0\0\0\0\0\0\0\x04\0\0\0JSON{no}",
    ],
)
def test_a_file_that_may_have_words_is_not_given(content: bytes) -> None:
    with pytest.raises(EngineError, match="could not be taken out"):
        without_words(content)
