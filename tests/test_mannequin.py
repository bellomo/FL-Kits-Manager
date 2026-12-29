"""The mannequin: the game's kit models worn with a kit texture, seen from the front, the side and the back."""

import numpy as np
import pytest
from PIL import Image

from conftest import build_fmdl
from flkm import mannequin
from flkm.photokit import models
from flkm.game.files import GameFiles

RED, BLUE, GREEN, YELLOW = (200, 0, 0), (0, 0, 200), (0, 160, 0), (230, 200, 0)


def quad(x0, x1, y0, y1, z, normal, uv_box, axis="z"):
    """a rectangle of the model; axis z: in the plane z (x0..x1, y0..y1); axis x: in the plane x = z (depth
    x0..x1); uv_box: the texture rectangle (u0, v0, u1, v1) it shows"""
    if axis == "z":
        pos = [[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]]
    else:
        pos = [[z, y0, x0], [z, y0, x1], [z, y1, x1], [z, y1, x0]]
    u0, v0, u1, v1 = uv_box
    return {
        "pos": pos,
        "uv": [[u0, v1], [u1, v1], [u1, v0], [u0, v0]],
        "faces": [[0, 1, 2], [0, 2, 3]],
        "normals": [normal] * 4,
    }


# a box-like body: the chest shows the left half of the texture, the back the right half, the right side (+x) a
# corner; the shorts a quad of their own, lower down
CHEST = quad(-0.2, 0.2, 0.9, 1.5, 0.1, [0, 0, 1], (0, 0, 0.5, 0.5))
BACK = quad(-0.2, 0.2, 0.9, 1.5, -0.1, [0, 0, -1], (0.5, 0, 1, 0.5))
SIDE = quad(-0.1, 0.1, 0.9, 1.5, 0.2, [1, 0, 0], (0, 0.5, 0.5, 1), axis="x")
SHORTS = quad(-0.2, 0.2, 0.6, 0.9, 0.1, [0, 0, 1], (0.5, 0.5, 1, 1))


def texture(size=64):
    """left top RED, right top BLUE, left bottom GREEN, right bottom YELLOW"""
    t = Image.new("RGB", (size, size))
    h = size // 2
    for colour, box in (
        (RED, (0, 0, h, h)),
        (BLUE, (h, 0, size, h)),
        (GREEN, (0, h, h, size)),
        (YELLOW, (h, h, size, size)),
    ):
        t.paste(colour, box)
    return t


def meshes():
    from flkm.game import fmdl

    return fmdl.meshes(build_fmdl([CHEST, BACK, SIDE]), "shirt_out") + fmdl.meshes(build_fmdl([SHORTS]), "pants")


def colours(picture: Image.Image) -> set:
    return {c for _, c in picture.convert("RGB").getcolors(1 << 16)}


def test_the_three_views_show_the_parts_facing_them():
    m = mannequin.Mannequin(meshes(), size=120)
    front, side, back = (m.view(i, texture()) for i in range(3))
    assert {RED, YELLOW} <= colours(front) and BLUE not in colours(front)  # chest and shorts, not the back
    assert BLUE in colours(back) and RED not in colours(back)
    assert GREEN in colours(side) and RED not in colours(side) and BLUE not in colours(side)
    assert front.getpixel((0, 0))[3] == 0  # nothing there: any background may go behind


def test_the_views_are_cropped_to_the_body_and_as_high_as_size():
    m = mannequin.Mannequin(meshes(), size=120)
    front, side, back = (m.view(i, texture()) for i in range(3))
    assert front.height == side.height == back.height == 120
    assert side.width < front.width < 120  # the side of the body is narrower than its front


def test_picture_puts_front_side_and_back_side_by_side():
    m = mannequin.Mannequin(meshes(), size=120)
    views = [m.view(i, texture()) for i in range(3)]
    picture = m.picture(texture())
    assert picture.size == (sum(v.width for v in views), 120)
    assert picture.crop((0, 0, views[0].width, 120)).tobytes() == views[0].convert("RGB").tobytes()


def test_any_texture_size_and_mode():
    m = mannequin.Mannequin(meshes(), size=120)
    big = texture(256).convert("RGBA")
    assert m.picture(big).tobytes() == m.picture(texture(64)).tobytes()


def test_meshes_without_normals_are_seen_from_both_sides():
    flat = {k: v for k, v in CHEST.items() if k != "normals"}
    from flkm.game import fmdl

    m = mannequin.Mannequin(fmdl.meshes(build_fmdl([flat]), "x"), size=60)
    assert RED in colours(m.view(0, texture())) and RED in colours(m.view(2, texture()))


def test_a_nearer_surface_hides_the_one_behind():
    """two quads facing the camera: the one nearer it is seen"""
    near = quad(-0.2, 0.2, 0.9, 1.5, 0.3, [0, 0, 1], (0.5, 0, 1, 0.5))  # BLUE, in front of the chest
    from flkm.game import fmdl

    for order in ([CHEST, near], [near, CHEST]):
        m = mannequin.Mannequin(fmdl.meshes(build_fmdl(order), "x"), size=60)
        assert colours(m.view(0, texture())) == {BLUE, mannequin.BACKGROUND}


def test_degenerate_and_outside_triangles_are_skipped():
    line = {
        "pos": [[0, 0, 0], [0.1, 0, 0], [0.2, 0, 0]],
        "uv": [[0, 0]] * 3,
        "faces": [[0, 1, 2]],
        "normals": [[0, 0, 1]] * 3,
    }
    from flkm.game import fmdl

    m = mannequin.Mannequin(fmdl.meshes(build_fmdl([CHEST, line]), "x"), size=60)
    assert RED in colours(m.view(0, texture()))


def game_with_models(game, make_cpk, missing=(), broken=(), extra=None):
    """a game with the usual kit models (long sleeves too) in a CPK; extra: more game path -> FMDL"""
    files = {}
    for part, paths in models.KitModels().paths().items():
        if part in missing:
            continue
        files[paths[0]] = b"FMDL broken" if part in broken else build_fmdl([CHEST if part != "socks_long" else SHORTS])
    files.update(extra or {})
    (game / "Data").mkdir(exist_ok=True)
    make_cpk("game/Data/dt35_g4.cpk", files)
    return GameFiles(game)


def test_load_reads_the_models_from_the_game(game, make_cpk):
    files = game_with_models(game, make_cpk)
    assert [m.part for m in mannequin.load(files)] == list(mannequin.SHORT_SLEEVES)
    assert [m.part for m in mannequin.load(files, long_sleeves=True)] == list(mannequin.LONG_SLEEVES)


@pytest.mark.parametrize("what", ["missing", "broken"])
def test_load_without_all_the_models(game, make_cpk, what):
    files = game_with_models(game, make_cpk, **{what: ["collar_001"]})
    assert mannequin.load(files) is None


def test_use_keeps_the_mannequin_of_the_game(game, make_cpk):
    files = game_with_models(game, make_cpk)
    assert mannequin.current() is None
    m = mannequin.use(files)
    assert isinstance(m, mannequin.Mannequin) and mannequin.current() is m
    assert mannequin.use(files) is m  # the same game: not made again
    assert mannequin.use(GameFiles(game.parent)) is None and mannequin.current() is None  # no models there


WIDE = {  # a collar wider than the chest: another picture
    "pos": [[-0.6, 1.0, 0.1], [0.6, 1.0, 0.1], [0.6, 1.2, 0.1], [-0.6, 1.2, 0.1]],
    "uv": [[0.5, 0.5]] * 4,
    "faces": [[0, 1, 2], [0, 2, 3]],
    "normals": [[0, 0, 1]] * 4,
}


def test_a_kit_is_worn_on_its_own_models(game, make_cpk):
    files = game_with_models(game, make_cpk, extra={models.NOCLOTH + "collar_040.fmdl": build_fmdl([WIDE])})
    usual = mannequin.use(files)
    assert mannequin.current(models.KitModels()) is usual
    own = mannequin.current(models.KitModels(collar=40))
    assert own is not usual and mannequin.current(models.KitModels(collar=40)) is own  # made once
    assert own.views[0].shape[1] > usual.views[0].shape[1]  # the wide collar
    assert mannequin.current(models.KitModels(collar=7)) is not usual  # no collar 7 in the game: the usual collar
    keeper = mannequin.current(None, long_sleeves=True)
    assert keeper is not usual
    t = texture(64)
    assert mannequin.kit_picture(t, 32, models.KitModels(collar=40)).width > mannequin.kit_picture(t, 32).width


def test_a_kit_whose_models_cannot_be_read_wears_the_usual_ones(game, make_cpk):
    files = game_with_models(game, make_cpk, missing=["sleeve_long_001"])
    usual = mannequin.use(files)
    assert mannequin.current(None, long_sleeves=True) is usual


def test_no_kit_mannequin_without_the_game_one():
    assert mannequin.current(models.KitModels(collar=40)) is None


def test_picture_of_a_kit_without_a_mannequin_is_the_texture(game, make_cpk):
    t = texture(64)
    assert mannequin.kit_picture(t, 32).size == (32, 32)
    mannequin.use(game_with_models(game, make_cpk))
    assert mannequin.kit_picture(t, 32).height == 32 and mannequin.kit_picture(t, 32).width != 32


def test_rasterise_returns_nan_where_no_model():
    uv = mannequin.rasterise(meshes(), back=False, size=50, box=mannequin.bounds(meshes()))
    assert uv.shape == (50, 50, 2) and np.isnan(uv[0, 0]).all() and not np.isnan(uv[25, 25]).any()
