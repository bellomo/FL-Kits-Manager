"""A whole kit as on a poster: the shirt, with the shorts and the socks beside it, on made-up models (no game data)."""

from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from fake_shirt import lower_meshes
from flkm.fantasy import cloth
from flkm.photokit import fm, models
from flkm.posters import whole
from test_posters_shirt import RED, STRIP, YELLOW, files  # noqa: F401 (a fixture)

GREEN, PINK = (0, 200, 0), (220, 0, 220)


@pytest.fixture
def game(files, monkeypatch):  # noqa: F811
    asked = []
    shorts, socks = lower_meshes()
    monkeypatch.setattr(whole, "SIZE", 120)

    def meshes(game, kit_models, roles):
        asked.append((kit_models.shorts, *roles))
        return {models.SHORTS: shorts, models.SOCKS_PART: socks}

    monkeypatch.setattr(models, "meshes", meshes)
    readied = []
    monkeypatch.setattr(cloth, "ready", readied.append)

    class Game:
        find = staticmethod(files.find)

    game = Game()
    game.asked, game.readied = asked, readied
    return game


def texture(size=fm.TEXELS):
    """a red shirt with a yellow collar, green shorts, pink socks (where fake_shirt.lower_meshes has them)"""
    im = Image.new("RGB", (fm.TEXELS, fm.TEXELS), RED)
    im.paste(YELLOW, STRIP)
    for u0, u1, v0, v1, colour in (
        (0, 0.33, 0.59, 1, GREEN),
        (0.67, 1, 0.59, 1, GREEN),
        (0, 0.19, 0.3, 0.57, PINK),
        (0.81, 1, 0.3, 0.57, PINK),
    ):
        im.paste(colour, tuple(round(v * fm.TEXELS) for v in (u0, v0, u1, v1)))
    return im.resize((size, size), Image.NEAREST)


def columns_and_rows(picture, colour):
    a, on = np.asarray(picture.convert("RGB")).astype(int), np.array(colour) > 0
    rows, columns = np.nonzero((a[..., on].min(-1) > 90) & (a[..., ~on].max(-1) < 60))
    assert len(rows)
    return columns, rows


@pytest.mark.parametrize("size", [1024, 2048])
def test_the_shorts_and_the_socks_are_beside_the_shirt(game, home, size):
    picture = whole.picture(game, texture(size), 200, models.KitModels(collar=12, shorts=3))
    assert picture.mode == "RGB" and picture.height == 200 < picture.width
    red, green, pink = (columns_and_rows(picture, c) for c in ((1, 0, 0), GREEN, PINK))
    assert red[0].max() < min(green[0].min(), pink[0].min())
    assert green[1].max() < pink[1].min()
    assert (3, models.SHORTS) in game.asked and (home / "collars" / "12.npz").is_file()
    whole.picture(game, texture(size), 200, models.KitModels(collar=12, shorts=3))
    assert game.readied == [game]  # the cloth is needed only to measure a collar, once


def test_a_kit_without_models_of_its_own_wears_the_usual_ones(game, home):
    whole.picture(game, texture(1024), 100)
    assert (1, models.SHORTS) in game.asked and [f.name for f in (home / "collars").iterdir()] == ["1.npz"]


def test_a_kit_of_the_game_has_the_collar_the_game_gives_it(tmp_path, monkeypatch):
    monkeypatch.setattr(whole.shirts, "game_collars", lambda game: {(186, "p1"): 40})
    game = object()
    own = SimpleNamespace(team_id=186, slot="p1", file=None)
    assert whole.models_of(game, own).collar == 40
    assert whole.models_of(game, SimpleNamespace(team_id=186, slot="p2", file=None)).collar == 1
    (tmp_path / "config.txt").write_text("Collar=7\nShortsModel=2\n", encoding="utf-8")
    kit = SimpleNamespace(team_id=186, slot="p1", file=tmp_path / "u186p1.ftex")
    assert whole.models_of(game, kit) == models.KitModels(collar=7, shorts=2)
