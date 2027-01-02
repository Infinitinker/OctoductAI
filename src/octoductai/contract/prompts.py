"""What a model is asked for, in text and files: each prompt is checked as it is made."""

import re
from base64 import b64encode
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from octoductai.contract.errors import WrongInputError
from octoductai.texts import text

PICTURE = "picture"
VIDEO = "video"
SOUND = "sound"
PDF = "PDF"
# The kinds of file that models read, and how each of their forms begins.
FORMS = {
    PICTURE: {"png": rb"\x89PNG", "jpeg": rb"\xff\xd8\xff", "webp": rb"RIFF....WEBP"},
    # MP4 and MOV begin as some pictures and sounds do, which name themselves right after that.
    VIDEO: {"mp4": rb"....ftyp(?!avi[fs]|he[iv]|mif1|msf1|M4[AB])", "webm": rb"\x1a\x45\xdf\xa3"},
    SOUND: {
        "flac": rb"fLaC",
        "wav": rb"RIFF....WAVE",
        "mp3": rb"ID3|\xff[\xf2\xf3\xfa\xfb]",
        "m4a": rb"....ftypM4[AB]",
        "ogg": rb"OggS",
    },
    PDF: {"pdf": rb"%PDF-"},
}
# Those that a result other than an answer is made from.
MATERIAL = (PICTURE, VIDEO, SOUND)
# What stands before the kind of a track in an MP4.
TRACK = b"hdlr" + bytes(8)


def check_text(given: str) -> None:
    """Refuse a text with nothing in it, or with half a character, which no request can hold."""
    try:
        given.encode()
    except UnicodeEncodeError:
        raise WrongInputError(text("given.not_utf8")) from None
    if not given.strip():
        raise WrongInputError(text("given.empty_text"))


def form_of(content: bytes, kind: str) -> str | None:
    """The form of a file of this kind, by how it begins; None for one that no model reads.

    Some recorders begin an M4A as a video. Its tracks tell: there is one of sound, and none of pictures.
    """
    only_sound = TRACK + b"soun" in content and TRACK + b"vide" not in content
    if only_sound and re.match(FORMS[VIDEO]["mp4"], content, re.DOTALL):
        return "m4a" if kind == SOUND else None
    forms = (form for form, beginning in FORMS[kind].items() if re.match(beginning, content, re.DOTALL))
    return next(forms, None)


def kind_of(content: bytes) -> str | None:
    """The kind of a file, None for one that no model reads."""
    return next((kind for kind in FORMS if form_of(content, kind)), None)


def by_kind(files: Sequence[bytes]) -> dict[str, list[bytes]]:
    """The files of each kind, in the order they were given."""
    return {kind: [one for one in files if kind_of(one) == kind] for kind in FORMS}


def in_chat(content: bytes) -> dict[str, object]:
    """The file as a part of a message of the chats: whole, and never an address for an engine to fetch."""
    coded = b64encode(content).decode()
    if form := form_of(content, SOUND):
        return {"type": "input_audio", "input_audio": {"data": coded, "format": form}}
    if form := form_of(content, VIDEO):
        return {"type": "video_url", "video_url": {"url": f"data:video/{form};base64,{coded}"}}
    if form := form_of(content, PICTURE):
        return {"type": "image_url", "image_url": {"url": f"data:image/{form};base64,{coded}"}}
    address = f"data:application/pdf;base64,{coded}"
    return {"type": "file", "file": {"filename": "file.pdf", "file_data": address}}


@dataclass(frozen=True)
class Prompt:
    """What a text model is given: the text, instructions, and files to read, each the whole of one."""

    text: str
    system: str = ""
    files: Sequence[bytes] = ()
    settings: Mapping[str, str] = field(default_factory=dict)
    """As in `WorkPrompt`."""

    def __post_init__(self) -> None:
        """Hold it to what a model can read."""
        check_text(self.text)
        if self.system:
            check_text(self.system)
        if not all(map(kind_of, self.files)):
            raise WrongInputError(text("given.no_readable_file"))

    def messages(self) -> list[dict[str, object]]:
        """The prompt in the form of the chats, with its files after the text."""
        files = [in_chat(one) for one in self.files]
        content = [{"type": "text", "text": self.text}, *files] if files else self.text
        sent: list[dict[str, object]] = [{"role": "user", "content": content}]
        return [{"role": "system", "content": self.system}, *sent] if self.system else sent


@dataclass(frozen=True)
class WorkPrompt:
    """What a model makes its result from, whatever the kind, but for the answer to a `Prompt`.

    What is left out, the model has of its own, or does not take.
    """

    kind: str
    """The kind of result, by its name in `provider`."""
    text: str = ""
    files: Sequence[bytes] = ()
    """What the model works from, each the whole of a file."""
    settings: Mapping[str, str] = field(default_factory=dict)
    """The values of the model's settings, as the user writes them: `model_settings` reads them."""
    more: Sequence[str] = ()
    """Further texts, for a kind that gives a result for each. For a ranking, all but the question."""

    def __post_init__(self) -> None:
        """Hold it to what a model can read."""
        for one in self.texts:
            check_text(one)
        if not all(kind_of(one) in MATERIAL for one in self.files):
            raise WrongInputError(text("given.no_known_file"))

    @property
    def texts(self) -> list[str]:
        return [self.text, *self.more] if self.text or self.more else []
