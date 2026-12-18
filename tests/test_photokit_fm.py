"""Kits from Football Manager images (FM mapping): the images are all drawn on one template, so a fixed map takes each
texel of the shirt's front to its pixel; on the small fake shirt model, with images drawn by the tests (fake_fm.py)."""

import numpy as np
import pytest
from PIL import Image

import fake_fm
import fake_shirt
from fake_fm import BLUE, RED, WHITE
from flkm.photokit import PhotoKitError, fm, mapping, uvraster

N = 512


@pytest.fixture(autouse=True)
def small(monkeypatch):
    monkeypatch.setattr(uvraster, "TEX", N)
    monkeypatch.setattr(mapping, "VIEW", 256)


def shirt(front, back=None, meshes=None):
    return fm.shirt(meshes or fake_shirt.meshes(), {"front": front, "back": back}, None, None)


def piece(tex, u0, u1, v0, v1):
    return tex[int(v0 * N) : int(v1 * N), int(u0 * N) : int(u1 * N)]


def close(a, b, tol=12):
    return np.abs(np.asarray(a, float) - b).max() <= tol


# ---- the map


def test_the_middle_of_the_body_is_the_middle_of_the_image_and_the_sides_mirror():
    x, y = fm.body_pixels(np.array([1023.5, 823.5, 1223.5]), np.array([1450.0, 1450.0, 1450.0]))
    assert x[0] == pytest.approx(fm.AXIS) and x[1] + x[2] == pytest.approx(2 * fm.AXIS)
    assert np.ptp(y) == 0


def test_straight_lines_stay_straight_below_the_shoulders():
    v = np.linspace(1130, 1850, 30)
    for u in (760.0, 900.0, 1200.0):
        x, y = fm.body_pixels(np.full(30, u), v)
        assert np.ptp(x) < 1e-9 and (np.diff(y) > 0).all()


def test_the_shoulder_line_of_the_texture_is_the_top_of_the_shirt_in_the_image():
    u = np.array([760.0, 850.0, 1200.0, 1290.0])
    x, y = fm.body_pixels(u, np.full(4, 952.0))
    top = fm.silhouette(fm.SIZE).argmax(0)
    assert np.abs(y - top[x.round().astype(int)]).max() < 5
    _, above = fm.body_pixels(u, np.full(4, 930.0))
    assert np.allclose(above, y)  # past the line: the colour of the line, not the one beside the shirt


def test_the_sleeve_goes_from_the_seam_to_the_cuff_and_the_left_one_mirrors():
    x, y = fm.sleeve_pixels(np.array([1290.0, 1556.0]), np.array([952.0, 952.0]))
    assert close([x[0], y[0]], fm.SEAM[0], 3) and close([x[1], y[1]], fm.CUFF[0], 3)
    xl, yl = fm.sleeve_pixels(np.array([2047 - 1556.0]), np.array([952.0]))
    assert xl[0] == pytest.approx(2 * fm.AXIS - x[1]) and yl[0] == pytest.approx(y[1])


# ---- the template's folds


@pytest.mark.parametrize("size", [420, 840])
def test_the_folds_of_the_template_are_taken_away(size):
    img = fake_fm.image(BLUE, size=size)
    inside = fm.silhouette(size)
    k = size // 420
    inside[: 60 * k] = inside[380 * k :] = False  # well inside the shirt
    inside[:, : 135 * k] = inside[:, 285 * k :] = False

    def uneven(im):
        return np.asarray(im.convert("RGB"), float)[inside].std(0).max()

    flat = fm.unfold(img)
    assert uneven(flat) < uneven(img) / 3
    assert close(np.median(np.asarray(flat.convert("RGB"))[inside], 0), BLUE, 4)
    assert flat.size == img.size and (np.asarray(flat)[..., 3] == np.asarray(img)[..., 3]).all()


# ---- the shirt


def test_a_mark_of_the_image_is_where_the_map_says():
    tex = shirt(fake_fm.image(RED, marks=[(150, 200, 180, 230, BLUE)])).texture
    blue = np.abs(tex.astype(int) - BLUE).max(-1) < 60
    ys, xs = np.nonzero(blue)
    k = 2048 / N
    x, y = fm.body_pixels((xs + 0.5) * k - 0.5, (ys + 0.5) * k - 0.5)
    front = ys > 0.5 * N
    assert front.any() and close([x[front].mean(), y[front].mean()], (164.5, 214.5), 2)


def test_stripes_come_out_straight():
    bands = [(x, x + 20, WHITE) for x in range(100, 320, 40)]
    chest = piece(shirt(fake_fm.image(RED, bands=bands)).texture, 0.4, 0.6, 0.57, 0.88)
    assert fake_fm.columns_even(chest) < 6
    assert np.ptp(chest[10].astype(int), axis=0).max() > 100  # and they are there


def test_back_and_sleeves_are_plain_like_the_photo_mapping():
    s = shirt(fake_fm.image(RED, sleeves=BLUE))
    assert close(s.main, RED) and close(piece(s.texture, 0.4, 0.6, 0.15, 0.45), RED)
    assert close(piece(s.texture, 0.7, 0.78, 0.52, 0.6), BLUE, 30)
    assert close(piece(s.texture, 0.05, 0.25, 0.08, 0.25), BLUE, 30)  # the long sleeves


def test_without_a_back_picture_the_stripes_go_on_there():
    bands = [(x, x + 20, WHITE) for x in range(100, 320, 40)]
    s = shirt(fake_fm.image(RED, bands=bands))
    rear = piece(s.texture, 0.4, 0.6, 0.15, 0.45).astype(int)
    assert s.back == "stripes" and fake_fm.columns_even(rear) == 0 and np.ptp(rear[0], axis=0).max() > 100
    assert shirt(fake_fm.image(RED)).back == "plain"


def test_the_sponsor_gives_no_colour_to_the_shorts_and_socks():
    s = shirt(fake_fm.image(RED, marks=[(150, 150, 270, 230, BLUE)]))  # over the whole chest
    assert close(s.light, RED) and close(s.dark, RED)


def test_a_second_colour_of_the_shirt_goes_to_the_shorts_and_socks():
    s = shirt(fake_fm.image(WHITE, marks=[(0, 240, fm.SIZE, fm.SIZE, BLUE)]))  # the lower half
    assert close(s.light, WHITE) and close(s.dark, BLUE)


def test_a_back_picture_is_laid_by_the_photo_mapping():
    tex = np.zeros((N, N, 3), np.uint8)
    tex[:] = BLUE
    img, mask = fake_shirt.photo(tex, "back")
    img.putalpha(Image.fromarray(mask.astype(np.uint8) * 255))
    s = shirt(fake_fm.image(RED, bands=[(150, 180, WHITE)]), img)
    assert s.back == "plain" and close(piece(s.texture, 0.42, 0.58, 0.2, 0.4), BLUE, 30)


def test_the_sleeve_cloth_beside_the_body_is_plain_too():
    """the sleeve's model goes on over the body's columns of the texture (its cap): plain like the rest of it"""
    meshes = fake_shirt.meshes()
    flap = fake_shirt.mesh(  # a strip of the back a bit wider than the body
        "shirt_out",
        [[0.22, 1.2, -0.1], [-0.22, 1.2, -0.1], [-0.22, 1.19, -0.1], [0.22, 1.19, -0.1]],
        [[0.32, 0.3], [0.68, 0.3], [0.68, 0.31], [0.32, 0.31]],
        [0, 0, -1],
    )
    s = shirt(fake_fm.image(RED, sleeves=BLUE, marks=[(300, 60, 335, 130, WHITE)]), meshes=[*meshes, flap])
    assert close(piece(s.texture, 0.655, 0.675, 0.51, 0.6), BLUE, 30)


def test_without_the_colours_of_the_front_the_sleeves_are_left_alone(monkeypatch):
    real = mapping.shirt
    monkeypatch.setattr(mapping, "shirt", lambda *a: real(*a)._replace(main=None))
    s = shirt(fake_fm.image(RED))
    assert s.main is None and s.texture.any()


def test_the_front_is_laid_up_to_where_the_plain_back_begins():
    """the rows of the front above the shoulder line, which the front view does not show, take the line's colour:
    no streaks between the front and the back"""
    meshes = fake_shirt.meshes()
    back = next(m for m in meshes if m.part == "shirt_out" and m.pos[0, 2] < 0)
    back.uv[:, 1] = np.minimum(back.uv[:, 1], 0.44)  # room for the top between the back and the front
    top = fake_shirt.mesh(  # the top of the shoulders, over the front half, seen only from behind
        "shirt_out",
        [[-0.2, 1.45, 0.02], [0.2, 1.45, 0.02], [0.2, 1.45, 0.1], [-0.2, 1.45, 0.1]],
        [[0.35, 0.44], [0.65, 0.44], [0.65, 0.5], [0.35, 0.5]],
        [0, 0.99, -0.1],
    )
    line = fm.body_pixels(np.array([840.0]), np.array([952.0]))[1][0]
    s = shirt(fake_fm.image(RED, marks=[(0, 0, fm.SIZE, int(line) + 3, WHITE)]), meshes=[*meshes, top])
    assert close(piece(s.texture, 0.405, 0.415, 0.448, 0.463), WHITE, 20)


# ---- which images are of the template


@pytest.mark.parametrize("size", [420, 840])
def test_an_fm_image_is_accepted_in_any_size(size):
    fm.check(fake_fm.image(size=size))


def not_fm():
    photo = Image.new("RGB", (420, 420), WHITE)
    wide = Image.new("RGBA", (840, 420))
    wide.paste(fake_fm.image(), (0, 0))
    other = Image.new("RGBA", (420, 420))
    other.paste(RED + (255,), (100, 60, 320, 380))
    return {"no transparency": photo, "not square": wide, "another shape": other}


@pytest.mark.parametrize("what", not_fm())
def test_another_picture_is_refused(what):
    with pytest.raises(PhotoKitError, match="not a Football Manager kit image"):
        fm.check(not_fm()[what])
