"""The recipes of the fantasy kits: one idea each, seen on real shirts, carried through the whole kit.

A recipe takes a Shirt and paints its cloth: the design with real measures, what sleeves, sides and back do with it,
which prints go with it. What it leaves unset (trims, collar, cuffs) paint.py draws from what real kits do. What the
real kits say (7900 looked at, 3251 measured), and the recipes follow:
- most shirts (6 of 10 at home, 3 of 4 away) are one colour with a print in a shade of it, plus trims;
- stripes 4-7 cm wide, on 6 shirts of 10 the back stays plain for the number; collar and cuffs in the base colour on
  more than half of the shirts.
W says how often each one is drawn at home, away and as a third kit; FAMILY, CITY_RECIPES, CROSSING, CALM and KEEPER_W
which ones suit a club's tradition, a town's motif, a real sponsor and a goalkeeper."""

import numpy as np

from flkm.fantasy import cloth as C
from flkm.fantasy import prints as P
from flkm.fantasy.colour import as_cloth, cdist, contrast, hexrgb, hue, lum, shade, shade_all
from flkm.fantasy.prints import band, noise, step, tri
from flkm.fantasy.run import pick


class Shirt:
    """the cloth while a recipe works on it; what the recipe leaves unset is drawn from what real kits do"""

    def __init__(self, run, team, slot, r, base, c1, acc, opts):
        self.run = run
        self.team, self.slot, self.r, self.base, self.c1, self.acc, self.opts = team, slot, r, base, c1, acc, opts
        self.img = np.empty((*C.X.shape, 3), np.float32)
        self.img[:] = base
        self.trim, self.cuff, self.collars, self.sides, self.pipe = None, None, None, None, None
        self.print_name, self.cover, self.sponsor_box = "", 0.0, None

    def known(self, names):
        """without the town's motif when the team has none"""
        return names if self.team.get("motif") else {n: w for n, w in names.items() if n != "city"} or {"dots_fade": 1}

    def pick(self, *a):
        return a[self.r.integers(len(a))]

    def chance(self, p):
        return self.r.random() < p

    def put(self, mask, colour, where=None):
        where = C.SHIRT if where is None else where
        a = (np.asarray(mask, np.float32) * where)[..., None]
        self.img = self.img * (1 - a) + np.asarray(colour, np.float32) * a

    def tonal(self, where=None, s=None, fade=None, names=None):
        """a print in a shade of whatever cloth lies under it"""
        where = C.SHIRT if where is None else where
        w = names or P.TONAL
        name = self.opts.get("print") or pick(self.r, self.run.fresh(self.known(w), "pr"))
        self.print_name = name
        m = P.PRINTS[name](self.team, self.r)
        if name == "city":
            s = max(s or 1, 1) * 1.35
        elif (
            name in ("roads", "hexagons", "rings", "big_crest", "scales") or name in P.FINE
        ):  # fine shapes: a little stronger
            s = (s or 1) * 1.3
        s = s if s is not None else self.r.uniform(0.75, 1.25)
        if fade is not None:
            m = m * fade
        a = np.asarray(m, np.float32) * where
        self.img = self.img + (shade_all(self.img, s) - self.img) * a[..., None]

    def bold(self, colour, where=None, fade=None, names=None):
        name = self.opts.get("print") or pick(self.r, self.run.fresh(self.known(names or P.BOLD), "bo"))
        self.print_name = name
        m = P.PRINTS[name](self.team, self.r)
        h = [hue(c) for c in (self.base, np.asarray(colour))]
        if (
            None not in h
            and 0.12 < abs(h[0] - h[1]) < 0.88
            and (name in P.FINE or abs(lum(self.base) - lum(colour)) < 70)
        ):
            colour = shade(self.base, 2.6)  # two far hues in a small print, or equally light, mix into mud from afar
        self.put(m if fade is None else m * fade, colour, where)

    def flat_back(self, p=0.6):
        """the back left plain for the number, as on most striped shirts"""
        if self.chance(p):
            self.img[C.BACK] = self.base

    def side(self, line=None):
        """panels under the arms in the second colour, with a thin line along them when given"""
        kind = self.pick("gusset", "gusset", "curve", "flare")
        m = C.SIDES[kind]
        if line is not None:
            wide = C.BODY & (C.Y < 1.47) & (C.REL + 0.03 > C.edge(kind, C.Y))
            self.img[wide & ~m] = line
        self.img[m] = self.c1

    def rise(self, y0=None, h=None):
        """1 at the hem to 0 on the chest"""
        y0, h = y0 or self.pick(1.24, 1.32, 1.40), h or self.pick(0.2, 0.3)
        return np.clip((y0 - np.where(C.SLEEVE, 9, C.Y)) / h, 0, 1)


# ---------------------------------------------------------------- recipes: one idea each, seen on real shirts


def tone_all(k):  # one colour, print all over (the commonest shirt there is)
    k.tonal()


def tone_body(k):  # print on the body, sleeves of plain cloth
    k.tonal(C.BODY & ~C.RAGLAN)
    if k.chance(0.5):
        k.pipe = k.pick(k.c1, k.acc)


def tone_rise(k):  # print climbing from the hem and dying out on the chest
    k.tonal(s=1.35, fade=k.rise(1.44, 0.3))


def tone_sides(k):  # print, and panels under the arms in the second colour
    k.tonal(s=0.9)
    k.side(line=k.acc if k.chance(0.35) else None)


def tone_crest(k):  # the crest blown up, tone on tone
    k.tonal(names={"big_crest": 1}, s=1.1)


def tone_panel(k):  # print only in a wide panel down the middle
    w = k.pick(0.05, 0.065, 0.08)
    k.tonal(
        C.BODY & (C.AX < w), s=1.2, names={"tiles": 3, "city": 1, "facets": 1, "maze": 1, "chevrons": 1, "scales": 1}
    )
    if k.chance(0.5):
        k.put(band(C.AX - w, 0.0015), k.c1, C.BODY)


def raglan(k):  # sleeves and shoulders in the second colour
    k.tonal(C.BODY & ~C.RAGLAN, s=0.9)
    k.img[C.RAGLAN] = k.c1
    if k.chance(0.4):
        k.pipe = k.acc
    k.trim, k.cuff, k.cover = k.pick(k.c1, k.base), k.pick(k.base, k.c1), 0.25


def set_in(k):  # sleeves only
    k.tonal(C.BODY, s=0.9)
    k.img[C.SLEEVE] = k.c1
    k.trim, k.cuff, k.cover = k.c1, k.pick(k.base, k.c1), 0.2


def art_sleeves(k):  # plain body, printed sleeves
    k.bold(
        k.c1 if k.chance(0.7) else shade(k.base, 2.2),
        C.RAGLAN,
        names={"tiles": 2, "slashes": 1, "maze": 1, "foliage": 1, "streaks": 1, "halftone": 1, "contours": 1},
    )
    k.trim = k.cuff = k.c1
    k.cover = 0.1


def yoke(k):  # shoulders in the second colour, cut straight or in a V
    d = C.Y - k.pick(1.405, 1.425) - k.pick(0, 0.35) * C.AX
    k.tonal(C.BODY, s=0.8)
    k.put(step(d), k.c1, C.BODY)
    k.put(1.0, k.c1, C.SLEEVE)
    k.put(band(d + 0.006, 0.0022), k.acc, C.BODY)
    k.trim, k.cuff, k.cover = k.pick(k.c1, k.base), k.base, 0.25


def clean(k):  # plain cloth, sharp trims and piping: old school
    k.trim, k.cuff = k.c1, k.c1
    k.collars = {"polo": 3, "v": 2, "crew": 1}
    if k.chance(0.5):
        k.pipe = k.c1
    k.tonal(s=0.5, names={"shadow_stripes": 2, "shadow_duo": 1, "shadow_hoops": 1})


def _stripes(k, w=None, ratio=1.0):
    """stripes: w wide in c1 with w * ratio of base between; -> distance inside a c1 stripe (>0) and the period"""
    w = w or float(k.r.uniform(0.042, 0.064))
    p = w * (1 + ratio)
    c = (C.X + (p / 2 if k.chance(0.5) else 0)) % p - p / 2
    return w / 2 - np.abs(c), p


def _stripe_sleeves(k, w):
    how = pick(k.r, {"along": 5, "base": 2, "c1": 3})
    k.img[C.SLEEVE] = k.c1 if how == "c1" else k.base
    if how == "along":
        k.put(band((C.U + 0.02) % (2 * w) - w, w / 2), k.c1, C.SLEEVE)
    k.cuff = k.pick(k.base, k.c1) if how == "along" else (k.base if how == "c1" else k.c1)


def stripes(k):  # classic
    d, p = _stripes(k)
    k.put(step(d), k.c1, C.BODY)
    _stripe_sleeves(k, p / 2)
    k.flat_back()
    k.trim, k.cover = k.pick(k.base, k.c1), 0.5


def stripes_edged(k):  # stripes with a thin line along them
    d, p = _stripes(k, ratio=k.pick(1.0, 1.4))
    line = k.acc if np.abs(k.acc - k.c1).sum() > 90 and np.abs(k.acc - k.base).sum() > 90 else shade(k.base, 2)
    k.put(step(d), k.c1, C.BODY)
    k.put(band(d + 0.005, 0.0016), line, C.BODY)
    _stripe_sleeves(k, p / 2)
    k.flat_back()
    k.trim, k.cover = k.c1, 0.45


def stripes_print(k):  # a print inside the stripes
    d, p = _stripes(k)
    k.put(step(d), k.c1, C.BODY)
    k.tonal(
        C.BODY & (d > 0), s=1.4, names={"slashes": 1, "tiles": 2, "facets": 1, "chevrons": 1, "streaks": 1, "city": 1}
    )
    _stripe_sleeves(k, p / 2)
    k.flat_back()
    k.trim, k.cover = k.pick(k.base, k.c1), 0.5


def stripes_brush(k):  # painted by hand: rough edges
    d, p = _stripes(k)
    s = int(k.r.integers(999))
    n = noise(C.X * 2.2, C.Y * 0.35, 0.03, s, 4)
    k.put(step(d + 0.016 * n, 0.002) * (noise(C.X * 3, C.Y * 0.2, 0.02, s + 1, 3) > -0.45), k.c1, C.BODY)
    _stripe_sleeves(k, p / 2)
    k.flat_back()
    k.trim, k.cover = k.c1, 0.45


def stripes_fade(k):  # stripes dissolving downwards or upwards
    d, p = _stripes(k)
    f = np.clip((C.Y - 1.02) / 0.34, 0, 1) if k.chance(0.5) else np.clip((1.42 - C.Y) / 0.34, 0, 1)
    k.put(step(d) * f, k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.trim = k.cuff = k.c1
    k.cover = 0.3


def stripes_zigzag(k):
    w, q = float(k.r.uniform(0.045, 0.06)), k.pick(0.09, 0.12)
    x = C.X + 0.45 * w * (np.abs(((C.Y / q) % 1) - 0.5) * 4 - 1)
    k.put(band((x % (2 * w)) - w, w / 2), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.5)
    k.trim, k.cover = k.c1, 0.5


def stripes_wide(k):  # few, wide ones: one in the middle, one each side
    w = float(k.r.uniform(0.07, 0.085))
    d = w / 2 - np.abs((C.X + w) % (2 * w) - w)
    k.put(step(d), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    k.trim, k.cover = k.pick(k.base, k.c1), 0.45


def stripes_shade(k):  # stripes of two near shades, a coloured line between
    d, p = _stripes(k)
    k.put(step(d), shade(k.base, 1.9))
    k.put(band(d, 0.0014), k.c1, C.BODY)
    k.trim, k.cuff, k.cover = k.c1, k.c1, 0.05


def _pins(k, g, w=0.0021, x0=0.0):
    return band((C.X + x0) % g - g / 2, w)


def pinstripes(k):
    g = k.pick(0.038, 0.048, 0.06)
    if k.chance(0.5):
        k.tonal(s=0.7)
    k.put(_pins(k, g), k.c1, C.BODY & ~C.RAGLAN if k.chance(0.5) else C.BODY)
    k.flat_back(0.4)
    k.collars = {"crew": 2, "v": 2, "polo": 2}
    k.trim, k.cover = k.c1, 0.05


def pinstripes_duo(k):  # pairs, or two colours in turn
    g = k.pick(0.055, 0.068)
    if k.chance(0.5):
        k.put(_pins(k, g, x0=0.004) + _pins(k, g, x0=-0.004), k.c1, C.BODY)
    else:
        k.put(_pins(k, g), k.c1, C.BODY)
        k.put(_pins(k, g, x0=g / 2), k.acc, C.BODY)
    k.flat_back(0.4)
    k.trim, k.cover = k.c1, 0.06


def hoops(k):
    w = float(k.r.uniform(0.045, 0.062))
    k.put(band((C.Y + 0.01) % (2 * w) - w, w / 2), k.c1, C.BODY)
    if k.chance(0.6):
        k.put(band(C.V % (2 * w) - w, w / 2), k.c1, C.SLEEVE)
    elif k.chance(0.5):
        k.img[C.SLEEVE] = k.c1
    k.flat_back(0.5)
    k.trim, k.cover = k.pick(k.base, k.c1), 0.5


def hoop_lines(k):  # thin lines, single or in pairs, well apart
    g = k.pick(0.062, 0.078)
    y = (C.Y + 0.02) % g - g / 2
    m = band(np.abs(y) - 0.006, 0.0022) if k.chance(0.5) else band(y, 0.0032)
    if k.chance(0.5):
        k.tonal(s=0.7, names={"shadow_hoops": 1, "tiles": 1, "waves": 1})
    k.put(m, k.c1, C.BODY)
    k.trim, k.cover = k.c1, 0.07


def sash(k):  # one sash, over the front only or all round
    dr, w = k.pick(-1, 1), float(k.r.uniform(0.036, 0.052))
    d = (C.X * dr - (C.Y - 1.25)) * 0.78
    k.tonal(s=0.7)
    where = C.FRONT if k.chance(0.6) else C.BODY
    k.put(band(d, w), k.c1, where)
    how = k.r.integers(3)
    if how == 0:
        k.put(band(np.abs(d) - w - 0.006, 0.002), k.acc, where)
    elif how == 1:  # a second, thinner band beside it
        k.put(band(d - w - 0.011, 0.011), k.acc if np.abs(k.acc - k.c1).sum() > 80 else shade(k.c1, 1.6), where)
    k.trim = k.cuff = k.c1
    k.cover = 0.18


def sash_print(k):  # the sash made of a print
    dr, w = k.pick(-1, 1), 0.06
    d = (C.X * dr - (C.Y - 1.25)) * 0.78 + 0.012 * noise(C.X, C.Y, 0.05, 3, 3)
    k.bold(
        k.c1,
        C.FRONT,
        band(d, w),
        names={"slashes": 2, "splash": 1, "streaks": 1, "halftone": 1, "tiles": 1, "facets": 1},
    )
    k.trim = k.cuff = k.c1
    k.cover = 0.12


def centre_band(k):
    w = k.pick(0.03, 0.038, 0.05)
    k.tonal(s=0.7)
    k.put(band(C.X, w), k.c1, C.BODY)
    if k.chance(0.6):
        k.put(band(C.AX - w - 0.007, 0.0028), k.pick(k.acc, k.c1), C.BODY)
    if k.chance(0.35):
        k.tonal(C.BODY & (C.AX < w), s=1.3, names={"tiles": 3, "chevrons": 1, "facets": 1, "city": 1})
    k.flat_back(0.5)
    k.trim, k.cover = k.c1, 0.2


def centre_lines(k):  # three lines down the middle
    k.tonal(s=0.7)
    w = k.pick(0.005, 0.008)
    k.put(band(C.X, w), k.c1, C.BODY)
    k.put(band(C.AX - 2.6 * w - 0.004, w * 0.55), k.pick(k.acc, k.c1), C.BODY)
    k.flat_back(0.7)
    k.trim = k.cuff = k.c1
    k.cover = 0.07


def heart_stripe(k):  # a group of stripes on the crest's side, all the way down
    x = C.X - 0.075
    k.tonal(s=0.7)
    w = k.pick(0.012, 0.018)
    k.put(band(x, w), k.c1, C.FRONT)
    k.put(band(np.abs(x) - w - 0.008, 0.0035), k.pick(k.acc, k.c1), C.FRONT)
    k.trim = k.cuff = k.c1
    k.cover = 0.08


def chest_band(k):  # a band behind the sponsor, thin lines above and below
    y, h = 1.282, k.pick(0.05, 0.056)
    rows = C.YS[C.FRONT & (np.abs(C.Y - y) < 0.002) & (C.AX < 0.04)]
    k.sponsor_box = (440, int(2 * h * C.PX * 0.82), int(rows.mean()))
    k.tonal(s=0.7)
    where = C.BODY if k.chance(0.6) else C.FRONT
    k.put(band(C.Y - y, h), k.c1, where)
    if k.chance(0.7):
        k.put(band(np.abs(C.Y - y) - h - 0.008, 0.0035), k.pick(k.acc, k.c1), where)
    k.trim = k.cuff = k.c1
    k.cover = 0.18


def chest_lines(k):  # thin stripes over the chest, under the badge
    k.tonal(s=0.8)
    y = 1.362
    k.put(band(C.Y - y, 0.007), k.c1, C.BODY)
    k.put(band(np.abs(C.Y - y) - 0.014, 0.0025), k.pick(k.acc, k.c1), C.BODY)
    k.trim = k.cuff = k.c1
    k.cover = 0.06


def chest_v(k):
    s, h = k.pick(0.45, 0.65), k.pick(0.02, 0.028)
    d = C.Y - (1.345 + s * C.AX)
    k.tonal(s=0.7)
    k.put(band(d, h), k.c1, C.FRONT)
    if k.chance(0.5):
        k.put(band(d + h + 0.008, 0.003), k.pick(k.acc, k.c1), C.FRONT)
    k.trim = k.cuff = k.c1
    k.collars = {"v": 3, "crew": 1}
    k.cover = 0.12


def halves(k):
    d = C.X * k.pick(-1, 1)
    if k.chance(0.35):  # torn edge
        d = d + 0.012 * noise(C.X * 2, C.Y, 0.05, int(k.r.integers(999)), 4)
    k.put(step(d), k.c1)
    if k.chance(0.5):
        k.tonal(s=0.8)
    if k.chance(0.5):
        k.flat_back(1)
    k.trim, k.cuff, k.cover = k.pick(k.base, k.c1), k.pick(k.base, k.c1), 0.5


def halves_shade(k):  # two shades of one colour
    k.put(step(C.X * k.pick(-1, 1)), shade(k.base, 1.7), C.BODY)
    k.trim = k.cuff = k.c1


def slant(k):  # cut in two on a steep diagonal
    d = C.X * k.pick(-1, 1) + k.pick(0.5, 0.9) * (C.Y - 1.22)
    k.put(step(-d), k.c1, C.BODY)
    k.img[C.SLEEVE & (C.X * 1 > 0)] = k.pick(k.base, k.c1)
    k.tonal(s=0.7)
    if k.chance(0.6):
        k.flat_back(1)
    k.trim, k.cuff, k.cover = k.c1, k.pick(k.base, k.c1), 0.4


def shades(k):  # broad slanting areas in shades of the cloth, a coloured edge on one
    a = k.pick(-1, 1) * k.pick(0.6, 1.0)
    d = C.X + a * (C.Y - 1.25)
    for off, s in ((0.03, 0.8), (0.10, 1.4), (-0.12, 0.5)):
        k.put(step((d - off) * np.sign(off)), shade(k.base, s), C.BODY)
    k.put(band(d - 0.03, 0.002), k.c1, C.BODY)
    k.trim = k.cuff = k.c1


def checks(k):  # chequerboard, plain sleeves
    s = k.pick(0.042, 0.052)
    k.put((np.floor(C.X / s + 0.5) + np.floor(C.Y / s)) % 2, k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.7)
    k.trim, k.cuff, k.cover = k.c1, k.base, 0.5


def grade_hem(k):  # the hem melting into the second colour
    f = k.rise(1.26, 0.3)
    k.put(f**1.4, k.c1, C.BODY)
    k.tonal(s=0.9)
    k.trim = k.cuff = k.c1
    k.cover = 0.2


def grade_top(k):  # shoulders and sleeves in the second colour, dissolving in a print
    f = np.where(C.SLEEVE, 1, np.clip((C.Y - 1.30) / 0.17, 0, 1))
    k.bold(k.c1, C.SHIRT, f, names={"slashes": 1, "halftone": 1, "tiles": 1, "facets": 1, "splash": 1})
    k.put(np.where(C.SLEEVE, 0.75, np.clip((C.Y - 1.40) / 0.10, 0, 1)), k.c1)
    k.trim = k.cuff = k.c1
    k.cover = 0.25


def art_rise(k):  # a bold print from the hem
    k.bold(k.c1, C.BODY, k.rise(1.30, 0.22))
    k.trim = k.cuff = k.c1
    k.cover = 0.15


def art_all(k):  # a bold print all over, in a colour near the cloth or the second one softened
    mix = k.pick(0.35, 0.5, 1.0) if lum(k.base) < 200 or hue(k.c1) is not None else 1.0  # no grey on white
    c = k.base * (1 - mix) + k.c1 * mix
    hb, hc = hue(k.base), hue(k.c1)
    if mix < 1 and hb is not None and hc is not None and 0.1 < abs(hb - hc) < 0.9:  # far hues mix into mud
        c = shade(k.base, 2.6)
    if mix == 1 and hue(k.base) is None and hue(k.c1) is None:  # black on white all over is a zebra
        c = shade(k.base, 1.8)
    k.bold(c)
    k.trim = k.cuff = k.c1
    k.cover = 0.35 * mix


def art_body(k):  # a bold print on the body, sleeves of one colour
    k.bold(k.c1, C.BODY & ~C.RAGLAN)
    k.img[C.RAGLAN] = k.pick(k.base, k.c1)
    k.flat_back(0.5)
    k.trim, k.cuff, k.cover = k.c1, k.pick(k.base, k.c1), 0.35


def art_corner(k):  # strokes breaking in from one side
    d = C.X * k.pick(-1, 1) - 0.6 * (C.Y - 1.2)
    k.bold(
        k.c1, C.FRONT, np.clip((d - 0.01) / 0.10, 0, 1), names={"slashes": 3, "splash": 1, "halftone": 1, "facets": 1}
    )
    k.trim = k.cuff = k.c1
    k.cover = 0.15


def bolt(k):  # a lightning bolt instead of the sash
    dr, w = k.pick(-1, 1), k.pick(0.026, 0.034)
    y = C.Y - 1.25
    x = C.X * dr - 0.62 * y + 0.058 * np.clip(y / 0.022, -1, 1)  # a sash with one kink, like a flash
    k.put(band(x, w), k.c1, C.FRONT)
    k.put(band(np.abs(x) - w - 0.005, 0.002), k.acc, C.FRONT)
    k.trim = k.cuff = k.c1
    k.cover = 0.15


# ---------------------------------------------------------------- second round: seen on all the 7900 real kits


def _second(k, away=90):
    """a colour for a thin line or a third band: the accent if it differs from both, else a shade"""
    ok = np.abs(k.acc - k.c1).sum() > away and np.abs(k.acc - k.base).sum() > away
    return k.acc if ok else shade(k.c1, 2.0)


def _trims(k, cover, both=True):
    k.trim = k.c1
    k.cuff = k.c1 if both else k.pick(k.base, k.c1)
    k.cover = cover


def quarters(k):  # four fields
    d = C.X * k.pick(-1, 1)
    q = (d > 0) ^ (C.Y > 1.235)
    k.put(q, k.c1, C.BODY)
    k.img[C.SLEEVE & (d > 0)] = k.base
    k.img[C.SLEEVE & (d < 0)] = k.c1
    if k.chance(0.5):
        k.tonal(s=0.7)
    k.flat_back(1)
    _trims(k, 0.5, False)


def _in_band(k, y, h):
    """the sponsor inside a band h either side of the height y"""
    rows = C.YS[C.FRONT & (np.abs(C.Y - y) < 0.002) & (C.AX < 0.04)]
    k.sponsor_box = (440, int(2 * h * C.PX * 0.82), int(rows.mean()))


def cross(k):  # a cross through the shirt, the sponsor on its arm
    x0, w, y0, h = k.pick(0.0, 0.0, 0.075), k.pick(0.03, 0.04), 1.282, k.pick(0.046, 0.054)
    _in_band(k, y0, h)
    k.tonal(s=0.7)
    if k.chance(0.4):
        k.put(np.maximum(band(C.X - x0, w + 0.007), band(C.Y - y0, h + 0.007)), _second(k), C.FRONT)
    k.put(np.maximum(band(C.X - x0, w), band(C.Y - y0, h)), k.c1, C.FRONT)
    _trims(k, 0.25)


def saltire(k):  # two crossing bands
    w = k.pick(0.026, 0.036)
    d = np.minimum(np.abs(C.X - (C.Y - 1.14)), np.abs(C.X + (C.Y - 1.14))) * 0.707  # meeting under the sponsor
    k.tonal(s=0.7)
    if k.chance(0.35):
        k.put(band(d, w + 0.006), _second(k), C.FRONT)
    k.put(band(d, w), k.c1 if k.chance(0.6) else shade(k.base, 2.0), C.FRONT)
    _trims(k, 0.25)


def big_v(k):  # a deep V from the shoulders to the belly
    s, h = k.pick(1.0, 1.3, 1.6), k.pick(0.045, 0.06)
    d = C.Y - (1.235 + s * C.AX)
    k.tonal(s=0.7)
    k.put(band(d, h), k.c1, C.FRONT)
    if k.chance(0.5):
        k.put(band(d + h + 0.012, 0.005), _second(k), C.FRONT)
    k.collars = {"v": 3, "crew": 1}
    _trims(k, 0.25)


def v_yoke(k):  # shoulders and chest of the second colour, ending in a V
    s, y0 = k.pick(0.3, 0.6, 0.9), k.pick(1.325, 1.345)
    d = C.Y - (y0 + s * C.AX)
    k.tonal(s=0.7)
    k.put(step(d), k.c1, C.FRONT)
    k.put(1.0, k.c1, C.SLEEVE if k.chance(0.5) else False)
    if k.chance(0.7):
        k.put(band(d + 0.012, 0.004), _second(k), C.FRONT)
    k.collars = {"v": 2, "crew": 1, "polo": 1}
    k.trim, k.cuff, k.cover = k.pick(k.base, k.c1), k.c1, 0.3


def chevrons_low(k):  # two or three open V's, one under the other
    n, s, w = k.pick(2, 3), k.pick(0.35, 0.55), k.pick(0.007, 0.009)
    d = C.Y - (1.385 + s * C.AX)  # above the sponsor
    k.tonal(s=0.7)
    for i in range(n):
        k.put(band(d + i * w * 3.4, w), k.c1 if i % 2 == 0 else _second(k), C.FRONT)
    _trims(k, 0.15)


def chevron_up(k):  # an arrow pointing up from the hem
    s, h = k.pick(0.5, 0.8), k.pick(0.03, 0.045)
    d = C.Y - (1.21 - s * C.AX)
    k.tonal(s=0.7)
    k.put(band(d, h), k.c1, C.FRONT)
    if k.chance(0.6):
        k.put(step(-d - h - 0.02), shade(k.base, 1.6), C.FRONT)
    _trims(k, 0.15)


def stripes_wave(k):  # stripes flowing like water
    w, a = float(k.r.uniform(0.045, 0.06)), k.pick(0.012, 0.02)
    x = C.X + a * np.sin(C.Y * 2 * np.pi / k.pick(0.18, 0.26))
    k.put(band((x % (2 * w)) - w, w / 2), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.5)
    k.trim, k.cover = k.c1, 0.5


def hoops_wave(k):  # hoops flowing, or in a zigzag
    w, p = float(k.r.uniform(0.036, 0.05)), k.pick(0.10, 0.16)
    off = 0.016 * np.sin(C.X * 2 * np.pi / p) if k.chance(0.5) else 0.024 * (tri(C.X / p) - 0.5) * 2
    k.put(band(((C.Y + off) % (2 * w)) - w, w / 2), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.5, False)


def diagonal_all(k):  # slanting stripes over the whole body
    w = k.pick(0.018, 0.028, 0.04)
    d = (C.X * k.pick(-1, 1) + C.Y * k.pick(0.7, 1.0)) * 0.75
    fade = k.rise(1.36, 0.3) if k.chance(0.4) else 1
    k.put(band((d % (2 * w)) - w, w / 2) * fade, k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.7)
    _trims(k, 0.5 if np.isscalar(fade) else 0.25)


def argyle(k):  # large lozenges with a thin line across
    w, h = k.pick((0.075, 0.12), (0.06, 0.09))
    a, b = C.X / w + C.Y / h, C.X / w - C.Y / h
    k.put((np.floor(a) + np.floor(b)) % 2, k.c1, C.BODY)
    if k.chance(0.6):
        k.put(np.maximum(band((a + 0.5) % 1 - 0.5, 0.02), band((b + 0.5) % 1 - 0.5, 0.02)), _second(k), C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.8)
    _trims(k, 0.5, False)


def scatter(k):  # a small figure thrown over the cloth
    k.bold(
        k.c1 if k.chance(0.6) else shade(k.base, 2.6),
        C.BODY if k.chance(0.6) else C.SHIRT,
        names={
            "dots": 1,
            "crosses": 0.6,
            "stars": 0.6,
            "confetti": 1.2,
            "triangles": 0.8,
            "petals": 0.8,
            "leaves": 1,
            "rain": 0.8,
        },
    )
    k.flat_back(0.5)
    _trims(k, 0.12)


def windowpane(k):  # a wide net of thin lines
    s, w = k.pick(0.052, 0.07, 0.09), k.pick(0.0016, 0.0026)
    k.put(np.maximum(band((C.X + s / 2) % s - s / 2, w), band(C.Y % s - s / 2, w)), k.c1, C.BODY)
    k.collars = {"polo": 2, "crew": 2, "v": 1}
    k.flat_back(0.5)
    _trims(k, 0.08)


def stripes_taper(k):  # stripes closing to a point, up or down
    w = k.pick(0.05, 0.06)
    f = np.clip((C.Y - 0.98) / 0.46, 0, 1)
    f = f if k.chance(0.5) else 1 - f
    c = (C.X % (2 * w)) - w
    k.put(step(w * 0.72 * f - np.abs(c)), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.4)


def stripes_hem(k):  # stripes rising from the hem and ending under the sponsor
    w = k.pick(0.012, 0.02, 0.036)
    c = np.floor((C.X + w) / (2 * w))
    top = 1.17 - 0.09 * P.hash2(c, 3, int(k.r.integers(99))) if k.chance(0.6) else 1.16 - 0.4 * C.AX
    f = np.clip((top - C.Y) / k.pick(0.004, 0.08), 0, 1)
    k.tonal(s=0.6)
    k.put(band((C.X + w) % (2 * w) - w, w / 2) * f, k.c1, C.BODY)
    k.flat_back(0.6)
    _trims(k, 0.12)


def stripes_sides(k):  # stripes on the flanks, the middle left plain
    w, n = k.pick(0.010, 0.016, 0.022), k.pick(2, 3, 4)
    k.tonal(s=0.7)
    for i in range(n):
        k.put(
            band(C.AX - (0.105 + i * w * 1.9), w * (0.5 if i % 2 == 0 else 0.3)),
            k.c1 if i % 2 == 0 else _second(k),
            C.BODY,
        )
    k.flat_back(0.5)
    _trims(k, 0.12)


def stripes_grow(k):  # thin in the middle, wider towards the sides
    q = np.sqrt(C.AX / 0.20)
    k.put(step(np.sin(q * 2 * np.pi * k.pick(3, 4)) * 0.02, 0.004), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.7)
    _trims(k, 0.45)


def stripes_three(k):  # three colours in turn
    w = float(k.r.uniform(0.034, 0.046))
    i = np.floor((C.X + w / 2) / w) % 4
    k.put(i == 1, k.c1, C.BODY)
    k.put(i == 3, _second(k), C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.5)


def stripes_glow(k):  # stripes soft on both edges
    w = float(k.r.uniform(0.05, 0.075))
    k.put(np.clip(0.5 + 0.75 * np.cos(C.X * 2 * np.pi / (2 * w) + k.pick(0, np.pi)), 0, 1), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.45)


def stripes_torn(k):  # stripes made of a print
    d, p = _stripes(k)
    k.bold(
        k.c1,
        C.BODY,
        step(d),
        names={
            "slashes": 1,
            "glitch": 1.2,
            "splash": 1,
            "shards": 0.6,
            "marble": 0.5,
            "rain": 1,
            "bogolan": 1,
            "tiles": 0.8,
            "chevrons": 0.8,
            "herringbone": 0.6,
        },
    )
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.3)


def hoops_shrink(k):  # hoops thinner and thinner upwards
    g = k.pick(0.036, 0.046)
    f = np.clip((1.21 - C.Y) / 0.22, 0, 1)
    k.put(step((g * 0.5 * f) - np.abs((C.Y % g) - g / 2)), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.3)


def hoops_few(k):  # two or three hoops on the belly
    n, w = k.pick(2, 3), k.pick(0.012, 0.018, 0.026)
    k.tonal(s=0.7)
    for i in range(n):
        k.put(band(C.Y - (1.155 - i * w * 3.2), w), k.c1 if i != 1 else _second(k), C.BODY)
    _trims(k, 0.12)


def hoops_soft(k):  # hoops fading into each other
    g = k.pick(0.09, 0.12)
    f = (C.Y % g) / g
    k.put(np.where(f < 0.55, f / 0.55, 0) * 0.95, k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.4)


def sash_many(k):  # three or four narrow bands side by side
    dr, n = k.pick(-1, 1), k.pick(2, 3, 4)
    w = k.pick(0.009, 0.013)
    d = (C.X * dr - (C.Y - 1.25)) * 0.78
    k.tonal(s=0.7)
    for i in range(n):
        k.put(band(d - (i - (n - 1) / 2) * w * 3.1, w), k.c1 if i % 2 == 0 else _second(k), C.FRONT)
    _trims(k, 0.15)


def sash_fade(k):  # a sash strong on the shoulder, gone at the hem
    dr, w = k.pick(-1, 1), k.pick(0.045, 0.06)
    d = (C.X * dr - (C.Y - 1.25)) * 0.78
    f = np.clip((C.Y - 1.05) / 0.25, 0, 1)
    k.put(band(d, w) * (f if k.chance(0.6) else 1 - f), k.c1, C.FRONT)
    if k.chance(0.5):
        k.tonal(s=0.8)
    _trims(k, 0.18)


def corner_lines(k):  # slanting lines filling one lower corner
    dr, g = k.pick(-1, 1), k.pick(0.016, 0.024, 0.034)
    d = C.X * dr - 0.85 * (C.Y - 1.13)
    k.tonal(s=0.6)
    grow = np.clip(d / 0.22, 0, 1)
    k.put(step(grow * g * 0.36 - np.abs((d % g) - g / 2)) * (d > 0), k.c1, C.FRONT)
    _trims(k, 0.12)


def split_level(k):  # one colour above, another below, a line between
    y0 = k.pick(1.175, 1.36)
    d = C.Y - y0
    k.put(step(-d), k.c1, C.BODY)
    k.put(band(d, k.pick(0.003, 0.010)), _second(k), C.BODY)
    k.tonal(s=0.7)
    k.cuff, k.trim, k.cover = k.c1, k.pick(k.base, k.c1), 0.3


def hem_shape(k):  # hills, roofs or flames at the hem
    how = k.pick("ridges", "skyline", "peaks", "flames", "arches")
    s = int(k.r.integers(999))
    if k.chance(0.5):
        k.tonal(s=0.6)
    if how in ("ridges", "skyline"):
        m = P.PRINTS[how](k.team, k.r)
        k.put(m * np.clip((1.24 - C.Y) / 0.02, 0, 1) if how == "ridges" else m, k.c1, C.BODY)
        k.print_name = how
    elif how == "peaks":
        for i, y in enumerate((1.16, 1.11, 1.06)):
            k.put(
                step(y + 0.05 * tri(C.X / 0.055 + 0.5 * i) - C.Y),
                k.base * (0.66 - 0.33 * i) + k.c1 * (0.34 + 0.33 * i),
                C.BODY,
            )
    elif how == "flames":
        top = 1.07 + 0.16 * np.clip(noise(C.X, np.full_like(C.X, 0.5), 0.028, s, 2) + 0.3, 0, 1)
        k.put(np.clip((top - C.Y) / 0.05, 0, 1), k.c1, C.BODY)
    else:
        x = np.abs((C.X / 0.062) % 1 - 0.5)
        k.put(
            (C.Y < 1.13) & ~((C.Y < 1.075 + 0.045 * np.sqrt(np.clip(1 - (x / 0.34) ** 2, 0, 1))) & (x < 0.34)),
            k.c1,
            C.BODY,
        )
    k.flat_back(0.4)
    _trims(k, 0.15)


def drips(k):  # paint running down from the shoulders, or bars rising from the hem
    g, s = k.pick(0.009, 0.014, 0.02), int(k.r.integers(99))
    c = np.floor(C.X / g)
    if k.chance(0.5):
        end = 1.415 - 0.075 * P.hash2(c, 1, s) ** 1.5
        k.put(C.Y > end, k.c1, C.BODY)
        k.img[C.SLEEVE] = k.c1
    else:
        end = 1.03 + 0.15 * P.hash2(c, 1, s) ** 1.8
        k.put(C.Y < end, k.c1, C.BODY)
    _trims(k, 0.2, False)


def glow_sides(k):  # the flanks melting into the second colour
    f = np.clip((C.REL - 0.42) / 0.5, 0, 1) ** 1.3
    k.put(f, k.c1, C.BODY)
    if k.chance(0.5):
        k.img[C.SLEEVE] = k.c1
    k.tonal(s=0.8)
    _trims(k, 0.2)


def spotlight(k):  # light round the chest, deeper at the edges
    d = np.hypot(C.X * 1.2, C.Y - 1.27)
    k.put(np.clip((d - 0.08) / 0.24, 0, 1), k.pick(k.c1, shade(k.base, 2.8)), C.BODY)
    if k.chance(0.6):
        k.tonal(s=0.9, names={"rays": 2, "dots": 1, "lattice": 1, "ripple": 1, "diamonds": 1})
    k.img[C.SLEEVE] = k.img[C.BODY & C.FRONT & (C.Y > 1.42)].mean(0)
    _trims(k, 0.25)


def centre_glow(k):  # a soft column down the middle
    w = k.pick(0.05, 0.08)
    k.put(np.exp(-((C.X / w) ** 2)), k.c1, C.BODY)
    if k.chance(0.6):
        k.tonal(s=0.9)
    k.flat_back(0.7)
    _trims(k, 0.25)


def centre_art(k):  # a column of ornament
    w = k.pick(0.022, 0.034, 0.05)
    k.img[C.BODY & (C.AX < w)] = shade(k.base, 0.9)
    k.bold(
        k.c1,
        C.BODY & (C.AX < w),
        names={
            "tiles": 2,
            "bogolan": 2,
            "kente": 1,
            "nordic": 0.7,
            "greek": 0.7,
            "zigzag": 0.7,
            "diamonds": 0.8,
            "azulejo": 0.8,
            "wax": 0.6,
            "triangles": 0.5,
        },
    )
    k.put(band(C.AX - w, 0.0022), k.c1, C.BODY)
    k.flat_back(1)
    _trims(k, 0.15)


def side_art(k):  # one side of the front in a print
    d = C.X * k.pick(-1, 1) - k.pick(0.045, 0.07)
    k.bold(
        k.c1,
        C.FRONT & (d > 0),
        names={
            "tiles": 1,
            "bogolan": 1.2,
            "halftone": 1,
            "slashes": 1,
            "pixels": 0.8,
            "facets": 1,
            "camo": 0.6,
            "swirl": 0.8,
            "kente": 0.8,
            "glitch": 0.8,
            "leaves": 0.6,
        },
    )
    if k.chance(0.5):
        k.put(band(d, 0.002), k.c1, C.FRONT)
    _trims(k, 0.15)


def flanks_art(k):  # panels under the arms in the second colour, with a print of their own
    m = C.BODY & (C.Y < 1.40) & (C.REL > k.pick(0.66, 0.74))
    k.img[m] = k.c1
    k.tonal(
        m,
        s=2.0,
        names={
            "tiles": 1,
            "bogolan": 1.2,
            "lattice": 1,
            "slashes": 1,
            "chevrons": 1,
            "zigzag": 1,
            "triangles": 1,
            "herringbone": 1,
            "diamonds": 1,
        },
    )
    _trims(k, 0.05)


def curves(k):  # piping running down the front in two curves
    how = k.pick("in", "out", "double")
    q = np.clip((C.Y - 1.0) / 0.45, 0, 1)
    x0 = {
        "in": 0.155 - 0.05 * np.sin(q * np.pi),
        "out": 0.105 + 0.06 * (2 * q - 1) ** 2,
        "double": 0.15 - 0.045 * np.sin(q * np.pi),
    }[how]
    k.tonal(s=0.7)
    if k.chance(0.4):
        k.img[C.BODY & (C.AX > x0) & (C.Y < 1.45)] = k.c1
        k.put(band(C.AX - x0, 0.002), _second(k), C.BODY & (C.Y < 1.45))
    else:
        k.put(band(C.AX - x0, 0.0026), k.c1, C.BODY & (C.Y < 1.45))
        if how == "double":
            k.put(band(C.AX - x0 - 0.011, 0.0016), _second(k), C.BODY & (C.Y < 1.45))
    _trims(k, 0.06)


def halves_fade(k):  # two colours melting in the middle
    k.put(np.clip(C.X * k.pick(-1, 1) / 0.12 + 0.5, 0, 1), k.c1)
    if k.chance(0.7):
        k.tonal(s=0.9)
    k.flat_back(0.5)
    _trims(k, 0.45, False)


def halves_print(k):  # one half in a print
    d = C.X * k.pick(-1, 1)
    k.bold(k.c1, C.SHIRT & (d > 0))
    k.flat_back(0.8)
    _trims(k, 0.3, False)


def tricolour(k):  # three bands together: down one side, across, or slanting
    w, how = k.pick(0.010, 0.016), k.pick("side", "across", "slant", "middle")
    d = {"side": C.X - 0.075, "across": C.Y - 1.36, "slant": (C.X - (C.Y - 1.25)) * 0.78, "middle": C.X}[how]
    k.tonal(s=0.7)
    third = _second(k)
    for i, c in enumerate(
        (
            k.c1,
            as_cloth(hexrgb(contrast(k.c1))) if cdist(third, k.c1) < 120 else third,
            k.c1 if k.chance(0.3) else k.acc,
        )
    ):
        k.put(band(d - (i - 1) * 2 * w, w), c, C.FRONT)
    _trims(k, 0.12)


def swoosh(k):  # large sweeps rising from the hem to one side
    dr, s = k.pick(-1, 1), k.pick(0.4, 0.6)
    y = C.Y - 1.01 - s * np.clip(C.X * dr + 0.17, 0, 1) ** 2 * 3
    k.tonal(s=0.6)
    k.put(step(-y), k.c1, C.FRONT)
    k.put(band(y - 0.018, 0.006), _second(k), C.FRONT)
    k.put(band(y - 0.038, 0.003), k.c1, C.FRONT)
    _trims(k, 0.18)


def crest_corner(k):  # the crest, huge, half off the shirt
    k.print_name = "big_crest"
    m = P.big_crest(k.team, k.r, w=k.pick(0.42, 0.5), cx=k.pick(-1, 1) * 0.10, cy=1.13)
    a = m * C.FRONT
    c = k.c1 if k.chance(0.45) else shade(k.base, 2.2)
    k.put(a * 0.85, c, C.FRONT)
    _trims(k, 0.1)


def sleeve_hoops(k):  # plain body, banded sleeves
    w = k.pick(0.012, 0.02, 0.03)
    k.tonal(C.BODY, s=0.8)
    if k.chance(0.7):
        k.put(band(C.V % (2 * w) - w, w / 2), k.c1, C.SLEEVE)
    else:
        k.put(band(C.U % (2 * w) - w, w / 2), k.c1, C.SLEEVE)
    _trims(k, 0.1)


def sleeve_ends(k):  # the lower half of the sleeves in the second colour
    q = np.abs(C.XS - 1024)
    lo, hi = np.percentile(q[C.SLEEVE], [2, 98])
    f = (q - lo) / (hi - lo)
    k.tonal(s=0.8)
    end = k.pick(0.45, 0.6)
    k.put(step((f - end) * 0.2), k.c1, C.SLEEVE)
    k.put(band((f - end + 0.05) * 0.2, 0.003), _second(k), C.SLEEVE)
    _trims(k, 0.1)


def raglan_lines(k):  # piping in two or three lines along the raglan seam
    n, w = k.pick(2, 3), k.pick(0.0022, 0.0035)
    k.tonal(s=0.7)
    for i in range(n):
        k.put(band(C.RAG_D - i * w * 3.6, w), k.c1 if i % 2 == 0 else _second(k), C.SHIRT & (C.AX > 0.05))
    _trims(k, 0.05)


def pins_v(k):  # pinstripes hanging from a V on the chest
    g = k.pick(0.02, 0.03, 0.042)
    y0 = k.pick(1.35, 1.40) + k.pick(0.3, -0.3, 0.7) * C.AX
    m = _pins(k, g, 0.0019)
    k.put(m * (C.Y < y0), k.c1, C.BODY)
    if k.chance(0.5):
        k.put(band(C.Y - y0, 0.002), k.c1, C.BODY)
    k.flat_back(0.5)
    _trims(k, 0.06)


def pins_fade(k):  # pinstripes dying out upwards or downwards
    g = k.pick(0.018, 0.028, 0.04)
    f = np.clip((C.Y - 1.08) / 0.3, 0, 1) if k.chance(0.5) else np.clip((1.40 - C.Y) / 0.3, 0, 1)
    k.put(_pins(k, g, 0.0022) * f, k.c1, C.BODY)
    k.flat_back(0.5)
    _trims(k, 0.05)


def brush_band(k):  # one stroke of paint across the chest, or slanting
    a, s = k.pick(0.0, 0.0, 0.45, -0.45), int(k.r.integers(999))
    if a == 0:
        _in_band(k, 1.265, 0.050)
    d = (C.Y - 1.265) - a * C.X
    n = noise(C.X * 0.4, C.Y * 2.6, 0.035, s, 4)
    end = np.clip((0.17 - np.abs(C.X + 0.05 * n)) / 0.02, 0, 1)
    k.put(
        step(0.066 + 0.02 * n - np.abs(d), 0.003) * (noise(C.X * 0.25, C.Y * 5, 0.03, s + 1, 3) > -0.62) * end,
        k.c1,
        C.FRONT,
    )
    _trims(k, 0.3)


def blocks(k):  # flat angular pieces, two shades and the second colour
    dr = k.pick(-1, 1)
    x, y = C.X * dr, C.Y - 1.25
    k.put(step(x + 0.55 * y - 0.05), shade(k.base, 1.2), C.FRONT)
    k.put(step(-y - 0.9 * x - 0.10), shade(k.base, 2.0), C.FRONT)
    k.put(step(x - 0.55 * y - 0.135), k.c1, C.FRONT)
    k.put(step(-x - 0.7 * y - 0.17), k.c1, C.FRONT)
    k.put(band(x - 0.55 * y - 0.128, 0.0022), _second(k), C.FRONT)
    _trims(k, 0.18)


def lines_middle(k):  # upright lines close together in the middle, thinning out
    q = np.abs(C.X)
    x = np.sign(C.X) * q**1.5 * 6
    k.put(band((x * 9) % 1 - 0.5, 0.16) * np.clip((0.15 - q) / 0.03, 0, 1), k.c1, C.BODY)
    k.flat_back(0.7)
    _trims(k, 0.15)


def echo(k):  # rings spreading from the crest or from below
    cx, cy = k.pick((0, 0.95), (0.17, 1.02), (-0.17, 1.02))
    g = k.pick(0.03, 0.045)
    d = np.hypot(C.X - cx, C.Y - cy)
    f = np.clip((0.27 - d) / 0.12, 0, 1)  # gone before the sponsor
    k.put(band((d % g) - g / 2, g * 0.17) * f, k.c1 if k.chance(0.6) else shade(k.base, 2.4), C.FRONT)
    _trims(k, 0.12)


def dissolve(k):  # squares or dots breaking away between two colours, across the body
    s = k.pick(0.012, 0.018, 0.026)
    i, j = np.floor(C.X / s), np.floor(C.Y / s)
    d = k.pick(j * s - 1.09, (i * s) * k.pick(-1, 1), (i + j) * s * 0.7 - 0.84)
    k.put(P.hash2(i, j, int(k.r.integers(99))) < np.clip(-d / 0.22 + 0.42, 0, 1), k.c1, C.BODY)
    k.flat_back(0.6)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    _trims(k, 0.4)


def two_prints(k):  # a tonal print, and the shoulders in another one
    k.tonal(C.BODY & ~C.RAGLAN, s=1.0)
    k.bold(
        k.c1,
        C.RAGLAN,
        names={"halftone": 1, "slashes": 1, "shards": 1, "bogolan": 1, "glitch": 1, "camo": 0.7, "rain": 0.7},
    )
    _trims(k, 0.1)


def monochrome(k):  # everything in one colour, marks and trims too, the print strong
    k.tonal(s=1.6)
    k.trim = k.cuff = shade(k.base, 1.6)
    k.cover = 0.05


RECIPES = {
    f.__name__: f
    for f in (
        tone_all,
        tone_body,
        tone_rise,
        tone_sides,
        tone_crest,
        tone_panel,
        raglan,
        set_in,
        art_sleeves,
        yoke,
        clean,
        stripes,
        stripes_edged,
        stripes_print,
        stripes_brush,
        stripes_fade,
        stripes_zigzag,
        stripes_wide,
        stripes_shade,
        pinstripes,
        pinstripes_duo,
        hoops,
        hoop_lines,
        sash,
        sash_print,
        centre_band,
        centre_lines,
        heart_stripe,
        chest_band,
        chest_lines,
        chest_v,
        halves,
        halves_shade,
        slant,
        shades,
        checks,
        grade_hem,
        grade_top,
        art_rise,
        art_all,
        art_body,
        art_corner,
        bolt,
        quarters,
        cross,
        saltire,
        big_v,
        v_yoke,
        chevrons_low,
        chevron_up,
        stripes_wave,
        hoops_wave,
        diagonal_all,
        argyle,
        scatter,
        windowpane,
        stripes_taper,
        stripes_hem,
        stripes_sides,
        stripes_grow,
        stripes_three,
        stripes_glow,
        stripes_torn,
        hoops_shrink,
        hoops_few,
        hoops_soft,
        sash_many,
        sash_fade,
        corner_lines,
        split_level,
        hem_shape,
        drips,
        glow_sides,
        spotlight,
        centre_glow,
        centre_art,
        side_art,
        flanks_art,
        curves,
        halves_fade,
        halves_print,
        tricolour,
        swoosh,
        crest_corner,
        sleeve_hoops,
        sleeve_ends,
        raglan_lines,
        pins_v,
        pins_fade,
        brush_band,
        blocks,
        lines_middle,
        echo,
        dissolve,
        two_prints,
        monochrome,
    )
}
# how often, home / away / third: from the real shirts, with the showy ones a little more often than there
W = {
    "tone_all": (6, 8, 6),
    "tone_body": (3, 4, 3),
    "tone_rise": (2, 3, 3),
    "tone_sides": (4, 4, 3),
    "tone_crest": (1.5, 2, 1.5),
    "tone_panel": (1.5, 2, 1.5),
    "raglan": (2.5, 1.5, 1.5),
    "set_in": (2, 1, 1.5),
    "art_sleeves": (1.5, 2, 2),
    "yoke": (1.5, 1, 0.7),
    "clean": (3, 3, 1),
    "stripes": (4, 0, 0),
    "stripes_edged": (2, 0, 0),
    "stripes_print": (1.5, 0, 0),
    "stripes_brush": (1, 0, 0.5),
    "stripes_fade": (1, 0.7, 1),
    "stripes_zigzag": (0.5, 0, 0.5),
    "stripes_wide": (1.5, 0, 0),
    "stripes_shade": (1.5, 1.5, 1),
    "pinstripes": (3, 2.5, 1),
    "pinstripes_duo": (1.5, 1.5, 0.7),
    "hoops": (1.2, 0, 0),
    "hoop_lines": (1, 1, 0.7),
    "sash": (2, 2, 1),
    "sash_print": (0.5, 1, 1),
    "centre_band": (1.5, 1.5, 0.7),
    "centre_lines": (1, 1.5, 0.7),
    "heart_stripe": (1, 1.5, 0.7),
    "chest_band": (1.2, 1.2, 0.5),
    "chest_lines": (1.2, 1.2, 0.5),
    "chest_v": (1, 1, 0.5),
    "halves": (1.5, 0, 0.3),
    "halves_shade": (0.8, 0.6, 1),
    "slant": (0.8, 0, 0.7),
    "shades": (0.8, 0.8, 1.5),
    "checks": (0.4, 0, 0.3),
    "grade_hem": (0.8, 1, 1.5),
    "grade_top": (0.7, 1, 1.3),
    "art_rise": (0.8, 1.8, 2.5),
    "art_all": (1, 1.8, 4),
    "art_body": (0.5, 0.5, 1.5),
    "art_corner": (0.5, 1.2, 1.5),
    "bolt": (0.2, 0.3, 0.4),
}
W |= {
    "quarters": (0.6, 0, 0.3),
    "cross": (0.5, 0.6, 0.4),
    "saltire": (0.3, 0.4, 0.4),
    "big_v": (0.7, 0.7, 0.5),
    "v_yoke": (0.9, 0.9, 0.7),
    "chevrons_low": (0.5, 0.8, 0.7),
    "chevron_up": (0.3, 0.5, 0.6),
    "stripes_wave": (0.4, 0, 0.5),
    "hoops_wave": (0.3, 0, 0.5),
    "diagonal_all": (0.4, 0.5, 0.8),
    "argyle": (0.3, 0, 0.4),
    "scatter": (0.3, 0.7, 1),
    "windowpane": (0.4, 0.6, 0.5),
    "stripes_taper": (0.8, 0, 0.5),
    "stripes_hem": (0.6, 1, 1),
    "stripes_sides": (1, 1.2, 0.8),
    "stripes_grow": (0.5, 0, 0.4),
    "stripes_three": (0.6, 0, 0.4),
    "stripes_glow": (0.8, 0, 0.6),
    "stripes_torn": (0.8, 0.5, 0.8),
    "hoops_shrink": (0.5, 0.6, 0.7),
    "hoops_few": (0.6, 0.8, 0.5),
    "hoops_soft": (0.4, 0.3, 0.7),
    "sash_many": (0.7, 0.9, 0.7),
    "sash_fade": (0.6, 0.8, 0.7),
    "corner_lines": (0.4, 0.8, 0.9),
    "split_level": (0.5, 0, 0.5),
    "hem_shape": (0.4, 0.8, 1),
    "drips": (0.4, 0.5, 0.7),
    "glow_sides": (0.8, 1, 1.2),
    "spotlight": (0.4, 0.5, 1),
    "centre_glow": (0.5, 0.6, 0.8),
    "centre_art": (0.9, 1.1, 0.8),
    "side_art": (0.4, 0.9, 0.9),
    "flanks_art": (1.2, 1.3, 0.8),
    "curves": (1.8, 1.8, 1),
    "halves_fade": (0.5, 0, 0.8),
    "halves_print": (0.4, 0.5, 0.7),
    "tricolour": (0.8, 1.3, 0.6),
    "swoosh": (0.4, 0.7, 0.7),
    "crest_corner": (0.5, 0.8, 0.7),
    "sleeve_hoops": (0.8, 0.8, 0.7),
    "sleeve_ends": (0.8, 0.8, 0.5),
    "raglan_lines": (1.3, 1.3, 0.7),
    "pins_v": (0.6, 0.8, 0.5),
    "pins_fade": (0.7, 0.8, 0.6),
    "brush_band": (0.4, 0.5, 0.7),
    "blocks": (0.4, 0.6, 0.9),
    "lines_middle": (0.4, 0.6, 0.5),
    "echo": (0.3, 0.6, 0.8),
    "dissolve": (0.4, 0, 0.8),
    "two_prints": (0.5, 0.8, 1),
    "monochrome": (0.6, 1.5, 1.6),
}
# a club's own tradition ("tradition" in the json): the recipes that keep to it
FAMILY = {
    "stripes": (
        "stripes",
        "stripes_edged",
        "stripes_print",
        "stripes_brush",
        "stripes_wide",
        "stripes_taper",
        "stripes_three",
        "stripes_glow",
        "stripes_torn",
        "stripes_fade",
    ),
    "hoops": ("hoops", "hoops_shrink", "hoops_soft"),
    "sash": ("sash", "sash_many", "sash_fade"),
    "halves": ("halves", "halves_fade", "quarters"),
    "pinstripes": ("pinstripes", "pinstripes_duo", "pins_v", "pins_fade"),
    "sleeves": ("raglan", "set_in", "sleeve_ends"),
    "band": ("chest_band",),
    "chevron": ("chest_v", "big_v", "v_yoke", "chevrons_low"),
    "vband": ("centre_band", "centre_art", "centre_glow"),
    "plain": ("tone_all", "tone_body", "tone_sides", "clean"),
}


CITY_RECIPES = {
    "tone_all": 3,
    "tone_body": 2,
    "tone_rise": 2,
    "tone_sides": 2,
    "tone_panel": 1.5,
    "art_sleeves": 1.2,
    "art_rise": 2,
    "art_all": 1.5,
    "art_body": 1.5,
    "side_art": 1,
    "centre_art": 0.7,
    "monochrome": 1,
    "halves_print": 0.6,
    "stripes_print": 0.8,
    "sash_print": 0.6,
}

# for a team with its real, large sponsor: what crosses the chest never, the calm ones when it keeps its colours
CROSSING = {
    "chest_v",
    "saltire",
    "cross",
    "sash",
    "sash_print",
    "sash_many",
    "sash_fade",
    "bolt",
    "big_v",
    "chevrons_low",
    "chest_band",
    "chest_lines",
    "brush_band",
    "quarters",
    "slant",
    "halves_print",
    "tricolour",
    "windowpane",
    "argyle",
    "checks",
    "centre_art",
    "centre_lines",
    "centre_band",
    "heart_stripe",
}
CALM = {
    "tone_all",
    "tone_body",
    "tone_rise",
    "tone_sides",
    "tone_crest",
    "raglan",
    "set_in",
    "art_sleeves",
    "clean",
    "monochrome",
    "two_prints",
    "grade_hem",
    "glow_sides",
    "flanks_art",
    "hem_shape",
    "raglan_lines",
    "sleeve_hoops",
    "sleeve_ends",
    "stripes_sides",
    "curves",
    "art_rise",
    "yoke",
    "pins_fade",
}

KEEPER_W = {
    "tone_all": 6,
    "monochrome": 5,
    "tone_rise": 3,
    "two_prints": 2.5,
    "shades": 2.5,
    "blocks": 2.5,
    "tone_sides": 2,
    "tone_body": 2,
    "art_sleeves": 2,
    "art_rise": 2,
    "tone_panel": 1.5,
    "grade_hem": 1.5,
    "dissolve": 1.5,
    "echo": 1.5,
    "corner_lines": 1.3,
    "glow_sides": 1.3,
    "raglan": 1.3,
    "swoosh": 1.2,
    "brush_band": 1,
    "set_in": 1,
    "clean": 1,
    "flanks_art": 1,
    "art_corner": 1,
    "side_art": 0.8,
    "hem_shape": 0.8,
    "spotlight": 0.8,
    "drips": 0.7,
    "chevrons_low": 0.7,
    "pins_fade": 0.7,
    "tone_crest": 0.7,
    "grade_top": 0.7,
    "curves": 0.7,
    "bolt": 0.4,
}
