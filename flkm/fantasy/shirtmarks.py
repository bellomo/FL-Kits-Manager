"""The marks of a real shirt cut out of its texture: the sponsor on the chest, the one on the back, the maker: what the
generic third and goalkeeper shirts of the same team need to look like its own.

The cloth under a mark is taken from its own column, above and below it: right for plain cloth and upright stripes; of
the team's real shirts the one whose cloth is best explained that way gives the cleanest cut. Where the automatic cut
goes wrong, the corrections (corrections.py) name a rectangle and an ink read by eye."""

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.fantasy import smallmarks
from flkm.game import kits
from flkm.photokit import kitfolder

SIZE = (2048, 2048)
KNOWN = {  # logo -> maker: a small maker's mark is swapped for the clean logo of its shape
    "adidas": "adidas",
    "wd_nike": "Nike",
    "puma": "Puma",
    "umbro": "Umbro",
    "kappa": "Kappa",
    "joma": "Joma",
    "hummel": "Hummel",
    "kelme": "Kelme",
    "givova": "Givova",
    "legea": "Legea",
    "errea": "Erreà",
}


def texture_of(folder, slot) -> Image.Image | None:
    """the picture of a kitserver kit, by the file its config.txt names (also with spaces in it)"""
    d = Path(folder) / slot
    config = d / "config.txt"
    if not config.is_file():
        return None
    m = kitfolder._value(config.read_text(encoding="utf-8-sig", errors="replace"), "KitFile")
    file = d / f"{m.group(2)}.ftex" if m else None
    if file is None or not file.is_file():
        return None
    im = kits.Kit(0, slot, "", file=file).picture(SIZE[0]).convert("RGB")
    return im if im.size == SIZE else im.resize(SIZE, Image.LANCZOS)


def _median(rows, axis):
    return np.median(rows, axis=axis)


def _label(al):
    return ndimage.label(ndimage.binary_dilation(al > 0.35, iterations=4))


def cut(a, box, keep, need=500, how="", one=0, at=None, top=None):
    """The mark in box: {"im": RGBA picture, "x", "y": its middle, "rough", "stray": how unclean the cloth round it is,
    "one": printed in one colour}, or None.

    keep(cx, cy, w, h): which pieces belong to it; need: the fewest pixels. how: "" cloth of upright stripes, "rows" of
    hoops or fades, "thick" a solid mark tied to thin lines of the cloth, "ink" by its commonest colour. one: pieces
    this far apart are one mark, only the largest (or the nearest to `at`) stays; top: above it only what is tied to
    the mark."""
    x0, y0, x1, y1 = box
    r = a[y0:y1, x0:x1]
    if how == "rows":
        bg = np.broadcast_to(_median(r, 1)[:, None], r.shape)
    else:
        bg = np.broadcast_to(ndimage.median_filter(_median(r, 0), size=(9, 1)), r.shape)
    al = np.clip((np.abs(r - bg).max(-1) - 38) / 60, 0, 1)
    al[al < 0.12] = 0
    if how == "ink":
        al = _common_ink(r)
    if how == "thick":
        al = al * ndimage.binary_dilation(ndimage.binary_opening(al > 0.35, iterations=8), iterations=7)
    lab, _ = _label(al)
    good, stray = np.zeros(al.shape, bool), 0
    for i, s in enumerate(ndimage.find_objects(lab), 1):
        m, (ys, xs) = lab[s] == i, s
        w, h = xs.stop - xs.start, ys.stop - ys.start
        cx, cy = (xs.start + xs.stop) / 2 + x0, (ys.start + ys.stop) / 2 + y0
        pillar = h > 80 and h > 2.4 * w and abs(cx - 1024) > 110  # a stripe
        if ys.start > 1 and not pillar and keep(cx, cy, w, h):
            good[s] |= m
        elif (al[s] * m).sum() > 60:
            stray += 1
    if one and good.any():
        good &= _one_group(al, good, one, at and (at[0] - x0, at[1] - y0))
    if top and good.any():
        g, _ = ndimage.label(ndimage.binary_dilation(good, iterations=5))
        for i, s in enumerate(ndimage.find_objects(g), 1):
            if (s[0].start + s[0].stop) / 2 + y0 < top:
                good &= g != i
    al = al * good
    if (al > 0.5).sum() < need:
        return None
    unexplained = np.abs(ndimage.gaussian_filter1d(r, 3, axis=0) - bg).max(-1)
    rough = float((unexplained[~ndimage.binary_dilation(good, iterations=6)] > 30).mean())
    return _lifted(r, bg, al, x0, y0) | {"rough": round(rough, 3), "stray": stray}


def _one_group(al, good, reach, at):
    """the largest group of pieces, or the one nearest to at"""
    g, k = ndimage.label(ndimage.binary_dilation(good, iterations=reach))
    size = ndimage.sum_labels(al * good, g, range(1, k + 1))
    if at:
        c = np.array(ndimage.center_of_mass(al * good, g, range(1, k + 1)))
        size = np.where(size > 60, -np.hypot((c[:, 0] - at[1]) * 1.5, c[:, 1] - at[0]), -9e9)
    return g == 1 + int(np.argmax(size))


def _lifted(r, bg, al, x0, y0) -> dict:
    """the picture of what al covers, the cloth's colour taken out of it"""
    ys, xs = np.nonzero(al > 0.3)
    s = (slice(max(ys.min() - 2, 0), ys.max() + 3), slice(max(xs.min() - 2, 0), xs.max() + 3))
    alpha, cloth, here = al[s][..., None], bg[s], r[s]
    col = np.where(alpha > 0.05, (here - (1 - alpha) * cloth) / np.maximum(alpha, 0.05), 0).clip(0, 255)
    # the edge takes the colour of the solid part next to it: no halo of the old cloth
    solid = alpha[..., 0] > 0.92
    if solid.sum() > 50:
        i = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
        col = np.where(solid[..., None], col, col[tuple(i)])
    full = ndimage.binary_fill_holes(alpha[..., 0] > 0.4)
    if full.mean() > 0.72 and (alpha[..., 0] > 0.5).mean() > 0.4 and alpha.shape[1] > 90:
        # a printed box: the letters in it have the cloth's colour, and keep it
        hole = np.clip(ndimage.gaussian_filter(full.astype(np.float32), 0.7) * 1.4 - 0.2, 0, 1)[..., None]
        col = here * full[..., None] + col * ~full[..., None]
        alpha = np.maximum(alpha, hole * full[..., None])
    return {
        "im": Image.fromarray(np.dstack([col, alpha[..., 0] * 255]).round().astype(np.uint8), "RGBA"),
        "x": (s[1].start + s[1].stop) / 2 + x0,
        "y": (s[0].start + s[0].stop) / 2 + y0,
        "one": one_colour(col, alpha[..., 0], np.median(cloth.reshape(-1, 3), axis=0)),
    }


def one_colour(col, al, cloth) -> bool:
    """is it printed in one colour (then it may take any)? thin strokes keep some of the cloth"""
    c = col[al > 0.9]
    if not len(c):
        return False
    far = np.abs(c - cloth).sum(1)
    ink = np.median(c[far >= np.percentile(far, 60)], axis=0)
    t = np.clip(((c - cloth) @ (ink - cloth)) / max(((ink - cloth) ** 2).sum(), 1), 0.35, 1)[:, None]
    return float((np.linalg.norm(c - (cloth + t * (ink - cloth)), axis=1) < 62).mean()) > 0.95


def _common_ink(r):
    """for cloth its columns do not explain: the colour that is common where the sponsor is and rare round it is the
    sponsor's; where that colour is (0..1)"""
    h, w = r.shape[:2]
    mid = np.zeros((h, w), bool)
    mid[25 : int(0.52 * h), int(0.2 * w) : int(0.8 * w)] = True
    q = (r // 36).astype(int) @ np.array([64, 8, 1])
    n = np.bincount(q[mid], minlength=512) / mid.sum() - 1.6 * np.bincount(q[~mid], minlength=512) / (~mid).sum()
    ink = np.median(r[mid & (q == int(np.argmax(n)))], axis=0)
    return np.clip((95 - np.abs(r - ink).max(-1)) / 50, 0, 1) * mid


# ---------------------------------------------------------------- the sponsor

CHEST_X, CHEST_Y = 790, 1196  # the corner of the chest looked at for prints


def printed(a):
    """where the chest is printed: edges that do not run on along the whole column or row (those are stripes)"""
    r = ndimage.gaussian_filter(a[CHEST_Y:1600, CHEST_X:1258], (1.2, 1.2, 0))
    g = np.hypot(ndimage.sobel(r, 0), ndimage.sobel(r, 1)).max(-1) / 4
    g = g - ndimage.median_filter(np.median(g, axis=0), 5)[None] - np.median(g, axis=1)[:, None]
    return np.where(g > 16, np.minimum(g, 80), 0)


def _plain(im) -> bool:
    """a piece of cloth, not a mark: full and of one colour"""
    im = np.asarray(im, np.float32)
    on = im[..., 3] > 200
    if on.mean() < 0.8:
        return False
    col = im[..., :3][on]
    return float((np.abs(col - np.median(col, axis=0)).max(-1) < 30).mean()) > 0.93


def _taken(c, g) -> float:
    """how much of the chest's print the cut mark has"""
    h, w = c["im"].height, c["im"].width
    y, x = int(round(c["y"] - h / 2)) - CHEST_Y + 400, int(round(c["x"] - w / 2)) - CHEST_X + 400
    m = np.zeros((g.shape[0] + 800, g.shape[1] + 800), bool)
    m[y : y + h, x : x + w] = np.asarray(c["im"].getchannel("A")) > 90
    m = ndimage.binary_dilation(m, iterations=6)[400:-400, 400:-400]
    return float((g * m).sum() / max(g.sum(), 1))


def boxed(a, g=None) -> dict | None:
    """the last resort: the sponsor with the cloth round it, as a printed box"""
    g = printed(a) if g is None else g
    lab, n = ndimage.label(ndimage.binary_dilation(ndimage.gaussian_filter(g, 2) > 6, iterations=14))
    if not n:
        return None
    k = 1 + int(np.argmax(ndimage.sum_labels(g, lab, range(1, n + 1))))
    ys, xs = np.nonzero((lab == k) & (g > 0))
    y0, y1 = max(int(np.percentile(ys, 1)) - 9, 0), min(int(np.percentile(ys, 99)) + 10, g.shape[0])
    x0, x1 = max(int(np.percentile(xs, 1)) - 11, 0), min(int(np.percentile(xs, 99)) + 12, g.shape[1])
    if x1 - x0 < 100 or y1 - y0 < 30 or y1 - y0 > 330:
        return None
    x0, x1, y0, y1 = x0 + CHEST_X, x1 + CHEST_X, y0 + CHEST_Y, y1 + CHEST_Y
    im = Image.fromarray(a[y0:y1, x0:x1].clip(0, 255).astype(np.uint8), "RGB").convert("RGBA")
    where = {"im": im, "x": (x0 + x1) / 2, "y": (y0 + y1) / 2}
    return where | {"rough": 0.7, "stray": 0, "one": False, "score": 0.7, "boxed": True}


def _of_sponsor(x, y, w, h) -> bool:
    low = y > 1224 or y > 1180 and abs(x - 1024) < 100
    centred = 770 < x < 1278 and abs(x - 1024) + w / 2 < 330
    return centred and low and y < 1590 and not (h < 13 and w > 60) and w < 640 and h < 380 and w * h > 90


def sponsor(a) -> dict | None:
    """the best of the cuts, by how clean it is and how much of the print it has"""
    best, g = None, printed(a)
    if g.sum() <= 45000:  # nothing is printed on this chest
        return None
    for how, one in (("", 0), ("rows", 0), ("thick", 0), ("ink", 16)):
        c = cut(a, (690, 1130, 1358, 1760), _of_sponsor, 1200, how, one, top=1224)
        if c and 90 <= c["im"].width <= 560 and c["im"].height <= 400 and not _plain(c["im"]):
            c["one"] |= how == "ink"
            c["taken"] = _taken(c, g)
            hard = {"thick": 0.25, "ink": 0.5}.get(how, 0)
            c["score"] = c["rough"] + 0.012 * c["stray"] + hard + 1.1 * max(0.72 - c["taken"], 0)
            if not best or c["score"] < best["score"]:
                best = c
        if best and best["score"] < 0.15:
            break
    if not best or best["score"] > 0.7:
        best = boxed(a, g) or best
    return best


# ---------------------------------------------------------------- back and maker


def back(a) -> dict | None:
    """the sponsor under the number (the back is upside down in the texture)"""

    def keep(x, y, w, h):
        return 780 < x < 1268 and 60 < y < 300 and w < 480 and h < 170 and w * h > 90

    c = cut(a, (690, 40, 1358, 460), keep, 700, one=16)
    if not c or c["rough"] > 0.09 or c["stray"] > 7 or c["im"].height > 0.9 * c["im"].width:
        return None
    return c | {"im": c["im"].rotate(180)}


def maker(a) -> dict | None:
    def keep(x, y, w, h):
        return 790 < x < 962 and 1085 < y < 1225 and w < 175 and h < 130 and w * h > 60

    c = cut(a, (770, 1040, 966, 1420), keep, 150, one=3, at=(890, 1153))
    return c and c | {"one": True}


def _shape(im):
    al = im.getchannel("A")
    al = al.crop(al.point(lambda v: 255 * (v > 90)).getbbox())
    return np.asarray(al.resize((64, 64), Image.BOX), np.float32) / 255, al.width / al.height


def known_maker(im, logos) -> tuple[str | None, str | None, float]:
    """(logo, maker, likeness 0..1) of the clean logo that this small one is, by shape"""
    a, ra = _shape(im)
    best = (None, None, 0.0)
    for name, brand in KNOWN.items():
        if logos.file(name) is None:
            continue
        b, rb = _shape(logos.open(name))
        if 0.72 < ra / rb < 1.38:
            soft = [ndimage.gaussian_filter(q, 1.5).ravel() for q in (a, b)]
            best = max(best, (name, brand, float(np.corrcoef(*soft)[0, 1])), key=lambda t: t[2])
    return best


# ---------------------------------------------------------------- by hand


def by_hand(a, rect, ink) -> dict | None:
    """the sponsor in a rectangle read by eye (units of 10 pixels from 774, 1190). ink: "b" as a printed box, "o" as a
    disc, or its colours (w, k, #rrggbb, with commas); the areas that run out of the rectangle are the cloth's"""
    x0, y0, x1, y1 = (int(v) * 10 + d for v, d in zip(rect, (774, 1190, 774, 1190)))
    one = False
    if ink in ("b", "o"):
        r = a[y0:y1, x0:x1]
        al = np.ones(r.shape[:2], np.float32) if ink == "b" else _disc(*r.shape[:2])
    else:
        x0, y0, x1, y1 = x0 - 40, y0 - 40, x1 + 40, y1 + 40  # a letter that crosses the line stays whole
        colours = [{"w": "#ffffff", "k": "#101010"}.get(c, c) for c in ink.split(",")]
        one = len(colours) == 1
        r = a[y0:y1, x0:x1]
        al = _of_inks(r, colours, 40)
        if not (al > 0.5).any():
            return None
        r = r[tuple(ndimage.distance_transform_edt(al < 0.9, return_distances=False, return_indices=True))]
        al = np.where(ndimage.binary_dilation(al > 0.3, iterations=2), al, 0)
        ys, xs = np.nonzero(al > 0.3)
        top, left = max(ys.min() - 3, 0), max(xs.min() - 3, 0)
        s = (slice(top, ys.max() + 4), slice(left, xs.max() + 4))
        r, al = r[s], al[s]
        x0, y0 = x0 + left, y0 + top
        x1, y1 = x0 + r.shape[1], y0 + r.shape[0]
    im = Image.fromarray(np.dstack([r, al * 255]).round().clip(0, 255).astype(np.uint8), "RGBA")
    where = {"im": im, "x": (x0 + x1) / 2, "y": (y0 + y1) / 2}
    return where | {"rough": 0.0, "stray": 0, "one": one, "score": 0.0, "boxed": ink == "b"}


def _disc(h, w):
    y, x = np.mgrid[0:h, 0:w]
    d = np.hypot((x - w / 2 + 0.5) / (w / 2), (y - h / 2 + 0.5) / (h / 2))
    return np.clip((1 - d) * w / 4, 0, 1).astype(np.float32)


def _of_inks(r, colours, margin):
    """where those colours are, in pieces whose middle is inside the margin"""
    h, w = r.shape[:2]
    inks = [np.array([int(c[i : i + 2], 16) for i in (1, 3, 5)], np.float32) for c in colours]
    al = np.clip((120 - np.min([np.linalg.norm(r - c, axis=-1) for c in inks], axis=0)) / 55, 0, 1).astype(np.float32)
    lab, _ = ndimage.label(al > 0.3)
    for i, s in enumerate(ndimage.find_objects(lab), 1):
        m = lab[s] == i
        cy, cx = (s[0].start + s[0].stop) / 2, (s[1].start + s[1].stop) / 2
        inside = margin <= cy <= h - margin and margin <= cx <= w - margin
        if m.sum() < 25 or not inside or smallmarks._touches_edge(s, (h, w)):
            al[s][m] = 0
    return al


# ---------------------------------------------------------------- all of a team's


def trim(mark) -> None:
    """without the specks far from the mark: they would make it small"""
    im = np.asarray(mark["im"]).copy()
    g, n = ndimage.label(ndimage.binary_dilation(im[..., 3] > 60, iterations=9))
    size = ndimage.sum_labels(im[..., 3] > 128, g, range(1, n + 1))
    keep = np.isin(g, [i for i, q in enumerate(size, 1) if q > 0.03 * max(size)])
    if not keep.any():
        return
    im[..., 3] *= keep
    ys, xs = np.nonzero(im[..., 3] > 40)
    w, h = mark["im"].size
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    mark["im"] = Image.fromarray(im, "RGBA").crop(box)
    mark["x"] += (box[0] + box[2] - w) / 2
    mark["y"] += (box[1] + box[3] - h) / 2


def of_team(folder, slots, hand: dict) -> dict[str, dict]:
    """slot -> {"img": the texture (float RGB), "sponsor", "back", "maker"} for each of the team's real shirts; hand:
    the team's corrections (corrections.py)"""
    out = {}
    by_eye = (hand.get("sponsor") or "p1") if hand.get("rect") else None
    for s in slots:
        im = texture_of(folder, s)
        if im is None:
            continue
        a = np.array(im, np.float32)
        for x0, y0, x1, y1 in hand.get("clear", ()):  # what touches the sponsor: plain cloth there
            a[y0:y1, x0:x1] = np.median(a[y0:y1, x1 : x1 + 60].reshape(-1, 3), axis=0)
        if s == by_eye:
            m = by_hand(a, hand["rect"], hand["ink"])
        else:
            m = boxed(a) if s == hand.get("box") else sponsor(a)
            if m:
                trim(m)
        if m:  # the thin writing, and no ground of the real shirt's cloth
            if m.get("boxed"):
                m = m if hand.get("asis") else smallmarks.unbox(a, m)
            elif not hand.get("nosmall"):
                m = smallmarks.small(a, m)
        out[s] = {"img": a, "sponsor": m, "back": back(a), "maker": maker(a)}
        if out[s]["back"]:
            trim(out[s]["back"])
    return out
