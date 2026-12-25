"""A logo as the fantasy kits use it: <folder>/mono/<name>.png, its shape in white (it takes the kit's colours), and
<folder>/color/<name>.png, its own colours without the white ground round it."""

import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from flkm.fantasy.tables import table

GROUND = (255, 0, 254)
WIDEST = 1400
INK = 60  # this far from white is a full colour
GREY, SPECKS = 32, 6  # the most a printed ground may be from white; what a JPEG adds to it


def prepare(picture, folder: Path, name: str, on_white=False, box=None) -> str:
    """Adds a picture (path, bytes or image) to the logos. on_white: the white between its letters goes too, not only
    the ground round it; box: only this part of it, in hundredths (x0, y0, x1, y1)."""
    source = io.BytesIO(picture) if isinstance(picture, bytes) else picture
    im = (source if isinstance(source, Image.Image) else Image.open(source)).convert("RGBA")
    if box:
        im = im.crop(tuple(round(v / 100 * s) for v, s in zip(box, im.size * 2)))
    im.thumbnail((WIDEST, WIDEST), Image.LANCZOS)
    a = np.array(im)
    from_white = 255 - a[..., :3].min(-1).astype(np.float32)
    none = _paper(from_white) if a[..., 3].min() > 252 else 0
    white = np.array(im)
    white[..., :3] = 255
    white[..., 3] = (a[..., 3] * np.clip((from_white - none) / (INK - none), 0, 1)).clip(0, 255).astype(np.uint8)
    if on_white:
        a[..., 3] = np.minimum(a[..., 3], np.clip(from_white * 2.5, 0, 255).astype(np.uint8))
    elif a[..., 3].min() > 252:  # no transparency at all: the white it is printed on
        a[_ground(im)] = 0
    for kind, q in (("mono", white), ("color", a)):
        (folder / kind).mkdir(parents=True, exist_ok=True)
        out = Image.fromarray(q, "RGBA")
        out.crop(out.getchannel("A").getbbox()).save(folder / kind / f"{name}.png")
    return name


def _paper(from_white) -> float:
    """how far from white the paper of a picture without transparency is: 0 when its corners are of a colour"""
    corners = float(np.median(from_white[[0, 0, -1, -1], [0, -1, 0, -1]]))
    return corners + SPECKS if corners <= GREY - SPECKS else 0


def _ground(im) -> np.ndarray:
    """the near white that touches a corner"""
    work = im.convert("RGB")
    right, low = im.width - 1, im.height - 1
    for corner in ((0, 0), (right, 0), (0, low), (right, low)):
        if min(work.getpixel(corner)) > 225:
            ImageDraw.floodfill(work, corner, GROUND, thresh=40)
    return np.all(np.asarray(work) == GROUND, -1)


def _photo(im) -> bool:
    """a photograph instead of a logo: a full box with many shades in it"""
    a = np.asarray(im.resize((200, 200)), int).reshape(-1, 4)
    on = a[:, 3] > 128
    if on.mean() < 0.98:
        return False
    n = np.sort(np.unique((a[on][:, :3] // 24) @ np.array([121, 11, 1]), return_counts=True)[1])[::-1]
    return int(np.searchsorted(np.cumsum(n), 0.85 * n.sum())) >= 10


def usable(folder: Path, name: str) -> bool:
    """not a photo, not a full box, not empty, neither too small nor too long"""
    with Image.open(folder / "color" / f"{name}.png") as im:
        if _photo(im.convert("RGBA")):
            return False
    with Image.open(folder / "mono" / f"{name}.png") as im:
        w, h = im.size
        cover = np.asarray(im.getchannel("A"), np.float32).mean() / 255
    return min(w, h) >= 40 and max(w, h) >= 150 and 0.2 < w / h < 8 and 0.04 < cover < 0.97


def mode(folder: Path, name: str) -> str:
    """mono, unless the mark is a solid badge whose one-colour shape would be a blob, or one known to lose its name"""
    if name in table("corrections")["in_colour"]:
        return "color"
    with Image.open(folder / "mono" / f"{name}.png") as im:
        return "color" if np.asarray(im.getchannel("A"), np.float32).mean() / 255 > 0.62 else "mono"
