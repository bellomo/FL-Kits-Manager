"""The texels of a mapped kit texture that no photo saw, filled; the stripe edges of the torso made straight (pixel
mapping of kits from photos).

smart_fill, in order:
  1. the mirrored texel (the shirt is left/right symmetric in the UV layout, u -> 1 - u) when that was seen and is not
     a print (logos are not symmetric);
  2. along the row (around the body: side bands) or the column (shoulder tops, hem), whichever reaches a seen texel
     sooner: stripes continued with their period, plain fabric with the zone colour next to the edge (not the edge
     itself, which can be backdrop fringe);
  3. what is left (nothing seen either way): Telea inpainting.
straighten: the vertical stripe edges tracked row by row, fitted with a gentle curve, every row moved sideways so the
edges land on their curves (the wobble comes from the folds near the sides of the shirt).
"""

import cv2
import numpy as np
from scipy.ndimage import median_filter

FILL_SMOOTH = 9  # zone-colour fills: median over this many neighbouring runs (no bar pattern)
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


def _track(g, ok, y0, u0, thr, win, gap):
    """an edge (ridge of g) followed up and down from (y0, u0): its rows and sub-texel positions"""
    h, w = g.shape
    out = {y0: float(u0)}
    for step in (1, -1):
        u, miss, y = float(u0), 0, y0
        while True:
            y += step
            if y < 0 or y >= h or miss > gap:
                break
            a, b = int(max(1, round(u) - win)), int(min(w - 2, round(u) + win))
            if b <= a:
                break
            seg = g[y, a : b + 1] * ok[y, a : b + 1]
            i = int(seg.argmax())
            if seg[i] < thr * 0.5:
                miss += 1
                continue
            c = a + i
            gl, gc, gr = g[y, c - 1], g[y, c], g[y, c + 1]
            den = gl - 2 * gc + gr
            u = c + (0.5 * (gl - gr) / den if den < 0 else 0.0)
            out[y] = u
            miss = 0
    ys = np.array(sorted(out))
    return ys, np.array([out[y] for y in ys])


def _robust_poly(x, y, deg, delta=1.5, rounds=4):
    w = np.ones(len(x))
    for _ in range(rounds):
        c = np.polyfit(x, y, deg, w=np.sqrt(w))
        r = np.abs(np.polyval(c, x) - y)
        w = np.where(r < delta, 1.0, delta / np.maximum(r, 1e-9))
    return c


def straighten_field(tex, mask, thr=60.0, win=4, gap=40, deg=2, fade=30, max_shift=25, seed_step=50):
    """the sideways shift of every texel that makes the vertical stripe edges in mask straight (or very gently
    curved): each edge tracked row by row and fitted with a robust low-degree curve u(v); between edges the shift is
    interpolated, past the last edge it fades out. None without edges."""
    t = np.asarray(tex, float)
    h, w = mask.shape
    rows = np.flatnonzero(mask.any(1))
    if len(rows) == 0:
        return None
    min_len = max(60, int(0.25 * (rows[-1] - rows[0])))
    inner = cv2.erode(mask.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    b = cv2.GaussianBlur(t.astype(np.float32), (0, 0), 1.2)
    g = np.zeros((h, w), np.float32)
    g[:, :-1] = np.abs(np.diff(b, axis=1)).sum(-1)
    ok = inner & np.roll(inner, -1, 1)
    gm = g * ok
    tracks, taken = [], np.zeros((h, w), bool)
    for y in range(rows[0] + seed_step // 2, rows[-1], seed_step):
        r = gm[y]
        for u in np.flatnonzero((r > thr) & (r >= np.roll(r, 1)) & (r >= np.roll(r, -1))):
            if taken[y, max(0, u - 2) : u + 3].any():
                continue
            ys, us = _track(g, ok, y, u, thr, win, gap)
            ui = np.clip(np.round(us).astype(int), 0, w - 1)
            for dx in (-2, -1, 0, 1, 2):
                taken[ys, np.clip(ui + dx, 0, w - 1)] = True
            if ys[-1] - ys[0] >= min_len:
                tracks.append((ys, us))
    if not tracks:
        return None
    shift = np.zeros((h, w), np.float32)
    anchors = [[] for _ in range(h)]
    for ys, us in tracks:
        span = max(1.0, float(np.ptp(ys)))
        c = _robust_poly((ys - ys.mean()) / span, us, deg)
        yy = np.arange(ys[0], ys[-1] + 1)
        obs = np.interp(yy, ys, us)
        obs = np.convolve(np.pad(obs, 2, mode="edge"), np.ones(5) / 5, "valid")
        fit = np.polyval(c, (yy - ys.mean()) / span)
        for y, f, o in zip(yy, fit, obs):
            anchors[y].append((f, o))
    uu = np.arange(w, dtype=float)
    for y in range(h):
        if not anchors[y]:
            continue
        a = sorted(anchors[y])
        f = np.array([p[0] for p in a])
        o = np.array([p[1] for p in a])
        keep = np.r_[True, np.diff(o) > 0.5] & np.r_[True, np.diff(f) > 0.5]
        f, o = f[keep], o[keep]
        row = np.interp(uu, f, np.clip(o - f, -max_shift, max_shift))
        row[uu < f[0]] *= np.clip(1 - (f[0] - uu[uu < f[0]]) / fade, 0, 1)
        row[uu > f[-1]] *= np.clip(1 - (uu[uu > f[-1]] - f[-1]) / fade, 0, 1)
        shift[y] = row
    return cv2.GaussianBlur(shift, (1, 0), sigmaX=0.1, sigmaY=2.0)


def straighten(tex, mask) -> np.ndarray:
    """the vertical stripe edges in mask made straight (or very gently curved); only mask changes"""
    t = np.asarray(tex, float)
    shift = straighten_field(t, mask)
    if shift is None:
        return t.copy()
    h, w = mask.shape
    mx = (np.arange(w, dtype=np.float32)[None, :] + shift).astype(np.float32)
    my = np.repeat(np.arange(h, dtype=np.float32)[:, None], w, 1)
    out = cv2.remap(t.astype(np.float32), mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(float)
    return np.where(mask[..., None], out, t)
