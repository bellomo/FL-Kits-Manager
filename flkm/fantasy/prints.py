"""The prints of the fantasy kits' cloth, after a look at some thousands of real kits.

On real shirts the print is flat, large and two-tone (the cloth and one shade of it), not fine lines: facets, slanted
slashes, foliage, road maps, chevrons in stripes, hatched hexagons, mazes, ethnic tiles, scales, waves, smoke, the
crest blown up. Each function takes (team, r) and returns a mask 0..1; the same mask in the second colour is a bold
graphic. Drawn on flat cloth coordinates (cloth.U across, cloth.V up, metres), so nothing stretches on the sides or
sleeves."""

import copy
import re

import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.fantasy import cloth as C
from flkm.fantasy.drawn import (
    MM,
    cut_paper,
    flashes,
    lasers,
    linocut,
    roses,
    splinters,
    star_field,
    sticks,
    strokes,
    veins,
    vines,
)
from flkm.fantasy.masks import band, cells, hash2, noise, rot, step, tri
from flkm.fantasy.patterns import (
    beads,
    bubbles,
    fans,
    foliage,
    honeycomb,
    isobars,
    labyrinth,
    lozenge_fade,
    nested_cells,
    pinhoops,
    pixel_spine,
    scaffold,
    shoals,
    sketch,
    slats,
    sparks,
    totem,
    zigwarp,
)
from flkm.fantasy.traced import (
    angular,
    arrows,
    bent_lines,
    blossoms,
    bolts,
    bricks,
    burst,
    camo,
    circuit,
    contours,
    cracked,
    crumple,
    diamonds,
    dots_fade,
    dotted_rays,
    drybrush,
    facets,
    flow,
    folds,
    glitch,
    halftone,
    hatch,
    hexagons,
    interference,
    leopard,
    long_dashes,
    marble,
    maze,
    mesh,
    moire,
    needles,
    palms,
    pixels,
    rain,
    rays,
    ridges,
    rings,
    ripple,
    roads,
    scratch_stripes,
    shard_panels,
    shards,
    skyline,
    slashes,
    splash,
    sprinkle,
    streaks,
    string_net,
    swirl,
    terraces,
    tesserae,
    thorns,
    triangles,
    waves,
    web,
    steps,
    spearheads,
    links,
    scallops,
    net,
    wicker,
    hourglass,
    brushwork,
    woven,
    zigbands,
    zigzag,
)
from flkm.photokit import texture


def chevrons(t, r):  # stripes made of stacked chevrons
    w, p = r.choice([0.045, 0.06]), r.choice([0.05, 0.075])
    c = (C.U + w / 2) % w - w / 2
    f = ((C.V + np.abs(c) * r.choice([-1, 1]) * 0.9) / p) % 1
    return np.clip(f, 0, 1) * band(c, w * 0.42)


def scales(t, r):  # rows of drops
    s = r.choice([0.022, 0.03])
    j = np.floor(C.V / s)
    u = (C.U / s * 1.3 + 0.5 * (j % 2)) % 1 - 0.5
    v = C.V / s - j
    e = np.abs(u) - 0.46 * np.sin(np.pi * np.clip(v, 0, 1)) ** 0.7
    return np.maximum(band(e, 0.06), step(-0.22 - e, 0.05) * 0.8)


def _glyph(r, n, density=0.48):
    q = r.random(((n + 1) // 2, (n + 1) // 2)) < density
    q = q | q.T if r.random() < 0.6 else q
    g = np.concatenate([q, q[::-1][n % 2 :]], 0)
    return np.concatenate([g, g[:, ::-1][:, n % 2 :]], 1)


def tiles(t, r):  # a woven, ethnic tile: a random symmetric figure, repeated
    n = int(r.choice([9, 11, 13]))
    a, b, s = _glyph(r, n), _glyph(r, n), r.choice([0.006, 0.0075])
    u, v = rot(45) if r.random() < 0.35 else (C.U, C.V)
    i, j = np.floor(u / s).astype(int), np.floor(v / s).astype(int)
    odd = ((i // n) + (j // n)) % 2 == 1
    return np.where(odd, a[j % n, i % n], b[j % n, i % n]).astype(np.float32)


def smoke(t, r):
    s = int(r.integers(999))
    w1, w2 = noise(C.U, C.V, 0.12, s, 3), noise(C.U, C.V, 0.12, s + 1, 3)
    return np.clip(0.5 + 1.1 * noise(C.U + 0.1 * w1, C.V + 0.1 * w2, 0.09, s + 2, 4), 0, 1)


def houndstooth(t, r):
    s = r.choice([0.02, 0.028])
    x, y = (C.U / s) % 2, (C.V / s) % 2
    d = np.floor((C.U + C.V) / s * 2) % 2 == 0
    a, b = x < 1, y < 1
    return np.where(a & b, 1.0, np.where(~a & ~b, 0.0, d)).astype(np.float32)


def shadow_stripes(t, r):
    w = r.choice([0.03, 0.045, 0.06])
    return band((C.U % (2 * w)) - w, w / 2)


def shadow_duo(t, r):  # one wide, one narrow
    w = r.choice([0.05, 0.065])
    c = C.U % (2 * w) - w
    return np.maximum(band(c, w * 0.36), band(np.abs(c) - w * 0.62, w * 0.07))


def shadow_hoops(t, r):
    w = r.choice([0.03, 0.045])
    return band((C.V % (2 * w)) - w, w / 2)


def diagonals(t, r):
    a, _ = rot(r.choice([35, 45, 60, -35, -45, -60]))
    w = r.choice([0.02, 0.035, 0.055])
    return band((a % (2 * w)) - w, w / 2)


def plaid(t, r):  # tonal checks
    s = r.choice([0.03, 0.045])
    return 0.5 * band((C.U % (2 * s)) - s, s / 2) + 0.5 * band((C.V % (2 * s)) - s, s / 2)


def chequer(t, r):
    s = r.choice([0.035, 0.05])
    return ((np.floor(C.U / s) + np.floor(C.V / s)) % 2).astype(np.float32)


def city(t, r):  # the town's own motif, in flat shapes (motifs.py, drawings.py; cities.py says which)
    from flkm.fantasy import drawings, motifs

    if t.get("motif_was"):  # another motif on a shirt already made: its dice go on as they did with the first one
        mine = copy.deepcopy(r)
        city({**t, "motif": t["motif_was"], "motif_was": None}, r)
        r = mine
    kind = t["motif"]["kind"]
    return (drawings.drawing(t["motif"]) or motifs.CITY.get(kind) or motifs.OLD.get(kind) or PRINTS[kind])(t, r)


def initials(t, r):  # the club's initials in blocks
    words = [w for w in re.findall(r"[^\W\d_]+", t["name"]) if len(w) > 1]
    s = "".join(w if w.isupper() and len(w) < 5 else w[0] for w in words)[:5].upper() or t["name"][:3].upper()
    a = np.asarray(texture.render_text(s, "ariblk.ttf", 120).convert("RGBA"))[..., 3] / 255
    across = np.where(
        C.ZONE["body"] & ~C.LOWER, -C.U, C.U
    )  # the back is upside down on the texture: else it reads mirrored
    h = r.choice([0.035, 0.05])
    w = h * a.shape[1] / a.shape[0]
    j = np.floor(C.V / (h * 1.35))
    v, u = 1 - (C.V / (h * 1.35) - j) * 1.35, ((across + 0.5 * w * (j % 2)) / (w + h * 0.35)) % 1 * (1 + h * 0.35 / w)
    ok = (v >= 0) & (v < 1) & (u < 1)
    return np.where(
        ok,
        a[
            np.clip((v * a.shape[0]).astype(int), 0, a.shape[0] - 1),
            np.clip((u * a.shape[1]).astype(int), 0, a.shape[1] - 1),
        ],
        0,
    ).astype(np.float32)


def big_crest(t, r, w=0.34, cx=None, cy=1.20):  # the crest blown up over the front, as on national shirts
    im = Image.open(t["crest"]).convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox() or (0, 0, *im.size))
    a = np.asarray(im.resize((400, max(1, round(400 * im.height / im.width))), Image.LANCZOS), np.float32)
    L, al = a[..., :3].mean(-1), a[..., 3] / 255
    L = ndimage.gaussian_filter(L, 1.5)
    edge = np.hypot(ndimage.sobel(L, 0), ndimage.sobel(L, 1)) * (ndimage.minimum_filter(al, 5) > 0.5)
    m = np.maximum(np.clip(edge / 160, 0, 1), (ndimage.maximum_filter(al, 7) - ndimage.minimum_filter(al, 7)))
    h = w * a.shape[0] / a.shape[1]
    cx = r.choice([0.0, 0.05, -0.05]) if cx is None else cx
    u, v = (C.FX - cx) / w + 0.5, (cy - C.FY) / h + 0.5
    ok = (u >= 0) & (u < 1) & (v >= 0) & (v < 1) & C.ZONE["body"] & C.LOWER
    q = ndimage.map_coordinates(m, [np.clip(v, 0, 1) * (a.shape[0] - 1), np.clip(u, 0, 1) * 399], order=1)
    return np.where(ok, q, 0).astype(np.float32)


# ---------------------------------------------------------------- second round, from all the 7900 real kits looked at


def zebra(t, r):
    s = int(r.integers(999))
    x = C.V * r.choice([26, 34]) + 1.5 * noise(C.U, C.V, 0.09, s, 2) + 3.2 * np.abs(C.U) * r.choice([-4, 4])
    return step(np.sin(x * 2 * np.pi / 2) - 0.15 + 0.5 * noise(C.U, C.V, 0.05, s + 1, 2), 0.2)


def camo_pixel(t, r):
    s, k = r.choice([0.009, 0.013]), int(r.integers(999))
    u, v = np.floor(C.U / s) * s, np.floor(C.V / s) * s
    return 0.5 * (noise(u, v, 0.05, k, 2) > 0.05) + 0.5 * (noise(u, v, 0.05, k + 1, 2) > 0.2)


def herringbone(t, r):
    w, g = r.choice([0.03, 0.045]), r.choice([0.009, 0.013])
    return step(((C.V + np.abs((C.U % (2 * w)) - w)) % g / g - 0.5) * g)


def lattice(t, r):  # crossed diagonal lines
    s = r.choice([0.022, 0.034, 0.05])
    a, b = rot(r.choice([45, 58]))[0], rot(-r.choice([45, 58]))[0]
    m = np.maximum(band((a % s) - s / 2, 0.0014), band((b % s) - s / 2, 0.0014))
    return m if r.random() < 0.5 else np.maximum(m, 0.5 * ((np.floor(a / s) + np.floor(b / s)) % 2))


def cubes(t, r):  # stacked cubes, three shades
    s = r.choice([0.03, 0.045])
    x, y = C.U / (s * 0.866), C.V / s
    q = [np.floor(x), np.floor(y - x / 2), np.floor(y + x / 2)]
    k = (q[0] + q[1] + q[2] + q[1]) % 3
    return k / 2


def seigaiha(t, r):  # overlapping arcs
    s = r.choice([0.035, 0.05])
    m = np.zeros_like(C.U)
    for k in range(4):  # nearer rows cover the ones behind
        j = np.floor(C.V / (s / 2)) - 1 + (2 - k)
        cx = (np.floor(C.U / s - 0.5 * (j % 2)) + 0.5 + 0.5 * (j % 2)) * s
        d = np.hypot(C.U - cx, C.V - j * s / 2) / (s / 2)
        m = np.where(d < 1, step(np.cos(d * 3 * 2 * np.pi), 0.6), m)
    return m


def crosses(t, r):
    i, j, x, y = cells(r.choice([0.026, 0.038]), brick=True)
    a, b = np.abs(x), np.abs(y)
    return step(np.maximum(0.09 - np.minimum(a, b), -9), 0.04) * (np.maximum(a, b) < 0.30)


def stars(t, r):
    i, j, x, y = cells(r.choice([0.032, 0.05]), brick=True)
    a = np.arctan2(x, y)
    q = np.abs(((a / (2 * np.pi / 5)) + 0.5) % 1 - 0.5) * 2 * np.pi / 5
    return step(0.30 * np.cos(np.pi / 5 * 2) / np.cos(np.pi / 5 * 2 - q) * 1.0 - np.hypot(x, y), 0.03)


def dots(t, r):
    s = r.choice([0.016, 0.026, 0.04])
    i, j, x, y = cells(s, brick=True)
    return step(r.choice([0.2, 0.28]) - np.hypot(x, y), 0.05)


def barcode(t, r):  # vertical lines of every width
    s = r.choice([0.006, 0.010])
    k = np.floor(C.U / s)
    return hash2(k, 0, r.integers(99)) ** 1.6


def ripple_h(t, r):  # sound waves: horizontal lines, bent
    g, s = r.choice([0.012, 0.018]), int(r.integers(999))
    y = C.V + 0.045 * noise(C.U * 1.4, C.V, 0.10, s, 2)
    return step(((y % g) / g - 0.55) * g, 0.0015)


def pulse(t, r):  # wavy vertical ribbons, swelling and thinning
    w, p = r.choice([0.03, 0.045]), r.choice([0.14, 0.2])
    x = (C.U % w) - w / 2
    k = np.floor(C.U / w)
    return band(x, w * (0.10 + 0.32 * (0.5 + 0.5 * np.sin(C.V * 2 * np.pi / p + k * r.choice([1.05, np.pi])))))


def petals(t, r):  # flat round flowers
    s = r.choice([0.055, 0.08])
    i, j, x, y = cells(s, brick=True)
    h = hash2(i, j)
    x, y = x + 0.12 * (h - 0.5), y + 0.12 * (hash2(j, i) - 0.5)
    d, a = np.hypot(x, y), np.arctan2(y, x) + h * 6
    n = r.choice([5, 6, 8])
    return step(0.22 + 0.13 * np.cos(n * a) - d, 0.03) * (d > 0.07) * np.where(h > 0.5, 1.0, 0.6)


def leaves(t, r):  # leaves with their rib, each turned its own way
    s = r.choice([0.045, 0.065])
    i, j, x, y = cells(s, brick=True)
    a = hash2(i, j, r.integers(99)) * 2 * np.pi
    p, q = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    e = 0.17 * np.clip(1 - (p / 0.46) ** 2, 0, 1) - np.abs(q)
    ribs = band(q, 0.015) + band(((p + np.abs(q)) % 0.13) - 0.065, 0.012)
    return step(e, 0.03) * (1 - 0.8 * np.clip(ribs, 0, 1))


def feathers(t, r):  # rows of feathers: barbs either side of a quill
    w, h = r.choice([(0.03, 0.09), (0.045, 0.13)])
    i = np.floor(C.U / w)
    y = C.V / h + 0.5 * (i % 2)
    x, f = C.U / w - i - 0.5, y - np.floor(y)
    e = 0.46 * np.sqrt(np.clip(f * (1 - f) * 4, 0, 1)) - np.abs(x)
    return step(e, 0.04) * (0.45 + 0.55 * step(np.sin((f * 14 + np.abs(x) * 5) * 2 * np.pi), 0.5)) * (np.abs(x) > 0.03)


def azulejo(t, r):  # painted wall tiles: quarter circles and a flower
    s = r.choice([0.06, 0.08])
    i, j, x, y = cells(s)
    c = np.hypot(0.5 - np.abs(x), 0.5 - np.abs(y))
    d, a = np.hypot(x, y), np.arctan2(y, x)
    m = np.maximum(band(c - 0.40, 0.03), band(c - 0.28, 0.018))
    m = np.maximum(m, step(0.12 + 0.12 * np.abs(np.cos(2 * a)) - d, 0.03) * (d > 0.05))
    return np.maximum(m, 0.7 * step(0.13 - c, 0.03))


def keffiyeh(t, r):  # net above, bars and waves between
    m = np.zeros_like(C.U)
    a, b, s = rot(45)[0], rot(-45)[0], 0.016
    net = np.maximum(band((a % s) - s / 2, 0.0022), band((b % s) - s / 2, 0.0022))
    p = 0.18
    y = C.V % p
    m = np.where(y < 0.115, net, 0)
    m = np.where((y > 0.125) & (y < 0.133), 1, m)
    return np.where(y > 0.138, band((y - 0.158) - 0.010 * np.sin(C.U * 2 * np.pi / 0.036), 0.0035), m)


def greek(t, r):  # rows of meander
    n, s = 8, r.choice([0.0045, 0.006])
    g = np.array(
        [
            [1, 1, 1, 1, 1, 1, 1, 1],
            [0, 0, 0, 0, 0, 0, 0, 1],
            [1, 1, 1, 1, 1, 1, 0, 1],
            [1, 0, 0, 0, 0, 1, 0, 1],
            [1, 0, 1, 1, 0, 1, 0, 1],
            [1, 0, 1, 0, 0, 1, 0, 1],
            [1, 0, 1, 1, 1, 1, 0, 1],
            [1, 0, 0, 0, 0, 0, 0, 1],
        ]
    )
    i, j = np.floor(C.U / s).astype(int), np.floor(C.V / s).astype(int)
    k = j % 14
    return np.where(k < 8, g[np.clip(k, 0, 7), i % n], (k == 10) * 1.0).astype(np.float32)


def bogolan(t, r):  # mud cloth of West Africa: bands of zigzag, bars, dots and crosses
    h = 0.042
    j = np.floor(C.V / h)
    y = C.V / h - j
    k = np.floor(hash2(j, 7, r.integers(99)) * 5)
    x = C.U / h
    z = band(y - 0.25 - 0.5 * tri(x), 0.09)
    bars = band((x * 2.5) % 1 - 0.5, 0.2) * (y > 0.2) * (y < 0.8)
    dot = step(0.2 - np.hypot((x * 1.6) % 1 - 0.5, (y - 0.5) * 1.6), 0.05)
    ex = band(np.abs((x * 1.3) % 1 - 0.5) - np.abs(y - 0.5), 0.09) * (np.abs(y - 0.5) < 0.32)
    loz = step(0.36 - np.abs(x % 1 - 0.5) - np.abs(y - 0.5), 0.05) * (np.abs(x % 1 - 0.5) + np.abs(y - 0.5) > 0.16)
    return np.maximum(np.choose(k.astype(int), [z, bars, dot, ex, loz]), band(np.abs(y - 0.5) - 0.5, 0.05))


def kente(t, r):  # woven blocks: bars across, bars along
    s = r.choice([0.04, 0.055])
    i, j, x, y = cells(s)
    q = (i + j) % 2
    a = np.where(q, step(np.sin(y * 5 * 2 * np.pi), 0.4), step(np.sin(x * 5 * 2 * np.pi), 0.4))
    c = step(0.3 - np.abs(x) - np.abs(y), 0.05)
    return np.where((i + 2 * j) % 5 == 0, c, a * 0.85)


def wax(t, r):  # wax print: rings with dots round them
    s = r.choice([0.08, 0.11])
    i, j, x, y = cells(s, brick=True)
    d, a = np.hypot(x, y), np.arctan2(y, x)
    m = np.maximum(step(0.10 - d, 0.02), band(d - 0.18, 0.03))
    m = np.maximum(m, band(d - 0.30, 0.045) * (np.sin(a * 14) > -0.2))
    return np.maximum(m, band(d - 0.43, 0.016))


def nordic(t, r):  # knitted snowflakes between small triangles
    s = 0.0062
    i, j = np.floor(C.U / s).astype(int), np.floor(C.V / s).astype(int)
    a, b = np.abs(i % 14 - 7), np.abs(j % 20 - 7)
    flake = (np.maximum(a, b) <= 5) & ((a == b) | (a == 0) | (b == 0) | ((a + b == 5) & (a > 0) & (b > 0)))
    row = (j % 20 >= 15) & (np.abs(i % 6 - 3) <= (j % 20 - 15))
    return ((flake & (j % 20 < 14)) | row).astype(np.float32)


def tartan(t, r):  # uneven checks with thin lines
    s = r.choice([0.09, 0.12])
    x, y = (C.U / s) % 1, (C.V / s) % 1

    def f(q):
        return (
            0.5 * (np.abs(q - 0.3) < 0.17)
            + 0.3 * (np.abs(q - 0.3) < 0.03)
            + 0.4 * (np.abs(q - 0.72) < 0.025)
            + 0.4 * (np.abs(q - 0.8) < 0.012)
        )

    return np.clip(0.62 * f(x) + 0.62 * f(y), 0, 1)


def clouds(t, r):  # tie dye: soft blots
    s = int(r.integers(999))
    n = noise(C.U, C.V, r.choice([0.09, 0.13]), s, 5)
    return np.clip(0.5 + 1.9 * n, 0, 1)


def spiral(t, r):  # tie dye turned round one point
    cu, cv = r.choice([0.0, 0.1, -0.1]), r.choice([1.1, 1.25])
    d, a = np.hypot(C.U - cu, C.V - cv), np.arctan2(C.V - cv, C.U - cu)
    return np.clip(0.5 + 0.8 * np.sin(a * 5 + d * 26 + 1.4 * noise(C.U, C.V, 0.05, int(r.integers(999)), 3)), 0, 1)


def rope(t, r):  # cable knit
    w, p = r.choice([0.028, 0.04]), r.choice([0.05, 0.07])
    x = (C.U % (w * 2)) - w
    a = 0.34 * w * np.sin(C.V * 2 * np.pi / p)
    m = np.maximum(band(x - a, w * 0.16), band(x + a, w * 0.16))
    return np.maximum(m, 0.6 * band(np.abs(x) - w * 0.9, w * 0.05))


def quilt(t, r):  # padded lozenges: light inside each
    s = r.choice([0.045, 0.065])
    a, b = rot(45)
    x, y = tri(a / s), tri(b / s)
    return np.clip(1.15 - 1.6 * np.sqrt(np.clip(x * y, 0, 1)), 0, 1)


def confetti(t, r):  # short strokes thrown about
    s = r.choice([0.022, 0.032])
    i, j, x, y = cells(s, brick=True)
    a = hash2(i, j, r.integers(99)) * np.pi
    p, q = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    return (np.abs(p) < 0.33) * band(q, 0.07) * np.where(hash2(j, i) > 0.4, 1, 0.5)


def hoops_shaded(t, r):  # stacked bands, each fading upwards
    g = r.choice([0.045, 0.07, 0.10])
    return np.clip((C.V % g) / g, 0, 1)


def stripes_shaded(t, r):  # stripes, each fading sideways
    w = r.choice([0.035, 0.055, 0.08])
    return np.clip((C.U % w) / w, 0, 1)


# third and fourth round: measured on the textures of the real shirts that had nothing like them here (and drawn.py)


def dotwave(t, r):  # dots in rows that run in waves, growing and dying out from row to row
    g, long = r.choice([9.5, 12]) * MM, r.choice([400, 480]) * MM
    v = C.V + 38 * MM * np.sin(2 * np.pi * C.U / long)
    j = np.floor(v / g)
    f = 0.5 + 0.5 * np.sin(2 * np.pi * (j * g) / (r.choice([190, 230]) * MM) + r.uniform(0, 6))
    x, y = (C.U / g + 0.5 * (j % 2)) % 1 - 0.5, v / g - j - 0.5
    return step(0.45 * f - 0.04 - np.hypot(x, y), 0.12)


def aztec(t, r):  # columns of lozenges, one in the other, between slanting bars
    w, h = 74 * MM, 47 * MM
    i, j = np.floor(C.U / w), np.floor(C.V / h)
    x, y = C.U / w - i - 0.5, C.V / h - j - 0.5
    d = np.abs(x) + np.abs(y)
    rhomb = np.maximum(d < 0.14, band(d - 0.27, 0.055)) + 1.0 * band(d - 0.45, 0.04)
    e = np.abs(x) * 0.55 + np.abs(y + 0.55 * x)  # a bar leaning to one side, cut by a line
    bars = (e < 0.40) * (np.abs(y + 0.55 * x - 0.03) > 0.045)
    return np.clip(np.where((i + j) % 2, bars, rhomb) + band(np.abs(x) - 0.5, 0.014), 0, 1)


def ogives(t, r):  # pointed scales one over the other: roofs in the middle, thin upright lines in the dark sides
    w = r.choice([62, 74]) * MM
    h, m = 0.66 * w, np.zeros_like(C.U)
    j0 = np.floor(C.V / h)
    for k in (3, 2, 1, 0):  # the lower rows lie over the upper ones
        j = j0 + k
        cu = (np.floor(C.U / w - 0.5 * (j % 2)) + 0.5 + 0.5 * (j % 2)) * w
        x = np.abs(C.U - cu) / w
        d = (j * h - C.V) / w - 0.60 * x
        roof = band((d * 13) % 1 - 0.45, 0.33)
        dark = 0.7 * band((x * 24) % 1 - 0.5, 0.17)
        m = np.where(d > 0, np.where(x < 0.47 - 0.62 * d, roof, dark), m)
    return m


def tread(t, r):  # rows of slanting blocks, some rows heavier than others
    h, w = r.choice([18, 22]) * MM, r.choice([11, 14]) * MM
    j = np.floor(C.V / h)
    y = C.V / h - j - 0.5
    x = (C.U / w + 0.55 * y + 0.37 * j) % 1 - 0.5
    thin = 0.10 + 0.16 * (0.5 + 0.5 * np.sin(j * 1.1))
    return np.maximum(step(np.abs(y) - 0.5 + thin, 0.06), step(np.abs(x) - 0.34, 0.08))


def halftone_cloud(t, r):  # dots that swell until they join in long dark patches
    s = r.choice([10, 13]) * MM
    i, j, x, y = cells(s)
    k = int(r.integers(999))
    n = noise((i + 0.5) * s * 0.4, (j + 0.5) * s, 27 * MM, k, 3)
    return step(np.clip(0.33 + 0.95 * n, 0, 0.75) - np.hypot(x, y), 0.12)


def comets(t, r):  # long thin rays, parallel, each sharpened to a point
    a, b = rot(r.choice([43, 50, 130, 137]))
    g, long = r.choice([48, 62]) * MM, 430 * MM
    i = np.floor(b / g)
    f = (a / long + 0.37 * i + 0.3 * hash2(i, i, r.integers(99))) % 1
    return band(((b / g) % 1 - 0.5) * g, 4.2 * MM * np.clip(1 - f / np.where(i % 3, 0.95, 0.5), 0, 1) ** 0.7)


def knit(t, r):  # a thick jumper: plaits of leaning stitches, with ribs in the middle panel
    w, g = r.choice([33, 40]) * MM, r.choice([14, 17]) * MM
    x = tri(C.U / w)
    y = (C.V / g + 1.1 * x) % 1 - 0.5
    stitch = step(0.30 - np.abs(y) - 0.24 * np.abs(2 * x - 1) ** 2, 0.10)
    rib = band((C.U / (6 * MM)) % 1 - 0.5, 0.30)
    panel = step(0.115 + 0.12 * (C.V - 1.2) - np.abs(C.U), 0.01)
    return stitch * (1 - 0.55 * panel * (1 - rib)) * (0.8 + 0.2 * panel)


def basket(t, r):  # canes plaited aslant: each short bar goes under the next one
    a, b = rot(r.choice([28, 40]))
    s = r.choice([13, 17]) * MM
    i, j, x, y = cells(s, a, b)
    k = (i - j) % 6
    flat = k < 3
    n = np.where(flat, k, 5 - k)  # the place along the bar
    p, q = np.where(flat, x, y), np.where(flat, y, x)
    ends = np.maximum(band(p + 0.5, 0.19) * (n == 0), band(p - 0.5, 0.19) * (n == 2))
    return np.maximum(np.maximum(band(np.abs(q) - 0.5, 0.19), ends), 0.5 * band(q, 0.09))


def ribbons(t, r):  # two ribbons of fine lines twisted together, in rows; one is dark
    a, b = rot(r.choice([-27, 27]))
    long, g = r.choice([250, 300]) * MM, r.choice([165, 200]) * MM
    j = np.floor(b / g)
    y, w = (b / g - j - 0.5) * g, 2 * np.pi * (a / long + 0.5 * (j % 2))
    m = np.zeros_like(C.U)
    for side, dark in ((-1, 0), (1, 1)):
        d = y - side * 34 * MM * np.sin(w)
        half = (20 + 8 * np.abs(np.cos(w / 2))) * MM
        lines = band((d / (6.5 * MM)) % 1 - 0.5, 0.40 if dark else 0.13)
        shine = 0.55 + 0.45 * np.cos(w) if dark else 0.55
        m = np.where(np.abs(d) < half, np.maximum(lines * shine, m * (1 - dark)), m)
    return m


def zigwave(t, r):  # zigzag bands that run aslant and are squeezed into a sheaf of thin lines along a diagonal
    side, g = r.choice([-1, 1]), r.choice([31, 36]) * MM
    u, v = C.U * side, C.V - 1.33
    s = (u - v * 0.78) / 1.27 + 0.02 * np.sin(v * 9)  # how far from the diagonal
    tooth = 26 * MM * (tri((u + 0.25 * v) / (30 * MM)) - 0.5) * np.clip(np.abs(s) / 0.06, 0.1, 1)
    w = (v + 0.32 * u + tooth) / g - 2.6 * np.tanh(s / 0.06)
    return band(w % 1 - 0.5, 0.26)


def panes(t, r):  # rounded tiles: large ones in the middle columns, small ones beside them
    big, low = r.choice([84, 96]) * MM, r.choice([72, 84]) * MM
    x = np.abs(C.U) % (2.5 * big)
    wide = x < 2 * big
    side = np.where(wide, big, big / 2)
    x = np.where(wide, x % big, x - 2 * big)
    k = (C.V / low) % 1.5
    tall = k < 1
    high = np.where(tall, low, low / 2)
    y = np.where(tall, k, k - 1) * low
    c = 20 * MM * np.where(wide & tall, 1, 0.7)
    a = np.maximum(np.abs(x - side / 2) - side / 2 + c + 4 * MM, 0)
    b = np.maximum(np.abs(y - high / 2) - high / 2 + c + 4 * MM, 0)
    net = step(np.hypot(a, b) - c, 1.5 * MM)
    _, _, p, q = cells(7 * MM, brick=True)
    return np.maximum(net, 0.35 * step(0.3 - np.hypot(p, q), 0.1))


def grain(t, r):  # level lines, one light and one less, that climb together over a hill on one side
    g, side = r.choice([19, 23]) * MM, r.choice([-1, 1])
    u = C.U * side - 0.075 - 0.035 * np.sin((C.V - 1.15) * 11)
    hill = 62 * MM * np.exp(-((u / 0.05) ** 2)) - 20 * MM * np.exp(-(((u - 0.1) / 0.05) ** 2))
    w = (C.V - hill) / g
    return band(w % 1 - 0.5, 0.17) * np.where(np.floor(w) % 2, 1.0, 0.62)


def weft(t, r):  # horizontal lines that thicken step by step, each column half a step from the next
    w, high, g = r.choice([47, 60]) * MM, r.choice([130, 160]) * MM, r.choice([10, 12]) * MM
    i, j = np.floor(C.U / w), np.floor(C.V / g)
    f = (j * g / high + 0.5 * (i % 2)) % 1
    return band((C.V / g) % 1 - 0.5, 0.06 + 0.42 * f)


def shift_lines(t, r):  # fine lines that swell from one side to the edge of a great zigzag, where they stop
    g, s = r.choice([8, 10]) * MM, int(r.integers(99))
    j = np.floor(C.V / g)
    edge = tri(j * g / (290 * MM)) * 300 * MM + 26 * MM * hash2(j, j, s)
    f = ((C.U + edge) / (330 * MM)) % 1
    return band((C.V / g) % 1 - 0.5, 0.04 + 0.42 * f**1.6)


def arcs(t, r):  # fine arcs above and below, others on the sides; none where they would meet, along a cross
    g = r.choice([10.5, 13]) * MM
    u, v = np.abs(C.U), np.abs(C.V - 1.29)
    f = np.arctan2(u, v)
    ring = np.where(f < 0.72, np.hypot(u, v - 0.02), np.hypot(u + 0.16, v))
    thick = 0.36 * np.clip((np.hypot(u, v) - 0.03) / 0.12, 0, 1) * np.clip(np.abs(f - 0.72) * 2.4, 0, 1)
    return band((ring / g) % 1 - 0.5, thick) * (thick > 0.03)


def fangs(t, r):  # slanting bands of light, a saw's teeth in their shadow, grass between them
    a, b = rot(r.choice([-52, 52]))
    g, p = r.choice([118, 140]) * MM, r.choice([95, 115]) * MM
    j = np.floor(b / g)
    y, x = b / g - j - 0.34, (a / p + 0.4 * j) % 1
    grass = 0.35 + 0.35 * step(noise(C.U, C.V, 7 * MM, int(r.integers(999)), 2) - 0.02, 0.2)
    return np.where(y < 0, 1.0, np.where(y < 0.52 * (1 - x), 0.0, grass))


def halftone_fade(t, r):  # small slanting dots, dense in soft patches, gone in others
    s = r.choice([15, 18]) * MM
    i, j, x, y = cells(s, brick=True)
    n = noise((i - 0.5 * (j % 2)) * s, j * s, 0.17, int(r.integers(999)), 1)
    return step(np.clip(0.21 + 0.24 * n, 0, 0.34) - np.maximum(np.abs(x + 0.25 * y), np.abs(y)) * 0.9, 0.08)


def squiggles(t, r):  # tall flames of liquid ink, some of them filled with a small fur
    a, b = rot(r.choice([58, 122]))
    s = int(r.integers(999))
    w = noise(C.U, C.V, 0.07, s, 2)
    n = noise(a * 0.32 + 0.02 * w, b + 0.009 * w, 16 * MM, s + 1, 1)
    fur = step(noise(a * 0.6, b, 7 * MM, s + 2, 1), 0.2)
    return step(n - 0.02, 0.05) * np.where(noise(C.U, C.V, 0.09, s + 3, 1) > 0.12, fur, 1)


def scratches(t, r):  # melange yarn: short level threads of every shade
    s = int(r.integers(999))
    n = noise(C.U * 0.06, C.V, 2.6 * MM, s, 1) + 0.4 * noise(C.U * 0.03, C.V, 6 * MM, s + 1, 1)
    return np.clip(0.4 + 1.6 * n, 0, 1)


def cutouts(t, r):  # broad slanting brush strokes in three tones, torn at their ends
    a, b = rot(r.choice([24, 36, -24, -36]))
    s = int(r.integers(999))
    w = noise(a * 0.5, b, 0.075, s, 2)
    p, q = a * 0.24 + 0.012 * w, b + 0.022 * w
    light = step(noise(p, q, 21 * MM, s + 1, 3) - 0.16, 0.04)
    dark = step(noise(p, q, 15 * MM, s + 2, 3) - 0.14, 0.04)
    return np.where(light > 0.5, 1.0, 0.45 * (1 - dark))


def damask(t, r):  # lilies and thistles in turn, in a net of dashed lozenges
    w, h = 132 * MM * r.choice([1, 1.2]), 104 * MM * r.choice([1, 1.2])
    i, j, x, y = cells(1.0, C.U / w, C.V / h, brick=True)
    net = band(np.abs(x) + 0.5 * np.abs(y) - 0.5, 0.017) * ((C.V / (7 * MM)) % 1 < 0.6)
    u, v = np.abs(x) * w / h, y
    mid = step(1 - np.hypot(u / 0.085, (v - 0.12) / 0.25), 0.1)  # the lily: a blade, two curls, a belt, a foot
    ring = np.hypot(u - 0.17, v - 0.10)
    curl = band(ring - 0.105, 0.042) * ((v > 0.02) | (u < 0.17))
    foot = step(1 - np.hypot(u / 0.06, (v + 0.24) / 0.13), 0.1)
    foot = np.maximum(foot, band(np.hypot(u - 0.13, v + 0.17) - 0.07, 0.03) * (v < -0.13))
    lily = np.maximum(np.maximum(mid, curl), np.maximum(foot, band(v + 0.09, 0.028) * (u < 0.17)))
    head = np.hypot(u / 0.19, (v - 0.06) / 0.17)
    seeds = band((v * 14 + u * 14) % 1 - 0.5, 0.3) * band((v * 14 - u * 14) % 1 - 0.5, 0.3)
    crown = (v > 0.18) * (v < 0.36 - 0.05 * tri(u * 16)) * (u < 0.6 * v + 0.02)
    leaf = step(1 - np.hypot((u - 0.13 - 0.2 * (v + 0.2)) / 0.10, (v + 0.23) / 0.09), 0.1)
    thistle = np.maximum(
        np.maximum((head < 1) * (0.5 + 0.5 * seeds), crown), np.maximum(leaf, (u < 0.02) * (v < 0) * (v > -0.38))
    )
    return np.maximum(0.7 * net, np.where(j % 2, lily, thistle))


# half of a front: centre, half sizes (texels from the middle and from the neck), lean
PATCHES = (
    (145, 112, 45, 72, -0.5),
    (150, 275, 78, 45, -0.75),
    (62, 388, 19, 30, 0.2),
    (152, 425, 45, 33, 0.35),
    (75, 432, 18, 28, -0.2),
    (145, 530, 62, 40, -0.3),
    (0, 90, 20, 62, 0.0),
)


def kaleido(t, r):  # dark patches, the left the mirror of the right, whose edges break up into rows of dashes
    size = r.uniform(0.95, 1.2)
    u = np.abs((C.U / size + 0.21) % 0.42 - 0.21) / MM
    v = ((1.50 - C.V) / size / MM + r.uniform(-60, 60)) % 560
    n = noise(u * MM, v * MM, 0.03, int(r.integers(999)), 2)
    d = np.full_like(C.U, -9.0)
    for x, y, a, b, turn in PATCHES:
        for lap in (-560, 0, 560):
            p, q = u - x, v - y - lap
            c, s = np.cos(turn), np.sin(turn)
            p, q = np.abs(p * c + q * s) / a, np.abs(q * c - p * s) / b
            d = np.maximum(d, 1 - np.maximum(np.maximum(p, q), 0.68 * (p + q)))
    d = d + 0.75 * n
    row = v + 26 * np.cos(u / 95) + 10 * np.sin(v / 60)
    dash = band((row / 9) % 1 - 0.5, 0.27) * band((u / 13 + 0.5 * (np.floor(row / 9) % 2)) % 1 - 0.5, 0.33)
    return np.maximum(step(d - 0.06 + 0.07 * np.sin(row * 0.7), 0.04), dash * step(d + 0.5, 0.05) * 0.8)


def twill(t, r):  # slanting stripes cut in lengths, a step wider or narrower at each cut
    a, b = rot(r.choice([45, -45]))
    g, long, s = r.choice([26, 34]) * MM, 95 * MM, r.integers(99)
    j = np.floor(b / g)
    k = np.floor(a / long + hash2(j, j, s))
    y = b / g - j - 0.5
    return band(y + 0.12 * (hash2(k, j, s + 1) - 0.5), 0.16 + 0.24 * hash2(j, k, s + 2))


def shells(t, r):  # a net of hexagons, small on the chest, long and thick towards the hem
    y = np.maximum((1.50 - C.V) / MM, -40) * r.choice([1, 1.15])
    x = C.U / MM / (56 + 0.10 * y)
    y = np.log1p(0.0062 * y) / 0.0062 / 72
    d, e = np.full_like(C.U, 9.0), np.full_like(C.U, 9.0)
    i0, j0 = np.floor(x), np.floor(y)
    for i in (i0 - 1, i0, i0 + 1, i0 + 2):  # the two nearest centres of the net
        for j in (j0 - 1, j0, j0 + 1, j0 + 2):
            near = np.hypot((x - i) * 0.87, y - j - 0.5 * (i % 2) + 0.25)
            e, d = np.minimum(e, np.maximum(d, near)), np.minimum(d, near)
    edge, wide = e - d, 0.10 + 0.13 * np.clip((1.42 - C.V) / 0.3, 0, 1)
    return np.maximum(step(wide - edge, 0.025), 0.6 * band(edge - wide - 0.07, 0.014))


def bends(t, r):  # broad bands that sway like a flag, all together
    side, long = r.choice([-1, 1]), r.choice([0.46, 0.55])
    g = r.choice([72, 86]) * MM
    x = C.U * side + 0.052 * np.sin(2 * np.pi * (C.V - 1.20) / long) - 0.12 * (C.V - 1.25)
    return band((x / g) % 1 - 0.5, 0.20)


def hatched_cubes(t, r):  # cubes in rows, each face hatched along one of its edges
    w = r.choice([76, 92]) * MM
    d, e = np.full_like(C.U, 9.0), np.full_like(C.U, 9.0)
    for off in (0, 0.5):  # the nearest centre of a net of hexagons
        x = C.U / w - np.round(C.U / w - off) - off
        y = C.V / w - (np.round(C.V / w / 1.732 - off) + off) * 1.732
        near = np.hypot(x, y) < np.hypot(d, e)
        d, e = np.where(near, x, d), np.where(near, y, e)
    turn = np.arctan2(d, e) / (2 * np.pi) * 3 % 3
    a = np.floor(turn) * 2 * np.pi / 3
    line = band(((d * np.cos(a) - e * np.sin(a)) * 11.5) % 1 - 0.5, 0.25)
    side = np.maximum(np.abs(d), np.abs(d) * 0.5 + np.abs(e) * 0.866)
    seam = np.abs(turn - np.round(turn)) * np.hypot(d, e) * 2.1
    return line * step(np.minimum(0.475 - side, seam - 0.025), 0.02)


def wave_dots(t, r):  # wavy hoops, each second one full of small dots and darker towards the hem
    long, g = r.choice([128, 150]) * MM, r.choice([76, 90]) * MM
    v = C.V + 6 * MM * np.sin(2 * np.pi * C.U / long) + 3 * MM * np.sin(4 * np.pi * C.U / long + 1)
    f = (v / g) % 1
    _, _, x, y = cells(13 * MM, brick=True)
    dots = step(0.17 - np.hypot(x, y), 0.08)
    return step(0.25 - np.abs(f - 0.5), 0.02) * (1 - 0.75 * dots) * np.clip(1.25 - (C.V - 1.0) * 1.7, 0.35, 1)


def star_rings(t, r):  # rings around a sheriff's star, that keep its shape a long way out
    u, v, size = C.U - 0.103, C.V - 1.405, 0.062
    d = np.full_like(C.U, 9.0)
    for i in range(5):
        a, b, c = (np.pi / 2 + (i + k) * 2 * np.pi / 5 for k in (0, 0.5, 1))
        p, q, z = ((k * np.cos(x), k * np.sin(x)) for k, x in ((size, a), (size * 0.45, b), (size, c)))
        d = np.minimum(d, np.hypot(u - p[0], v - p[1]) - 0.008)
        for m, n in ((p, q), (q, z)):
            w = (n[0] - m[0], n[1] - m[1])
            f = np.clip(((u - m[0]) * w[0] + (v - m[1]) * w[1]) / (w[0] ** 2 + w[1] ** 2), 0, 1)
            d = np.minimum(d, np.hypot(u - m[0] - f * w[0], v - m[1] - f * w[1]))
    return band((d / (r.choice([25, 32]) * MM)) % 1 - 0.62, 0.23) * (np.hypot(u, v) > size * 0.6)


def zigzag_thin(t, r):  # one thin line that goes up and down like mountains, again and again
    p, g = r.choice([148, 120]) * MM, r.choice([78, 60]) * MM
    y = C.V - 0.95 * p / 2 * tri(C.U / p + 0.5)
    return band((y / g) % 1 - 0.5, 0.055)


def rosettes(t, r):  # tall lozenges in two shades, an embroidered rose on every light one
    w, h = r.choice([80, 96]) * MM, r.choice([158, 180]) * MM
    a, b = C.U / w + C.V / h, C.U / w - C.V / h
    i, j = np.floor(a), np.floor(b)
    x, y = (a - i + b - j - 1) / 2 * w, (a - i - b + j) / 2 * h
    d, e = np.hypot(x, y) / (0.31 * w), np.arctan2(x, y)
    edge = 0.86 + 0.14 * np.abs(np.cos(2.5 * e))
    rose = band(d - edge, 0.055) + band(d - 0.62 * edge, 0.05) + step(0.24 - d, 0.05)
    rose = rose + band((e / (2 * np.pi) * 5 + 0.5) % 1 - 0.5, 0.05) * (d > 0.3) * (d < edge)
    light = (i + j) % 2
    return np.where(light, 0.42 * np.clip(rose, 0, 1), 1.0)


def trellis(t, r):  # a garden's lattice: broad laths on the slant, dark lozenges between them
    g, half = r.choice([51, 62]) * MM, r.choice([0.36, 0.31])
    a, b = rot(48)
    a = C.U * np.sin(np.deg2rad(48)) - C.V * np.cos(np.deg2rad(48))
    b = C.U * np.sin(np.deg2rad(48)) + C.V * np.cos(np.deg2rad(48))
    return band((a / g) % 1 - 0.5, half) * band((b / g) % 1 - 0.5, half)


def star_tiles(t, r):  # a net of hexagons with an embroidered star in each, here and there a round one
    w, s = r.choice([48, 58]) * MM, int(r.integers(99))
    d, e, i, j = np.full_like(C.U, 9.0), np.full_like(C.U, 9.0), 0, 0
    for off in (0, 0.5):
        n, m = np.round(C.U / w - off), np.round(C.V / w / 1.732 - off)
        x, y = C.U / w - n - off, C.V / w - (m + off) * 1.732
        near = np.hypot(x, y) < np.hypot(d, e)
        d, e, i, j = (np.where(near, p, q) for p, q in ((x, d), (y, e), (n + 9 * off, i), (m, j)))
    q, a = np.hypot(d, e), np.arctan2(d, e)
    side = np.maximum(np.abs(d), np.abs(d) * 0.5 + np.abs(e) * 0.866)
    star = step(0.40 * (0.42 + 0.58 * np.abs(np.cos(4 * a)) ** 1.5) - q, 0.04) * (q > 0.10)
    star = np.maximum(star * (1 - 0.8 * band(np.abs(np.sin(4 * a)), 0.12) * (q > 0.16)), step(0.05 - q, 0.03))
    disc = step(0.45 - q, 0.03) * (0.45 + 0.4 * band((q * 13) % 1 - 0.5, 0.25))
    return np.maximum(np.where(hash2(i, j, s) < 0.14, disc, star), 0.4 * band(side - 0.5, 0.018))


def ikat(t, r):  # woven lozenges between arrows and slanting bars, their colour melting sideways
    w, h = r.choice([142, 165]) * MM, r.choice([100, 118]) * MM
    x, y = np.abs(C.U / w - np.round(C.U / w)) * w / h, (C.V / h) % 1 - 0.5
    d = np.abs(x) * 0.95 + np.abs(y + 0.02)
    lozenge = step(0.40 - d, 0.02)
    k = y + 0.5 - 0.75 * np.abs(x)
    bars = band(((k + 0.5) % 1) - 0.62, 0.055) + band(((k + 0.5) % 1) - 0.80, 0.05)
    melt = 0.55 + 0.45 * np.cos(C.U / (0.21 * w) * np.pi)
    return np.clip(lozenge + bars * (d > 0.47), 0, 1) * np.clip(melt, 0.2, 1)


def ridgelines(t, r):  # mountains: rows of small hatched peaks, then great arrows of thin lines
    h, w = r.choice([245, 280]) * MM, r.choice([64, 78]) * MM
    y = (C.V + 0.02) / h % 1 * h
    row = np.floor(y / (17 * MM))
    x = np.abs((C.U / w + 0.31 * row) % 1 - 0.5)
    peak = step(1 - y / (17 * MM) % 1 - 2.1 * x, 0.06)
    hatch = np.where(row % 2, 0.45, 0.3 + 0.7 * band(((C.U + C.V) / (4.2 * MM)) % 1 - 0.5, 0.27))
    q = y - 0.155 * h / 0.245 + 0.085 * (np.abs(tri(C.U / 0.28 + 0.5)) - 0.5)
    arrows = band((q / (15 * MM)) % 1 - 0.5, 0.27) * (np.abs(q - 40 * MM) < 38 * MM) * 0.6
    return np.maximum(peak * hatch * (row < 8) * (q < 0), arrows)


def dash_arrows(t, r):  # great arrows made of upright dashes, denser at their edges
    g, h = r.choice([11, 14]) * MM, r.choice([210, 240]) * MM
    i = np.floor(C.U / g)
    q = ((C.V + 1.05 * np.abs((i + 0.5) * g)) / h + 0.03 * hash2(i, i, 5)) % 1
    dash = band(((C.V + 1.4 * np.abs(i * g)) / (27 * MM)) % 1 - 0.5, 0.33) * band((C.U / g) % 1 - 0.5, 0.30)
    return dash * np.where(q < 0.42, 0.5 + 0.5 * np.abs(q - 0.21) / 0.21, 0)


PRINTS = {
    f.__name__: f
    for f in (
        facets,
        slashes,
        foliage,
        roads,
        cracked,
        chevrons,
        bolts,
        hexagons,
        maze,
        woven,
        streaks,
        scales,
        tiles,
        halftone,
        waves,
        contours,
        smoke,
        flow,
        houndstooth,
        splash,
        shadow_stripes,
        shadow_duo,
        shadow_hoops,
        diagonals,
        plaid,
        chequer,
        rays,
        rings,
        city,
        initials,
        big_crest,
        leopard,
        zebra,
        camo,
        camo_pixel,
        herringbone,
        zigzag,
        diamonds,
        lattice,
        cubes,
        seigaiha,
        bricks,
        crosses,
        stars,
        dots,
        dots_fade,
        barcode,
        rain,
        glitch,
        pixels,
        marble,
        crumple,
        shards,
        web,
        circuit,
        ripple,
        ripple_h,
        pulse,
        petals,
        leaves,
        palms,
        feathers,
        azulejo,
        keffiyeh,
        greek,
        bogolan,
        kente,
        wax,
        nordic,
        tartan,
        clouds,
        spiral,
        swirl,
        rope,
        arrows,
        triangles,
        quilt,
        hatch,
        confetti,
        hoops_shaded,
        stripes_shaded,
        ridges,
        skyline,
        lasers,
        strokes,
        veins,
        dotwave,
        linocut,
        roses,
        splinters,
        flashes,
        aztec,
        ogives,
        tread,
        halftone_cloud,
        vines,
        comets,
        knit,
        basket,
        ribbons,
        zigwave,
        panes,
        grain,
        weft,
        shift_lines,
        arcs,
        fangs,
        halftone_fade,
        squiggles,
        scratches,
        cutouts,
        damask,
        kaleido,
        twill,
        shells,
        bends,
        hatched_cubes,
        wave_dots,
        star_rings,
        zigzag_thin,
        star_field,
        rosettes,
        trellis,
        sticks,
        star_tiles,
        ikat,
        ridgelines,
        cut_paper,
        dash_arrows,
        burst,
        shard_panels,
        terraces,
        interference,
        moire,
        dotted_rays,
        folds,
        mesh,
        zigbands,
        angular,
        bent_lines,
        needles,
        drybrush,
        string_net,
        blossoms,
        scratch_stripes,
        sprinkle,
        thorns,
        tesserae,
        long_dashes,
        steps,
        spearheads,
        links,
        scallops,
        net,
        wicker,
        hourglass,
        brushwork,
        labyrinth,
        honeycomb,
        isobars,
        slats,
        fans,
        zigwarp,
        sketch,
        shoals,
        scaffold,
        bubbles,
        pinhoops,
        beads,
        sparks,
        nested_cells,
        lozenge_fade,
        pixel_spine,
        totem,
    )
}
# as a tone on the cloth: how often (what real shirts show most), all of them with flat, readable shapes
TONAL = {
    "facets": 1,
    "slashes": 1.3,
    "foliage": 1,
    "roads": 0.8,
    "cracked": 0.6,
    "chevrons": 1,
    "bolts": 1,
    "hexagons": 0.7,
    "maze": 0.9,
    "woven": 0.7,
    "streaks": 1,
    "scales": 0.7,
    "tiles": 1.6,
    "halftone": 0.6,
    "waves": 0.7,
    "contours": 0.8,
    "smoke": 1,
    "flow": 1,
    "houndstooth": 0.5,
    "splash": 0.5,
    "shadow_stripes": 1.4,
    "shadow_duo": 1,
    "shadow_hoops": 0.7,
    "diagonals": 0.8,
    "plaid": 0.6,
    "chequer": 0.6,
    "rays": 0.6,
    "rings": 0.4,
    "city": 1.2,
    "initials": 0.5,
    "big_crest": 1,
}
# in the second colour: the ones that make a good bold graphic
BOLD = {
    "slashes": 1.4,
    "foliage": 0.8,
    "streaks": 1.2,
    "splash": 1.2,
    "flow": 1.2,
    "tiles": 1,
    "maze": 0.6,
    "bolts": 1,
    "halftone": 0.8,
    "waves": 0.7,
    "contours": 0.8,
    "facets": 0.8,
    "smoke": 0.8,
    "houndstooth": 0.5,
    "diagonals": 0.5,
    "rays": 0.5,
}
# second round
TONAL |= {
    "leopard": 0.4,
    "zebra": 0.5,
    "camo": 0.8,
    "camo_pixel": 0.5,
    "herringbone": 0.7,
    "zigzag": 0.7,
    "diamonds": 1,
    "lattice": 0.8,
    "cubes": 0.7,
    "seigaiha": 0.5,
    "bricks": 0.3,
    "crosses": 0.4,
    "stars": 0.3,
    "dots": 0.5,
    "dots_fade": 0.7,
    "barcode": 0.9,
    "rain": 0.8,
    "glitch": 0.8,
    "pixels": 0.7,
    "marble": 0.8,
    "crumple": 0.8,
    "shards": 1,
    "web": 0.6,
    "circuit": 0.4,
    "ripple": 0.8,
    "ripple_h": 0.9,
    "pulse": 0.6,
    "petals": 0.5,
    "leaves": 0.7,
    "palms": 0.6,
    "feathers": 0.5,
    "azulejo": 0.7,
    "keffiyeh": 0.2,
    "greek": 0.4,
    "bogolan": 0.8,
    "kente": 0.6,
    "wax": 0.6,
    "nordic": 0.3,
    "tartan": 0.6,
    "clouds": 0.7,
    "spiral": 0.3,
    "swirl": 0.8,
    "rope": 0.4,
    "arrows": 0.6,
    "triangles": 0.6,
    "quilt": 0.6,
    "hatch": 0.6,
    "confetti": 0.6,
    "hoops_shaded": 0.8,
    "stripes_shaded": 1,
    "ridges": 0.6,
    "skyline": 0.5,
}
BOLD |= {
    "leopard": 0.3,
    "zebra": 0.5,
    "camo": 0.8,
    "camo_pixel": 0.4,
    "diamonds": 0.8,
    "lattice": 0.4,
    "cubes": 0.4,
    "barcode": 0.5,
    "rain": 0.7,
    "glitch": 0.8,
    "pixels": 0.6,
    "marble": 0.9,
    "shards": 1.1,
    "ripple": 0.5,
    "ripple_h": 0.7,
    "pulse": 0.5,
    "petals": 0.4,
    "leaves": 0.5,
    "palms": 0.6,
    "feathers": 0.3,
    "bogolan": 0.8,
    "kente": 0.6,
    "wax": 0.5,
    "azulejo": 0.4,
    "clouds": 0.7,
    "spiral": 0.4,
    "swirl": 0.9,
    "triangles": 0.5,
    "confetti": 0.5,
    "dots_fade": 0.8,
    "zigzag": 0.4,
}
# third round
TONAL |= {
    "lasers": 0.8,
    "strokes": 0.8,
    "veins": 0.7,
    "dotwave": 0.8,
    "linocut": 0.9,
    "roses": 0.5,
    "splinters": 0.8,
    "flashes": 0.5,
    "aztec": 0.6,
    "ogives": 0.6,
    "tread": 0.5,
    "halftone_cloud": 0.8,
    "vines": 0.5,
    "comets": 0.9,
    "knit": 0.4,
    "basket": 0.6,
    "ribbons": 0.8,
}
BOLD |= {
    "lasers": 0.7,
    "strokes": 0.7,
    "veins": 0.8,
    "dotwave": 0.7,
    "linocut": 0.5,
    "roses": 0.4,
    "splinters": 0.7,
    "flashes": 0.4,
    "aztec": 0.4,
    "ogives": 0.4,
    "halftone_cloud": 0.7,
    "comets": 0.8,
    "ribbons": 0.5,
}
# fourth round
TONAL |= {
    "zigwave": 1,
    "panes": 0.7,
    "grain": 0.8,
    "weft": 0.9,
    "shift_lines": 0.8,
    "arcs": 0.9,
    "fangs": 0.8,
    "halftone_fade": 0.9,
    "squiggles": 1,
    "scratches": 0.9,
    "cutouts": 1,
    "damask": 1,
    "kaleido": 0.6,
    "twill": 0.7,
    "shells": 0.7,
}
BOLD |= {
    "zigwave": 0.9,
    "grain": 0.4,
    "weft": 0.4,
    "shift_lines": 0.6,
    "arcs": 0.6,
    "fangs": 0.7,
    "halftone_fade": 0.8,
    "squiggles": 0.8,
    "scratches": 0.7,
    "cutouts": 0.9,
    "damask": 0.5,
    "kaleido": 0.4,
    "shells": 0.4,
}
# variants of the ones above, as different on real shirts as another print
TONAL |= {
    "bends": 0.8,
    "hatched_cubes": 0.8,
    "wave_dots": 0.7,
    "star_rings": 0.3,
    "zigzag_thin": 0.7,
    "star_field": 0.7,
    "rosettes": 0.7,
    "trellis": 0.7,
    "sticks": 0.6,
    "star_tiles": 0.6,
    "ikat": 0.6,
    "ridgelines": 0.6,
    "cut_paper": 0.8,
    "dash_arrows": 0.7,
}
BOLD |= {
    "bends": 0.7,
    "wave_dots": 0.6,
    "star_rings": 0.3,
    "trellis": 0.6,
    "sticks": 0.6,
    "star_tiles": 0.4,
    "ikat": 0.5,
    "cut_paper": 0.8,
    "rosettes": 0.4,
    "star_field": 0.5,
}
# traced on the shirts that stand for the largest groups of real ones without a print of theirs
TONAL |= {
    "burst": 0.7,
    "shard_panels": 0.7,
    "terraces": 0.7,
    "interference": 0.7,
    "moire": 0.7,
    "dotted_rays": 0.7,
    "folds": 0.7,
    "mesh": 0.7,
    "zigbands": 0.7,
    "angular": 0.7,
    "bent_lines": 0.7,
    "needles": 0.7,
    "drybrush": 0.7,
    "string_net": 0.7,
    "blossoms": 0.7,
    "scratch_stripes": 0.7,
    "sprinkle": 0.7,
    "thorns": 0.7,
    "tesserae": 0.7,
    "long_dashes": 0.7,
    "steps": 0.7,
    "spearheads": 0.7,
    "links": 0.7,
    "scallops": 0.7,
    "net": 0.7,
    "wicker": 0.7,
    "hourglass": 0.7,
    "brushwork": 0.7,
    "labyrinth": 1.2,
    "honeycomb": 0.7,
    "isobars": 0.7,
    "slats": 0.7,
    "fans": 0.7,
    "zigwarp": 1.3,
    "sketch": 1.1,
    "shoals": 1.1,
    "scaffold": 0.7,
    "bubbles": 0.7,
    "pinhoops": 0.7,
    "beads": 0.7,
    "sparks": 0.7,
    "nested_cells": 1.2,
    "lozenge_fade": 0.7,
    "pixel_spine": 0.7,
    "totem": 0.7,
}
BOLD |= {
    "burst": 0.6,
    "shard_panels": 0.6,
    "terraces": 0.6,
    "interference": 0.6,
    "dotted_rays": 0.6,
    "folds": 0.6,
    "zigbands": 0.6,
    "angular": 0.6,
    "bent_lines": 0.6,
    "needles": 0.6,
    "drybrush": 0.6,
    "string_net": 0.6,
    "blossoms": 0.6,
    "scratch_stripes": 0.6,
    "sprinkle": 0.6,
    "tesserae": 0.6,
    "long_dashes": 0.6,
    "steps": 0.6,
    "spearheads": 0.6,
    "links": 0.6,
    "scallops": 0.6,
    "net": 0.6,
    "wicker": 0.6,
    "hourglass": 0.6,
    "brushwork": 0.6,
    "labyrinth": 0.6,
    "honeycomb": 0.6,
    "isobars": 0.6,
    "slats": 0.6,
    "fans": 0.6,
    "zigwarp": 0.6,
    "sketch": 0.6,
    "shoals": 0.6,
    "scaffold": 0.6,
    "pinhoops": 0.6,
    "nested_cells": 0.6,
    "lozenge_fade": 0.6,
    "totem": 0.6,
}
# small or thin shapes: as a tone they need more strength, and no second hue
FINE = {
    "maze",
    "tiles",
    "herringbone",
    "lattice",
    "seigaiha",
    "bricks",
    "crosses",
    "stars",
    "dots",
    "web",
    "circuit",
    "ripple",
    "ripple_h",
    "greek",
    "nordic",
    "wax",
    "kente",
    "rope",
    "arrows",
    "triangles",
    "hatch",
    "confetti",
    "keffiyeh",
    "rain",
    "azulejo",
    "leopard",
    "houndstooth",
    "swirl",
    "hexagons",
    "initials",
    "quilt",
    "lasers",
    "dotwave",
    "linocut",
    "splinters",
    "aztec",
    "ogives",
    "tread",
    "halftone_cloud",
    "vines",
    "knit",
    "basket",
    "roses",
    "panes",
    "grain",
    "weft",
    "arcs",
    "halftone_fade",
    "damask",
    "twill",
    "shells",
    "hatched_cubes",
    "zigzag_thin",
    "star_tiles",
    "sticks",
    "ridgelines",
    "dash_arrows",
    "interference",
    "moire",
    "dotted_rays",
    "mesh",
    "string_net",
    "scratch_stripes",
    "sprinkle",
    "long_dashes",
    "links",
    "net",
    "hourglass",
    "labyrinth",
    "fans",
    "scaffold",
    "pinhoops",
    "beads",
    "sparks",
    "nested_cells",
    "blossoms",
}
