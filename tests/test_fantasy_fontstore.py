import json

import numpy as np
import pytest
from fake_real import font, kit, plain
from PIL import Image, ImageDraw

from flkm.fantasy import FantasyError, fontstore
from flkm.game import ftex_write

SMALL = plain().resize((64, 64))


@pytest.fixture
def sources(tmp_path, monkeypatch):
    """three teams' kits, and one that is not in the game"""
    k = tmp_path / "kits"
    fonts = {}
    for n, (team, third) in enumerate({fontstore.PLAIN: False, "RSC Anderlecht Futures": False, "Third": True}.items()):
        d = kit(k / team, n, "p1", SMALL)
        (d / f"u{n}p1_back.ftex").write_bytes(font(size=(2048, 256)))
        fonts[team] = {"file": f"{team}/p1/u{n}p1_back.ftex", "maker": ("", "puma", "")[n], "third": third}
    (k / "Third" / "p1" / "config.txt").unlink()  # numbers without letters: those of the plain one
    fonts["Gone"] = {"file": "Gone/p1/x_back.ftex", "maker": "", "third": False}
    monkeypatch.setattr(fontstore, "table", lambda name: fonts)
    return k, fonts


def test_the_fonts_of_the_users_game(sources, tmp_path):
    k, fonts = sources
    assert fontstore.build(k, tmp_path / "out") == ["Gone"]
    info = fontstore.load(tmp_path / "out")
    assert {v["from"] for v in info.values()} == {fontstore.PLAIN, "RSC Anderlecht Futures", "Third"}
    for key in info:
        with Image.open(tmp_path / "out" / f"{key}_num.png") as im:
            assert im.size == (2048, 256) and len(fontstore.digits(im)) == 10
        with Image.open(tmp_path / "out" / f"{key}_name.png") as im:
            assert im.size == (2048, 512)
        assert 7 <= info[key]["name_size"] <= 13


def test_without_the_kits_there_are_no_fonts(sources, tmp_path):
    k, fonts = sources
    del fonts["Third"]
    with pytest.raises(FantasyError, match="not in this game"):
        fontstore.build(k, tmp_path / "out")
    (k / fontstore.PLAIN / "p1" / "u0p1_name.ftex").unlink()
    with pytest.raises(FantasyError, match="not in this game"):
        fontstore.build(tmp_path / "empty", tmp_path / "out")
    with pytest.raises(FantasyError, match="no fonts in"):
        fontstore.load(tmp_path / "nothing")


def digits(upright=False):
    im = Image.new("L", (256, 2048) if upright else (2048, 256))
    for i in range(10):
        if upright:
            y = round(101.9 + 204.8 * i)
            ImageDraw.Draw(im).rectangle((60, y - 60, 190, y + 20 + 4 * i), fill=255)
        else:
            x = fontstore.CENTRES[i]
            ImageDraw.Draw(im).rectangle((x - 40, 60, x + 40, 160 + 4 * i), fill=255)
    return im


@pytest.mark.parametrize("upright", [False, True])
def test_digits_at_the_same_height_and_place(upright):
    out = np.asarray(fontstore.strip(digits(upright)))
    foot = fontstore.TOP + fontstore.HEIGHT
    for x in fontstore.CENTRES:
        assert out[foot - 3, x] == 255 and out[foot + 2, x] == 0
    with pytest.raises(FantasyError, match="no digit 0"):
        fontstore.digits(Image.new("L", (2048, 256)))


def test_the_small_writing_cut_into_the_digits_is_filled():
    im = fontstore.strip(digits())
    x = fontstore.CENTRES[3]
    ImageDraw.Draw(im).rectangle((x - 10, 215, x + 10, 222), fill=0)
    out = np.asarray(fontstore.without_writing(im))
    assert out[218, x] == 255


def test_letters_of_any_size_without_the_haze_behind_them(tmp_path):
    im = Image.new("RGBA", (1024, 256), (255, 255, 255, 60))
    im.paste((255, 255, 255, 255), (100, 20, 900, 100))
    (tmp_path / "a.ftex").write_bytes(ftex_write.encode_strip(im))
    got, tall = fontstore.letters(tmp_path / "a.ftex")
    assert got.size == (2048, 512) and got.getpixel((5, 5)) == 0 and 150 < tall < 175
    (tmp_path / "b.ftex").write_bytes(ftex_write.encode_strip(Image.new("RGBA", (2048, 512))))
    assert fontstore.letters(tmp_path / "b.ftex")[1] == fontstore.NAME_HEIGHT


INFO = {
    "a": {"maker": "", "third": False},
    "b": {"maker": "puma", "third": False},
    "c": {"maker": "", "third": False},
    "t": {"maker": "", "third": True},
}


def test_each_team_gets_a_font_that_goes_with_its_maker():
    teams = [{"id": i, "league": f"L{i}", "maker": {"logo": "puma"}} for i in range(20)]
    got = fontstore.give(teams, INFO)
    assert [m for m, _ in got.values()].count("b") >= 17
    assert {t for _, t in got.values()} >= {"t", "b"}
    assert got == fontstore.give(teams, INFO) != fontstore.give(teams, INFO, seed=5)


def test_a_league_does_not_repeat_and_a_teams_own_font_wins():
    teams = [{"id": i, "league": "L", "maker": {"text": "Joma"}} for i in range(2)] + [
        {"id": 9, "league": "L", "font": "b"}
    ]
    got = fontstore.give(teams, INFO)
    assert {got[0][0], got[1][0]} == {"a", "c"} and got[9][0] == "b"


def test_the_fonts_are_in_the_app_and_those_cut_by_the_user_win(tmp_path):
    assert fontstore.store(tmp_path) == fontstore.APP
    (tmp_path / "fonts").mkdir()
    assert fontstore.store(tmp_path) == fontstore.APP  # a folder without its list is not whole
    (tmp_path / "fonts" / "fonts.json").write_text("{}")
    assert fontstore.store(tmp_path) == tmp_path / "fonts"


def test_the_app_has_every_font_of_its_table_whole():
    from flkm.fantasy.tables import table

    info = fontstore.load(fontstore.APP)
    assert {v["from"]: (k, v["maker"], v["third"]) for k, v in info.items()} == {
        team: (fontstore.key_of(team), f["maker"], f["third"]) for team, f in table("fonts").items()
    }
    pictures = {f"{key}_{kind}.png" for key in info for kind in ("num", "name")}
    assert {f.name for f in fontstore.APP.glob("*.png")} == pictures
    for key in info:
        with Image.open(fontstore.APP / f"{key}_num.png") as im:
            assert im.size == (2048, 256) and len(fontstore.digits(im)) == 10
        with Image.open(fontstore.APP / f"{key}_name.png") as im:
            assert im.size == (2048, 512)
        assert 7 <= info[key]["name_size"] <= 13
    said = (fontstore.APP / "SOURCES.txt").read_text(encoding="utf-8")
    assert all(f"{key}  {v['from']}" in said for key, v in info.items())


def test_the_apps_table_of_fonts():
    from flkm.fantasy.tables import table

    fonts = table("fonts")
    assert fontstore.PLAIN in fonts and set(fontstore.MARKED) <= set(fonts)
    assert len({fontstore.key_of(t) for t in fonts}) == len(fonts)
    assert json.dumps(fonts) and {v["third"] for v in fonts.values()} == {True, False}
