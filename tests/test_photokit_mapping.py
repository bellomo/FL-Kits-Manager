"""A kit's shirt from its photos by pixel mapping, on a small fake shirt model photographed wearing a known texture:
the torso comes back from the photo, the plain back, sleeves and long sleeves take the kit's main colour, the number
the other one; and the helpers that decide which photo pixels are trusted."""

import numpy as np
import pytest
from PIL import Image

import fake_shirt
from conftest import build_fmdl
from flkm.game.files import GameFiles
from flkm.photokit import mapping, models, uvraster

N = 256
RED, WHITE, BLUE = (200, 30, 40), (250, 250, 250), (30, 60, 200)


@pytest.fixture(autouse=True)
def small(monkeypatch):
    """a 256 texture and view: fast, and big enough for the fake model"""
    monkeypatch.setattr(uvraster, "TEX", N)
    monkeypatch.setattr(mapping, "VIEW", N)


def striped():
    """red and white stripes 8 texels wide on the torso front and the sleeves; the top half (torso back) blue"""
    tex = np.zeros((N, N, 3), np.uint8)
    tex[:] = RED
    tex[:, (np.arange(N) // 8) % 2 == 0] = WHITE
    tex[: N // 2] = BLUE
    return tex


@pytest.fixture
def photos(monkeypatch):
    """photos(views, meshes) -> {view: photo of the fake model wearing striped()}; the cutout gives back the true
    mask of each photo"""
    masks = {}

    def prepare(img, sess):
        assert sess == "session"
        return img, masks[id(img)], {"mask": "test"}

    monkeypatch.setattr(mapping.cutout, "prepare", prepare)

    def make(views=("front",), meshes=None):
        out = {}
        for view in views:
            img, mask = fake_shirt.photo(striped(), view, meshes=meshes)
            masks[id(img)] = mask
            out[view] = img
        return out

    return make


def close(a, b, tol=12):
    return a is not None and np.abs(np.asarray(a, float) - b).max() <= tol


def area(u0, u1, v0, v1):
    m = np.zeros((N, N), bool)
    m[int(v0 * N) : int(v1 * N), int(u0 * N) : int(u1 * N)] = True
    return m


CHEST = area(0.4, 0.6, 0.6, 0.85)  # the torso front, away from its edges
BACK = area(0.4, 0.6, 0.15, 0.45)  # the torso back
SLEEVE = area(0.68, 0.78, 0.52, 0.6)  # the right sleeve's front
LONG = area(0.05, 0.25, 0.08, 0.25)  # a long sleeve
CUFF = area(0.05, 0.15, 0.605, 0.615)  # the long sleeves' cuff band (where no short sleeve shares it)
OUTSIDE = area(0.85, 0.95, 0.05, 0.3)  # no model there


def test_the_torso_front_comes_from_the_photo(photos):
    s = mapping.shirt(fake_shirt.meshes(), photos(), None, "session")
    tex = striped()
    right = np.abs(s.texture.astype(int) - tex).max(-1)[CHEST] < 40
    assert right.mean() > 0.9
    assert s.texture.shape == (N, N, 3) and s.texture.dtype == np.uint8


def test_main_and_number_colours_from_the_torso_front(photos):
    s = mapping.shirt(fake_shirt.meshes(), photos(), None, "session")
    assert close(s.main, WHITE) and close(s.number, RED)  # striped: the lighter stripe colour, the darker one


def test_without_a_back_photo_the_back_is_plain(photos):
    s = mapping.shirt(fake_shirt.meshes(), photos(), None, "session")
    assert close(s.texture[BACK], WHITE, 3)


def test_the_back_comes_from_its_photo(photos):
    s = mapping.shirt(fake_shirt.meshes(), photos(("front", "back")), None, "session")
    assert close(s.texture[BACK], BLUE, 30)


def test_short_and_long_sleeves_are_plain_in_the_main_colour(photos):
    s = mapping.shirt(fake_shirt.meshes(), photos(), None, "session")
    assert close(s.texture[SLEEVE], WHITE, 3) and close(s.texture[LONG], WHITE, 3)
    assert s.painted[LONG].all()


def test_sleeves_of_another_colour_keep_it(monkeypatch):
    tex = striped()
    tex[N // 2 :, : int(0.35 * N)] = tex[N // 2 :, int(0.65 * N) :] = BLUE  # the sleeves, next to the torso
    img, mask = fake_shirt.photo(tex)
    monkeypatch.setattr(mapping.cutout, "prepare", lambda im, sess: (im, mask, {"mask": "test"}))
    s = mapping.shirt(fake_shirt.meshes(), {"front": img}, None, "session")
    assert close(s.texture[SLEEVE], BLUE, 30) and close(s.texture[LONG], BLUE, 30)
    assert close(s.main, WHITE) and close(s.texture[BACK], WHITE, 3)  # the back stays in the main colour


def test_the_cuff_band_and_the_rest_keep_the_base(photos):
    base = Image.new("RGB", (64, 64), (10, 120, 10))
    s = mapping.shirt(fake_shirt.meshes(), photos(), base, "session")
    assert close(s.texture[CUFF], (10, 120, 10), 0) and close(s.texture[OUTSIDE], (10, 120, 10), 0)
    assert not s.painted[CUFF].any() and not s.painted[OUTSIDE].any()


def test_without_a_base_the_rest_is_black(photos):
    s = mapping.shirt(fake_shirt.meshes(), photos(), None, "session")
    assert not s.texture[OUTSIDE].any()


def test_what_the_cutout_found_is_kept_per_photo(photos):
    s = mapping.shirt(fake_shirt.meshes(), photos(("front", "back")), None, "session")
    assert set(s.photos) == {"front", "back"}
    assert s.photos["front"]["mask"] == "test" and s.photos["front"]["palette"] >= 2


def test_without_the_torso_front_there_are_no_kit_colours(photos):
    """only a back photo: nothing to read the kit's colours from, so nothing is painted plain"""
    s = mapping.shirt(fake_shirt.meshes(), photos(("back",)), None, "session")
    assert s.main is None and s.number is None
    assert not s.painted[LONG].any()
    assert close(s.texture[BACK], BLUE, 30)


def test_a_view_that_shows_one_sleeve_only(photos):
    """the left sleeve's back is missing: the back view has no left sleeve to map"""
    meshes = [
        m for m in fake_shirt.meshes() if not (m.part == "sleeve_short_001" and m.pos[0, 0] < 0 and m.pos[0, 2] < 0)
    ]
    s = mapping.shirt(meshes, photos(("front", "back"), meshes), None, "session")
    assert close(s.texture[BACK], BLUE, 30)


def test_without_the_outline_check(photos, monkeypatch):
    """no edge band: no sample is near the outline, all are kept"""
    monkeypatch.setattr(mapping, "EDGE_FRAC", 0.0)
    s = mapping.shirt(fake_shirt.meshes(), photos(), None, "session")
    assert close(s.main, WHITE)


def test_stripes_stay_where_the_photo_has_them(photos):
    """a sponsor that crosses the stripes does not move them"""
    s = mapping.shirt(fake_shirt.meshes(), photos(), None, "session")
    rows = s.texture[CHEST].reshape(-1, int(CHEST.any(0).sum()), 3).astype(int)
    assert np.abs(rows - np.median(rows, 0)).max(-1).mean() < 12  # every row like the others


# ---- which photo pixels are trusted


def test_a_cut_out_picture_has_no_backdrop():
    assert np.isnan(mapping.backdrop_colour(None, np.zeros((4, 4), bool))).all()


def test_view_weight_drops_grazing_samples():
    nz = np.array([1.0, 0.8, 0.5, 0.3, 0.1])
    w = mapping.view_weight(nz, np.ones(5, bool), graze=0.35)
    assert w[0] > w[1] > w[2] > 0
    assert w[3] == 0 and w[4] == 0


def test_view_weight_zero_outside_the_shirt():
    w = mapping.view_weight(np.array([1.0, 1.0]), np.array([True, False]))
    assert w[0] > 0 and w[1] == 0


def test_edge_band_only_on_sides_and_hem():
    pm = np.zeros((300, 200), bool)
    pm[20:280, 30:170] = True
    band = mapping.edge_band(pm, y_top=80, frac=0.05)  # 5 % of the shirt width = 7 px
    assert band[150, 32] and band[150, 167] and band[277, 100]  # sides, hem
    assert not band[150, 100]  # middle
    assert not band[40, 32] and not band[22, 100]  # above the shoulders: the neck trims are kept
    assert not band[150, 10]  # outside the shirt


def test_edge_band_of_an_empty_mask():
    assert not mapping.edge_band(np.zeros((10, 10), bool), 0).any()
    assert not mapping.sleeve_edge_band(np.zeros((10, 10), bool), []).any()


def test_sleeve_edge_band_keeps_the_cuff():
    pm = np.zeros((300, 300), bool)
    pm[50:250, 50:250] = True
    band = mapping.sleeve_edge_band(pm, [((50.0, 240.0), (150.0, 249.0))], frac=0.05)  # 10 px band
    assert band[100, 52] and band[52, 150]  # the outline elsewhere: not trusted
    assert not band[247, 100]  # the cuff band stays
    assert not band[150, 150]  # inside


def test_backdrop_colour_and_lookalikes():
    img = np.zeros((100, 100, 3))
    img[:] = (70, 112, 76)  # green backdrop
    pm = np.zeros((100, 100), bool)
    pm[20:80, 20:80] = True
    img[pm] = (240, 240, 240)
    bg = mapping.backdrop_colour(img, pm)
    assert np.abs(bg - (70, 112, 76)).max() < 1
    cols = np.array([(72, 110, 80), (240, 240, 240), (150, 175, 158)], float)  # backdrop, shirt, half mix
    assert list(mapping.backdrop_like(cols, bg, shirt=np.array((240, 240, 240.0)))) == [True, False, True]


def test_a_photo_that_is_all_shirt_has_no_backdrop():
    bg = mapping.backdrop_colour(np.zeros((5, 5, 3)), np.ones((5, 5), bool))
    assert np.isnan(bg).all()
    assert not mapping.backdrop_like(np.zeros((3, 3)), bg, np.zeros(3)).any()


def test_sample_bilinear_in_blocks():
    arr = np.arange(4 * 6 * 2, dtype=np.float32).reshape(4, 6, 2)
    px = np.array([0, 1.5, 5, 2, 3])
    py = np.array([0, 0, 3, 1.5, 2])
    out = mapping.sample_bilinear(arr, px, py, width=2)  # 3 blocks, the last one padded
    assert out.shape == (5, 2)
    assert np.allclose(out[0], arr[0, 0]) and np.allclose(out[2], arr[3, 5])
    assert np.allclose(out[1], (arr[0, 1] + arr[0, 2]) / 2)


def test_torso_back_plain_fills_the_unseen_back_only():
    n = 60
    v, u = np.mgrid[0:n, 0:n].astype(float)
    pos = np.dstack([u, v, np.where(u < n / 2, 1.0, -1.0)])  # left columns the front, right ones the back
    torso = np.ones((n, n), bool)
    tex = np.zeros((n, n, 3))
    tex[:, :30] = RED
    got = np.zeros((n, n), bool)
    got[:, :30] = True
    got[:10, 30:] = True  # some back texels seen (from the side): kept
    tex[:10, 30:] = WHITE
    out, g = mapping.torso_back_plain(tex, got, pos, torso, np.array(BLUE, float))
    assert close(out[10:, 30:].reshape(-1, 3), BLUE, 0)
    assert close(out[:10, 30:].reshape(-1, 3), WHITE, 0)
    assert close(out[:, :30].reshape(-1, 3), RED, 0)
    assert g.all() and not got[10:, 30:].any()  # the input is untouched


def test_long_sleeves_leave_their_cuff_band_out():
    m = mapping.long_sleeves(fake_shirt.meshes())
    assert m[LONG].all() and not m[CUFF].any()
    assert mapping.long_sleeves(fake_shirt.meshes(), 64).shape == (64, 64)
    assert not mapping.long_sleeves(fake_shirt.meshes(False)).any()


# ---- the models from the game


def quad():
    return {
        "pos": [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]],
        "uv": [[0, 1], [1, 1], [1, 0], [0, 0]],
        "faces": [[0, 1, 2], [0, 2, 3]],
        "normals": [[0, 0, 1]] * 4,
    }


def game_with_shirt(game, make_cpk, missing=(), broken=()):
    files = {}
    for part in (mapping.SHIRT, mapping.SLEEVE, mapping.COLLAR, mapping.LONG_SLEEVE):
        if part not in missing:
            files[models.KitModels().paths()[part][0]] = b"FMDL broken" if part in broken else build_fmdl([quad()])
    (game / "Data").mkdir(exist_ok=True)
    make_cpk("game/Data/dt35_g4.cpk", files)
    return GameFiles(game)


def test_load_reads_the_shirt_models_from_the_game(game, make_cpk):
    meshes = mapping.load(game_with_shirt(game, make_cpk))
    assert [m.part for m in meshes] == ["shirt_out", "sleeve_short_001", "collar_001", "sleeve_long_001"]


@pytest.mark.parametrize("what", ["missing", "broken"])
def test_load_without_all_the_models(game, make_cpk, what):
    gf = game_with_shirt(game, make_cpk, **{what: ("sleeve_long_001",)})
    assert mapping.load(gf) is None
