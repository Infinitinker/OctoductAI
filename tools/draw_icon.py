"""Draw the icon into `docs/images/icon.png`: a black octopus whose arms are pipes, on a coral badge.

One of the pipes glows: of all the ways that a job could take, the one it takes. Run it from the repository
root after a change to the drawing: python tools/draw_icon.py
"""

import math
from collections.abc import Sequence
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter

type Color = tuple[int, int, int]
type Point = tuple[float, float]
type Box = tuple[float, float, float, float]
"""The left, top, right and bottom edge."""
type Mask = Image.Image
"""Where something is: white there, black elsewhere, and gray where it is half there."""
type Layer = Image.Image
"""A part of the drawing, clear around it."""

PNG = Path("docs/images/icon.png")
SAVED_SIZE = 256
# The drawing is made larger than it is saved, which smooths its edges. The lengths below are in its pixels,
# those of the octopus before `fitted` gives it its size on the badge.
SIZE = 1024
MIDDLE = SIZE / 2

BADGE: Box = (12, 12, 1012, 1012)
RING = (143, 34, 35)
RING_WIDTH = 14
CORAL: tuple[tuple[float, Color], ...] = (
    (0.0, (255, 170, 166)),
    (0.25, (255, 132, 128)),
    (0.6, (255, 94, 91)),
    (1.0, (224, 70, 67)),
)
"""The colors of the badge, each with its share of the way out from where the light falls."""
LIGHT_AT: Point = (452, 352)
LIGHT_REACH = 650
LIGHT_STEPS = 160

OUTLINE = (8, 8, 11)
OUTLINE_WIDTH = 4
RIM = (255, 234, 232)
"""The light along the upper edges."""

HEAD = ((46, 48, 58), (17, 17, 22))
"""The color at the top of a part and the one at its bottom, as for `JOINT` and `FLANGE`."""
DOME: Box = (340, 170, 684, 574)
"""The ellipse whose upper half is the top of the head."""
CHEEK: tuple[Point, ...] = ((684, 372), (684, 472), (635.84, 502), (639.28, 560))
CHIN: tuple[Point, ...] = ((639.28, 560), (598, 680), (426, 680), (384.72, 560))
SHEEN = (120, 124, 146)
SHEEN_AT: Box = (400, 205, 540, 330)
SHEEN_STRENGTH = 0.471

EYES_AT: tuple[Point, ...] = ((438, 430), (586, 430))
EYE = (255, 244, 243)
EYE_RADIUS = 42
EYE_OUTLINE_WIDTH = 9
PUPIL = (12, 12, 16)
PUPIL_RADIUS = 23.52
GLINT = (255, 255, 255)

LIT_ARM: tuple[Point, ...] = ((600, 520), (735, 590), (815, 450), (795, 300))
BACK_ARMS: tuple[tuple[Point, ...], ...] = (
    LIT_ARM,
    ((600, 560), (770, 690), (915, 610), (900, 470)),
    ((580, 570), (690, 800), (890, 810), (826, 650)),
)
FRONT_ARM: tuple[Point, ...] = ((556, 500), (560, 800), (660, 905), (662, 775))
"""The corners of the curve of an arm on the right, from the head to its end; the left is its mirror image."""
FRONT_ARM_ROWS = (560, 624)
"""Where a front arm comes out of the head: nothing of it above the first row, all of it below the second."""

PIPE = (22, 23, 28)
PIPE_WIDTHS = (92, 58)
"""How wide a pipe is at the head and at its end."""
CORE = (70, 72, 86)
"""The lighter middle of a pipe, which makes it look round."""
CORE_SHARE = 0.42
CORE_STRENGTH = 0.55
JOINT = ((92, 95, 110), (44, 46, 56))
JOINT_AT = 0.58
JOINT_RADIUS = 47.7
JOINT_HALF_LENGTH = 9
FLANGE = ((96, 99, 114), (44, 46, 56))
FLANGE_RADIUS = 56.84
FLANGE_HALF_LENGTH = 15
MOUTH = (112, 115, 132)
HOLE = (7, 7, 10)
HOLE_RADIUS = 41.76
GLOW = (255, 196, 40)
GLOW_MIDDLE = (255, 240, 200)
GLOW_STRENGTH = 0.95

CURVE_STEPS = 70
DISCS_A_STEP = 6
SOLID = 150
"""A pixel with more alpha than this is part of the octopus; with less, it is the haze of the glow."""
REACH = 430
"""How far the octopus reaches from its middle: 86% of the radius of the badge."""
SINK = 6
"""How far below the middle of the badge the octopus sits."""
SEARCH_STEPS = 300


class Place(NamedTuple):
    """A point of a pipe, with the angle at which the pipe runs there."""

    at: Point
    angle: float

    def off(self, across: float, along: float) -> Point:
        cos, sin = math.cos(self.angle), math.sin(self.angle)
        return self.at[0] - sin * across + cos * along, self.at[1] + cos * across + sin * along


def between(start: Point, end: Point, share: float) -> Point:
    return start[0] + (end[0] - start[0]) * share, start[1] + (end[1] - start[1]) * share


def mixed(start: Color, end: Color, share: float) -> Color:
    red, green, blue = (int(a + (b - a) * share) for a, b in zip(start, end, strict=True))
    return red, green, blue


def mirrored(points: Sequence[Point]) -> list[Point]:
    return [(SIZE - x, y) for x, y in points]


def curve(corners: Sequence[Point]) -> list[Point]:
    """The points of the Bézier curve with these corners."""
    points = []
    for step in range(CURVE_STEPS + 1):
        left = list(corners)
        while len(left) > 1:
            left = [between(start, end, step / CURVE_STEPS) for start, end in pairwise(left)]
        points += left
    return points


def polygon(points: Sequence[Point]) -> Mask:
    mask = Image.new("L", (SIZE, SIZE))
    ImageDraw.Draw(mask).polygon([(round(x), round(y)) for x, y in points], fill=255)
    return mask


def ellipse(box: Box) -> Mask:
    mask = Image.new("L", (SIZE, SIZE))
    ImageDraw.Draw(mask).ellipse(box, fill=255)
    return mask


def around(point: Point, radius: float) -> Box:
    x, y = point
    return x - radius, y - radius, x + radius, y + radius


def grown(mask: Mask, width: int) -> Mask:
    return mask.filter(ImageFilter.MaxFilter(2 * width + 1))


def weakened(mask: Mask, strength: float) -> Mask:
    return mask.point([int(value * strength) for value in range(256)])


def above(mask: Mask, level: int) -> Mask:
    """White where the mask is lighter than the level, and black elsewhere."""
    return mask.point([255 * (value > level) for value in range(256)])


def rows(mask: Mask) -> tuple[int, int]:
    """The first row that the mask has something in, and the one after its last."""
    _, top, _, bottom = mask.getbbox() or (0, 0, *mask.size)
    return top, bottom


def fade(nothing: float, everything: float) -> Mask:
    """A mask that grows from nothing in one row to everything in another, above it or below."""
    shares = ((row - nothing) / (everything - nothing) for row in range(SIZE))
    column = Image.new("L", (1, SIZE))
    column.putdata([int(255 * min(1.0, max(0.0, share))) for share in shares])
    return column.resize((SIZE, SIZE))


def paint(mask: Mask, fill: Color | Layer) -> Layer:
    """The mask in a color or a picture; where it is half there, it is darker too."""
    layer = Image.new("RGBA", (SIZE, SIZE))
    layer.paste(fill, (0, 0), mask)
    return layer


def shaded(mask: Mask, colors: tuple[Color, Color]) -> Layer:
    """The mask in one color at its top, which turns into the other at its bottom."""
    top, bottom = (Image.new("RGBA", (SIZE, SIZE), color) for color in colors)
    first, last = rows(mask)
    return paint(mask, Image.composite(top, bottom, fade(last, first)))


def rim(mask: Mask, width: int, reach: float = 1.0, strength: float = 1.0) -> Layer:
    """The light on the upper edges of a shape, weaker further down: none below `reach` of its height."""
    edge = ImageChops.subtract(mask, ImageChops.offset(mask, 0, width))
    first, last = rows(mask)
    edge = ImageChops.multiply(edge, fade(first + (last - first) * reach, first))
    return paint(weakened(edge, strength), RIM)


def stacked(layers: Sequence[Layer]) -> Layer:
    """The layers as one, the first at the back."""
    whole = Image.new("RGBA", (SIZE, SIZE))
    for layer in layers:
        whole = Image.alpha_composite(whole, layer)
    return whole


def coral(share: float) -> Color:
    """The color of the badge this share of the way out from the light."""
    (inner, start), (outer, end) = next(pair for pair in pairwise(CORAL) if share <= pair[1][0])
    part = (share - inner) / (outer - inner)
    # The last color comes slowly, so that only the far edge is dark.
    return mixed(start, end, part**2 if outer == 1 else part)


def badge() -> Layer:
    """The background, as a full square."""
    square = Image.new("RGBA", (SIZE, SIZE), coral(1))
    draw = ImageDraw.Draw(square)
    for step in range(LIGHT_STEPS, 0, -1):
        share = step / LIGHT_STEPS
        draw.ellipse(around(LIGHT_AT, int(LIGHT_REACH * share)), fill=coral(share))
    return square.filter(ImageFilter.GaussianBlur(6))


def eye(at: Point) -> list[Layer]:
    """An eye that looks up and to the right."""
    x, y = at[0] + 10.08, at[1] - 8.4
    return [
        paint(ellipse(around(at, EYE_RADIUS + EYE_OUTLINE_WIDTH)), OUTLINE),
        paint(ellipse(around(at, EYE_RADIUS)), EYE),
        paint(ellipse(around((x, y), PUPIL_RADIUS)), PUPIL),
        paint(ellipse((x + 1, y - 16.46, x + 16.93, y + 1)), GLINT),
    ]


def head() -> list[Layer]:
    left, top, right, bottom = DOME
    across, down = (right - left) / 2, (bottom - top) / 2
    angles = (math.radians(degree) for degree in range(180, 361))
    dome = [(left + across * (1 + math.cos(a)), top + down * (1 + math.sin(a))) for a in angles]
    cheek = curve(CHEEK)
    shape = polygon([*dome, *cheek, *curve(CHIN), *reversed(mirrored(cheek))])
    sheen = weakened(ellipse(SHEEN_AT), SHEEN_STRENGTH).filter(ImageFilter.GaussianBlur(34))
    return [
        paint(grown(shape, OUTLINE_WIDTH), OUTLINE),
        shaded(shape, HEAD),
        paint(ImageChops.multiply(sheen, shape), SHEEN),
        rim(shape, 11, reach=0.62),
        *(layer for at in EYES_AT for layer in eye(at)),
    ]


def pipe_width(share: float) -> float:
    """How wide a pipe is this share of the way from the head to its end."""
    start, end = PIPE_WIDTHS
    return start + (end - start) * share


def tube(points: Sequence[Point], thickness: float = 1.0) -> Mask:
    """A pipe along the points, or only this share of its thickness: a row of discs, each a little smaller."""
    mask = Image.new("L", (SIZE, SIZE))
    draw = ImageDraw.Draw(mask)
    for index, (start, end) in enumerate(pairwise(points)):
        for disc in range(DISCS_A_STEP):
            part = disc / DISCS_A_STEP
            radius = pipe_width((index + part) / CURVE_STEPS) * thickness / 2
            draw.ellipse(around(between(start, end, part), radius), fill=255)
    return mask


def pipe(points: Sequence[Point]) -> Layer:
    shape = tube(points)
    core = weakened(tube(points, CORE_SHARE).filter(ImageFilter.GaussianBlur(9)), CORE_STRENGTH)
    return stacked(
        [
            paint(grown(shape, OUTLINE_WIDTH), OUTLINE),
            paint(shape, PIPE),
            paint(ImageChops.multiply(core, shape), CORE),
            rim(shape, 8, reach=1.3),
        ]
    )


def place(points: Sequence[Point], index: int, before: int, after: int) -> Place:
    """The point with this index, where the pipe runs from the point `before` to the one `after`."""
    (x, y), (next_x, next_y) = points[before], points[after]
    return Place(points[index], math.atan2(next_y - y, next_x - x))


def band(at: Place, half_width: float, half_length: float) -> Mask:
    """A flat ring around a pipe, seen from the side."""
    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    return polygon([at.off(across * half_width, along * half_length) for across, along in corners])


def opening(at: Place, radius: float) -> Mask:
    """A round opening across a pipe, half as high as it is wide, since it is seen at an angle."""
    angles = (math.tau * step / 60 for step in range(60))
    return polygon([at.off(radius * math.cos(a), radius / 2 * math.sin(a)) for a in angles])


def fittings(points: Sequence[Point], *, lit: bool) -> list[Layer]:
    """The joint on a pipe, the flange at its end, and what is seen in its mouth."""
    index = int(len(points) * JOINT_AT)
    joint = band(place(points, index, index - 1, index + 1), JOINT_RADIUS, JOINT_HALF_LENGTH)
    end = place(points, -1, -4, -1)
    flange = band(end, FLANGE_RADIUS, FLANGE_HALF_LENGTH)
    front = Place(end.off(0, FLANGE_HALF_LENGTH), end.angle)
    hole = opening(front, HOLE_RADIUS)
    return [
        shaded(joint, JOINT),
        rim(joint, 5, strength=0.8),
        shaded(flange, FLANGE),
        rim(flange, 6),
        paint(opening(front, FLANGE_RADIUS), MOUTH),
        *(glow(hole) if lit else [paint(hole, HOLE)]),
    ]


def glow(hole: Mask) -> list[Layer]:
    """The light that comes out of a pipe, brightest in its middle."""
    haze = weakened(grown(hole, 7).filter(ImageFilter.GaussianBlur(34)), GLOW_STRENGTH)
    middle = hole.filter(ImageFilter.MinFilter(13)).filter(ImageFilter.GaussianBlur(5))
    return [paint(haze, GLOW), paint(hole, GLOW), paint(middle, GLOW_MIDDLE)]


def octopus() -> Layer:
    layers = []
    for corners in BACK_ARMS:
        right = curve(corners)
        for points, lit in ((mirrored(right), False), (right, corners == LIT_ARM)):
            layers += [pipe(points), *fittings(points, lit=lit)]
    layers += head()
    right = curve(FRONT_ARM)
    for points in (mirrored(right), right):
        arm = pipe(points)
        arm.putalpha(ImageChops.multiply(arm.getchannel("A"), fade(*FRONT_ARM_ROWS)))
        layers += [arm, *fittings(points, lit=False)]
    return stacked(layers)


def edges(layer: Layer) -> list[Point]:
    """The first and the last solid point of each row, in the rows of the size at which the icon is saved."""
    small = above(layer.getchannel("A"), SOLID).resize((SAVED_SIZE, SAVED_SIZE))
    # A pixel there is solid when more than half of it is.
    solid = above(small, 127)
    unit = SIZE / SAVED_SIZE
    points = []
    for row in range(SAVED_SIZE):
        box = solid.crop((0, row, SAVED_SIZE, row + 1)).getbbox()
        if box:
            points += [(x * unit, (row + 0.5) * unit) for x in (box[0] + 0.5, box[2] - 0.5)]
    return points


def smallest_circle(points: Sequence[Point]) -> tuple[Point, float]:
    """The middle and the radius of the smallest circle around the points.

    The middle moves toward the point farthest from it, by less each time, until it stands still.
    """
    middle = (MIDDLE, MIDDLE)
    for step in range(SEARCH_STEPS):
        farthest = max(points, key=partial(math.dist, middle))
        middle = between(middle, farthest, 0.1 * 0.97**step)
    return middle, max(math.dist(middle, point) for point in points)


def fitted(layer: Layer) -> Layer:
    """The drawing at its size and place on the badge.

    The smallest circle around what is solid in it gets the radius `REACH`, and its middle comes to the middle
    of the badge, `SINK` lower.
    """
    (x, y), radius = smallest_circle(edges(layer))
    # Pillow asks where each pixel of the new picture comes from, so this is the way back.
    back = radius / REACH
    way = (back, 0, x - MIDDLE * back, 0, back, y - (MIDDLE + SINK) * back)
    return layer.transform(layer.size, Image.Transform.AFFINE, way, Image.Resampling.BICUBIC)


def draw_icon() -> Layer:
    icon = Image.alpha_composite(badge(), fitted(octopus()))
    ImageDraw.Draw(icon).ellipse(BADGE, outline=RING, width=RING_WIDTH)
    icon.putalpha(ellipse(BADGE))
    return icon


def main() -> None:
    draw_icon().resize((SAVED_SIZE, SAVED_SIZE), Image.Resampling.LANCZOS).save(PNG, optimize=True)
    print(f"Wrote {PNG}")


if __name__ == "__main__":
    main()
