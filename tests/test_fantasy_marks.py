import numpy as np
import pytest
from fake_cloth import team
from PIL import Image, ImageDraw

from flkm.fantasy import FantasyError, marks
from flkm.fantasy.colour import WHITE, hexrgb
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


def test_a_version_too_tall_for_its_place_is_a_wrong_cut(logos):
    tall = Image.new("RGBA", (400, 320))  # with a scrap of cloth far from the letters
    tall.paste(letters((255, 255, 255, 255)).resize((400, 40)), (0, 280))
    tall.paste((255, 255, 255, 255), (0, 0, 400, 4))
    add(logos, "home", tall)
    add(logos, "away", letters((10, 20, 120, 255)).resize((400, 40)))
    d = {"logo": "home", "variants": ["home", "away"], "box": [350, 36, 1274]}
    on_blue = np.full((9, 9, 3), (10.0, 20, 110))  # the tall one would stand out most
    assert marks.variant(d, logos, on_blue)["logo"] == "away"
    assert marks.variant(d | {"variants": ["home"]}, logos, on_blue)["logo"] == "home"  # nothing better
    low = d | {"variants": ["away", "low"], "box": [350, 300, 1374]}  # one of three sponsors: as wide as its place
    add(logos, "low", letters((255, 255, 255, 255)).resize((400, 40)))
    assert marks.variant(low, logos, on_blue)["logo"] == "low"


def test_a_users_long_logo_stays_a_logo(logos):
    Image.new("RGBA", (900, 60), "white").save(logos.folders[1] / "mono" / "long.png")
    d = {"logo": "long", "name": "Banco de Prueba", "own": True}
    assert marks.mark(d, logos, stack=True).size == (900, 60)
