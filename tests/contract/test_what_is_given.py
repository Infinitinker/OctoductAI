"""prompts, decisions and costs: what no caller can give a job, whichever way it comes in."""

from collections.abc import Callable
from decimal import Decimal

import pytest

from octoductai.contract.decisions import Question
from octoductai.contract.errors import WrongInputError
from octoductai.contract.prompts import PICTURE, SOUND, VIDEO, Prompt, WorkPrompt, kind_of
from octoductai.contract.provider import IMAGE
from octoductai.costs import Limit

PNG = b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize(
    ("made", "problem"),
    [
        (lambda: Prompt(" \n"), "the text is empty"),
        (lambda: Prompt("Hi", system=" "), "the text is empty"),
        (lambda: Prompt("half of a pair: \ud83d"), "not in UTF-8"),
        (lambda: Prompt("Hi", images=[PNG, b"GIF89a"]), "no PNG, JPEG or WebP"),
        (lambda: WorkPrompt(IMAGE, " "), "the text is empty"),
        (lambda: WorkPrompt(IMAGE, "a boat", [PNG, b""]), "no picture, video or sound"),
        (lambda: Question("wet", " "), "`wet` cannot be asked"),
        (lambda: Question("now", "What?", {"go": None}), "two or more different options"),
        (lambda: Question("now", "What?", {"go": None, "wait": None}, ["low", "high"]), "at most one"),
        (lambda: Question("how", "How much?", levels=["low"]), "from 2 to 10"),
        (lambda: Question("how", "How much?", levels=["low", "low"]), "different levels"),
        (lambda: Limit(tokens=-1), "from 1 token up"),
        (lambda: Limit(Decimal(-1)), "from 0 dollars up"),
    ],
)
def test_it_is_refused_with_what_is_wrong(made: Callable[[], object], problem: str) -> None:
    with pytest.raises(WrongInputError, match=problem):
        made()


@pytest.mark.parametrize(
    ("content", "kind"),
    [
        (PNG, PICTURE),
        (b"\xff\xd8\xff\xe0", PICTURE),
        (b"RIFF\0\0\0\0WEBPVP8 ", PICTURE),
        (b"RIFF\0\0\0\0WAVEfmt ", SOUND),
        (b"RIFF\0\0\0\0AVI LIST", None),
        (b"\0\0\0\x20ftypisom", VIDEO),
        (b"\0\0\0\x14ftypqt  ", VIDEO),
        (b"\x1a\x45\xdf\xa3webm", VIDEO),
        (b"\0\0\0\x20ftypM4A ", SOUND),
        # A recording that begins as a video.
        (b"\0\0\0\x20ftypisom and hdlr\0\0\0\0\0\0\0\0soun", SOUND),
        (b"\0\0\0\x20ftypisom hdlr\0\0\0\0\0\0\0\0soun hdlr\0\0\0\0\0\0\0\0vide", VIDEO),
        # The same beginning, for a picture that no model reads.
        (b"\0\0\0\x20ftypavif", None),
        (b"\0\0\0\x20ftypheic", None),
        (b"ID3\x04", SOUND),
        (b"\xff\xfb\x90", SOUND),
        (b"fLaC", SOUND),
        (b"OggS", SOUND),
        (b"%PDF", None),
    ],
)
def test_a_file_is_known_by_how_it_begins(content: bytes, kind: str | None) -> None:
    assert kind_of(content) == kind


def test_a_picture_goes_with_its_kind() -> None:
    [_, message] = Prompt("Hi", "Be kind", [PNG]).messages()
    assert message["content"] == [
        {"type": "text", "text": "Hi"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}},
    ]
