"""A kit's shorts and socks: from their photos (shorts: the flat front mapped onto a flat-lay photo; socks: colours by
height), else plain in the kit's colours with the crest and the maker's logo on the shorts."""

import cv2
import numpy as np
import pytest
from PIL import Image

import fake_shirt
from conftest import build_fmdl
from flkm.game.files import GameFiles
from flkm.photokit import lower, mapping, models, uvraster

N = 256
RED, WHITE, GREY, BLACK, NAVY = (np.array(c) for c in ((200, 30, 40), (250, 250, 250), (225, 225, 225), (20, 20, 20),
                                                       (40, 50, 90)))  # fmt: skip


@pytest.fixture(autouse=True)
def small(monkeypatch):
    monkeypatch.setattr(uvraster, "TEX", N)
    monkeypatch.setattr(mapping, "VIEW", N)


@pytest.fixture
def low():
    return lower.Lower(*fake_shirt.lower_meshes())


@pytest.fixture
def prepared(monkeypatch):
    """the cutout gives back each photo with its true mask: prepared(img, mask) registers one"""
    masks = {}

    def prepare(img, sess):
        return img, masks[id(img)], {}

    monkeypatch.setattr(lower.cutout, "prepare", prepare)

    def add(img, mask):
        masks[id(img)] = mask
        return img

    return add


def close(a, b, tol=12):
    return a is not None and np.abs(np.asarray(a, float) - b).max() <= tol


def share(values, colour, tol=30):
    return float((np.abs(np.asarray(values, float) - colour).max(-1) < tol).mean())


# ---- the models


def test_masks_of_the_shorts_and_the_socks(low):
    sh, so = low.shorts_mask(), low.socks_mask()
    assert sh[int(0.8 * N), int(0.1 * N)] and sh[int(0.8 * N), int(0.9 * N)]
    assert so[int(0.45 * N), int(0.1 * N)] and so[int(0.45 * N), int(0.9 * N)]
    assert not (sh & so).any()


def test_the_flat_front_of_the_shorts(low):
    fl = low.flat_front()
    assert low.flat_front() is fl  # computed once
    assert len(fl["tv"]) == len(fl["U"]) == len(fl["V"]) > 100
    pts, _, _ = lower.shorts_landmarks(fl["mask"])
    assert pts["waist_l"][0] < pts["waist_r"][0] and pts["hem_l"][0] < pts["hem_r"][0]
    ys, xs = np.nonzero(fl["mask"])
    assert np.ptp(xs) > np.ptp(ys)  # unrolled: wider than the worn front (0.4 wide, 0.3 high)


def lower_files(missing=(), broken=()):
    quad = {"pos": [[0, 0, 0], [1, 0, 0], [1, 1, 0]], "uv": [[0, 1], [1, 1], [1, 0]], "faces": [[0, 1, 2]]}
    paths = models.KitModels().paths()
    return {
        paths[k][0]: (b"FMDL broken" if k in broken else build_fmdl([quad]))
        for k in (models.SHORTS, models.SOCKS_PART)
        if k not in missing
    }


def test_load_reads_the_models_from_the_game(game, make_cpk):
    (game / "Data").mkdir()
    make_cpk("game/Data/dt35_g4.cpk", lower_files())
    low = lower.load(GameFiles(game))
    assert [m.part for m in low.shorts] == ["pants_001"] and [m.part for m in low.socks] == ["socks_long"]


@pytest.mark.parametrize("what", ["missing", "broken"])
def test_load_without_the_models(game, make_cpk, what):
    (game / "Data").mkdir()
    make_cpk("game/Data/dt35_g4.cpk", lower_files(**{what: ("socks_long",)}))
    assert lower.load(GameFiles(game)) is None


# ---- shorts


def shorts_poly(w=800, h=700, crotch=0.6):
    """a flat-lay shorts outline (image coordinates, y down): waist, outer sides, leg hems, crotch"""
    x0, x1, y0, y1 = 0.2 * w, 0.8 * w, 0.2 * h, 0.8 * h
    xc = (x0 + x1) / 2
    yc = y0 + crotch * (y1 - y0)
    return np.array(
        [(x0 + 20, y0), (x1 - 20, y0), (x1 + 10, y1), (xc + 15, y1 + 8), (xc, yc), (xc - 15, y1 + 8), (x0 - 10, y1)],
        np.int32,
    )


def poly_mask(poly, w=800, h=700):
    m = np.zeros((h, w), np.uint8)
    cv2.fillPoly(m, [np.asarray(poly, np.int32)], 1)
    return m > 0


def test_shorts_landmarks():
    p = shorts_poly()
    pts, c, idx = lower.shorts_landmarks(poly_mask(p))
    near = lambda a, b, tol=12: np.hypot(*(np.asarray(a) - b)) <= tol  # noqa: E731
    assert near(pts["waist_l"], p[0]) and near(pts["waist_r"], p[1])
    assert near(pts["hem_r"], p[2]) and near(pts["hem_l"], p[6])
    assert near(pts["inner_r"], p[3], 20) and near(pts["inner_l"], p[5], 20)
    assert near(pts["crotch"], p[4], 15)
    assert set(idx) == set(pts)


def test_shorts_landmarks_of_odd_outlines():
    """a wide gap between the legs (nothing in the middle columns below the waist band): the crotch is the highest
    point of the lower part; a triangle (nothing beside the crotch below it): the inner corners are the crotch"""
    arch = [(100, 100), (700, 100), (700, 600), (600, 600), (600, 200), (200, 200), (200, 600), (100, 600)]
    pts, _, _ = lower.shorts_landmarks(poly_mask(arch))
    assert pts["crotch"][1] == 226  # the first row below a quarter of the height
    pts, _, idx = lower.shorts_landmarks(poly_mask([(100, 100), (700, 100), (700, 600)]))
    assert idx["inner_l"] == idx["crotch"] or idx["inner_r"] == idx["crotch"]


def test_shorts_pairs_same_length_and_landmarks_first():
    src, dst, w = lower.shorts_pairs(poly_mask(shorts_poly(crotch=0.3)), poly_mask(shorts_poly(crotch=0.8)), k=10)
    assert src.shape == dst.shape and len(w) == len(src) == 7 + 7 * 10
    assert (w[:7] == lower.W_LAND).sum() == 6 and (w[:7] == lower.W_CROTCH).sum() == 1


def shorts_texture():
    """red shorts with a white band on each leg's front"""
    tex = np.zeros((N, N, 3))
    tex[:] = RED
    tex[int(0.7 * N) : int(0.75 * N)] = WHITE
    return tex


def flat_photo(low, tex):
    """a flat-lay photo of the shorts: the flat front wearing the texture (each pixel the nearest texel), on a grey
    backdrop (and its mask)"""
    from scipy.interpolate import griddata

    fl = low.flat_front()
    m = fl["mask"]
    img = np.empty((N, N, 3), np.uint8)
    img[:] = GREY
    ys, xs = np.nonzero(m)
    img[ys, xs] = griddata(np.c_[fl["U"], fl["V"]], tex[fl["tv"], fl["tu"]], np.c_[xs, ys], method="nearest")
    return Image.fromarray(img), m


def test_shorts_from_a_photo(low, prepared):
    img, m = flat_photo(low, shorts_texture())
    out = lower.shorts_from_photo(low, np.zeros((N, N, 3)), prepared(img, m), "session")
    sh = low.shorts_mask()
    fl = low.flat_front()
    front = np.zeros((N, N), bool)
    front[fl["tv"], fl["tu"]] = True
    band = np.zeros((N, N), bool)
    band[int(0.71 * N) : int(0.74 * N)] = True
    assert share(out[front & band & sh], WHITE) > 0.6  # the band comes from the photo
    assert share(out[sh & ~front], RED, 3) > 0.95  # back and sides: the dominant colour
    assert not out[~sh].any()  # nothing outside the shorts


# ---- socks


def sock_photo():
    """a sock seen from the side: white cuff (top 20 %), red leg, black foot (bottom 15 %)"""
    h, w = 800, 500
    img = np.empty((h, w, 3), np.uint8)
    img[:] = GREY
    m = np.zeros((h, w), bool)
    m[100:700, 180:300] = True  # leg
    m[600:700, 180:400] = True  # foot
    img[m] = RED
    rows = np.arange(h)[:, None]
    img[m & (rows < 220)] = WHITE
    img[m & (rows >= 610)] = BLACK
    return img, m


def test_sock_profile_top_to_bottom():
    img, m = sock_photo()
    prof = lower.sock_profile(img, m, n=100)
    assert prof.shape == (100, 3)
    assert close(prof[5], WHITE, 20) and close(prof[50], RED, 20) and close(prof[97], BLACK, 20)


def test_a_crest_on_the_sock_is_not_a_hoop():
    img, m = sock_photo()
    img[380:440, 215:265] = WHITE  # a crest, about 40 % of the leg width
    prof = lower.sock_profile(img, m, n=100)
    rows = slice(int((380 - 100) / 600 * 100), int((440 - 100) / 600 * 100) + 1)
    assert all(close(p, RED, 25) for p in prof[rows])
    img[300:320, 180:300] = WHITE  # a real hoop: the whole width
    prof = lower.sock_profile(img, m, n=200)
    assert close(prof[int((310 - 100) / 600 * 200)], WHITE, 25)


def test_two_socks_side_by_side_the_left_one_is_read():
    img, m = sock_photo()
    m2 = m.copy()
    m2[100:700, 420:470] = True  # a second sock, all navy
    img[100:700, 420:470] = NAVY
    m2[400:700, 310:313] = True  # and a thin stray strip between them
    prof = lower.sock_profile(img, m2, n=100)
    assert close(prof[50], RED, 20)
    thin = np.zeros_like(m)
    thin[100:200, 100:102] = thin[100:200, 104:106] = True  # only runs too thin to count: the first one
    assert lower.sock_profile(img, thin) is None or lower.sock_profile(img, thin).shape == (lower.SOCK_BINS, 3)


def test_no_sock_profile_without_readable_rows():
    img, m = sock_photo()
    assert lower.sock_profile(img, np.zeros_like(m)) is None
    split = img.copy()
    split[:, :240] = WHITE  # every row: one edge white, the other red or black
    split[:, 240:] = NAVY
    assert lower.sock_profile(split, m) is None


def test_socks_from_a_photo_rings_by_height(low, prepared):
    img, m = sock_photo()
    out = lower.socks_from_photo(low, np.zeros((N, N, 3)), prepared(Image.fromarray(img), m), "session")
    so = low.socks_mask()
    pos, chart = uvraster.texel_positions(low.socks)
    used = (chart > 0) & so
    y = pos[..., 1]
    height = np.where(used, (y[used].max() - y) / np.ptp(y[used]), np.nan)
    assert share(out[used & (height < 0.1)], WHITE) > 0.9
    assert share(out[used & (height > 0.4) & (height < 0.6)], RED) > 0.9
    assert share(out[used & (height > 0.95)], BLACK) > 0.8
    assert out[so].any(-1).all()  # the grown border too
    assert not out[~so].any()


def test_socks_photo_that_cannot_be_read_changes_nothing(low, prepared):
    img, m = sock_photo()
    img[:, :240] = WHITE
    img[:, 240:] = NAVY
    out = lower.socks_from_photo(low, np.full((N, N, 3), 7.0), prepared(Image.fromarray(img), m), "session")
    assert (out == 7).all()


# ---- logos and the whole kit


def logo(colour=(0, 200, 0), w=40, h=20):
    """a solid logo with a transparent border"""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    img.paste(tuple(colour) + (255,), (4, 4, w - 4, h - 4))
    return img


def test_paste_logo_fits_and_centres_it_in_the_box():
    out = lower.paste_logo(np.zeros((2048, 2048, 3)), logo(), (100, 1600, 180, 1680))
    ys, xs = np.nonzero(out.any(-1))
    assert 100 <= xs.min() and xs.max() < 180 and 1600 <= ys.min() and ys.max() < 1680
    assert abs((xs.min() + xs.max()) / 2 - 140) <= 2 and abs((ys.min() + ys.max()) / 2 - 1640) <= 2
    assert close(out[1640, 140], (0, 200, 0), 1)


def test_paste_logo_on_a_smaller_texture_and_in_one_colour():
    out = lower.paste_logo(np.zeros((256, 256, 3)), logo(), (100, 1600, 180, 1680), colour=WHITE)
    ys, xs = np.nonzero(out.any(-1))
    assert 12 <= xs.min() and xs.max() < 23 and 200 <= ys.min() and ys.max() < 210
    assert out[200:210, 12:23].max() > 200  # white, softened at the edges by the scaling


def test_maker_colour_readable_on_the_shorts():
    assert close(lower.maker_colour(NAVY, WHITE), WHITE, 0)  # the kit's lighter colour
    assert close(lower.maker_colour(RED, (210, 40, 50)), WHITE, 10)  # too close: black or white


def shirt(light=WHITE, dark=NAVY):
    tex = np.zeros((N, N, 3), np.uint8)
    tex[:] = 5
    return mapping.Shirt(tex, np.zeros((N, N), bool), light, (1, 2, 3), light, dark, {})


def test_kit_without_shorts_and_socks_photos_is_plain_with_logos(low):
    k = lower.kit(shirt(), low, {}, "session", crest=logo((0, 200, 0)), maker=logo((255, 255, 0)))
    sh, so = low.shorts_mask(), low.socks_mask()
    assert share(k.texture[sh], NAVY, 1) > 0.95 and share(k.texture[so], WHITE, 1) > 0.99
    crest = np.zeros((N, N), bool)
    crest[200:210, 11:22] = True
    maker = np.zeros((N, N), bool)
    maker[200:210, 237:246] = True
    assert k.texture[crest][:, 1].max() > 150 and k.texture[crest][:, 0].max() < 60  # the crest keeps its colours
    assert k.texture[maker].min(-1).max() > 200  # the maker's logo in the kit's lighter colour
    assert close(k.texture[10, 128], (5, 5, 5), 0)  # the shirt is kept
    assert close(k.number, (1, 2, 3), 0) and close(k.shorts, NAVY, 0) and close(k.socks, WHITE, 0)


def test_kit_with_shorts_and_socks_photos(low, prepared):
    img, m = flat_photo(low, shorts_texture())
    sock, sm = sock_photo()
    photos = {"shorts": prepared(img, m), "socks": prepared(Image.fromarray(sock), sm)}
    k = lower.kit(shirt(), low, photos, "session", crest=logo(), maker=logo())
    assert k.shorts is None and k.socks is None
    assert share(k.texture[low.shorts_mask()], RED, 30) > 0.8
    assert k.texture[200:210, 11:22, 1].max() < 150  # no green crest: the shorts come from the photo


def test_kit_with_one_logo_only(low):
    k = lower.kit(shirt(), low, {}, "session", crest=logo((0, 200, 0)))
    assert k.texture[200:210, 237:246].max() < 100  # no maker's logo
    k = lower.kit(shirt(), low, {}, "session", maker=logo((0, 200, 0)))
    assert k.texture[200:210, 11:22, 1].max() < 100  # no crest


def test_socks_without_a_grown_border(low, prepared, monkeypatch):
    _, chart = uvraster.texel_positions(low.socks)
    monkeypatch.setattr(low, "socks_mask", lambda: chart > 0)
    img, m = sock_photo()
    out = lower.socks_from_photo(low, np.zeros((N, N, 3)), prepared(Image.fromarray(img), m), "session")
    assert out[chart > 0].any(-1).all()


def test_kit_without_kit_colours_keeps_the_texture(low):
    k = lower.kit(shirt(None, None), low, {}, "session")
    assert (k.texture == 5).all() and k.shorts is None and k.socks is None
