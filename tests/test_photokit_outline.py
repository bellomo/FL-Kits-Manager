"""The outline of a shirt and its landmarks, and the points that pair the model with the photo."""

import numpy as np

from flkm.photokit import outline, smoothmap


def rect(n=120, w=300.0, h=400.0):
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


def polyline(pts, step=1.0):
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        a, b = np.array(a, float), np.array(b, float)
        n = max(1, int(np.hypot(*(b - a)) / step))
        out.extend(a + (b - a) * t for t in np.arange(n) / n)
    out.append(np.array(pts[-1], float))
    return np.array(out)


def tshirt(h=400, w=400):
    """the mask of a T-shirt: torso 120..280 x 100..360, sleeves out and down to x 40 / 360"""
    import cv2

    m = np.zeros((h, w), np.uint8)
    poly = [(120, 100), (280, 100), (360, 170), (330, 210), (280, 170), (280, 360), (120, 360), (120, 170), (70, 210),
            (40, 170)]  # fmt: skip
    cv2.fillPoly(m, [np.array(poly, np.int32)], 1)
    return m > 0


def test_landmarks_of_a_tshirt():
    pts, c, idx = outline.landmarks(outline.contour(tshirt()))
    near = lambda p, q: np.hypot(*(np.asarray(p) - q)) < 8  # noqa: E731 (hem corners: the lowest 3 % of the outline)
    assert near(pts["neck"], (200, 100))
    assert near(pts["tip_r"], (360, 170)) and near(pts["tip_l"], (40, 170))
    assert near(pts["arm_r"], (280, 170)) and near(pts["arm_l"], (120, 170))
    assert near(pts["hem_r"], (280, 360)) and near(pts["hem_l"], (120, 360)) and near(pts["hem_c"], (200, 360))
    assert near(pts["sh_r"], (280, 100)) and near(pts["sh_l"], (120, 100))
    assert idx["neck"] == 0 and idx["sh_r"] < idx["tip_r"] < idx["arm_r"] < idx["hem_r"] < idx["hem_c"]
    assert np.allclose(c[0], pts["neck"])


def test_landmarks_walk_to_the_image_right_first_whatever_the_outline_direction():
    c = outline.contour(tshirt())
    a, _, _ = outline.landmarks(c)
    b, _, _ = outline.landmarks(c[::-1].copy())
    assert all(np.allclose(a[k], b[k]) for k in a)


def test_piece_samples_the_outline_at_equal_arc_length():
    c = rect(n=400)  # 300 x 400, clockwise from the top left
    p = outline.piece(c, 0, 85, 4)  # the top side
    assert np.allclose(p[:, 1], 0) and np.all(np.diff(p[:, 0]) > 0)
    assert np.diff(np.r_[0, p[:, 0], c[85, 0]]).std() < 1.0
    wrap = outline.piece(c, 350, 50, 5)  # wraps through the start of the outline
    assert len(wrap) == 5 and wrap[:, 0].min() < 1 and np.all(np.isfinite(wrap))


def test_sleeve_pairs_follow_the_outline_and_the_seam():
    c = rect(n=400)
    idx = [15, 90, 140, 170]  # seam top, cuff upper, cuff lower, armpit (outline order)
    pts = outline.sleeve_pairs(c, idx, 10, 15, 170)
    assert len(pts) == 4 + 3 * 10 + 10
    assert np.allclose(pts[:4], c[idx])  # landmarks first
    seam = pts[-10:]  # the seam line seam top -> armpit, straight
    u = c[170] - c[15]
    r = seam - c[15]
    assert np.abs((u[0] * r[:, 1] - u[1] * r[:, 0]) / np.linalg.norm(u)).max() < 1e-6


def test_sleeve_pairs_same_order_on_model_and_photo():
    c = rect(n=400)
    a = outline.sleeve_pairs(c, [15, 90, 140, 170], 6, 15, 170)
    b = outline.sleeve_pairs(c, [170, 15, 140, 90], 6, 15, 170)
    assert np.allclose(a, b)


def test_cuff_opening_is_the_straight_edge_from_the_tip():
    # a left sleeve, outline order armpit -> underside -> cuff bottom -> tip (cuff top) -> outer edge -> shoulder
    c = polyline([(40, 180), (10, 230), (-20, 260), (-100, 200), (-60, 80), (0, 0)])
    tip = int(np.argmin(np.hypot(c[:, 0] + 100, c[:, 1] - 200)))
    a, b = outline.cuff_opening(c, tip, 0, tol=4)
    assert np.allclose(a, (-100, 200))
    assert np.hypot(*(np.array(b) - (-20, 260))) < 6  # stops where the outline turns up to the armpit


def test_cuff_opening_reaches_the_armpit_when_the_sleeve_hangs():
    c = polyline([(0, 0), (-60, 80), (-100, 200), (-10, 212), (40, 214)])  # shoulder -> tip -> armpit
    tip = int(np.argmin(np.hypot(c[:, 0] + 100, c[:, 1] - 200)))
    a, b = outline.cuff_opening(c, tip, len(c) - 1, tol=4)
    assert np.hypot(*(np.array(b) - (40, 214))) < 6


def test_cuff_opening_skips_repeated_points():
    c = np.array([[0, 0], [0, 0], [10, 0], [20, 0], [20, 10]], float)
    a, b = outline.cuff_opening(c, 0, 4, tol=1)
    assert np.allclose(b, (20, 0))


def test_symmetrize_removes_the_shear_of_lopsided_landmarks():
    """the photo is straight, but the pose makes one side's points sit lower: with mirrored pairs the map stays
    axis-aligned and symmetric"""
    src = rect()  # model, axis x = 150
    dst = src * (1.6, 1.7) + (400, 100)  # photo, axis x = 640
    dst[:, 1] += 0.1 * (src[:, 0] - 150)  # lopsided
    s2, d2, w2 = outline.symmetrize(src, dst, np.ones(len(src)), 150.0, 640.0)
    assert len(s2) == 2 * len(src) and len(w2) == len(s2)
    m = smoothmap.fit(s2, d2, w2)
    y, x = np.mgrid[20:380:10, 20:280:10]
    g = np.c_[x.ravel(), y.ravel()].astype(float)
    q = m(g)
    coef, *_ = np.linalg.lstsq(np.c_[g, np.ones(len(g))], q, rcond=None)
    assert abs(coef[0, 1]) < 0.01 and abs(coef[1, 0]) < 0.01
    qm = m(np.c_[300 - g[:, 0], g[:, 1]])  # mirrored points map to mirrored points
    assert np.abs((1280 - qm[:, 0]) - q[:, 0]).max() < 0.5


def test_torso_pairs_landmarks_seams_and_outline():
    pts, c, idx = outline.landmarks(outline.contour(tshirt()))
    seams = [((280.0, 100.0), (281.0, 101.0)), ((120.0, 100.0), (119.0, 101.0))]
    src, dst, w = outline.torso_pairs(c, idx, pts, c, idx, pts, seams, k=5)
    assert len(src) == len(dst) == len(w) == 8 + 2 + 5 * 5
    assert (w[:10] == 5.0).all() and (w[10:] == 1.0).all()
    assert np.allclose(dst[8], (281, 101))


def test_mesh_edges_of_each_row():
    body = np.zeros((100, 50), bool)
    body[20:80, 10:40] = True
    left, right = outline.mesh_edges(body)
    assert abs(left[50] - 10) < 0.5 and abs(right[50] - 40) < 0.5
    assert abs(left[5] - 10) < 0.5  # rows without body: the nearest row's edges


def test_side_x_outermost_point_per_row():
    c = rect(n=400)
    xs = outline.side_x(c, 100, 180, 400, "r")  # the right side
    assert abs(xs[200] - 300) < 1e-6
    assert np.allclose(outline.side_x(c, 0, 0, 400, "l"), 0)  # one point at row 0, the rest interpolated
    wrapped = outline.side_x(c, 380, 10, 400, "l")  # through the start of the outline
    assert np.isfinite(wrapped).all()
    assert (outline.side_x(np.array([[5.0, -50.0]]), 0, 0, 10, "r") == 0).all()  # no row inside the image


def test_photo_edges_follow_the_outline_below_the_armpits():
    m = tshirt()
    pts, c, idx = outline.landmarks(outline.contour(m))
    left, right = outline.photo_edges(m, pts, c, idx, {"l": 1.0, "r": 1.0})
    assert abs(left[300] - 120) < 2 and abs(right[300] - 280) < 2
    assert abs(left[100] - 120) < 3  # above: the line from the seam top (here straight above the armpit)


def test_seam_ratios_from_the_body_edges():
    m = tshirt()
    pts, c, idx = outline.landmarks(outline.contour(m))
    left = np.full(400, 130.0)
    right = np.full(400, 270.0)
    r = outline.seam_ratios(left, right, pts, c)
    assert abs(r["l"] - 70 / 80) < 0.05 and abs(r["r"] - 70 / 80) < 0.05


def test_outline_above():
    m = tshirt()
    assert outline.outline_above(m, 200) == 100.0
    assert outline.outline_above(m, 5) == 0.0  # nothing in that column
    assert outline.outline_above(m, -40) == 0.0  # outside the image: the nearest column


def test_nearest_index_between_bounds():
    c = rect(n=400)
    assert outline.nearest_index(c, (150, 0), 0, 100) == int(np.argmin(np.hypot(*(c[:101] - (150, 0)).T)))
    assert outline.nearest_index(c, (150, 0), 200, 210) in range(200, 211)
