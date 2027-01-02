"""What a GGUF file says of itself: its fields and its tensors, read from its beginning."""

import mmap
import struct
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

WORD, ARRAY = 8, 9
# How `struct` reads the other types of a field, by the number that the file has for each.
FORMS = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
ALIGNMENT = 32


@dataclass(frozen=True)
class Described:
    """A file that is whole, as far as its size tells."""

    fields: dict[str, object]
    """Of a list only how long it is: those of the words that a model knows have hundreds of thousands."""
    tensors: frozenset[str]


class Reader:
    """Goes through the beginning of a file; one that is too short, or no GGUF, raises."""

    def __init__(self, content: mmap.mmap) -> None:
        self.content = content
        self.at = 0

    def number(self, form: str) -> int:
        """Whatever `struct` reads in this form, which for a count or a place is a whole number."""
        found: int = struct.unpack_from(f"<{form}", self.content, self.at)[0]
        self.at += struct.calcsize(f"<{form}")
        return found

    def skip(self, kind: int) -> None:
        length = self.number("Q") if kind == WORD else struct.calcsize(FORMS[kind])
        self.at += length

    def word(self) -> str:
        begin = self.at + 8
        self.skip(WORD)
        return self.content[begin : self.at].decode()

    def value(self) -> object:
        kind = self.number("I")
        if kind == WORD:
            return self.word()
        if kind != ARRAY:
            return self.number(FORMS[kind])
        kind, length = self.number("I"), self.number("Q")
        if kind == WORD:
            for _ in range(length):
                self.skip(WORD)
        else:
            self.at += length * struct.calcsize(FORMS[kind])
        return length

    def described(self) -> Described | None:
        """What the file says, None when it ends before its last tensor begins."""
        if self.number("I") != int.from_bytes(b"GGUF", "little"):
            return None
        self.number("I")
        tensors, fields = self.number("Q"), self.number("Q")
        told = {self.word(): self.value() for _ in range(fields)}
        places = {}
        for _ in range(tensors):
            name, dimensions = self.word(), self.number("I")
            self.at += dimensions * struct.calcsize("<Q") + struct.calcsize("<I")
            places[name] = self.number("Q")
        alignment = told.get("general.alignment", ALIGNMENT)
        # The first of several files may have none of the tensors.
        last = self.at + alignment + max(places.values()) if places and isinstance(alignment, int) else 0
        if last >= len(self.content):
            return None
        return Described(told, frozenset(places))


def read(path: Path) -> Described | None:
    """What the file says of itself; None for one that is not whole, or that is no GGUF."""
    with (
        suppress(OSError, LookupError, OverflowError, ValueError, struct.error),
        path.open("rb") as file,
        mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as content,
    ):
        return Reader(content).described()
    return None
