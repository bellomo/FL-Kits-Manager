"""Colours of the fantasy kits: cloth, not screen colours, bright and never dull.

A club's colour goes to the mean of the nearest cloth of real shirts; away and third kits take pairs of colours real
away and third shirts have (data/palettes.json, measured on some thousands of real kits: only numbers)."""

import colorsys
import functools
import json
from pathlib import Path

import numpy as np

from flkm.fantasy.run import pick
from flkm.photokit.colour import hex_to_rgb

DATA = Path(__file__).parent / "data"
LUM = np.array([0.299, 0.587, 0.114])
_XYZ = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32).T
_WHITE = [0.9505, 1, 1.089]


@functools.cache
def palettes() -> dict:
    """{"cloth": colours of real shirts, "p2", "p3": [base, second, team] of real away and third ones}, in Lab"""
    return json.loads((DATA / "palettes.json").read_text(encoding="utf-8"))


@functools.cache
def _cloths() -> np.ndarray:
    return np.array(palettes()["cloth"], np.float32)


# ---------------------------------------------------------------- one colour


def hexrgb(h) -> np.ndarray:
    return np.array(hex_to_rgb(h), np.float32)


def hexs(c) -> str:
    return "#%02x%02x%02x" % tuple(np.clip(np.asarray(c), 0, 255).round().astype(int))


WHITE, BLACK = hexrgb("#f4f4f2"), hexrgb("#16171a")


def lum(c) -> float:
    c = np.asarray(c, np.float32)
    return float(0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])


def lums(a) -> np.ndarray:
    return a.reshape(-1, 3) @ LUM


def contrast(c, a="#ffffff", b="#111111") -> str:
    """of two colours, the one that reads on c"""
    return a if abs(lum(hexrgb(a)) - lum(c)) >= abs(lum(hexrgb(b)) - lum(c)) else b


def cdist(a, b) -> float:
    """how different two colours look: lightness most, then the colour itself"""
    return abs(lum(a) - lum(b)) + 0.2 * float(np.abs(np.asarray(a, float) - np.asarray(b, float)).sum())


def far(c, others, d=110) -> bool:
    return all(np.abs(c - o).sum() > d for o in others)


def lab(a) -> np.ndarray:
    a = np.asarray(a, np.float32) / 255
    a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    xyz = a @ _XYZ / np.array(_WHITE, np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def from_lab(q) -> np.ndarray:
    light, a, b = q[:3]
    fy = (light + 16) / 116
    f = np.array([fy + a / 500, fy, fy - b / 200])
    xyz = np.where(f > 0.2069, f**3, (f - 16 / 116) / 7.787) * np.array(_WHITE)
    c = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.204, 1.057]]) @ xyz
    c = np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - 0.055)
    return np.array([int(round(v)) for v in np.clip(c, 0, 1) * 255], np.float32)


def lab1(c) -> np.ndarray:
    return lab(np.asarray(c, np.float32)[None])[0]


def as_cloth(c) -> np.ndarray:
    """a club's screen colour as real cloth: towards the mean of the real shirts nearest to it"""
    q, cloths = lab1(c), _cloths()
    d = np.linalg.norm((cloths - q) * [0.7, 1, 1], axis=1)
    return from_lab(0.2 * q + 0.8 * cloths[np.argsort(d)[:14]].mean(0))


def shade(c, s=1.0) -> np.ndarray:
    """the print's shade of the cloth colour c: darker, or lighter on dark cloth; s 1 = what real prints show"""
    return shade_all(np.asarray(c, np.float32)[None], s)[0]


def shade_all(img, s) -> np.ndarray:
    light = img @ LUM.astype(np.float32)
    # a darker yellow leans to orange, not to green
    yellow = (img[..., 0] > 170) & (img[..., 1] > 140) & (img[..., 2] < 130)
    plain = np.where(light > 200, 0.095, 0.17)[..., None]
    k = np.where(yellow[..., None], np.array([0.045, 0.155, 0.12], np.float32), plain)
    hi, lo = img.max(-1, keepdims=True), img.min(-1, keepdims=True)
    rich = 0.6 + 0.8 * (hi - img) / (hi - lo + 1)  # the weaker channels lose more: deeper, not greyer
    k = np.where(yellow[..., None] | (hi - lo < 25), k, k * rich)
    return np.where((light > 62)[..., None], img * (1 - k * s), img + (255 - img) * 0.10 * s)


def _hls_of(c):
    return colorsys.rgb_to_hls(*(np.asarray(c, float) / 255))


def hue(c) -> float | None:
    """0..1, None for a grey, a near white or a near black"""
    h, _, s = _hls_of(c)
    return h if s > 0.25 and 30 < lum(c) < 235 else None


def _turn(a, b) -> float:
    """how far two hues are, round the circle (0..0.5)"""
    return min(abs(a - b), 1 - abs(a - b))


def dull(c) -> bool:
    """brown, olive, khaki or greyish: colours no one wears on a football shirt"""
    h, light, s = _hls_of(c)
    if light < 0.1 or light > 0.92:
        return False  # near black, near white are fine
    if s < 0.55:
        return True
    return (0.02 < h < 0.2 and light < 0.42) or (0.12 < h < 0.28 and light < 0.5)  # browns, olives


def muddy(c) -> bool:
    """sand, mustard, olive, brown, khaki, greyish: not for a third kit (black, white and cream-white are fine)"""
    h, light, s = _hls_of(c)
    if light < 0.13 or light > 0.9:
        return False
    if (h < 0.03 or h > 0.88) and light < 0.32:  # dark burgundy, plum: dull on the pitch
        return True
    if s < 0.42 or 0.1 < h < 0.2 and light < 0.5 and s < 0.8 or dull(c) and light < 0.75 and s < 0.5:
        return True
    return (0.03 < h < 0.125 and (light < 0.47 or s < 0.75)) or (0.125 <= h < 0.27 and (light < 0.42 or s < 0.55))


# ---------------------------------------------------------------- pairs: a kit's main and second colour


def third_pair(run, r, avoid):
    """(base, second colour, where from) of a real away or third shirt, in colours the club does not wear, far from
    those this run gave to other teams"""
    taken = [h for h in (hue(c) for c in avoid) if h is not None]
    made, best = run.made("thirds4"), []
    src = palettes()["p3"] + palettes()["p2"]
    for i in r.permutation(len(src))[:700]:
        b, c = (from_lab(q) for q in src[i][:2])
        h = hue(b)
        dark = lum(b) < 48 and hue(c) is not None and _hls_of(c)[2] > 0.6
        if muddy(c) or not dark and (muddy(b) or h is None):
            continue
        if not far(b, avoid, 130) or abs(lum(b) - lum(c)) < 45:
            continue
        if h is not None and not dark and any(_turn(h, t) < 0.075 for t in taken):
            continue
        near = min((float(np.linalg.norm(lab1(b) - lab1(m))) for m in made[-14:]), default=99)
        best.append((near * (0.55 if dark else 1), i, b, c))
    if not best:
        return *made_up_pair(run, r, avoid), "made"
    best.sort(key=lambda t: -t[0])
    _, i, b, c = best[r.integers(min(4, len(best)))]
    made.append(b)
    return b, c, src[i][2]


LIKELY = 2  # real away shirts to choose from: more of them would make the rare colours frequent


def away_pair(run, r, club, shown):
    """(base, second colour, where from) of a real away shirt, so as often white, black or coloured as those are: far
    from the home shirt, in a club colour or in another one, and then the second is the club's or a neutral. None if
    there is none"""
    good, made, src = [], run.made("aways4"), palettes()["p2"]
    for i in r.permutation(len(src)):
        b, c = (from_lab(q) for q in src[i][:2])
        if muddy(b) or not _apart(b, WHITE if lum(b) < 128 else BLACK, shown, 60):
            continue
        b = _of_the_club(b, club)
        mine = [q for q in club if abs(lum(b) - lum(q)) >= 60 and hue(q) is not None]
        c = _of_the_club(c, club)
        if not any(c is q for q in club) and (mine or hue(c) is not None):  # what says whose shirt it is
            c = mine[r.integers(len(mine))] if mine else WHITE if lum(b) < 128 else BLACK
        if not _apart(b, c, shown, 60):
            continue
        good.append((min((float(np.linalg.norm(lab1(b) - m)) for m in made[-10:]), default=60), i, b, c))
        if len(good) == LIKELY:
            break
    if not good:
        return None
    _, i, b, c = max(good, key=lambda t: t[0])
    made.append(lab1(b))
    return b, c, src[i][2]


def _of_the_club(q, club):
    """the club's own colour when q is nearly that one, else q"""
    v = lab1(q)
    near = min(club, key=lambda m: np.linalg.norm(lab1(m) - v))
    w = lab1(near)
    turn = abs((np.arctan2(w[2], w[1]) - np.arctan2(v[2], v[1]) + np.pi) % (2 * np.pi) - np.pi)
    grey = np.hypot(v[1], v[2]) <= 12 or np.hypot(w[1], w[2]) < 12
    return q if grey or np.linalg.norm(w - v) > 30 or turn > 0.35 else near


def _apart(b, c, shown, d) -> bool:
    """an away shirt far from the home one (light against dark) whose two colours tell from each other"""
    return abs(lum(b) - lum(c)) >= 60 and min(cdist(b, h) for h in shown) >= 100 and abs(lum(b) - lum(shown[0])) >= d


# goalkeepers: strong colours nobody else on the pitch wears; the second one is what their prints and trims show
KEEPER = [
    line.split()
    for line in """#d3ea2b #1c2024, #e3f04a #3f7d2c, #35d06a #0d3b2a, #1fae54 #d6f24a, #ff7a1c #1d1f24, #ff9a3d #8c2a12,
    #ff4f9a #3a1238, #f78fc0 #c21e64, #18bdb4 #0b3a45, #7fe3d4 #0f5c66, #7a35cf #d8c4ff, #a873e8 #31125e,
    #33a9ec #0a2a5c, #86cdf5 #1b4fa0, #f6cf1b #1b1c20, #e8333f #5b0d1c, #ff6b62 #7c1430, #2456d6 #8fe0ff,
    #1d2025 #c8f031, #1d2025 #ff6a2a, #1d2025 #25d3c4, #c9ccd2 #22252b, #0f6f63 #6ff0b4""".split(",")
]
SOBER = (18, 19, 20, 21)  # black and grey: seldom


def keeper_pair(run, r, others, no_brown=False):
    """a goalkeeper's two colours: far from what the team's three shirts show ((colour, how much), ...), and not the
    colours just given to other teams"""
    made, best = run.made("keepers"), []
    for i, pair in enumerate(KEEPER):
        b, c = (hexrgb(q) for q in pair)
        b = as_cloth(b) * 0.35 + b * 0.65  # brighter than the players' cloth
        lb = lab1(b)
        gap = min(float(np.linalg.norm((lb - lab1(q)) * [0.8, 1, 1])) / w for q, w in others)
        near = min((float(np.linalg.norm(lb - m)) for m in made[-9:]), default=60)
        score = min(gap, 55) + 0.5 * min(near, 50) + r.uniform(0, 14) - 14 * (i in SOBER)
        best.append((score, gap, b, c, lb))
    if no_brown:
        best = [t for t in best if not (t[3][0] > 90 and t[3][2] < 30 and t[3][1] < 60)]
    good = [t for t in best if t[1] > 38] or sorted(best, key=lambda t: -t[1])[:3]
    _, _, b, c, lb = max(good, key=lambda t: t[0])
    made.append(lb)
    return b, c


# ---------------------------------------------------------------- a third kit's colours made from a hue, when no real
# pair suits the club: a style and a harmony, bright like real kits

STYLES = {
    "vivid": ((0.45, 0.56), (0.80, 1.0)),
    "neon": ((0.52, 0.60), (0.95, 1.0)),
    "bright_pastel": ((0.72, 0.82), (0.75, 1.0)),
    "jewel": ((0.24, 0.34), (0.75, 1.0)),
}
STYLE_W = {"vivid": 4, "neon": 2, "bright_pastel": 1.5, "jewel": 1.5}
HARMONIES = {"complement": 3, "split": 2, "analogous": 2, "mono": 1.5, "black": 1, "white": 1, "triad": 1}
THEMES = (  # when nothing made from a hue suits either
    "#0e6b6b #ff7a59, #b9a3d9 #2a2350, #a8e6cf #1b1b1b, #f2937d #2b2d42, #d7f02a #111111, #5c1a2b #d4a94e, "
    "#55613a #e8dcb5, #f26a1b #111111, #f4a6c6 #14213d, #3a3d42 #39ff88, #d9c7a3 #5a3e2b, #cfe8f5 #1f4e79, "
    "#3d1f6b #00d1c1, #c9a227 #0d0d0d, #1f4d36 #f2c14e, #ff6f61 #ffd166"
).split(", ")


def _hls(h, light, s) -> np.ndarray:
    return np.array(colorsys.hls_to_rgb(h % 1, min(max(light, 0), 1), min(max(s, 0), 1)), np.float32) * 255


def _gap(c, others) -> float:
    """how far colour c is from the nearest of others: hue around the circle (counted less for greys, but most),
    lightness and saturation together"""
    h, light, s = _hls_of(c)
    best = 9.0
    for o in others:
        h2, l2, s2 = _hls_of(o)
        dh = _turn(h, h2) * 2 * min(s, s2)
        best = min(best, np.sqrt((4 * dh) ** 2 + (0.8 * (light - l2)) ** 2 + (0.4 * (s - s2)) ** 2))
    return best


def _made_up(r, taken, avoid):
    h = r.random()
    if any(_turn(h, t) < 0.07 for t in taken):
        return None
    style = pick(r, STYLE_W)
    if style == "neon" and not (0.12 < h < 0.45 or 0.8 < h < 0.95):
        style = "vivid"
    (l0, l1), (s0, s1) = STYLES[style]
    light, s = r.uniform(l0, l1), r.uniform(s0, s1)
    base = _hls(h, light, s)
    if dull(base) or not far(base, avoid, 120):
        return None
    harmony = pick(r, HARMONIES)
    other = 0.15 if light > 0.5 else 0.85  # the second colour on the other side of the lightness
    split, near, triad = r.choice([0.42, 0.58]), r.choice([-0.09, 0.09]), r.choice([1 / 3, 2 / 3])
    if harmony == "black":
        c1 = _hls(h, 0.08, 0.6)
    elif harmony == "white":
        c1 = _hls(h, 0.95, 0.2)
    else:
        h2 = h + {"complement": 0.5, "split": split, "analogous": near, "mono": 0, "triad": triad}[harmony]
        if harmony in ("mono", "analogous"):
            l2 = r.uniform(other - 0.07, other + 0.07)
        else:
            l2 = r.uniform(0.2, 0.32) if light > 0.5 else r.uniform(0.62, 0.8)
        c1 = _hls(h2, l2, r.uniform(0.8, 1.0))
    if abs(lum(c1) - lum(base)) < 70 or dull(c1):
        c1 = hexrgb(contrast(base))
    if r.random() < 0.6:  # an accent, not used here: the dice stay in step with the kits already in use
        r.choice([0.25, 0.5, 0.75]), r.uniform(0.45, 0.7)
    return base, c1


def made_up_pair(run, r, avoid):
    """(base, second colour): of many pairs made at random, one of the three farthest from those made before"""
    taken = [h for h in (hue(c) for c in avoid) if h is not None]
    pairs = [c for c in (_made_up(r, taken, avoid) for _ in range(150)) if c]
    if not pairs:
        return tuple(hexrgb(c) for c in THEMES[r.integers(len(THEMES))].split())
    made = run.made("thirds")
    if made:
        pairs.sort(key=lambda c: -min(_gap(c[0], made), 0.8 * _gap(c[1], made)))
        pairs = pairs[:3]
    pair = pairs[r.integers(len(pairs))]
    made.extend(pair)
    return pair
