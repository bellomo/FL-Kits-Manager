"""The colour of a kit's numbers and names: the fonts of a kitserver kit coloured again when their numbers would not
be readable on the kit's new texture (on the back or on the shorts)."""

import numpy as np
import pytest
from PIL import Image

from flkm.game import ftex, ftex_write
from flkm.photokit import numbers

WHITE, NAVY, YELLOW, RED = (245, 245, 245), (20, 30, 90), (240, 210, 20), (200, 30, 40)


def kit(back=WHITE, shorts=WHITE, rest=WHITE, size=64):
    """a texture: the back's number area, the shorts and the rest in a colour each"""
    tex = np.zeros((size, size, 3), float) + rest
    for (y0, y1), (x0, x1) in [numbers.BACK, *numbers.SHORTS]:
        part = shorts if (y0, y1) != numbers.BACK[0] else back
        tex[round(y0 * size) : round(y1 * size), round(x0 * size) : round(x1 * size)] = part
    return tex


def font(colour=(230, 230, 230)):
    """a font strip: a glyph in colour on transparent"""
    strip = Image.new("RGBA", (64, 16), (*colour, 0))
    strip.paste((*colour, 255), (8, 2, 24, 14))
    return ftex_write.encode_strip(strip)


def two_tone_font():
    """a font whose glyph is grey with a thin white edge along its top (as some of the game's fonts)"""
    strip = Image.new("RGBA", (64, 16), (0, 0, 0, 0))
    strip.paste((130, 130, 130, 255), (8, 2, 56, 14))
    strip.paste((230, 230, 230, 255), (8, 2, 56, 3))
    return ftex_write.encode_strip(strip)


def kit_folder(tmp_path, names=("u1p1_back", "u1p1_leg", "u1p1_name"), config=True):
    keys = ("BackNumbersFile", "LegNumbersFile", "NameFontFile")
    if config:
        lines = ["KitFile=u1p1", *(f"{k}={n}" for k, n in zip(keys, names)), "ChestNumbersFile="]
        (tmp_path / "config.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for n in names:
        (tmp_path / f"{n}.ftex").write_bytes(font())
    return tmp_path


def test_white_numbers_on_a_white_kit_become_dark():
    new = numbers.choose(kit(), np.array(WHITE), "back")
    assert new is not None and numbers.readable(kit(), new, "back") >= numbers.MIN_CONTRAST
    assert max(new) < 60


def test_numbers_that_read_stay():
    assert numbers.choose(kit(NAVY, NAVY), np.array(WHITE), "back") is None
    assert numbers.choose(kit(NAVY, NAVY), np.array(WHITE), "shorts") is None


def test_the_back_and_the_shorts_each_have_their_colour():
    tex = kit(back=RED, shorts=WHITE, rest=RED)  # white reads on the red back, not on the white shorts
    assert numbers.choose(tex, np.array(WHITE), "back") is None
    new = numbers.choose(tex, np.array(WHITE), "shorts")
    assert numbers.readable(tex, new, "shorts") >= numbers.GOOD


def test_a_colour_of_the_kit_that_reads_well_is_used():
    tex = kit(back=NAVY, shorts=NAVY, rest=YELLOW)  # navy and yellow kit, navy numbers
    assert tuple(numbers.choose(tex, np.array(NAVY), "back")) == pytest.approx(YELLOW, abs=6)


def test_nothing_changes_when_no_colour_reads_better():
    tex = kit(back=(128, 128, 128))  # mid grey: black is the best and the numbers are black
    assert numbers.choose(tex, np.array((0, 0, 0)), "back") is None


def test_the_colour_of_a_font_is_its_glyphs():
    image = ftex.to_image(ftex.parse(font((200, 40, 40))))
    assert tuple(numbers.font_colour(image)) == pytest.approx((200, 40, 40), abs=8)
    assert numbers.font_colour(Image.new("RGBA", (8, 8))) is None  # no glyph


def test_a_font_coloured_again_keeps_its_glyphs():
    out = ftex.parse(numbers.recolour(font(), np.array(NAVY)))
    image = ftex.to_image(out)
    assert (out.width, out.height) == (64, 16)
    assert image.getpixel((40, 8))[3] == 0 and tuple(numbers.font_colour(image)) == pytest.approx(NAVY, abs=8)


def test_a_two_tone_font_is_its_fill_and_its_fill_takes_the_colour():
    image = ftex.to_image(ftex.parse(two_tone_font()))
    assert tuple(numbers.font_colour(image)) == pytest.approx((130, 130, 130), abs=8)  # not its thin edge
    out = ftex.to_image(ftex.parse(numbers.recolour(two_tone_font(), np.array(YELLOW))))
    assert out.getpixel((30, 9))[:3] == pytest.approx(YELLOW, abs=10)
    assert tuple(numbers.font_colour(out)) == pytest.approx(YELLOW, abs=10)


def test_the_fonts_of_a_kit_coloured_again(tmp_path):
    folder = kit_folder(tmp_path)
    fonts = numbers.kit_fonts(folder, kit())
    assert set(fonts) == {"u1p1_back.ftex", "u1p1_leg.ftex", "u1p1_name.ftex"}
    colour = numbers.font_colour(ftex.to_image(ftex.parse(fonts["u1p1_leg.ftex"])))
    assert max(colour) < 60
    assert numbers.kit_fonts(folder, kit(NAVY, NAVY)) == {}  # white numbers read: the fonts stay
    assert set(numbers.kit_fonts(folder, kit(back=NAVY))) == {"u1p1_leg.ftex"}  # only the shorts' numbers


def test_a_kit_without_fonts_keeps_them(tmp_path):
    (tmp_path / "a").mkdir()
    assert numbers.kit_fonts(kit_folder(tmp_path / "a", config=False), kit()) == {}  # no config.txt
    folder = tmp_path / "b"
    folder.mkdir()
    (folder / "config.txt").write_text("KitFile=u1p1\nBackNumbersFile=\nLegNumbersFile=u1p1_gone\n", encoding="utf-8")
    assert numbers.kit_fonts(folder, kit()) == {}  # none named, or named and not there


def test_a_texture_read_from_a_png_or_an_ftex(tmp_path):
    png = tmp_path / "home.png"
    Image.new("RGB", (8, 8), NAVY).save(png)
    tex = tmp_path / "texture.ftex"
    tex.write_bytes(ftex_write.encode(Image.new("RGBA", (8, 8), (*NAVY, 0))))
    assert numbers.texture_rgb(png)[4, 4].tolist() == list(NAVY)
    assert numbers.texture_rgb(tex)[4, 4] == pytest.approx(NAVY, abs=8)


def test_a_black_font_takes_the_new_colour():
    image = ftex.to_image(ftex.parse(numbers.recolour(font((0, 0, 0)), np.array(YELLOW))))
    assert tuple(numbers.font_colour(image)) == pytest.approx(YELLOW, abs=8)
