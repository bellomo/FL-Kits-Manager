"""The town's motif on the shirt, flat two-tone shapes like the other prints (prints.py).

Each function takes (team, r) and returns a mask 0..1 on the cloth coordinates U (across) and V (up), in metres.
cities.py says which one a team gets, from what stands in or near its town. OLD: the motifs of the first teams made,
which a teams.json names without saying why (contours: an open-pit mine; star_fort: Petrovaradin...)."""

import numpy as np
from scipy import ndimage

from flkm.fantasy import cloth as C
from flkm.fantasy import prints as P

PI = np.pi


def grid(w, h, brick=True, turn=False):
    """places in cells w x h: x, y from the cell's middle (metres), number across and up"""
    j = np.floor(C.V / h)
    u = C.U / w + (0.5 * (j % 2) if brick else 0)
    i = np.floor(u)
    x, y = (u - i - 0.5) * w, (C.V / h - j - 0.5) * h
    return x, y, i, j


def ell(x, y, a, b, deg=0.0):  # a filled ellipse
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    return P.step((1 - np.hypot((x * c + y * s) / a, (-x * s + y * c) / b)) * min(a, b))


def box(x, y, a, b, deg=0.0):  # a filled rectangle, half sizes a and b
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    return P.step(np.minimum(a - np.abs(x * c + y * s), b - np.abs(-x * s + y * c)))


def tri_up(x, y, half, h):  # a filled triangle, base at y=0
    return P.step(np.minimum(y, (1 - y / h) * half - np.abs(x)))


def any_of(*m):
    return np.maximum.reduce(m)


def castle(t, r):  # walls with battlements, courses of stone below
    s = r.choice([0.06, 0.08])
    x, y, i, j = grid(s, s * 1.5)
    wall = P.step(0.12 * s - y) * P.step(y + 0.75 * s)
    merlon = P.step(0.42 * s - y) * P.step(y - 0.1 * s) * (np.abs((x / s * 3) % 1 - 0.5) < 0.28)
    door = np.maximum(box(x, y + 0.5 * s, 0.13 * s, 0.25 * s), ell(x, y + 0.25 * s, 0.13 * s, 0.13 * s))
    return np.maximum(wall, merlon) * (1 - door)


def suspension(t, r):  # suspension bridge: towers, cable, hangers, deck
    w = r.choice([0.13, 0.17])
    h = w * 0.62
    x, y, i, j = grid(w, h)
    cable = -0.18 * h + 0.55 * h * (np.abs(x) / (w / 2)) ** 2
    hang = (np.abs((x / 0.0085) % 1 - 0.5) < 0.12) & (y < cable) & (y > -0.27 * h)
    return any_of(
        P.band(y - cable, 0.0018),
        P.band(y + 0.29 * h, 0.0028),
        hang * 0.7,
        P.step(0.0035 - (w / 2 - np.abs(x))) * P.step(0.42 * h - y),
    )


def arches(t, r):  # stone bridge: rows of round arches
    w = r.choice([0.06, 0.08])
    h = w * 0.95
    x, y, i, j = grid(w, h)
    y = y + h / 2
    hole = np.maximum(box(x, y - 0.18 * h, 0.36 * w, 0.18 * h), ell(x, y - 0.36 * h, 0.36 * w, 0.36 * w))
    return (1 - hole) * P.step(0.86 * h - y)


def peaks(t, r):  # mountains with snow on top
    w = r.choice([0.08, 0.11])
    h = w * 0.72
    x, y, i, j = grid(w, h)
    y = y + h / 2
    z = 0.75 * h - y + 0.05 * h * np.sign(np.sin(x / w * 40))
    return tri_up(x, y, w * 0.5, h * 0.96) * np.where(z < 0.12 * h, 1, 0.45)


def volcano(t, r):  # cone with a crater, lava down the side and puffs above
    w = r.choice([0.09, 0.12])
    h = w * 0.95
    x, y, i, j = grid(w, h)
    y = y + h / 2
    cone = P.step(np.minimum(np.minimum(y - 0.02 * h, 0.55 * h - y), 0.46 * w - 0.62 * y - np.abs(x)))
    lava = P.band(x - 0.05 * w * np.sin(y / h * 22), 0.03 * w + 0.02 * w * (1 - y / h)) * (y > 0.2 * h)
    puff = any_of(ell(x, y - 0.67 * h, 0.09 * w, 0.06 * w), ell(x - 0.09 * w, y - 0.78 * h, 0.11 * w, 0.07 * w))
    return np.maximum(cone * (1 - lava), puff * 0.8)


def anchors(t, r):  # port
    s = r.choice([0.055, 0.075])
    x, y, i, j = grid(s * 1.1, s * 1.15)
    x, y = x / s, y / s
    d = np.hypot(x, y + 0.05)
    arc = P.step((0.045 - np.abs(d - 0.3)) * s) * (y < -0.12)
    ring = P.step((0.03 - np.abs(np.hypot(x, y - 0.34) - 0.07)) * s)
    fluke = any_of(
        tri_up((x - 0.3) * s, (y + 0.17) * s, 0.09 * s, 0.13 * s),
        tri_up((x + 0.3) * s, (y + 0.17) * s, 0.09 * s, 0.13 * s),
    )
    return any_of(
        arc,
        ring,
        fluke,
        box(x * s, (y + 0.04) * s, 0.04 * s, 0.31 * s),
        box(x * s, (y - 0.17) * s, 0.17 * s, 0.032 * s),
    )


def sails(t, r):  # sailing boats
    s = r.choice([0.06, 0.08])
    x, y, i, j = grid(s * 1.1, s * 1.1)
    main = tri_up(np.where(x > 0.005 * s, x - 0.02 * s, 9), y + 0.22 * s, 0.33 * s, 0.62 * s)
    jib = tri_up(np.where(x < -0.02 * s, x + 0.03 * s, 9), y + 0.22 * s, 0.24 * s, 0.48 * s)
    hull = P.step(np.minimum(np.minimum(-0.26 * s - y, y + 0.4 * s), 0.38 * s + (y + 0.26 * s) * 0.9 - np.abs(x)))
    return any_of(main, jib * 0.6, hull)


def fishes(t, r):  # fishing town or lake
    s = r.choice([0.05, 0.065])
    x, y, i, j = grid(s, s * 0.6)
    x = np.where(j % 2 > 0, -x, x)
    body = ell(x + 0.05 * s, y, 0.29 * s, 0.14 * s)
    tail = P.step(np.minimum(np.minimum(x - 0.18 * s, 0.4 * s - x), (x - 0.13 * s) * 0.6 - np.abs(y)))
    return (
        np.maximum(body, tail)
        * (1 - ell(x + 0.22 * s, y - 0.03 * s, 0.022 * s, 0.022 * s))
        * (1 - P.band(x + 0.1 * s + 6 * y * y / s, 0.012 * s) * 0.8)
    )


def river(t, r):  # one broad river with its currents, crossing the shirt again and again
    p = r.choice([0.09, 0.13])
    v = C.V + 0.028 * np.sin(C.U * 2 * PI / 0.33) + 0.012 * np.sin(C.U * 2 * PI / 0.14 + 1)
    d = v % p
    return any_of(P.band(d - p * 0.3, p * 0.13), P.band(d - p * 0.52, p * 0.045), P.band(d - p * 0.66, p * 0.02))


def sea(t, r):  # curling breakers
    s = r.choice([0.055, 0.075])
    x, y, i, j = grid(s, s * 0.7)
    d, a = np.hypot(x, y), np.arctan2(y, x)
    spiral = P.band((d / s - (a + PI) / (2 * PI) * 0.17) % 0.17 - 0.085, 0.036) * P.step(0.36 * s - d)
    base = P.band(y + 0.3 * s - 0.03 * s * np.cos(x / s * 2 * PI), 0.028 * s)
    return np.maximum(spiral, base)


def lighthouse(t, r):  # towers and their beams
    s = r.choice([0.09, 0.12])
    x, y, i, j = grid(s, s)
    y = y + s / 2
    tower = P.step(np.minimum(np.minimum(y - 0.05 * s, 0.6 * s - y), 0.1 * s - 0.06 * y - np.abs(x)))
    tower = tower * np.where((y / s * 9) % 1 < 0.5, 1, 0.45)
    lamp = any_of(box(x, y - 0.66 * s, 0.05 * s, 0.045 * s), tri_up(x, y - 0.72 * s, 0.09 * s, 0.08 * s))
    beam = P.step(np.minimum((np.abs(x) - 0.09 * s) * 0.32 - np.abs(y - 0.66 * s), 0.46 * s - np.abs(x))) * 0.5
    return any_of(tower, lamp, beam)


def gothic(t, r):  # rows of pointed windows (cathedral)
    w = r.choice([0.045, 0.06])
    h = w * 1.9
    x, y, i, j = grid(w, h)
    y = y + 0.42 * h

    def lancet(half, top):  # two arcs meeting in a point
        up = np.maximum(y - top, 0)
        return np.where(
            y > 0,
            half
            - np.abs(x)
            - (np.hypot(half * 2, 0) - np.sqrt(np.clip((2 * half) ** 2 - up**2, 0, None)))
            - np.where(up > 1.72 * half, 9, 0),
            -9,
        )

    out, inn = lancet(0.42 * w, 0.42 * h), lancet(0.31 * w, 0.42 * h)
    tracery = any_of(
        P.band(x, 0.03 * w) * (y < 0.45 * h), P.step(0.03 * w - np.abs(np.hypot(x, y - 0.56 * h) - 0.13 * w))
    )
    return np.maximum(P.step(out) * (1 - P.step(inn)), tracery * P.step(inn))


def rosewindow(t, r):  # the round window of a church
    s = r.choice([0.09, 0.12])
    x, y, i, j = grid(s, s * 0.9)
    d, a = np.hypot(x, y) / s, np.arctan2(y, x)
    f = np.abs(((a / (2 * PI) * 12) % 1) - 0.5)
    petal = P.step((0.33 - np.abs(d - 0.25) * 4.2 - f * 0.55) * 0.05)
    return any_of(P.band(d - 0.43, 0.02), P.band(d - 0.37, 0.008), petal, P.band(d - 0.07, 0.022))


def domes(t, r):  # domes and minarets
    s = r.choice([0.08, 0.11])
    x, y, i, j = grid(s, s * 0.95)
    y = y + 0.45 * s
    dome = np.maximum(
        ell(x, y - 0.32 * s, 0.24 * s, 0.24 * s) * (y > 0.3 * s), P.band(x, 0.012 * s) * (y > 0.5 * s) * (y < 0.68 * s)
    )
    hall = box(x, y - 0.16 * s, 0.28 * s, 0.13 * s) * (
        1 - np.maximum(box(x, y - 0.1 * s, 0.07 * s, 0.1 * s), ell(x, y - 0.2 * s, 0.07 * s, 0.07 * s))
    )
    m = np.abs(x) - 0.4 * s
    minaret = any_of(
        box(m, y - 0.33 * s, 0.03 * s, 0.3 * s),
        tri_up(m, y - 0.63 * s, 0.045 * s, 0.15 * s),
        box(m, y - 0.5 * s, 0.05 * s, 0.015 * s),
    )
    return any_of(dome, hall, minaret)


def girih(t, r):  # eight-pointed stars and crosses
    s = r.choice([0.05, 0.07])
    x, y, i, j = grid(s, s, brick=False)
    a, b = np.maximum(np.abs(x), np.abs(y)), (np.abs(x) + np.abs(y)) / np.sqrt(2)
    star = np.minimum(a, b) / s
    return any_of(P.band(star - 0.35, 0.03), P.step((0.2 - star) * s), P.step((np.maximum(a, b) / s - 0.62) * s) * 0.6)


def stepped(t, r):  # stepped pyramids (Andes, Mesoamerica, Nile)
    s = r.choice([0.07, 0.1])
    x, y, i, j = grid(s, s * 0.55)
    n = np.floor((y / s + 0.275) / 0.55 * 5)
    half = (0.48 - 0.095 * n) * s
    return P.step(half - np.abs(x)) * np.where(n % 2 > 0, 0.55, 1) * (np.abs(x) > 0.05 * s)


def pyramids(t, r):  # great pyramids, one face in the light
    w = r.choice([0.09, 0.12])
    x, y, i, j = grid(w, w * 0.62)
    return tri_up(x, y + 0.29 * w, 0.48 * w, 0.56 * w) * np.where(x + (y + 0.29 * w) * 0.25 > 0.1 * w, 0.45, 1)


def rails(t, r):  # railway lines and sleepers
    w = r.choice([0.07, 0.1])
    u, v = P.rot(r.choice([0, 0, 25]))
    x = (u / w - np.floor(u / w) - 0.5) * w
    return any_of(
        P.band(np.abs(x) - 0.17 * w, 0.024 * w),
        P.band((v / (0.17 * w)) % 1 - 0.5, 0.2) * P.step(0.27 * w - np.abs(x)) * 0.7,
    )


def hammers(t, r):  # crossed miners' hammers
    s = r.choice([0.055, 0.075])
    x, y, i, j = grid(s, s)
    m = 0
    for g in (45, -45):
        c, q = np.cos(np.radians(g)), np.sin(np.radians(g))
        a, b = x * c + y * q, -x * q + y * c
        a = a * (1 if g > 0 else -1)
        m = np.maximum(m, any_of(box(a, b, 0.42 * s, 0.032 * s), box(a - 0.3 * s, b, 0.06 * s, 0.15 * s)))
    return m


def derricks(t, r):  # oil towers
    s = r.choice([0.07, 0.095])
    x, y, i, j = grid(s * 0.75, s)
    y = y + 0.45 * s
    half = 0.24 * s * (1 - y / (0.95 * s)) + 0.02 * s
    n = (y / (0.17 * s)) % 1
    legs = P.band(np.abs(x) - half, 0.018 * s)
    brace = np.minimum(np.abs(x / half - (2 * n - 1)), np.abs(x / half + (2 * n - 1))) < 0.16
    return (
        any_of(legs, brace * (np.abs(x) < half), P.band(n - 0.03, 0.06) * (np.abs(x) < half)) * (y > 0) * (y < 0.86 * s)
    )


def gears(t, r):  # factories
    s = r.choice([0.065, 0.09])
    x, y, i, j = grid(s, s * 0.88)
    d, a = np.hypot(x, y) / s, np.arctan2(y, x) + (i + j) * 0.3
    rim = 0.33 + 0.055 * np.tanh(6 * np.sin(a * 10))
    return P.step((rim - d) * s) * (1 - P.step((0.21 - d) * s)) + P.step((0.1 - d) * s)


def wheat(t, r):  # ears of wheat
    s = r.choice([0.07, 0.09])
    x, y, i, j = grid(s * 0.55, s)
    m = P.band(x, 0.012 * s) * (y < 0.1 * s) * (y > -0.48 * s)
    ax = np.abs(x)
    for k in range(5):
        m = np.maximum(m, ell(ax - 0.075 * s, y - (-0.12 + 0.12 * k) * s, 0.035 * s, 0.085 * s, -32))
    return np.maximum(m, ell(x, y - 0.45 * s, 0.03 * s, 0.07 * s))


def beans(t, r):  # coffee or cocoa beans
    s = r.choice([0.032, 0.044])
    x, y, i, j = grid(s, s)
    a = P.hash2(i, j, 4) * PI
    x, y = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    return ell(x, y, 0.42 * s, 0.29 * s) * (1 - P.band(y - 0.07 * s * np.sin(x / s * 7), 0.035 * s))


def grapes(t, r):  # vineyards
    s = r.choice([0.065, 0.085])
    x, y, i, j = grid(s * 0.85, s)
    m = 0
    for k, n in enumerate((4, 3, 2, 1)):
        for q in range(n):
            m = np.maximum(m, ell(x - (q - (n - 1) / 2) * 0.155 * s, y - (0.12 - 0.14 * k) * s, 0.072 * s, 0.072 * s))
    leaf = any_of(
        ell(x - 0.12 * s, y - 0.33 * s, 0.14 * s, 0.07 * s, 25),
        ell(x + 0.12 * s, y - 0.33 * s, 0.14 * s, 0.07 * s, -25),
    )
    return np.maximum(m, leaf * 0.65)


def pines(t, r):  # forest
    s = r.choice([0.06, 0.08])
    x, y, i, j = grid(s * 0.7, s)
    y = y + 0.46 * s
    m = box(x, y - 0.06 * s, 0.03 * s, 0.07 * s)
    for k, (h, b) in enumerate(((0.12, 0.27), (0.33, 0.21), (0.54, 0.15))):
        m = np.maximum(m, tri_up(x, y - h * s, b * s, 0.36 * s))
    return m * np.where((i + j) % 2 > 0, 0.55, 1)


def dunes(t, r):  # desert
    p = 0.1
    s = int(r.integers(99))
    m = np.zeros_like(C.U)
    for k in range(10):
        x = C.U / 0.36 + 0.37 * k + 0.1 * P.hash2(k, 1, s)
        f = x - np.floor(x)
        top = 1.66 - k * 0.085 + 0.055 * np.where(f < 0.68, f / 0.68, (1 - f) / 0.32) ** 1.4
        m = np.where(C.V < top, np.clip(1 - (top - C.V) / p, 0, 1) ** 1.3, m)
    return m


def falls(t, r):  # waterfall: falling threads with foam
    w = r.choice([0.011, 0.015])
    i = np.floor(C.U / w)
    x = np.abs(C.U / w - i - 0.5)
    L = 0.1 + 0.16 * P.hash2(i, 1, 2)
    y = (C.V / L + P.hash2(i, 2, 5)) % 1
    return P.step((0.42 * np.sqrt(np.clip(1 - y, 0, 1)) - x) * w) * (0.35 + 0.65 * (1 - y))


def windmills(t, r):
    s = r.choice([0.075, 0.1])
    x, y, i, j = grid(s, s)
    body = P.step(np.minimum(np.minimum(y + 0.45 * s, 0.05 * s - y), 0.1 * s - 0.2 * (y + 0.1 * s) - np.abs(x)))
    m = body * 0.6
    for g in (25, 115):
        m = np.maximum(m, box(x, y - 0.1 * s, 0.38 * s, 0.045 * s, g))
    return m


def sun(t, r):  # suns with straight and wavy rays (beaches, Andes)
    s = r.choice([0.08, 0.11])
    x, y, i, j = grid(s, s)
    d, a = np.hypot(x, y) / s, np.arctan2(y, x)
    ray = np.abs(((a / (2 * PI) * 16) % 1) - 0.5)
    long = np.where(np.floor(a / (2 * PI) * 16) % 2 > 0, 0.45, 0.37)
    return any_of(
        P.step((0.17 - d) * s), P.step((0.3 * (1 - (d - 0.2) / (long - 0.2)) - ray) * 0.03) * (d > 0.21) * (d < long)
    )


def towers(t, r):  # a big city: skyscrapers, row over row
    p = 0.12
    j = np.floor(C.V / p)
    w = 0.021
    i = np.floor(C.U / w + 0.5 * (j % 2))
    x = C.U / w + 0.5 * (j % 2) - i - 0.5
    y = C.V / p - j
    h = 0.35 + 0.55 * P.hash2(i, j, 7)
    win = (np.abs((x * 3) % 1 - 0.5) < 0.28) & (np.abs((y * 13) % 1 - 0.5) < 0.28) & (y < h - 0.04)
    return (y < h) * (np.abs(x) < 0.45) * np.where(win, 0.35, 1)


def columns(t, r):  # ancient ruins: columns with capital and base
    w = r.choice([0.045, 0.06])
    h = w * 2.1
    x, y, i, j = grid(w, h)
    y = y / h + 0.5
    shaft = P.step((0.26 - np.abs(x) / w) * w) * (y > 0.14) * (y < 0.8) * (np.abs((x / w * 9) % 1 - 0.5) < 0.36)
    cap = P.step((0.38 - np.abs(x) / w) * w) * (((y > 0.82) & (y < 0.9)) | ((y > 0.05) & (y < 0.12)))
    return np.maximum(shaft, cap)


def bolts_power(t, r):  # hydroelectric dam: energy
    s = r.choice([0.055, 0.07])
    x, y, i, j = grid(s * 0.8, s)
    y = y / s
    c = np.where(y > 0, 0.16 * (y - 0.0) + 0.05, 0.16 * y - 0.05) * s
    half = np.where(y > 0, 0.11, 0.13 * (1 + y / 0.45)) * s
    return P.step(half - np.abs(x - c)) * (np.abs(y) < 0.45)


CITY = {
    f.__name__: f
    for f in (
        castle,
        suspension,
        arches,
        peaks,
        volcano,
        anchors,
        sails,
        fishes,
        river,
        sea,
        lighthouse,
        gothic,
        rosewindow,
        domes,
        girih,
        stepped,
        pyramids,
        rails,
        hammers,
        derricks,
        gears,
        wheat,
        beans,
        grapes,
        pines,
        dunes,
        falls,
        windmills,
        sun,
        towers,
        columns,
        bolts_power,
    )
}


# ---------------------------------------------------------------- the first ones, drawn as lines


def _grain(x, y, scale, seed=0, octaves=3):
    """smooth value noise in [-1, 1] of world coordinates (metres)"""
    rng = np.random.default_rng(seed)
    out = np.zeros_like(x)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        n = 64
        grid = rng.uniform(-1, 1, (n, n)).astype(np.float32)
        s = scale / 2**o
        gx, gy = (x / s) % (n - 1), (y / s) % (n - 1)
        out += amp * ndimage.map_coordinates(grid, [gy, gx], order=3, mode="wrap")
        tot += amp
        amp *= 0.5
    return out / tot


def line(d, width):
    """1 on a line at distance d (same units), soft edge"""
    return np.clip(1 - np.abs(d) / width, 0, 1)


def _m_contours():  # open-pit mine: topographic contour lines (Bor)
    r = np.hypot(C.X - 0.05, (C.Y - 1.15) * 1.3) + 0.03 * _grain(C.X, C.Y, 0.12, 3)
    per = 0.022
    return line((r % per) - per / 2, 0.0022) * 2 - 0.3


def _m_arches():  # bridge arches over the river (Zrenjanin)
    w, h = 0.07, 0.05
    u, v = C.X % w - w / 2, C.Y % h
    arch = np.hypot(u / (w / 2), v / (h * 0.85))
    pier = line(np.abs(u) - w / 2, 0.003)
    return np.maximum(line(arch - 1, 0.035), pier * (v < h * 0.5)) * 2 - 0.4


def _m_masonry():  # fortress stone walls (Niš)
    bh = 0.026
    row = np.floor(C.Y / bh)
    bw = bh * 1.9
    off = (row % 2) * bw / 2 + 0.006 * _grain(row * 0.1, row * 0.1, 1, 5, 1)
    u = (C.X + off) % bw
    v = C.Y % bh
    j = np.minimum(line(u, 0.0015) + line(u - bw, 0.0015), 1)
    j = np.maximum(j, line(v, 0.0015) + line(v - bh, 0.0015))
    stone = 0.35 * _grain(C.X + row, C.Y, 0.02, 7, 2)
    return np.clip(j * 1.6 + stone, -1, 1)


def _m_mosaic():  # Roman mosaic tesserae and a meander band (Felix Romuliana, Zaječar)
    t = 0.0085
    u, v = C.X % t, C.Y % t
    grout = np.maximum(line(u, 0.0008), line(v, 0.0008))
    tone = _grain(np.floor(C.X / t) * 0.37, np.floor(C.Y / t) * 0.53, 1.0, 11, 1)
    # meander (Greek key) bands every 0.16 m
    k = t * 2
    bu, bv = np.floor(C.X / k) % 4, np.floor((C.Y % 0.16) / k)
    key = ((bv == 0) | (bv == 3) | ((bu == 0) & (bv < 3)) | ((bu == 2) & (bv > 0))) & ((C.Y % 0.16) < 4 * k)
    return np.clip(0.35 * tone + 0.9 * key - 0.8 * grout, -1, 1)


def _m_waves():  # the Danube in the gorge (Kladovo)
    a = 0.012
    per = 0.018
    v = C.Y + a * np.sin(C.X * 2 * np.pi / 0.12 + 0.6 * _grain(C.X, C.Y, 0.15, 13))
    return line((v % per) - per / 2, 0.0025) * 2 - 0.3


def _m_woodgrain():  # Šumadija, the land of forests: oak wood grain
    n = _grain(C.X, C.Y * 0.25, 0.08, 17)
    v = C.X + 0.05 * n
    per = 0.012
    return line((v % per) - per / 2, 0.0018) * 1.6 + 0.3 * _grain(C.X, C.Y, 0.01, 19, 1)


def _m_scales():  # hop cone scales (Apatin brewery)
    r = 0.022
    row = np.floor(C.Y / (r * 0.75))
    u = (C.X + (row % 2) * r) % (2 * r) - r
    v = C.Y % (r * 0.75)
    d = np.hypot(u, v)
    return line(d - r, 0.0025) * 2 - 0.3


def _m_star_fort():  # Petrovaradin's star fortress outlines (Novi Sad)
    c = 0.11
    u, v = C.X % c - c / 2, C.Y % c - c / 2
    ang = np.arctan2(v, u)
    r = np.hypot(u, v)
    star = c * (0.30 + 0.09 * np.cos(5 * ang))
    return np.maximum(line(r - star, 0.0025), line(r - star * 0.62, 0.0015)) * 2 - 0.3


def _flat(f):
    def motif(t, r):
        m = f()
        return np.clip(m / (np.abs(m).max() + 1e-6) * 1.8, 0, 1)

    return motif


OLD = {
    f.__name__[3:]: _flat(f)
    for f in (_m_contours, _m_arches, _m_masonry, _m_mosaic, _m_waves, _m_woodgrain, _m_scales, _m_star_fort)
}
