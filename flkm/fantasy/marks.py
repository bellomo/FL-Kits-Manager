"""The marks on a fantasy kit: the maker, the sponsors, their pictures, sizes and colours.

A mark is a dict: {"logo": name, "mode": "mono" | "color"} (a picture <folder>/mono/<name>.png, a white shape that takes
any colour, or <folder>/color/<name>.png, its own colours) or {"text", "font"} (a name in letters); "variants": the
same mark in more versions, the one that reads best on the cloth is taken; "box": [width, height, y] on the shirt.
Logos are real companies' marks: they stay in the user's data folder, never in the repository."""

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.fantasy import FantasyError
from flkm.fantasy.colour import BLACK, LUM, WHITE, contrast, hexrgb, hexs, lum
from flkm.photokit import texture

FONT, BOLD_FONT = "bahnschrift.ttf", "segoeuib.ttf"  # bold: thin letters vanish at a distance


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
        long = d.get("mode", "mono") == "mono" and " " in d.get("name", "").strip() and im.width > 5 * im.height
        if not long:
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


def variant(d: dict, logos: Logos, cloth_here) -> dict:
    """a real mark on this cloth: of its versions (home, away) the one whose colours stand out most; the letters the
    cloth would swallow become black or white, each piece as a whole, the other colours stay"""
    if not d.get("variants"):
        return d
    here, best = np.median(cloth_here.reshape(-1, 3), axis=0), None

    def weak(c):
        return np.abs((c - here) @ LUM) + 0.2 * np.abs(c - here).sum(-1) < 150

    for name in d["variants"]:
        a = np.asarray(logos.open(name, "color"), np.float32)
        c = a[a[..., 3] > 200][:, :3]
        lost = float(weak(c).mean()) if len(c) else 1
        if best is None or lost < best[0]:
            best = (lost, name, a)
    _, name, a = best
    d = dict(d, logo=name, mode="color")
    if (a[..., 3] > 200).mean() > 0.72:  # a printed box: as it is
        return d
    changed = _readable(a, weak, here)
    return d if changed is None else dict(d, image=Image.fromarray(changed.astype(np.uint8), "RGBA"))


def _readable(was, weak, here):
    """the mark with what the cloth swallows in black or white; None when nothing is swallowed"""
    c, solid, a, w = was[..., :3], was[..., 3] > 200, was.copy(), weak(was[..., :3])
    clear = c[solid & ~w]
    light = lum(here) <= 128 or (
        len(clear) > 0.2 * solid.sum()
        and lum(np.median(clear, axis=0)) > 190
        and not weak(np.array([250.0, 250.0, 250.0]))
    )
    new = np.array(WHITE if light else BLACK, np.float32)
    lab, _ = ndimage.label(was[..., 3] > 60)
    pieces = list(enumerate(ndimage.find_objects(lab), 1))
    touched = [_piece(a[s], lab[s] == i, solid[s], w[s], new) for i, s in pieces]
    if not any(touched):
        return None
    for i, s in pieces:  # a word is not half black and half white
        q = (lab[s] == i) & solid[s]
        v = np.median(c[s][q], axis=0) if q.any() else new
        if v.max() - v.min() < 60 and abs(lum(v) - lum(new)) > 120:
            a[s][..., :3][lab[s] == i] = new
    for i, s in pieces:  # a plate whose writing went with its colours: as it is on the real shirt
        q = (lab[s] == i) & solid[s]
        if q.sum() < 1200 or ndimage.binary_fill_holes(q).mean() < 0.5:
            continue
        before = float(_written(was[s], q)[q].mean())
        now = _written(a[s], q) | (a[s][..., 3] < 128)
        if before > 0.06 and float(now[q].mean()) < 0.45 * before:
            a[s][lab[s] == i] = was[s][lab[s] == i]
    return a


def _written(a, q):
    """where a plate differs from its main colour"""
    return np.abs(a[..., :3] - np.median(a[..., :3][q], axis=0)).sum(-1) > 150


def _piece(x, m, solid, w, new) -> bool:
    """one piece of a mark (x: its pixels, changed in place; m: which are its own): was anything of it swallowed?"""
    q = m & solid
    lost = w & q
    if not q.sum() or lost.sum() <= 0.04 * q.sum():
        return False
    if lost.sum() > 0.5 * q.sum():
        keep = ndimage.binary_opening(~w & q, iterations=3)  # a clear shape inside it
        keep = ndimage.binary_dilation(keep, iterations=3) & ~w & q
        x[..., :3][m & ~keep] = new
        if keep.any() and np.abs(np.median(x[..., :3][keep], axis=0) - new).sum() < 200:
            # it would melt with the rest: the cloth shows through
            x[..., 3] = x[..., 3] * (1 - np.clip(ndimage.gaussian_filter(keep.astype(np.float32), 0.8), 0, 1))
    elif (lost & ndimage.binary_opening(lost, iterations=5)).any():
        x[..., :3][lost] = new
    else:
        x[..., :3][lost] = np.median(x[..., :3][q & ~lost], axis=0)
    return True
