"""Kit pictures in the app's three views: the mannequin (the game's models wearing the kit), the
poster and the texture."""

from PIL import Image

from flkm import mannequin, render
from flkm.photokit.models import KitModels
from flkm.posters import whole
from test_mannequin import meshes, texture


def test_texture_view_is_the_texture_square():
    t = texture(64).convert("RGBA")
    out = render.picture(t, "texture", 32)
    assert out.size == (32, 32) and out.mode == "RGB"
    assert out.tobytes() == render.texture(t, 32).tobytes()


def test_mannequin_view_is_the_kit_worn(monkeypatch):
    m = mannequin.Mannequin(meshes(), size=120)
    monkeypatch.setattr(mannequin, "_current", (None, m))
    out = render.picture(texture(64), "mannequin", 60)
    expected = m.picture(texture(64))
    assert out.height == 60 and out.width == round(expected.width * 60 / expected.height)


def test_mannequin_view_without_the_game_models_is_the_texture():
    assert render.picture(texture(64), "mannequin", 40).tobytes() == render.texture(texture(64), 40).tobytes()


def test_poster_view_is_the_kit_as_on_a_poster(monkeypatch):
    asked, game, drawn = [], object(), Image.new("RGB", (90, 60))
    monkeypatch.setattr(mannequin, "_current", (None, mannequin.Mannequin(meshes(), size=120)))
    monkeypatch.setattr(mannequin, "_game", game)
    monkeypatch.setattr(whole, "picture", lambda *a: asked.append(a) or drawn)
    t, worn = texture(64), KitModels(collar=12)
    assert render.picture(t, "poster", 60, worn) is drawn and asked == [(game, t, 60, worn)]


def test_poster_view_without_the_game_models_is_the_texture():
    assert render.picture(texture(64), "poster", 40).tobytes() == render.texture(texture(64), 40).tobytes()


def test_views():
    assert render.VIEWS == ("mannequin", "poster", "texture")
    assert isinstance(render.texture(Image.new("L", (8, 8)), 4), Image.Image)
