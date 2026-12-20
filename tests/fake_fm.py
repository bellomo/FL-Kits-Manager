"""A Football Manager kit image drawn by the tests (the FC'12 template's shape and folds in plain colours; wide: the
same on the wide template of fm_templates.py)."""

import numpy as np
from PIL import Image, ImageDraw

from flkm.photokit import fm, fm_templates

RED, WHITE, BLUE = (200, 30, 40), (250, 250, 250), (30, 60, 200)


def image(body=RED, sleeves=None, bands=(), marks=(), size=fm.SIZE, folds=True) -> Image.Image:
    """the shirt in one colour on a transparent background; sleeves: their colour; bands: (x0, x1, colour) columns of
    the body; marks: (x0, y0, x1, y1, colour) boxes; in pixels of the template;
    folds: with the template's folds drawn over the colours, as on the real images"""
    shape = Image.new("L", (fm.SIZE, fm.SIZE), 0)
    ImageDraw.Draw(shape).polygon(fm.OUTLINE, fill=255)
    out = Image.new("RGB", (fm.SIZE, fm.SIZE), body)
    draw = ImageDraw.Draw(out)
    for x0, x1, colour in bands:
        draw.rectangle((x0, 0, x1 - 1, fm.SIZE), fill=colour)
    if sleeves:
        seam = [*fm.SEAM, *fm.UNDERARM[1:], (fm.SIZE, 230), (fm.SIZE, 0)]
        draw.polygon(seam, fill=sleeves)
        draw.polygon([(2 * fm.AXIS - x, y) for x, y in seam], fill=sleeves)
    for x0, y0, x1, y1, colour in marks:
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=colour)
    if folds:
        shade = np.exp(fm.folds(fm.SIZE))[..., None]
        px = (np.asarray(out, np.float32) + fm.DARK) * shade - fm.DARK
        out = Image.fromarray(np.clip(px, 0, 255).round().astype(np.uint8))
    out.putalpha(shape)
    return out if size == fm.SIZE else out.resize((size, size), Image.LANCZOS)


def wide(body=RED, sleeves=None, marks=(), size=fm_templates.SIZE, folds=True) -> Image.Image:
    """the same on the wide template (fm_templates.WIDE): its shape, its armhole seam and its folds"""
    t = fm_templates.WIDE
    shape = Image.new("L", (fm.SIZE, fm.SIZE), 0)
    ImageDraw.Draw(shape).polygon(t.outline, fill=255)
    out = Image.new("RGB", (fm.SIZE, fm.SIZE), body)
    draw = ImageDraw.Draw(out)
    if sleeves:
        x, y = t.armpit
        seam = [*t.seam, (x + 30, y + 40), (fm.SIZE, y + 40), (fm.SIZE, 0)]
        draw.polygon(seam, fill=sleeves)
        draw.polygon([(2 * t.axis - x, y) for x, y in seam], fill=sleeves)
    for x0, y0, x1, y1, colour in marks:
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=colour)
    if folds:
        shade = np.exp(fm_templates.folds(t, fm.SIZE))[..., None]
        px = (np.asarray(out, np.float32) + fm.DARK) * shade - fm.DARK
        out = Image.fromarray(np.clip(px, 0, 255).round().astype(np.uint8))
    out.putalpha(shape)
    return out if size == fm.SIZE else out.resize((size, size), Image.LANCZOS)


def columns_even(texture: np.ndarray) -> float:
    """how much the columns of a piece of texture differ from their own median (0: straight vertical stripes)"""
    t = texture.astype(int)
    return float(np.abs(t - np.median(t, 0)).max(-1).mean())
