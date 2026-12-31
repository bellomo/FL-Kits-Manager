"""A logo as the fantasy kits use it: <folder>/mono/<name>.png, its shape in white (it takes the kit's colours), and
<folder>/color/<name>.png, its own colours without the white ground round it."""

import hashlib
import io
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.fantasy import FantasyError
from flkm.fantasy.files import write_whole
from flkm.fantasy.tables import table
from flkm.fantasy.web import slug

WIDEST = 1400
INK = 60  # this far from white is a full colour
LOST = 0.18  # lines between two colours, over the length of the outline: more, and one colour alone hides a drawing
OWN = "my_"  # how the names of the user's own logos begin
GREY, SPECKS = 32, 6  # the most a printed ground may be from white; what a JPEG adds to it


def prepare(
    picture, folder: Path, name: str, on_white=False, box=None, without=(), inside=False, whole=False, bare=False
) -> str:
    """Adds a picture (path, bytes or image) to the logos. on_white: the white between its letters goes too, not only
    the ground round it; box: only this part of it, in hundredths (x0, y0, x1, y1); without: parts to leave out, the
    same way; inside: the mark is the white part of the picture, what is round it an outline to leave out;
    whole: its white is of the picture, a flag's, up to the corners; bare: white letters on no ground, made for dark
    cloth, are in its shape too."""
    source = io.BytesIO(picture) if isinstance(picture, bytes) else picture
    im = (source if isinstance(source, Image.Image) else Image.open(source)).convert("RGBA")
    for part in without:
        im.paste((0, 0, 0, 0), tuple(round(v / 100 * s) for v, s in zip(part, im.size * 2)))
    if box:
        im = im.crop(tuple(round(v / 100 * s) for v, s in zip(box, im.size * 2)))
    im.thumbnail((WIDEST, WIDEST), Image.LANCZOS)
    a = np.array(im)
    if inside:
        a[..., 3] = (a[..., 3] * (a[..., :3].min(-1) / 255.0)).astype(np.uint8)
        a[..., :3] = 0
        im = Image.fromarray(a, "RGBA")
    from_white = 255 - a[..., :3].min(-1).astype(np.float32)
    none = _paper(from_white) if a[..., 3].min() > 252 else 0
    if bare and a[..., 3].min() <= 252:
        from_white[_bare(a[..., 3] > 128, from_white)] = 255
    white = np.array(im)
    white[..., :3] = 255
    white[..., 3] = (a[..., 3] * np.clip((from_white - none) / (INK - none), 0, 1)).clip(0, 255).astype(np.uint8)
    if not _solid(Image.fromarray(white[..., 3])):
        white[..., 3] = (white[..., 3] * (1 - inner(a[..., :3], white[..., 3]))).astype(np.uint8)
    if on_white:
        a[..., 3] = np.minimum(a[..., 3], np.clip(from_white * 2.5, 0, 255).astype(np.uint8))
    elif not whole and a[..., 3].min() > 252:  # no transparency at all: the white it is printed on
        a[_ground(im)] = 0
    if bare and not a[..., 3].any():
        raise ValueError("there is nothing in it but white")
    for kind, q in (("mono", white), ("color", a)):
        out = Image.fromarray(q, "RGBA")
        out.crop(out.getchannel("A").getbbox()).save(png := io.BytesIO(), "PNG")
        write_whole(folder / kind / f"{name}.png", png.getvalue())
    return name


def _bare(on, from_white) -> np.ndarray:
    """the white parts that nothing holds: most of their edge is on no ink, as that of a badge's letters is not"""
    parts, n = ndimage.label(on & (from_white < INK), np.ones((3, 3)))
    rim = (parts > 0) & ~ndimage.binary_erosion(parts > 0, np.ones((3, 3)))
    out = ndimage.binary_dilation(~on, np.ones((3, 3)), iterations=2, border_value=1)
    edge, open_ = (np.bincount(parts[x], minlength=n + 1) for x in (rim, rim & out))
    free = open_ > 0.5 * edge
    free[0] = False
    return free[parts]


def _paper(from_white) -> float:
    """how far from white the paper of a picture without transparency is: 0 when its corners are of a colour"""
    corners = float(np.median(from_white[[0, 0, -1, -1], [0, -1, 0, -1]]))
    return corners + SPECKS if corners <= GREY - SPECKS else 0


def _ground(im) -> np.ndarray:
    """the near white that touches a corner"""
    a = np.asarray(im.convert("RGB")).astype(int)
    out = np.zeros(a.shape[:2], bool)
    for y, x in ((0, 0), (0, -1), (-1, 0), (-1, -1)):
        if a[y, x].min() > 225 and not out[y, x]:
            regions, _ = ndimage.label((np.abs(a - a[y, x]).sum(-1) <= 40) & ~out)
            out |= regions == regions[y, x]
    return out


def _pairs(a, d):
    """each pixel beside the one d further, down and across"""
    return (a[d:], a[:-d]), (a[:, d:], a[:, :-d])


def inner(rgb, alpha) -> np.ndarray:
    """what one colour alone would hide, 0 to 1: the name in a badge of two colours, neither of them white. It is cut
    out of the shape, and what is inside it (the hole of an "a") stays. All 0 where little would be lost"""
    light, on = rgb.astype(np.float32) @ np.float32([0.299, 0.587, 0.114]), alpha > 230
    none, d = np.zeros(on.shape, np.float32), max(2, round(max(on.shape) / 150))
    lines = edge = 0
    for (on1, on2), (l1, l2) in zip(_pairs(on, d), _pairs(light, d)):
        lines += int((on1 & on2 & (np.abs(l1 - l2) > 70)).sum())
        edge += int((on1 != on2).sum())
    if lines <= LOST * edge:
        return none
    low, high = np.percentile(light[on], (2, 98))
    pale = light > (low + high) / 2
    parts, n = ndimage.label(on & pale)
    more, m = ndimage.label(on & ~pale)
    parts[more > 0] = more[more > 0] + n
    size = np.bincount(parts.ravel(), minlength=n + m + 1)
    cut = np.zeros(n + m + 1, bool)
    boxes = ndimage.find_objects(parts)
    for i in sorted(range(1, n + m + 1), key=lambda i: -size[i]):  # what is round a part comes before it
        if size[i] < 12:
            continue
        box = tuple(slice(max(0, s.start - d - 1), s.stop + d + 1) for s in boxes[i - 1])
        mine = parts[box] == i
        ring = parts[box][ndimage.binary_dilation(mine, iterations=d) & ~ndimage.binary_dilation(mine)]
        near = np.bincount(ring, minlength=1)
        near[0] = 0
        if near.sum() > 0.6 * len(ring) and size[round_it := int(near.argmax())] > size[i]:
            cut[i] = not cut[round_it]
    return ndimage.gaussian_filter(cut[parts].astype(np.float32), 0.7)


def _textured(im) -> bool:
    im = im.copy()
    im.thumbnail((300, 300))
    a = np.asarray(im).astype(np.float32)
    on = a[..., 3] > 200
    if sum(side.mean() > 0.6 for side in (on[0], on[-1], on[:, 0], on[:, -1])) < 3:
        return False
    grey = a[..., :3].mean(2)
    steps = ndimage.maximum_filter(grey, 3) - ndimage.minimum_filter(grey, 3)
    steps = steps[ndimage.binary_erosion(on, iterations=2)]
    return steps.size > 0 and float(((steps > 4) & (steps < 60)).mean()) > 0.5


def _photo(im) -> bool:
    """a photograph instead of a logo: a full box with many shades in it, or one with texture nearly everywhere, even
    where its sky went away with the ground"""
    if _textured(im):
        return True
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


def own(folder: Path, picture: Path) -> str:
    """a logo of the user's, of any size and shape, prepared once; its name says what is in the file, so that another
    picture with the same name does not take its place"""
    try:
        name = f"{OWN}{slug(picture.stem)}_{hashlib.sha256(picture.read_bytes()).hexdigest()[:8]}"
        if not all((folder / kind / f"{name}.png").is_file() for kind in ("mono", "color")):
            prepare(picture, folder, name, bare=True)
        return name
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        why = "it is not a picture that can be read" if isinstance(e, Image.UnidentifiedImageError) else e
        raise FantasyError(f"{picture.name} cannot be used as a logo: {why}") from e


def boxed(im: Image.Image) -> bool:
    """a photograph, or a picture with a ground of its own up to its edges: on a shirt it is a patch"""
    return bool(_photo(im) or (np.asarray(im.getchannel("A")) > 128).mean() > 0.98)


def _solid(alpha: Image.Image) -> bool:
    """a badge full of ink: it goes in its colours"""
    return np.asarray(alpha.crop(alpha.getbbox()), np.float32).mean() / 255 > 0.62


def mode(folder: Path, name: str) -> str:
    """mono, unless the mark is a solid badge whose one-colour shape would be a blob, or one known to lose its name"""
    if name in table("corrections")["in_colour"]:
        return "color"
    with Image.open(folder / "mono" / f"{name}.png") as im:
        return "color" if _solid(im.getchannel("A")) else "mono"
