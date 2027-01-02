"""tools/draw_icon.py: the shape of the badge, the size of the octopus, and the picture in the repository."""

import math

import pytest
from draw_icon import (
    MIDDLE,
    PNG,
    SAVED_SIZE,
    SINK,
    SIZE,
    draw_icon,
    edges,
    fitted,
    octopus,
    smallest_circle,
)
from PIL import Image


def test_the_icon_is_a_round_badge() -> None:
    alpha = draw_icon().getchannel("A")
    last, middle = SIZE - 1, int(MIDDLE)
    near, far = SIZE // 8, last - SIZE // 8
    # Just outside the circle, where a square with round corners would be filled.
    outside = ((near, near), (far, near), (near, far), (far, far))
    assert [alpha.getpixel(point) for point in outside] == [0] * 4
    # The middle, and a point just inside each of its four sides.
    inside = ((middle, middle), (middle, 20), (middle, last - 20), (20, middle), (last - 20, middle))
    assert [alpha.getpixel(point) for point in inside] == [255] * 5


def test_the_smallest_circle_holds_every_point() -> None:
    # The two ends of a line decide it, and then three corners of a square with a point inside.
    middle, radius = smallest_circle([(400, 500), (600, 500), (500, 510)])
    assert (*middle, radius) == pytest.approx((500, 500, 100), abs=0.5)
    middle, radius = smallest_circle([(300, 300), (500, 300), (300, 500), (350, 350)])
    assert (*middle, radius) == pytest.approx((400, 400, 100 * math.sqrt(2)), abs=0.5)


def test_the_octopus_reaches_86_percent_of_the_way_to_the_edge_of_the_badge() -> None:
    middle, radius = smallest_circle(edges(fitted(octopus())))
    assert radius == pytest.approx(0.86 * 500, abs=2)
    assert middle == pytest.approx((MIDDLE, MIDDLE + SINK), abs=2)


def test_the_picture_in_the_repository_has_its_size_and_a_clear_background() -> None:
    with Image.open(PNG) as picture:
        assert (picture.size, picture.mode) == ((SAVED_SIZE, SAVED_SIZE), "RGBA")
        assert picture.getpixel((0, 0)) == (0, 0, 0, 0)
