"""Prints drawn stroke by stroke on a flat sheet of cloth, as the ones of real shirts are: branches, roses, vines,
scattered triangles. Shapes, sizes and distances are measured on the textures of real kits; nothing of theirs is
copied into the program. Like the others (prints.py) each takes (team, r) and returns a mask 0..1."""

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

from flkm.fantasy import cloth as C

MM = 1 / 1279  # one texel of the game's texture, in metres: what is measured on a real kit is in texels
LEFT, RIGHT, LOW, HIGH = -0.85, 0.85, 0.85, 1.90  # what the sheet covers of the flat cloth
FINE = 2 / MM  # pixels per metre


class Sheet:
    """a flat sheet to draw on in metres (across, up)"""

    def __init__(self):
        self.im = Image.new("L", (int((RIGHT - LEFT) * FINE), int((HIGH - LOW) * FINE)))
        self.d = ImageDraw.Draw(self.im)

    def at(self, points):
        return [((u - LEFT) * FINE, (HIGH - v) * FINE) for u, v in points]

    def poly(self, points, value=255, edge=None, wide=0.0):
        p = self.at(points)
        self.d.polygon(p, fill=value)
        if edge is not None:
            self.d.line([*p, p[0]], fill=edge, width=max(1, round(wide * FINE)), joint="curve")

    def line(self, points, wide, value=255):
        """a stroke through the points; wide: one width, or one for each point"""
        p = self.at(points)
        w = np.broadcast_to(wide, len(p)) * FINE
        for a, b, wa, wb in zip(p, p[1:], w, w[1:], strict=False):
            self.d.line([a, b], fill=value, width=max(1, round((wa + wb) / 2)))
        for (x, y), q in zip(p, w / 2, strict=True):
            if q > 1:
                self.d.ellipse([x - q, y - q, x + q, y + q], fill=value)

    def sample(self, order=1):
        x, y = (C.U - LEFT) * FINE, (HIGH - C.V) * FINE
        return ndimage.map_coordinates(np.asarray(self.im), [y, x], order=order, output=np.float32)

    def mask(self):
        return self.sample() / 255


def _spots(r, step, jitter=0.35):
    """points about step apart all over the sheet, out of line"""
    n, m = int((RIGHT - LEFT) / step) + 2, int((HIGH - LOW) / step) + 2
    i, j = np.meshgrid(np.arange(n), np.arange(m))
    p = np.stack([LEFT + (i + 0.5 * (j % 2)) * step, LOW + j * step], -1).reshape(-1, 2)
    return p + r.uniform(-jitter, jitter, p.shape) * step


def _turn(points, a, at=(0, 0), s=1.0):
    p = np.asarray(points, float) * s
    c, n = np.cos(a), np.sin(a)
    return np.stack([p[:, 0] * c - p[:, 1] * n + at[0], p[:, 0] * n + p[:, 1] * c + at[1]], 1)


def lasers(t, r):  # long beams of light that turn and cross, some of the fields between them a little lighter
    s, glow = Sheet(), Sheet()
    for u, v in _spots(r, 200 * MM, 0.5):
        p, a = [(u, v)], r.uniform(0, 2 * np.pi)
        for _ in range(int(r.integers(2, 4))):
            q = r.uniform(240, 460) * MM
            p.append((p[-1][0] + q * np.cos(a), p[-1][1] + q * np.sin(a)))
            a += r.choice([-1, 1]) * r.uniform(0.7, 1.9)
        if r.random() < 0.25:
            glow.poly(p[:3], 45)
        s.line(p, 3 * MM)
        glow.line(p, 9 * MM, 110)
    glow.im = glow.im.filter(ImageFilter.GaussianBlur(5))
    return np.maximum(s.mask(), glow.mask())


def strokes(t, r):  # clubs and drops of paint that follow a current
    s = Sheet()
    free = np.ones((int((HIGH - LOW) / 0.006) + 1, int((RIGHT - LEFT) / 0.006) + 1), bool)
    f = r.uniform(0, 2 * np.pi, 4)
    spots = _spots(r, 19 * MM, 0.5)
    for u, v in spots[r.permutation(len(spots))]:
        long = r.uniform(45, 120) if r.random() < 0.6 else r.uniform(4, 18)
        p = [(u, v)]
        for _ in range(int(long / 7)):
            x, y = p[-1]
            a = 1.3 * np.sin(6 * x + f[0]) + 1.1 * np.sin(7 * y + f[1]) + 0.6 * np.sin(11 * (x + y) + f[2]) + f[3]
            p.append((x + 7 * MM * np.cos(a), y + 7 * MM * np.sin(a)))
        cell = [
            (
                int(np.clip((y - LOW) / 0.006, 0, free.shape[0] - 1)),
                int(np.clip((x - LEFT) / 0.006, 0, free.shape[1] - 1)),
            )
            for x, y in p
        ]
        if not all(free[c] for c in cell):
            continue
        for i, j in cell:
            free[max(i - 2, 0) : i + 3, max(j - 2, 0) : j + 3] = False
        q = np.linspace(0, 1, len(p)) if len(p) > 1 else np.array([0.7])
        s.line(p, (3 + 12 * q**0.7) * MM * r.uniform(0.8, 1.2))  # thin at one end, round at the other
        if len(p) == 1:
            s.line([p[0], (p[0][0] + 5 * MM, p[0][1] + 3 * MM)], r.uniform(8, 18) * MM)
    return s.mask()


def veins(t, r):  # lightning that leaves the chest upwards and downwards and branches as it goes
    s = Sheet()
    roots = [
        (r.uniform(-25, 25) * MM, 1.25, d * np.pi / 2 + a, 15) for d in (-1, 1) for a in np.linspace(-0.85, 0.85, 7)
    ]
    for u in np.arange(LEFT, RIGHT, 105 * MM):  # the sides, the sleeves
        if abs(u) > 0.13:
            roots += [(u + r.uniform(-30, 30) * MM, 1.9, -np.pi / 2, 9), (u, 1.2, -np.pi / 2, 8)]
    while roots:
        u, v, a, w = roots.pop()
        p, wide, home = [(u, v)], [w], a
        while w > 1.2 and len(p) < 70:
            a += r.normal(0, 0.5) + 0.35 * (home - a)
            q = r.uniform(9, 22) * MM
            p.append((p[-1][0] + q * np.cos(a), p[-1][1] + q * np.sin(a)))
            w *= r.uniform(0.93, 0.995)
            wide.append(w * r.uniform(0.6, 1.35))
            if w > 2.5 and r.random() < 0.14:
                roots.append((*p[-1], home + r.choice([-1, 1]) * r.uniform(0.35, 0.9), w * r.uniform(0.45, 0.75)))
        s.line(p, np.array(wide) * MM)
    return s.mask()


def linocut(t, r):  # large sharp pieces, each with its own filling: solid, stripes, checks, dots; cloth between them
    s = Sheet()
    for u, v in _spots(r, 118 * MM, 0.45):
        n, a = r.choice([3, 3, 4]), r.uniform(0, 2 * np.pi)
        at = a + np.sort(r.uniform(-0.45, 0.45, n) + np.arange(n) * 2 * np.pi / n)
        far = r.uniform(55, 125, n) * MM
        s.poly(list(zip(u + far * np.cos(at), v + far * np.sin(at), strict=True)), int(r.integers(1, 7)))
    k = np.round(s.sample(0)).astype(int)
    a = r.uniform(0.1, 0.5)
    slant = C.V * np.cos(a) + C.U * np.sin(a)
    x, y = C.U / MM, C.V / MM
    fill = [
        0 * x,
        0 * x + 1,
        0 * x + 1,
        x % 10 < 5,
        slant / MM % 13 < 6.5,
        (np.floor(x / 5) + np.floor(y / 5)) % 2,
        (x % 13 < 8) & (y % 13 < 8),
    ]
    return np.choose(k, fill).astype(np.float32)


def _rose(s, at, size, turn, r):
    """petals drawn from the outside in, each over the one before: a light rim, darker towards the heart"""
    for far, n in ((1.0, 6), (0.82, 5), (0.64, 5), (0.45, 4), (0.27, 3)):
        turn += 0.6
        for k in range(n):
            a, half = turn + 2 * np.pi * k / n + r.uniform(-0.12, 0.12), np.pi / n * r.uniform(1.2, 1.5)
            q = np.linspace(-1, 1, 15)
            for depth, tone in ((1.0, 235), (0.93, 125), (0.84, 80), (0.72, 35)):
                edge = far * depth * (1 - 0.30 * np.abs(q) ** 3 + 0.04 * np.cos(q * 7 + k))
                rim = np.stack([edge * np.cos(a + q * half), edge * np.sin(a + q * half)], 1)
                s.poly(_turn(np.concatenate([rim, [[0, 0]]]), 0, at, size), tone)


def _leaf(s, at, a, size):
    q = np.linspace(0, 1, 9)
    w = 0.32 * np.sin(np.pi * q**0.8)
    s.poly(_turn(np.concatenate([np.stack([q, w], 1), np.stack([q, -w], 1)[::-1]]), a, at, size), 75, 255, 2.6 * MM)
    s.line(_turn([(0, 0), (1, 0)], a, at, size), 2 * MM)
    for i in (2, 4, 5):
        for d in (-1, 1):
            s.line(_turn([(q[i] - 0.05, 0), (q[i] + 0.14, d * w[i] * 0.8)], a, at, size), 1.5 * MM, 190)


def roses(t, r):  # an engraving: roses in line, leaves on their stems
    s, big = Sheet(), r.choice([62, 74]) * MM
    spots = _spots(r, big * 2.75, 0.14)
    for u, v in spots:
        for a in r.uniform(0, 2 * np.pi) + np.arange(3) * 2 * np.pi / 3 + r.uniform(-0.3, 0.3, 3):
            q = np.linspace(0.7, 2.1, 8) * big
            p = np.stack([u + q * np.cos(a + q * 3), v + q * np.sin(a + q * 3)], 1)
            s.line(p, 3 * MM)
            for i in (3, 5, 7):
                for d in (-0.8, 0.8) if i < 7 else (0,):
                    _leaf(s, p[i], a + q[i] * 3 + d, r.uniform(38, 50) * MM)
    for u, v in spots:
        _rose(s, (u, v), big * r.uniform(0.85, 1.1), r.uniform(0, 6), r)
    return s.mask()


def splinters(t, r):  # a shattered pane: triangles of every size, thrown about
    s = Sheet()
    for u, v in _spots(r, 39 * MM, 0.6):
        size = r.choice([9, 14, 24, 42], p=[0.3, 0.3, 0.22, 0.18]) * MM * r.uniform(0.8, 1.25)
        a = r.uniform(0, 2 * np.pi) + np.arange(3) * 2 * np.pi / 3 + r.uniform(-0.5, 0.5, 3)
        far = size * r.uniform(0.7, 1.15, 3)
        s.poly(list(zip(u + far * np.cos(a), v + far * np.sin(a), strict=True)))
    return s.mask()


def flashes(t, r):  # a sharp black flash again and again, its light beside it and a long thin trail
    s, side = Sheet(), r.choice([-1, 1])
    dark = [(0, 0), (40, 38), (34, 14), (52, 82), (12, 34), (10, 66)]
    light = [(36, 14), (90, 108), (56, 86), (46, 62)]
    for j in range(int((HIGH - LOW) / (145 * MM)) + 3):
        for i in range(int((RIGHT - LEFT) / (150 * MM)) + 3):
            u, v = LEFT + (i - 1) * 150 * MM, HIGH + 90 * MM - (j * 145 - (i % 19) * 8) * MM
            a, b, trail, shine = (
                [(side * (u + x * MM), v - y * MM) for x, y in q]
                for q in (dark, light, [(66, -10), (150, 230)], [(-22, 6), (0, 0), (10, 66), (-2, 52)])
            )
            s.line(trail, 2.5 * MM, 95)
            s.poly(shine, 50)
            s.poly(b, 125)
            s.poly(a)
    return s.mask()


def vines(t, r):  # black scrolls: stems that curl round a bud, with leaves of three points; none crosses another
    s = Sheet()
    taken = np.zeros((int((HIGH - LOW) / 0.008) + 1, int((RIGHT - LEFT) / 0.008) + 1), bool)

    def cells(p):
        p = np.asarray(p)
        i = np.clip((p[:, 1] - LOW) / 0.008, 0, taken.shape[0] - 1).astype(int)
        return i, np.clip((p[:, 0] - LEFT) / 0.008, 0, taken.shape[1] - 1).astype(int)

    def stem(u, v, a, side, long, w, twist):
        n = int(long / 6)
        q = np.arange(n) / n
        at = a + side * np.cumsum(0.024 + twist * 1.5 * q**3)
        p = np.array([u, v]) + np.stack([np.cumsum(np.cos(at)), np.cumsum(np.sin(at))], 1) * 6 * MM
        if taken[cells(p[8:])].mean() > 0.12:
            return None
        s.line(p, w * (1 - 0.55 * q) * MM)
        s.line([p[-1], p[-1] + [2 * MM, 0]], 15 * MM)
        for i in range(n // 5, 2 * n // 3, 9):  # leaves on the outer side
            size = r.uniform(36, 58) * MM
            for d, k in ((0.25, 0.75), (0.75, 1.0), (1.35, 0.7)):
                leaf = [(0, -0.10), (0.5, -0.20), (1, 0.08), (0.5, 0.13), (0, 0.10)]
                s.poly(_turn([(x, -side * y) for x, y in leaf], at[i] - side * d, p[i], size * k))
        i, j = cells(p)
        for di in range(-2, 3):
            for dj in range(-2, 3):
                taken[np.clip(i + di, 0, taken.shape[0] - 1), np.clip(j + dj, 0, taken.shape[1] - 1)] = True
        return p, at

    spots = _spots(r, 62 * MM, 0.5)
    for u, v in spots[r.permutation(len(spots))]:
        side = r.choice([-1, 1])
        main = stem(u, v, np.pi / 2 + r.uniform(-1.2, 1.2), side, r.uniform(330, 480), 13, 0.16)
        if main is not None:
            p, at = main
            for i in (6, 16, 28):  # what branches off, to the other side
                stem(*p[i], at[i] - side * 0.7, -side, r.uniform(170, 300), 10, 0.24)
    return s.mask()


def star_field(t, r):  # five-pointed stars of every size, some faint, thrown on the cloth
    s = Sheet()
    a = np.pi / 2 + np.arange(10) * np.pi / 5
    star = np.stack([np.cos(a), np.sin(a)], 1) * np.where(np.arange(10) % 2, 0.42, 1)[:, None]
    for at in _spots(r, 58 * MM, 0.55):
        size = r.choice([14, 20, 28, 52], p=[0.35, 0.35, 0.22, 0.08]) * MM * r.uniform(0.85, 1.15)
        s.poly(_turn(star, r.uniform(-0.25, 0.25), at, size), int(r.choice([95, 170, 255])))
    return s.mask()


def sticks(t, r):  # spillikins: long thin sticks that fell on each other, a thick one among them
    s = Sheet()
    for i, (u, v) in enumerate(_spots(r, 47 * MM, 0.6)):
        thick = i % 3 == 0
        a = r.normal(np.pi / 2, 0.22) if thick else r.uniform(0, np.pi)
        d = np.array([np.cos(a), np.sin(a)]) * (r.uniform(28, 48) if thick else r.uniform(45, 120)) * MM
        s.line([(u - d[0], v - d[1]), (u + d[0], v + d[1])], np.array([9, 6] if thick else [2.6, 2.6]) * MM)
    return s.mask()


def cut_paper(t, r):  # broad short strokes of a dry brush all over: the first colour shows where they miss
    s = Sheet()
    s.d.rectangle([0, 0, *s.im.size], fill=255)
    for at in _spots(r, 46 * MM, 0.35):
        long, half = r.uniform(33, 50), r.uniform(15, 22)
        q = np.linspace(-1, 1, 14)
        top = np.stack([q * long, half * (1 - 0.2 * q**2) + r.normal(0, 0.9, 14)], 1)
        end = np.stack([long + r.uniform(-9, 7, 7), np.linspace(half, -half, 9)[1:-1]], 1)  # the bristles
        low = np.stack([-q * long, -half * (1 - 0.2 * q**2) + r.normal(0, 0.9, 14)], 1)
        s.poly(_turn(np.concatenate([top, end, low, -end]), r.uniform(0, np.pi), at, MM), 0)
    return s.mask()
