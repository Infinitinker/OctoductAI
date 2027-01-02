"""tools/draw_icon.py: the shape of the badge, and the picture in the repository."""

from draw_icon import MIDDLE, PNG, SAVED_SIZE, SIZE, draw_icon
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


def test_the_picture_in_the_repository_has_its_size_and_a_clear_background() -> None:
    with Image.open(PNG) as picture:
        assert (picture.size, picture.mode) == ((SAVED_SIZE, SAVED_SIZE), "RGBA")
        assert picture.getpixel((0, 0)) == (0, 0, 0, 0)
