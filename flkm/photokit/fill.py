"""The texels of a mapped kit texture that no photo saw, filled (pixel mapping of kits from photos).

smart_fill, in order:
  1. the mirrored texel (the shirt is left/right symmetric in the UV layout, u -> 1 - u) when that was seen and is not
     a print (logos are not symmetric);
  2. along the row (around the body: side bands) or the column (shoulder tops, hem), whichever reaches a seen texel
     sooner: stripes continued with their period, plain fabric with the zone colour next to the edge (not the edge
     itself, which can be backdrop fringe);
  3. what is left (nothing seen either way): Telea inpainting.
"""

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, median_filter

FILL_SMOOTH = 9  # zone-colour fills: median over this many neighbouring runs (no bar pattern)
SIDE_REACH, SIDE_SMOOTH = 61, 20  # plain_sides: rows the side's edge looks at, and its smoothing
SIDE_TRIM = 25  # plain_sides: at most this many texels are taken off a side
SIDE_LOOK = 40  # plain_sides: the texels next to the edge that give the side's colour
HOOP_LOOK = 100  # plain_sides: the same on a hooped shirt (wider than a label near the hem)
SAME_COLOUR = 50  # _common_colour: RGB distance up to which a texel has a kit colour
HOOP_STD = 12  # is_hooped: a pattern going down must change at least this much
FILL_MARGIN = 8  # texels at the edge of what was seen that are redone too (backdrop fringe)


def stripe_period(prof, lo=6, min_std=10.0, min_r=0.6):
    """the period (texels) of a colour profile (n, 3) along a row, or None when it is not clearly repeating"""
    return stripe_period_rows(np.asarray(prof, float)[None], lo, min_std, min_r)


def stripe_period_rows(rows, lo=6, min_std=10.0, min_r=0.5):
    """the period shared by several rows (r, n, 3): autocorrelation summed over the patterned rows (vertical and
    oblique stripes alike), or None"""
    p = np.asarray(rows, float)
    p = p - p.mean(1, keepdims=True)
    p = p[p.std(1).max(-1) >= min_std]
    if len(p) == 0:
        return None
    n = p.shape[1]
    r = np.full(n // 2 + 2, -1.0)
    for lag in range(lo - 1, n // 2 + 1):
        a, b = p[:, :-lag], p[:, lag:]
        den = np.sqrt((a * a).sum() * (b * b).sum())
        r[lag] = (a * b).sum() / den if den > 0 else -1
    for lag in range(lo, n // 2):
        if r[lag] > min_r and r[lag] >= r[lag - 1] and r[lag] >= r[lag + 1]:
            return lag
    return None


def _island_periods(tex, got, lab, k, side_len=240, margin=4):
    """the stripe period near the left and the right side of island k, from the rows of what was seen next to each
    side (oblique stripes count too)"""
    isl = lab == k
    seen_len = (got & isl).sum(1)
    seen_len = seen_len[seen_len > 0]
    if len(seen_len) == 0:
        return None, None
    side_len = int(min(side_len, np.median(seen_len) - 2 * margin))
    if side_len < 48:
        return _column_periods(tex, got, isl)
    left, right = [], []
    for y in np.flatnonzero(isl.any(1))[::2]:
        s = np.flatnonzero(got[y] & isl[y])
        if len(s) < side_len + 2 * margin:
            continue
        a = s[0] + margin
        if got[y, a : a + side_len].all():
            left.append(tex[y, a : a + side_len])
        b = s[-1] - margin
        if got[y, b - side_len + 1 : b + 1].all():
            right.append(tex[y, b - side_len + 1 : b + 1])
    pl = stripe_period_rows(np.array(left)) if len(left) >= 10 else None
    pr = stripe_period_rows(np.array(right)) if len(right) >= 10 else None
    if pl is None or pr is None:  # vertical stripes: the column profile is cleaner
        cl, cr = _column_periods(tex, got, isl)
        pl, pr = pl or cl, pr or cr
    return pl, pr


def _column_periods(tex, got, isl, side_len=400):
    rows = isl.any(1)
    seen = (got & isl)[rows]
    frac = seen.sum(0) / max(1, rows.sum())
    good = np.flatnonzero(frac >= 0.5)
    if len(good) < 12:
        return None, None
    prof = (tex[rows] * seen[..., None]).sum(0) / np.maximum(seen.sum(0), 1)[:, None]
    return (
        stripe_period(prof[good[good < good[0] + side_len]]),
        stripe_period(prof[good[good > good[-1] - side_len]]),
    )


def _zone_colour(tex, prints, y, b0, limit, step, n=8, reach=64):
    """the median colour of the n seen texels from b0 going away from the hole (step +1 / -1), prints skipped (a
    logo next to the hole is not the fabric colour)"""
    lo, hi = (b0, min(limit, b0 + reach)) if step > 0 else (max(limit + 1, b0 - reach + 1), b0 + 1)
    lo, hi = max(0, lo), max(0, hi)
    if hi <= lo:
        return tex[y, min(max(b0, 0), tex.shape[1] - 1)]
    seg = np.arange(lo, hi)
    if step < 0:
        seg = seg[::-1]
    if prints is not None:
        keep = prints[y, seg] <= 0.3
        if keep.any():
            seg = seg[keep]
    return np.median(tex[y, seg[:n]], 0)


def _row_fill(tex, got, islands, margin, prints=None):
    """the unseen island texels filled along each row from the nearest seen side (stripes continued with their
    period, plain fabric with the zone colour next to the edge). (texture, filled, distance to what was seen)"""
    out = tex.copy()
    n = got.shape[1]
    nlab, lab = cv2.connectedComponents(islands.astype(np.uint8), connectivity=4)
    periods, centre = {}, {}
    for k in range(1, nlab):
        periods[k] = _island_periods(out, got, lab, k)
        centre[k] = np.flatnonzero((lab == k).any(0)).mean()
    filled = np.zeros_like(got)
    plain = np.zeros_like(got)
    dist = np.full(got.shape, np.inf)
    for y in range(got.shape[0]):
        need = islands[y] & ~got[y]
        if not need.any():
            continue
        d = np.diff(np.r_[0, need.astype(np.int8), 0])
        for a, e in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1):
            k = lab[y, a]
            lseen = a > 0 and got[y, a - 1]
            rseen = e < n - 1 and got[y, e + 1]
            if not (lseen or rseen):
                continue
            period = periods[k][0] if (a + e) / 2 < centre[k] else periods[k][1]
            if lseen and rseen:
                mid = (a + e) // 2
                parts = [("L", a, mid), ("R", mid + 1, e)]
            else:
                parts = [("L", a, e)] if lseen else [("R", a, e)]
            for side, s0, s1 in parts:
                if side == "R":  # the seen texels start at e + 1
                    seg = np.flatnonzero(~got[y, e + 1 :])
                    run = seg[0] if len(seg) else n - e - 1
                    m = margin if run > margin + max(period or 0, 8) else 0
                    b0 = e + 1 + m
                    us = np.arange(s0, b0)
                    if period and run >= m + period:
                        out[y, us] = out[y, b0 + (us - b0) % period]
                    else:
                        out[y, us] = _zone_colour(out, prints, y, b0, b0 + run - m, +1)
                        plain[y, us] = True
                    dist[y, us] = e + 1 - us
                else:  # the seen texels end at a - 1
                    seg = np.flatnonzero(~got[y, :a][::-1])
                    run = seg[0] if len(seg) else a
                    m = margin if run > margin + max(period or 0, 8) else 0
                    b0 = a - 1 - m
                    us = np.arange(b0 + 1, s1 + 1)
                    if period and run >= m + period:
                        out[y, us] = out[y, b0 - (b0 - us) % period]
                    else:
                        out[y, us] = _zone_colour(out, prints, y, b0, a - 1 - run + m, -1)
                        plain[y, us] = True
                    dist[y, us] = us - (a - 1)
                filled[y, us] = True
    if plain.any():  # one zone colour per run: no row-to-row noise
        ys, xs = np.nonzero(plain)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        sm = median_filter(out[y0:y1, x0:x1], size=(FILL_SMOOTH, 1, 1))
        win = plain[y0:y1, x0:x1]
        out[y0:y1, x0:x1][win] = sm[win]
    dist[filled & got] = 0  # margin texels redone next to a seen edge
    return out, filled, dist


def _even_edge(dist, full) -> np.ndarray:
    """the distance of the first seen texel from one end, row by row, made even: the folds of the photo's outline are
    smoothed inwards (at most SIDE_TRIM); rows that are not full (the hem's curve) take the nearest full row's"""
    rows = np.arange(len(dist))
    edge = np.interp(rows, rows[full], dist[full].astype(float))
    even = gaussian_filter1d(maximum_filter1d(edge, SIDE_REACH), SIDE_SMOOTH)
    return np.clip(even, edge, edge + SIDE_TRIM)


def is_hooped(tex, seen) -> bool:
    """a pattern that changes going down more than going across: hoops, gradients (medians: a logo does not count)"""
    t, s = tex[::4, ::4], seen[::4, ::4]
    down = [np.median(row[m], 0) for row, m in zip(t, s) if m.any()]
    across = [np.median(col[m], 0) for col, m in zip(t.transpose(1, 0, 2), s.T) if m.any()]
    v_down, v_across = np.std(down, 0).max(), np.std(across, 0).max()
    return bool(v_down > HOOP_STD and v_down > v_across)


def _common_colour(rgb, colours) -> np.ndarray:
    """the one of the kit's colours that most of the (n, 3) texels have (blends of two colours do not count); the
    first one when none has any"""
    colours = np.asarray(colours, float)
    near = np.linalg.norm(rgb[:, None] - colours[None], axis=2) <= SAME_COLOUR
    return colours[near.sum(0).argmax()]


def plain_sides(tex, got, front, top, colours) -> tuple[np.ndarray, np.ndarray]:
    """the torso front that the front photo does not show, from row top (the armpit) down, when there is no back
    photo. The sides: one of the kit's colours for both, the most common next to the edges; hoops and gradients
    go on row by row. The strip under the hem: each column goes on down. (texture, seen) copies."""
    out, seen_out = np.asarray(tex, float).copy(), got.copy()
    t, f, s = out[top:], front[top:], (got & front)[top:]
    count = s.sum(1)
    if not count.any():
        return out, seen_out
    full = count >= 0.85 * np.median(count[count > 0])
    n = got.shape[1]
    hooped = is_hooped(t, s)
    wide = HOOP_LOOK if hooped else SIDE_LOOK
    ys = np.arange(len(s))
    sides = []  # (the side's texels, the colours next to its edge, which of them were seen)
    for step in (1, -1):
        edge = np.ceil(_even_edge(s[:, ::step].argmax(1), full)).astype(int)
        cols = np.minimum(edge[:, None] + np.arange(wide), n - 1)
        cols = cols if step > 0 else n - 1 - cols
        u = np.arange(n)[None, ::step]
        sides.append((f & (u < edge[:, None]), t[ys[:, None], cols], s[ys[:, None], cols] & full[:, None]))
    common = None if hooped else _common_colour(np.concatenate([look[ok] for _, look, ok in sides]), colours)
    for side, look, ok in sides:
        if hooped:
            rows = np.flatnonzero(ok.any(1))
            col = np.array([np.median(look[y][ok[y]], 0) for y in rows])
            col = median_filter(col, size=(FILL_SMOOTH, 1), mode="nearest")
            t[side] = col[np.abs(ys[:, None] - rows[None]).argmin(1)][np.nonzero(side)[0]]
        else:
            t[side] = common
        s |= side
    last = len(s) - 1 - s[::-1].argmax(0)  # each column's last seen row
    for x in np.flatnonzero(s.any(0)):
        under = f[:, x] & (ys > last[x])
        if under.any():
            t[under, x] = np.median(t[max(0, last[x] - 2 * FILL_MARGIN) : last[x] - FILL_MARGIN + 1, x], 0)
            s[under, x] = True
    seen_out[top:] |= s
    return out, seen_out


def smart_fill(tex, got, islands, prints=None, margin=None) -> np.ndarray:
    """the island texels the photos did not see filled (see the module notes)"""
    margin = FILL_MARGIN if margin is None else margin
    out = np.asarray(tex, float).copy()
    got = got.copy()
    mg = got[:, ::-1] & islands[:, ::-1]
    if prints is not None:
        mg &= prints[:, ::-1] < 0.3
    use = islands & ~got & mg
    out[use] = out[:, ::-1][use]
    got |= use
    hv, hf, hd = _row_fill(out, got, islands, margin, prints)  # around the body (side bands)
    vv, vf, vd = _row_fill(
        out.transpose(1, 0, 2), got.T, islands.T, margin, None if prints is None else prints.T
    )  # up and down (shoulder tops, hem)
    vv, vf, vd = vv.transpose(1, 0, 2), vf.T, vd.T
    use_v = vf & (~hf | (vd < hd))  # the direction with the nearer seen texel
    out = np.where(use_v[..., None], vv, hv)
    filled = got | hf | vf
    if (islands & ~filled).any():
        out = inpaint(out, filled, islands)
    return out


def inpaint(tex, got, islands) -> np.ndarray:
    """the island texels the photos do not reach filled (Telea inpainting, at half resolution)"""
    need = islands & ~got
    s = got.shape[0]
    small = cv2.resize(tex.astype(np.float32), (s // 2, s // 2), interpolation=cv2.INTER_AREA)
    g = cv2.resize(got.astype(np.uint8), (s // 2, s // 2), interpolation=cv2.INTER_NEAREST)
    filled = cv2.inpaint(np.clip(small, 0, 255).astype(np.uint8), (g == 0).astype(np.uint8), 9, cv2.INPAINT_TELEA)
    big = cv2.resize(filled, (s, s), interpolation=cv2.INTER_LINEAR).astype(float)
    out = tex.copy()
    out[need] = big[need]
    return out
