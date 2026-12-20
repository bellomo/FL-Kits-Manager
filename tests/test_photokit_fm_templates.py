"""Football Manager kit images of other templates than FC'12 (fm_templates.py): recognised by their shape, laid on the
FC'12 template by a warp through matching landmarks, their folds swapped for FC'12's; then the FM mapping as it is.
On images drawn by the tests (fake_fm.py)."""

import numpy as np
import pytest
from PIL import Image

import fake_fm
import fake_shirt
from fake_fm import BLUE, RED, WHITE
from flkm.photokit import PhotoKitError, fm, fm_templates, mapping, uvraster


def rgb(img):
    return np.asarray(img.convert("RGB")).astype(int)


def near(px, colour, tol=40):
    return np.abs(px - colour).max(-1) < tol


# ---- which images are of a known template


@pytest.mark.parametrize("size", [200, 414, 420, 840])
def test_an_image_of_the_wide_template_is_recognised_in_any_size(size):
    assert fm_templates.which(fake_fm.wide(size=size)) is fm_templates.WIDE
    fm_templates.check(fake_fm.wide(size=size))


def test_an_fc12_image_is_of_no_other_template_and_still_accepted():
    assert fm_templates.which(fake_fm.image()) is None
    fm_templates.check(fake_fm.image())


def test_another_picture_is_refused():
    other = Image.new("RGBA", (420, 420))
    other.paste(RED + (255,), (100, 60, 320, 380))
    assert fm_templates.which(other) is None
    assert fm_templates.which(Image.new("RGB", (420, 420), WHITE)) is None
    with pytest.raises(PhotoKitError, match="not a Football Manager kit image"):
        fm_templates.check(other)


# ---- laid on FC'12


def test_an_fc12_image_is_left_as_it_is():
    img = fake_fm.image()
    assert fm_templates.to_fc12(img) is img


@pytest.mark.parametrize("size", [220, 414])
def test_a_wide_image_comes_out_of_the_fc12_shape_and_size(size):
    out = fm_templates.to_fc12(fake_fm.wide(BLUE, size=size))
    assert out.size == (size, size)
    fm.check(out)
    alpha = np.asarray(out)[..., 3] > 0
    assert (alpha == fm.silhouette(size)).all()


def test_its_folds_become_those_of_fc12():
    """fm.unfold takes FC'12's folds away: what is left of a plain wide image is plain"""
    flat = fm.unfold(fm_templates.to_fc12(fake_fm.wide(BLUE)))
    inside = fm.silhouette(fm.SIZE)
    inside[:60] = inside[380:] = False
    inside[:, :135] = inside[:, 285:] = False
    px = rgb(flat)[inside]
    assert np.abs(np.median(px, 0) - BLUE).max() <= 6 and px.std(0).max() < 6


def test_the_sleeves_go_to_the_sleeves_and_the_body_to_the_body():
    out = rgb(fm.unfold(fm_templates.to_fc12(fake_fm.wide(RED, sleeves=WHITE))))
    for x, y in fm.SEAM[1:-1]:
        for side in (1, -1):
            sx = fm.AXIS + side * (x - fm.AXIS)
            assert near(out[y, int(sx + side * 8)], WHITE)  # outside the seam: sleeve
            assert near(out[y, int(sx - side * 8)], RED)  # inside: body
    assert near(out[180, 352], WHITE) and near(out[190, 315], WHITE)  # cuff end, underarm


def test_a_mark_on_the_chest_stays_at_its_place_on_the_body():
    """a mark at the middle of the chest, below the collar, stays in the middle, about as far down the shirt"""
    t = fm_templates.WIDE
    out = rgb(fm.unfold(fm_templates.to_fc12(fake_fm.wide(RED, marks=[(195, 140, 225, 170, BLUE)]))))
    ys, xs = np.nonzero(near(out, BLUE))
    assert abs(xs.mean() - fm.AXIS) < 2
    down = (155 - t.top) / (t.hem - t.top)
    assert abs((ys.mean() - 20) / (398 - 20) - down) < 0.03


# ---- the shirt


def test_the_shirt_of_a_wide_image_is_made_like_that_of_its_fc12_image(monkeypatch):
    monkeypatch.setattr(uvraster, "TEX", 512)
    monkeypatch.setattr(mapping, "VIEW", 256)
    img = fake_fm.wide(RED, sleeves=WHITE)
    made = fm_templates.shirt(fake_shirt.meshes(), {"front": img, "back": None}, None, None)
    same = fm.shirt(fake_shirt.meshes(), {"front": fm_templates.to_fc12(img), "back": None}, None, None)
    assert (made.texture == same.texture).all()
