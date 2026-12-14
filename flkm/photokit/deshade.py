"""Folds and shadows taken out of a garment photo, and its printed parts found (logos, sponsors, text): pixel mapping
of kits from photos.

Model: photo = albedo x light. A kit is a few flat fabric colours (the palette) plus prints.
  1. palette: k-means on the garment's pixels (Lab, lightness weighted down so a fold does not make a colour)
  2. shadow: one smooth light field over the whole garment (a photo lit from one side): L* = colour offset + P(x, y),
     P a degree-2 polynomial shared by all palette colours, robust fit (prints and edges weigh little); P is taken
     away first, so the zones are not split by the side shadow
  3. folds: L0 gradient smoothing (Xu et al. 2011) of the lightness L* gives a piecewise-flat image: sharp steps big
     enough survive (logo, stripe and design edges, also tone-on-tone), soft ramps are flattened (folds, shadows,
     sheen). folds = blur(L* - flat): only mid and low frequencies, so fine detail (small text, knit) stays
  4. albedo: L* - folds (additive in L*, so it also works on dark fabric with sheen), chroma kept
  5. zones: the albedo is cut into regions along the steps of its L0-flat version (Lab); a region that is big and
     uniform (only a small residual spread) is plain fabric and gets refilled with its own colour (folds gone
     completely). Small regions (text, logos) and busy textures stay as they are
  6. print map: how far the albedo is from every palette colour, 0..1 (1 = surely print), plus the small regions

    deshade(rgb uint8, mask) -> dict(albedo, shading, print, palette, zones)
"""

import cv2
import numpy as np
from scipy import fft

L_WEIGHT = 0.35  # lightness weight in the clustering space (folds change mostly lightness)
MIN_DIST = 14.0  # palette colours closer than this (clustering space) are the same colour
MIN_SHARE = 0.03  # a palette colour covers at least this share of the garment
WORK = 900  # working size for the folds and the zones

FOLD_EDGE = 1.0  # L* per pixel: a step this sharp is print or design, not a fold (folds are ramps)
FOLD_STROKE = 9  # px around sharp edges also left out (the inside of thin letters)

ZONE_LAM = 0.003  # L0 strength for the zone cut (steps smaller than this merge)
ZONE_MIN = 0.004  # a zone covers at least this share of the garment
ZONE_SPREAD = 4.0  # max L* MAD (and a/b MAD) of the residual for a uniform zone
ZONE_BUSY = 0.06  # mean edge density above which a region is a busy design, not plain fabric
ZONE_KEEP = (7.0, 12.0)  # Lab distance from the zone colour: fully refilled below, untouched above
ZONE_SHARP = 1.5  # L* per pixel in the fold-free image: sharper is design, never refilled
ZONE_STEP = 1.5  # Lab step (per pixel, in the L0-flat image) that separates zones

SHADOW_SAMPLE = 30000  # pixels used for the shadow fit
SHADOW_TORSO = 0.55  # central share of the garment's width taken as torso
SHADOW_REF = 85  # torso light percentile taken as the true fabric light
SHADOW_MAX = 0.7  # max correction (log light, about x2)


def _lin(rgb):
    return (rgb.astype(np.float32) / 255.0) ** 2.2


def _srgb(lin):
    return np.clip(255 * np.clip(lin, 0, 1) ** (1 / 2.2), 0, 255).round().astype(np.uint8)


def _feat(rgb):
    lab = cv2.cvtColor(rgb.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    lab[:, 0] *= L_WEIGHT
    return lab


def palette(rgb, mask, kmax=6, sample=40000, seed=7) -> np.ndarray:
    """the palette colours of the garment (Lab feature centres, by share): the largest k whose colours are all
    distinct and not tiny"""
    px = rgb[mask]
    if len(px) == 0:
        return np.zeros((0, 3), np.float32)
    rng = np.random.default_rng(seed)
    if len(px) > sample:
        px = px[rng.choice(len(px), sample, replace=False)]
    f = _feat(px)
    cv2.setRNGSeed(seed)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.2)
    for k in range(min(kmax, len(f)), 1, -1):
        _, lab, cen = cv2.kmeans(f, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
        share = np.bincount(lab.ravel(), minlength=k) / len(f)
        d = np.sqrt(((cen[:, None] - cen[None]) ** 2).sum(-1)) + np.eye(k) * 1e9
        if d.min() >= MIN_DIST and share.min() >= MIN_SHARE:
            return cen[np.argsort(-share)]
    return cv2.kmeans(f, 1, None, crit, 3, cv2.KMEANS_PP_CENTERS)[2]  # one colour


def l0_smooth(img, lam=0.006, kappa=2.0, beta_max=1e5) -> np.ndarray:
    """L0 gradient minimisation (Xu, Lu, Xu, Jia 2011) of a 2-D float image in [0, 1], or of a stack (n, h, w)
    smoothed channel by channel in one pass. Real FFTs, float32, all CPU cores."""
    s = np.asarray(img, np.float32)
    single = s.ndim == 2
    if single:
        s = s[None]
    h, w = s.shape[1:]

    def rf(x):
        return fft.rfft2(x, workers=-1)

    def irf(x):
        return fft.irfft2(x, s=(h, w), workers=-1).astype(np.float32)

    fx = np.zeros((h, w), np.float32)
    fx[0, 0], fx[0, -1] = -1, 1
    fy = np.zeros((h, w), np.float32)
    fy[0, 0], fy[-1, 0] = -1, 1
    den2 = (np.abs(rf(fx)) ** 2 + np.abs(rf(fy)) ** 2).astype(np.float32)
    n1 = rf(s)
    beta = 2 * lam
    while beta < beta_max:
        hgrad = np.roll(s, -1, axis=2) - s
        vgrad = np.roll(s, -1, axis=1) - s
        zero = (hgrad**2 + vgrad**2) < lam / beta
        hgrad[zero] = 0
        vgrad[zero] = 0
        n2 = (np.roll(hgrad, 1, axis=2) - hgrad) + (np.roll(vgrad, 1, axis=1) - vgrad)
        s = irf((n1 + beta * rf(n2)) / (1 + beta * den2))
        beta *= kappa
    return s[0] if single else s


def edge_aware(r, lightness, scales=(2.0, 6.0, 18.0)) -> np.ndarray:
    """the fold field from the residual r = L - L0flat, leaving out sharp edges and the strokes they bound (thin
    low-contrast print that L0 flattened would otherwise be taken as a fold). The gaps are filled from around them:
    normalised convolution, the finest scale where enough samples are near, coarser elsewhere."""
    g = cv2.Sobel(lightness, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(lightness, cv2.CV_32F, 0, 1, ksize=3)
    w = np.exp(-((np.hypot(*g) / 8 / FOLD_EDGE) ** 2)).astype(np.float32)
    w = cv2.erode(w, np.ones((FOLD_STROKE, FOLD_STROKE), np.uint8))
    out = None
    for sg in scales[::-1]:  # coarse first, finer overrides where well supported
        num = cv2.GaussianBlur(w * r, (0, 0), sg)
        den = cv2.GaussianBlur(w, (0, 0), sg)
        est = num / np.maximum(den, 1e-4)
        if out is None:
            out = np.where(den > 1e-3, est, 0).astype(np.float32)
        else:
            a = np.clip((den - 0.25) / 0.35, 0, 1)  # share of supported samples near the pixel
            out = (a * est + (1 - a) * out).astype(np.float32)
    return out


def fold_field(
    lightness,
    mask,
    lam=0.003,
    lam_dark=0.02,
    dark=(20.0, 40.0),
    max_fold=30.0,
    busy=(0.06, 0.16),
    keep_busy=0.25,
) -> np.ndarray:
    """the folds (L* units) of the garment: blur(L - L0-flat), 0 outside the mask. Dark fabric (flat L* below
    dark[1], fully below dark[0]) uses lam_dark: its folds are sheen highlights, sharp and strong, that the low lam
    would keep as design."""
    fill = lightness.copy()
    fill[~mask] = np.median(lightness[mask])
    flat = l0_smooth(fill / 100.0, lam) * 100.0
    wd = np.clip((dark[1] - flat) / (dark[1] - dark[0]), 0, 1)
    if (wd[mask] > 0).any():
        flat_d = l0_smooth(fill / 100.0, lam_dark) * 100.0
        wd = cv2.GaussianBlur(wd.astype(np.float32), (0, 0), 3)
        flat = wd * flat_d + (1 - wd) * flat
    r = (fill - flat).astype(np.float32)
    # dark fabric: sheen highlights are sharp, keep the plain blur there; elsewhere leave sharp print out
    fold = wd * cv2.GaussianBlur(r, (0, 0), 2.0) + (1 - wd) * edge_aware(r, fill)
    fold = np.clip(fold, -max_fold, max_fold)
    # busy designs (many edges close together, e.g. sublimated textures): take away less, keep the detail
    g = np.clip(fill * 2.55, 0, 255).astype(np.uint8)
    edges = cv2.Canny(g, 60, 130).astype(np.float32)
    k = max(9, int(0.035 * max(lightness.shape)) | 1)
    density = cv2.blur(edges / 255.0, (k, k))
    fold *= np.clip(1 - (density - busy[0]) / (busy[1] - busy[0]), keep_busy, 1).astype(np.float32)
    fold[~mask] = 0
    return fold


def zones(alb_small, msk, photo_small) -> tuple[np.ndarray, list, dict]:
    """the uniform fabric zones of a (fold corrected) garment image: (labels, uniform ids, colours Lab)"""
    lab = cv2.cvtColor(alb_small, cv2.COLOR_RGB2LAB).astype(np.float32)
    lab[..., 0] *= 100 / 255
    lab[..., 1:] -= 128
    st = np.moveaxis(lab, -1, 0).copy()
    for c in range(3):
        st[c][~msk] = np.median(st[c][msk])
    flat = np.moveaxis(l0_smooth(st / 100.0, ZONE_LAM) * 100.0, 0, -1)
    gx = np.abs(np.diff(flat, axis=1, append=flat[:, -1:])).max(-1)
    gy = np.abs(np.diff(flat, axis=0, append=flat[-1:])).max(-1)
    step = (gx > ZONE_STEP) | (gy > ZONE_STEP)
    step |= np.roll(step, 1, 1) | np.roll(step, 1, 0)
    n, lab_cc = cv2.connectedComponents((msk & ~step).astype(np.uint8), connectivity=4)
    area = np.bincount(lab_cc.ravel(), minlength=n)
    keep, cols = [], {}
    min_area = ZONE_MIN * msk.sum()
    # busy designs (sublimated textures): L0 merges neighbouring patches of close tone, do not posterize them. Edges
    # strictly inside a region (its border left out), on the photo with local contrast normalised so subtle motifs
    # on black count too
    g = cv2.cvtColor(photo_small, cv2.COLOR_RGB2LAB)[..., 0]
    g = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8)).apply(g)
    edges = cv2.Canny(g, 60, 130) > 0
    for i in range(1, n):
        if area[i] < min_area:
            continue
        px = lab[lab_cc == i]
        med = np.median(px, 0)
        mad = np.median(np.abs(px - med), 0)
        inner = cv2.erode((lab_cc == i).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        busy = float(edges[inner].mean()) if inner.any() else 1.0
        if busy <= ZONE_BUSY and mad[0] <= ZONE_SPREAD and max(mad[1], mad[2]) <= ZONE_SPREAD:
            keep.append(i)
            cols[i] = med
    return lab_cc, keep, cols


def _poly(xn, yn):
    return np.stack([xn, yn, xn * xn, xn * yn, yn * yn], -1)


def shadow_field(rgb, mask, pal, seed=11, rounds=4) -> np.ndarray:
    """the smooth side or top shadow of the photo as log-luminance (multiplicative light), 0 at the lit side.
    Alternates: assign the pixels to palette colours on the corrected image, fit offsets and the polynomial."""
    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    if len(xs) < 50 or len(pal) == 0:
        return np.zeros((h, w), np.float32)
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(xs), min(SHADOW_SAMPLE, len(xs)), replace=False)
    ys, xs = ys[pick], xs[pick]
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32) * 100 / 255
    grad = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))[ys, xs] / 8
    keep = grad < 6
    ys, xs = ys[keep], xs[keep]
    if len(xs) < 50:
        return np.zeros((h, w), np.float32)
    lin = _lin(rgb[ys, xs])
    logy = np.log(np.maximum(lin @ np.array([0.2126, 0.7152, 0.0722], np.float32), 2e-3))
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()

    def nx(x):
        return (x - x0) / max(x1 - x0, 1) * 2 - 1

    def ny(y):
        return (y - y0) / max(y1 - y0, 1) * 2 - 1

    b = _poly(nx(xs), ny(ys))
    pcoef = np.zeros(b.shape[1])
    for _ in range(rounds):
        corr = _srgb(lin * np.exp(-(b @ pcoef))[:, None].astype(np.float32))
        f = _feat(corr)
        d = np.sqrt(((f[:, None] - pal[None]) ** 2).sum(-1))
        k = d.argmin(1)
        near = d.min(1) < 2 * MIN_DIST  # far from every palette colour: print, left out
        if near.sum() < 50:
            break
        a = np.concatenate([np.eye(len(pal))[k[near]], b[near]], 1)
        lum = logy[near]
        wt = np.ones(len(lum))
        for _ in range(4):  # IRLS, Huber 0.08 (about 8 % light)
            sw = np.sqrt(wt)
            coef = np.linalg.lstsq(a * sw[:, None], lum * sw, rcond=None)[0]
            r = np.abs(lum - a @ coef)
            wt = np.where(r < 0.08, 1.0, 0.08 / np.maximum(r, 1e-6))
        pcoef = coef[len(pal) :]
    yy, xx = np.mgrid[0:h, 0:w]
    p = _poly(nx(xx).astype(np.float32), ny(yy).astype(np.float32)) @ pcoef.astype(np.float32)
    # the polynomial over-shoots on the sleeves: keep it within the range it takes on the torso
    mx = np.nonzero(mask.any(0))[0]
    cx, half = (mx[0] + mx[-1]) / 2, (mx[-1] - mx[0]) * SHADOW_TORSO / 2
    torso = mask & (np.abs(xx - cx) < half)
    if torso.any():
        p = np.clip(p, p[torso].min(), p[torso].max())
        p -= np.percentile(p[torso], SHADOW_REF)  # reference = the lit side: the fabric colour in full light
    else:
        p -= np.median(p[mask])
    p = np.clip(p, -SHADOW_MAX, SHADOW_MAX)
    p[~mask] = 0
    return p.astype(np.float32)


def deshade(rgb, mask) -> dict:
    """the photo without folds and shadows (albedo), the light taken away (shading), the print map (0..1), the
    palette and the plain fabric zones"""
    h, w = mask.shape
    pal = palette(rgb, mask)
    if not mask.any():  # no garment found: nothing to take away
        none = np.zeros((h, w), bool)
        return dict(albedo=rgb.copy(), shading=np.ones((h, w), np.float32), print=none * 0.0, palette=pal, zones=none)
    # the side shadow first (a small image for speed, the field scaled up)
    sc0 = min(1.0, 450 / max(h, w))
    s0 = cv2.resize(rgb, (max(1, round(w * sc0)), max(1, round(h * sc0))), interpolation=cv2.INTER_AREA)
    m0 = cv2.resize(mask.astype(np.uint8), (s0.shape[1], s0.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
    shadow = cv2.resize(shadow_field(s0, m0, pal), (w, h), interpolation=cv2.INTER_LINEAR)
    rgb = np.where(mask[..., None], _srgb(_lin(rgb) * np.exp(-shadow)[..., None]), rgb)
    sc = min(1.0, WORK / max(h, w))
    sw, sh = max(1, round(w * sc)), max(1, round(h * sc))
    small = cv2.resize(rgb, (sw, sh), interpolation=cv2.INTER_AREA)
    msk = cv2.resize(mask.astype(np.uint8), (sw, sh), interpolation=cv2.INTER_NEAREST) > 0
    lightness = cv2.cvtColor(small, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32) * 100 / 255
    fold_full = cv2.resize(fold_field(lightness, msk), (w, h), interpolation=cv2.INTER_LINEAR)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    lab[..., 0] = np.clip(lab[..., 0] - fold_full * 255 / 100, 0, 255)
    alb = cv2.cvtColor(lab.round().astype(np.uint8), cv2.COLOR_LAB2RGB)
    out = rgb.copy()
    out[mask] = alb[mask]
    # zones: uniform fabric regions refilled with their colour (labels at working size, nearest upscale)
    alb_s = cv2.resize(out, (sw, sh), interpolation=cv2.INTER_AREA)
    lab_cc, keep, cols = zones(alb_s, msk, small)
    zone_s = np.isin(lab_cc, keep)
    lab_full = cv2.resize(lab_cc.astype(np.float32), (w, h), interpolation=cv2.INTER_NEAREST).astype(np.int32)
    zone = cv2.resize(zone_s.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST).astype(bool) & mask
    if keep:
        lut = np.zeros((lab_cc.max() + 1, 3), np.float32)
        for i in keep:
            c = cols[i]
            lut[i] = (c[0] * 255 / 100, c[1] + 128, c[2] + 128)
        zl = lut[lab_full]
        fill = cv2.cvtColor(zl.round().clip(0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)
        # only pixels close to the zone colour are fabric; the others (a low-contrast logo the cut merged in) stay
        # as they are, with a soft transition
        la = cv2.cvtColor(out, cv2.COLOR_RGB2LAB).astype(np.float32)
        de = np.sqrt(((la - zl) ** 2 * np.array([(100 / 255) ** 2, 1, 1], np.float32)).sum(-1))
        a = np.clip((ZONE_KEEP[1] - de) / (ZONE_KEEP[1] - ZONE_KEEP[0]), 0, 1)
        # sharp structure left in the fold-free image is design (thin faint letters): kept
        lz = cv2.cvtColor(alb_s, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32) * 100 / 255
        gz = np.hypot(cv2.Sobel(lz, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(lz, cv2.CV_32F, 0, 1, ksize=3)) / 8
        sharp = cv2.dilate((gz > ZONE_SHARP).astype(np.uint8), np.ones((3, 3), np.uint8))
        a = a * (1 - cv2.resize(sharp.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR))
        a = cv2.GaussianBlur(a, (0, 0), max(0.6, 0.8 / sc))[..., None]
        blend = (a * fill + (1 - a) * out).round().astype(np.uint8)
        out[zone] = blend[zone]
    light_full = np.clip(1 + fold_full / 100.0, 0.3, 1.7)
    # the print map on the albedo
    fa = _feat(out).reshape(h, w, 3)
    fa[..., 0] *= 0.6
    pa = pal.copy()
    pa[:, 0] *= 0.6
    da = np.sqrt(((fa[..., None, :] - pa[None, None]) ** 2).sum(-1)).min(-1)
    pm = np.clip((da - 8) / 18, 0, 1)
    pm = cv2.morphologyEx(pm.astype(np.float32), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    inner = cv2.erode(mask.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0  # the outline mixes with the backdrop
    small_reg = cv2.resize((msk & ~zone_s).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
    pm = np.maximum(pm, 0.5 * (small_reg & ~zone))  # not a fabric zone: maybe print
    pm[~inner] = 0
    shade = np.ones((h, w), np.float32)
    shade[mask] = light_full[mask]
    return dict(albedo=out, shading=shade, print=pm, palette=pal, zones=zone)
