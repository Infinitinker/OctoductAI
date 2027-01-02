"""sound: a WAV as an engine sends it while it makes it, with no length in it yet."""

import struct

import pytest

from octoductai.asking.sound import with_its_length

FORM = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, 24000, 48000, 2, 16)
# A part of an odd length, and the byte that makes it even.
NOTE = b"LIST" + struct.pack("<I", 3) + b"abc\0"


def wav(before: bytes, sound: bytes, length: int, whole: int) -> bytes:
    return b"RIFF" + struct.pack("<I", whole) + b"WAVE" + before + b"data" + struct.pack("<I", length) + sound


@pytest.mark.parametrize("before", [FORM, FORM + NOTE])
def test_a_wav_without_an_end_gets_its_real_length(before: bytes) -> None:
    sent = wav(before, b"12345678", 2**32 - 1, 2**32 - 1)
    assert with_its_length(sent) == wav(before, b"12345678", 8, len(sent) - 8)


def test_a_whole_one_stays_as_it_is() -> None:
    for after in (b"", NOTE):
        sent = wav(FORM, b"12345678", 8, 1000) + after
        assert with_its_length(sent) == sent


@pytest.mark.parametrize(
    "sent",
    [b"", b"fLaC", b"RIFF\0\0\0\0WAVE", wav(FORM, b"", 2**32 - 1, 0), wav(FORM, b"", 0, 0), b"{}", FORM],
)
def test_what_has_no_sound_in_it_is_refused(sent: bytes) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - the one error of an answer in another form
        with_its_length(sent)
