"""The colour of a kit's numbers and names, readable on its texture.

A kitserver kit has its fonts in its folder: the files config.txt names as BackNumbersFile (the shirt's back),
LegNumbersFile (the shorts) and NameFontFile (the name on the back), glyphs the game shows in their own colour. A new
texture (made from photos or Football Manager images) keeps the fonts of the kit it replaces, whose colour was chosen
for the old kit: white numbers on a kit now white cannot be read. So when a texture is staged for such a kit, its
numbers are checked where they go: the back's number and the name on the back's number area, the shorts' number on
the shorts. When a font's colour reads there less than MIN_CONTRAST (WCAG contrast ratio), the font gets a colour of
the kit that reads well there (GOOD), else black, white or the kit's colour that reads best (the back and the shorts
may so have numbers of two colours, as real kits do).
"""

import re
from pathlib import Path

import numpy as np
from PIL import Image

from flkm.game import ftex, ftex_write
from flkm.photokit import kitcolours

MIN_CONTRAST = 3.0  # WCAG contrast ratio for large text: numbers below this on the back or the shorts are recoloured
GOOD = (
    4.5  # WCAG contrast ratio for normal text: a colour of the kit that reads this well is used before black or white
)
GAIN = 0.3  # a new colour must read this much better than the one the fonts have
BACK = ((200 / 2048, 800 / 2048), (790 / 2048, 1190 / 2048))  # rows, columns: the back's number (the back is upside
# down above the shoulders in the texture)
SHORTS = (  # rows, columns: the shorts, inside both legs (the texture is black around them)
    ((1250 / 2048, 1850 / 2048), (40 / 2048, 380 / 2048)),
    ((1250 / 2048, 1850 / 2048), (1680 / 2048, 2010 / 2048)),
)
SHARE = 0.08  # the colours of an area that cover at least this much of it
KIT_COLOURS = 6  # the kit's colours tried for the numbers (before black and white)
FONTS = (("BackNumbersFile", "back"), ("NameFontFile", "back"), ("LegNumbersFile", "shorts"))  # where each goes
PARTS = {"back": (BACK,), "shorts": SHORTS}


def _area(shape, boxes) -> np.ndarray:
    mask = np.zeros(shape[:2], bool)
    for (y0, y1), (x0, x1) in boxes:
        mask[round(y0 * shape[0]) : round(y1 * shape[0]), round(x0 * shape[1]) : round(x1 * shape[1])] = True
    return mask


def _colours(tex, mask) -> list[np.ndarray]:
    return kitcolours.palette(tex, mask, n=KIT_COLOURS, min_share=SHARE)


def readable(tex, colour, part: str) -> float:
    """how well a number in colour reads on a part of the texture ("back" or "shorts"): the lowest contrast ratio
    with the colours of that part"""
    return _contrast(colour, _under(np.asarray(tex, float), part))


def _under(tex, part: str) -> list[np.ndarray]:
    """the colours of a part of the texture"""
    return _colours(tex, _area(tex.shape, PARTS[part]))


def _contrast(colour, under) -> float:
    return min(kitcolours.contrast_ratio(colour, c) for c in under)


def choose(tex, current, part: str) -> np.ndarray | None:
    """the colour for the numbers on a part of the texture (RGB), or None when the one they have (current) reads well
    enough there,
    or when no colour reads better: the first of the kit's colours that reads well (GOOD), else the colour that reads
    best of the kit's, black and white"""
    tex = np.asarray(tex, float)
    under = _under(tex, part)  # measured once: a texture has millions of texels
    if _contrast(current, under) >= MIN_CONTRAST:
        return None
    every = _area(tex.shape, [((0, 1), (0, 1))])
    options = _colours(tex, every) + [kitcolours.NUMBER_BLACK, kitcolours.NUMBER_WHITE]
    scores = [_contrast(c, under) for c in options]
    good = [c for c, s in zip(options[:-2], scores) if s >= GOOD]
    best = good[0] if good else options[int(np.argmax(scores))]  # the first of equals: a colour of the kit
    return best if _contrast(best, under) >= _contrast(current, under) + GAIN else None


def font_colour(image: Image.Image) -> np.ndarray | None:
    """the colour of a font's glyphs: their fill, the middle fifth of its opaque pixels by brightness (a thin edge in
    another shade left out); None: no glyph"""
    rgba = np.asarray(image.convert("RGBA"), float)
    glyphs = rgba[rgba[..., 3] > 200][:, :3]
    if not len(glyphs):
        return None
    order, n = np.argsort(glyphs.sum(1)), len(glyphs)
    return glyphs[order[n * 2 // 5 : max(n * 3 // 5, n * 2 // 5 + 1)]].mean(0)


def recolour(data: bytes, colour) -> bytes:
    """a font (FTEX) with its glyphs' fill in colour, their shading and edges kept (a brighter edge as the fill)"""
    rgba = np.asarray(ftex.to_image(ftex.parse(data)), float)
    lum = rgba[..., :3].mean(2, keepdims=True)
    fill = lum[rgba[..., 3] > 200]
    top = float(np.median(fill)) if len(fill) else 0.0
    shade = np.clip(lum / top, 0, 1) if top else 1.0  # a black font has no shades to keep
    rgba[..., :3] = np.asarray(colour, float) * shade
    image = Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA")
    return ftex_write.encode_strip(image, header=data[:0x40])


def kit_fonts(folder: Path, tex) -> dict[str, bytes]:
    """file name -> the font coloured again, for each font of the kit in folder whose numbers would not read where
    they go on tex (choose); {} when they all read, or the kit names no font"""
    config = Path(folder) / "config.txt"
    text = config.read_text(encoding="utf-8-sig", errors="replace") if config.is_file() else ""
    out = {}
    for key, part in FONTS:
        m = re.search(rf"^\s*{key}\s*=\s*(\S+)", text, re.MULTILINE)
        path = Path(folder) / f"{m.group(1)}.ftex" if m else None
        if path is None or not path.is_file():
            continue
        current = font_colour(ftex.to_image(ftex.parse(path.read_bytes())))
        new = choose(tex, current, part) if current is not None else None
        if new is not None:
            out[path.name] = recolour(path.read_bytes(), new)
    return out


def texture_rgb(path: Path) -> np.ndarray:
    """a kit's texture as RGB: a PNG, or an FTEX (the game's kit kept as a version)"""
    path = Path(path)
    if path.suffix.lower() == ".ftex":
        image = ftex.to_image(ftex.parse(path.read_bytes()), opaque=True)
    else:
        image = Image.open(path)
    return np.asarray(image.convert("RGB"), float)
