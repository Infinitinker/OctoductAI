"""sound: a WAV as an engine sends it while it makes it, and how long a recording takes."""

import struct
from decimal import Decimal

import pytest

from octoductai.asking.sound import as_wav, seconds_of, with_its_length

FORM = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, 24000, 48000, 2, 16)
# A part of an odd length, and the byte that makes it even.
NOTE = b"LIST" + struct.pack("<I", 3) + b"abc\0"
# After the name and the header of the first part: ten bytes, then the rate, 8 other bits and the length.
FLAC = b"fLaC\0\0\0\x22" + bytes(10) + (44100 << 44 | 88200).to_bytes(8, "big") + bytes(16)
UNTOLD = b"fLaC\0\0\0\x22" + bytes(10) + (44100 << 44).to_bytes(8, "big") + bytes(16)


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


@pytest.mark.parametrize(
    ("recording", "seconds"),
    [
        (FLAC, Decimal(2)),
        (UNTOLD, None),
        (as_wav(bytes(48000), {}), Decimal(1)),
        (as_wav(bytes(48000), {"content-type": "audio/pcm;rate=8000;channels=2"}), Decimal("1.5")),
        (b"ID3\x03" + bytes(60), None),
    ],
)
def test_a_recording_that_tells_its_length(recording: bytes, seconds: Decimal | None) -> None:
    assert seconds_of(recording) == seconds
