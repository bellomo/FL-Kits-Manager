"""More drawings for the town's motif (motifs.py has one for each), so that two castles are not the same castle, and
the motifs of one land only (the koru of New Zealand, the yurt of the steppe).

Each is drawn on a small tile, 100 wide and y going down, laid on the cloth in staggered rows. VARIANTS[motif][name] and
LOCAL[name] take (team, r) and return a mask 0..1, like those of motifs.py; the drawing of motifs.py or prints.py is
called FIRST. choose() says which one suits a place, and leaves out those its league already has; FITS says where each
belongs. A motif without a drawing (the kits made before) keeps the first."""

import functools
import re

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from flkm.fantasy import cloth as C
from flkm.fantasy.tables import region_of

FIRST = "first"
VARIANTS: dict[str, dict] = {}
LOCAL: dict[str, object] = {}
WHERE: dict[str, tuple[str, str]] = {}  # motif of one land -> (its countries and regions, what it is)
Q = 6  # pixels for a unit of the tile, before it is made small


class Pen:
    """shapes on the tile; v: how strong (1 the second colour, 0 the cloth). What leaves one side comes back on the
    other"""

    def __init__(self, high):
        self.im = Image.new("L", (100 * Q, round(high * Q)), 0)
        self.d = ImageDraw.Draw(self.im)

    def p(self, pts, v=1.0):
        for o in (-100, 0, 100):
            self.d.polygon([((x + o) * Q, y * Q) for x, y in pts], fill=round(255 * v))

    def e(self, x, y, a, b=None, v=1.0, deg=0):
        t = np.linspace(0, 2 * np.pi, 72)
        b, c, s = b or a, np.cos(np.radians(deg)), np.sin(np.radians(deg))
        self.p([(x + a * np.cos(k) * c - b * np.sin(k) * s, y + a * np.cos(k) * s + b * np.sin(k) * c) for k in t], v)

    def b(self, x0, y0, x1, y1, v=1.0):
        self.p([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], v)

    def line(self, pts, w=4, v=1.0):  # a line with round ends
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            n = np.hypot(x1 - x0, y1 - y0) or 1
            a, b = (y1 - y0) / n * w / 2, (x0 - x1) / n * w / 2
            self.p([(x0 + a, y0 + b), (x1 + a, y1 + b), (x1 - a, y1 - b), (x0 - a, y0 - b)], v)
        for x, y in pts:
            self.e(x, y, w / 2, v=v)

    def c(self, f, w=4, v=1.0, n=40, t=(0, 1)):  # a curve: f(t) -> x, y
        self.line([f(k) for k in np.linspace(*t, n)], w, v)

    def arc(self, x, y, r, a0, a1, w=4, v=1.0, ry=None):  # degrees, 0 right, 90 up
        self.c(lambda k: (x + r * np.cos(np.radians(k)), y - (ry or r) * np.sin(np.radians(k))), w, v, t=(a0, a1))

    def pie(self, x, y, r, a0, a1, v=1.0, ry=None):
        k = np.radians(np.linspace(a0, a1, 40))
        self.p([(x, y), *zip(x + r * np.cos(k), y - (ry or r) * np.sin(k))], v)

    def leaf(self, x, y, long, wide, deg, v=1.0):  # a pointed leaf from x, y, deg 0 right, 90 up
        k, a = np.linspace(0, 1, 24), np.radians(deg)
        q = wide / 2 * np.sin(np.pi * k)
        up, dn = [(long * t, h) for t, h in zip(k, q)], [(long * t, -h) for t, h in zip(k, q)][::-1]
        self.p([(x + m * np.cos(a) - n * np.sin(a), y - m * np.sin(a) - n * np.cos(a)) for m, n in up + dn], v)


@functools.lru_cache(maxsize=400)
def tile(draw, high, px):
    pen = Pen(high)
    draw(pen)
    a = np.asarray(pen.im.resize((px, max(1, round(px * high / 100))), Image.BOX), np.float32) / 255
    return a


def laid(draw, w, h, brick, flip):
    """the drawing as a print: a tile w metres wide, h times as high, each row moved by brick of a tile"""

    def f(t, r):
        s = w * r.choice([0.9, 1.0, 1.15])
        a = tile(draw, 100 * h, max(24, round(s * C.PX)))
        j = np.floor(C.V / (s * h))
        u = C.U / s + brick * (j % 2) + 0.5  # the middle of a tile on the middle of the shirt
        i = np.floor(u)
        x, y = u - i, 1 - (C.V / (s * h) - j)
        if flip:  # every other one looks the other way
            x = np.where((i + j) % 2 > 0, 1 - x, x)
        n, m = a.shape
        at = [y * n - 0.5, x * m - 0.5]
        return ndimage.map_coordinates(a, at, order=1, mode="nearest" if flip else "grid-wrap").astype(np.float32)

    return f


def of(kind, name, w=0.09, h=1.0, brick=0.5, flip=False, about=""):
    """another drawing of a motif; about: what it shows"""

    def add(draw):
        VARIANTS.setdefault(kind, {})[name] = laid(draw, w, h, brick, flip)
        return draw

    return add


def land(name, where, about, w=0.09, h=1.0, brick=0.5, flip=False):
    """a motif of one land; where: countries (NZ) and regions (oceania)"""

    def add(draw):
        LOCAL[name] = laid(draw, w, h, brick, flip)
        WHERE[name] = where, about
        return draw

    return add


sin, cos, pi = np.sin, np.cos, np.pi


def star(x, y, n, r1, r2, turn=90):
    k = np.radians(turn) + np.arange(2 * n) * pi / n
    r = np.where(np.arange(2 * n) % 2, r2, r1)
    return list(zip(x + r * cos(k), y - r * sin(k)))


# ---- peaks
@of("peaks", "hills", 0.12, 0.55, about="green rounded hills, no snow")
def _(d):
    d.e(50, 62, 52, 44, 0.45)
    d.e(0, 66, 40, 36, 1)
    d.arc(50, 62, 40, 35, 145, 2.5, 0, 33)
    d.b(0, 53, 100, 55, 0)


@of("peaks", "cone", 0.13, 0.55, about="grassy volcanic cone with a crater (Auckland)")
def _(d):
    d.p([(4, 50), (34, 16), (40, 14), (50, 20), (60, 14), (66, 16), (96, 50)])
    for k in (26, 34, 42):
        d.line([(50 - (k - 6), k), (50 + (k - 6) * 0.55, k - 2)], 2, 0)


@of("peaks", "stacks", 0.12, 0.8, about="rock stacks standing in the sea")
def _(d):
    d.p([(20, 58), (26, 22), (33, 10), (40, 26), (46, 58)])
    d.p([(50, 58), (54, 36), (62, 28), (70, 58)], 0.6)
    d.p([(74, 58), (79, 44), (84, 58)])
    for y in (62, 69):
        d.c(lambda t: (t * 100, y + 2 * sin(t * 6 * pi)), 2.6, 0.8)


@of("peaks", "jebel", 0.13, 0.5, about="table mountains and lone rocks of dry plains")
def _(d):
    d.p([(8, 44), (20, 14), (62, 14), (74, 44)])
    d.p([(66, 44), (78, 28), (90, 28), (98, 44)], 0.55)
    for x in (28, 38, 48, 57):
        d.line([(x, 22), (x - 2 + (x - 41) * 0.15, 38)], 2, 0)


@of("peaks", "ridges", 0.16, 0.5, 0.35, about="a chain of ridges, one behind the other")
def _(d):
    d.p([(0, 40), (14, 14), (26, 27), (44, 5), (60, 25), (74, 12), (88, 28), (100, 40), (100, 50), (0, 50)], 0.4)
    d.p([(0, 40), (18, 28), (36, 37), (54, 22), (76, 38), (90, 30), (100, 40), (100, 47), (0, 47)], 1)
    d.b(0, 46, 100, 50, 0)


@of("peaks", "horn", 0.11, 0.95, about="one steep Alpine horn, a face in the light")
def _(d):
    d.p([(12, 84), (52, 8), (88, 84)], 0.4)
    d.p([(52, 8), (42, 40), (54, 58), (44, 84), (12, 84)], 1)
    d.p([(52, 8), (60, 38), (56, 30)], 1)


# ---- river / sea
@of("river", "meander", 0.13, 1.0, 0, about="a river winding down the shirt")
def _(d):
    def bed(x):
        return lambda t: (x + 22 * sin(t * 1.2 * 2 * pi), t * 120 - 10)

    d.c(bed(50), 20)
    d.c(bed(50), 3, 0)
    d.c(bed(78), 3, 0.7)


@of("river", "braid", 0.13, 1.0, 0, about="a braided river: channels that part and meet round islands")
def _(d):
    for turn, w in ((0, 8), (pi, 5)):
        d.c(lambda t: (50 + 24 * sin(t * 1.2 * 2 * pi + turn), t * 120 - 10), w)
    d.c(lambda t: (50 + 8 * sin(t * 1.2 * 2 * pi + 1), t * 120 - 10), 2.6, 0.6)


@of("river", "ripples", 0.09, 0.5, about="short ripples on calm water")
def _(d):
    d.c(lambda t: (12 + 70 * t, 14 + 5 * sin(t * 4 * pi)), 6)
    d.c(lambda t: (34 + 40 * t, 36 + 4 * sin(t * 2 * pi)), 4, 0.6)


@of("river", "boat", 0.12, 0.7, flip=True, about="a long river boat and its wake")
def _(d):
    d.p([(10, 26), (18, 40), (78, 40), (92, 22), (76, 32), (24, 32)])
    d.line([(46, 32), (46, 12)], 4)
    d.e(46, 11, 5)
    d.line([(50, 18), (62, 46)], 2.5)
    d.c(lambda t: (8 + 84 * t, 52 + 3 * sin(t * 6 * pi)), 3, 0.6)


@of("sea", "breaker", 0.13, 0.72, 0.5, about="one large breaking wave")
def _(d):
    d.p(
        [
            (0, 62),
            (12, 56),
            (26, 40),
            (36, 22),
            (52, 10),
            (70, 10),
            (82, 20),
            (84, 32),
            (76, 26),
            (66, 24),
            (58, 32),
            (58, 44),
            (68, 56),
            (84, 62),
            (100, 62),
            (100, 68),
            (0, 68),
        ]
    )
    for x, y in ((88, 14), (93, 24), (78, 6)):
        d.e(x, y, 2.6)
    d.c(lambda t: (30 + 26 * t, 56 - 32 * t**0.8), 3, 0)


@of("sea", "swell", 0.08, 0.34, 0.5, about="scallops of a long swell")
def _(d):
    d.arc(50, 4, 50, 180, 360, 7, 1, 20)
    d.arc(50, -4, 50, 200, 340, 3, 0.5, 16)


@of("sea", "surf", 0.11, 0.42, 0.3, about="lines of surf with a foam edge")
def _(d):
    d.c(lambda t: (100 * t, 18 + 7 * sin(t * 2 * pi)), 9)
    d.c(lambda t: (100 * t, 32 + 5 * sin(t * 2 * pi + 0.8)), 3, 0.6)
    for k in range(8):
        d.e(6 + 12.5 * k, 9 + 7 * sin((6 + 12.5 * k) / 50 * pi), 2.6)


@of("sea", "shells", 0.075, 1.0, about="scallop shells")
def _(d):
    d.pie(50, 82, 66, 38, 142)
    d.b(38, 78, 62, 88)
    for a in (55, 72, 90, 108, 125):
        d.line([(50, 80), (50 + 58 * cos(np.radians(a)), 80 - 58 * sin(np.radians(a)))], 3, 0)


# ---- faith and stone
@of("gothic", "steeple", 0.09, 1.25, about="a church with its steeple")
def _(d):
    d.p([(38, 48), (50, 8), (62, 48)])
    d.b(40, 48, 60, 112)
    d.b(48.5, 2, 51.5, 12)
    d.b(45, 5, 55, 8)
    d.p([(60, 78), (76, 62), (92, 78)], 0.55)
    d.b(60, 78, 90, 112, 0.55)
    d.p([(40, 78), (24, 62), (8, 78)], 0.55)
    d.b(10, 78, 40, 112, 0.55)
    d.b(46, 96, 54, 112, 0)
    d.e(50, 96, 4, 7, 0)
    d.e(50, 62, 4, v=0)
    for x in (24, 76):
        d.e(x, 92, 4, 9, 0)


@of("gothic", "orthodox", 0.09, 1.2, about="an Orthodox church: onion domes, three-bar cross")
def _(d):
    def onion(x, y, s, v=1):
        d.p(
            [
                (x, y - 1.35 * s),
                (x - 0.25 * s, y - 0.8 * s),
                (x - 0.75 * s, y - 0.35 * s),
                (x - 0.7 * s, y + 0.2 * s),
                (x - 0.4 * s, y + 0.45 * s),
                (x + 0.4 * s, y + 0.45 * s),
                (x + 0.7 * s, y + 0.2 * s),
                (x + 0.75 * s, y - 0.35 * s),
                (x + 0.25 * s, y - 0.8 * s),
            ],
            v,
        )
        d.line([(x, y - 2 * s), (x, y - s)], 2, v)
        d.line([(x - 0.3 * s, y - 1.7 * s), (x + 0.3 * s, y - 1.7 * s)], 2, v)

    onion(50, 38, 17)
    d.b(42, 44, 58, 66)
    onion(22, 62, 11, 0.6)
    d.b(17, 65, 27, 78, 0.6)
    onion(78, 62, 11, 0.6)
    d.b(73, 65, 83, 78, 0.6)
    d.b(12, 74, 88, 110)
    d.pie(50, 110, 9, 0, 180, 0, 22)
    for x in (24, 76):
        d.e(x, 92, 4, 8, 0)


@of("gothic", "mission", 0.09, 1.1, about="a white mission church with a bell gable (Latin America)")
def _(d):
    d.p(
        [
            (18, 102),
            (18, 52),
            (28, 52),
            (32, 38),
            (38, 38),
            (40, 24),
            (50, 14),
            (60, 24),
            (62, 38),
            (68, 38),
            (72, 52),
            (82, 52),
            (82, 102),
        ]
    )
    d.b(48.5, 3, 51.5, 16)
    d.b(45, 6, 55, 9)
    d.pie(50, 38, 6, 0, 180, 0, 9)
    d.b(44, 38, 56, 41, 0)
    d.e(50, 58, 6, v=0)
    d.pie(50, 102, 10, 0, 180, 0, 26)
    for x in (28, 72):
        d.b(x - 4, 66, x + 4, 78, 0)


@of("gothic", "lancets", 0.08, 1.35, 0.5, about="a window of three lights with a trefoil")
def _(d):
    def light(x, w, top, bot, v):
        d.p(
            [
                (x - w, bot),
                (x - w, top + 2 * w),
                (x - 0.7 * w, top + w),
                (x, top),
                (x + 0.7 * w, top + w),
                (x + w, top + 2 * w),
                (x + w, bot),
            ],
            v,
        )

    light(50, 40, 6, 126, 1)
    light(50, 34, 16, 120, 0)
    for x in (28, 50, 72):
        light(x, 8, 58, 116, 1)
    for x, y in ((50, 32), (43, 43), (57, 43)):
        d.e(x, y, 7)


@of("rosewindow", "quatrefoil", 0.075, 1.0, about="quatrefoils cut in stone")
def _(d):
    for x, y in ((50, 30), (50, 70), (30, 50), (70, 50)):
        d.e(x, y, 21)
    for x, y in ((50, 30), (50, 70), (30, 50), (70, 50)):
        d.e(x, y, 13, v=0)
    d.p(star(50, 50, 4, 20, 8), 1)


@of("rosewindow", "glass", 0.11, 1.0, about="stained glass: rings of coloured panes")
def _(d):
    d.e(50, 50, 47)
    for k in range(12):
        d.pie(50, 50, 43, 30 * k + 2, 30 * k + 28, (0.25, 0.6)[k % 2])
    d.e(50, 50, 27)
    for k in range(8):
        d.pie(50, 50, 24, 45 * k + 3, 45 * k + 42, (0.6, 0.15)[k % 2])
    d.e(50, 50, 8)


@of("rosewindow", "serbian", 0.1, 1.0, about="woven stone rosette of the Morava churches")
def _(d):
    d.e(50, 50, 46)
    d.e(50, 50, 41, v=0)
    for k in range(8):
        d.arc(50 + 19 * cos(k * pi / 4), 50 + 19 * sin(k * pi / 4), 19, 0, 360, 4)
    d.e(50, 50, 6)


@of("castle", "keep", 0.08, 1.2, about="one tower with a flag")
def _(d):
    d.b(30, 42, 70, 108)
    for x in (26, 43, 60):
        d.b(x, 30, x + 14, 40)
    d.b(26, 38, 74, 46)
    d.line([(50, 34), (50, 6)], 2.5)
    d.p([(51, 6), (72, 12), (51, 19)], 0.6)
    d.pie(50, 108, 8, 0, 180, 0, 20)
    d.b(47, 56, 53, 70, 0)


@of("castle", "starfort", 0.1, 1.0, about="a bastioned fort from above (colonial forts, Vauban)")
def _(d):
    for r1, r2, v in ((49, 27, 1), (42, 23, 0), (36, 20, 0.6)):
        d.p(star(50, 50, 5, r1, r2), v)
    d.b(43, 43, 57, 57, 1)


@of("castle", "ksar", 0.11, 0.85, about="a fort of raw earth with tapered towers (Arabia, Sahara)")
def _(d):
    d.b(20, 38, 80, 80, 0.6)
    for x in range(22, 80, 8):
        d.p([(x, 38), (x + 3, 31), (x + 6, 38)], 0.6)
    for x in (18, 82):
        d.p([(x - 12, 80), (x - 8, 20), (x + 8, 20), (x + 12, 80)])
        [d.p([(x + k, 21), (x + k + 2.5, 13), (x + k + 5, 21)]) for k in (-8, -2.5, 3)]
        d.b(x - 2, 34, x + 2, 44, 0)
    d.pie(50, 80, 9, 0, 180, 0, 24)


@of("castle", "hilltop", 0.13, 0.75, about="a castle on its hill")
def _(d):
    d.p([(0, 72), (22, 50), (36, 44), (66, 44), (80, 52), (100, 72)], 0.45)
    d.b(34, 24, 66, 46)
    d.b(28, 14, 39, 46)
    d.b(61, 8, 72, 46)
    d.p([(26, 14), (33.5, 2), (41, 14)])
    d.p([(59, 9), (66.5, -3), (74, 9)])
    for x in (42, 49, 56):
        d.b(x, 20, x + 4, 25)
    d.pie(50, 46, 5, 0, 180, 0, 12)


@of("arches", "aqueduct", 0.07, 1.25, 0, about="an aqueduct: two orders of arches")
def _(d):
    d.b(0, 6, 100, 118)
    d.pie(50, 118, 36, 0, 180, 0, 44)
    d.b(14, 116, 86, 118, 0)
    for x in (25, 75):
        d.pie(x, 56, 17, 0, 180, 0, 18)
        d.b(x - 17, 55, x + 17, 64, 0)
    d.b(0, 118, 100, 125, 0)
    d.b(0, 13, 100, 16, 0)


@of("arches", "oldbridge", 0.14, 0.55, about="an old stone bridge with one high arch, and the water")
def _(d):
    d.p([(0, 34), (50, 8), (100, 34), (100, 44), (0, 44)])
    d.pie(50, 44, 34, 0, 180, 0, 27)
    d.c(lambda t: (100 * t, 50 + 1.8 * sin(t * 8 * pi)), 2.4, 0.6)


@of("arches", "truss", 0.1, 0.55, 0.5, about="an iron truss bridge")
def _(d):
    for y in (12, 40):
        d.b(0, y - 2.5, 100, y + 2.5)
    for x in (0, 50):
        d.line([(x, 40), (x + 25, 12), (x + 50, 40)], 4)
        d.line([(x + 25, 12), (x + 25, 40)], 2.5, 0.6)
    for x in (0,):
        d.b(x - 5, 42, x + 5, 53, 0.6)


@of("suspension", "cablestay", 0.14, 0.72, about="a cable-stayed bridge")
def _(d):
    d.line([(50, 4), (50, 68)], 4.5)
    d.b(0, 53, 100, 57)
    for k in range(1, 7):
        [d.line([(50, 6 + 5 * k), (50 + s * (7 * k + 4), 54)], 1.4, 0.8) for s in (-1, 1)]


@of("suspension", "gate", 0.14, 0.7, 0.5, about="a bridge with portal towers over the waves")
def _(d):
    for x in (22, 78):
        d.b(x - 6, 6, x - 3, 58)
        d.b(x + 3, 6, x + 6, 58)
        [d.b(x - 5, y, x + 5, y + 3) for y in (8, 22, 36)]
    d.c(lambda t: (22 + 56 * t, 8 + 128 * (t - t * t)), 2.4)
    d.c(lambda t: (78 + 44 * t, 8 + 124 * (t - t * t)), 2.4)
    d.b(0, 44, 100, 48)
    d.c(lambda t: (100 * t, 62 + 2 * sin(t * 8 * pi)), 2.4, 0.6)


@of("columns", "temple", 0.11, 0.85, about="a temple front with its pediment")
def _(d):
    d.p([(8, 28), (50, 8), (92, 28)])
    d.p([(28, 24.5), (50, 14), (72, 24.5)], 0)
    d.b(10, 30, 90, 35)
    for x in (16, 32, 48, 64, 80):
        d.b(x - 2, 37, x + 6, 68)
    d.b(8, 70, 92, 74)
    d.b(4, 76, 96, 80)


@of("columns", "ruins", 0.12, 0.8, about="broken columns of different heights")
def _(d):
    for x, y in ((14, 14), (36, 34), (60, 14), (84, 50)):
        d.p([(x - 6, 70), (x - 6, y + 5), (x - 1, y), (x + 3, y + 6), (x + 6, y + 2), (x + 6, 70)])
        d.b(x - 9, 70, x + 9, 74)
        d.line([(x - 2, y + 10), (x - 2, 68)], 1.5, 0)
        d.line([(x + 2, y + 10), (x + 2, 68)], 1.5, 0)
    d.b(5, 8, 69, 14)


@of("columns", "stupa", 0.09, 1.05, about="a stupa (Buddhist sites)")
def _(d):
    d.pie(50, 78, 34, 0, 180, 1, 38)
    d.b(12, 78, 88, 84, 0.6)
    d.b(6, 86, 94, 92)
    d.b(41, 32, 59, 41)
    d.p([(43, 30), (50, 4), (57, 30)])
    d.b(16, 68, 84, 71, 0)


@of("columns", "stones", 0.12, 0.62, about="standing stones and dolmens")
def _(d):
    d.p([(10, 54), (12, 20), (22, 18), (24, 54)])
    d.p([(38, 54), (39, 22), (49, 20), (50, 54)])
    d.p([(5, 18), (6, 9), (54, 10), (55, 18)], 0.7)
    d.p([(66, 54), (69, 26), (77, 20), (82, 54)])
    d.p([(88, 54), (90, 38), (97, 40), (98, 54)], 0.6)


@of("domes", "onion", 0.1, 1.05, about="a mosque with pointed domes (Asia)")
def _(d):
    def dome(x, y, s, v=1):
        d.p(
            [
                (x, y - 1.5 * s),
                (x - 0.2 * s, y - 1.1 * s),
                (x - 0.9 * s, y - 0.6 * s),
                (x - s, y - 0.2 * s),
                (x - 0.8 * s, y),
                (x + 0.8 * s, y),
                (x + s, y - 0.2 * s),
                (x + 0.9 * s, y - 0.6 * s),
                (x + 0.2 * s, y - 1.1 * s),
            ],
            v,
        )

    dome(50, 52, 22)
    d.line([(50, 10), (50, 22)], 2)
    dome(22, 62, 10, 0.6)
    dome(78, 62, 10, 0.6)
    d.b(12, 62, 88, 96)
    d.b(28, 52, 72, 62)
    for x, w in ((24, 6), (50, 10), (76, 6)):
        dome(x, 84, w, 0)
        d.b(x - 0.8 * w, 83, x + 0.8 * w, 96, 0)


@of("domes", "sahel", 0.1, 0.95, about="a mud mosque with its wooden beams (Mali, Niger, Ghana)")
def _(d):
    d.b(14, 46, 86, 88, 0.7)
    for x, y in ((22, 26), (50, 10), (78, 26)):
        d.p([(x - 10, 88), (x - 6, y + 6), (x, y - 6), (x + 6, y + 6), (x + 10, 88)])
        for k in range(y + 16, 84, 13):
            d.b(x - 11, k, x + 11, k + 2.5, 0)
            [d.b(x + s, k - 1, x + s + 3, k + 3) for s in (-14, 11)]


@of("domes", "maghreb", 0.085, 1.25, about="a square minaret (Maghreb)")
def _(d):
    d.b(32, 40, 68, 118)
    d.b(41, 22, 59, 38)
    d.pie(50, 22, 8, 0, 180)
    d.line([(50, 4), (50, 14)], 2)
    for x in range(32, 68, 9):
        d.p([(x, 40), (x + 4.5, 33), (x + 9, 40)])
    for y in (54, 76):
        [(d.pie(x, y + 6, 5, 0, 180, 0, 9), d.b(x - 5, y + 5, x + 5, y + 10, 0)) for x in (42, 58)]
    d.b(36, 94, 64, 97, 0)
    d.b(36, 101, 64, 104, 0)


@of("domes", "crescents", 0.07, 1.0, about="crescent and star")
def _(d):
    d.e(46, 50, 34)
    d.e(58, 46, 28, v=0)
    d.p(star(70, 44, 5, 14, 5.5))


@of("girih", "khatam", 0.075, 1.0, 0, about="twelve-pointed stars linked by a net")
def _(d):
    d.p(star(50, 50, 12, 40, 27))
    d.p(star(50, 50, 12, 33, 21), 0)
    d.p(star(50, 50, 6, 18, 10))
    for x, y in ((0, 0), (0, 100), (100, 0)):
        d.p(star(x, y, 4, 24, 10), 0.6)
    for a in (0, 90, 180, 270):
        d.line(
            [
                (50 + 39 * cos(np.radians(a)), 50 - 39 * sin(np.radians(a))),
                (50 + 52 * cos(np.radians(a)), 50 - 52 * sin(np.radians(a))),
            ],
            5,
        )


@of("girih", "mashrabiya", 0.05, 1.0, 0, about="turned wooden lattice of the old balconies")
def _(d):
    for x, y in ((0, 0), (0, 100), (50, 50)):
        d.e(x, y, 17)
        d.e(x, y, 7, v=0)
    for s in ([(0, 0), (100, 100)], [(0, 100), (100, 0)]):
        d.line(s, 7)
    for x, y in ((0, 0), (0, 100), (50, 50)):
        d.e(x, y, 7, v=0)
    for x, y in ((50, 0), (50, 100), (0, 50)):
        d.p(star(x, y, 4, 13, 7), 0.6)


@of("girih", "hexagons", 0.07, 1.732 / 2, 0.5, about="hexagons, each with a flower of six petals")
def _(d):
    for r, v in ((49, 1), (42, 0)):
        d.p([(50 + r * sin(k * pi / 3), 43.3 + r * cos(k * pi / 3)) for k in range(6)], v)
    for k in range(6):
        d.leaf(50, 43.3, 33, 14, 60 * k + 30)
    d.e(50, 43.3, 5, v=0)


@of("stepped", "chakana", 0.075, 1.0, about="the stepped cross of the Andes")
def _(d):
    for k, v in ((0, 1), (7, 0), (13, 0.6)):
        d.b(36 + k * 0.5, 8 + k, 64 - k * 0.5, 92 - k, v)
        d.b(8 + k, 36 + k * 0.5, 92 - k, 64 - k * 0.5, v)
        d.b(22 + k * 0.8, 22 + k * 0.8, 78 - k * 0.8, 78 - k * 0.8, v)
    d.e(50, 50, 9, v=0)


@of("stepped", "maya", 0.12, 0.75, about="a Maya temple with its stairway")
def _(d):
    for k in range(5):
        d.b(8 + 7 * k, 62 - 9 * k, 92 - 7 * k, 69.5 - 9 * k)
    d.b(40, 12, 60, 24)
    d.b(37, 8, 63, 12)
    d.b(47, 15, 53, 24, 0)
    d.p([(44, 26), (56, 26), (60, 70), (40, 70)], 0.5)


@of("stepped", "fret", 0.08, 0.75, 0, about="the stepped fret of Mitla and Peru")
def _(d):
    for k in range(5):
        d.b(10 * k, 60 - 12 * k, 10 * k + 10, 72)
    d.line([(56, 66), (92, 66), (92, 14), (64, 14), (64, 46), (78, 46), (78, 30)], 7)


@of("stepped", "giza", 0.16, 0.5)
@of("pyramids", "giza", 0.16, 0.5, about="three pyramids in the distance")
def _(d):
    for x, w, h in ((24, 22, 24), (52, 30, 36), (82, 16, 17)):
        d.p([(x - w, 45), (x, 45 - h), (x + w, 45)], 0.45)
        d.p([(x - w, 45), (x, 45 - h), (x + w * 0.3, 45)])


@of("stepped", "meroe", 0.1, 0.8)
@of("pyramids", "meroe", 0.1, 0.8, about="the steep pyramids of Meroe (Sudan)")
def _(d):
    for x, h in ((26, 60), (72, 46)):
        d.p([(x - 18, 74), (x - 3, 74 - h), (x + 3, 74 - h), (x + 18, 74)])
        d.b(x - 7, 60, x + 7, 74, 0.5)
        d.b(x - 3, 64, x + 3, 74, 0)
        [d.line([(x - 20, y), (x + 20, y)], 1.2, 0) for y in range(30, 60, 9)]


# ---- ports and boats
@of("anchors", "rope", 0.085, 1.15, about="an anchor with its rope")
def _(d):
    d.e(50, 16, 9)
    d.e(50, 16, 4.5, v=0)
    d.line([(50, 24), (50, 96)], 7)
    d.line([(32, 36), (68, 36)], 6)
    d.arc(50, 62, 34, 195, 345, 7)
    d.p([(8, 76), (14, 52), (28, 70)])
    d.p([(92, 76), (86, 52), (72, 70)])
    d.c(lambda t: (50 + 17 * sin(t * 3 * pi), 22 + 76 * t), 4, 0.55)


@of("anchors", "wheel", 0.08, 1.0, about="a ship's wheel")
def _(d):
    for k in range(8):
        d.line([(50, 50), (50 + 44 * cos(k * pi / 4), 50 + 44 * sin(k * pi / 4))], 5)
    d.arc(50, 50, 29, 0, 360, 7)
    d.e(50, 50, 10)
    d.e(50, 50, 4, v=0)


@of("anchors", "cranes", 0.12, 0.9, flip=True, about="harbour cranes")
def _(d):
    d.line([(34, 84), (40, 30)], 4)
    d.line([(62, 84), (56, 30)], 4)
    d.line([(36, 62), (60, 62)], 3.5)
    d.line([(8, 30), (94, 30)], 5)
    d.line([(48, 30), (48, 8), (90, 29)], 2.5)
    d.line([(48, 8), (12, 29)], 2.5)
    d.line([(82, 30), (82, 52)], 2)
    d.b(74, 52, 90, 62, 0.7)
    d.b(28, 82, 68, 86)


@of("anchors", "cargo", 0.13, 0.6, flip=True, about="a container ship")
def _(d):
    d.p([(4, 34), (96, 34), (86, 50), (14, 50)])
    d.b(10, 12, 22, 32)
    d.b(12, 15, 20, 18, 0)
    for k in range(5):
        [
            d.b(27 + 12 * k, 32 - 8 * m, 37 + 12 * k, 25.5 - 8 * m, (1, 0.5)[(k + m) % 2])
            for m in range(1 + (k * 2 + 1) % 3)
        ]
    d.c(lambda t: (100 * t, 56 + 1.5 * sin(t * 8 * pi)), 2.2, 0.6)


@of("sails", "dhow", 0.1, 0.95, flip=True, about="a dhow with its lateen sail (Gulf, Indian Ocean)")
def _(d):
    d.p([(8, 62), (92, 54), (78, 78), (24, 78)])
    d.line([(44, 60), (50, 12)], 3)
    d.p([(20, 54), (66, 4), (76, 48)])
    d.line([(38, 50), (68, 16)], 1.6, 0)
    d.c(lambda t: (100 * t, 86 + 1.8 * sin(t * 6 * pi)), 2.5, 0.6)


@of("sails", "outrigger", 0.11, 0.85, flip=True, about="an outrigger canoe with a crab-claw sail (Pacific)")
def _(d):
    d.p([(6, 56), (18, 66), (82, 66), (96, 52), (80, 59), (20, 59)])
    d.p([(44, 60), (22, 6), (46, 20), (86, 12), (56, 52)])
    d.p([(46, 48), (33, 17), (47, 26), (70, 21)], 0.5)
    d.line([(22, 76), (78, 76)], 3.5)
    d.line([(36, 64), (36, 76)], 2.4)
    d.line([(62, 64), (62, 76)], 2.4)


@of("sails", "junk", 0.095, 1.0, flip=True, about="a junk with ribbed sails (East Asia)")
def _(d):
    d.p([(8, 72), (14, 90), (82, 90), (94, 66), (78, 76), (22, 76)])
    d.p([(42, 70), (38, 20), (56, 6), (72, 22), (76, 70)])
    d.p([(12, 68), (14, 36), (26, 26), (34, 38), (35, 68)], 0.65)
    for y in (24, 36, 48, 60):
        d.line([(38, y + 2), (78, y - 2)], 2, 0)
    for y in (46, 57):
        d.line([(10, y + 1), (36, y - 1)], 2, 0)


@of("sails", "galleon", 0.11, 0.95, flip=True, about="a three-masted ship of the age of sail")
def _(d):
    d.p([(8, 62), (18, 64), (78, 64), (92, 52), (88, 78), (20, 80)])
    for x, y in ((28, 22), (52, 12), (74, 26)):
        d.line([(x, y - 6), (x, 64)], 2)
        for k, w in ((0, 7), (1, 10)):
            d.p(
                [
                    (x - w, y + 16 * k),
                    (x + w, y + 16 * k),
                    (x + w + 2, y + 13 + 16 * k),
                    (x, y + 10 + 16 * k),
                    (x - w - 2, y + 13 + 16 * k),
                ],
                (0.6, 1)[k],
            )
    d.c(lambda t: (100 * t, 87 + 1.8 * sin(t * 6 * pi)), 2.4, 0.6)


def fish(d, x, y, s, v=1.0, eye=True, face=-1):
    k = np.linspace(0, 1, 26)
    up = 15 * s * np.sin(pi * k**0.75)
    d.p(
        [(x + face * (28 - 50 * t) * s, y - h) for t, h in zip(k, up)]
        + [(x + face * (28 - 50 * t) * s, y + h) for t, h in zip(k[::-1], up[::-1])],
        v,
    )
    d.p(
        [
            (x - face * 17 * s, y),
            (x - face * 36 * s, y - 13 * s),
            (x - face * 30 * s, y),
            (x - face * 36 * s, y + 13 * s),
        ],
        v,
    )
    if eye:
        d.e(x + face * 17 * s, y - 3 * s, 2.4 * s, v=0)


@of("fishes", "shoal", 0.12, 0.7, about="a shoal: large and small fish")
def _(d):
    fish(d, 34, 22, 0.9)
    fish(d, 78, 14, 0.45, 0.6)
    fish(d, 80, 34, 0.5)
    fish(d, 20, 54, 0.45, 0.6)
    fish(d, 58, 54, 0.7)


@of("fishes", "net", 0.075, 1.0, 0, about="fish in a net")
def _(d):
    d.line([(0, 50), (50, 0), (100, 50), (50, 100), (0, 50)], 3, 0.6)
    fish(d, 50, 50, 0.85)
    for x, y in ((0, 50), (50, 0), (50, 100)):
        d.e(x, y, 4)


@of("fishes", "marlin", 0.13, 0.55, flip=True, about="a marlin leaping (oceans)")
def _(d):
    d.p(
        [
            (2, 14),
            (26, 20),
            (40, 6),
            (48, 17),
            (70, 24),
            (82, 34),
            (96, 30),
            (88, 40),
            (92, 52),
            (78, 40),
            (58, 38),
            (36, 32),
            (26, 25),
        ]
    )
    d.p([(42, 33), (46, 46), (52, 36)], 0.7)
    d.e(30, 22, 1.6, v=0)


@of("fishes", "ornate", 0.1, 0.62, about="a fish drawn as on African and Asian cloth")
def _(d):
    fish(d, 50, 31, 1.35, 1, False)
    for x in (44, 53, 62):
        d.arc(x - 8, 31, 11, -70, 70, 2.5, 0)
    d.e(24, 28, 5, v=0)
    d.e(24, 28, 2.2)


@of("lighthouse", "rock", 0.095, 1.2, about="a stout lighthouse on its rock")
def _(d):
    d.p([(36, 88), (41, 36), (59, 36), (64, 88)])
    d.b(36, 31, 64, 36)
    d.b(43, 20, 57, 31, 0.55)
    d.p([(39, 20), (50, 9), (61, 20)])
    d.p([(12, 106), (24, 90), (40, 86), (66, 86), (82, 94), (90, 106)], 0.55)
    d.b(47, 46, 53, 54, 0)
    d.b(47, 64, 53, 72, 0)


@of("lighthouse", "spiral", 0.085, 1.25, about="a tower painted with a spiral")
def _(d):
    d.p([(37, 112), (42, 38), (58, 38), (63, 112)])
    for y in (46, 66, 86):
        d.p([(34, y + 20), (66, y), (66, y + 9), (34, y + 29)], 0)
    d.b(37, 32, 63, 38)
    d.b(44, 20, 56, 32)
    d.pie(50, 20, 9, 0, 180)
    d.b(47, 22, 53, 30, 0)
    for s in (-1, 1):
        [d.line([(50 + s * 17, 26 + k * 3), (50 + s * 40, 26 + k * 10)], 2.4, 0.6) for k in (-1, 0, 1)]


# ---- land
@of("volcano", "smoking", 0.12, 0.9, about="a snowless cone with a plume")
def _(d):
    d.p([(4, 82), (24, 64), (40, 40), (60, 40), (76, 64), (96, 82)])
    d.e(50, 40, 10, 3, 0)
    for x, y, a in ((50, 32, 5), (56, 25, 7), (51, 16, 9), (64, 12, 8)):
        d.e(x, y, a, a * 0.75, 0.6)
    for a in (-1, 0, 1):
        d.line([(50 + a * 7, 50), (50 + a * 18, 76)], 2.4, 0)


@of("volcano", "eruption", 0.12, 1.0, about="an eruption with lava bombs")
def _(d):
    d.p([(8, 92), (40, 50), (60, 50), (92, 92)], 0.5)
    d.p([(42, 50), (58, 50), (56, 62), (62, 74), (57, 90), (50, 74), (44, 84), (45, 64)])
    for a in (60, 75, 90, 105, 120):
        d.leaf(50, 50, 36 if a == 90 else 28, 6, a)
    for x, y in ((22, 34), (78, 34), (32, 18), (68, 18)):
        d.e(x, y, 3)


@of("volcano", "island", 0.13, 0.7, about="a volcanic island rising from the sea (Rangitoto)")
def _(d):
    d.p([(2, 50), (30, 38), (42, 26), (47, 26), (50, 29), (53, 26), (58, 26), (70, 38), (98, 50)])
    for y in (56, 63):
        d.c(lambda t: (100 * t, y + 1.8 * sin(t * 8 * pi + y)), 2.4, 0.6)


@of("pines", "broadleaf", 0.085, 1.0, about="round leafy trees")
def _(d):
    d.p([(46, 92), (47, 60), (53, 60), (54, 92)])
    for x, y, a in ((50, 30, 22), (32, 44, 17), (68, 44, 17), (50, 50, 18)):
        d.e(x, y, a)
    for a in (55, 125):
        d.line([(50, 68), (50 + 22 * cos(np.radians(a)), 68 - 26 * sin(np.radians(a)))], 2.5, 0)


@of("pines", "acacia", 0.11, 0.75, about="the umbrella acacia (Africa, Arabia)")
def _(d):
    d.pie(50, 32, 46, 0, 180, 1, 22)
    d.e(50, 32, 46, 5)
    d.line([(50, 70), (49, 50), (28, 32)], 4.5)
    d.line([(49, 52), (72, 32)], 4)
    d.line([(49, 50), (50, 32)], 3)
    d.b(30, 70, 72, 72, 0.6)


@of("pines", "cypress", 0.06, 1.7, about="cypresses in a row")
def _(d):
    for x, y, s in ((30, 10, 1), (74, 50, 0.72)):
        d.p(
            [
                (x + 17 * s * sin(pi * t**1.3) * k, y + 134 * s * t)
                for k, tt in ((1, np.linspace(0, 1, 20)), (-1, np.linspace(1, 0, 20)))
                for t in tt
            ],
            1 if s == 1 else 0.55,
        )
        d.line([(x, y + 132 * s), (x, 160)], 4)


@of("pines", "mangrove", 0.1, 0.9, about="mangroves on their roots")
def _(d):
    for x, y, a in ((50, 22, 19), (28, 32, 15), (72, 32, 15)):
        d.e(x, y, a, a * 0.75)
    d.line([(50, 34), (50, 56)], 6)
    for k in (-34, -20, -8, 8, 20, 34):
        d.c(lambda t: (50 + k * t**0.6, 52 + 28 * t), 3.2)
    d.c(lambda t: (100 * t, 84 + 1.6 * sin(t * 8 * pi)), 2.4, 0.6)


@of("palms", "coconut", 0.1, 1.05, flip=True, about="a leaning coconut palm")
def _(d):
    d.c(lambda t: (38 + 16 * t**1.8, 98 - 60 * t), 5.5)
    for a, n in ((8, 36), (40, 38), (80, 32), (120, 36), (160, 38), (200, 30), (-25, 30)):
        d.leaf(54, 36, n, 11, a)
    for x, y in ((50, 41), (57, 42)):
        d.e(x, y, 4, v=0.6)


@of("palms", "frond", 0.075, 1.3, flip=True, about="one long palm frond")
def _(d):
    d.line([(50, 124), (50, 12)], 3)
    for k in range(9):
        [d.leaf(50, 104 - 11 * k, 40 - abs(k - 3) * 3.5, 7, 90 + s * (62 - 3 * k)) for s in (-1, 1)]


@of("palms", "island", 0.12, 0.85, about="a small island with two palms")
def _(d):
    d.pie(50, 72, 40, 0, 180, 1, 12)
    for x, y, s in ((42, 26, -1), (60, 36, 1)):
        d.c(lambda t: (50 + (x - 50) * t**1.5, 64 - (64 - y) * t), 3.5)
        [d.leaf(x, y, 23, 7, a) for a in (0, 38, 80, 122, 170, 205, -28)]
    d.c(lambda t: (100 * t, 78 + 1.6 * sin(t * 8 * pi)), 2.6, 0.6)


@of("sun", "rising", 0.12, 0.62, about="the sun rising from the horizon")
def _(d):
    d.pie(50, 52, 19, 0, 180)
    for a in range(15, 180, 25):
        d.pie(50, 52, 46, a - 4, a + 4)
    d.pie(50, 52, 25, 0, 180, 0)
    d.pie(50, 52, 19, 0, 180)
    d.b(4, 54, 96, 57)


@of("sun", "inti", 0.11, 1.0, about="the sun with a face (Inti, Sun of May)")
def _(d):
    for k in range(16):
        at = 50 + 24 * cos(k * pi / 8), 50 - 24 * sin(k * pi / 8)
        d.leaf(*at, 24 if k % 2 else 19, 9, k * 22.5, 1 if k % 2 else 0.6)
    d.e(50, 50, 25)
    for s in (-1, 1):
        d.arc(50 + s * 9, 47, 6, 20, 160, 2.4, 0)
        d.e(50 + s * 9, 47, 2.6, v=0)
    d.line([(50, 44), (48, 56), (52, 56)], 2, 0)
    d.line([(43, 63), (57, 63)], 2.6, 0)


@of("sun", "sunset", 0.1, 0.9, about="a sun cut by the sea at dusk")
def _(d):
    d.e(50, 42, 36)
    for k, y in enumerate((44, 53, 62, 70)):
        d.b(0, y, 100, y + 2.5 + k, 0)


@of("falls", "curtain", 0.12, 0.95, 0, about="a wide curtain of water and its spray")
def _(d):
    d.c(lambda t: (100 * t, 10 + 4 * sin(2 * pi * t)), 5)
    for k in range(16):
        x = 3 + 6.25 * k
        d.line([(x, 12 + 4 * sin(x / 50 * pi)), (x, (74, 58, 68, 50)[k % 4])], 3, (1, 0.55)[k % 2])
    for k in range(9):
        d.e(6 + 11 * k, (80, 74, 84)[k % 3], (4, 2.6, 3.2)[k % 3])


@of("falls", "gorge", 0.11, 1.1, about="one fall between two cliffs, with spray")
def _(d):
    d.p([(0, 10), (30, 10), (36, 30), (32, 60), (24, 92), (0, 92)], 0.5)
    d.p([(100, 10), (70, 10), (64, 34), (69, 60), (76, 92), (100, 92)], 0.5)
    for x in (40, 47, 54, 60):
        d.line([(x, 10 + (x % 3) * 3), (x, 84)], 3.4)
    for x, a in ((34, 7), (46, 9), (58, 8), (68, 6)):
        d.e(x, 92, a)


@of("dunes", "caravan", 0.17, 0.5, about="a camel caravan on the crest")
def _(d):
    d.p([(0, 40), (30, 34), (62, 37), (100, 40), (100, 48), (0, 48)], 0.5)
    for x in (22, 54, 86):
        y = 21
        d.e(x, y, 7, 4.5)
        d.e(x + 0.5, y - 5, 3.4, 4)
        d.line([(x + 6, y), (x + 10, y - 3), (x + 11, y - 9)], 2.2)
        d.line([(x + 11, y - 9), (x + 14, y - 8.4)], 2.4)
        for k in (-5, -2.5, 3, 5.5):
            d.line([(x + k, y + 2), (x + k, y + 15)], 1.5)


@of("dunes", "windlines", 0.13, 0.5, 0.4, about="lines left by the wind on the sand")
def _(d):
    for k in range(5):
        d.c(
            lambda t: (100 * t, 6 + 10 * k + 4 * sin(t * 2 * pi) + 1.5 * sin(t * 4 * pi + k)), 4 - 0.5 * k, 1 - 0.15 * k
        )


@of("leaves", "fern", 0.09, 1.2, flip=True, about="a curved fern")
def _(d):
    def c(t):
        return (30 + 40 * t**1.6, 112 - 100 * t)

    d.c(c, 2.6)
    for t in np.linspace(0.1, 0.95, 13):
        x, y = c(t)
        n = 30 * (1.05 - t)
        a = 90 - 38 * t
        d.leaf(x, y, n, 6.5, a + 62)
        d.leaf(x, y, n, 6.5, a - 62)


@of("leaves", "monstera", 0.095, 1.0, flip=True, about="a split rainforest leaf")
def _(d):
    d.p([(50, 94), (30, 88), (12, 66), (14, 40), (30, 18), (50, 6), (70, 18), (86, 40), (88, 66), (70, 88)])
    for y in (28, 44, 60, 74):
        [d.p([(50 + s * 14, y + 4), (50 + s * 44, y - 8), (50 + s * 44, y)], 0) for s in (-1, 1)]
    d.line([(50, 98), (50, 14)], 2.5, 0)


@of("leaves", "branch", 0.09, 1.1, flip=True, about="a branch with paired leaves")
def _(d):
    d.line([(50, 104), (50, 20)], 2.8)
    d.leaf(50, 24, 20, 12, 90)
    for y in (40, 60, 80):
        [d.leaf(50, y, 34, 15, 90 + s * 52, (1, 0.6)[s > 0]) for s in (-1, 1)]


# ---- work
@of("hammers", "pickaxe", 0.085, 1.0, about="pickaxe and shovel")
def _(d):
    def r(s):
        return lambda x, y: (50 + s * (x * 0.7 + y * 0.7), 50 + (-x * 0.7 + y * 0.7) * 1)

    a, b = r(1), r(-1)
    d.line([a(0, -38), a(0, 42)], 5)
    d.c(lambda t: a(-30 + 60 * t, -26 - 36 * (t - t * t)), 6.5)
    d.line([b(0, -10), b(0, 42)], 5)
    d.p([b(-11, -16), b(11, -16), b(10, -36), b(0, -46), b(-10, -36)])
    d.line([b(-7, 43), b(7, 43)], 5)


@of("hammers", "gems", 0.065, 0.9, about="cut stones: diamonds, copper, gold")
def _(d):
    d.p([(14, 34), (30, 14), (70, 14), (86, 34), (50, 80)])
    [
        d.line(q, 3, 0)
        for q in (
            [(14, 34), (86, 34)],
            [(30, 14), (38, 34), (50, 80)],
            [(70, 14), (62, 34), (50, 80)],
            [(38, 34), (50, 14), (62, 34)],
        )
    ]


@of("hammers", "headframe", 0.1, 1.0, flip=True, about="the winding tower of a mine")
def _(d):
    d.line([(38, 92), (44, 22)], 4)
    d.line([(62, 92), (56, 22)], 4)
    d.line([(56, 24), (92, 92)], 4.5)
    d.e(50, 20, 14)
    d.e(50, 20, 9.5, v=0)
    [
        d.line([(50 - 11 * cos(k), 20 - 11 * sin(k)), (50 + 11 * cos(k), 20 + 11 * sin(k))], 2)
        for k in (0, pi / 3, 2 * pi / 3)
    ]
    for y in (44, 60, 76):
        d.line([(41 - (y - 44) * 0.06, y), (60, y)], 2.4)
    d.b(8, 76, 34, 92, 0.6)


@of("hammers", "cart", 0.09, 0.85, about="a mine cart full of ore")
def _(d):
    d.p([(12, 34), (88, 34), (76, 64), (24, 64)])
    [d.e(x, 71, 8) for x in (34, 66)]
    [d.e(x, 71, 3, v=0) for x in (34, 66)]
    d.b(0, 79, 100, 82, 0.6)
    for x, y, a in ((26, 28, 8), (42, 22, 10), (58, 26, 9), (74, 28, 8)):
        d.p(star(x, y, 3, a, a * 0.8, x), 0.6)


@of("rails", "engine", 0.12, 0.72, flip=True, about="a steam engine")
def _(d):
    d.b(34, 26, 84, 46)
    d.b(10, 12, 32, 50)
    d.b(15, 17, 27, 27, 0)
    d.b(7, 8, 35, 12)
    d.p([(70, 26), (67, 10), (80, 10), (77, 26)])
    d.pie(52, 26, 6, 0, 180)
    d.b(8, 48, 88, 53)
    d.p([(86, 46), (97, 62), (86, 62)])
    for x, a in ((21, 8.5), (42, 8.5), (61, 6.5), (77, 6.5)):
        d.e(x, 64 - a, a)
        d.e(x, 64 - a, a * 0.4, v=0)
    d.b(0, 65, 100, 67.5, 0.6)


@of("rails", "wheels", 0.085, 1.0, about="a winged railway wheel")
def _(d):
    d.e(50, 50, 20)
    d.e(50, 50, 14, v=0)
    [d.line([(50, 50), (50 + 17 * cos(k * pi / 3), 50 + 17 * sin(k * pi / 3))], 3) for k in range(6)]
    d.e(50, 50, 5)
    for s in (-1, 1):
        [d.leaf(50 + s * 19, 46 + 6 * k, 29 - 6 * k, 8, 90 - s * (72 + 14 * k)) for k in range(3)]


@of("rails", "crossing", 0.12, 1.0, 0, about="tracks that cross")
def _(d):
    for f in (lambda a, b: (a + b, a - b), lambda a, b: (a + b, 100 - a + b)):
        for t in range(0, 100, 10):
            d.line([f(t + 5, -8), f(t + 5, 8)], 3.2, 0.55)
        for o in (-4.6, 4.6):
            d.line([f(-20, o), f(120, o)], 2.6)


@of("derricks", "pumpjack", 0.115, 0.85, flip=True, about="a nodding pump")
def _(d):
    d.line([(38, 74), (50, 30), (62, 74)], 4.5)
    d.line([(43, 56), (57, 56)], 3)
    d.line([(20, 38), (82, 20)], 6)
    d.p([(76, 12), (90, 10), (94, 28), (84, 32)])
    d.line([(90, 28), (90, 74)], 1.8)
    d.e(18, 44, 9)
    d.line([(18, 46), (24, 68)], 3)
    d.b(8, 74, 96, 78, 0.6)


@of("derricks", "platform", 0.115, 1.0, about="a platform at sea")
def _(d):
    d.b(14, 46, 86, 56)
    d.b(20, 34, 40, 45, 0.6)
    d.line([(52, 46), (60, 8), (68, 46)], 3)
    [d.line([(55 - k, 34 - 9 * k), (65 + k * 0.3 - 1, 26 - 9 * k)], 1.8) for k in (0, 1)]
    d.line([(86, 44), (97, 26)], 2.6)
    d.leaf(97, 26, 15, 8, 80, 0.7)
    for x in (22, 50, 78):
        d.b(x - 3, 56, x + 3, 84)
    d.line([(22, 58), (50, 80)], 2)
    d.line([(78, 58), (50, 80)], 2)
    d.c(lambda t: (100 * t, 87 + 1.8 * sin(t * 8 * pi)), 2.6, 0.6)


@of("derricks", "flame", 0.065, 1.2, about="flames of gas")
def _(d):
    d.p([(50, 6), (62, 30), (80, 52), (78, 84), (60, 106), (40, 106), (22, 84), (22, 60), (34, 44), (40, 56), (46, 34)])
    d.p([(52, 58), (64, 78), (58, 98), (44, 98), (36, 82), (45, 74)], 0)
    d.p([(51, 76), (56, 88), (50, 97), (45, 88)], 0.7)


@of("gears", "factory", 0.12, 0.8, about="a factory with its chimneys")
def _(d):
    d.p([(8, 72), (8, 46), (26, 34), (26, 46), (44, 34), (44, 46), (62, 34), (62, 72)])
    d.p([(68, 72), (70, 20), (77, 20), (79, 72)])
    d.p([(83, 72), (85, 30), (91, 30), (93, 72)], 0.7)
    for x, y, a in ((76, 13, 5), (84, 8, 6)):
        d.e(x, y, a, a * 0.7, 0.55)
    for x in (14, 31, 48):
        d.b(x, 55, x + 9, 63, 0)


@of("gears", "meshed", 0.11, 1.0, 0, about="large and small gears that mesh")
def _(d):
    def gear(x, y, a, n, v=1):
        d.p(
            [
                (
                    x + a * (1 + 0.13 * np.tanh(5 * sin(n * k))) * cos(k),
                    y + a * (1 + 0.13 * np.tanh(5 * sin(n * k))) * sin(k),
                )
                for k in np.linspace(0, 2 * pi, 300)
            ],
            v,
        )
        d.e(x, y, a * 0.55, v=0)
        d.e(x, y, a * 0.22, v=v)

    gear(34, 36, 27, 12)
    gear(76, 70, 18, 8, 0.6)


@of("gears", "wrench", 0.075, 1.0, about="crossed spanners")
def _(d):
    for s in (-1, 1):

        def f(x, y):
            return (50 + s * (x + y) * 0.707, 50 + (y - x) * 0.707)

        d.line([f(0, -24), f(0, 24)], 8)
        for q in (-1, 1):
            x, y = f(0, 32 * q)
            d.e(x, y, 12)
            d.line([f(0, 34 * q), f(0, 48 * q)], 9, 0)


@of("wheat", "sheaf", 0.085, 1.15, about="a tied sheaf")
def _(d):
    for a in (-26, -13, 0, 13, 26):
        k = np.radians(a)
        x, y = 50 + 62 * sin(k), 72 - 56 * cos(k)
        d.line([(50, 72), (x, y)], 2.2)
        d.line([(50, 72), (50 - 34 * sin(k), 72 + 34 * cos(k))], 2.6)
        for t in (0.62, 0.78, 0.94):
            [d.leaf(50 + 62 * t * sin(k), 72 - 56 * t * cos(k), 12, 6, 90 - a + s * 32) for s in (-1, 1)]
    d.b(41, 69, 59, 76, 0.6)


@of("wheat", "field", 0.06, 1.5, 0.5, about="ears bending in the wind")
def _(d):
    def c(t):
        return 36 + 26 * t**2.4, 146 - 124 * t

    d.c(c, 3)
    for t in np.linspace(0.5, 1, 6):
        x, y = c(t)
        a = 90 - 40 * t**2
        d.leaf(x, y, 24, 10, a + 28)
        d.leaf(x, y, 24, 10, a - 28)


@of("beans", "branch", 0.095, 1.1, flip=True, about="a coffee branch with its cherries")
def _(d):
    d.c(lambda t: (30 + 40 * t, 100 - 88 * t), 3)
    for t, s in ((0.15, 1), (0.4, -1), (0.62, 1), (0.85, -1)):
        x, y = 30 + 40 * t, 100 - 88 * t
        d.leaf(x, y, 40, 17, 65 - s * 62, 0.6)
        d.line([(x, y), (x + 36 * cos(np.radians(65 - s * 62)), y - 36 * sin(np.radians(65 - s * 62)))], 1.5, 0)
    for t, s in ((0.2, -1), (0.28, -1), (0.45, 1), (0.53, 1), (0.68, -1), (0.76, -1)):
        d.e(30 + 40 * t + s * 8, 100 - 88 * t + s * 3, 6)


@of("beans", "cup", 0.085, 1.0, about="a steaming cup")
def _(d):
    d.p([(20, 46), (74, 46), (70, 72), (60, 82), (34, 82), (24, 72)])
    d.arc(74, 58, 11, -90, 90, 5)
    d.b(12, 86, 82, 90, 0.7)
    for x in (34, 47, 60):
        d.c(lambda t: (x + 4 * sin(t * 2 * pi), 38 - 26 * t), 3.4, 0.7)


@of("beans", "cocoa", 0.08, 1.15, flip=True, about="cocoa pods")
def _(d):
    d.e(50, 58, 23, 42, 1, 14)
    [d.c(lambda t: (59 - 18 * t + k * sin(pi * t), 20 + 76 * t), 2.5, 0) for k in (-15, 0, 15)]
    d.line([(60, 18), (64, 6)], 5)
    d.leaf(62, 10, 34, 15, 200, 0.55)


@of("grapes", "vineleaf", 0.095, 1.05, about="a vine leaf, broad and with few points")
def _(d):
    for x, y, a in ((50, 34, 24), (28, 46, 21), (72, 46, 21), (34, 68, 17), (66, 68, 17)):
        d.e(x, y, a)
    for x, y, a in (
        (50, 14, 90),
        (22, 32, 135),
        (78, 32, 45),
        (12, 56, 190),
        (88, 56, -10),
        (28, 80, 240),
        (72, 80, -60),
    ):
        r = np.radians(a)
        c, s = cos(r), sin(r)
        d.p(
            [(x + 9 * c, y - 9 * s), (x - 11 * s - 6 * c, y - 11 * c + 6 * s), (x + 11 * s - 6 * c, y + 11 * c + 6 * s)]
        )
    for x, y in ((50, 16), (26, 34), (74, 34), (32, 78), (68, 78)):
        d.line([(50, 72), (x, y)], 2, 0)
    d.p([(50, 70), (44, 92), (56, 92)], 0)
    d.line([(50, 72), (54, 102)], 3.4)


@of("grapes", "bottle", 0.085, 1.15, about="a bottle and a glass")
def _(d):
    d.p([(20, 104), (20, 50), (28, 38), (28, 12), (40, 12), (40, 38), (48, 50), (48, 104)])
    d.b(24, 64, 44, 84, 0)
    d.b(27, 16, 41, 19, 0)
    d.p([(60, 48), (88, 48), (85, 68), (77, 76), (71, 76), (63, 68)], 0.7)
    d.line([(74, 76), (74, 100)], 3)
    d.line([(64, 102), (84, 102)], 4)


@of("grapes", "vine", 0.12, 0.8, 0, about="a running vine")
def _(d):
    d.c(lambda t: (100 * t, 34 + 10 * sin(2 * pi * t)), 3.4)
    for x, y, v in ((24, 50, 1), (74, 32, 1)):
        for k, n in enumerate((3, 2, 1)):
            [d.e(x + 8 * (q - (n - 1) / 2), y + 7 * k, 4.4, v=v) for q in range(n)]
    for x, y, a in ((46, 32, 110), (50, 32, 65), (96, 32, 120), (2, 34, 60)):
        d.leaf(x, y, 22, 16, a, 0.6)


@of("windmills", "dutch", 0.1, 1.15, about="a tower mill")
def _(d):
    d.p([(32, 108), (39, 48), (61, 48), (68, 108)], 0.7)
    d.pie(50, 48, 13, 0, 180)
    d.pie(50, 108, 6, 0, 180, 0, 16)
    for a in (30, 120, 210, 300):
        c, s = cos(np.radians(a)), sin(np.radians(a))
        d.line([(50, 44), (50 + 42 * c, 44 - 42 * s)], 2.4)
        d.p(
            [
                (50 + 12 * c, 44 - 12 * s),
                (50 + 42 * c, 44 - 42 * s),
                (50 + 42 * c - 9 * s, 44 - 42 * s - 9 * c),
                (50 + 12 * c - 9 * s, 44 - 12 * s - 9 * c),
            ]
        )


@of("windmills", "turbine", 0.095, 1.2, about="wind turbines")
def _(d):
    d.p([(48, 112), (49, 44), (51, 44), (52, 112)])
    [d.leaf(50, 42, 38, 7, a) for a in (90, 210, 330)]
    d.e(50, 42, 4)


@of("bolts_power", "dam", 0.13, 0.7, about="a dam with its spillways")
def _(d):
    d.p([(6, 14), (94, 14), (84, 56), (16, 56)])
    d.b(2, 9, 98, 14)
    for x in (26, 42, 58, 74):
        d.b(x - 4, 20, x + 4, 30, 0)
        d.p([(x - 3, 30), (x + 3, 30), (x + 5, 56), (x - 5, 56)], 0.45)
    for y in (60, 66):
        d.c(lambda t: (100 * t, y + 1.4 * sin(t * 10 * pi)), 2.2, 0.7)


@of("bolts_power", "pylon", 0.1, 1.1, 0, about="pylons and their lines")
def _(d):
    d.line([(34, 104), (46, 40), (50, 10), (54, 40), (66, 104)], 3.2)
    for y in (28, 46):
        d.line([(22, y), (78, y)], 3.4)
        d.c(lambda t: (78 + 44 * t, y + 4 + 30 * (t - t * t)), 1.6, 0.7)
    for y0, y1, a, b in ((50, 74, 6, 11), (74, 104, 11, 16)):
        d.line([(50 - a, y0), (50 + b, y1)], 1.8)
        d.line([(50 + a, y0), (50 - b, y1)], 1.8)


@of("bolts_power", "flash", 0.075, 1.2, about="one bold lightning flash")
def _(d):
    d.p([(58, 4), (18, 66), (46, 66), (36, 116), (82, 48), (54, 48), (68, 4)])


@of("towers", "spires", 0.14, 0.95, 0.4, about="modern towers with different tops")
def _(d):
    d.b(4, 40, 18, 90)
    d.p([(20, 90), (20, 26), (34, 16), (34, 90)], 0.6)
    d.p([(38, 90), (40, 24), (46, 14), (52, 24), (54, 90)])
    d.line([(46, 16), (46, 3)], 1.8)
    d.b(58, 34, 72, 90, 0.6)
    d.pie(65, 34, 7, 0, 180, 0.6)
    d.p([(76, 90), (76, 46), (96, 32), (96, 90)])
    for x in (7, 12, 79, 85, 90):
        [d.b(x, y, x + 3, y + 3, 0) for y in range(52, 88, 7)]
    for y in range(32, 86, 8):
        d.b(41, y, 51, y + 2, 0)


@of("towers", "tvtower", 0.09, 1.4, about="a slim tower with its round deck")
def _(d):
    d.p([(46, 128), (48.5, 50), (51.5, 50), (54, 128)])
    d.e(50, 48, 13, 8)
    d.b(36, 46.5, 64, 48.5, 0)
    d.b(48, 30, 52, 41)
    d.line([(50, 6), (50, 32)], 2)
    d.b(10, 96, 26, 128, 0.55)
    d.b(28, 106, 40, 128, 0.55)
    d.b(62, 90, 76, 128, 0.55)
    d.b(78, 104, 92, 128, 0.55)


@of("towers", "blocks", 0.1, 0.9, 0.5, about="houses and flats close together")
def _(d):
    for x, y, w, v in ((0, 34, 24, 1), (26, 14, 22, 0.6), (50, 42, 24, 1), (76, 24, 22, 0.6)):
        d.b(x, y, x + w, 84, v)
        [
            d.b(x + 4 + 7 * a, q, x + 8 + 7 * a, q + 5, 0)
            for a in range(3)
            if x + 8 + 7 * a < x + w
            for q in range(y + 6, 78, 11)
        ]
    d.p([(-2, 34), (12, 22), (26, 34)])
    d.p([(48, 42), (62, 30), (76, 42)])


# ---- cloth
@of("wax", "fans", 0.09, 0.8, about="open fans")
def _(d):
    for k in range(7):
        d.pie(50, 74, 64, 22 + 20 * k, 36 + 20 * k, (1, 0.55)[k % 2])
    d.pie(50, 74, 26, 20, 160, 0)
    d.pie(50, 74, 20, 20, 160)


@of("wax", "shell", 0.085, 1.0, about="spirals like snail shells")
def _(d):
    d.c(lambda t: (50 + (4 + 34 * t) * cos(t * 5 * pi), 50 + (4 + 34 * t) * sin(t * 5 * pi)), 6, n=90)
    [d.e(50 + 46 * cos(k * pi / 6), 50 + 46 * sin(k * pi / 6), 2.6, v=0.7) for k in range(12)]


@of("wax", "bird", 0.11, 0.9, flip=True, about="the swallow of the famous wax print")
def _(d):
    d.p(
        [
            (6, 38),
            (18, 32),
            (34, 36),
            (52, 10),
            (90, 4),
            (66, 22),
            (56, 40),
            (72, 48),
            (96, 62),
            (70, 58),
            (92, 80),
            (56, 56),
            (34, 52),
            (18, 44),
        ]
    )
    d.e(18, 37, 1.8, v=0)
    d.p([(56, 14), (74, 10), (58, 24)], 0)


@of("bogolan", "arrows", 0.08, 1.0, 0, about="rows of arrows, dots and bars")
def _(d):
    d.b(0, 2, 100, 7)
    d.b(0, 60, 100, 65)
    for x in (0, 33.3, 66.6):
        d.line([(x + 5, 52), (x + 17, 18), (x + 29, 52)], 6)
        d.e(x + 17, 45, 4)
        d.e(x + 17, 82, 7)
        d.b(x + 32, 72, x + 36, 93, 0.7)


@of("bogolan", "mudcloth", 0.09, 1.0, 0, about="lozenges and crosses in frames")
def _(d):
    d.b(0, 0, 100, 4)
    d.b(0, 0, 4, 100)
    d.b(50, 0, 54, 100)
    d.b(0, 50, 100, 54)
    for x, y in ((29, 27), (79, 77)):
        d.p([(x, y - 18), (x + 18, y), (x, y + 18), (x - 18, y)])
        d.p([(x, y - 9), (x + 9, y), (x, y + 9), (x - 9, y)], 0)
    for x, y in ((79, 27), (29, 77)):
        d.line([(x - 13, y - 13), (x + 13, y + 13)], 5)
        d.line([(x + 13, y - 13), (x - 13, y + 13)], 5)
        [d.e(x + a, y + b, 3) for a, b in ((0, 15), (0, -15), (15, 0), (-15, 0))]


@of("kente", "steps", 0.1, 0.8, 0, about="stepped blocks between bars")
def _(d):
    for k in range(4):
        d.b(6 + 10 * k, 38 - 9 * k, 94 - 10 * k, 47 - 9 * k, (1, 0.55)[k % 2])
    for y in (54, 62, 70):
        d.b(0, y, 100, y + 4, (1, 0.6, 1)[(y - 54) // 8])


@of("kente", "strips", 0.09, 1.0, 0.0, about="narrow strips sewn side by side")
def _(d):
    for k in range(4):
        x = 25 * k
        o = (0, 50, 25, 75)[k]
        for y in range(-100, 100, 100):
            d.b(x + 1, y + o, x + 24, y + o + 26)
            [d.b(x + 1, y + o + 34 + 9 * q, x + 24, y + o + 38 + 9 * q, 0.6) for q in range(4)]
            d.p([(x + 12.5, y + o + 3), (x + 21, y + o + 13), (x + 12.5, y + o + 23), (x + 4, y + o + 13)], 0)


@of("triangles", "ndebele", 0.11, 0.9, 0, about="house walls of the Ndebele")
def _(d):
    d.b(0, 0, 100, 4)
    for k, v in ((0, 1), (9, 0), (18, 0.6)):
        d.p([(4 + k, 60 - k * 0.3), (50, 10 + k * 1.1), (96 - k, 60 - k * 0.3)], v)
    for k in range(4):
        d.b(6 + 24 * k, 66, 22 + 24 * k, 72)
        d.b(10 + 24 * k, 72, 18 + 24 * k, 84, 0.6)


@of("triangles", "beads", 0.08, 0.7, 0, about="beadwork: two rows of points that meet")
def _(d):
    for x in (0, 50):
        d.p([(x, 2), (x + 50, 2), (x + 25, 32)])
        d.p([(x, 68), (x + 50, 68), (x + 25, 38)], 0.55)
    for x in (0, 50):
        d.p([(x, 26), (x + 7, 35), (x, 44), (x - 7, 35)])


@of("leopard", "rosettes", 0.09, 0.9, about="large open rosettes")
def _(d):
    for x, y, s, o in ((28, 26, 1, 0), (74, 40, 1.1, 40), (30, 70, 0.8, 80)):
        d.e(x, y, 10 * s, 9 * s, 0.45)
        [d.arc(x, y, 16 * s, a + o, a + o + 58, 7 * s) for a in (0, 85, 175, 265)]
    for x, y in ((56, 10), (54, 70), (92, 74)):
        d.e(x, y, 4, 3)


@of("leopard", "paws", 0.07, 1.0, about="paw prints")
def _(d):
    d.p([(50, 48), (66, 60), (72, 76), (62, 84), (50, 80), (38, 84), (28, 76), (34, 60)])
    [d.e(x, y, 7.5, 10.5, 1, a) for x, y, a in ((24, 46, -22), (40, 28, -8), (60, 28, 8), (76, 46, 22))]


@of("petals", "hibiscus", 0.09, 1.0, about="the hibiscus with its long pistil")
def _(d):
    for k in range(5):
        a = 90 + 72 * k
        x, y = 50 + 24 * cos(np.radians(a)), 50 - 24 * sin(np.radians(a))
        d.e(x, y, 22, 17, (1, 0.7)[k % 2], -a)
        d.line([(50, 50), (x + 8 * cos(np.radians(a)), y - 8 * sin(np.radians(a)))], 1.6, 0)
    d.c(lambda t: (50 + 30 * t, 50 - 22 * t), 5, 0)
    d.c(lambda t: (50 + 30 * t, 50 - 22 * t), 2.6)
    d.e(81, 27, 3.6)


@of("petals", "lotus", 0.105, 0.7, about="the lotus on the water")
def _(d):
    for a, v in ((18, 0.5), (162, 0.5), (42, 0.75), (138, 0.75)):
        d.leaf(50, 56, 44, 17, a, v)
    for a in (66, 114):
        d.leaf(50, 57, 45, 17, a, 1)
    d.leaf(50, 58, 50, 19, 90, 0.8)
    d.line([(14, 62), (86, 62)], 3)


@of("petals", "sunflower", 0.085, 1.0, about="a full round flower")
def _(d):
    [d.leaf(50, 50, 46, 12, 22.5 * k, 1) for k in range(16)]
    d.e(50, 50, 20, v=0)
    d.e(50, 50, 16, v=0.75)
    for x in range(38, 64, 6):
        [d.e(x, y, 1.3, v=0) for y in range(38, 64, 6) if np.hypot(x - 50, y - 50) < 13]


@of("petals", "blossom", 0.09, 1.0, about="cherry blossom and loose petals")
def _(d):
    for k in range(5):
        a = np.radians(90 + 72 * k)
        x, y = 40 + 17 * cos(a), 42 - 17 * sin(a)
        d.e(x, y, 13)
        d.p(
            [
                (40 + 32 * cos(a), 42 - 32 * sin(a)),
                (40 + 32 * cos(a - 0.2), 42 - 32 * sin(a - 0.2)),
                (40 + 24 * cos(a), 42 - 24 * sin(a)),
                (40 + 32 * cos(a + 0.2), 42 - 32 * sin(a + 0.2)),
            ],
            0,
        )
    d.e(40, 42, 4, v=0)
    d.leaf(80, 74, 17, 11, 30, 0.6)
    d.leaf(76, 24, 15, 10, 120, 0.6)
    d.leaf(24, 90, 15, 10, 10, 0.6)


@of("seigaiha", "clouds", 0.12, 0.6, about="curling clouds of East Asia")
def _(d):
    for x, y, a in ((30, 34, 15), (50, 24, 18), (70, 34, 14)):
        d.e(x, y, a)
        d.arc(x, y, a * 0.55, 20, 290, 2.8, 0)
    d.b(12, 38, 88, 48)
    d.line([(4, 46), (96, 46)], 5)
    d.line([(24, 55), (72, 55)], 3.6, 0.6)


@of("seigaiha", "bigwaves", 0.095, 0.5, about="overlapping fans of water, wide")
def _(d):
    for y in (50, 100):
        for k, v in ((50, 1), (43, 0), (36, 0.7), (29, 0), (20, 1), (13, 0)):
            d.e(50 + (y == 100) * 50, y, k, v=v)


@of("feathers", "peacock", 0.08, 1.2, about="peacock eyes")
def _(d):
    d.p([(50, 116), (24, 70), (16, 44), (28, 18), (50, 8), (72, 18), (84, 44), (76, 70)], 0.5)
    d.e(50, 42, 24, 27)
    d.e(50, 46, 16, 18, 0)
    d.e(50, 50, 9, 10)
    d.line([(50, 72), (50, 116)], 3)


@of("feathers", "crest", 0.09, 0.95, about="a fan of long feathers")
def _(d):
    for a in (30, 54, 78, 102, 126, 150):
        x, y = 50 + 58 * cos(np.radians(a)), 82 - 58 * sin(np.radians(a))
        d.leaf(50, 82, 70, 13, a, 1)
        d.line([(50, 82), (x, y)], 1.5, 0)
        d.e(x, y, 2.6, v=0)


@of("feathers", "single", 0.07, 1.4, flip=True, about="a loose feather")
def _(d):
    d.leaf(38, 122, 118, 36, 76)
    d.line([(34, 134), (64, 14)], 2.4, 0)
    for t in (0.3, 0.5, 0.7):
        x, y = 38 + 26 * t, 120 - 108 * t
        d.p([(x, y), (x + 24, y - 14), (x + 24, y - 8)], 0)


@of("azulejo", "star", 0.075, 1.0, 0, about="tiles that form a star where they meet")
def _(d):
    d.b(0, 0, 1.8, 100, 0.5)
    d.b(0, 0, 100, 1.8, 0.5)
    for x, y in ((0, 0), (100, 0), (0, 100), (100, 100)):
        d.p(star(x, y, 8, 40, 22))
        d.p(star(x, y, 8, 26, 14), 0)
        d.e(x, y, 9)
    for a in range(4):
        d.leaf(50, 50, 26, 13, 90 * a, 1)
        d.leaf(50, 50, 20, 8, 45 + 90 * a, 0.6)


@of("azulejo", "scroll", 0.085, 1.0, 0, about="tiles with scrolls")
def _(d):
    for sx in (-1, 1):
        for sy in (-1, 1):
            d.c(lambda t: (50 + sx * (6 + 30 * t + 10 * sin(3 * pi * t) * t), 50 + sy * (40 - 34 * t * t)), 4.5)
            d.e(50 + sx * 26, 50 + sy * 22, 5.5, v=0.7)
    d.p(star(50, 50, 4, 17, 7))
    [d.pie(x, y, 14, 0, 360) for x, y in ((0, 0), (100, 0), (0, 100), (100, 100))]


@of("tiles", "kilim", 0.1, 0.9, 0.5, about="kilim: stepped lozenges with hooks")
def _(d):
    for k, v in ((0, 1), (2, 0), (3, 0.6), (5, 1)):
        for q in range(7 - k):
            d.b(50 - 7 * (7 - k - q), 45 - 6 * (q + 1), 50 + 7 * (7 - k - q), 45 + 6 * (q + 1), v)
    for x in (0, 100):
        d.line([(x, 6), (x, 24)], 5)
        d.line([(x - 9, 15), (x + 9, 15)], 5)


@of("tiles", "crossstitch", 0.085, 1.0, 0, about="cross-stitch: the eight-pointed flower of village shirts")
def _(d):
    g = [
        "....#.#....",
        "...##.##...",
        "..###.###..",
        ".####.####.",
        "#####.#####",
        "...........",
        "#####.#####",
        ".####.####.",
        "..###.###..",
        "...##.##...",
        "....#.#....",
    ]
    for j, row in enumerate(g):
        [d.b(6 + 8 * i, 6 + 8 * j, 13 + 8 * i, 13 + 8 * j) for i, c in enumerate(row) if c == "#"]
    for x, y in ((0, 0), (100, 0), (0, 100), (100, 100)):
        d.p(star(x, y, 4, 13, 13), 0.6)


@of("tiles", "zigfret", 0.09, 0.8, 0, about="woven zigzags with small lozenges")
def _(d):
    for y, w, v in ((14, 7, 1), (28, 4, 0.6)):
        d.line([(-25, y + 18), (0, y), (25, y + 18), (50, y), (75, y + 18), (100, y), (125, y + 18)], w, v)
    for x in (25, 75):
        d.p([(x, 54), (x + 9, 64), (x, 74), (x - 9, 64)])
    for x in (0, 50, 100):
        d.p([(x, 57), (x + 6, 64), (x, 71), (x - 6, 64)], 0.6)


@of("keffiyeh", "olive", 0.09, 1.0, 0, about="olive leaves over the net")
def _(d):
    for x in range(0, 101, 20):
        d.line([(x, 0), (x + 24, 24), (x, 48)], 2.2, 0.6)
    d.b(0, 52, 100, 55)
    d.b(0, 94, 100, 97)
    d.line([(0, 74), (100, 74)], 2.2)
    [d.leaf(6 + 20 * k, 74, 21, 8, s * 42) for k in range(5) for s in (-1, 1)]


@of("keffiyeh", "tatreez", 0.09, 1.0, 0, about="the embroidered cypress and star of Palestine")
def _(d):
    for k in range(6):
        d.b(25 - 3 * (k + 1), 10 + 9 * k, 25 + 3 * (k + 1), 17 + 9 * k)
    d.b(22, 64, 28, 74)
    d.p(star(75, 40, 8, 21, 10))
    d.p(star(75, 40, 4, 8, 4), 0)
    d.line([(0, 90), (12.5, 80), (25, 90), (37.5, 80), (50, 90), (62.5, 80), (75, 90), (87.5, 80), (100, 90)], 4, 0.7)


@of("nordic", "reindeer", 0.1, 1.0, 0, about="knitted reindeer")
def _(d):
    rows = [
        "#.#.#......",
        "#.#.#......",
        ".###.......",
        "..#........",
        "###........",
        "####.....#.",
        "..########.",
        "..########.",
        "..########.",
        "..#.#..#.#.",
        "..#.#..#.#.",
        "..#.#..#.#.",
    ]
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            if c == "#":
                d.b(14 + 6.5 * i, 4 + 6.5 * j, 20 + 6.5 * i, 10 + 6.5 * j)
    for k in range(5):
        d.p([(20 * k, 98), (20 * k + 10, 86), (20 * k + 20, 98)], 0.6)


@of("nordic", "selburose", 0.1, 1.0, about="the eight-petalled rose of the mittens")
def _(d):
    for k in range(8):
        a = k * pi / 4 + pi / 8

        def b(r, o, a=a):
            return (50 + r * cos(a + o), 50 + r * sin(a + o))

        d.p([b(5, 0), b(30, 0.33), b(45, 0), b(30, -0.33)], (1, 0.65)[k % 2])


@of("woven", "basket", 0.07, 1.0, 0, about="a diagonal basket weave")
def _(d):
    for k in range(-2, 5):
        d.line([(25 * k, 0), (25 * k + 100, 100)], 11, 0.9)
    for i in range(5):
        for j in range(5):
            if (i + j) % 2 == 0:
                x, y = 25 * i, 25 * j
                d.line([(x - 11, y + 11), (x + 11, y - 11)], 15, 0)
                d.line([(x - 11, y + 11), (x + 11, y - 11)], 10, 0.55)


@of("woven", "hat", 0.1, 0.7, 0, about="the bands of a woven hat (vueltiao)")
def _(d):
    d.b(0, 2, 100, 8)
    d.b(0, 56, 100, 62)
    for x in (0, 50):
        d.p([(x + 3, 50), (x + 25, 14), (x + 47, 50)])
        d.p([(x + 14, 47), (x + 25, 29), (x + 36, 47)], 0)
        d.p([(x + 40, 14), (x + 60, 14), (x + 50, 30)], 0.6)


@of("scales", "hops", 0.075, 1.2, about="hops (towns of beer)")
def _(d):
    for j, n in enumerate((2, 3, 3, 2, 1)):
        [d.leaf(50 + 18 * (q - (n - 1) / 2), 30 + 15 * j, 30, 21, -90, (1, 0.65)[(q + j) % 2]) for q in range(n)]
    d.line([(50, 28), (54, 8)], 4)
    d.leaf(52, 20, 34, 18, 170, 0.8)
    d.leaf(52, 20, 34, 18, 10, 0.8)


@of("scales", "mug", 0.085, 1.0, about="a mug of beer")
def _(d):
    d.b(22, 32, 66, 88)
    d.arc(66, 58, 16, -90, 90, 6)
    [d.e(x, y, 10) for x, y in ((26, 28), (40, 22), (54, 24), (64, 30))]
    d.b(20, 36, 68, 39, 0)
    [d.b(x, 46, x + 5, 80, 0) for x in (30, 42, 54)]


# ---------------------------------------------------------------- motifs of one land


# ---- Oceania
@land("koru", "NZ", "the koru, the unrolling fern of Maori carving", 0.1, 1.0, flip=True)
def _(d):
    d.c(lambda t: (56 + (4 + 30 * t) * cos(t * 4 * pi), 40 - (4 + 30 * t) * sin(t * 4 * pi)), 9, n=90)
    d.e(56, 40, 8)
    d.c(lambda t: (90 - 74 * t**1.5, 40 + 52 * t**0.6), 9)
    d.leaf(30, 78, 26, 11, 120, 0.6)


@land("kiwi", "NZ", "the kiwi, the bird that gives New Zealanders their name", 0.09, 0.85, flip=True)
def _(d):
    d.e(56, 38, 27, 21, 1, -8)
    d.e(28, 26, 12, 10)
    d.line([(20, 28), (2, 50)], 3)
    d.line([(50, 56), (46, 74), (36, 76)], 3.5)
    d.line([(64, 56), (66, 74), (56, 76)], 3.5)
    d.e(25, 23, 1.8, v=0)


@land("silverfern", "NZ", "the silver fern, the emblem of New Zealand", 0.11, 0.9, flip=True)
def _(d):
    def c(t):
        return (14 + 70 * t, 82 - 66 * t**0.8)

    d.c(c, 2.4)
    for t in np.linspace(0.08, 0.97, 15):
        x, y = c(t)
        for s in (-1, 1):
            d.leaf(x, y, 34 * (1.08 - t), 5.5, 42 + s * 52)


@land("kowhaiwhai", "NZ", "kowhaiwhai, the painted rafters of the Maori meeting house", 0.12, 0.6, 0)
def _(d):
    d.c(lambda t: (100 * t, 30 + 13 * sin(2 * pi * t)), 7)
    for x, y, s in ((25, 24, 1), (75, 36, -1)):
        d.c(lambda t: (x + (3 + 12 * t) * cos(t * 3 * pi) * s, y + s * (3 + 12 * t) * sin(t * 3 * pi)), 5)
        d.e(x, y, 4.5)
    d.b(0, 1, 100, 4, 0.6)


@land(
    "fishhook",
    "NZ CK PF WS TO",
    "the carved fish hook, a sign of the sea peoples of the Pacific",
    0.075,
    1.15,
    flip=True,
)
def _(d):
    d.line([(60, 14), (62, 64)], 11)
    d.arc(43, 66, 19, 180, 360, 11, 1, 26)
    d.p([(18, 68), (24, 38), (33, 56), (30, 70)])
    d.e(60, 13, 9)
    d.e(60, 13, 4, v=0)
    d.b(52, 26, 72, 29, 0)


@land("tapa", "FJ WS TO AS PF CK NC VU SB PG NU TV WF", "tapa, the bark cloth printed in the islands", 0.12, 1.0, 0)
def _(d):
    d.b(0, 0, 100, 3)
    d.b(0, 0, 3, 100)
    d.b(50, 0, 53, 100)
    d.b(0, 50, 100, 53)
    for a in (0, 90, 180, 270):
        d.leaf(27, 27, 22, 11, a + 45)
    for k in range(5):
        d.p([(56 + 9 * k, 48), (60.5 + 9 * k, 28), (65 + 9 * k, 48)])
        d.p([(56 + 9 * k, 6), (60.5 + 9 * k, 25), (65 + 9 * k, 6)], 0.6)
    for k in range(4):
        d.line([(6, 60 + 10 * k), (27, 66 + 10 * k), (48, 60 + 10 * k)], 3.5)
    d.p(star(77, 77, 8, 20, 9))


@land("turtle", "oceania MV SC CV BB KY CR", "the sea turtle, which comes back to its own beach", 0.1, 1.0)
def _(d):
    for x, y, a in ((30, 34, 150), (70, 34, 30), (34, 70, 225), (66, 70, 315)):
        d.leaf(x, y, 30, 15, a)
    d.e(50, 18, 8, 10)
    d.e(50, 52, 23, 28)
    d.p([(50, 38), (60, 46), (60, 58), (50, 66), (40, 58), (40, 46)], 0.4)
    for a in (90, 30, -30, -90, -150, 150):
        r = np.radians(a)
        d.line([(50 + 13 * cos(r), 52 - 14 * sin(r)), (50 + 23 * cos(r), 52 - 28 * sin(r))], 2, 0)


@land(
    "frangipani",
    "FJ WS TO AS PF CK NC VU SB PG NU TV WF LK MV LA",
    "the frangipani, worn behind the ear and strung in garlands",
    0.075,
    1.0,
)
def _(d):
    for k in range(5):
        a = 90 + 72 * k
        r = np.radians(a)
        d.e(50 + 23 * cos(r), 50 - 23 * sin(r), 23, 13, (1, 0.75)[k % 2], -a + 14)
        d.line([(50, 50), (50 + 14 * cos(r), 50 - 14 * sin(r))], 3, 0)


# ---- Africa
@land(
    "baobab",
    "SN GM ML BF NE BJ TG GH MG BW ZW ZM MW MZ TZ KE SD",
    "the baobab, the great tree of the savannah",
    0.11,
    0.95,
)
def _(d):
    d.p([(34, 86), (38, 60), (36, 40), (64, 40), (62, 60), (66, 86)])
    for x, y in ((14, 28), (30, 14), (50, 8), (70, 14), (86, 28)):
        d.line([(50 + (x - 50) * 0.3, 44), (50 + (x - 50) * 0.7, y + 12), (x, y)], 5)
        d.e(x, y, 10, 6)


@land("drum", "west_africa central_africa BI RW UG", "the drum, the voice of the village", 0.075, 1.2)
def _(d):
    d.p([(20, 20), (80, 20), (62, 66), (68, 110), (32, 110), (38, 66)])
    d.e(50, 20, 30, 8)
    d.e(50, 20, 24, 5, 0)
    for k in range(4):
        d.line([(26 + 12 * k, 30), (32 + 12 * k, 56), (38 + 12 * k, 30)], 2, 0)
    d.b(38, 64, 62, 68, 0)


@land("adinkra", "GH", "adinkra, the stamped signs of the Akan: the heart that looks back", 0.09, 0.95)
def _(d):
    d.p([(50, 88), (14, 48), (12, 28), (24, 14), (40, 16), (50, 28), (60, 16), (76, 14), (88, 28), (86, 48)])
    for s in (-1, 1):
        d.c(lambda t: (50 + s * (18 + (4 + 9 * t) * cos(t * 3 * pi)), 38 - (4 + 9 * t) * sin(t * 3 * pi)), 4, 0)
        d.c(lambda t: (50 + s * (4 + 8 * t) * sin(t * 2.4 * pi), 84 - 24 * t), 3.4, 0)


@land("cowrie", "BJ TG NG GH CI NE BF CM MV", "the cowrie shell, once the money of West Africa", 0.05, 1.15)
def _(d):
    d.e(50, 57, 32, 46)
    d.c(lambda t: (50 + 5 * sin(t * 2 * pi), 20 + 74 * t), 9, 0)
    for k in range(7):
        d.line([(38, 27 + 10 * k), (62, 27 + 10 * k)], 2.6, 0)


@land(
    "elephant",
    "TH LA LK IN BW CI KE TZ ZM GA CF CG",
    "the elephant, the largest animal on land",
    0.105,
    0.85,
    flip=True,
)
def _(d):
    d.e(58, 34, 32, 22)
    d.e(28, 30, 17, 17)
    d.c(lambda t: (15 - 6 * sin(t * pi) - 2 * t, 32 + 38 * t), 7)
    for x in (38, 48, 70, 80):
        d.b(x - 5, 44, x + 5, 78)
    d.e(37, 30, 11, 15, 0)
    d.e(39, 30, 10, 14)
    d.e(22, 27, 2, v=0)
    d.c(lambda t: (18 - 10 * t, 44 + 10 * t - 8 * t * t), 3, 0.5)
    d.line([(89, 30), (95, 48)], 2.4)


@land("giraffe", "KE TZ NE UG ZM NA BW ZW", "the coat of the giraffe", 0.09, 0.95, 0)
def _(d):
    for q in (
        [(4, 6), (30, 3), (38, 20), (26, 38), (6, 34)],
        [(38, 4), (66, 6), (70, 26), (52, 36), (44, 20)],
        [(74, 5), (97, 8), (96, 32), (78, 28)],
        [(6, 42), (26, 46), (32, 66), (16, 78), (3, 64)],
        [(34, 42), (52, 42), (66, 54), (56, 74), (38, 66)],
        [(74, 34), (95, 40), (96, 62), (74, 66), (68, 48)],
        [(20, 82), (36, 72), (54, 80), (48, 92), (22, 92)],
        [(62, 76), (74, 72), (96, 72), (94, 90), (62, 91)],
    ):
        d.p(q)


@land("shield", "KE TZ SZ LS ZA UG", "the shield and spears of the warriors", 0.08, 1.35)
def _(d):
    for s in (-1, 1):
        d.line([(50 - s * 26, 122), (50 + s * 26, 22)], 3.2, 0.7)
        d.leaf(50 + s * 24, 27, 24, 9, 90 - s * 27, 0.7)
    d.leaf(50, 122, 108, 52, 90)
    d.leaf(50, 108, 80, 32, 90, 0)
    d.leaf(50, 98, 60, 18, 90)


@land("mokorotlo", "LS", "the mokorotlo, the straw hat of the Basotho", 0.1, 0.85)
def _(d):
    d.p([(6, 74), (42, 24), (58, 24), (94, 74)])
    d.e(50, 74, 44, 6)
    d.arc(50, 15, 7, 0, 360, 4)
    for y in (36, 48, 60):
        d.line([(50 - (y - 16) * 0.72, y), (50, y + 5), (50 + (y - 16) * 0.72, y)], 2.6, 0)


@land("ethiocross", "ET ER", "the woven cross of Ethiopia", 0.085, 1.15)
def _(d):
    d.p(
        [
            (50, 6),
            (62, 22),
            (56, 30),
            (74, 28),
            (92, 46),
            (74, 64),
            (56, 62),
            (62, 70),
            (50, 86),
            (38, 70),
            (44, 62),
            (26, 64),
            (8, 46),
            (26, 28),
            (44, 30),
            (38, 22),
        ]
    )
    for x, y in ((50, 20), (50, 72), (24, 46), (76, 46)):
        d.p([(x, y - 7), (x + 7, y), (x, y + 7), (x - 7, y)], 0)
    d.p(star(50, 46, 4, 12, 5), 0)
    d.b(46, 84, 54, 110)


@land("lotuscolumn", "EG SD", "the papyrus and the lotus of the Nile", 0.07, 1.4)
def _(d):
    d.line([(50, 136), (50, 60)], 6)
    for a, v in ((90, 1), (60, 0.6), (120, 0.6), (38, 1), (142, 1)):
        d.leaf(50, 64, 54, 17, a, v)
    d.p([(36, 60), (64, 60), (56, 74), (44, 74)])
    for s in (-1, 1):
        d.c(lambda t: (50 + s * 26 * sin(t * pi / 2), 134 - 38 * t), 3.4, 0.7)
        d.leaf(50 + s * 26, 98, 20, 11, 90, 0.7)


@land("ankh", "EG", "the ankh, the sign of life of the Pharaohs", 0.06, 1.35)
def _(d):
    d.e(50, 32, 20, 27)
    d.e(50, 32, 11, 18, 0)
    d.p([(46, 58), (54, 58), (59, 126), (41, 126)])
    d.p([(52, 64), (84, 58), (84, 76), (52, 70), (48, 70), (16, 76), (16, 58), (48, 64)])


@land("tuareg", "NE ML DZ LY BF MR", "the cross of Agadez, the silver of the Tuareg", 0.075, 1.35)
def _(d):
    d.e(50, 28, 18, 18)
    d.e(50, 28, 9.5, 9.5, 0)
    d.p([(50, 42), (58, 62), (90, 76), (58, 90), (50, 128), (42, 90), (10, 76), (42, 62)])
    d.p([(50, 66), (60, 76), (50, 86), (40, 76)], 0)
    for x, y in ((10, 76), (90, 76), (50, 126)):
        d.e(x, y, 5)


@land("zellij", "MA DZ TN", "zellij, the cut tiles of the fountains and the courtyards", 0.085, 1.0, 0)
def _(d):
    for x, y in ((50, 50), (0, 0), (0, 100)):
        d.p(star(x, y, 8, 31, 23))
        d.p(star(x, y, 8, 25, 18), 0)
        d.p(star(x, y, 8, 16, 8))
    for x, y in ((50, 0), (50, 100), (0, 50)):
        d.p([(x, y - 14), (x + 14, y), (x, y + 14), (x - 14, y)], 0.6)


# ---- the Americas
@land("cactus", "MX AW CW BQ", "the cactus of the dry land", 0.085, 1.15)
def _(d):
    d.line([(50, 104), (50, 20)], 17)
    d.line([(50, 72), (22, 72), (22, 44)], 11)
    d.line([(50, 60), (78, 60), (78, 30)], 11)
    for x, y0, y1 in ((46, 20, 100), (54, 20, 100)):
        d.line([(x, y0), (x, y1)], 1.8, 0)
    d.b(14, 104, 86, 108, 0.6)


@land("papelpicado", "MX", "papel picado, the cut paper of the feasts", 0.11, 0.85, 0)
def _(d):
    d.b(0, 2, 100, 5)
    d.p(
        [
            (5, 8),
            (95, 8),
            (95, 64),
            (86, 74),
            (77, 64),
            (68, 74),
            (59, 64),
            (50, 74),
            (41, 64),
            (32, 74),
            (23, 64),
            (14, 74),
            (5, 64),
        ]
    )
    for a in range(0, 360, 45):
        r = np.radians(a)
        d.leaf(50 + 5 * cos(r), 36 - 5 * sin(r), 18, 9, a, 0)
    for x in (18, 82):
        d.p([(x, 16), (x + 7, 26), (x, 36), (x - 7, 26)], 0)
        d.e(x, 50, 5, v=0)


@land("llama", "PE BO", "the llama of the high plains", 0.09, 1.1, flip=True)
def _(d):
    d.e(58, 60, 28, 16)
    d.line([(36, 58), (30, 22)], 12)
    d.p([(36, 14), (34, 30), (12, 30), (12, 22), (26, 14)])
    d.leaf(32, 18, 16, 6, 80)
    d.leaf(26, 18, 15, 5, 95)
    for x in (38, 48, 70, 80):
        d.b(x - 3, 66, x + 3, 102)
    d.leaf(84, 56, 16, 9, 40)
    d.p([(50, 42), (70, 42), (74, 64), (46, 64)], 0.45)


@land("maize", "GT HN SV NI BO MX PY PE EC", "maize, the corn of the Maya and the Inca", 0.075, 1.4)
def _(d):
    d.e(50, 58, 20, 46)
    for x in (37, 45.6, 54.3, 63):
        d.line([(x, 14), (x, 100)], 1.8, 0)
    for y in range(18, 100, 9):
        d.line([(30, y), (70, y)], 1.8, 0)
    d.leaf(48, 126, 82, 30, 122, 0.65)
    d.leaf(52, 126, 82, 30, 58, 0.65)
    d.b(47, 118, 53, 136)


@land("hummingbird", "PE", "the hummingbird drawn on the desert of Nazca", 0.14, 0.85, flip=True)
def _(d):
    d.line([(12, 42), (32, 42)], 3.4)
    d.arc(38, 42, 7, 0, 360, 3.4)
    d.p([(43, 36), (60, 36), (72, 42), (60, 48), (43, 48)])
    for s in (-1, 1):
        for k in range(4):
            d.line([(46 + 5 * k, 42 + s * 5), (50 + 9 * k, 42 + s * (37 - 4 * k))], 3.4)
    for k in (-2, -1, 0, 1, 2):
        d.line([(70, 42), (92, 42 + 6 * k)], 3)


@land("mate", "UY PY AR", "mate, the gourd that goes from hand to hand", 0.075, 1.15, flip=True)
def _(d):
    d.e(46, 72, 30, 32)
    d.p([(30, 34), (62, 34), (66, 52), (26, 52)])
    d.b(26, 34, 66, 41, 0.55)
    d.b(14, 62, 78, 65, 0)
    d.b(14, 78, 78, 81, 0)
    d.line([(50, 36), (72, 8), (84, 10)], 4)


@land("sugarcane", "CU DO HT JM BB KN GP MQ TT GY BZ MU FJ SZ", "sugar cane, the crop that made these lands", 0.07, 1.5)
def _(d):
    for x, o in ((24, 0), (52, 14), (80, 6)):
        for k in range(5):
            d.b(x - 6, 34 + o + 23 * k, x + 6, 54 + o + 23 * k)
        for a in (55, 90, 125):
            d.leaf(x, 34 + o, 34, 8, a, 0.65)


@land("pineapple", "AG MQ GP BJ CR DO", "the pineapple, a sign of welcome", 0.07, 1.45)
def _(d):
    d.e(50, 94, 27, 40)
    for k in range(-5, 6):
        d.line([(50 + 13 * k - 40, 54), (50 + 13 * k + 40, 134)], 2.2, 0)
        d.line([(50 + 13 * k + 40, 54), (50 + 13 * k - 40, 134)], 2.2, 0)
    for a, n in ((90, 50), (66, 44), (114, 44), (44, 34), (136, 34)):
        d.leaf(50, 58, n, 13, a, (1, 0.65)[a in (66, 114)])


@land("conch", "BS TC AG GD LC VC KY VG AI", "the queen conch, the shell of the Caribbean", 0.095, 0.9, flip=True)
def _(d):
    for x, y, a, b in (
        (14, 44, 6, 7),
        (24, 44, 9, 12),
        (37, 43, 12, 18),
        (55, 44, 18, 27),
    ):  # its turns, larger and larger
        d.e(x, y, a, b)
    for x, y, a in ((22, 33, 110), (34, 27, 105), (48, 20, 98), (64, 20, 80)):
        d.leaf(x, y + 2, 16, 9, a)
    d.p([(56, 18), (84, 10), (94, 34), (86, 64), (54, 80), (62, 50)])
    d.p([(68, 28), (82, 22), (86, 38), (78, 58), (66, 66), (72, 46)], 0)
    for x in (19, 30, 44):
        d.arc(x - 6, 44, 9, -62, 62, 2, 0, 20)


@land("steelpan", "TT", "the steelpan, born in Port of Spain", 0.09, 1.0)
def _(d):
    d.e(50, 50, 44)
    d.e(50, 50, 38, v=0.35)
    for k in range(8):
        d.e(50 + 27 * cos(k * pi / 4), 50 + 27 * sin(k * pi / 4), 9, 8)
    for k in range(4):
        d.e(50 + 9.5 * cos(k * pi / 2), 50 + 9.5 * sin(k * pi / 2), 5)


@land("maple", "CA", "the maple leaf", 0.085, 1.05)
def _(d):
    half = [
        (50, 6),
        (58, 22),
        (68, 17),
        (64, 42),
        (78, 28),
        (81, 36),
        (95, 33),
        (90, 48),
        (96, 54),
        (72, 73),
        (75, 81),
        (52, 77),
        (53, 100),
    ]
    d.p(half + [(100 - x, y) for x, y in half[::-1]])


# ---- Europe
@land("shamrock", "IE", "the shamrock of Saint Patrick", 0.075, 1.0)
def _(d):
    for a in (90, 210, 330):
        r = np.radians(a)
        for o in (-0.42, 0.42):
            d.e(50 + 25 * cos(r + o), 44 - 25 * sin(r + o), 14)
        d.p(
            [
                (50, 44),
                (50 + 32 * cos(r + 0.5), 44 - 32 * sin(r + 0.5)),
                (50 + 32 * cos(r - 0.5), 44 - 32 * sin(r - 0.5)),
            ]
        )
    d.c(lambda t: (50 + 12 * t * t, 44 + 50 * t), 5)


@land("edelweiss", "CH AT LI", "the edelweiss of the Alps", 0.08, 1.0)
def _(d):
    for k in range(6):
        d.leaf(50, 50, 46, 17, 60 * k)
        d.leaf(50, 50, 32, 12, 60 * k + 30, 0.6)
    d.e(50, 50, 14, v=0)
    for k in range(6):
        d.e(50 + 7.5 * cos(k * pi / 3), 50 + 7.5 * sin(k * pi / 3), 3.6)
    d.e(50, 50, 3.6)


@land("cowbell", "CH AT LI", "the bell of the herds that come down from the Alps", 0.075, 1.15)
def _(d):
    d.arc(50, 22, 13, 0, 180, 5)
    d.p([(34, 22), (66, 22), (74, 58), (84, 90), (16, 90), (26, 58)])
    d.e(50, 96, 8, 7)
    d.b(27, 36, 73, 48, 0)
    d.p(star(50, 68, 4, 13, 5), 0)


@land("dalahorse", "SE", "the painted wooden horse of Dalarna", 0.09, 1.0, flip=True)
def _(d):
    d.p(
        [
            (10, 34),
            (12, 26),
            (26, 12),
            (34, 8),
            (36, 14),
            (44, 24),
            (48, 40),
            (76, 40),
            (88, 48),
            (88, 90),
            (74, 90),
            (72, 68),
            (46, 68),
            (44, 90),
            (30, 90),
            (28, 50),
            (24, 36),
            (14, 40),
        ]
    )
    d.p([(50, 40), (70, 40), (68, 56), (52, 56)], 0)
    d.e(60, 48, 4)
    d.c(lambda t: (38 - 6 * t, 24 + 20 * t), 3, 0)


@land("tulip", "NL TR", "the tulip, which came from the gardens of the Ottomans to Holland", 0.07, 1.4)
def _(d):
    d.p([(50, 62), (28, 52), (24, 30), (28, 12), (40, 26), (50, 8), (60, 26), (72, 12), (76, 30), (72, 52)])
    d.line([(50, 60), (50, 132)], 4.5)
    d.leaf(50, 130, 62, 17, 112, 0.65)
    d.leaf(50, 130, 54, 17, 66, 0.65)
    d.p([(47, 56), (50, 26), (53, 56)], 0)


@land("licitar", "HR", "the licitar, the honey heart given at the fairs", 0.085, 0.95)
def _(d):
    def heart(s, v):
        k = np.linspace(0, 2 * pi, 80)
        d.p(
            list(zip(50 + s * 16 * sin(k) ** 3, 42 - s * (13 * cos(k) - 5 * cos(2 * k) - 2 * cos(3 * k) - cos(4 * k)))),
            v,
        )

    heart(2.7, 1)
    heart(2.2, 0)
    heart(1.9, 0.55)
    d.p(star(50, 40, 6, 13, 6))


@land("linden", "SI CZ SK HR RS", "the leaf of the linden, the tree of the Slavs", 0.08, 1.15)
def _(d):
    d.p([(50, 92), (26, 74), (12, 50), (16, 28), (32, 18), (50, 28), (68, 18), (84, 28), (88, 50), (74, 74)])
    d.line([(50, 86), (50, 8)], 3, 0)
    d.line([(50, 28), (52, 4)], 4)
    for y in (42, 56, 70):
        for s in (-1, 1):
            d.line([(50, y), (50 + s * (92 - y) * 0.6, y - 4)], 2, 0)


@land("paprika", "HU", "the paprika drying on the walls of the farms", 0.065, 1.4)
def _(d):
    for x, s, y, v in ((32, -1, 12, 1), (68, 1, 22, 0.65)):
        left = [(x - 13 + s * 5 * t**3 + 12 * t**2.2, y + 22 + 92 * t) for t in np.linspace(0, 1, 16)]
        right = [(x + 13 + s * 5 * t**3 - 12 * t**2.2, y + 22 + 92 * t) for t in np.linspace(1, 0, 16)]
        d.p(left + right, v)
        d.e(x, y + 22, 13, 9, v)
        d.line([(x, y + 14), (x + s * 5, y)], 4)


@land("pysanka", "UA", "the pysanka, the painted egg", 0.075, 1.25)
def _(d):
    d.e(50, 62, 36, 50)
    d.b(10, 44, 90, 48, 0)
    d.b(10, 78, 90, 82, 0)
    d.line([(10, 72), (22, 54), (36, 72), (50, 54), (64, 72), (78, 54), (90, 72)], 4, 0)
    for x in (34, 50, 66):
        d.e(x, 92, 3.6, v=0)
    d.p(star(50, 30, 8, 12, 5), 0)


@land("maltese", "MT", "the eight-pointed cross of the Knights of Malta", 0.075, 1.0)
def _(d):
    for a in range(4):
        c, s = cos(a * pi / 2), sin(a * pi / 2)
        q = [(4, 0), (42, 22), (33, 0), (42, -22)]
        d.p([(50 + x * c - y * s, 50 + x * s + y * c) for x, y in q])


@land("lace", "BE CY SI", "the lace made by hand in the villages", 0.1, 1.0, 0)
def _(d):
    for x, y in ((50, 50), (0, 0), (0, 100)):
        d.arc(x, y, 31, 0, 360, 2.4)
        for k in range(10):
            d.arc(x + 25 * cos(k * pi / 5), y + 25 * sin(k * pi / 5), 6.5, 0, 360, 2)
            d.leaf(x, y, 18, 6, 36 * k)
    for x, y in ((50, 0), (50, 100), (0, 50)):
        d.arc(x, y, 9, 0, 360, 2.4, 0.7)


# ---- Asia
@land("dallah", "SA AE QA BH KW OM JO", "the dallah, the coffee pot of Arab welcome", 0.085, 1.2, flip=True)
def _(d):
    d.p(
        [
            (34, 106),
            (30, 92),
            (22, 78),
            (28, 62),
            (42, 50),
            (38, 36),
            (62, 36),
            (58, 50),
            (72, 62),
            (78, 78),
            (70, 92),
            (66, 106),
        ]
    )
    d.p([(38, 34), (50, 10), (62, 34)])
    d.e(50, 9, 4)
    d.p([(26, 66), (2, 38), (18, 42), (36, 54)])
    d.c(lambda t: (66 + 26 * sin(t * pi), 40 + 44 * t), 5)
    d.b(26, 74, 74, 78, 0)


@land("datepalm", "SA AE QA BH KW OM IQ TN DZ LY MR SD", "the date palm of the oases", 0.09, 1.25)
def _(d):
    d.b(45, 44, 55, 116)
    for y in range(52, 114, 10):
        d.line([(43, y), (50, y + 5), (57, y)], 2.2, 0)
    for a, n in ((90, 34), (62, 40), (118, 40), (34, 44), (146, 44), (6, 42), (174, 42), (-22, 34), (202, 34)):
        d.leaf(50, 44, n, 9, a)
    for x in (38, 62):
        d.e(x, 60, 5.5, 9, 0.7)


@land("pearl", "BH QA KW AE", "the pearl, the wealth of the Gulf before the oil", 0.08, 1.0)
def _(d):
    for k in range(7):
        d.pie(50, 60, 50, 24 + 19 * k, 40 + 19 * k, (1, 0.6)[k % 2])
    d.pie(50, 62, 46, 180, 360, 1, 26)
    d.e(50, 58, 13, v=0)
    d.e(50, 58, 9.5)


@land("cedar", "LB", "the cedar of Lebanon", 0.1, 1.0)
def _(d):
    d.b(46, 60, 54, 94)
    for y, w in ((14, 12), (28, 24), (43, 35), (59, 45), (75, 38)):
        d.p(
            [
                (50 - w, y + 6),
                (50 - w * 0.5, y),
                (50, y - 7),
                (50 + w * 0.5, y),
                (50 + w, y + 6),
                (50 + w * 0.6, y + 8),
                (50, y + 6),
                (50 - w * 0.6, y + 8),
            ]
        )


@land("pomegranate", "AM AZ IR", "the pomegranate, the fruit of plenty", 0.075, 1.1)
def _(d):
    d.e(50, 62, 36, 36)
    d.p([(38, 30), (34, 8), (43, 16), (50, 6), (57, 16), (66, 8), (62, 30)])
    d.p([(50, 34), (68, 48), (68, 76), (50, 90), (36, 76), (36, 48)], 0)
    for x, y in ((46, 48), (56, 52), (45, 60), (56, 64), (47, 72), (56, 76), (50, 83)):
        d.e(x, y, 4, 4.6)


@land("khachkar", "AM", "the khachkar, the carved stone cross of Armenia", 0.08, 1.45)
def _(d):
    d.b(12, 8, 88, 136)
    d.b(18, 14, 82, 130, 0)
    d.b(46, 22, 54, 92)
    d.b(26, 44, 74, 52)
    for x, y in ((50, 22), (26, 48), (74, 48)):
        d.e(x, y, 6.5)
    d.p(star(50, 108, 8, 17, 10))
    for s in (-1, 1):
        d.c(lambda t: (50 + s * 26 * sin(t * pi / 1.5), 92 - 26 * t), 3.6, 0.7)


@land("borjgali", "GE", "the borjgali, the turning sun of Georgia", 0.085, 1.0)
def _(d):
    d.arc(50, 50, 45, 0, 360, 3.5)
    for k in range(7):
        a = k * 2 * pi / 7
        d.c(lambda t: (50 + (6 + 32 * t) * cos(a + 1.1 * t), 50 + (6 + 32 * t) * sin(a + 1.1 * t)), 7)
    d.e(50, 50, 8)


@land("yurt", "KZ KG MN", "the yurt of the steppe", 0.11, 0.75)
def _(d):
    d.p([(8, 36), (38, 12), (62, 12), (92, 36)])
    d.b(12, 39, 88, 68)
    d.b(42, 42, 58, 68, 0)
    d.b(45, 45, 55, 68, 0.6)
    d.b(43, 7, 57, 12, 0.6)
    for x in (20, 30, 70, 80):
        d.line([(x - 5, 66), (x + 5, 42)], 2, 0)
        d.line([(x + 5, 66), (x - 5, 42)], 2, 0)


@land("ramhorn", "KZ KG TM UZ MN", "the ram's horn of the felt carpets", 0.09, 0.95, 0.5)
def _(d):
    d.line([(50, 88), (50, 34)], 8)
    for s in (-1, 1):
        d.c(
            lambda t: (
                50 + s * (22 + (20 * (1 - 0.7 * t)) * cos(pi - t * 2.6 * pi)),
                34 - 20 * (1 - 0.7 * t) * sin(t * 2.6 * pi),
            ),
            7,
        )
        d.c(lambda t: (50 + s * 26 * t, 88 - 20 * t * t), 6, 0.65)


@land("paisley", "IN PK BD IR", "the paisley, the drop of the shawls of Kashmir and Persia", 0.08, 1.2, flip=True)
def _(d):
    def drop(size, v):  # round at the foot, its tip bent to one side
        k = np.linspace(0, 2 * pi, 90)
        wide, y = 27 * sin(k) * sin(k / 2) ** 1.6, -40 * cos(k)  # the tip is where k is 0
        bend = 26 * np.clip(-y / 40, 0, 1) ** 2
        d.p(list(zip(46 + size * (wide + bend), 66 + size * (y + 6), strict=True)), v)

    drop(1.25, 1)
    drop(1.0, 0)
    drop(0.8, 0.6)
    for k in range(6):
        d.e(46 + 9 * cos(k * pi / 3), 82 + 9 * sin(k * pi / 3), 3.4)
    d.e(46, 82, 3.4)


@land("prayerflags", "NP BT", "the prayer flags that give their words to the wind", 0.14, 0.45, 0.4)
def _(d):
    d.c(lambda t: (100 * t, 5 + 24 * (t - t * t)), 1.6)
    for k in range(5):
        t = 0.1 + 0.2 * k
        x, y = 100 * t, 6 + 24 * (t - t * t)
        d.p([(x - 7.5, y), (x + 7.5, y), (x + 6.5, y + 19), (x - 8, y + 20)], (1, 0.55)[k % 2])
        d.e(x, y + 10, 3, v=0)


@land("endlessknot", "NP BT MN", "the endless knot, one of the eight lucky signs", 0.08, 1.0)
def _(d):
    for k in (-20, 0, 20):
        for s in (-1, 1):
            d.line([(50 + s * (k - 26), 50 + k * 1 + 26), (50 + s * (k + 26), 50 + k - 26)], 9)
            d.line([(50 + s * (k - 26), 50 + k * 1 + 26), (50 + s * (k + 26), 50 + k - 26)], 3.4, 0)
    d.p([(50, 41), (59, 50), (50, 59), (41, 50)])


@land("tealeaf", "LK BD KE", "two leaves and a bud, the way tea is picked", 0.075, 1.15, flip=True)
def _(d):
    d.line([(50, 104), (50, 52)], 4)
    d.leaf(50, 60, 50, 15, 90)
    for a in (34, 146):
        d.leaf(50, 74, 48, 22, a, (1, 0.65)[a > 90])
        r = np.radians(a)
        d.line([(50, 74), (50 + 40 * cos(r), 74 - 40 * sin(r))], 2, 0)


@land("batik", "ID MY BN", "kawung, the batik of the palm fruit once kept for the court", 0.075, 1.0, 0)
def _(d):
    for x, y in ((50, 50), (0, 0), (0, 100)):
        for a in (45, 135, 225, 315):
            r = np.radians(a)
            d.e(x + 18 * cos(r), y - 18 * sin(r), 16.5, 9.5, 1, -a)
            d.e(x + 18 * cos(r), y - 18 * sin(r), 10, 3.6, 0, -a)
        d.e(x, y, 2.6)
    for x, y in ((50, 0), (50, 100), (0, 50)):
        d.p(star(x, y, 4, 7, 3), 0.7)


@land("riceterrace", "PH VN ID LA MM NP MG", "the rice terraces cut into the hills", 0.15, 0.55, 0.4)
def _(d):
    for k in range(5):
        y = 6 + 10 * k
        d.c(lambda t: (100 * t, y + (3 + k) * sin(2 * pi * t + 0.5 * k)), 5, (1, 0.6)[k % 2])
        for x in range(4, 100, 12):
            d.line(
                [
                    (x, y - 2 + (3 + k) * sin(2 * pi * x / 100 + 0.5 * k)),
                    (x, y - 6 + (3 + k) * sin(2 * pi * x / 100 + 0.5 * k)),
                ],
                1.6,
            )


@land("conicalhat", "VN KH LA", "the conical hat of the rice fields", 0.1, 0.6)
def _(d):
    d.p([(6, 48), (50, 6), (94, 48)])
    d.e(50, 48, 44, 6)
    for k in range(1, 5):
        d.line([(50 - 10 * k, 6 + 9.6 * k), (50, 7 + 10.8 * k), (50 + 10 * k, 6 + 9.6 * k)], 1.8, 0)


@land("pagoda", "VN TW HK MO CN KR KP MM", "the pagoda and its rising roofs", 0.085, 1.4)
def _(d):
    d.line([(50, 4), (50, 24)], 3)
    for k in range(4):
        y, w = 22 + 28 * k, 20 + 7 * k
        d.p(
            [
                (50 - w, y + 11),
                (50 - w * 0.6, y + 7),
                (50 - 6, y),
                (50 + 6, y),
                (50 + w * 0.6, y + 7),
                (50 + w, y + 11),
                (50 + w * 0.7, y + 14),
                (50 - w * 0.7, y + 14),
            ]
        )
        d.b(50 - w * 0.55, y + 14, 50 + w * 0.55, y + 28, 0.6)
        d.b(46, y + 18, 54, y + 27, 0)


@land("lantern", "TW HK MO CN VN SG", "the lanterns of the festivals", 0.07, 1.4)
def _(d):
    d.line([(50, 2), (50, 24)], 2.4)
    d.e(50, 54, 36, 27)
    d.b(36, 22, 64, 29)
    d.b(36, 79, 64, 86)
    for w in (12, 25):
        d.arc(50, 54, w, 0, 360, 2.2, 0, 27)
    for x in (42, 50, 58):
        d.line([(x, 86), (x, 116)], 2.6, 0.7)


@land("bamboo", "TW HK MO CN VN TH LA MM BD", "the bamboo, which bends and does not break", 0.085, 1.4, flip=True)
def _(d):
    for x, o, v in ((30, 0, 1), (64, 16, 0.6)):
        for k in range(-1, 5):
            d.b(x - 6, 36 * k + o + 2, x + 6, 36 * k + o + 34, v)
    for x, y, a in ((36, 36, 20), (36, 38, -18), (24, 74, 160), (24, 76, 198), (70, 88, 25), (70, 90, -12)):
        d.leaf(x, y, 30, 9, a)


@land("torii", "JP", "the torii, the gate of the shrines", 0.095, 0.95)
def _(d):
    d.p([(4, 14), (50, 19), (96, 14), (92, 26), (8, 26)])
    d.b(14, 36, 86, 42)
    d.b(46, 26, 54, 36)
    for x in (26, 74):
        d.p([(x - 4, 26), (x + 4, 26), (x + 5, 88), (x - 5, 88)])


# ---------------------------------------------------------------- which drawing for which place

COLD = "western_europe northern_europe eastern_europe southern_europe balkans baltics caucasus_turkey"
AFRICA = "west_africa central_africa east_africa southern_africa"
ISLANDS = "oceania caribbean CV MV SC ST KM MU"
WARM = f"{AFRICA} {ISLANDS} central_america andes south_asia southeast_asia"
FITS = {  # (motif, drawing): (its countries and regions, "" everywhere; words in the reason that call for it)
    ("peaks", FIRST): (f"{COLD} andes southern_cone central_asia NP BT PK IN KP CA", r"\balps?\b|glacier"),
    ("peaks", "hills"): ("", r"\bhills?\b|\bmorne\b|kopje|colline|cerro"),
    ("peaks", "cone"): ("", r"one tree hill|maungakiekie|mount eden|mount albert|\bcrater"),
    ("peaks", "stacks"): (ISLANDS, r"\brocks?\b|\bstacks?\b|\bcliffs?\b"),
    ("peaks", "jebel"): (f"{AFRICA} gulf levant maghreb", r"\bjebel|\bjabal|\bdjebel|table mountain|\bmesa\b"),
    ("peaks", "horn"): ("CH AT LI NP BT andes", r"\bhorn\b|matterhorn"),
    ("river", "braid"): ("", r"\bdelta\b|braided"),
    ("river", "boat"): (f"{AFRICA} southeast_asia south_asia andes", ""),
    ("gothic", FIRST): (f"{COLD} {WARM} north_america southern_cone", "cathedral"),
    ("gothic", "orthodox"): ("RS ME MK BG RO GR CY BA MD RU UA BY ET", "orthodox"),
    ("gothic", "mission"): (
        "andes central_america caribbean southern_cone PH AO MZ TL",
        r"\bmission|\biglesia|\bcatedral",
    ),
    ("rosewindow", "serbian"): ("RS ME MK BA BG", "monastery"),
    ("castle", "starfort"): ("", r"\bfort\b|fortress|fuerte|fortaleza|citadel"),
    ("castle", "ksar"): ("gulf maghreb west_africa levant central_asia", r"\bksar|\bkasbah|\bqasr"),
    ("castle", "hilltop"): (COLD, r"\bcastle|ch[aâ]teau|\bburg\b|\bschloss"),
    ("arches", "aqueduct"): ("southern_europe maghreb levant", "aqueduct|viaduct"),
    ("arches", "oldbridge"): ("", r"\bold\b|\bstone\b|\bstari\b|\bottoman"),
    ("arches", "truss"): ("", r"\brail|\biron\b|\bsteel\b|\bharbour"),
    ("columns", "temple"): ("southern_europe balkans levant maghreb caucasus_turkey", r"\btemple"),
    ("columns", "stupa"): ("south_asia southeast_asia east_asia", r"stupa|buddh|pagoda"),
    ("columns", "stones"): ("", r"\bstones?\b|\bcaves?\b|megalith|dolmen|rock art|petroglyph"),
    ("domes", "onion"): ("south_asia southeast_asia central_asia", ""),
    ("domes", "sahel"): ("west_africa TD CM", ""),
    ("domes", "maghreb"): ("maghreb SN MR", ""),
    ("stepped", FIRST): ("andes central_america levant", ""),
    ("stepped", "chakana"): ("andes", ""),
    ("stepped", "maya"): ("central_america", ""),
    ("stepped", "fret"): ("MX andes", ""),
    ("stepped", "giza"): ("EG", ""),
    ("stepped", "meroe"): ("SD", ""),
    ("pyramids", "meroe"): ("SD", ""),
    ("anchors", "cranes"): ("", r"container|terminal"),
    ("anchors", "cargo"): ("", r"\bport of\b"),
    ("sails", "dhow"): ("gulf east_africa KM MG MV IN PK IQ", ""),
    ("sails", "outrigger"): ("oceania PH ID MG", ""),
    ("sails", "junk"): ("east_asia southeast_asia", ""),
    ("sails", "galleon"): ("caribbean southern_europe western_europe central_america", ""),
    ("fishes", "marlin"): (ISLANDS, r"\bsea\b|\bocean"),
    ("fishes", "ornate"): (f"{AFRICA} south_asia southeast_asia east_asia oceania", ""),
    ("volcano", "island"): (ISLANDS, r"\bisland"),
    ("pines", FIRST): (f"{COLD} north_america central_asia southern_cone east_asia NP BT", r"\bpines?\b"),
    ("pines", "broadleaf"): ("", r"\bbush\b|\bforest"),
    ("pines", "acacia"): (f"{AFRICA} gulf maghreb levant", "acacia"),
    ("pines", "cypress"): ("southern_europe levant maghreb caucasus_turkey", "cypress"),
    ("pines", "mangrove"): (WARM, "mangrove"),
    ("sun", "inti"): ("andes southern_cone", ""),
    ("sun", "sunset"): ("", r"\bbeach|\bplaya|\bplage"),
    ("dunes", "caravan"): ("gulf maghreb west_africa levant central_asia TD SD MN", ""),
    ("leaves", "monstera"): (WARM, ""),
    ("hammers", "gems"): ("", "diamond|diamant|emerald|gemstone"),
    ("derricks", "platform"): ("", r"offshore|\bfield\b"),
    ("beans", "cocoa"): ("west_africa central_africa caribbean ST EC", "cocoa|cacao"),
    ("windmills", "dutch"): (COLD, ""),
    ("bolts_power", "dam"): ("", r"\bdam\b|barrage|reservoir"),
    ("triangles", "ndebele"): ("southern_africa", ""),
    ("petals", "hibiscus"): (WARM, ""),
    ("petals", "lotus"): ("south_asia southeast_asia east_asia", ""),
    ("petals", "blossom"): ("east_asia", ""),
    ("tiles", "kilim"): ("caucasus_turkey central_asia balkans maghreb levant", ""),
    ("tiles", "crossstitch"): ("balkans eastern_europe baltics", ""),
    ("tiles", "zigfret"): ("andes central_america", ""),
    ("keffiyeh", "tatreez"): ("PS JO", ""),
    ("woven", "hat"): ("CO", ""),
}


def lies_in(where: str, iso) -> int:
    """2 when these countries and regions name the country itself, 1 when they name its region, else 0"""
    names = where.split()
    return 2 if iso in names else int(region_of().get(iso) in names)


def of_land(iso) -> dict[str, tuple[int, str]]:
    """{motif of that country: (2 its own, 1 its region's, what it is)}"""
    near = {name: (lies_in(where, iso), about) for name, (where, about) in WHERE.items()}
    return {name: v for name, v in near.items() if v[0]}


def _fit(kind, name, why, iso) -> float:
    where, words = FITS.get((kind, name), ("", ""))
    if words and re.search(words, why, re.I):
        return 12
    if where:
        return 2 * (lies_in(where, iso) > 0)
    return 0.3 if words else 1


def fitting(kind: str, why: str, iso) -> dict[str, float]:
    """{drawing of that motif that suits the place: how well}; the first when none does, or there is no other"""
    return {n: fit for n in (FIRST, *VARIANTS.get(kind, ())) if (fit := _fit(kind, n, why, iso))} or {FIRST: 1}


def spent(kind: str, why: str, iso, used: dict) -> bool:
    """has the league every drawing of that motif that suits the place?"""
    if kind not in VARIANTS:
        return used.get(kind, 0) > 0
    return all(used.get(f"{kind}/{n}") for n in fitting(kind, why, iso))


def choose(kind: str, why: str, iso, used: dict, r) -> str | None:
    """the drawing of that motif for a place; used: the league's own, as in cities.motif ("peaks/hills": 1), kept up to
    date here. None for a motif with one drawing"""
    if kind not in VARIANTS:
        return None
    fits = fitting(kind, why, iso)
    names = list(fits)
    p = np.array([fit * 0.02 ** used.get(f"{kind}/{n}", 0) for n, fit in fits.items()])
    name = names[r.choice(len(names), p=p / p.sum())]
    used[f"{kind}/{name}"] = used.get(f"{kind}/{name}", 0) + 1
    return name


def drawing(motif: dict):
    """the print of a team's motif ({"kind", "drawing"}), None when it is one of motifs.py or prints.py"""
    return LOCAL.get(motif["kind"]) or VARIANTS.get(motif["kind"], {}).get(motif.get("drawing"))
