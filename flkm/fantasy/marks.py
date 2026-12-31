"""The marks on a fantasy kit: the maker, the sponsors, their pictures, sizes and colours.

A mark is a dict: {"logo": name, "mode": "mono" | "color"} (a picture <folder>/mono/<name>.png, a white shape that takes
any colour, or <folder>/color/<name>.png, its own colours) or {"text", "font"} (a name in letters); "variants": the
same mark in more versions, the one that reads best on the cloth is taken; "box": [width, height, y] on the shirt;
"own": the user's logo, never replaced by its name in letters; "keep": never printed in one colour.
Logos are real companies' marks: they stay in the user's data folder, never in the repository."""

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.fantasy import FantasyError
from flkm.fantasy.colour import LUM, contrast, hexrgb, hexs, lum
from flkm.fantasy.readable import READS, readable, standout
from flkm.photokit import texture

FONT, BOLD_FONT = "bahnschrift.ttf", "segoeuib.ttf"  # bold: thin letters vanish at a distance
LONG = 7  # a wordmark longer than this, in heights, is unreadable at shirt size


class Logos:
    """the folders of logos, looked at in order (each with mono/ and color/)"""

    def __init__(self, *folders):
        self.folders = [Path(f) for f in folders]

    def file(self, name: str, mode: str = "mono") -> Path | None:
        return next((p for f in self.folders if (p := f / mode / f"{name}.png").is_file()), None)

    def open(self, name: str, mode: str = "mono") -> Image.Image:
        file = self.file(name, mode)
        if file is None:
            raise FantasyError(f"no logo {mode}/{name}.png in {', '.join(map(str, self.folders))}")
        with Image.open(file) as im:
            return im.convert("RGBA")


def picture(d: dict, logos: Logos, size=200) -> Image.Image:
    if d.get("image"):
        return d["image"]
    if d.get("logo"):
        return logos.open(d["logo"], d.get("mode", "mono"))
    return texture.render_text(d["text"], d.get("font", FONT), size)


def _cropped(im: Image.Image) -> Image.Image:
    return im.crop(im.getchannel("A").point(lambda v: 255 * (v > 24)).getbbox() or (0, 0, *im.size))


def mark(d: dict, logos: Logos, size=200, stack=False) -> Image.Image:
    """the mark's picture without the empty margin round it; stack: large letters, a long name on two lines"""
    if not stack:
        return _cropped(picture(d, logos, size))
    if d.get("logo"):
        im = _cropped(picture(d, logos, size))
        long = d.get("mode", "mono") == "mono" and " " in d.get("name", "").strip() and im.width > LONG * im.height
        if not long or d.get("own"):
            return im
        d = {"text": d["name"]}  # a long thin wordmark is unreadable at shirt size: its name on two lines instead
    d = dict(d, font=BOLD_FONT)
    words = d["text"].split()
    if len(d["text"]) <= 9 or len(words) < 2:
        return _cropped(picture(d, logos, size))
    cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    halves = (words[:cut], words[cut:])
    lines = [_cropped(picture(dict(d, text=" ".join(w)), logos, size)) for w in halves]
    gap = size // 6
    out = Image.new("RGBA", (max(i.width for i in lines), sum(i.height for i in lines) + gap))
    y = 0
    for i in lines:
        out.alpha_composite(i, ((out.width - i.width) // 2, y))
        y += i.height + gap
    return out


# ---------------------------------------------------------------- sizes


def fit(logo: Image.Image, w, h, turned=False) -> dict:
    """the size argument of texture.paste_logo that keeps the logo inside w x h (turned: after a quarter turn)"""
    lw, lh = (logo.height, logo.width) if turned else logo.size
    return {"w": w} if lw / lh >= w / h else {"h": h}


def room(logo: Image.Image, area, w, h) -> tuple[int, int]:
    """the box for a mark: the same surface for every shape (a wide name gets wide, a square badge stays small)"""
    a = logo.width / logo.height
    return round(min(w, (area * a) ** 0.5)), round(min(h, (area / a) ** 0.5))


def front_room(logo: Image.Image) -> tuple[int, int]:
    """the front sponsor's box: a name stays low and wide, only a badge (square or round) may be taller"""
    return room(logo, 46000, 440, 150 if logo.width < 1.4 * logo.height else 128)


def thin(logo: Image.Image) -> bool:
    """are its strokes so thin at shirt size that lines behind it would eat them"""
    w, h = front_room(logo)
    a = np.asarray(logo.getchannel("A").resize((max(w, 1), max(h, 1)))) > 110
    return bool(ndimage.binary_erosion(a, iterations=4).sum() < 0.10 * a.sum())


# ---------------------------------------------------------------- colours


def ink(region, prefer, need=80, share=0.97) -> tuple[str, str | None]:
    """(colour, outline or None) for a mark on this patch of the kit: the first of the kit's own colours whose
    lightness differs by `need` from nearly every pixel of it, else white or black; with an outline in the opposite
    when the patch is two-tone and no colour does"""
    light = region.reshape(-1, 3) @ LUM

    def reads(c):
        return float((np.abs(light - lum(c)) >= need).mean())

    for c in prefer:
        if reads(c) >= share:
            return hexs(c), None
    best = max((hexrgb("#ffffff"), hexrgb("#111111")), key=reads)
    return hexs(best), None if reads(best) >= share else contrast(best)


def clearest(region, colours, first=None, need=110) -> str | None:
    """the colour for a small mark on cloth of several colours: the one that stands out most from nearly all of them,
    `first` (the sponsor's) when it does nearly as well; None when none stands out"""
    px = region.reshape(-1, 3)

    def stands_out(c):
        light = np.abs(px @ LUM - lum(c))
        if np.percentile(light, 3) < 65:  # yellow on white: another colour, but as light
            return 0.0
        apart = light + 0.2 * np.abs(px - c).sum(1)
        dull = 40 * (lum(c) < 200)  # small letters: dark ones and mid tones read worse than light ones
        grey = 60 * (70 <= lum(c) < 200 and np.ptp(c) < 45)
        return float(np.percentile(apart, 3)) - dull - grey

    best = max(colours, key=stands_out)
    if stands_out(best) < need:
        return None
    return first if first and stands_out(hexrgb(first)) >= max(need, 0.8 * stands_out(best)) else hexs(best)


def _too_tall(size, box) -> bool:
    """a cut with scraps of cloth far above or below the sponsor: made to fit its place, the sponsor would be tiny"""
    return box[0] / box[1] > 3 * size[0] / size[1]


def variant(d: dict, logos: Logos, cloth_here) -> dict:
    """a real mark on this cloth: of its versions (home, away) the one whose colours stand out most, and what the
    cloth would still swallow made to read (readable.py)"""
    if not d.get("variants"):
        return d
    here, found = np.median(cloth_here.reshape(-1, 3), axis=0), []
    for name in d["variants"]:
        a = np.asarray(logos.open(name, "color"), np.float32)
        c = a[a[..., 3] > 200][:, :3]
        lost = float((standout(c, here) < READS).mean()) if len(c) else 1
        bad = "box" in d and _too_tall((a.shape[1], a.shape[0]), d["box"])
        found.append((bad, lost, name, a))
    *_, name, a = min(found, key=lambda f: f[:2])
    d = dict(d, logo=name, mode="color")
    if (a[..., 3] > 200).mean() > 0.72:  # a printed box: as it is
        return d
    changed = readable(a, here)
    return (
        d if changed is None else dict(d, image=Image.fromarray(changed.round().clip(0, 255).astype(np.uint8), "RGBA"))
    )
