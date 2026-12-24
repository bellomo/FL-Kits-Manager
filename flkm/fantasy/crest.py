"""The crest on a fantasy kit: the club's own colours, or the same crest in one ink.

Real clubs do it on many away and third shirts and hardly ever at home: the crest in the colour of the sponsor and the
maker, or tone on tone, the cloth showing where its other colours were. On cloth of light and dark (stripes, checks)
they keep its own colours, and so does this."""

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

from flkm.fantasy.colour import LUM, contrast, hexrgb, lum, lums

CHANCE = {"p1": 0.04, "p2": 0.45, "g": 0.45}  # how often it is recoloured; the others (third, fourth): OTHERS
OTHERS = 0.55
MARK = 0.65  # of those, how many take the marks' colour; the rest is tone on tone
CALM = 45  # cloth whose lightness varies more keeps the crest as it is
READS, TONE = 80, 90  # how far in lightness the ink is from the cloth: the marks' colour at least, a tone exactly
PALE = 215  # tone on tone on cloth lighter than this would be a washed-out grey: the marks' colour instead
NEAR, SWALLOWED = 110, 0.75  # a crest with more than this of it so near the cloth's colour cannot be seen
HALF = 0.5  # nor one with more than this of it, and of its rim
APART, SMALL = 90, 0.03  # colours of a crest nearer than this are one; a colour on less of it than this is left out


def dress(crest: Image.Image, slot: str, r, chest, shorts, ink: str | None):
    """(the crest for the chest, the one for the shorts, "own" | "mark" | "tone"); chest, shorts: the cloth where they
    go; ink: the colour of the kit's marks, None when they have their own colours"""
    chance = CHANCE.get(slot, CHANCE.get(slot[0], OTHERS))
    if r.random() >= chance or np.ptp(np.percentile(lums(chest), (3, 97))) > CALM:
        return *(seen(crest, c) for c in (chest, shorts)), "own"
    kind = "mark" if r.random() < MARK or np.median(lums(chest)) > PALE else "tone"
    return *(_on(crest, np.median(c.reshape(-1, 3), axis=0), kind, ink) for c in (chest, shorts)), kind


def seen(crest: Image.Image, cloth) -> Image.Image:
    """the crest as it is, or with a white or black line round it on cloth of its own colour (red on red)"""
    a, ground = np.asarray(crest.convert("RGBA")), np.median(cloth.reshape(-1, 3), axis=0)
    solid = a[..., 3] > 128
    line = max(2, round(0.03 * max(crest.size)))
    near = np.abs(a[..., :3] - ground).sum(-1) < NEAR
    rim = solid & ~ndimage.binary_erosion(solid, iterations=line)
    if near[solid].mean() < SWALLOWED and (near[solid].mean() < HALF or near[rim].mean() < HALF):
        return crest
    alpha = Image.fromarray(np.pad(a[..., 3], line))
    out = Image.new("RGBA", alpha.size, contrast(ground))
    out.putalpha(alpha.filter(ImageFilter.MaxFilter(2 * line + 1)))
    out.alpha_composite(crest.convert("RGBA"), (line, line))
    return out


def _on(crest, cloth, kind, ink):
    if kind == "tone":
        colour = tone(cloth)
    elif ink and abs(lum(hexrgb(ink)) - lum(cloth)) >= READS:
        colour = hexrgb(ink)
    else:
        colour = hexrgb(contrast(cloth))
    return printed(crest, colour, dark=lum(colour) < lum(cloth))


def tone(cloth) -> np.ndarray:
    """the cloth's colour, darker or (dark cloth) lighter"""
    c, light = np.asarray(cloth, np.float32), lum(cloth)
    return c * (1 - TONE / light) if light > 110 else c + (255 - c) * TONE / (255 - light)


def printed(crest: Image.Image, ink, dark: bool) -> Image.Image:
    """the crest in one ink, its other colours left to the cloth: a dark ink takes its dark parts, a light one its
    light parts, what is in between is half there; a line round it where its edge would be lost"""
    crest = without_plate(crest.convert("RGBA"))
    a = np.asarray(crest, np.float32)
    solid = a[..., 3] > 128
    colours = _colours(crest, solid)
    colours = colours[np.argsort(colours @ LUM)[:: -1 if dark else 1]]
    share = np.linspace(0, 1, len(colours)) if len(colours) > 1 else np.ones(1)
    far = np.stack([np.square(a[..., :3] - c).sum(-1) for c in colours])
    much = share[far.argmin(0)]
    line = max(1, round(0.025 * max(crest.size)))
    # padded: a crest cut to its shape touches the picture's border
    shape = Image.fromarray(np.pad(solid, line).astype(np.uint8) * 255)
    inner = np.asarray(shape.filter(ImageFilter.MinFilter(2 * line + 1)))[line:-line, line:-line] > 0
    edge = solid & ~inner
    if much[edge].mean() < 0.6:
        much = np.where(edge, 1, much)
    out = np.empty_like(a)
    out[..., :3] = ink
    out[..., 3] = a[..., 3] * much
    return Image.fromarray(out.clip(0, 255).round().astype(np.uint8), "RGBA")


def off_paper(crest: Image.Image) -> Image.Image:
    """the game's crest cut to its picture, without the white square some stand on"""
    crest = crest.crop(crest.getchannel("A").getbbox())
    px = np.asarray(crest).astype(int)
    rim = np.concatenate([px[0], px[-1], px[:, 0], px[:, -1]])
    return without_plate(crest) if np.median(rim, axis=0)[:3].min() > 225 else crest


def without_plate(crest: Image.Image) -> Image.Image:
    """the crest without the square of one colour some of the game's crests stand on"""
    a = np.asarray(crest).copy()
    rim = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]).astype(int)
    colour = np.median(rim, axis=0)
    if (np.abs(rim - colour).sum(1) < APART).mean() < 0.6 or colour[3] < 250:
        return crest
    pieces, _ = ndimage.label(np.abs(a.astype(int) - colour).sum(-1) < APART)
    plate = np.isin(pieces, np.setdiff1d(np.concatenate([pieces[0], pieces[-1], pieces[:, 0], pieces[:, -1]]), 0))
    if plate.mean() > 0.97:
        return crest
    a[plate, 3] = 0
    out = Image.fromarray(a, "RGBA")
    return out.crop(out.getchannel("A").getbbox())


def _colours(crest, solid) -> np.ndarray:
    """the crest's main colours, the most common first; never none"""
    px = Image.fromarray(np.asarray(crest.convert("RGB"))[solid][None])
    few = px.quantize(12, Image.Quantize.MEDIANCUT)
    table = np.array(few.getpalette(), np.float32).reshape(-1, 3)
    found = []
    for n, i in sorted(few.getcolors(), reverse=True):
        if all(np.abs(table[i] - c).sum() >= APART for c in found) and (not found or n >= SMALL * px.width):
            found.append(table[i])
    return np.array(found)
