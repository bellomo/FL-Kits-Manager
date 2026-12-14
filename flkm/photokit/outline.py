"""The outline of a shirt (in a photo or in a view of the model) and its landmarks, and the points that pair the model
with the photo for the smooth maps (pixel mapping of kits from photos).

Landmarks, in outline order from the neck: right shoulder, right sleeve tip, right armpit, right hem corner, hem
centre, left hem corner, left armpit, left sleeve tip, left shoulder (sides of the image).
"""

import cv2
import numpy as np

TORSO_KEYS = ("neck", "sh_r", "arm_r", "hem_r", "hem_c", "hem_l", "arm_l", "sh_l")
TORSO_PIECES = (("arm_r", "hem_r"), ("hem_r", "hem_c"), ("hem_c", "hem_l"), ("hem_l", "arm_l"), ("sh_l", "sh_r"))


def contour(mask) -> np.ndarray:
    """the outline (n, 2) of the largest region of the mask"""
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return max(cs, key=cv2.contourArea)[:, 0, :].astype(float)


def landmarks(c) -> tuple[dict, np.ndarray, dict]:
    """(name -> point, the outline started at the neck and walked to the image right first, name -> index)"""
    cx = (c[:, 0].min() + c[:, 0].max()) / 2
    h = np.ptp(c[:, 1])
    near_top = np.nonzero(c[:, 1] < c[:, 1].min() + 0.04 * h)[0]
    c = np.roll(c, -near_top[np.argmin(np.abs(c[near_top, 0] - cx))], axis=0)
    if np.argmax(c[:, 0]) > np.argmin(c[:, 0]):  # walk neck -> image right first
        c = np.roll(c[::-1], 1, axis=0)
    n = len(c)
    tip_r, tip_l = int(np.argmax(c[:, 0])), int(np.argmin(c[:, 0]))
    low = np.nonzero(c[:, 1] > c[:, 1].max() - 0.03 * h)[0]
    hem_c = int(low[np.argmin(np.abs(c[low, 0] - cx))])
    hem_r = int(low[np.argmax(c[low, 0])])
    hem_l = int(low[np.argmin(c[low, 0])])

    def deepest(a, b):
        idx = np.arange(a, b + 1)
        p, q = c[a], c[b]
        dv = q - p
        d = np.abs(dv[0] * (c[idx, 1] - p[1]) - dv[1] * (c[idx, 0] - p[0])) / (np.hypot(*dv) + 1e-9)
        return int(idx[np.argmax(d)])

    idx = dict(
        neck=0,
        sh_r=deepest(0, tip_r),
        tip_r=tip_r,
        arm_r=deepest(tip_r, hem_r),
        hem_r=hem_r,
        hem_c=hem_c,
        hem_l=hem_l,
        arm_l=deepest(hem_l, tip_l),
        tip_l=tip_l,
        sh_l=deepest(tip_l, n - 1),
    )
    return {k: c[i] for k, i in idx.items()}, c, idx


def cuff_opening(c, tip, arm, tol) -> tuple[np.ndarray, np.ndarray]:
    """the sleeve opening: the straight piece of outline from the sleeve tip towards the armpit, until the outline
    bends away from the chord by more than tol. (tip point, other end)"""
    step = 1 if arm > tip else -1
    best = tip
    for j in range(tip + step, arm + step, step):
        a, b = c[tip], c[j]
        seg = c[tip : j + 1] if step > 0 else c[j : tip + 1]
        d = b - a
        length = np.hypot(*d)
        if length < 1e-9:
            continue
        dev = np.abs(d[0] * (seg[:, 1] - a[1]) - d[1] * (seg[:, 0] - a[0])) / length
        if dev.max() > tol:
            break
        best = j
    return c[tip], c[best]


def nearest_index(c, p, lo, hi) -> int:
    """the outline index between lo and hi nearest to the point"""
    seg = c[lo : hi + 1]
    return lo + int(np.argmin(np.hypot(*(seg - np.asarray(p)).T)))


def smooth(a, sigma=4) -> np.ndarray:
    k = np.exp(-0.5 * (np.arange(-3 * sigma, 3 * sigma + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(a, 3 * sigma, mode="edge"), k, mode="valid")


def mesh_edges(body) -> tuple[np.ndarray, np.ndarray]:
    """the left and right edges of each row of the model's body mask (rows without body: the nearest row's)"""
    h = body.shape[0]
    has = body.any(1)
    left = np.where(has, body.argmax(1), np.nan).astype(float)
    right = np.where(has, body.shape[1] - body[:, ::-1].argmax(1), np.nan).astype(float)
    rows = np.arange(h)
    ok = ~np.isnan(left)
    return smooth(np.interp(rows, rows[ok], left[ok])), smooth(np.interp(rows, rows[ok], right[ok]))


def side_x(c, a, b, h, outer) -> np.ndarray:
    """x of the outline between indices a..b for every row (the outermost point of the row, gaps interpolated)"""
    seg = c[a : b + 1] if a <= b else np.vstack([c[a:], c[: b + 1]])
    xs = np.full(h, np.nan)
    for x, y in seg:
        y = int(round(y))
        if 0 <= y < h and (np.isnan(xs[y]) or (x > xs[y] if outer == "r" else x < xs[y])):
            xs[y] = x
    rows = np.arange(h)
    ok = ~np.isnan(xs)
    return np.interp(rows, rows[ok], xs[ok]) if ok.any() else np.zeros(h)


def photo_edges(mask, pts, c, idx, seam_ratio) -> tuple[np.ndarray, np.ndarray]:
    """the photo's torso edges: the outline below the armpits, above them a line from the armpit to the seam top
    (its x placed with the model's ratio (seam top - centre) / (armpit - centre))"""
    h = mask.shape[0]
    cx = (pts["hem_r"][0] + pts["hem_l"][0]) / 2
    top = c[:, 1].min()
    out = []
    rows = np.arange(h)
    for side, a, b in (("l", idx["hem_l"], idx["arm_l"]), ("r", idx["arm_r"], idx["hem_r"])):
        below = side_x(c, a, b, h, side)
        arm = pts["arm_" + side]
        seam_top_x = cx + seam_ratio[side] * (arm[0] - cx)
        f = np.clip((rows - top) / max(arm[1] - top, 1), 0, 1)
        above = seam_top_x + f * (arm[0] - seam_top_x)
        out.append(smooth(np.where(rows < arm[1], above, below)))
    return out[0], out[1]


def seam_ratios(left, right, pts, c) -> dict:
    """the model's (seam top - centre) / (armpit - centre) on each side, from the body edges near the top"""
    cx = (pts["hem_r"][0] + pts["hem_l"][0]) / 2
    top = int(c[:, 1].min())
    arm_y = int((pts["arm_r"][1] + pts["arm_l"][1]) / 2)
    y = top + int(0.15 * (arm_y - top))
    return {"l": (left[y] - cx) / (pts["arm_l"][0] - cx), "r": (right[y] - cx) / (pts["arm_r"][0] - cx)}


def outline_above(mask, x) -> float:
    """the first mask pixel going down column x"""
    col = mask[:, int(np.clip(round(x), 0, mask.shape[1] - 1))]
    return float(col.argmax()) if col.any() else 0.0


def piece(c, a, b, k) -> np.ndarray:
    """k points along the outline from index a to b (wrapping through the start), equal arc-length steps"""
    seg = c[a : b + 1] if a <= b else np.vstack([c[a:], c[: b + 1]])
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(seg, axis=0).T))]
    t = np.linspace(0, d[-1], k + 2)[1:-1]
    return np.c_[np.interp(t, d, seg[:, 0]), np.interp(t, d, seg[:, 1])]


def sleeve_pairs(c, idx, k, seam, arm) -> np.ndarray:
    """the points of one sleeve, to pair model with photo: the four landmarks (seam top, two cuff corners, armpit)
    in outline order, the three outline pieces between them (k points each), and k points on the straight seam line
    seam top -> armpit (the sleeve's inner edge, not on the outline)"""
    o = sorted(int(i) for i in idx)
    pts = [c[i] for i in o]
    for a, b in zip(o[:-1], o[1:]):
        pts.extend(piece(c, a, b, k))
    t = np.linspace(0, 1, k + 2)[1:-1, None]
    pts.extend(c[seam] + t * (c[arm] - c[seam]))
    return np.array(pts, float)


def torso_pairs(cm, im_, pts_m, cp, ip_, pts_p, seams, k=24, w_land=5.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """matching model and photo points of the torso: landmarks, sleeve seam tops, outline pieces at equal arc-length
    fractions. (model view xy, photo xy, weights)"""
    src, dst, w = [], [], []
    for key in TORSO_KEYS:
        src.append(pts_m[key])
        dst.append(pts_p[key])
        w.append(w_land)
    for sm, sp in seams:
        src.append(sm)
        dst.append(sp)
        w.append(w_land)
    for a, b in TORSO_PIECES:
        src.extend(piece(cm, im_[a], im_[b], k))
        dst.extend(piece(cp, ip_[a], ip_[b], k))
        w.extend([1.0] * k)
    return np.array(src, float), np.array(dst, float), np.array(w, float)


def symmetrize(src, dst, w, ax_m, ax_p) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """every pair and its mirror (model about x = ax_m, photo about x = ax_p): the fitted map is then symmetric and
    its affine part axis-aligned"""
    ms = np.c_[2 * ax_m - src[:, 0], src[:, 1]]
    md = np.c_[2 * ax_p - dst[:, 0], dst[:, 1]]
    return np.vstack([src, ms]), np.vstack([dst, md]), np.r_[w, w]
