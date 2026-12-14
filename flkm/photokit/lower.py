"""A kit's shorts and socks (pixel mapping of kits from photos), on the game's models: the shorts `pants_001` (one UV
chart per leg, the lower left and right blocks of the texture) and the long socks (the side blocks).

  shorts photo (a flat-lay front): the front of each leg laid flat like the photo, mapped onto it with a smooth
      symmetric map fitted to the outline and its landmarks (like the torso); back, sides and crotch in the shorts'
      dominant colour
  socks photo (a side view): the colours by height (cuff, hoops, leg, heel and toe) read near both edges of the sock
      and laid all round each sock at the same relative height; small prints (a crest) are not kept
  without photos (user rule 11/12): shorts in the kit's darker colour, socks in the lighter one; plain shorts get the
      crest on the right leg and the maker's logo on the left one, where the game's kits have them
"""

from typing import NamedTuple

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import median_filter

from flkm.game import fmdl
from flkm.photokit import cutout, deshade, kitcolours, mapping, models, outline, smoothmap, uvraster

SHORTS_KEYS = ("waist_l", "waist_r", "hem_r", "inner_r", "crotch", "inner_l", "hem_l")
SHORTS_K = 24  # outline points per piece between two landmarks
W_LAND, W_CROTCH = 5.0, 1.0  # the crotch of a flat-lay photo is much shorter than on the worn model
SOCK_BINS = 256
SOCK_EDGES = (0.04, 0.14, 0.86, 0.96)  # the two edge bands, as percentiles of the sock's columns in the row
SOCK_EDGE_DE = 35.0  # the left and right band must agree (Lab dE), else the row is skipped (crest, lettering)
# where the game's kits have the crest (right leg, the left block) and the maker's logo (left leg, the right block)
# on the shorts: boxes (x0, y0, x1, y1) on a 2048 texture, from the PES UV guide and real kits
CREST_BOX = (89, 1597, 175, 1681)
MAKER_BOX = (1899, 1597, 1971, 1679)
LOGO_MIN_CONTRAST = 2.5  # the maker's logo on the shorts: below this contrast it is drawn black or white


class Kit(NamedTuple):
    texture: np.ndarray  # 2048 x 2048 x 3 uint8: shirt, shorts and socks
    number: np.ndarray | None  # the number colour
    shorts: np.ndarray | None  # the plain shorts colour (None: from the photo, or no kit colours)
    socks: np.ndarray | None  # the plain socks colour (None: from the photo, or no kit colours)


class Lower:
    """The shorts and socks models, with what is computed from them once (masks, the flat front of the shorts)."""

    def __init__(self, shorts: list[fmdl.Mesh], socks: list[fmdl.Mesh]):
        self.shorts, self.socks = shorts, socks
        self._flat = None

    def shorts_mask(self) -> np.ndarray:
        """the texels of the shorts (both legs)"""
        return uvraster.uv_islands(self.shorts)

    def socks_mask(self) -> np.ndarray:
        """the texels of the socks, minus any shorts texel (the islands are grown a little)"""
        return uvraster.uv_islands(self.socks) & ~self.shorts_mask()

    def flat_front(self) -> dict:
        """The front of the shorts laid flat like a flat-lay photo. Each leg (x < 0 / x >= 0) is unrolled around its
        own axis (centre and radius per height): the outer half by arc length (the side seam lands where a flat-lay
        shows it, not foreshortened), the inner half as seen from the front (unrolled it would overlap the other leg
        at the crotch). Front = |angle| <= 90 deg (+z is the front). dict(tv, tu, U, V: the front texels and their
        pixel in the flat image, mask: the flat silhouette)"""
        if self._flat is None:
            self._flat = _flat_front(self.shorts, mapping.VIEW)
        return self._flat


def load(game, kit_models: models.KitModels = models.KitModels()) -> Lower | None:
    """the kit's shorts and socks models in the game (GameFiles), or None without them"""
    found = models.meshes(game, kit_models, (models.SHORTS, models.SOCKS_PART))
    return None if found is None else Lower(found[models.SHORTS], found[models.SOCKS_PART])


def _flat_front(meshes, size, nbins=32) -> dict:
    pos, chart = uvraster.texel_positions(meshes)
    tv, tu = np.nonzero(chart > 0)
    p = pos[tv, tu]
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    u = np.empty(len(p))
    front = np.zeros(len(p), bool)
    for leg in (x < 0, x >= 0):
        yy = y[leg]
        b = np.minimum(((yy - yy.min()) / max(np.ptp(yy), 1e-9) * nbins).astype(int), nbins - 1)
        st = {}
        for name, v, f in (
            ("xmin", x[leg], np.minimum),
            ("xmax", x[leg], np.maximum),
            ("zmin", z[leg], np.minimum),
            ("zmax", z[leg], np.maximum),
        ):
            a = np.full(nbins, np.inf if f is np.minimum else -np.inf)
            f.at(a, b, v)
            st[name] = a
        cx = ((st["xmin"] + st["xmax"]) / 2)[b]
        cz = ((st["zmin"] + st["zmax"]) / 2)[b]
        r = (((st["xmax"] - st["xmin"]) + (st["zmax"] - st["zmin"])) / 4)[b]
        th = np.arctan2(x[leg] - cx, z[leg] - cz)
        outer = (th < 0) if (x[leg].mean() < 0) else (th > 0)
        u[leg] = np.where(outer, cx + r * th, x[leg])
        front[leg] = np.abs(th) <= np.pi / 2
    uf, vf = u[front], y[front]
    s = 0.9 * size / max(np.ptp(uf), np.ptp(vf))
    big_u = (uf - uf.min()) * s + 0.05 * size
    big_v = (vf.max() - vf) * s + 0.05 * size
    m = np.zeros((size, size), np.uint8)
    m[np.clip(np.round(big_v).astype(int), 0, size - 1), np.clip(np.round(big_u).astype(int), 0, size - 1)] = 1
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    return dict(tv=tv[front], tu=tu[front], U=big_u, V=big_v, mask=cutout.solid(m))


def shorts_landmarks(mask) -> tuple[dict, np.ndarray, dict]:
    """the landmarks of a shorts silhouette (image coordinates, y down): the waist corners, the outer and inner hem
    corners of each leg, the crotch (the top of the gap between the legs). (points, outline, outline indices)"""
    c = outline.contour(mask)
    x, y = c[:, 0], c[:, 1]
    w, h, top = np.ptp(x), np.ptp(y), y.min()
    idx = {
        "waist_l": int(np.argmin(x + y)),
        "waist_r": int(np.argmin(-x + y)),
        "hem_l": int(np.argmax(-x + y)),
        "hem_r": int(np.argmax(x + y)),
    }
    xc = (x[idx["waist_l"]] + x[idx["waist_r"]]) / 2
    cand = np.flatnonzero((y > top + 0.25 * h) & (np.abs(x - xc) < 0.15 * w))
    if len(cand) == 0:
        cand = np.flatnonzero(y > top + 0.25 * h)
    cr = int(cand[np.argmin(y[cand])])
    idx["crotch"] = cr
    lo = np.flatnonzero((x < x[cr]) & (y >= y[cr]))
    ro = np.flatnonzero((x > x[cr]) & (y >= y[cr]))
    idx["inner_l"] = int(lo[np.argmax(x[lo] + y[lo])]) if len(lo) else cr
    idx["inner_r"] = int(ro[np.argmax(-x[ro] + y[ro])]) if len(ro) else cr
    return {k: c[i].copy() for k, i in idx.items()}, c, idx


def shorts_pairs(mask_model, mask_photo, k=SHORTS_K) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """matching points model -> photo: the 7 landmarks, then k outline points at equal arc length on each piece
    between two landmarks (in the model's outline order). (model xy, photo xy, weights)"""
    pm, cm, im_ = shorts_landmarks(mask_model)
    pp, cp, ip_ = shorts_landmarks(mask_photo)
    keys = sorted(SHORTS_KEYS, key=lambda q: im_[q])
    src = [pm[q] for q in keys]
    dst = [pp[q] for q in keys]
    w = [W_CROTCH if q == "crotch" else W_LAND for q in keys]
    for a, b in zip(keys, keys[1:] + keys[:1]):
        src.extend(outline.piece(cm, im_[a], im_[b], k))
        dst.extend(outline.piece(cp, ip_[a], ip_[b], k))
        w.extend([1.0] * k)
    return np.array(src, float), np.array(dst, float), np.array(w, float)


def _prepared(photo, sess):
    """(the photo without folds and shadows, the garment's mask)"""
    photo, pmask, _ = cutout.prepare(photo, sess)
    return deshade.deshade(np.asarray(photo), pmask)["albedo"], pmask


def shorts_from_photo(low: Lower, tex, photo, sess) -> np.ndarray:
    """the shorts texels from a flat-lay front photo: the front of each leg mapped onto the photo, every other shorts
    texel (back, sides, crotch) in the shorts' dominant colour (a copy of tex)"""
    rgb, pmask = _prepared(photo, sess)
    fl = low.flat_front()
    src, dst, w = shorts_pairs(fl["mask"], pmask)
    pm, _, _ = shorts_landmarks(fl["mask"])
    pp, _, _ = shorts_landmarks(pmask)
    ax_m = (pm["waist_l"][0] + pm["waist_r"][0] + 2 * pm["crotch"][0]) / 4
    ax_p = (pp["waist_l"][0] + pp["waist_r"][0] + 2 * pp["crotch"][0]) / 4
    src, dst, w = outline.symmetrize(src, dst, w, ax_m, ax_p)
    q = smoothmap.fit(src, dst, w, lam=mapping.TORSO_LAMBDA)(np.c_[fl["U"], fl["V"]])
    tv, tu = fl["tv"], fl["tu"]
    xi = np.clip(np.round(q[:, 0]).astype(int), 0, pmask.shape[1] - 1)
    yi = np.clip(np.round(q[:, 1]).astype(int), 0, pmask.shape[0] - 1)
    inside = pmask[yi, xi] & ~mapping.edge_band(pmask, 0)[yi, xi]
    col = mapping.sample_bilinear(rgb.astype(np.float32), q[:, 0], q[:, 1])
    fab = rgb[pmask].astype(float)
    sh = low.shorts_mask()
    out = np.asarray(tex, float).copy()
    out[sh] = kitcolours.dominant_colour(fab[:: max(1, len(fab) // 40000)])
    out[tv[inside], tu[inside]] = col[inside][:, :3]
    out[~sh] = np.asarray(tex, float)[~sh]
    return out


def sock_profile(rgb, mask, n=SOCK_BINS) -> np.ndarray | None:
    """the colour of the sock by height, top (0) to bottom (n - 1): per photo row, the colour near both edges of the
    sock (hoops run all round and reach both edges; a crest or a logo sits in the middle, and a row whose two edges
    disagree is skipped); rows resampled to n bins and median-smoothed. None when no row can be read."""
    rows = np.flatnonzero(mask.sum(1) >= 3)
    if len(rows) == 0:
        return None
    r0, r1 = rows.min(), rows.max()
    out = np.full((r1 - r0 + 1, 3), np.nan)
    for r in rows:
        xs = np.flatnonzero(mask[r])
        # one sock only: the first run of the row from the left (photos often show two socks side by side, at
        # different heights)
        brk = np.flatnonzero(np.diff(xs) > 1)
        if len(brk):
            runs = np.split(xs, brk + 1)
            big = [q for q in runs if len(q) >= 5]
            xs = big[0] if big else runs[0]
        q = np.percentile(xs, [100 * v for v in SOCK_EDGES])
        left = xs[(xs >= q[0]) & (xs <= q[1])]
        right = xs[(xs >= q[2]) & (xs <= q[3])]
        if len(left) and len(right):
            cl = np.median(rgb[r, left].reshape(-1, 3).astype(float), 0)
            cr = np.median(rgb[r, right].reshape(-1, 3).astype(float), 0)
            lab = kitcolours.to_lab(np.array([cl, cr]))
            if np.linalg.norm(lab[0] - lab[1]) <= SOCK_EDGE_DE:
                out[r - r0] = (cl + cr) / 2
    ok = ~np.isnan(out[:, 0])
    if not ok.any():
        return None
    t = np.linspace(0, 1, len(out))
    prof = np.stack([np.interp(np.linspace(0, 1, n), t[ok], out[ok, c]) for c in range(3)], 1)
    return median_filter(prof, size=(max(3, n // 64) | 1, 1), mode="nearest")


def socks_from_photo(low: Lower, tex, photo, sess) -> np.ndarray:
    """the socks texels from a side photo of the sock: the colours by height laid all round each sock at the same
    relative height (top of the sock = 0, floor = 1) (a copy of tex; unchanged when no row of the photo can be read)"""
    rgb, pmask = _prepared(photo, sess)
    prof = sock_profile(rgb, pmask)
    out = np.asarray(tex, float).copy()
    if prof is None:
        return out
    so = low.socks_mask()
    pos, chart = uvraster.texel_positions(low.socks)
    y = pos[..., 1]
    used = (chart > 0) & so
    y0, y1 = y[used].max(), y[used].min()
    height = (y0 - y[used]) / max(y0 - y1, 1e-9)
    out[used] = prof[np.clip(np.round(height * (len(prof) - 1)).astype(int), 0, len(prof) - 1)]
    rest = so & ~used  # the grown island border: the colour of the nearest texel
    if rest.any():
        iy, ix = np.nonzero(rest)
        _, lab = cv2.distanceTransformWithLabels(
            (~used).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
        )
        src = np.zeros(lab.max() + 1, int)
        uy, ux = np.nonzero(used)
        src[lab[uy, ux]] = np.arange(len(uy))
        j = src[lab[iy, ix]]
        out[iy, ix] = out[uy[j], ux[j]]
    return out


def paste_logo(tex, logo: Image.Image, box, colour=None) -> np.ndarray:
    """a copy of tex with the logo (its transparency kept) fitted in the box (x0, y0, x1, y1 on a 2048 texture,
    scaled to the texture's size), centred; colour: the logo drawn in one colour (its shape only)"""
    out = np.asarray(tex, float).copy()
    s = out.shape[0] / 2048
    x0, y0, x1, y1 = (round(v * s) for v in box)
    logo = logo.convert("RGBA")
    k = min((x1 - x0) / logo.width, (y1 - y0) / logo.height)
    w, h = max(1, round(logo.width * k)), max(1, round(logo.height * k))
    small = np.asarray(logo.resize((w, h), Image.LANCZOS), float)
    rgb, a = small[..., :3], small[..., 3:] / 255.0
    if colour is not None:
        rgb = np.broadcast_to(np.asarray(colour, float), rgb.shape)
    x, y = x0 + (x1 - x0 - w) // 2, y0 + (y1 - y0 - h) // 2
    out[y : y + h, x : x + w] = a * rgb + (1 - a) * out[y : y + h, x : x + w]
    return out


def maker_colour(shorts, light) -> np.ndarray:
    """the colour of the maker's logo on plain shorts: the kit's lighter colour, or black or white when that is not
    readable on the shorts"""
    if kitcolours.contrast_ratio(shorts, light) >= LOGO_MIN_CONTRAST:
        return np.asarray(light, float)
    return kitcolours.black_or_white(shorts)


def plain_shorts(tex, mask, colour, light, crest=None, maker=None) -> np.ndarray:
    """a copy of tex with plain shorts (the texels in mask) in colour, the crest on the right leg and the maker's logo
    on the left one, drawn in the kit's lighter colour `light` (black or white when that is not readable)"""
    out = np.asarray(tex, float).copy()
    out[mask] = colour
    if crest is not None:
        out = paste_logo(out, crest, CREST_BOX)
    if maker is not None:
        out = paste_logo(out, maker, MAKER_BOX, maker_colour(colour, light))
    return out


def kit(shirt: mapping.Shirt, low: Lower, photos: dict, sess, crest=None, maker=None) -> Kit:
    """the whole kit: the shirt, then the shorts and socks from their photos (photos["shorts"], photos["socks"]) or
    plain in the kit's colours; plain shorts get the crest and the maker's logo (images, optional)"""
    tex = shirt.texture.astype(float)
    light, dark = shirt.light, shirt.dark
    shorts_colour = dark if photos.get("shorts") is None else None
    socks_colour = light if photos.get("socks") is None else None
    if shorts_colour is not None:
        tex = plain_shorts(tex, low.shorts_mask(), shorts_colour, light, crest, maker)
    if socks_colour is not None:
        tex[low.socks_mask()] = socks_colour
    if photos.get("shorts") is not None:
        tex = shorts_from_photo(low, tex, photos["shorts"], sess)
    if photos.get("socks") is not None:
        tex = socks_from_photo(low, tex, photos["socks"], sess)
    return Kit(np.clip(tex, 0, 255).astype(np.uint8), shirt.number, shorts_colour, socks_colour)
