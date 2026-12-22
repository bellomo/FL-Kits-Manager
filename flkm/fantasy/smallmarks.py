"""A second look at a sponsor cut out of a real shirt (shirtmarks.py): the cloth under it is worked out from the cloth
round it, then
- the small writing the first cut lost (thin letters keep much of the cloth's colour) comes back;
- a sponsor taken as a box whose ground is only the real shirt's cloth loses that ground: the new shirt shows there.
A box that is really printed (its ground is not the cloth's colour) stays."""

import numpy as np
from PIL import Image
from scipy import ndimage


def ground(a, x0, y0, x1, y1):
    """(the cloth in that rectangle, how much of its rim it explains): from its columns or its rows outside the
    rectangle, or one plain colour"""
    r = a[y0:y1, x0:x1]
    h, w = r.shape[:2]

    def along(q, axis):
        return ndimage.median_filter(np.median(q, axis=axis), size=(5, 1))

    up = along(a[max(y0 - 16, 0) : y0 - 1, x0:x1], 0)[None]
    down = along(a[y1 + 1 : y1 + 16, x0:x1], 0)[None]
    left = along(a[y0:y1, max(x0 - 16, 0) : x0 - 1], 1)[:, None]
    right = along(a[y0:y1, x1 + 1 : x1 + 16], 1)[:, None]
    ty, tx = np.linspace(0, 1, h)[:, None, None], np.linspace(0, 1, w)[None, :, None]
    ring = np.concatenate([a[y0 - 10 : y0 - 1, x0:x1].reshape(-1, 3), a[y1 + 1 : y1 + 10, x0:x1].reshape(-1, 3)])
    plain = np.median(ring, axis=0)[None, None]
    rim = np.ones((h, w), bool)
    rim[5:-5, 5:-5] = False
    best = None
    for b in (up, down, up * (1 - ty) + down * ty, left, right, left * (1 - tx) + right * tx, plain):
        b = np.broadcast_to(b, r.shape)
        near = np.abs(r - b).max(-1) < 26
        edge = float(near[rim].mean())
        score = float(near.mean()) + edge
        if best is None or score > best[0] + 0.02:
            best = (score, b, edge)
    _, b, edge = best
    # where the cloth is seen, it is itself the ground (folds, fades): spread under the mark
    seen = (np.abs(r - b).max(-1) < 26).astype(np.float32)[..., None]
    t = ndimage.gaussian_filter(seen, (7, 7, 0))
    b = np.where(t > 0.15, b + ndimage.gaussian_filter((r - b) * seen, (7, 7, 0)) / np.maximum(t, 0.15), b)
    return b, edge


def lift(a, x0, y0, x1, y1):
    """(colour, alpha, cloth, edge explained, noise) of what is printed there, thin strokes at full strength"""
    r = a[y0:y1, x0:x1]
    b, edge = ground(a, x0, y0, x1, y1)
    d = np.abs(r - b).max(-1)
    low = d[d < 26]
    noise = float(np.percentile(low, 90)) if low.size else 26.0
    floor = max(10.0, 1.6 * noise)
    peak = ndimage.gaussian_filter(ndimage.maximum_filter(d, 7), 1.5)
    al = np.clip((d - floor * 0.7) / np.maximum(0.72 * peak - floor * 0.7, 8), 0, 1)
    al = al * np.clip((peak - floor * 1.6) / (floor * 0.6), 0, 1)
    solid, col = al > 0.9, r
    if solid.sum() > 30:
        col = r[tuple(ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True))]
    return col, al.astype(np.float32), b, edge, noise


def _picture(col, al, x0, y0, mark, **more):
    """the mark with a new picture: col and al cropped to what is there"""
    ys, xs = np.nonzero(al > 0.3)
    top, left = max(ys.min() - 2, 0), max(xs.min() - 2, 0)
    s = (slice(top, ys.max() + 3), slice(left, xs.max() + 3))
    q = al[s]
    im = Image.fromarray(np.dstack([col[s], q * 255]).round().clip(0, 255).astype(np.uint8), "RGBA")
    return dict(mark, im=im, x=x0 + left + q.shape[1] / 2, y=y0 + top + q.shape[0] / 2, **more)


def _touches_edge(s, shape) -> bool:
    return s[0].start == 0 or s[0].stop == shape[0] or s[1].start == 0 or s[1].stop == shape[1]


def _is_line(height, width) -> bool:
    """a line of the cloth, not a letter"""
    return height > 24 and width < 6 or width > 60 and height < 4


def _plate(a, m, al, x0, y0):
    """a box that is really printed, without the cloth at its corners"""
    h, w = al.shape
    lab, n = ndimage.label(ndimage.binary_opening(ndimage.binary_fill_holes(al > 0.5), iterations=4))
    if not n:
        return m
    q = lab == 1 + int(np.argmax(ndimage.sum_labels(lab > 0, lab, range(1, n + 1))))
    q = ndimage.binary_closing(np.pad(q, 12), iterations=10)[12:-12, 12:-12]
    q = ndimage.binary_erosion(ndimage.binary_fill_holes(q), iterations=1)
    ys, xs = np.nonzero(q)
    if q.sum() > 0.5 * q.size and q[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1].mean() > 0.9 and q.mean() < 0.985:
        soft = ndimage.gaussian_filter(q.astype(np.float32), 0.6)
        return _picture(a[y0 : y0 + h, x0 : x0 + w], soft, x0, y0, m)
    return m


def unbox(a, m):
    """a box of the real shirt's cloth without that cloth; the box itself where it is really printed"""
    w, h = m["im"].size
    x0, y0 = int(round(m["x"] - w / 2)), int(round(m["y"] - h / 2))
    col, al, _, edge, noise = lift(a, x0, y0, x0 + w, y0 + h)
    if edge < 0.8 or noise > 17:
        return _plate(a, m, al, x0, y0)
    lab, n = ndimage.label(al > 0.3)
    size = ndimage.sum_labels(al, lab, range(1, n + 1))
    letters = []
    for i, s in enumerate(ndimage.find_objects(lab), 1):
        pattern = _touches_edge(s, al.shape) and size[i - 1] < 0.25 * al.sum()  # it runs out of the box: the cloth's
        if size[i - 1] > 9 and not pattern and not _is_line(s[0].stop - s[0].start, s[1].stop - s[1].start):
            letters.append(i)
    al = al * np.isin(lab, letters)
    if (al > 0.5).mean() < 0.03:
        return m
    return _picture(col, al, x0, y0, m, boxed=False)


def _inks(c) -> list:
    """up to five colours a mark is printed in"""
    inks = []
    while len(c) > 25 and len(inks) < 5:
        key = (c // 32).astype(int) @ np.array([64, 8, 1])
        u, k = np.unique(key, return_counts=True)
        q = np.median(c[key == u[k.argmax()]], axis=0)
        inks.append(q)
        c = c[np.abs(c - q).max(1) > 45]
    return inks


def _off_ink(r, b, inks):
    """how far each pixel is from the mark's own inks, pure or mixed with the cloth (the edges of stripes are far)"""
    far = np.full(r.shape[:2], 999.0)
    for q in inks:
        v = q - b
        t = ((r - b) * v).sum(-1) / np.maximum((v**2).sum(-1), 1)
        off = np.linalg.norm(r - b - np.clip(t, 0, 1.1)[..., None] * v, axis=-1)
        far = np.minimum(far, np.where((t > 0.2) & ((v**2).sum(-1) > 1600), off, 999))
    return far


def small(a, m):
    """the mark with the small writing in and under it"""
    im = np.asarray(m["im"], np.float32)
    h, w = im.shape[:2]
    left, top = int(round(m["x"] - w / 2)), int(round(m["y"] - h / 2))
    x0, y0, x1, y1 = max(left - 14, 780), max(top - 10, 1200), min(left + w + 14, 1268), min(top + h + 34, 1640)
    if left < x0 or top < y0 or left + w > x1 or top + h > y1 or x1 - x0 < 60 or y1 - y0 < 20:
        return m
    old, old_col = np.zeros((y1 - y0, x1 - x0), np.float32), np.zeros((y1 - y0, x1 - x0, 3), np.float32)
    at = (slice(top - y0, top - y0 + h), slice(left - x0, left - x0 + w))
    old[at], old_col[at] = im[..., 3] / 255, im[..., :3]
    if ndimage.binary_fill_holes(old > 0.4).sum() > 0.72 * h * w and (old > 0.5).sum() > 0.6 * h * w:
        return m  # a printed plate: all of it is there
    col, al, b, edge, noise = lift(a, x0, y0, x1, y1)
    if noise > 12 or edge < 0.7:
        return m
    near = ndimage.binary_dilation(old > 0.3, iterations=2)
    al = al * np.clip((60 - _off_ink(a[y0:y1, x0:x1], b, _inks(old_col[old > 0.95]))) / 20, 0, 1)
    lab, _ = ndimage.label(al > 0.35)
    new, heal = np.zeros(old.shape, bool), np.zeros(old.shape, bool)
    for i, s in enumerate(ndimage.find_objects(lab), 1):
        q = lab[s] == i
        if _touches_edge(s, old.shape) or q.shape[0] > 46 or q.shape[1] > 150 or q.sum() < 5 or _is_line(*q.shape):
            continue
        # a letter of its own, or one the first cut has in part
        (new if (q & near[s]).sum() < 0.3 * q.sum() else heal)[s] |= q
    add = al * (ndimage.binary_dilation(_in_rows(new, near), iterations=1) & ~near | heal)
    if ((add > 0.5) & (old < 0.4)).sum() < 12:
        return m
    return _picture(np.where((add > old)[..., None], col, old_col), np.maximum(old, add), x0, y0, m)


def _in_rows(new, near):
    """letters stand in rows: a lone speck is no writing"""
    words, _ = ndimage.label(ndimage.binary_dilation(new, np.ones((3, 13), bool)))
    ok = np.zeros(new.shape, bool)
    for i, s in enumerate(ndimage.find_objects(words), 1):
        q = (words[s] == i) & new[s]
        parts, width = ndimage.label(q)[1], s[1].stop - s[1].start - 12
        if parts >= 3 and width > 22 or (near[s] & (words[s] == i)).any() and q.sum() >= 8:
            ok[s] |= q
    return ok
