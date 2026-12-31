"""A shirt as in a shop window: the kit's texture on the FM template's outline with its folds, with the game's collar.

The map from texel to pixel is photokit/fm.py's, used the other way round. The neck is not drawn: the game's model
collar_NNN is worn with the shirt (mannequin.py) and every pixel of the neck takes the texel the game shows there.
`measured` measures the collars needed, once each (<app data>/collars: game data, never in the repository); `shirt`
uses them."""

import functools
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage
from scipy.interpolate import LinearNDInterpolator

from flkm import mannequin, settings
from flkm.fantasy import cloth as C
from flkm.photokit import fm, models

K = 3  # pixels for each pixel of the template
S = fm.SIZE * K
AX = fm.AXIS
N, SIDE, MID = 1400, 0.32, 1.49  # the view of the neck: pixels, side and the centre's height in metres
TOP, HALF = 125, 75  # the part of the template round the neck: rows from the top, columns beside the axis
_MAPS = threading.Lock()


def _inverse(pixels, us, vs):
    u, v = np.meshgrid(us, vs)
    x, y = pixels(u.ravel().astype(float), v.ravel().astype(float))
    f = LinearNDInterpolator(np.c_[x, y], np.c_[u.ravel(), v.ravel()])
    gy, gx = np.mgrid[:S, :S]
    return f((gx + 0.5) / K - 0.5, (gy + 0.5) / K - 0.5)


def _maps():
    with _MAPS:  # asked by many threads at once: made by the first
        return _made_maps()


@functools.cache
def _made_maps():
    """(the texel u, v of each pixel; inside the outline; shades)"""
    body = _inverse(fm.body_pixels, np.arange(560, 1490, 8), np.arange(fm.SHOULDER, 1900, 8))
    right = _inverse(fm._right_sleeve, np.arange(1270, 1575, 5), np.arange(fm.SHOULDER - 24, 1225, 5))
    gy, gx = np.mgrid[:S, :S]
    x, y = (gx + 0.5) / K - 0.5, (gy + 0.5) / K - 0.5
    seam = np.array(fm.SEAM, float)
    side = np.interp(y, seam[:, 1], seam[:, 0], left=seam[0, 0], right=299)
    sleeve = (np.abs(x - AX) > side - AX) & (y < 203)
    mirrored = np.round(2 * AX * K + 2 - 1 - gx).astype(int).clip(0, S - 1)
    left = right[gy, mirrored] * [-1, 1] + [fm.TEXELS - 1, 0]
    arm = np.where((x > AX)[..., None], right, left)
    uv = np.where(sleeve[..., None], arm, body)
    big = Image.new("L", (S * 2, S * 2))
    ImageDraw.Draw(big).polygon([((a + 0.5) * K * 2, (b + 0.5) * K * 2) for a, b in fm.OUTLINE], fill=255)
    mask = np.asarray(big.filter(ImageFilter.GaussianBlur(5)).resize((S, S), Image.LANCZOS), float) / 255
    mask = np.clip((mask - 0.5) * 3 + 0.5, 0, 1)
    bad = np.isnan(uv[..., 0])
    near = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
    uv = uv[tuple(near)]
    with Image.open(fm.FOLDS_FILE) as im:
        f = np.asarray(im.convert("F").resize((S, S), Image.BICUBIC), float)
    folds = ndimage.gaussian_filter((f - 128) / 127, 1.6)
    depth = ndimage.distance_transform_edt(mask > 0.5) / K
    edge = 1 - np.exp(-depth / 7)
    seams = np.exp(-(((np.abs(x - AX) - (side - AX)) / 0.8) ** 2)) * (y < 180) * (y > 58)
    hem = np.exp(-(((depth - 5) / 0.5) ** 2)) * (y > 375) + np.exp(-(((depth - 5) / 0.5) ** 2)) * sleeve * (y > 182)
    light = 0.10 * np.exp(-(((x - AX + 35) / 70) ** 2 + ((y - 110) / 90) ** 2)) - 0.10 * np.clip((y - 200) / 200, 0, 1)
    shade = 1.55 * folds + light + 0.42 * (edge - 1) - 0.18 * seams - 0.10 * hem
    grain = np.random.default_rng(1).normal(0, 1, (S, S))
    shade += 0.010 * ndimage.gaussian_filter(grain, 0.8) / 0.35
    return uv, mask, shade


def _sample(tex, uv):
    out = [ndimage.map_coordinates(tex[..., c], [uv[..., 1], uv[..., 0]], order=1, mode="nearest") for c in range(3)]
    return np.stack(out, -1)


# ---------------------------------------------------------------- the game's collar


def _view(files, collar):
    """(texel shown, depth) of each pixel of the view of the neck, with the collar worn"""
    half = SIDE / 2
    box = np.array([-half, MID - half, -1]), np.array([half, MID + half, 1])
    worn = [m for m in mannequin.load(files, models.KitModels(collar=collar)) if m.part.startswith(("shirt", "collar"))]
    depth = [m._replace(uv=np.c_[m.pos[:, 2], m.pos[:, 1]]) for m in worn]
    return mannequin.rasterise(worn, False, N, box) * fm.TEXELS, mannequin.rasterise(depth, False, N, box)[..., 0]


def _at(x, y):
    """the pixel of the view where a point of the model (metres) is"""
    scale = N / (SIDE * (1 + 2 * mannequin.MARGIN))
    px, py = N / 2 + np.nan_to_num(x) * scale, N / 2 - (np.nan_to_num(y) - MID) * scale
    return py.round().astype(int).clip(0, N - 1), px.round().astype(int).clip(0, N - 1)


def _smooth(value, good):
    """value where it is good; elsewhere it goes on from there without steps (Laplace, at a third of the size)"""
    near = ndimage.distance_transform_edt(~good, return_distances=False, return_indices=True)
    full = value[tuple(near)]
    low, held = full[::3, ::3].copy(), good[::3, ::3]
    fixed = low.copy()
    for _ in range(4000):
        q = np.pad(low, 1, mode="edge")
        low = (q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:]) / 4
        low[held] = fixed[held]
    grid = np.mgrid[: good.shape[0], : good.shape[1]] / 3
    return np.where(good, full, ndimage.map_coordinates(low, grid, order=1, mode="nearest"))


def _box():
    return slice(0, TOP * K), slice(int((AX - HALF) * K), int((AX + HALF) * K))


def _field(files):
    """(x, y in metres of each pixel of the template round the neck; where the template shows real cloth). On cloth seen
    in the game the place is its texels'; the template has none on the neck: it goes on from the cloth"""
    uv, mask, _ = _maps()
    uv, mask = uv[_box()], mask[_box()]
    u, v = (uv[..., i].round().astype(int).clip(0, fm.TEXELS - 1) for i in (0, 1))
    x, y = C.X[v, u], C.Y[v, u]
    good = (mask > 0.6) & (np.abs(_view(files, 1)[0][_at(x, y)] - uv).max(-1) < 6)
    good = ndimage.binary_opening(good, iterations=2)
    gy, gx = np.mgrid[: good.shape[0], : good.shape[1]] / K
    scale = np.polyfit(gx[good], x[good], 1)[0]
    # the cloth's edge beside the neck is not exact: away from it, then smoothed over the steps of the texels
    sure = ndimage.binary_erosion(good, iterations=5 * K, border_value=1)
    x = ndimage.gaussian_filter(_smooth(x - scale * gx, sure), 2.5 * K) + scale * gx
    y = ndimage.gaussian_filter(_smooth(y + scale * gy, sure), 2.5 * K) - scale * gy
    return x, y, good


def _measure(job) -> None:
    files, collar, x, y, good, target = job
    seen, depth = _view(files, collar)
    at = _at(x, y)
    seen, z = seen[at], depth[at]
    here = ~np.isnan(seen[..., 0])
    uv = _maps()[0][_box()]
    same = ndimage.binary_erosion(good, iterations=2) & (np.abs(np.nan_to_num(seen) - uv).max(-1) < 6)
    side = np.abs(np.mgrid[: good.shape[0], : good.shape[1]][1] / K - HALF)
    neck = side < 62
    inside = here & (z < 0.03) & (np.abs(x) < 0.085)  # the lining of the back, seen through the neck
    high = np.mgrid[: good.shape[0], : good.shape[1]][0] / K < 60
    np.savez_compressed(
        target,
        seen=np.nan_to_num(seen).astype(np.float32),
        depth=np.where(here, z, 0).astype(np.float32),
        use=here & neck & ~same,
        inside=inside & neck,
        off=~here & (np.abs(x) < 0.115) & high,  # above the collar: nothing
    )


def cache() -> Path:
    """one file for each collar measured; may be deleted, it is made again"""
    return settings.home() / "collars"


def known(files, collars) -> dict[int, int]:
    """number -> number used: one the game does not have becomes 1, as in the game itself. The folder of the measures
    is there from now on"""
    cache().mkdir(parents=True, exist_ok=True)
    return {n: n if files.find(f"{models.NOCLOTH}collar_{n:03d}.fmdl") else 1 for n in {1, *collars}}


def measured(files, collars, run=map) -> dict[int, int]:
    """measures the collars not measured yet; run: map, or a pool's. number -> number used"""
    real = known(files, collars)
    todo = sorted(n for n in set(real.values()) if not (cache() / f"{n}.npz").is_file())
    if todo:
        field = _field(files)
        list(run(_measure, [(files, n, *field, cache() / f"{n}.npz") for n in todo]))
    return real


@functools.lru_cache(32)
def _collar(n):
    with np.load(cache() / f"{n}.npz") as z:
        return {k: z[k] for k in z.files}


def _relief(z, here):
    """light and shade from the collar's shape: lit from the top left, darker beside what sticks out"""
    near = ndimage.distance_transform_edt(~here, return_distances=False, return_indices=True)
    z = ndimage.gaussian_filter(z[tuple(near)], 1.2) * 1000  # millimetres
    gy, gx = np.gradient(z)
    low = ndimage.gaussian_filter(z, 6) - z
    return (0.10 * np.tanh(gx * 0.8) + 0.10 * np.tanh(gy * 0.8) - 0.10 * np.clip(low / 3, 0, 1)).clip(-0.22, 0.14)


def shirt(texture: Image.Image, collar: int, step: int = 1) -> Image.Image:
    """the shirt from the front, RGBA, cropped; the collar is one `measured` has measured. step: one pixel in so many,
    for a small picture (faster; with a texture smaller by as much)"""
    im = _drawn(texture, collar, step)
    return im.crop(im.getchannel("A").getbbox())


def fm_image(texture: Image.Image, collar: int) -> Image.Image:
    """the same shirt as a Football Manager kit image: a 420 square, the shirt where the FC'12 template has it, on a
    transparent background"""
    return _drawn(texture, collar, 1).resize((fm.SIZE, fm.SIZE), Image.LANCZOS)


def _drawn(texture: Image.Image, collar: int, step: int) -> Image.Image:
    """the shirt on the whole square of the template"""
    uv, mask, shade = (m[::step, ::step] for m in _maps())
    k = texture.width / fm.TEXELS
    plain = np.asarray(texture.convert("RGB"), float)
    soft = np.asarray(texture.convert("RGB").filter(ImageFilter.GaussianBlur(0.6)), float)
    img = _sample(soft, (uv + 0.5) * k - 0.5)
    c = {name: a[::step, ::step] for name, a in _collar(collar).items()}
    box = tuple(slice(-(-b.start // step), -(-b.stop // step)) for b in _box())
    use, inside, off = c["use"], c["inside"], c["off"]
    at = (c["seen"] * k).astype(int).clip(0, texture.width - 1)
    # the exact texel, not a mean: at the edge of the pieces it would take in the black outside the cloth
    img[box] = np.where(use[..., None], plain[at[..., 1], at[..., 0]], img[box])
    s, alpha = shade.copy(), mask.copy()
    s[box] = np.where(use, 0.4 * s[box] + _relief(c["depth"], c["depth"] != 0), s[box])
    alpha[box] = ndimage.gaussian_filter(np.where(off, 0, np.maximum(alpha[box], use)), 0.8)
    # folds show as light on dark shirts, as shade on light ones
    lin = (img / 255) ** 1.6
    out = 0.94 * lin * np.exp(1.7 * s)[..., None] + 0.050 * np.clip(0.35 + 3.2 * s, 0, 1.6)[..., None]
    img = np.clip(out, 0, 1) ** (1 / 1.6) * 255
    img[box] = np.where(inside[..., None], img[box] * 0.5, img[box])
    return Image.fromarray(np.dstack([img, alpha * 255]).clip(0, 255).astype(np.uint8), "RGBA")
