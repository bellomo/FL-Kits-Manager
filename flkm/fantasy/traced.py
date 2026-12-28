"""Prints traced on the texture of one real shirt each, found among 26,447: shapes, sizes and distances are measured
there, in texels (MM each), and drawn here in code; no picture of a real shirt is kept. Like the others (prints.py)
each takes (team, r) and returns a mask 0..1."""

import numpy as np

from flkm.fantasy import cloth as C
from flkm.fantasy.drawn import HIGH, LEFT, LOW, MM, RIGHT, Sheet, _spots, _turn
from flkm.fantasy.masks import band, cells, hash2, noise, rot, step, tri, voronoi


def _seed(r):
    return int(r.integers(999))


def _polar(u, v):
    return np.hypot(C.U - u, C.V - v), np.arctan2(C.V - v, C.U - u)


# ------------------------------------------------------------------------------------ angles, blocks, broken cloth


def facets(t, r):  # triangles side by side, each a shade of its own, now and then a cube
    s = r.choice([76, 88]) * MM
    x, y = C.V / s, C.U / s * 1.1547
    x = x - y / 2
    i, j = np.floor(x), np.floor(y)
    return np.round(hash2(i * 2 + ((x - i) + (y - j) > 1), j, r.integers(99)) * 3) / 3


def slashes(t, r):  # a tiger's coat: ragged tongues that run aslant
    a, b = rot(r.choice([-18, -28, 18, 28]))
    s = _seed(r)
    n = noise(a * 0.30, b + 0.012 * noise(a, b, 0.05, s + 1, 2), r.choice([0.034, 0.042]), s, 5)
    return step(n - r.choice([-0.02, 0.05]), 0.02)


def cracked(t, r):  # dry mud: broad cracks that swell and die out, some corners filled
    (a, b, c), _ = voronoi(r.choice([84, 100]) * MM, r)
    n = noise(C.U, C.V, 0.045, _seed(r), 2)
    crack = step((5.6 + 9 * n) * MM - (b - a), 0.0012)
    return np.maximum(crack, step(0.011 + 0.012 * n - (c - a), 0.001))


def roads(t, r):  # a city map: streets that fade away, here and there a straight avenue
    (a, b, _), _ = voronoi(r.choice([62, 76]) * MM, r)
    n = noise(C.U, C.V, 0.05, _seed(r), 2)
    street = band(b - a, 0.0017) * np.clip(0.75 + 1.6 * n, 0.15, 1)
    g = 131 * MM
    return np.maximum(street, band((C.U + g / 2) % g - g / 2, 0.0019)) if r.random() < 0.5 else street


def bolts(t, r):  # broad columns of leaning blades, a bright edge on each and the shade under it
    w, p = r.choice([83, 70]) * MM, r.choice([147, 125]) * MM
    i = np.floor(C.U / w)
    x = C.U / w - i - 0.5
    f = ((C.V - 0.62 * x * w * np.where(i % 2, 1, -1)) / p + 0.37 * (i % 2)) % 1
    shade = np.clip(1.9 * f - 0.75, 0, 1) * np.clip(0.55 + 0.9 * np.where(i % 2, x, -x), 0.15, 1)
    return np.where(f > 0.955, 0, shade)


def woven(t, r):  # leaning bars of any length, laid like bricks, in three tones
    a, b = rot(r.choice([28, -28, 0]))
    h, long, s = r.choice([36, 44]) * MM, 128 * MM, int(r.integers(99))
    j = np.floor(b / h)
    x = a / long + 9 * hash2(j, 3, s)
    k = np.floor(x)
    k = k + (x - k > 0.35 + 0.4 * hash2(k, j, s + 1)) * 0.5
    q = hash2(k * 2, j, s + 2)
    return np.where(q > 0.78, 1, np.where(q > 0.45, 0.45, 0)).astype(np.float32)


def streaks(t, r):  # cloth seen through moving water: torn patches drawn out sideways, frayed at their ends
    s = _seed(r)
    n = noise(C.U * 0.30, C.V, r.choice([0.034, 0.042]), s, 3) + 0.75 * noise(C.U * 0.13, C.V, 0.007, s + 1, 3)
    return step(n + 0.02, 0.09)


def camo(t, r):  # angular patches of three tones, some of them hatched
    (_a, _b, _c), i = voronoi(r.choice([42, 54]) * MM, r)
    q = hash2(np.floor(i * 0.37), i % 3, 2)  # neighbours in the list often share a tone: larger patches
    lines = band((rot(-28)[1] / (8 * MM)) % 1 - 0.5, 0.27)
    return np.where(q < 0.40, 0, np.where(q < 0.62, 0.5, np.where(q < 0.84, 1, 0.5 + 0.5 * lines))).astype(np.float32)


def crumple(t, r):  # great wedges of folded metal, light on one edge and dark on the other
    m = np.full_like(C.U, 0.45)
    for at in _spots(r, 0.20, 0.45):
        d, a = _polar(*at)
        turn, wide = r.uniform(0, 2 * np.pi), r.uniform(0.5, 1.2)
        long = r.uniform(0.22, 0.38)
        q = (a - turn) % (2 * np.pi)
        f = q / wide if r.random() < 0.5 else 1 - q / wide
        m = np.where((q < wide) & (d * np.cos(q - wide / 2) < long), 0.08 + 0.84 * f, m)
    return np.clip(m, 0, 1)


def shards(t, r):  # a broken window: triangles of every size, thrown one on the other, with uneven gaps between them
    s = Sheet()
    for at in _spots(r, r.choice([46, 54]) * MM, 0.5):
        a, long, wide = r.uniform(0, 2 * np.pi), r.uniform(55, 150) * MM, r.uniform(28, 62) * MM
        p = [(0, 0), (long, wide * r.uniform(-0.4, 0.4)), (long * r.uniform(0.1, 0.8), wide)]
        s.poly(_turn(p, a, at), 255, 0, r.uniform(5, 11) * MM)
    return s.mask()


def shard_panels(t, r):  # great splinters, each plain, ruled or full of dots
    s = Sheet()
    for at in _spots(r, 135 * MM, 0.5):
        a, long, wide = r.normal(np.pi / 2, 0.7), r.uniform(190, 420) * MM, r.uniform(50, 130) * MM
        p = [(-long / 2, 0), (long / 2, wide * r.uniform(-0.6, 0.6)), (long * r.uniform(-0.3, 0.4), wide)]
        s.poly(_turn(p, a, at), int(r.choice([0, 70, 140, 210], p=[0.25, 0.25, 0.25, 0.25])))
    k = np.round(s.sample(0) / 70)
    _, _, x, y = cells(8 * MM)
    rules = 0.35 + 0.65 * band((C.V / (13 * MM)) % 1 - 0.5, 0.14)
    dots = 0.35 + 0.65 * step(0.30 - np.hypot(x, y), 0.1)
    return np.choose(k.astype(int), [np.zeros_like(x), np.full_like(x, 0.8), rules, dots])


def tesserae(t, r):  # strips of small square tiles with white joints, upright and aslant in turn
    s, w = 33 * MM, 132 * MM
    i = np.floor(C.U / w)
    a, b = rot(28)
    lean = i % 2 == 1
    u, v = np.where(lean, a, C.U), np.where(lean, b, C.V)
    m, n = np.floor(u / s), np.floor(v / s)
    joint = np.minimum(0.5 - np.abs(u / s - m - 0.5), 0.5 - np.abs(v / s - n - 0.5))
    tone = np.round(hash2(m, n, r.integers(99)) * 3) / 4 + 0.25
    empty = np.where(lean, n % 4 == 3, (m - np.floor(i * w / s)) % 4 >= 2)
    return tone * step(joint - 0.055, 0.03) * ~empty


def pixels(t, r):  # small squares, some joined in twos, paler in a wave down the middle
    s, k = r.choice([19, 24]) * MM, int(r.integers(99))
    i, j = np.floor(C.U / s), np.floor(C.V / s)
    i = np.where(hash2(np.floor(i / 2), j, k) > 0.72, np.floor(i / 2) * 2, i)
    return np.round(hash2(i, j, k + 1) ** 1.3 * 4) / 4


def glitch(t, r):  # stacked bars with slanting ends, in three depths
    h, s = r.choice([25, 32]) * MM, int(r.integers(99))
    j = np.floor(C.V / h)
    y = C.V / h - j
    x = (C.U + 0.75 * y * h) / (165 * MM) + 5 * hash2(np.floor(j / 2), 1, s) + 0.22 * (j % 2)
    k = np.floor(x)
    f = x - k
    q = hash2(k, j, s + 1)
    top = np.where(q > 0.62, 1.0, np.where(q > 0.34, 0.5, 0))
    inside = f < 0.45 + 0.55 * hash2(k, j, s + 2)
    return np.clip(top * inside * (0.8 + 0.2 * (y > 0.86)), 0, 1)


def bricks(t, r):  # a wall drawn by hand: only the joints, a little crooked
    h, s = r.choice([37, 30]) * MM, _seed(r)
    u = C.U + 3 * MM * noise(C.U, C.V, 0.04, s, 2)
    v = C.V + 4 * MM * noise(C.U, C.V, 0.05, s + 1, 2)
    j = np.floor(v / h)
    x = (u / (2.5 * h) + 0.5 * (j % 2)) % 1
    d = np.minimum((0.5 - np.abs(v / h - j - 0.5)) * h, (0.5 - np.abs(x - 0.5)) * 2.5 * h)
    return step(1.9 * MM - d, 0.0012)


# -------------------------------------------------------------------------------------------- lines and stripes


def hexagons(t, r):  # large hexagons, each ruled its own way with thin lines that meet at the edges
    s, g = r.choice([104, 128]) * MM, 9 * MM
    pts, k = np.full_like(C.U, 9.0), np.zeros_like(C.U)
    for n in range(3):  # the nets of centres of the three directions
        x = C.U / s - n * 1.0
        for off in (0, 0.5):
            i = np.round((x - off * 1.0) / 3) * 3 + off
            y = C.V / s / 0.866 / 2 - off
            d = np.hypot(x - i, (y - np.round(y)) * 1.732)
            k, pts = np.where(d < pts, n, k), np.minimum(d, pts)
    d = np.choose(k.astype(int), [rot(0)[1], rot(60)[1], rot(120)[1]])
    return band((d / g) % 1 - 0.5, 0.19)


def hatch(t, r):  # bold slanting lines that turn a corner in great lozenges
    g, w = r.choice([24, 19]) * MM, 0.23
    p, q = rot(45)
    k = (np.floor(p / w) + np.floor(q / w)) % 2
    edge = np.minimum(0.5 - np.abs((p / w) % 1 - 0.5), 0.5 - np.abs((q / w) % 1 - 0.5)) * w
    return np.where(k, band((p / g) % 1 - 0.5, 0.25), band((q / g) % 1 - 0.5, 0.25)) * (edge > 1.5 * MM)


def maze(t, r):  # one broad line that winds inwards, corner after corner, again and again
    g, w = r.choice([58, 46]) * MM, 0.44
    a, b = rot(r.choice([22, -22]), C.U + 0.5 * w, C.V - 1.0)
    i, j = np.floor(a / w), np.floor(b / w)
    x, y = (a / w - i - 0.5) * w, (b / w - j - 0.5) * w
    k = np.floor(np.arctan2(y, x) / (np.pi / 2) + 0.5) % 4
    return band((np.maximum(np.abs(x), np.abs(y)) / g + k / 4) % 1 - 0.5, 0.25)


def zigzag(t, r):  # the same zigzag line over and over, all of one thickness
    p, g = np.array([(64, 23), (48, 23), (84, 34)][r.integers(3)]) * MM
    return band(((C.V + tri(C.U / p) * p * 0.62) / g) % 1 - 0.5, 0.21)


def arrows(t, r):  # columns of broad chevrons, up and down in turn, some of them speckled
    w, g, s = r.choice([116, 92]) * MM, r.choice([51, 43]) * MM, _seed(r)
    i = np.floor(C.U / w + 0.5)
    x = np.abs(C.U / w + 0.5 - i - 0.5) * w
    y = (C.V + np.where(i % 2, 1, -1) * 0.55 * x) / g
    speck = step(noise(C.U, C.V, 0.006, s, 2) - 0.05, 0.1)
    fill = np.where(hash2(i, np.floor(y), s) > 0.75, speck, 1)
    return band(y % 1 - 0.5, 0.27) * (x < 0.46 * w) * fill


def rain(t, r):  # upright lines, a little shaky, broken by short gaps
    g, s = r.choice([19, 25]) * MM, _seed(r)
    x = (C.U + 2.2 * MM * noise(C.U * 0.4, C.V, 0.05, s, 2)) / g
    i = np.floor(x)
    y = C.V / (87 * MM) + 7 * hash2(i, 1, s)
    return band(x - i - 0.5, 0.15) * (y % 1 < 0.90 - 0.45 * (hash2(i, np.floor(y), s) > 0.75))


def ripple(t, r):  # upright stripes that melt towards the hem like marbled paper
    g, s = r.choice([25, 32]) * MM, _seed(r)
    low = np.clip(1.32 - C.V, 0, 0.3) / 0.3
    x = C.U + 0.020 * noise(C.U * 1.3, C.V * 0.5, 0.11, s, 2) + 0.055 * low * noise(C.U * 1.2, C.V, 0.085, s + 1, 2)
    return step(((x / g) % 1 - 0.5) * g, 0.0015)


def bent_lines(t, r):  # lines that swing aside like a curtain, now thin, now thick
    g, k, s = r.choice([21, 27]) * MM, r.choice([-1, 1]), _seed(r)
    x = k * C.U + 0.11 * np.sin((C.V - 1.05) * 6.5) + 0.35 * np.clip(C.V - 1.25, 0, 1) ** 1.3
    f = 0.5 + 0.9 * noise(C.U * 0.8, C.V * 0.7, 0.13, s, 1)
    return band((x / g) % 1 - 0.5, 0.05 + 0.33 * np.clip(f, 0, 1))


def needles(t, r):  # long leaning needles, sharp at both ends, among hair-thin lines
    a, b = rot(r.choice([42, -42, 60]))
    g, long, s = r.choice([20, 26]) * MM, 176 * MM, int(r.integers(99))
    j = np.floor(b / g)
    x = a / long + 9 * hash2(j, 1, s)
    size = 0.06 + 0.24 * hash2(np.floor(x), j, s)
    y = b / g - j - 0.5
    return np.maximum(band(y, size * np.sin(np.pi * (x % 1)) ** 2), 0.45 * band(y, 0.055))


def long_dashes(t, r):  # leaning rules broken into long dashes, one tone sliding under the other
    a, b = rot(r.choice([28, -28]))
    g, long, s = 48 * MM, r.choice([240, 300]) * MM, int(r.integers(99))
    j = np.floor(b / g)
    x = (a / long + 5 * hash2(j, 1, s)) % 1
    y = (b / g - j - 0.5) * g
    return np.maximum(band(y, 2.8 * MM) * (x < 0.62), 0.5 * band(y + 8 * MM, 2.8 * MM) * (np.abs(x - 0.72) < 0.22))


def scratch_stripes(t, r):  # stripes made of thin level lines, darker and paler as they go down
    w, s = r.choice([120, 92]) * MM, _seed(r)
    v = C.V + 2.5 * MM * noise(C.U, C.V, 0.05, s, 2)
    i = np.floor(v / (7 * MM))
    deep = 0.16 + 0.22 * np.clip(0.5 + noise(np.zeros_like(C.U), i * 7 * MM, 0.03, s + 1, 3), 0, 1)
    return band((v / (7 * MM)) % 1 - 0.5, deep) * band((C.U / (2 * w)) % 1 - 0.5, 0.25)


def rays(t, r):  # beams of every width that pass through a narrow waist and open again
    cu, cv = r.choice([-0.05, 0.05, 0.0]), r.choice([1.33, 1.20])
    x = (C.U - cu) / (0.045 + 0.62 * np.abs(C.V - cv))
    m, at = np.zeros_like(C.U), -1.0
    while at < 1:
        wide = r.uniform(0.06, 0.24)
        m = np.maximum(m, step(wide / 2 - np.abs(x - at - wide / 2), 0.012))
        at += wide + r.uniform(0.08, 0.26)
    return m


def dotted_rays(t, r):  # eight arms round the chest, made of dashes and small arrows
    d, a = _polar(0, 1.28)
    q = a / (np.pi / 4)
    k = np.round(q)
    x = (q - k) * np.pi / 4 * d
    wide = 0.016 + 0.13 * d
    straight = band(((d + 0.65 * np.abs(x)) / (15 * MM)) % 1 - 0.5, 0.26)
    dashes = band((x / (11 * MM)) % 1 - 0.5, 0.27) * ((d / (30 * MM) + 0.5 * (np.floor(x / (11 * MM)) % 2)) % 1 < 0.66)
    return np.where(k % 2, dashes, straight) * step(wide - np.abs(x)) * step(d - 0.085)


def interference(t, r):  # thin upright lines that light up in tall leaves
    g, w, p = 9.5 * MM, r.choice([190, 150]) * MM, r.choice([235, 190]) * MM
    y = C.V / p + 0.32 * np.sin(2 * np.pi * C.U / w)
    glow = np.clip(0.5 + 0.75 * np.sin(2 * np.pi * y) + 0.15 * np.sin(6 * np.pi * C.U / w), 0, 1)
    return band((C.U / g) % 1 - 0.5, 0.06 + 0.26 * glow) * (0.12 + 0.88 * glow)


def moire(t, r):  # two sets of very fine rings: where they cross the eye sees others
    g = r.choice([10, 12]) * MM
    d, a = _polar(0, r.choice([1.36, 1.28]))
    e, _ = _polar(0, 1.10)
    near = np.clip(0.55 + 0.45 * np.cos(6 * a), 0.2, 1)
    return np.maximum(band((d / g) % 1 - 0.5, 0.20) * near, 0.75 * band((e / g) % 1 - 0.5, 0.16))


def string_net(t, r):  # threads stretched from a ring to another, like a dream catcher
    d, a = _polar(0, r.choice([1.40, 1.34]))
    n, k = 40, r.choice([3.4, 4.2])
    turn = a / (2 * np.pi) * n
    ring = d / 0.075
    far = np.floor(ring)
    thread = np.clip(2.4 * MM * n / (2 * np.pi * (d + 0.02)), 0.02, 0.24)
    m = np.zeros_like(C.U)
    for side in (-1, 1):  # the threads of one ring in two do not follow on into the next
        q = turn + side * k * (ring - far) + 0.5 * (far % 2)
        m = np.maximum(m, band(q % 1 - 0.5, thread))
    return np.maximum(m, band(ring % 1 - 0.5, 0.012)) * (d > 0.03)


def mesh(t, r):  # veils: many thin threads between two curves that cross and open
    s = Sheet()
    q = np.linspace(0, 1, 40)[:, None]
    for _ in range(9):
        a, b = (r.uniform([-0.8, 0.9], [0.8, 1.75], (4, 2)) for _ in range(2))
        b = a + (b - a) * 0.42
        for f in np.linspace(0, 1, 26):
            p = a + (b - a) * f
            curve = (1 - q) ** 3 * p[0] + 3 * q * (1 - q) ** 2 * p[1] + 3 * q**2 * (1 - q) * p[2] + q**3 * p[3]
            s.line(curve, 1.5 * MM)
    return s.mask()


# ------------------------------------------------------------------------------------------------- dots


def halftone(t, r):  # small squares on their corner that swell into great soft crosses
    s = r.choice([13, 16]) * MM
    a, b = rot(45)
    w = r.choice([0.36, 0.30])
    f = 0.5 + 0.5 * np.cos(2 * np.pi * C.U / w) * np.cos(2 * np.pi * (C.V - 1.33) / (w * 1.15))
    d = np.maximum(np.abs((a / s) % 1 - 0.5), np.abs((b / s) % 1 - 0.5))
    return step(0.10 + 0.32 * f - d, 0.08)


def rings(t, r):  # broad rings round the crest: small dots, plain cloth, and larger dots along the far ones
    d, a = _polar(0.10, 1.40)
    g = r.choice([77, 92]) * MM
    k = np.floor(d / g)
    _, _, x, y = cells(11 * MM, brick=True)
    small = step(0.30 - np.hypot(x, y), 0.08) * (d / g - k < 0.56)
    p = 17 * MM
    i = np.floor(d / p)
    n = np.maximum(np.round(2 * np.pi * (i + 0.5) * p / p), 1)
    e = np.hypot(d / p - i - 0.5, (a / (2 * np.pi) * n) % 1 - 0.5)
    large = step(0.14 + 0.28 * np.clip(np.sin(a * 2 + k), 0, 1) - e, 0.06) * (d / g - k >= 0.60) * (k % 3 == 2)
    return np.maximum(0.6 * small, large)


def dots_fade(t, r):  # dots that grow towards a corner of the hem and end in torn patches
    i, j, x, y = cells(r.choice([14, 18]) * MM)
    side = r.choice([-1, 1])

    def grow(u, v):
        return 0.62 - 1.35 * (v - 1.0) - 0.55 * side * u + 0.35 * noise(u, v, 0.10, s, 2)

    s = _seed(r)
    f = grow(C.U, C.V)
    torn = step(noise(C.U * 0.5, C.V + 0.4 * C.U, 0.05, s + 1, 5) + 0.9 * (f - 0.78), 0.02)
    return np.maximum(step(np.clip(f * 0.62, 0, 0.44) - np.hypot(x, y), 0.08) * (f > 0.12), torn)


def terraces(t, r):  # large discs in rings that overlap near the middle and come apart as they go
    side = r.choice([-1, 1])
    d, a = _polar(0.02 * side, 1.62)
    g = r.choice([50, 62]) * MM
    i = np.round(d / g)
    n = np.maximum(np.round(2 * np.pi * i / 1.05), 1)
    x, y = d / g - i, (a / (2 * np.pi) * n + 0.5 * (i % 2)) % 1 - 0.5
    return 1 - step(0.60 + 0.55 * side * C.U - np.hypot(x, y), 0.05)


def sprinkle(t, r):  # dots in straight rows, each of another size
    i, j, x, y = cells(r.choice([20, 26]) * MM)
    s = _seed(r)
    size = 0.10 + 0.17 * hash2(i, j, s) + 0.16 * noise(i * 0.02, j * 0.02, 0.10, s, 2)
    return step(np.clip(size, 0.05, 0.40) - np.hypot(x, y), 0.07)


def leopard(t, r):  # a leopard's coat: small broken rings, close together
    (a, b, _), i = voronoi(r.choice([22, 29]) * MM, r)
    n = noise(C.U, C.V, 0.010, _seed(r), 2)
    e = b - a + 0.0028 * n
    ring = step(e - 0.0035, 0.0012) * (1 - step(e - 0.0100, 0.0012)) * (n > -0.22)
    return np.maximum(ring, 0.30 * step(e - 0.0100, 0.0012))


def triangles(t, r):  # small rounded triangles, point up and point down, that thin out here and there
    s = r.choice([21, 27]) * MM
    j = np.floor(C.V / (s * 0.866))
    y = C.V / (s * 0.866) - j
    x = C.U / s + 0.5 * (j % 2) - 0.5 * y
    i = np.floor(x)
    f = x - i
    down = f + y > 1
    e = np.where(down, np.minimum(np.minimum(1 - f, 1 - y), f + y - 1), np.minimum(np.minimum(f, y), 1 - f - y))
    k, z = i * 2 + down, _seed(r)
    keep = hash2(k, j, z) < 0.72 + 0.6 * noise(C.U, C.V, 0.09, z, 1)
    return step(e - 0.085, 0.04) * np.where(keep, 1, 0.12) * np.where(hash2(j, k, z) > 0.35, 1, 0.65)


def diamonds(t, r):  # leaning lozenges, plain and shaded in turn, as if cut in the cloth
    w, h = r.choice([54, 66]) * MM, r.choice([82, 96]) * MM
    a = (C.U - 0.18 * C.V) / w
    b = (C.V - 0.30 * C.U) / h
    i, j = np.floor(a), np.floor(b)
    return np.where((i + j) % 2, 1.0, 0.38 * np.clip(1 - 1.5 * ((a - i) * 0.6 + (b - j) * 0.6), 0, 1))


# ---------------------------------------------------------------------------------- water, smoke, marbled paper


def waves(t, r):  # a flag in the wind: broad waves, the upper ones full of small dots
    p, g = r.choice([390, 300]) * MM, r.choice([133, 104]) * MM
    y = (C.V + 0.125 * p * np.sin(2 * np.pi * C.U / p + r.uniform(0, 6))) / g
    _, _, x, z = cells(8 * MM, brick=True)
    dots = step(0.24 - np.hypot(x, z), 0.1) * np.clip((C.V - 1.12) * 5, 0, 1)
    return band(y % 1 - 0.5, 0.23) * (1 - 0.8 * dots)


def contours(t, r):  # sand carried by the tide: fine lines, each with a cloud of grains on one side
    s = _seed(r)
    a, b = rot(r.choice([32, -32]))
    n = noise(a * 0.55, b, 0.12, s, 2) * 1.3 + b * 3.4
    f = n % 1
    grain = hash2(np.floor(C.U / (2 * MM)), np.floor(C.V / (2 * MM)), s % 97)
    sand = (grain < 0.9 * np.exp(-5.5 * f)) * 0.9
    return np.maximum(band(np.minimum(f, 1 - f), 0.022), sand) * np.clip(
        0.55 + 1.6 * noise(a, b, 0.16, s + 1, 1), 0.2, 1
    )


def flow(t, r):  # dunes one before the other: a bright crest on each, the shade above it
    m, x = np.zeros_like(C.U), np.linspace(LEFT, RIGHT, 1200)
    at = np.clip((C.U - LEFT) / (RIGHT - LEFT) * 1199, 0, 1199).astype(int)
    g, s = r.choice([46, 58]) * MM, _seed(r)
    for k, v in enumerate(np.arange(HIGH, LOW, -g)):
        crest = v + 1.1 * g * noise(x, np.full_like(x, 0.37 * k), 0.13, s, 2)
        d = crest[at] - C.V
        m = np.where(d > 0, np.clip(1 - d / (1.7 * g), 0, 1) ** 1.4, m)
    return m


def swirl(t, r):  # marbled paper: slow ribbons, with bundles of lines along their edges
    s = _seed(r)
    a, b = rot(r.choice([20, -20, 50]))
    u, v = a * 0.42, b
    q = noise(u + 0.09 * noise(u, v, 0.10, s, 1), v + 0.09 * noise(u, v, 0.10, s + 1, 1), 0.072, s + 2, 2)
    wide = 0.12 + 0.16 * np.clip(0.5 + noise(u, v, 0.05, s + 3, 1), 0, 1)
    thin = band((q * 9) % 1 - 0.5, wide) * (np.abs(q - 0.02) < 0.24)
    return np.maximum(0.45 * step(q + 0.10, 0.012), np.maximum(step(q - 0.24, 0.012), thin))


def marble(t, r):  # veins of gold in black stone: bundles of fine threads that turn together and break off
    s = _seed(r)
    a, b = rot(r.choice([35, -35]))
    u = a * 0.30 + 0.06 * noise(a, b, 0.14, s, 2)
    v = b + 0.08 * noise(a, b, 0.14, s + 1, 2)
    threads = noise(u, v, 0.0085, s + 2, 2) - 0.22
    where = noise(u * 0.8, v, 0.050, s + 3, 2)
    return step(threads, 0.05) * step(where - 0.10, 0.06)


def splash(t, r):  # paint that has peeled: ragged islands, with crumbs round them
    s = _seed(r)
    n = noise(C.U, C.V, r.choice([0.085, 0.065]), s, 6) + 0.25 * noise(C.U + C.V, C.V - C.U, 0.012, s + 1, 3)
    return step(n - 0.13, 0.02)


def drybrush(t, r):  # broad leaning strokes of a dry brush, frayed along both edges
    a, b = rot(r.choice([64, -64, 72]))
    w, s = r.choice([105, 84]) * MM, _seed(r)
    hair = noise(a * 0.055, b, 0.006, s, 2) + 0.7 * noise(a * 0.12, b, 0.02, s + 1, 2)
    return step(np.cos(np.pi * b / w) + 1.25 * hair, 0.12)


# --------------------------------------------------------------------------------------- figures and plants


def circuit(t, r):  # short strokes that turn at right angles, like letters taken apart
    s = Sheet()
    signs = [[(0, 0), (1, 0), (1, 2)], [(0, 0), (0, 2)], [(0, 2), (0, 0), (1, 0)], [(0, 1), (1, 1)], [(0, 0), (1, 1)]]
    signs += [[(0, 0), (0, 1), (1, 1), (1, 2)], [(0, 2), (1, 2), (0.3, 0)]]
    k = r.choice([13, 16]) * MM
    for p in _spots(r, 38 * MM, 0.12):
        q = np.array(signs[r.integers(len(signs))], float) * r.choice([-1, 1], 2)
        s.line(p + q * k, 4.5 * MM, int(r.choice([140, 255])))
    return s.mask()


def blossoms(t, r):  # brocade: a flower with pointed petals, and small crosses between one and the next
    w = r.choice([147, 118]) * MM
    _, _, x, y = cells(w, C.U, C.V / 0.82, brick=True)
    y = y * 0.82
    d, a = np.hypot(x, y), np.arctan2(y, x)
    petal = np.abs(((a / (np.pi / 4)) + 0.5) % 1 - 0.5) * 2
    m = step(0.33 - 0.12 * petal - d, 0.012)
    m = m * (1 - band(d - 0.235 + 0.10 * petal, 0.009)) * (1 - band(d - 0.135, 0.009))
    m = m * (1 - 0.9 * band(np.abs(petal - 1), 0.10) * (d > 0.15)) * (1 - step(0.035 - d, 0.01))
    x, y = np.abs(np.abs(x) - 0.5), np.abs(y)
    cross = step(0.012 - np.minimum(x, y), 0.008) * (np.maximum(x, y) < 0.055)
    return np.maximum(m, np.maximum(cross, step(0.026 - np.abs(x - 0.11) - y, 0.008)))


def palms(t, r):  # palm branches, thin leaves either side of a bent stalk
    s = Sheet()
    for i, at in enumerate(_spots(r, 165 * MM, 0.3)):
        a, long, bend = r.uniform(0, 2 * np.pi), r.uniform(170, 230) * MM, r.uniform(-0.5, 0.5)
        q = np.linspace(0, 1, 26)
        stalk = np.stack([q * long, bend * long * q**2 * 0.6], 1)
        tone = 255 if i % 3 else 130
        for f, p in zip(q[2:], stalk[2:], strict=True):
            leaf = long * 0.52 * np.sin(np.pi * np.clip(f * 0.8 + 0.12, 0, 1))
            for side in (-1, 1):
                c = side * r.uniform(0.45, 0.62) + bend * f
                tip = p + leaf * np.array([np.cos(c), np.sin(c)])
                n = np.array([-np.sin(c), np.cos(c)]) * 2.6 * MM
                mid = p + (tip - p) * 0.4
                s.poly(_turn([p, mid + n, tip, mid - n], a, at), tone)
        s.line(_turn(stalk, a, at), 2.5 * MM, tone)
    return s.mask()


def burst(t, r):  # an explosion: long spikes from every side that point at the heart
    d, a = _polar(r.choice([-0.06, 0.06]), r.choice([1.33, 1.24]))
    n, s = int(r.choice([30, 38])), int(r.integers(99))
    q = a / (2 * np.pi) * n + 0.25 * noise(np.cos(a) * 0.1, np.sin(a) * 0.1, 0.03, s, 1)
    k = np.floor(q) % n
    start = 0.07 + 0.15 * hash2(k, 1, s)
    wide = 0.42 * np.clip((d - start) / 0.16, 0, 1)
    e = np.abs(q - np.floor(q) - 0.5 + 0.12 * (hash2(k, 2, s) - 0.5))
    fibre = 1 - 0.22 * band((rot(58)[1] / (9 * MM)) % 1 - 0.5, 0.2)
    return step((wide - e) * d, 0.002) * (d > start) * fibre


def thorns(t, r):  # sharp triangles thrown about, each dark on one side and gone on the other
    s = r.choice([62, 78]) * MM
    i, j, x, y = cells(s, brick=True)
    a = np.floor(hash2(i, j, r.integers(99)) * 7) * 2 * np.pi / 7
    p, q = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    inside = np.minimum(0.44 - p, (p + 0.44) * 0.42 - np.abs(q))
    return step(inside, 0.02) * np.clip(0.55 + 1.5 * q + 0.35 * p, 0, 1)


def folds(t, r):  # ribbons that climb aslant, fade away and fold over at the top
    a, b = rot(r.choice([62, -62]))
    w, long, s = r.choice([40, 50]) * MM, 330 * MM, int(r.integers(99))
    i = np.floor(b / w)
    x = a / long + 7 * hash2(i, 1, s) + 0.10 * (b / w - i)
    k = np.floor(x)
    f = x - k
    on = hash2(k, i, s) > 0.30
    ribbon = np.where(f < 0.80, np.clip(f / 0.80, 0, 1) ** 1.4, np.where((f > 0.83) & (f < 0.93), 0.45, 0))
    return on * ribbon * (np.abs(b / w - i - 0.5) < 0.46)


def _paths(r, gap, reach):
    """rows of broken lines that climb and fall, about gap apart"""
    for v in np.arange(LOW, HIGH, gap):
        u, up, p = LEFT - r.uniform(0, 0.1), r.choice([-1, 1]), []
        while u < RIGHT + 0.1:
            p.append((u, v + up * reach * r.uniform(0.5, 1)))
            u, up = u + r.uniform(0.6, 1.5) * gap, -up if r.random() < 0.7 else up
        yield p


def angular(t, r):  # a labyrinth of broad bent bands in two tones, about as wide as what is left between them
    s = Sheet()
    for i, p in enumerate(_paths(r, r.choice([112, 128]) * MM, 78 * MM)):
        s.line(p, 78 * MM, 0)
        s.line(p, 52 * MM, 255 if i % 2 else 130)
    return s.mask()


def zigbands(t, r):  # great bent bands that fork, filled with a net of thin leaning lines
    s = Sheet()
    for p in _paths(r, 175 * MM, 62 * MM):
        s.line(p, 58 * MM)
        for q in p[:: int(r.integers(2, 4))]:
            s.line([q, (q[0] + r.uniform(-90, 90) * MM, q[1] + 175 * MM)], 52 * MM)
    a, b = rot(24)[1], rot(62)[1]
    net = np.maximum(band((a / (12 * MM)) % 1 - 0.5, 0.17), band((b / (10 * MM)) % 1 - 0.5, 0.17))
    return s.mask() * (1 - 0.7 * net)


def ridges(t, r):  # hills in the haze above the hem, the nearest the darkest
    m, s, low = np.zeros_like(C.U), _seed(r), r.choice([1.19, 1.27])
    for k in range(4):
        n = noise(C.U, np.full_like(C.U, 0.3 + k), r.choice([0.10, 0.14]), s + k, 5)
        d = low - 0.052 * k + 0.045 * n - C.V
        m = np.where(d > 0, 0.25 + 0.19 * k + 0.18 * np.clip(1 - d / 0.05, 0, 1), m)
    return np.maximum(m, 0.9 * (C.V < low - 0.21))


def skyline(t, r):  # the roofs of a town in one dark outline: gables, a dome, towers, a castle with its flag
    s, ground, u = Sheet(), r.choice([1.06, 1.24]), LEFT
    s.poly([(LEFT, LOW), (RIGHT, LOW), (RIGHT, ground), (LEFT, ground)])
    while u < RIGHT:
        w, h = r.uniform(34, 84) * MM, ground + r.uniform(14, 72) * MM
        kind = r.choice(["flat", "gable", "dome", "tower", "castle"], p=[0.25, 0.35, 0.1, 0.18, 0.12])
        w = w * 0.45 if kind == "tower" else w
        h = h + 34 * MM if kind == "tower" else h
        s.poly([(u, LOW), (u + w, LOW), (u + w, h), (u, h)])
        if kind in ("gable", "tower"):
            s.poly([(u - 2 * MM, h), (u + w + 2 * MM, h), (u + w / 2, h + (0.55 if kind == "gable" else 1.9) * w)])
        elif kind == "dome":
            a = np.linspace(0, np.pi, 24)
            s.poly(np.stack([u + w / 2 + np.cos(a) * w / 2, h + np.sin(a) * w / 2], 1))
        elif kind == "castle":
            for k in range(4):
                s.poly(_turn([(0, 0), (1, 0), (1, 1), (0, 1)], 0, (u + k * w / 3.5, h), w / 7))
            s.line([(u + w / 2, h), (u + w / 2, h + 38 * MM)], 2 * MM)
            s.poly([(u + w / 2, h + 38 * MM), (u + w / 2 + 16 * MM, h + 33 * MM), (u + w / 2, h + 26 * MM)])
        for x in np.arange(u + 6 * MM, u + w - 8 * MM, 13 * MM):
            for y in np.arange(ground, h - 10 * MM, 17 * MM):
                s.poly([(x, y), (x + 5 * MM, y), (x + 5 * MM, y + 8 * MM), (x, y + 8 * MM)], 70)
        u += w + r.choice([0, 0, 7]) * MM
    return s.mask()


# ---------------------------------------------------------------- found by the pitch of their pattern


def web(t, r):  # a net of broad irregular threads, darker where one crosses under another
    (a, b, _), _ = voronoi(r.choice([74, 90]) * MM, r)
    (d, e, _), _ = voronoi(r.choice([110, 130]) * MM, r)
    n = noise(C.U, C.V, 0.04, _seed(r), 2)
    one, two = step((8.5 + 6 * n) * MM - (b - a), 0.001), step((9 - 6 * n) * MM - (e - d), 0.001)
    return np.maximum(0.5 * two, one * (0.75 + 0.25 * two))


def steps(t, r):  # shaded blocks in columns that climb towards the middle, like a great staircase
    w, h = r.choice([96, 112]) * MM, r.choice([87, 104]) * MM
    x = np.abs(C.U) / w
    i = np.floor(x)
    f = (C.V / h + 0.5 * i + 0.85 * (x - i)) % 1
    lit = np.where(f > 0.52, 1.0, np.clip(1 - 1.5 * (0.52 - f) - 0.45 * (x - i), 0, 1) * 0.55)
    return 1 - lit


def spearheads(t, r):  # rows of long flat triangles that point away from the middle, one behind the other
    h, w = r.choice([37, 46]) * MM, r.choice([104, 128]) * MM
    j = np.floor(C.V / h)
    y = C.V / h - j
    x = (np.abs(C.U) / w) % 1
    fray = 0.30 * noise(C.U * 0.3, C.V, 0.006, _seed(r), 2) * x
    return step(1 - x + fray - np.abs(y - 0.5) * 2, 0.05)


def links(t, r):  # a wire fence: small crosses joined in rows
    _, _, x, y = cells(r.choice([44, 54]) * MM, C.U, C.V * 0.86, brick=True)
    arm = np.minimum(np.abs(x - y), np.abs(x + y)) * 0.707
    cross = step(0.085 - arm, 0.02) * (np.maximum(np.abs(x), np.abs(y)) < 0.30)
    return np.maximum(cross, step(0.09 - np.abs(y), 0.02) * (np.abs(x) > 0.10))


def scallops(t, r):  # half discs strung aslant, each peeping out from under the next, in three tones
    a, b = rot(r.choice([-55, 55]))
    w = r.choice([124, 150]) * MM
    j = np.floor(b / w)
    x, y = (a / w + 0.5 * (j % 2)) % 1, b / w - j
    d, e = np.hypot(x - 0.5, y), np.hypot((x + 0.72) % 1 - 0.5, y - 0.1)
    return np.where(d < 0.46, 1.0, np.where(e < 0.62, 0.45, 0.0))


def net(t, r):  # a goal net that hangs: its lozenges narrow towards the hem
    g = r.choice([0.052, 0.066])
    x = C.U / (0.62 + 0.75 * np.clip(C.V - 0.95, 0, 1))
    y = 0.62 * C.V
    return np.maximum(band(((x + y) / g) % 1 - 0.5, 0.055), band(((x - y) / g) % 1 - 0.5, 0.055))


def wicker(t, r):  # canes with round ends, plaited four by four aslant
    g = r.choice([25, 31]) * MM
    p, q = rot(45)
    w = 4 * g
    i, j = np.floor(p / w), np.floor(q / w)
    x, y = p / w - i, q / w - j
    u, v = np.where((i + j) % 2, x, y), np.where((i + j) % 2, y, x)
    end = np.maximum(np.abs(v - 0.5) * 4 - 1.72, 0)
    return step(0.27 - np.hypot((u * 4) % 1 - 0.5, end), 0.05)


def hourglass(t, r):  # lines drawn together in the middle that fan out towards both sides
    g, cv = r.choice([9, 11]) * MM, r.choice([1.34, 1.26])
    fan = 1 + 1.9 * (np.abs(C.U) / 0.17) ** 1.5 / (1 + 0.35 * (np.abs(C.U) / 0.17) ** 1.5)
    d = np.abs(C.V - cv)
    line = band((d / (g * fan)) % 1 - 0.5, np.clip(0.24 / fan**0.6, 0.08, 0.24))
    return line * np.clip(1.25 - d / (0.13 * fan), 0, 1)


def brushwork(t, r):  # the marks of a wide dry brush, level and short, with drops of paint round them
    s = _seed(r)
    a, b = rot(r.choice([8, -8, 24]))
    marks = noise(a * 0.45, b, 0.055, s, 2) + 0.55 * noise(a * 0.05, b, 0.0045, s + 1, 2)
    drops = noise(C.U, C.V, 0.0065, s + 2, 1) + 0.5 * noise(C.U, C.V, 0.09, s + 3, 1)
    return np.maximum(step(marks - 0.10, 0.07), 0.55 * step(drops - 0.62, 0.05))
