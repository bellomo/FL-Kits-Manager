"""What the posters are drawn with."""

import numpy as np
from PIL import Image, ImageFont

from fake_posters import has
from flkm.posters import art


def test_a_missing_font_of_windows_is_replaced(monkeypatch):
    monkeypatch.setattr(art, "BOLD", "no such font.ttf")
    assert art.font(30).getlength("Team") > 0


def test_the_bold_font_is_condensed_where_there_is_bahnschrift(monkeypatch):
    chosen = []

    class Bahnschrift:
        path = r"C:\WINDOWS\fonts\bahnschrift.ttf"
        set_variation_by_name = staticmethod(chosen.append)

    monkeypatch.setattr(ImageFont, "truetype", lambda file, size: Bahnschrift())
    art.font(30)
    assert chosen == ["Bold Condensed"]


def test_a_long_text_gets_a_smaller_font():
    long = "A very long name of a football club indeed"
    assert art.fitted(long, 300, 60).getlength(long) < art.font(60).getlength(long)
    assert art.fitted("A", 300, 60).size == 60


def test_words_go_on_a_new_line_when_they_do_not_fit():
    f = art.font(20)
    lines = art.wrap("one two three four", f, f.getlength("one two "))
    assert len(lines) > 1 and " ".join(lines) == "one two three four"
    assert art.wrap("unbreakable", f, 1) == ["unbreakable"]


def test_a_dark_logo_gets_a_light_halo_and_a_light_one_does_not():
    logo = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
    logo.paste((10, 10, 10, 255), (20, 20, 60, 60))
    assert art.lit(logo, 10).size == (100, 100)
    logo.paste((255, 255, 255, 255), (20, 20, 60, 60))
    assert art.lit(logo, 10) is logo
    empty = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    assert art.lit(empty, 10) is empty


def test_a_logo_is_cropped_and_fits():
    logo = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    logo.paste((255, 0, 0, 255), (10, 40, 90, 60))
    assert art.cropped(logo, 50, 40).size == (40, 10)


def test_the_banner_has_the_logo_only_when_there_is_one():
    red, items = (250, 0, 0), [("FIRST", "SECOND")]
    left = (40, art.H - art.FOOT, 300, art.H)
    for emblem in (None, Image.new("RGBA", (50, 50), (*red, 255))):
        canvas = art.background().copy()
        art.footer(canvas, "Šerie Ž", "Italy", emblem, items)
        assert has(canvas, red, left) == bool(emblem)
        assert has(canvas, art.LIME, (1100, art.H - art.FOOT + 10, 1300, art.H))


def test_a_high_title_is_made_smaller(monkeypatch):
    sizes, title = [], art.title
    monkeypatch.setattr(
        art, "title", lambda text, width, size: sizes.append(size) or title(text, 100 * width, size * 2)
    )
    art.footer(art.background().copy(), "Liga", "Peru", None, [])
    assert sizes == [90, 72]


def test_a_shadow_darkens_what_is_beside_the_picture():
    canvas = Image.new("RGB", (100, 100), "white")
    art.paste(canvas, Image.new("RGBA", (20, 20), (255, 0, 0, 255)), 50, 50, 4)
    a = np.asarray(canvas)
    assert tuple(a[50, 50]) == (255, 0, 0) and a[62, 62].max() < 255 and tuple(a[5, 5]) == (255, 255, 255)
