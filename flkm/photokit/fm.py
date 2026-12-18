"""Kits from Football Manager images (FM mapping): the shirt's front laid by a fixed map.

The kit images of the FC'12 template (square PNGs, 420 pixels wide, a shirt from the front on a transparent background)
are all the same drawing with other colours and prints, so a texel of the game's shirt is always at the same point of
them. The photo mapping (mapping.py) looks for the shirt's outline on each photo and bends a map to it; here the map is
known, and only its step from texel to pixel (view_samples) is another: straight stripes and sponsors stay straight.
The rest is the photo mapping's: shadows, unseen texels, plain sleeves, the kit's colours, shorts and socks.

  check(image) -> raises PhotoKitError for a picture that is not of the template
  shirt(meshes, photos, base, sess) -> mapping.Shirt

The folds are the template's too, the same on every image: fm_folds.png (grey: how much lighter or darker each pixel is,
the median of many images, so without colours or prints) takes them away before the map.

The map (measured on kits that are both in the game and among such images, checked on other clubs):
- body: across only from the texel's column, down only from its row, mirrored at the middle; near the shoulders the
  rows bend up to the shoulder line, level in the texture and sloping in the image;
- short sleeves: a patch between the sleeve's four borders in the image (armhole seam, outside, cuff, underarm);
- the collar's strip, a part of its own in the texture, and a back picture: the photo mapping's.
Texels are those of the game's 2048 texture, pixels those of a 420 image, whatever the sizes used.
"""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.interpolate import PchipInterpolator

from flkm.photokit import PhotoKitError, back, cutout, kitcolours, mapping, models, uvraster

TEXELS = 2048  # the texture the map was measured on
SIZE = 420  # the images it was measured on
AXIS = 209.25  # the column the template is symmetric about
OUTLINE = (  # the shirt in the image
    (173, 23), (166, 32), (115, 51), (97, 60), (91, 66), (83, 81), (72, 112), (60, 162), (57, 184), (77, 193),
    (109, 199), (113, 196), (120, 178), (123, 182), (125, 266), (117, 383), (139, 393), (174, 398), (244, 398),
    (279, 393), (302, 382), (294, 277), (293, 228), (296, 180), (299, 179), (304, 194), (309, 199), (338, 194),
    (362, 184), (347, 114), (330, 70), (318, 58), (294, 47), (256, 34), (247, 24), (241, 22), (203, 20),
)  # fmt: skip
FOLDS_FILE = Path(__file__).parent / "fm_folds.png"
DARK = 8  # added to the colours before they are made lighter or darker: folds show on black cloth too
SAME_SHAPE = 0.95  # a picture is of the template when its shape overlaps OUTLINE this much (kits: 0.98 and more)

# the body: pixel = polynomials of the texel's place from the middle of the front
ACROSS = (115.68, -10.02)
DOWN = (231.89, 159.07, 1.38)
SHOULDER, BEND = 952, 1120  # the texture's shoulder line, and the row from which the map bends up to it
TOP = 1000  # the rows above it are the top of the shoulders
COLLAR_HALF = 54  # pixels from the axis to the collar's side: the shoulder's slope is read outside it
SHOULDER_TIP = 110  # pixels from the axis to the end of the shoulder
COLLAR_STRIP = 1860  # below this row the collar's model is the collar; above it, cloth of the chest

# the right sleeve in the image: its borders, each from the first to the last point
SEAM = ((321, 61), (314, 75), (308, 98), (304, 125), (301, 150), (299, 178))
OUTSIDE = ((321, 61), (331, 71), (342, 100), (352, 137), (358, 160), (362, 184))
CUFF = ((362, 184), (345, 189), (325, 195), (308, 198))
UNDERARM = ((299, 178), (303, 188), (308, 198))
# and in the texture: its middle line is the outside of the sleeve; the seam's column by row, the underarm's row by
# column, the cuff's column
SEAM_ROWS, SEAM_COLUMNS = (952, 976, 1096, 1120, 1144, 1168), (1289, 1287, 1287, 1288, 1292, 1297)
UNDER_COLUMNS = (1320, 1344, 1368, 1392, 1440, 1488, 1536)
UNDER_ROWS = (1202, 1207, 1190, 1187, 1182, 1177, 1172)
CUFF_COLUMN = 1556
ROUND, ALONG = -0.12, 0.85  # how the rows and the columns of the sleeve are spaced in the image
CUFF_WIDTH, UNDER_WIDTH = 130, 22  # the sleeve's length outside and at the armpit (its folds), pixels


def silhouette(size: int) -> np.ndarray:
    """the template's shirt in an image of that size"""
    out = np.zeros((size, size), np.uint8)
    pts = (np.array(OUTLINE) + 0.5) * size / SIZE - 0.5
    cv2.fillPoly(out, [pts.round().astype(np.int32)], 1)
    return out > 0


def check(img) -> None:
    """raises PhotoKitError for a picture that is not a kit image of the template"""
    mask = cutout.alpha_mask(img)
    if mask is not None and img.width == img.height:
        shape = silhouette(img.width)
        if (mask & shape).sum() >= SAME_SHAPE * (mask | shape).sum():
            return
    raise PhotoKitError(
        "not a Football Manager kit image (a square PNG of the FC'12 template, the shirt on a transparent "
        "background): use Photo mapping for photos"
    )


def folds(size: int) -> np.ndarray:
    """the template's folds in an image of that size: the logarithm of how much lighter each pixel is"""
    with Image.open(FOLDS_FILE) as im:
        grey = np.asarray(im.convert("L"), np.float32)
    out = (grey - 128) / 127
    return out if size == SIZE else cv2.resize(out, (size, size), interpolation=cv2.INTER_LINEAR)


def unfold(img: Image.Image) -> Image.Image:
    """a kit image without the template's folds"""
    px = np.array(img.convert("RGBA"))
    flat = (px[..., :3].astype(np.float32) + DARK) / np.exp(folds(img.width))[..., None] - DARK
    px[..., :3] = np.clip(flat, 0, 255).round().astype(np.uint8)
    return Image.fromarray(px)


def _shoulder_line() -> np.ndarray:
    """the top of the shirt in the image by column, both sides averaged, level behind the collar"""
    top = silhouette(SIZE).argmax(0).astype(float)
    columns = np.arange(SIZE)
    away = np.clip(np.abs(columns - AXIS), COLLAR_HALF, SHOULDER_TIP)
    return (np.interp(AXIS + away, columns, top) + np.interp(AXIS - away, columns, top)) / 2 + 2  # inside the edge


_SHOULDERS = _shoulder_line()


def _down(v):
    t = (v - 1450) / 400
    return DOWN[0] + DOWN[1] * t + DOWN[2] * t**2


def body_pixels(u, v) -> tuple[np.ndarray, np.ndarray]:
    """the pixels of body texels; above the shoulder line, those of the line"""
    v = np.maximum(v, SHOULDER)
    d = (u - (TEXELS - 1) / 2) / 300
    x = AXIS + ACROSS[0] * d + ACROSS[1] * d**3
    bend = np.clip((BEND - v) / (BEND - SHOULDER), 0, 1) ** 2
    return x, _down(v) + bend * (np.interp(x, np.arange(SIZE), _SHOULDERS) - _down(SHOULDER))


def _curve(points):
    """a smooth curve through the points, from 0 to 1 by length, going on straight past its ends"""
    p = np.array(points, float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    f = PchipInterpolator(s / s[-1], p)
    slope = f.derivative()

    def at(t):
        inside = np.clip(t, 0, 1)
        return f(inside) + (t - inside)[..., None] * slope(inside)

    return at


_BORDERS = [_curve(p) for p in (SEAM, OUTSIDE, CUFF, UNDERARM)]


def _right_sleeve(u, v) -> tuple[np.ndarray, np.ndarray]:
    seam_u = np.interp(v, SEAM_ROWS, SEAM_COLUMNS)
    a = (u - seam_u) / (CUFF_COLUMN - seam_u)  # 0 at the seam, 1 at the cuff
    b = (v - SHOULDER) / (np.interp(u, UNDER_COLUMNS, UNDER_ROWS) - SHOULDER)  # 0 outside, 1 at the underarm
    b = np.where(b < 0, b, (1 - ROUND) * b + ROUND * (1 - np.cos(np.pi * np.clip(b, 0, 1))) / 2)
    a = np.where(a > 0, np.abs(a) ** ALONG, a)
    # the cuff has the same width all round: the folds shorten the sleeve near the armpit only
    r = CUFF_WIDTH / (CUFF_WIDTH + (UNDER_WIDTH - CUFF_WIDTH) * np.clip(b, 0, 1))
    t = np.clip(1 - a, 0, 1)
    a = np.where((a > 0) & (a < 1), 1 - r * t / (1 + (r - 1) * t), a)
    seam, outside, cuff, under = _BORDERS
    i, j = a[..., None], b[..., None]
    corners = (
        (1 - i) * (1 - j) * np.array(SEAM[0])
        + i * (1 - j) * np.array(OUTSIDE[-1])
        + (1 - i) * j * np.array(UNDERARM[0])
        + i * j * np.array(UNDERARM[-1])
    )
    p = (1 - j) * outside(a) + j * under(a) + (1 - i) * seam(b) + i * cuff(b) - corners
    return p[..., 0], p[..., 1]


def sleeve_pixels(u, v) -> tuple[np.ndarray, np.ndarray]:
    """the pixels of texels of the short sleeves (the left one is the right one mirrored)"""
    left = u < TEXELS / 2
    x, y = _right_sleeve(np.where(left, TEXELS - 1 - u, u), v)
    return np.where(left, 2 * AXIS - x, x), y


def _on_body(x, y) -> np.ndarray:
    """the pixels between the two armhole seams"""
    seam = np.array(SEAM, float)
    side = np.interp(y, seam[:, 1], seam[:, 0] - 1, left=np.inf, right=np.inf)
    armpit = (y > 178) & (y < 205)  # below the seam the sleeve's tip is next to the body
    return np.abs(x - AXIS) <= np.where(armpit, 297, side) - AXIS


def view_samples(meshes, view, photo, box, pmask, extra, photo_orig):
    """mapping.view_samples with the fixed map for the front's body and short sleeves"""
    tu, tv, col, w = mapping.view_samples(meshes, view, photo, box, pmask, extra, photo_orig)
    if view != "front":
        return tu, tv, col, w
    size = uvraster.TEX
    depth = uvraster.uvmap(meshes, view, mapping.VIEW, box)[1]
    tm = uvraster.texel_map(meshes, view, box, mapping.VIEW, size, depth)
    part = np.array([m.part for m in meshes] + [""])[tm["part"]]
    strip = (np.arange(size)[:, None] + 0.5) * TEXELS / size >= COLLAR_STRIP
    part = np.where((part == models.COLLAR) & ~strip, models.SHIRT, part)
    collar = part[tv, tu] == models.COLLAR
    out = [(tu[collar], tv[collar], col[collar], w[collar])]
    arr = np.dstack([np.asarray(photo.convert("RGB"), np.float32), extra.astype(np.float32)])
    k = photo.width / SIZE
    inner = cv2.erode(pmask.astype(np.uint8), np.ones((int(2 * k) | 1,) * 2)).astype(np.float32)[..., None]
    front = np.zeros((size, size), bool)
    ys, xs, facing = uvraster.front_back(uvraster.texel_positions(meshes)[0], uvraster.torso_mask(meshes))
    front[ys[facing], xs[facing]] = True
    rows = (np.arange(size)[:, None] + 0.5) * TEXELS / size - 0.5
    facing_us = (tm["nz"] > 0) & (rows >= SHOULDER)
    top = front & (rows < TOP)  # up to where the back begins, seen or not: nothing is left to fill between them
    for name, pixels, shown in (
        (models.SHIRT, body_pixels, facing_us | top),
        (models.SLEEVE, sleeve_pixels, facing_us),
    ):
        v, u = np.nonzero((part == name) & shown)
        fu, fv = (u + 0.5) * TEXELS / size - 0.5, (v + 0.5) * TEXELS / size - 0.5
        x, y = pixels(fu, fv)
        good = name == models.SLEEVE or _on_body(x, y)
        x, y = (x + 0.5) * k - 0.5, (y + 0.5) * k - 0.5
        seen = good & (mapping.sample_bilinear(inner, x, y)[:, 0] > 0.9)
        out.append((u, v, mapping.sample_bilinear(arr, x, y), seen.astype(float)))
    return tuple(np.concatenate(c) for c in zip(*out))


SPONSOR = (0.4, 0.75, 0.7)  # where the sponsor is: from and to of the torso's height, of half its width


def _cloth(meshes) -> np.ndarray:
    """the texels of the torso's front without the part where the sponsor is"""
    pos, _ = uvraster.texel_positions(meshes)
    ys, xs, front = uvraster.front_back(pos, uvraster.torso_mask(meshes))
    ys, xs = ys[front], xs[front]
    x, y = np.abs(pos[ys, xs, 0]), pos[ys, xs, 1]
    h = (y - y.min()) / np.ptp(y)
    low, high, half = SPONSOR
    keep = (h < low) | (h > high) | (x > half * x.max())
    out = np.zeros(pos.shape[:2], bool)
    out[ys[keep], xs[keep]] = True
    return out


def shirt(meshes, photos: dict, base, sess) -> mapping.Shirt:
    """mapping.shirt for a kit whose front is a Football Manager image. The sleeves are plain up to their seam: the
    caps too, the sleeve cloth among the body's columns of the texture. Without a back photo the back is made from the
    front (back.py)"""
    photos = photos | {"front": unfold(photos["front"])}
    made = mapping.shirt(meshes, photos, base, sess, view_samples)
    if made.main is None:
        return made
    body = [m for m in meshes if m.part != models.LONG_SLEEVE]
    box = uvraster.bounds(body)
    depth = uvraster.uvmap(body, "front", mapping.VIEW, box)[1]
    part = uvraster.texel_map(body, "front", box, mapping.VIEW, uvraster.TEX, depth)["part"]
    sleeve = np.array([m.part == models.SLEEVE for m in body] + [False])[part]
    plain = np.any(uvraster.sleeve_regions(body), 0)
    texture = made.texture.copy()
    texture[sleeve] = np.median(texture[plain], 0)
    light, dark = kitcolours.wide_pair(texture, _cloth(body))
    kind = made.back
    if photos.get("back") is None:
        torso = uvraster.torso_mask(body)
        ys, xs, on_front = uvraster.front_back(uvraster.texel_positions(body)[0], torso)
        front = np.zeros(torso.shape, bool)
        front[ys[on_front], xs[on_front]] = True
        texture, kind = back.from_front(texture, front, torso & ~front)
    return made._replace(texture=texture, light=light, dark=dark, back=kind)
