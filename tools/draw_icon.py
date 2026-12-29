"""Draw the icon, a line that a switch leads to one of three ends, into `docs/images/icon.png`.

Run it from the repository root after a change to the drawing: python tools/draw_icon.py
"""

import math
import struct
import zlib
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

type Point = tuple[float, float]
type Color = tuple[float, float, float]
type Pixels = list[bytes]
"""The rows of a picture from the top, four bytes a pixel: red, green, blue, alpha."""

PNG = Path("docs/images/icon.png")
SIZE = 512
# The drawing's own units: the picture is a square this wide.
SIDE = 64.0

VIOLET = ((167, 139, 250), (124, 58, 237))
ORANGE = ((251, 191, 36), (234, 88, 12))
"""The color at the top of the picture and the one at its bottom."""

LINE = 3.6
"""Half the width of a line."""
END = 6.6
"""The radius of the dot at the end of a line."""


class Shape(NamedTuple):
    """The points within `width` of a line through the corners; a line of one corner is a dot."""

    width: float
    colors: tuple[Color, Color]
    corners: tuple[Point, ...]

    def distance(self, point: Point) -> float:
        """How far the point is from the shape's edge: negative inside."""
        parts = pairwise((*self.corners, self.corners[-1]))
        return min(to_line(point, start, end) for start, end in parts) - self.width


def to_line(point: Point, start: Point, end: Point) -> float:
    along = (end[0] - start[0], end[1] - start[1])
    length = along[0] ** 2 + along[1] ** 2
    share = 0.0
    if length:
        share = ((point[0] - start[0]) * along[0] + (point[1] - start[1]) * along[1]) / length
        share = min(1.0, max(0.0, share))
    return math.dist(point, (start[0] + share * along[0], start[1] + share * along[1]))


FORK = (23.0, 32.0)
TOP, MIDDLE, BOTTOM = (55.0, 11.0), (55.0, 32.0), (55.0, 53.0)
SHAPES = (
    Shape(LINE, VIOLET, (FORK, MIDDLE)),
    Shape(END, VIOLET, (MIDDLE,)),
    Shape(LINE, VIOLET, (FORK, (38.0, 53.0), BOTTOM)),
    Shape(END, VIOLET, (BOTTOM,)),
    Shape(LINE, ORANGE, ((5.0, 32.0), FORK, (38.0, 11.0), TOP)),
    Shape(END, ORANGE, (TOP,)),
)
"""The two ways that wait, then the way that is taken, from the back to the front."""


def pixel(x: float, y: float, unit: float) -> bytes:
    """The pixel centered on a point, `unit` wide; its edges are smoothed by how much of it a shape covers."""
    color, alpha = (0.0, 0.0, 0.0), 0.0
    for shape in SHAPES:
        cover = min(1.0, max(0.0, 0.5 - shape.distance((x, y)) / unit))
        if not cover:
            continue
        total = cover + alpha * (1 - cover)
        over = (top + (bottom - top) * y / SIDE for top, bottom in zip(*shape.colors, strict=True))
        red, green, blue = (
            (new * cover + old * alpha * (1 - cover)) / total for new, old in zip(over, color, strict=True)
        )
        color, alpha = (red, green, blue), total
    return bytes(round(value) for value in (*color, alpha * 255))


def draw(size: int) -> Pixels:
    unit = SIDE / size
    places = [(index + 0.5) * unit for index in range(size)]
    return [b"".join(pixel(x, y, unit) for x in places) for y in places]


def png(pixels: Pixels) -> bytes:
    """The picture as a PNG file."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">2I5B", len(pixels), len(pixels), 8, 6, 0, 0, 0)
    rows = b"".join(b"\0" + row for row in pixels)
    parts = chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + parts


def main() -> None:
    PNG.write_bytes(png(draw(SIZE)))
    print(f"Wrote {PNG}")


if __name__ == "__main__":
    main()
