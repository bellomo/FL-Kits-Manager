import numpy as np
import pytest
from fake_cloth import team
from PIL import Image, ImageDraw

from flkm.fantasy import FantasyError, marks
from flkm.fantasy.colour import BLACK, WHITE, hexrgb
from flkm.fantasy.marks import Logos

RED = hexrgb("#c01020")


@pytest.fixture
def logos(tmp_path):
    team(tmp_path)
    return Logos(tmp_path / "nothing", tmp_path / "logos")


def letters(colour, plate=None, size=(400, 120)):
    im = Image.new("RGBA", size, plate or (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for x in range(20, size[0] - 40, 60):
        d.rectangle((x, 20, x + 34, size[1] - 20), fill=colour)
    return im


def add(logos, name, im):
    im.save(logos.folders[1] / "color" / f"{name}.png")


def test_a_logo_from_the_first_folder_that_has_it(logos, tmp_path):
    assert logos.file("bar") == tmp_path / "logos" / "mono" / "bar.png"
    assert logos.open("bar", "color").mode == "RGBA"
    with pytest.raises(FantasyError, match="none.png"):
        logos.open("none")


def test_pictures_letters_and_logos(logos):
    im = Image.new("RGBA", (5, 5))
    assert marks.picture({"image": im}, logos) is im
    assert marks.picture({"logo": "bar"}, logos).size == (300, 90)
    assert marks.picture({"text": "AB"}, logos).width > 50
    assert marks.mark({"logo": "bar"}, logos).width < 300  # without its empty edge


def test_long_names_go_on_two_lines(logos):
    one = marks.mark({"text": "Test Bank"}, logos, stack=True)
    two = marks.mark({"text": "Banco de la Prueba"}, logos, stack=True)
    assert one.width > 3 * one.height and two.width < 3.5 * two.height
    assert marks.mark({"text": "Longsingleword"}, logos, stack=True).width > 4 * two.height


def test_a_long_thin_wordmark_is_written_instead(logos):
    Image.new("RGBA", (900, 60), "white").save(logos.folders[1] / "mono" / "long.png")
    d = {"logo": "long", "name": "Banco de Prueba"}
    assert marks.mark(d, logos, stack=True).height > 100
    assert marks.mark(d | {"name": "Banco"}, logos, stack=True).size == (900, 60)


def test_sizes():
    wide, badge = Image.new("RGBA", (400, 100)), Image.new("RGBA", (100, 100))
    assert marks.fit(wide, 200, 100) == {"w": 200} and marks.fit(badge, 200, 100) == {"h": 100}
    assert marks.fit(wide, 50, 100, turned=True) == {"h": 100}
    (a, b), (c, d) = marks.front_room(wide), marks.front_room(badge)
    assert a > c and b < d


def test_thin_strokes():
    lines = Image.new("RGBA", (440, 100))
    for y in range(0, 100, 12):
        ImageDraw.Draw(lines).line((0, y, 440, y), fill="white", width=2)
    assert marks.thin(lines) and not marks.thin(Image.new("RGBA", (440, 100), "white"))


def test_ink_reads_on_the_cloth():
    red = np.full((20, 20, 3), RED)
    assert marks.ink(red, [RED, WHITE]) == ("#f4f4f2", None)
    assert marks.ink(red, [RED])[0] == "#ffffff"
    two = red.copy()
    two[:, ::2] = 255
    colour, outline = marks.ink(two, [RED])
    assert outline and colour != outline


def test_the_version_that_stands_out_is_taken(logos):
    add(logos, "home", letters((255, 255, 255, 255)))
    add(logos, "away", letters((10, 20, 120, 255)))
    d = {"logo": "home", "variants": ["home", "away"]}
    assert marks.variant({"logo": "x"}, logos, None) == {"logo": "x"}
    on_white = marks.variant(d, logos, np.full((9, 9, 3), 250.0))
    on_blue = marks.variant(d, logos, np.full((9, 9, 3), (10.0, 20, 110)))
    assert (on_white["logo"], on_blue["logo"]) == ("away", "home") and "image" not in on_white


def test_letters_the_cloth_swallows_change_whole(logos):
    im = letters((200, 20, 30, 255))
    ImageDraw.Draw(im).rectangle((20, 20, 54, 100), fill=(250, 250, 250, 255))  # one is white
    add(logos, "red", im)
    d = marks.variant({"logo": "red", "variants": ["red"]}, logos, np.full((9, 9, 3), RED))
    a = np.asarray(d["image"])
    seen = a[a[..., 3] > 200][:, :3]
    assert (seen.min(1) > 230).all()  # all white on red now


def test_a_swallowed_mark_on_light_cloth_becomes_black(logos):
    add(logos, "white", letters((250, 250, 250, 255)))
    d = marks.variant({"logo": "white", "variants": ["white"]}, logos, np.full((9, 9, 3), 245.0))
    a = np.asarray(d["image"])
    assert (a[a[..., 3] > 200][:, :3] < 60).all()


def test_a_printed_box_stays_as_it_is(logos):
    add(logos, "box", letters((200, 20, 30, 255), plate=(210, 25, 35, 255)))
    assert "image" not in marks.variant({"logo": "box", "variants": ["box"]}, logos, np.full((9, 9, 3), RED))


def test_an_empty_version_is_the_last_choice(logos):
    add(logos, "empty", Image.new("RGBA", (50, 50)))
    add(logos, "full", letters((250, 250, 250, 255)))
    d = {"logo": "empty", "variants": ["empty", "full"]}
    assert marks.variant(d, logos, np.full((9, 9, 3), RED))["logo"] == "full"


def readable(im, cloth):
    a = np.asarray(im, np.float32)
    here = np.array(cloth, float)

    def weak(c):
        return np.abs(c - here).sum(-1) < 130

    return marks._readable(a, weak, here)


def test_a_clear_shape_inside_a_swallowed_piece_is_kept():
    im = Image.new("RGBA", (200, 200), (200, 20, 30, 255))
    ImageDraw.Draw(im).ellipse((60, 60, 140, 140), fill=(20, 40, 200, 255))  # blue in the red: stays blue
    a = readable(im, RED)
    assert a[100, 100, 2] == 200 and a[10, 10, :3].min() > 230


def test_a_clear_shape_that_would_melt_lets_the_cloth_through():
    im = Image.new("RGBA", (200, 200), (200, 20, 30, 255))
    ImageDraw.Draw(im).ellipse((60, 60, 140, 140), fill=(250, 250, 250, 255))
    a = readable(im, RED)
    assert a[100, 100, 3] < 10 and a[10, 10, 3] == 255


def test_a_small_swallowed_part_takes_the_pieces_colour():
    im = Image.new("RGBA", (200, 60), (20, 40, 200, 255))
    for x in range(20, 190, 50):
        ImageDraw.Draw(im).line((x, 5, x, 55), fill=(200, 20, 30, 255), width=3)  # thin red lines in the blue
    a = readable(im, RED)
    assert (a[..., :3] == (20, 40, 200)).all()


def test_a_large_swallowed_part_becomes_white_or_black():
    im = Image.new("RGBA", (200, 60), (20, 40, 200, 255))
    ImageDraw.Draw(im).rectangle((10, 10, 60, 50), fill=(200, 20, 30, 255))
    a = readable(im, RED)
    assert a[30, 30, :3].min() > 230 and a[30, 150, 2] == 200


def test_a_plate_whose_writing_would_go_stays_as_on_the_real_shirt():
    im = Image.new("RGBA", (200, 80), (250, 250, 250, 255))
    for x in range(10, 190, 24):
        ImageDraw.Draw(im).rectangle((x, 20, x + 7, 60), fill=(200, 20, 30, 255))  # red writing on a white plate
    a = readable(im, RED)
    assert a[40, 14, 0] == 200 and a[40, 14, 1] == 20


def test_a_faint_piece_is_left_alone():
    im = letters((200, 20, 30, 255))
    ImageDraw.Draw(im).rectangle((350, 50, 380, 60), fill=(200, 20, 30, 120))
    a = readable(im, RED)
    assert a[55, 365, 3] == 120
    assert readable(letters((255, 255, 255, 255)), RED) is None


def test_small_and_hollow_pieces_are_not_plates():
    im = Image.new("RGBA", (300, 200))
    d = ImageDraw.Draw(im)
    d.rectangle((5, 5, 15, 15), fill=(200, 20, 30, 255))
    d.line((40, 5, 40, 190, 290, 190), fill=(200, 20, 30, 255), width=8)
    a = readable(im, RED)
    assert a[10, 10, :3].min() > 230 and a[100, 40, :3].min() > 230


def test_dark_writing_on_dark_cloth_is_white():
    a = readable(letters(tuple(int(v) for v in BLACK) + (255,)), BLACK)
    assert a[60, 30, :3].min() > 230
