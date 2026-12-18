"""A kit's shirt from its photos by pixel mapping: every texel of the game's shirt model takes its colour from the
point of the photo that shows it.

  photo -> cut out (cutout.py), folds and shadows taken away (deshade.py)
  -> the model seen from the front (or the back) and the photo: outlines and landmarks (outline.py)
  -> torso: a smooth, nearly affine map model -> photo fitted to the landmarks and the outline (smoothmap.py),
     symmetric; sleeves: the same from each sleeve's outline and landmarks
  -> each texel from the view that faces it best; texels near the outline that look like backdrop are dropped
  -> unseen texels filled (fill.py): the sides go on with the colours of the front up to the back
  -> user rules (11/12, 15/12): no back photo -> the back in the kit's main colour; sleeves (short and long) always
     plain, in the colour they have on the photo (the main one when striped); the number colour is the kit's
     other, darker colour (kitcolours.py)
  -> outside the shirt: the base texture (the kit's current one)

The long sleeves have their own place in the texture (top sides) and are painted plain; their cuff band shares the
texture with the shorts and the torso's sides, so it keeps what is there.
"""

from typing import NamedTuple

import cv2
import numpy as np
from PIL import Image

from flkm.game import fmdl
from flkm.photokit import cutout, deshade, fill, kitcolours, models, outline, smoothmap, uvraster

SHIRT, SLEEVE, COLLAR, LONG_SLEEVE = models.SHIRT, models.SLEEVE, models.COLLAR, models.LONG_SLEEVE
VIEW = 1024  # worn-view size for the masks and landmarks
GRAZE = 0.35  # facing (normal . view) below this: seen too obliquely, not taken from the photo
EDGE_FRAC = 0.01  # photo pixels this close to the outline (a share of the shirt width) are not trusted
CUFF_TOL = 0.015  # sleeve opening: allowed bend, a share of the shirt width
SLEEVE_K = 16  # outline points per sleeve piece
TORSO_LAMBDA = 10.0  # torso map smoothing: stiffer = closer to an axis-aligned affine map, logos stay upright
LONG_SLEEVE_TOP = 0.4  # long-sleeve meshes whose UVs lie above this (v) are the sleeves; the rest is the cuff band


class Shirt(NamedTuple):
    texture: np.ndarray  # 2048 x 2048 x 3 uint8
    painted: np.ndarray  # the texels made here (the rest is the base texture)
    main: np.ndarray | None  # the kit's main colour (RGB), None when the photo showed no torso front
    number: np.ndarray | None  # the number colour
    light: np.ndarray | None  # the lighter of the kit's two colours (plain socks)
    dark: np.ndarray | None  # the darker one (plain shorts)
    photos: dict  # view -> what the cutout found (mask kind, flags, white balance, palette size)
    back: str = "plain"  # how the back without a photo was made (back.KINDS)


def load(game, kit_models: models.KitModels = models.KitModels()) -> list[fmdl.Mesh] | None:
    """the meshes of the kit's shirt models in the game (GameFiles), long sleeves included; None without all of them"""
    found = models.meshes(game, kit_models, (SHIRT, SLEEVE, COLLAR, LONG_SLEEVE))
    return None if found is None else [m for part in (SHIRT, SLEEVE, COLLAR, LONG_SLEEVE) for m in found[part]]


def edge_band(pmask, y_top, frac=EDGE_FRAC) -> np.ndarray:
    """the photo pixels within frac x shirt width of the outline, below y_top (the shoulders: the neck trim stays):
    the sides and the hem, where the backdrop bleeds in and the edge is shadowed"""
    cols = np.flatnonzero(pmask.any(0))
    width = (cols[-1] - cols[0] + 1) if len(cols) else 0
    dist = cv2.distanceTransform(pmask.astype(np.uint8), cv2.DIST_L2, 3)
    rows = np.arange(pmask.shape[0])[:, None] > y_top
    return pmask & (dist < frac * width) & rows


def sleeve_edge_band(pmask, cuffs, frac=EDGE_FRAC) -> np.ndarray:
    """sleeves: the photo pixels near the outline, except along the cuff openings (cuffs: (point, point) pairs)"""
    band = edge_band(pmask, -1, frac)
    cols = np.flatnonzero(pmask.any(0))
    bw = frac * ((cols[-1] - cols[0] + 1) if len(cols) else 0)
    keep = np.zeros(pmask.shape, np.uint8)
    for a, b in cuffs:
        cv2.line(
            keep,
            tuple(int(round(v)) for v in a),
            tuple(int(round(v)) for v in b),
            1,
            thickness=max(3, int(round(2.5 * bw))),
        )
    return band & (keep == 0)


def backdrop_colour(img, pmask) -> np.ndarray:
    """the median colour of the photo outside the shirt (NaN for one that is all shirt, or None: no backdrop)"""
    out = np.asarray(img, float)[..., :3][~pmask] if img is not None else []
    return np.median(out, 0) if len(out) else np.full(3, np.nan)


def backdrop_like(cols, bg, shirt, mix=0.6) -> np.ndarray:
    """the samples that are backdrop or mostly backdrop: a pixel on the outline mixes the backdrop with the shirt
    colour next to it; it is bad when it lies nearer the backdrop end than `mix` along that segment"""
    cols = np.asarray(cols, float)[..., :3]
    if not np.all(np.isfinite(bg)):
        return np.zeros(len(cols), bool)
    shirt = np.broadcast_to(np.asarray(shirt, float), cols.shape)
    d = shirt - bg
    l2 = np.maximum((d * d).sum(-1), 1e-6)
    t = ((cols - bg) * d).sum(-1) / l2  # 0 = backdrop, 1 = shirt
    off = np.linalg.norm(cols - (bg + t[:, None] * d), axis=-1)
    near_bg = np.linalg.norm(cols - bg, axis=-1) < 30
    return near_bg | ((t < mix) & (off < 40) & (np.sqrt(l2) > 40))


def view_weight(nz, inside, graze=GRAZE) -> np.ndarray:
    """how much a photo sample counts for its texel: facing squared, 0 outside the shirt and where the surface is
    seen too obliquely (one photo pixel would be stretched over many texels)"""
    return np.clip(nz, 0.05, 1) ** 2 * inside * (nz >= graze)


def sample_bilinear(arr, px, py, width=4096) -> np.ndarray:
    """the bilinear colour of arr at float coordinates (cv2.remap in blocks: it takes at most 32767 columns)"""
    n = len(px)
    rows = -(-n // width)
    pad = rows * width - n
    mx = np.r_[px, np.zeros(pad)].astype(np.float32).reshape(rows, width)
    my = np.r_[py, np.zeros(pad)].astype(np.float32).reshape(rows, width)
    out = cv2.remap(arr, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out.reshape(-1, arr.shape[2])[:n]


def _seam_top(edges, mask, c, top_m, arm_y, side):
    """the top of the sleeve seam on one side: the torso edge near the top, and the outline above it"""
    left, right = edges
    y = top_m + int(0.15 * (arm_y - top_m)) if top_m is not None else int(c[:, 1].min())
    x = (right if side == "r" else left)[y]
    return x, outline.outline_above(mask, x)


def view_samples(meshes, view, photo, box, pmask, extra, photo_orig):
    """for one view: the texel coordinates, photo colours (with the extra channel) and weights of every texel the
    view shows"""
    uv_lo, depth_lo, mid_lo = uvraster.uvmap(meshes, view, VIEW, box)
    mmask = ~np.isnan(uv_lo[..., 0])
    parts = np.array([m.part for m in meshes] + [""])
    body = mmask & (parts[mid_lo] != SLEEVE)
    pts_m, cm, im_ = outline.landmarks(outline.contour(mmask))
    edges_m = outline.mesh_edges(body)
    ratio = outline.seam_ratios(*edges_m, pts_m, cm)
    pts_p, cp, ip_ = outline.landmarks(outline.contour(pmask))
    edges_p = outline.photo_edges(pmask, pts_p, cp, ip_, ratio)
    arm_y = (pts_m["arm_r"][1] + pts_m["arm_l"][1]) / 2

    tm = uvraster.texel_map(meshes, view, box, VIEW, uvraster.TEX, depth_lo)
    ok = tm["visible"]
    tv, tu = np.nonzero(ok)
    mx, my = tm["x"][ok], tm["y"][ok]
    part = parts[tm["part"][ok]]
    nzv = tm["nz"][ok]
    px, py = np.empty(len(mx)), np.empty(len(mx))
    sleeve = part == SLEEVE
    top_m = int(cm[:, 1].min())
    seam_m = {s: _seam_top(edges_m, mmask, cm, top_m, arm_y, s) for s in ("r", "l")}
    seam_p = {s: _seam_top(edges_p, pmask, cp, None, None, s) for s in ("r", "l")}
    # torso: a smooth, nearly affine map fitted to reliable points (landmarks, seam tops, outline), made symmetric
    src, dst, wts = outline.torso_pairs(cm, im_, pts_m, cp, ip_, pts_p, [(seam_m[s], seam_p[s]) for s in ("r", "l")])
    ax_m = (pts_m["neck"][0] + pts_m["hem_c"][0]) / 2.0
    ax_p = (pts_p["neck"][0] + pts_p["hem_c"][0]) / 2.0
    src, dst, wts = outline.symmetrize(src, dst, wts, ax_m, ax_p)
    q = smoothmap.fit(src, dst, wts, lam=TORSO_LAMBDA)(np.c_[mx, my][~sleeve])
    px[~sleeve], py[~sleeve] = q[:, 0], q[:, 1]
    middle = edges_m[0][int(arm_y)] + (edges_m[1][int(arm_y)] - edges_m[0][int(arm_y)]) / 2
    for side in ("r", "l"):
        sel = sleeve & ((mx > middle) == (side == "r"))
        if not sel.any():
            continue
        sl = []
        for pts, c, ix, st in ((pts_m, cm, im_, seam_m[side]), (pts_p, cp, ip_, seam_p[side])):
            if side == "r":
                k = outline.nearest_index(c, st, ix["neck"], ix["tip_r"])
                lo, hi = k, ix["arm_r"]
            else:
                k = outline.nearest_index(c, st, ix["tip_l"], len(c) - 1)
                lo, hi = ix["arm_l"], k
            pts["cuff_" + side] = outline.cuff_opening(
                c, ix["tip_" + side], ix["arm_" + side], CUFF_TOL * np.ptp(c[:, 0])
            )
            ia = ix["arm_" + side]
            ic = [outline.nearest_index(c, p, lo, hi) for p in pts["cuff_" + side]]
            sl.append(outline.sleeve_pairs(c, [k, ic[0], ic[1], ia], SLEEVE_K, k, ia))
        wts = np.r_[np.full(4, 5.0), np.ones(len(sl[0]) - 4)]
        q = smoothmap.fit(sl[0], sl[1], wts)(np.c_[mx[sel], my[sel]])
        px[sel], py[sel] = q[:, 0], q[:, 1]

    arr = np.dstack([np.asarray(photo.convert("RGB"), np.float32), extra.astype(np.float32)])
    pxi = np.clip(np.round(px).astype(int), 0, arr.shape[1] - 1)
    pyi = np.clip(np.round(py).astype(int), 0, arr.shape[0] - 1)
    band = edge_band(pmask, max(pts_p["sh_r"][1], pts_p["sh_l"][1]))
    inside = pmask[pyi, pxi] & ~(band[pyi, pxi] & ~sleeve & (part != COLLAR))
    sband = sleeve_edge_band(pmask, [pts_p[k] for k in ("cuff_r", "cuff_l") if k in pts_p])
    inside &= ~(sband[pyi, pxi] & sleeve)
    col = sample_bilinear(arr, px, py)
    # near the outline, samples that are (mostly) backdrop colour are not trusted, whatever part they are on
    bg = backdrop_colour(photo_orig, pmask)
    cols_w = np.flatnonzero(pmask.any(0))
    bw = EDGE_FRAC * (cols_w[-1] - cols_w[0] + 1)
    dist = cv2.distanceTransform(pmask.astype(np.uint8), cv2.DIST_L2, 3)
    near = dist[pyi, pxi] < 3 * bw
    if near.any():
        # the shirt colour next to each near-outline sample: the photo blurred inside the mask
        k = int(4 * bw) | 1
        core = cv2.erode(pmask.astype(np.uint8), np.ones((k, k), np.uint8)) > 0
        far = (
            cv2.GaussianBlur(arr[..., :3] * core[..., None], (3 * k, 3 * k), 0)
            / np.maximum(cv2.GaussianBlur(core.astype(np.float32), (3 * k, 3 * k), 0), 1e-3)[..., None]
        )
        bad = backdrop_like(col[near, :3], bg, far[pyi[near], pxi[near]])
        inside[np.flatnonzero(near)[bad]] = False
    return tu, tv, col, view_weight(nzv, inside)


def torso_back_plain(tex, got, pos, torso, colour):
    """no back photo: the unseen torso back texels in one plain colour (a copied front brings logos and wrong
    patterns). (texture, seen) copies."""
    out = np.asarray(tex, float).copy()
    got = got.copy()
    ys, xs, front = uvraster.front_back(pos, torso)
    dst = ~front & ~got[ys, xs]
    out[ys[dst], xs[dst]] = colour
    got[ys[dst], xs[dst]] = True
    return out, got


def long_sleeves(meshes, size=None) -> np.ndarray:
    """the texels of the long sleeves (their cuff band left out)"""
    size = size or uvraster.TEX
    m = np.zeros((size, size), np.uint8)
    for me in meshes:
        if me.part == LONG_SLEEVE and me.uv[:, 1].max() < LONG_SLEEVE_TOP:
            cv2.fillPoly(m, list((me.uv[me.faces] * size).round().astype(np.int32)), 1)
    return m > 0


def shirt(meshes, photos: dict, base: Image.Image | None, sess, samples=None) -> Shirt:
    """the shirt of a kit from its photos: photos {"front": image, "back": image or None}; base: the texture outside
    the shirt (black without one); sess: the U2-Net session or None (GrabCut); samples: what takes the texels' colours
    from a photo (view_samples when not given; fm.py has another)"""
    samples = samples or view_samples
    size = uvraster.TEX
    body = [m for m in meshes if m.part != LONG_SLEEVE]
    box = uvraster.bounds(body)
    best_w = np.zeros((size, size))
    tex = np.zeros((size, size, 4))  # RGB + print weight (0..255)
    info = {}
    for view in ("front", "back"):
        ph = photos.get(view)
        if ph is None:
            continue
        ph, pmask, info[view] = cutout.prepare(ph, sess)
        orig = None if info[view]["mask"] == "alpha" else np.asarray(ph, np.float32)
        fl = deshade.deshade(np.asarray(ph), pmask)
        info[view]["palette"] = len(fl["palette"])
        tu, tv, col, w = samples(body, view, Image.fromarray(fl["albedo"]), box, pmask, fl["print"] * 255, orig)
        win = w > best_w[tv, tu]  # each texel from the view facing it best
        tex[tv[win], tu[win]] = col[win]
        best_w[tv[win], tu[win]] = w[win]
    got = best_w > 0
    islands = uvraster.uv_islands(body)
    prints = np.where(got, tex[..., 3] / 255.0, 0).astype(np.float32)
    # the kit's colours from the seen torso front
    pos, _ = uvraster.texel_positions(body)
    tmask = uvraster.torso_mask(body)
    ys, xs, front = uvraster.front_back(pos, tmask)
    fm = np.zeros(got.shape, bool)
    fm[ys[front], xs[front]] = True
    main, number = kitcolours.kit_colours(tex[..., :3], fm & got)
    rgb = tex[..., :3]
    plain_back = photos.get("back") is None and main is not None
    seen = got
    if plain_back:
        armpit = max(np.flatnonzero(r.any(1))[-1] for r in uvraster.sleeve_regions(body)) + 1
        rgb, seen = fill.plain_sides(rgb, got, fm, armpit, kitcolours.palette(rgb, fm & got)[:2])
    rgb = fill.smart_fill(rgb, seen, islands, prints=prints)
    if plain_back:  # after the fill: the sides take the front's colours, not the back's
        rgb, _ = torso_back_plain(rgb, got, pos, tmask, main)
    painted = islands | got
    if main is not None:
        short = np.any(uvraster.sleeve_regions(body), 0)
        colours = kitcolours.palette(tex[..., :3], fm & got)
        sleeves = long_sleeves(meshes)
        rgb[short | sleeves] = kitcolours.sleeve_colour(tex[..., :3], got, short, main, colours)
        painted = painted | sleeves
    if base is not None:
        b = np.asarray(base.convert("RGB").resize((size, size)), float)
        rgb = np.where(painted[..., None], rgb, b)
    light, dark = kitcolours.kit_pair(rgb, fm & got)
    return Shirt(np.clip(rgb, 0, 255).astype(np.uint8), painted, main, number, light, dark, info)
