"""What a model is asked for, in text and pictures: each prompt is checked as it is made."""

import re
from base64 import b64encode
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from octoductai.contract.errors import WrongInputError
from octoductai.texts import text

# How the files of the pictures that models read begin.
PICTURES = {"png": rb"\x89PNG", "jpeg": rb"\xff\xd8\xff", "webp": rb"RIFF....WEBP"}


def check_text(given: str) -> None:
    """Refuse a text with nothing in it, or with half a character, which no request can hold."""
    try:
        given.encode()
    except UnicodeEncodeError:
        raise WrongInputError(text("given.not_utf8")) from None
    if not given.strip():
        raise WrongInputError(text("given.empty_text"))


def picture_kind(content: bytes) -> str | None:
    """The kind of the picture, by how its file begins; None for one that no model reads."""
    kinds = (kind for kind, beginning in PICTURES.items() if re.match(beginning, content, re.DOTALL))
    return next(kinds, None)


def check_pictures(*pictures: bytes) -> None:
    if not all(map(picture_kind, pictures)):
        raise WrongInputError(text("given.no_picture"))


@dataclass(frozen=True)
class Prompt:
    """What a text model is given: the text, instructions, and pictures, each the whole of its file."""

    text: str
    system: str = ""
    images: Sequence[bytes] = ()
    settings: Mapping[str, str] = field(default_factory=dict)
    """As in `FilePrompt`."""

    def __post_init__(self) -> None:
        """Hold it to what a model can read."""
        check_text(self.text)
        if self.system:
            check_text(self.system)
        check_pictures(*self.images)

    def messages(self) -> list[dict[str, object]]:
        """The prompt in the form of the chats, with each picture in an address of its own."""
        addresses = [
            f"data:image/{picture_kind(image)};base64,{b64encode(image).decode()}" for image in self.images
        ]
        pictures = [{"type": "image_url", "image_url": {"url": address}} for address in addresses]
        content = [{"type": "text", "text": self.text}, *pictures] if pictures else self.text
        sent: list[dict[str, object]] = [{"role": "user", "content": content}]
        return [{"role": "system", "content": self.system}, *sent] if self.system else sent


@dataclass(frozen=True)
class FilePrompt:
    """What files are made from, whatever their kind; what is left out, the model has of its own."""

    kind: str
    """The kind of result, by its name in `provider`."""
    text: str = ""
    files: Sequence[bytes] = ()
    """What the model works from, each the whole of a file."""
    settings: Mapping[str, str] = field(default_factory=dict)
    """The values of the model's settings, as the user writes them: `model_settings` reads them."""

    def __post_init__(self) -> None:
        """Hold it to what a model can read."""
        if self.text:
            check_text(self.text)
        check_pictures(*self.files)
