"""The smooth map from the model to the photo: nearly affine, follows a gentle real bend, does not copy the bumps of
folds on the outline, and ignores points that do not agree with the others."""

import numpy as np

from flkm.photokit import smoothmap


def outline(n=120, w=300.0, h=400.0):
    """points on a rectangle outline (a torso), clockwise from the top left"""
    pts = []
    for d in np.linspace(0, 1, n, endpoint=False) * 2 * (w + h):
        if d < w:
            pts.append((d, 0))
        elif d < w + h:
            pts.append((w, d - w))
        elif d < 2 * w + h:
            pts.append((w - (d - w - h), h))
        else:
            pts.append((0, h - (d - 2 * w - h)))
    return np.array(pts, float)


def affine(p, a=((1.2, 0.1), (-0.05, 0.9)), b=(30.0, -12.0)):
    return p @ np.array(a).T + np.array(b)


def grid_pts(w=300, h=400, step=10):
    y, x = np.mgrid[20 : h - 20 : step, 20 : w - 20 : step]
    return np.c_[x.ravel(), y.ravel()].astype(float)


def affine_residual(src, dst):
    """the largest distance of dst from the best affine map of src (how far from "straight lines stay straight")"""
    x = np.c_[src, np.ones(len(src))]
    coef, *_ = np.linalg.lstsq(x, dst, rcond=None)
    return float(np.hypot(*(x @ coef - dst).T).max())


def test_an_affine_relation_is_recovered():
    src = outline()
    m = smoothmap.fit(src, affine(src))
    g = grid_pts()
    assert np.abs(m(g) - affine(g)).max() < 0.5


def test_a_wavy_outline_gives_a_nearly_affine_inside():
    src = outline()
    dst = affine(src)
    side = (src[:, 0] == 0) | (src[:, 0] == 300)  # folds make the photo outline wavy: bumps of up to 12 px
    dst[side, 0] += 12 * np.sin(src[side, 1] / 23.0) * np.sign(src[side, 0] - 150)
    dst += np.random.default_rng(1).normal(0, 1.0, dst.shape)
    m = smoothmap.fit(src, dst)
    g = grid_pts()
    assert affine_residual(g, m(g)) < 4.0  # straight lines in the texture stay almost straight
    assert np.abs(m(g) - affine(g)).max() < 6.0  # and the map is the true one, not a bent one


def test_bad_points_are_ignored():
    src = outline()
    dst = affine(src)
    dst[10] += (60, -40)  # landmarks that went wrong
    dst[70] += (-50, 30)
    m = smoothmap.fit(src, dst)
    g = grid_pts()
    assert np.abs(m(g) - affine(g)).max() < 3.0


def test_a_gentle_real_stretch_is_followed():
    src = outline()
    dst = affine(src)
    dst[:, 1] += 0.08 * src[:, 1]  # towards the hem
    m = smoothmap.fit(src, dst, weights=np.full(len(src), 1.0))
    g = grid_pts()
    true = affine(g) + np.c_[np.zeros(len(g)), 0.08 * g[:, 1]]
    assert np.abs(m(g) - true).max() < 2.0


def test_a_smooth_flare_is_followed():
    """a hem wider than the chest: lines become only slightly curved"""
    src = outline()
    dst = src.copy()
    dst[:, 0] = 150 + (src[:, 0] - 150) * (1 + 0.15 * src[:, 1] / 400)
    m = smoothmap.fit(src, dst)
    g = grid_pts()
    true = g.copy()
    true[:, 0] = 150 + (g[:, 0] - 150) * (1 + 0.15 * g[:, 1] / 400)
    assert np.abs(m(g) - true).max() < 3.0


def test_many_points_are_mapped_in_blocks(monkeypatch):
    monkeypatch.setattr(smoothmap, "BLOCK", 7)
    src = outline()
    m = smoothmap.fit(src, affine(src))
    g = grid_pts()
    assert np.abs(m(g) - affine(g)).max() < 0.5
