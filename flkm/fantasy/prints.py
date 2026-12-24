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
from scipy.spatial import cKDTree

from flkm.fantasy import cloth as C
from flkm.photokit import texture


def noise(x, y, scale, seed=0, octaves=3):
    """smooth noise -1..1 that repeats without a seam (fantasy._noise shows one where its grid ends)"""
    g, out, tot = np.random.default_rng(seed), np.zeros_like(x, np.float32), 0.0
    for o in range(octaves):
        grid, s, a = g.uniform(-1, 1, (64, 64)).astype(np.float32), scale / 2**o, 0.5**o
        out += a * ndimage.map_coordinates(grid, [(y / s) % 64, (x / s) % 64], order=3, mode="grid-wrap")
        tot += a
    return out / tot


def step(d, soft=0.0008):
    return np.clip(d / soft + 0.5, 0, 1)


def band(d, half):  # 1 where |d| < half
    return step(half - np.abs(d))


def rot(a, u=None, v=None):
    u, v = (C.U if u is None else u), (C.V if v is None else v)
    a = np.radians(a)
    return u * np.cos(a) + v * np.sin(a), -u * np.sin(a) + v * np.cos(a)


def hash2(i, j, s=0):
    h = np.sin(i * 12.9898 + j * 78.233 + s * 3.17) * 43758.5453
    return h - np.floor(h)


def _voronoi(s, r, k=3):
    """distances to the k nearest of random points about s apart, and the nearest one's number (half resolution)"""
    n = int(1.5 * 1.5 / s**2)
    pts = np.stack([r.uniform(-0.9, 0.9, n), r.uniform(0.7, 2.0, n)], 1)
    u, v = C.U[::2, ::2], C.V[::2, ::2]
    d, i = cKDTree(pts).query(np.stack([u.ravel(), v.ravel()], 1), k=k, workers=4)

    def up(a):
        return np.repeat(np.repeat(a.reshape(*u.shape), 2, 0), 2, 1)

    return [up(d[:, n]) for n in range(k)], up(i[:, 0])


def facets(t, r):  # triangles, each a shade of its own
    s = r.choice([0.045, 0.06, 0.085])
    a, b = rot(r.choice([0, 15, 90]))
    x, y = a / s, b / s * 1.1547
    x = x - y / 2
    i, j = np.floor(x), np.floor(y)
    return np.round(hash2(i * 2 + ((x - i) + (y - j) > 1), j, r.integers(99)) * 3) / 3


def slashes(t, r):  # slanted brush strokes
    a, b = rot(r.choice([20, 35, 50, 65, -20, -35, -50]))
    n = noise(a * 0.16, b * 1.5, r.choice([0.022, 0.035]), int(r.integers(999)), 2)
    return step(n - r.choice([0.0, 0.12]), 0.12)


def foliage(t, r):  # curling leaves and petals
    s, k = int(r.integers(999)), r.choice([0.05, 0.075])
    w1, w2 = noise(C.U, C.V, k, s, 2), noise(C.U, C.V, k, s + 1, 2)
    n = noise(C.U + 0.05 * w1, C.V + 0.05 * w2, k * 0.9, s + 2, 1)
    return step(np.sin(n * 17 + w1 * 5) - 0.1, 0.25)


def roads(t, r):  # a city map: main roads, streets
    (a, b, _), _i = _voronoi(0.10, r)
    (c, d, _), _i = _voronoi(0.032, r)
    return np.maximum(band(b - a, 0.0035), 0.75 * band(d - c, 0.0012))


def cracked(t, r):  # large plates divided by clear lines
    (a, b, _), i = _voronoi(r.choice([0.07, 0.1]), r)
    return np.maximum(0.45 * (hash2(i, i) > 0.55), band(b - a, 0.004))


def chevrons(t, r):  # stripes made of stacked chevrons
    w, p = r.choice([0.045, 0.06]), r.choice([0.05, 0.075])
    c = (C.U + w / 2) % w - w / 2
    f = ((C.V + np.abs(c) * r.choice([-1, 1]) * 0.9) / p) % 1
    return np.clip(f, 0, 1) * band(c, w * 0.42)


def bolts(t, r):  # stripes broken into slanting blades
    w, p = r.choice([0.036, 0.05]), r.choice([0.11, 0.15])
    x = C.U + 0.35 * (C.V % p) * r.choice([-1, 1])
    i = np.floor(x / w)
    f = ((C.V / p) + 0.5 * (i % 2)) % 1
    return (i % 2) * np.clip(f * 1.6, 0, 1)


def hexagons(t, r):  # hexagons, each hatched its own way
    s = r.choice([0.05, 0.065])
    pts = np.array([[(i + 0.5 * (j % 2)) * s, 0.6 + j * s * 0.866] for i in range(-20, 20) for j in range(34)])
    _, i = cKDTree(pts).query(np.stack([C.U[::2, ::2].ravel(), C.V[::2, ::2].ravel()], 1), workers=4)
    i = np.repeat(np.repeat(i.reshape(*C.U[::2, ::2].shape), 2, 0), 2, 1) % 3
    g = 0.0075
    d = np.choose(i, [rot(0)[1], rot(60)[1], rot(120)[1]])
    return band((d % g) - g / 2, g * 0.24)


def maze(t, r):  # short thick dashes, block by block in another direction
    s, g = r.choice([0.045, 0.06]), r.choice([0.011, 0.015])
    a, b = rot(r.choice([0, 30]))
    x, y = a / s, b / s * 1.1547
    x = x - y / 2
    i, j = np.floor(x), np.floor(y)
    k = np.floor(hash2(i * 2 + ((x - i) + (y - j) > 1), j, r.integers(99)) * 3).astype(int)
    d = np.choose(k, [rot(0)[1], rot(60)[1], rot(120)[1]])
    return band((d % g) - g / 2, g * 0.27)


def woven(t, r):  # a big basket weave with shaded blocks
    s = r.choice([0.035, 0.05])
    i, j = np.floor(C.U / s), np.floor(C.V / (s * 0.7))
    f, h = C.U / s - i, C.V / (s * 0.7) - j
    return np.where((i + j) % 2, f, 1 - h) * 0.9


def streaks(t, r):  # torn camouflage
    n = noise(C.U * 0.55, C.V * 1.7, r.choice([0.04, 0.06]), int(r.integers(999)), 4)
    return 0.5 * step(n + 0.12, 0.03) + 0.5 * step(n - 0.16, 0.03)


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


def halftone(t, r):  # dots in slanting waves
    s = r.choice([0.009, 0.012])
    a, b = rot(45)
    n = 0.5 + 0.5 * np.sin((C.U * r.choice([-1, 1]) * 0.8 + C.V) * 2 * np.pi / r.choice([0.14, 0.22]))
    return step(0.12 + 0.36 * n - np.hypot((a / s) % 1 - 0.5, (b / s) % 1 - 0.5), 0.12)


def waves(t, r):  # stacked waves
    g, p, a = r.choice([0.05, 0.07]), r.choice([0.09, 0.13]), r.choice([0.008, 0.014])
    y = C.V + a * np.sin(C.U * 2 * np.pi / p)
    return step(((y % g) / g - 0.5) * g)


def contours(t, r):  # landscape lines, thick
    n = noise(C.U, C.V, r.choice([0.13, 0.17]), int(r.integers(999)), 2)
    g = r.choice([0.12, 0.16])
    return step(((n % g) / g - 0.55), 0.06)


def smoke(t, r):
    s = int(r.integers(999))
    w1, w2 = noise(C.U, C.V, 0.12, s, 3), noise(C.U, C.V, 0.12, s + 1, 3)
    return np.clip(0.5 + 1.1 * noise(C.U + 0.1 * w1, C.V + 0.1 * w2, 0.09, s + 2, 4), 0, 1)


def flow(t, r):  # long folds of silk
    s = int(r.integers(999))
    a, b = rot(r.choice([25, 40, -25, -40]))
    w = noise(C.U, C.V, 0.25, s, 2)
    n = noise(a * 0.22 + 0.02 * w, b + 0.05 * w, 0.045, s + 1, 2)
    return np.clip(n * 1.8 + 0.25, 0, 1)


def houndstooth(t, r):
    s = r.choice([0.02, 0.028])
    x, y = (C.U / s) % 2, (C.V / s) % 2
    d = np.floor((C.U + C.V) / s * 2) % 2 == 0
    a, b = x < 1, y < 1
    return np.where(a & b, 1.0, np.where(~a & ~b, 0.0, d)).astype(np.float32)


def splash(t, r):  # paint splashes
    n = noise(C.U, C.V, r.choice([0.045, 0.07]), int(r.integers(999)), 5)
    return step(n - 0.10, 0.03)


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


def rays(t, r):  # rays from the crest or the hem, wider as they go
    cu, cv = [(0.09, 1.40), (0, 0.98), (0, 1.55)][r.integers(3)]
    n = int(r.choice([22, 30, 40]))
    a = np.arctan2(C.V - cv, C.U - cu) / (2 * np.pi) * n
    return band((a % 1) - 0.5, 0.25) * np.clip(np.hypot(C.U - cu, C.V - cv) / 0.12, 0, 1)


def rings(t, r):  # rings round the crest, dashed
    cu, cv = 0.09, 1.40
    d, a = np.hypot(C.U - cu, C.V - cv), np.arctan2(C.V - cv, C.U - cu)
    g = r.choice([0.018, 0.026])
    k = np.floor(d / g)
    return band((d % g) - g / 2, g * 0.24) * (np.sin(a * 6 + k * 0.55) > -0.4)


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
    u, v = (C.X - cx) / w + 0.5, (cy - C.Y) / h + 0.5
    ok = (u >= 0) & (u < 1) & (v >= 0) & (v < 1) & C.ZONE["body"] & C.LOWER
    q = ndimage.map_coordinates(m, [np.clip(v, 0, 1) * (a.shape[0] - 1), np.clip(u, 0, 1) * 399], order=1)
    return np.where(ok, q, 0).astype(np.float32)


# ---------------------------------------------------------------- second round, from all the 7900 real kits looked at


def tri(x):  # 0 at whole numbers, 1 half way
    return 1 - np.abs(2 * (x % 1) - 1)


def cells(s, u=None, v=None, brick=False):
    """square cells s wide: number across, number up, place inside each (-0.5..0.5)"""
    u, v = (C.U if u is None else u), (C.V if v is None else v)
    j = np.floor(v / s)
    x = u / s + (0.5 * (j % 2) if brick else 0)
    i = np.floor(x)
    return i, j, x - i - 0.5, v / s - j - 0.5


def leopard(t, r):
    (a, b, _), i = _voronoi(r.choice([0.026, 0.036]), r)
    n = noise(C.U, C.V, 0.012, int(r.integers(999)), 2)
    e = (b - a) + 0.004 * n
    return step(e - 0.004, 0.002) * (1 - step(e - 0.013, 0.002)) * (n > -0.35) + 0.45 * step(e - 0.013, 0.002)


def zebra(t, r):
    s = int(r.integers(999))
    x = C.V * r.choice([26, 34]) + 1.5 * noise(C.U, C.V, 0.09, s, 2) + 3.2 * np.abs(C.U) * r.choice([-4, 4])
    return step(np.sin(x * 2 * np.pi / 2) - 0.15 + 0.5 * noise(C.U, C.V, 0.05, s + 1, 2), 0.2)


def camo(t, r):  # round patches in three tones
    s = int(r.integers(999))
    k = r.choice([0.06, 0.09])
    return np.maximum(0.5 * step(noise(C.U, C.V, k, s, 2) - 0.1, 0.02), step(noise(C.U, C.V, k, s + 1, 2) - 0.22, 0.02))


def camo_pixel(t, r):
    s, k = r.choice([0.009, 0.013]), int(r.integers(999))
    u, v = np.floor(C.U / s) * s, np.floor(C.V / s) * s
    return 0.5 * (noise(u, v, 0.05, k, 2) > 0.05) + 0.5 * (noise(u, v, 0.05, k + 1, 2) > 0.2)


def herringbone(t, r):
    w, g = r.choice([0.03, 0.045]), r.choice([0.009, 0.013])
    return step(((C.V + np.abs((C.U % (2 * w)) - w)) % g / g - 0.5) * g)


def zigzag(t, r):  # rows of zigzag, thick and thin in turn
    p, g = r.choice([0.03, 0.05]), r.choice([0.026, 0.04])
    y = C.V + tri(C.U / p) * p * 0.45
    k = np.floor(y / g)
    return band((y % g) - g / 2, np.where(k % 2, g * 0.26, g * 0.08))


def diamonds(t, r):  # tall lozenges, each fading upwards
    w, h = r.choice([(0.05, 0.10), (0.04, 0.06), (0.07, 0.12)])
    a, b = C.U / w + C.V / h, C.U / w - C.V / h
    i, j = np.floor(a), np.floor(b)
    f = ((a - i) - (b - j)) / 2 + 0.5
    return np.where((i + j) % 2, np.clip(f, 0, 1), 0.0)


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


def bricks(t, r):
    h = r.choice([0.018, 0.028])
    i, j, x, y = cells(h, C.U / 2.2, C.V, True)
    return np.maximum(band(np.abs(y) - 0.5, 0.05), band(np.abs(x) - 0.5, 0.025)) + 0.35 * (hash2(i, j) > 0.7)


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


def dots_fade(t, r):  # dots growing towards the hem
    i, j, x, y = cells(r.choice([0.011, 0.015]), *rot(45))
    return step(np.clip(0.62 - (C.V - 0.98) * 1.25, 0.06, 0.62) - np.hypot(x, y), 0.1)


def barcode(t, r):  # vertical lines of every width
    s = r.choice([0.006, 0.010])
    k = np.floor(C.U / s)
    return hash2(k, 0, r.integers(99)) ** 1.6


def rain(t, r):  # short vertical dashes, dense below
    s = r.choice([0.008, 0.012])
    i = np.floor(C.U / s)
    L = 0.05 + 0.05 * hash2(i, 5)
    y = C.V / L + hash2(i, 1) * 7
    return band((C.U / s) % 1 - 0.5, 0.26) * ((y % 1) < 0.35 + 0.45 * hash2(i, np.floor(y)))


def glitch(t, r):  # torn horizontal bars
    s = r.choice([0.006, 0.010])
    j = np.floor(C.V / s)
    L = 0.06
    x = C.U / L + hash2(j, 3) * 9
    return (hash2(np.floor(x), j, r.integers(99)) > 0.55) * np.clip(0.35 + hash2(j, np.floor(x)), 0, 1)


def pixels(t, r):  # squares of random depth
    s = r.choice([0.018, 0.028])
    return np.round(hash2(np.floor(C.U / s), np.floor(C.V / s), r.integers(99)) * 4) / 4


def marble(t, r):  # veins
    s = int(r.integers(999))
    n = noise(C.U + 0.06 * noise(C.U, C.V, 0.1, s, 3), C.V + 0.06 * noise(C.U, C.V, 0.1, s + 1, 3), 0.16, s + 2, 4)
    return np.clip(1 - np.abs(n) * 16, 0, 1) + 0.35 * np.clip(1 - np.abs(n - 0.25) * 10, 0, 1)


def crumple(t, r):  # large crystal faces, each with its light
    k = r.choice([0.08, 0.12])
    n = int(1.5 * 1.5 / k**2)
    pts = np.stack([r.uniform(-0.9, 0.9, n), r.uniform(0.7, 2.0, n)], 1)
    q = np.stack([C.U[::2, ::2].ravel(), C.V[::2, ::2].ravel()], 1)
    _, i = cKDTree(pts).query(q, workers=4)
    h, g = r.uniform(0, 2 * np.pi, n), r.uniform(0.2, 0.8, n)
    m = g[i] + ((q - pts[i]) * np.stack([np.cos(h[i]), np.sin(h[i])], 1)).sum(1) / k * 0.7
    return np.repeat(np.repeat(np.clip(m, 0, 1).reshape(*C.U[::2, ::2].shape), 2, 0), 2, 1).astype(np.float32)


def shards(t, r):  # long sharp splinters
    u, v = rot(r.choice([25, 40, -25, -40]))
    n = int(1.5 * 1.5 / 0.05**2)
    pts = np.stack([r.uniform(-1.4, 1.4, n * 2), r.uniform(-0.6, 0.9, n * 2)], 1)
    q = np.stack([u[::2, ::2].ravel() * 1.6 - 0.6, v[::2, ::2].ravel() * 0.35], 1)
    pts[:, 1] *= 0.35
    _, i = cKDTree(pts).query(q, workers=4)
    i = np.repeat(np.repeat(i.reshape(*C.U[::2, ::2].shape), 2, 0), 2, 1)
    return np.round(hash2(i, i * 1.3) * 3) / 3


def web(t, r):  # fine cracks running everywhere
    (a, b, c), _ = _voronoi(r.choice([0.045, 0.06]), r)
    (d, e, _), _i = _voronoi(0.018, r)
    return np.maximum(band(b - a, 0.0022), 0.5 * band(e - d, 0.0008) * (c - a < 0.03))


def circuit(t, r):  # tracks turning at right angles, dots at their ends
    s = r.choice([0.020, 0.028])
    i, j, x, y = cells(s)
    q = np.floor(hash2(i, j, r.integers(99)) * 4)
    line = np.where(
        q == 0,
        band(x, 0.09),
        np.where(q == 1, band(y, 0.09), np.where(q == 2, band(np.where(np.abs(x) > np.abs(y), y, x), 0.09), 0)),
    )
    return np.maximum(line, (q == 3) * step(0.2 - np.hypot(x, y), 0.05))


def ripple(t, r):  # vertical lines bent as if by a lens
    g, s = r.choice([0.011, 0.016]), int(r.integers(999))
    x = C.U + 0.035 * noise(C.U, C.V, 0.12, s, 1)
    return step(((x % g) / g - 0.5) * g, 0.0015)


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


def palms(t, r):  # tropical fans
    s = r.choice([0.10, 0.14])
    m = np.zeros_like(C.U)
    for k in range(2):
        i, j, x, y = cells(s, C.U + k * s / 2, C.V + k * s * 0.7, brick=True)
        a, d = np.arctan2(y, x) + hash2(i, j, k + r.integers(99)) * 6.28, np.hypot(x, y)
        fan = np.abs(np.sin(a * 6.5)) * (d < 0.49 * (0.75 + 0.25 * np.cos(a))) * (np.cos(a) > -0.75)
        m = np.maximum(m, step(fan - 0.45, 0.2) * (1 - 0.4 * k))
    return m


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


def swirl(t, r):  # liquid ribbons
    s = int(r.integers(999))
    w1, w2 = noise(C.U, C.V, 0.16, s, 1), noise(C.U, C.V, 0.16, s + 1, 1)
    q = noise(C.U + 0.12 * w1, C.V + 0.12 * w2, 0.12, s + 2, 1)
    return step(np.sin(q * 26), 0.3)


def rope(t, r):  # cable knit
    w, p = r.choice([0.028, 0.04]), r.choice([0.05, 0.07])
    x = (C.U % (w * 2)) - w
    a = 0.34 * w * np.sin(C.V * 2 * np.pi / p)
    m = np.maximum(band(x - a, w * 0.16), band(x + a, w * 0.16))
    return np.maximum(m, 0.6 * band(np.abs(x) - w * 0.9, w * 0.05))


def arrows(t, r):  # thin arrow heads in columns, pointing up
    w, g = r.choice([0.034, 0.05]), r.choice([0.022, 0.032])
    x = np.abs((C.U % w) - w / 2)
    y = C.V + x * 0.9 + (np.floor(C.U / w) % 2) * g / 2
    return band((y % g) - g / 2, g * 0.16) * (x < w * 0.42)


def triangles(t, r):  # rows of small triangles, some missing
    i, j, x, y = cells(r.choice([0.022, 0.034]), brick=r.random() < 0.5)
    return step((0.45 - np.abs(x) * 1.0) - (y + 0.5) * 0.9, 0.04) * (y > -0.45) * np.where(hash2(i, j) > 0.25, 1, 0.35)


def quilt(t, r):  # padded lozenges: light inside each
    s = r.choice([0.045, 0.065])
    a, b = rot(45)
    x, y = tri(a / s), tri(b / s)
    return np.clip(1.15 - 1.6 * np.sqrt(np.clip(x * y, 0, 1)), 0, 1)


def hatch(t, r):  # pencil strokes in patches
    s = int(r.integers(999))
    k = np.floor((noise(C.U, C.V, 0.07, s, 1) + 1) * 3).astype(int) % 3
    d = np.choose(k, [rot(30)[0], rot(-40)[0], rot(80)[0]]) + 0.002 * noise(C.U, C.V, 0.02, s + 1, 1)
    g = 0.0075
    return band((d % g) - g / 2, 0.0014)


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


def ridges(t, r):  # mountain ridges one behind the other, from the chest down
    m, s = np.zeros_like(C.U), int(r.integers(999))
    for k in range(4):
        top = 1.36 - 0.085 * k + 0.05 * noise(C.U, np.full_like(C.U, 0.3 + k), 0.09, s + k, 4)
        m = np.where(C.V < top, (k + 1) / 4, m)
    return m


def skyline(t, r):  # roofs and towers of a town at the hem
    s = int(r.integers(99))
    m = np.zeros_like(C.U)
    for k, w in ((0, 0.036), (1, 0.028)):
        i = np.floor(C.U / w + 0.5 * k)
        x = np.abs(C.U / w + 0.5 * k - i - 0.5)
        h = 1.06 + 0.13 * hash2(i, k, s) - 0.04 * k
        kind = hash2(i, k + 5, s)
        roof = np.where(
            kind > 0.72, 0.055 * (1 - 2 * x), np.where(kind > 0.5, 0.028 * np.sqrt(np.clip(1 - 4 * x * x, 0, 1)), 0)
        )
        win = (np.abs((C.V / 0.014) % 1 - 0.5) < 0.22) & (np.abs((x * 5) % 1 - 0.5) < 0.22) & (C.V < h - 0.008)
        m = np.where(C.V < h + roof, np.where(win, 0.25, 0.6 + 0.4 * k), m)
    return m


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
}
