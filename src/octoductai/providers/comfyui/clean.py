"""The files that ComfyUI makes, without the words it writes into them: the whole job, with the prompt."""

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


def without_words(content: bytes) -> bytes:
    """The file without the parts that hold words. One of another form is refused: it may have them."""
    for beginning, clean in ((PNG, clean_png), (FLAC, clean_flac)):
        if content.startswith(beginning):
            with suppress(IndexError):
                return clean(content)
    raise EngineError(text("comfyui.other_form"))
