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
    out, plain = (render.picture(texture(64), "mannequin", 60, plain=p) for p in (False, True))
    expected = m.picture(texture(64))
    assert out.size == plain.size == (round(expected.width * 60 / expected.height), 60)
    assert out.mode == plain.mode == "RGB"
    # on the posters' stadium; plain, for a picture Claude reads, on light grey
    assert plain.getpixel((0, 0)) == mannequin.BACKGROUND and sum(out.getpixel((0, 0))) < 250
    middle = plain.getpixel((out.width // 6, 20))
    assert middle in {(200, 0, 0), (0, 0, 200), (0, 160, 0), (230, 200, 0)}
    assert all(abs(a - b) < 6 for a, b in zip(middle, out.getpixel((out.width // 6, 20))))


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
