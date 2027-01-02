"""The files that ComfyUI makes, without the words it writes into them: the whole job, with the prompt."""

import json
from collections.abc import Iterator
from contextlib import suppress

from octoductai.contract.errors import EngineError
from octoductai.texts import text

PNG = b"\x89PNG\r\n\x1a\n"
# The parts of a PNG that hold words.
WORDS = {b"tEXt", b"zTXt", b"iTXt", b"eXIf"}
FLAC = b"fLaC"
# The kinds of block of a FLAC file that are kept: how the sound is stored, and where its parts begin.
SOUND = {0, 3}
LAST = 0x80
# How the first part of an MP4 begins, after its length.
MP4 = b"ftyp"
# The parts of an MP4 that have parts in them, and those that say how the video is stored or hold it.
PARTS = {b"moov", b"trak"}
KEPT = {MP4, b"mdat", b"wide", b"mvhd", b"tkhd", b"edts", b"tref", b"mdia"}
# The parts of its first level that hold words, or nothing.
ASIDE = {b"udta", b"meta", b"uuid", b"free", b"skip"}
EMPTY = b"free"
GLB = b"glTF"


def clean_png(image: bytes) -> bytes:
    kept, at = [PNG], len(PNG)
    while at < len(image):
        end = at + 12 + int.from_bytes(image[at : at + 4])
        if image[at + 4 : at + 8] not in WORDS:
            kept.append(image[at:end])
        at = end
    return b"".join(kept)


def clean_flac(sound: bytes) -> bytes:
    """Only the blocks before the sound can hold words; the last of them says that it is the last."""
    kept, at, last = [], len(FLAC), False
    while not last:
        kind, end = sound[at], at + 4 + int.from_bytes(sound[at + 1 : at + 4])
        if kind & ~LAST in SOUND:
            kept.append(bytes([kind & ~LAST]) + sound[at + 1 : end])
        last, at = bool(kind & LAST), end
    kept[-1] = bytes([kept[-1][0] | LAST]) + kept[-1][1:]
    return FLAC + b"".join(kept) + sound[at:]


def video_parts(video: memoryview, *, first: bool = True) -> Iterator[bytes | memoryview]:
    """The parts of an MP4, each that may hold words made into free space of the same length.

    So nothing moves, and the places of the pictures that the file tells of stay right.
    """
    at = 0
    while at < len(video):
        length, name, head = int.from_bytes(video[at : at + 4]), bytes(video[at + 4 : at + 8]), 8
        if length == 1:
            length, head = int.from_bytes(video[at + 8 : at + 16]), 16
        elif length == 0:
            # It goes on to the end.
            length = len(video) - at
        # Another part of the first level is of a video in pieces, which tells of its places in another way.
        known = name in PARTS | KEPT | ASIDE or not first
        if not known or not head <= length <= len(video) - at:
            raise ValueError
        part = video[at : at + length]
        if name in PARTS:
            yield part[:head]
            yield from video_parts(part[head:], first=False)
        elif name in KEPT:
            yield part
        else:
            yield bytes(part[:4]) + EMPTY + bytes(part[8:head]) + bytes(length - head)
        at += length


def clean_mp4(video: bytes) -> bytes:
    return b"".join(video_parts(memoryview(video)))


def clean_glb(shape: bytes) -> bytes:
    """The description comes first, in JSON, and what somebody adds to it is its `extras`."""
    end = 20 + int.from_bytes(shape[12:16], "little")
    if shape[16:20] != b"JSON":
        raise ValueError
    told = json.loads(
        shape[20:end], object_hook=lambda part: {name: part[name] for name in part if name != "extras"}
    )
    content = json.dumps(told, separators=(",", ":")).encode()
    content += b" " * (-len(content) % 4)
    length = len(shape) - end + 20 + len(content)
    sizes = length.to_bytes(4, "little") + len(content).to_bytes(4, "little")
    return b"".join([shape[:8], sizes, b"JSON", content, memoryview(shape)[end:]])


def without_words(content: bytes) -> bytes:
    """The file without the parts that hold words. One of another form is refused: it may have them."""
    forms = ((PNG, 0, clean_png), (FLAC, 0, clean_flac), (MP4, 4, clean_mp4), (GLB, 0, clean_glb))
    for beginning, place, clean in forms:
        if content.startswith(beginning, place):
            with suppress(IndexError, ValueError):
                return clean(content)
    raise EngineError(text("comfyui.other_form"))
