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
from flkm.fantasy import variants
from flkm.fantasy.colour import as_cloth, cdist, contrast, hexrgb, hue, lum, shade, shade_all
from flkm.fantasy.drawn import Sheet
from flkm.fantasy.masks import band, noise, step, tri, voronoi
from flkm.fantasy.run import pick


class Shirt:
    """the cloth while a recipe works on it; what the recipe leaves unset is drawn from what real kits do"""

    def __init__(self, run, team, slot, r, base, c1, acc, opts):
        self.run = run
        self.team, self.slot, self.r, self.base, self.c1, self.acc, self.opts = team, slot, r, base, c1, acc, opts
        self.img = np.empty((*C.FX.shape, 3), np.float32)
        self.img[:] = base
        self.trim, self.cuff, self.collars, self.sides, self.pipe = None, None, None, None, None
        self.print_name, self.cover, self.sponsor_box = "", 0.0, None
        self.look, self.print_look, self.dice = variants.Look(), 0, None  # as traced, unless `draw` says otherwise
        self.recipe = ""
        self.flat = {n: getattr(C, n) for n in variants.FLAT}  # the cloth itself, while a recipe sees it reshaped

    def known(self, names):
        """without the town's motif when the team has none"""
        return names if self.team.get("motif") else {n: w for n, w in names.items() if n != "city"} or {"dots_fade": 1}

    def pick(self, *a):
        return a[self.r.integers(len(a))]

    def chance(self, p):
        return self.r.random() < p

    def put(self, mask, colour, where=None):
        where = C.SHIRT if where is None else where
        mask = np.asarray(mask, np.float32)
        if mask.ndim and self.look.weight != 1:
            mask = variants.weighed(mask, self.look.weight, where)
        if mask.ndim and self.look.fade and variants.kind(self.recipe) not in variants.PRINTED:
            mask = mask * self.faded()
        a = (mask * where)[..., None]
        self.img = self.img * (1 - a) + np.asarray(colour, np.float32) * a

    def faded(self):
        with C.reshaped(self.flat):
            return variants.faded(self.look.fade)

    def _print_of(self, names, kind):
        """the print asked for, else one of these; the dice are thrown all the same, so that what follows on a
        goalkeeper's second kit is as on the first"""
        drawn = pick(self.r, self.run.fresh(self.known(names), kind))
        return self.opts.get("print") or drawn

    def print_mask(self, name, fade, tonal=True):
        """the print in one of its looks, on the cloth itself"""
        kind = variants.kind(self.recipe)
        if kind == "single":  # the design is the print: it has the design's look
            return np.asarray(P.PRINTS[name](self.team, self.r), np.float32)
        n = self.opts.get("print_variant", 0 if self.dice is None else None)
        self.print_look = variants.choose(self.run, self.dice, "pv", name) if n is None else n
        fades = fade is None and not self.look.fade
        with C.reshaped(self.flat):
            m = variants.print_mask(P.PRINTS[name], name, self.print_look, self.team, self.r, fades)
        if self.look.fade and (tonal or kind in variants.PRINTED):  # else `put` does it
            m = m * self.faded()
        return m

    def tonal(self, where=None, s=None, fade=None, names=None):
        """a print in a shade of whatever cloth lies under it"""
        where = C.SHIRT if where is None else where
        w = names or P.TONAL
        name = self._print_of(w, "pr")
        self.print_name = name
        m = self.print_mask(name, fade)
        if name == "city":
            s = max(s or 1, 1) * 1.35
        elif (
            name in ("roads", "hexagons", "rings", "big_crest", "scales") or name in P.FINE
        ):  # fine shapes: a little stronger
            s = (s or 1) * 1.3
        s = (s if s is not None else self.r.uniform(0.75, 1.25)) * self.look.strength
        if fade is not None:
            m = m * fade
        a = np.asarray(m, np.float32) * where
        self.img = self.img + (shade_all(self.img, s) - self.img) * a[..., None]

    def bold(self, colour, where=None, fade=None, names=None):
        name = self._print_of(names or P.BOLD, "bo")
        self.print_name = name
        m = self.print_mask(name, fade, tonal=False)
        if self.look.strength != 1:  # here a print is thicker, or paler
            m = m * 0.65 if self.look.strength < 1 else variants.weighed(m, 1.5, C.SHIRT)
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
            wide = C.BODY & (C.FY < 1.47) & (C.REL + 0.03 > C.edge(kind, C.FY))
            self.img[wide & ~m] = line
        self.img[m] = self.c1

    def rise(self, y0=None, h=None):
        """1 at the hem to 0 on the chest"""
        y0, h = y0 or self.pick(1.24, 1.32, 1.40), h or self.pick(0.2, 0.3)
        return np.clip((y0 - np.where(C.SLEEVE, 9, C.FY)) / h, 0, 1)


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
        C.BODY & (C.FAX < w), s=1.2, names={"tiles": 3, "city": 1, "facets": 1, "maze": 1, "chevrons": 1, "scales": 1}
    )
    if k.chance(0.5):
        k.put(band(C.FAX - w, 0.0015), k.c1, C.BODY)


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
    d = C.FY - k.pick(1.405, 1.425) - k.pick(0, 0.35) * C.FAX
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
    c = (C.FX + (p / 2 if k.chance(0.5) else 0)) % p - p / 2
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
    n = noise(C.FX * 2.2, C.FY * 0.35, 0.03, s, 4)
    k.put(step(d + 0.016 * n, 0.002) * (noise(C.FX * 3, C.FY * 0.2, 0.02, s + 1, 3) > -0.45), k.c1, C.BODY)
    _stripe_sleeves(k, p / 2)
    k.flat_back()
    k.trim, k.cover = k.c1, 0.45


def stripes_fade(k):  # stripes dissolving downwards or upwards
    d, p = _stripes(k)
    f = np.clip((C.FY - 1.02) / 0.34, 0, 1) if k.chance(0.5) else np.clip((1.42 - C.FY) / 0.34, 0, 1)
    k.put(step(d) * f, k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.trim = k.cuff = k.c1
    k.cover = 0.3


def stripes_zigzag(k):
    w, q = float(k.r.uniform(0.045, 0.068)), k.pick(0.12, 0.20, 0.30)
    x = C.FX + 0.17 * q * (np.abs(((C.FY / q) % 1) - 0.5) * 4 - 1)
    k.put(band((x % (2 * w)) - w, w / 2), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.5)
    k.trim, k.cover = k.c1, 0.5


def stripes_wide(k):  # few, wide ones: one in the middle, one each side
    w = float(k.r.uniform(0.07, 0.085))
    d = w / 2 - np.abs((C.FX + w) % (2 * w) - w)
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
    return band((C.FX + x0) % g - g / 2, w)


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
    k.put(band((C.FY + 0.01) % (2 * w) - w, w / 2), k.c1, C.BODY)
    if k.chance(0.6):
        k.put(band(C.V % (2 * w) - w, w / 2), k.c1, C.SLEEVE)
    elif k.chance(0.5):
        k.img[C.SLEEVE] = k.c1
    k.flat_back(0.5)
    k.trim, k.cover = k.pick(k.base, k.c1), 0.5


def hoop_lines(k):  # thin lines, single or in pairs, well apart
    g = k.pick(0.062, 0.078)
    y = (C.FY + 0.02) % g - g / 2
    m = band(np.abs(y) - 0.006, 0.0022) if k.chance(0.5) else band(y, 0.0032)
    if k.chance(0.5):
        k.tonal(s=0.7, names={"shadow_hoops": 1, "tiles": 1, "waves": 1})
    k.put(m, k.c1, C.BODY)
    k.trim, k.cover = k.c1, 0.07


def sash(k):  # one sash, over the front only or all round
    dr, w = k.pick(-1, 1), float(k.r.uniform(0.036, 0.062))
    d = (C.FX * dr - (C.FY - 1.25)) * 0.78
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
    d = (C.FX * dr - (C.FY - 1.25)) * 0.78 + 0.012 * noise(C.FX, C.FY, 0.05, 3, 3)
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
    k.put(band(C.FX, w), k.c1, C.BODY)
    if k.chance(0.6):
        k.put(band(C.FAX - w - 0.007, 0.0028), k.pick(k.acc, k.c1), C.BODY)
    if k.chance(0.35):
        k.tonal(C.BODY & (C.FAX < w), s=1.3, names={"tiles": 3, "chevrons": 1, "facets": 1, "city": 1})
    k.flat_back(0.5)
    k.trim, k.cover = k.c1, 0.2


def centre_lines(k):  # three lines down the middle
    k.tonal(s=0.7)
    w = k.pick(0.005, 0.008)
    k.put(band(C.FX, w), k.c1, C.BODY)
    k.put(band(C.FAX - 2.6 * w - 0.004, w * 0.55), k.pick(k.acc, k.c1), C.BODY)
    k.flat_back(0.7)
    k.trim = k.cuff = k.c1
    k.cover = 0.07


def heart_stripe(k):  # a group of stripes on the crest's side, all the way down
    x = C.FX - 0.075
    k.tonal(s=0.7)
    w = k.pick(0.012, 0.018)
    k.put(band(x, w), k.c1, C.FRONT)
    k.put(band(np.abs(x) - w - 0.008, 0.0035), k.pick(k.acc, k.c1), C.FRONT)
    k.trim = k.cuff = k.c1
    k.cover = 0.08


def chest_band(k):  # a band behind the sponsor, thin lines above and below
    y, h = 1.282, k.pick(0.05, 0.056)
    rows = C.YS[C.FRONT & (np.abs(C.FY - y) < 0.002) & (C.FAX < 0.04)]
    k.sponsor_box = (440, int(2 * h * C.PX * 0.82 * k.look.high), int(rows.mean()))
    k.tonal(s=0.7)
    where = C.BODY if k.chance(0.6) else C.FRONT
    k.put(band(C.FY - y, h), k.c1, where)
    if k.chance(0.7):
        k.put(band(np.abs(C.FY - y) - h - 0.008, 0.0035), k.pick(k.acc, k.c1), where)
    k.trim = k.cuff = k.c1
    k.cover = 0.18


def chest_lines(k):  # thin stripes over the chest, under the badge
    k.tonal(s=0.8)
    y = 1.362
    k.put(band(C.FY - y, 0.007), k.c1, C.BODY)
    k.put(band(np.abs(C.FY - y) - 0.014, 0.0025), k.pick(k.acc, k.c1), C.BODY)
    k.trim = k.cuff = k.c1
    k.cover = 0.06


def chest_v(k):
    s, h = k.pick(0.45, 0.65), k.pick(0.02, 0.028)
    d = C.FY - (1.345 + s * C.FAX)
    k.tonal(s=0.7)
    k.put(band(d, h), k.c1, C.FRONT)
    if k.chance(0.5):
        k.put(band(d + h + 0.008, 0.003), k.pick(k.acc, k.c1), C.FRONT)
    k.trim = k.cuff = k.c1
    k.collars = {"v": 3, "crew": 1}
    k.cover = 0.12


def halves(k):
    d = C.FX * k.pick(-1, 1)
    if k.chance(0.35):  # torn edge
        d = d + k.pick(0.012, 0.020) * noise(C.FX * k.pick(2, 0.3), C.FY, 0.02, int(k.r.integers(999)), 4)
    k.put(step(d), k.c1)
    if k.chance(0.5) or "print" in k.opts:
        k.tonal(s=0.8)
    if k.chance(0.5):
        k.flat_back(1)
    k.trim, k.cuff, k.cover = k.pick(k.base, k.c1), k.pick(k.base, k.c1), 0.5


def halves_shade(k):  # two shades of one colour
    k.put(step(C.FX * k.pick(-1, 1)), shade(k.base, 1.7), C.BODY)
    k.trim = k.cuff = k.c1


def slant(k):  # cut in two on a steep diagonal
    d = C.FX * k.pick(-1, 1) + k.pick(0.5, 0.9) * (C.FY - 1.22)
    k.put(step(-d), k.c1, C.BODY)
    k.img[C.SLEEVE & (C.FX * 1 > 0)] = k.pick(k.base, k.c1)
    k.tonal(s=0.7)
    if k.chance(0.6):
        k.flat_back(1)
    k.trim, k.cuff, k.cover = k.c1, k.pick(k.base, k.c1), 0.4


def shades(k):  # broad slanting areas in shades of the cloth, a coloured edge on one
    a = k.pick(-1, 1) * k.pick(0.6, 1.0)
    d = C.FX + a * (C.FY - 1.25)
    for off, s in ((0.03, 0.8), (0.10, 1.4), (-0.12, 0.5)):
        k.put(step((d - off) * np.sign(off)), shade(k.base, s), C.BODY)
    k.put(band(d - 0.03, 0.002), k.c1, C.BODY)
    k.trim = k.cuff = k.c1


def checks(k):  # chequerboard, plain sleeves
    s = k.pick(0.042, 0.052)
    k.put((np.floor(C.FX / s + 0.5) + np.floor(C.FY / s)) % 2, k.c1, C.BODY)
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
    f = np.where(C.SLEEVE, 1, np.clip((C.FY - 1.30) / 0.17, 0, 1))
    k.bold(k.c1, C.SHIRT, f, names={"slashes": 1, "halftone": 1, "tiles": 1, "facets": 1, "splash": 1})
    k.put(np.where(C.SLEEVE, 0.75, np.clip((C.FY - 1.40) / 0.10, 0, 1)), k.c1)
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
    d = C.FX * k.pick(-1, 1) - 0.6 * (C.FY - 1.2)
    k.bold(
        k.c1, C.FRONT, np.clip((d - 0.01) / 0.10, 0, 1), names={"slashes": 3, "splash": 1, "halftone": 1, "facets": 1}
    )
    k.trim = k.cuff = k.c1
    k.cover = 0.15


def bolt(k):  # a broad flash from shoulder to hem instead of the sash
    dr, w = k.pick(-1, 1), k.pick(0.044, 0.052)
    y = C.FY - k.pick(1.27, 1.22)
    x = C.FX * dr - 0.60 * y + 0.064 * np.clip(y / 0.026, -1, 1)
    k.tonal(s=0.5)
    k.put(band(x, w + 0.009), k.acc, C.FRONT)
    k.put(band(x, w), k.c1, C.FRONT)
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
    d = C.FX * k.pick(-1, 1)
    q = (d > 0) ^ (C.FY > 1.235)
    k.put(q, k.c1, C.BODY)
    k.img[C.SLEEVE & (d > 0)] = k.base
    k.img[C.SLEEVE & (d < 0)] = k.c1
    if k.chance(0.5) or "print" in k.opts:
        k.tonal(s=0.7)
    k.flat_back(1)
    _trims(k, 0.5, False)


def _in_band(k, y, h):
    """the sponsor inside a band h either side of the height y"""
    rows = C.YS[C.FRONT & (np.abs(C.FY - y) < 0.002) & (C.FAX < 0.04)]
    k.sponsor_box = (440, int(2 * h * C.PX * 0.82 * k.look.high), int(rows.mean()))


def cross(k):  # a cross through the shirt, the sponsor on its arm
    x0, w, y0, h = k.pick(0.0, 0.0, 0.075), k.pick(0.03, 0.04), 1.282, k.pick(0.046, 0.054)
    _in_band(k, y0, h)
    k.tonal(s=0.7)
    if k.chance(0.4):
        k.put(np.maximum(band(C.FX - x0, w + 0.007), band(C.FY - y0, h + 0.007)), _second(k), C.FRONT)
    k.put(np.maximum(band(C.FX - x0, w), band(C.FY - y0, h)), k.c1, C.FRONT)
    _trims(k, 0.25)


def saltire(k):  # two crossing bands
    w = k.pick(0.026, 0.036)
    d = np.minimum(np.abs(C.FX - (C.FY - 1.14)), np.abs(C.FX + (C.FY - 1.14))) * 0.707  # meeting under the sponsor
    k.tonal(s=0.7)
    if k.chance(0.35):
        k.put(band(d, w + 0.006), _second(k), C.FRONT)
    k.put(band(d, w), k.c1 if k.chance(0.6) else shade(k.base, 2.0), C.FRONT)
    _trims(k, 0.25)


def big_v(k):  # a deep V from the shoulders to the belly
    s, h = k.pick(1.0, 1.3, 1.6), k.pick(0.045, 0.06)
    d = C.FY - (1.235 + s * C.FAX)
    k.tonal(s=0.7)
    k.put(band(d, h), k.c1, C.FRONT)
    if k.chance(0.5):
        k.put(band(d + h + 0.012, 0.005), _second(k), C.FRONT)
    k.collars = {"v": 3, "crew": 1}
    _trims(k, 0.25)


def v_yoke(k):  # shoulders and chest of the second colour, ending in a V
    s, y0 = k.pick(0.3, 0.6, 0.9), k.pick(1.325, 1.345)
    d = C.FY - (y0 + s * C.FAX)
    k.tonal(s=0.7)
    k.put(step(d), k.c1, C.FRONT)
    k.put(1.0, k.c1, C.SLEEVE if k.chance(0.5) else False)
    if k.chance(0.7):
        k.put(band(d + 0.012, 0.004), _second(k), C.FRONT)
    k.collars = {"v": 2, "crew": 1, "polo": 1}
    k.trim, k.cuff, k.cover = k.pick(k.base, k.c1), k.c1, 0.3


def chevrons_low(k):  # two or three open V's, one under the other
    n, s, w = k.pick(2, 3), k.pick(0.35, 0.55), k.pick(0.007, 0.009)
    d = C.FY - (1.385 + s * C.FAX)  # above the sponsor
    k.tonal(s=0.7)
    for i in range(n):
        k.put(band(d + i * w * 3.4, w), k.c1 if i % 2 == 0 else _second(k), C.FRONT)
    _trims(k, 0.15)


def chevron_up(k):  # an arrow pointing up from the hem
    s, h = k.pick(0.5, 0.8), k.pick(0.03, 0.045)
    d = C.FY - (1.21 - s * C.FAX)
    k.tonal(s=0.7)
    k.put(band(d, h), k.c1, C.FRONT)
    if k.chance(0.6):
        k.put(step(-d - h - 0.02), shade(k.base, 1.6), C.FRONT)
    _trims(k, 0.15)


def stripes_wave(k):  # stripes flowing like water
    w, a = float(k.r.uniform(0.045, 0.06)), k.pick(0.012, 0.02)
    x = C.FX + a * np.sin(C.FY * 2 * np.pi / k.pick(0.18, 0.26))
    k.put(band((x % (2 * w)) - w, w / 2), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.5)
    k.trim, k.cover = k.c1, 0.5


def hoops_wave(k):  # hoops flowing, or arrows pointing down with a thin line of light in each
    if k.chance(0.5):
        w, p = float(k.r.uniform(0.036, 0.05)), k.pick(0.16, 0.24)
        k.put(band(((C.FY + 0.018 * np.sin(C.FX * 2 * np.pi / p)) % (2 * w)) - w, w / 2), k.c1, C.BODY)
    else:
        g, low = k.pick(0.073, 0.088), C.FY - 0.40 * C.FAX
        d = low % g - g / 2
        under = np.clip((1.40 - C.FY + 0.40 * C.FAX) / 0.01, 0, 1)
        k.put(band(d, 0.23 * g) * under, k.c1, C.BODY)
        k.put(band(d + 0.20 * g, 0.0016) * under * np.clip(1.2 - C.FAX * 5, 0, 1), _second(k), C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.5, False)


def diagonal_all(k):  # slanting stripes over the whole body
    w = k.pick(0.018, 0.028, 0.04)
    d = (C.FX * k.pick(-1, 1) + C.FY * k.pick(0.7, 1.0)) * 0.75
    fade = k.rise(1.36, 0.3) if k.chance(0.4) else 1
    k.put(band((d % (2 * w)) - w, w / 2) * fade, k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.7)
    _trims(k, 0.5 if np.isscalar(fade) else 0.25)


def argyle(k):  # large lozenges with a thin line across
    w, h = k.pick((0.075, 0.12), (0.06, 0.09))
    a, b = C.FX / w + C.FY / h, C.FX / w - C.FY / h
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
    k.put(np.maximum(band((C.FX + s / 2) % s - s / 2, w), band(C.FY % s - s / 2, w)), k.c1, C.BODY)
    k.collars = {"polo": 2, "crew": 2, "v": 1}
    k.flat_back(0.5)
    _trims(k, 0.08)


def stripes_taper(k):  # stripes closing to a point, up or down
    w = k.pick(0.05, 0.06)
    f = np.clip((C.FY - 0.98) / 0.46, 0, 1)
    f = f if k.chance(0.5) else 1 - f
    c = (C.FX % (2 * w)) - w
    k.put(step(w * 0.72 * f - np.abs(c)), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.4)


def stripes_hem(k):  # stripes rising from the hem and ending under the sponsor
    w = k.pick(0.012, 0.02, 0.036)
    c = np.floor((C.FX + w) / (2 * w))
    top = 1.17 - 0.09 * P.hash2(c, 3, int(k.r.integers(99))) if k.chance(0.6) else 1.16 - 0.4 * C.FAX
    f = np.clip((top - C.FY) / k.pick(0.004, 0.08), 0, 1)
    k.tonal(s=0.6)
    k.put(band((C.FX + w) % (2 * w) - w, w / 2) * f, k.c1, C.BODY)
    k.flat_back(0.6)
    _trims(k, 0.12)


def stripes_sides(k):  # stripes on the flanks, or tongues of flame; the middle left plain
    k.tonal(s=0.7)
    if k.chance(0.4):
        s = int(k.r.integers(999))
        x = C.FAX + 0.016 * noise(C.FX, C.FY, 0.05, s, 2)
        flame = np.sin(x * 2 * np.pi / 0.030 + 3.2 * noise(C.FX, C.FY * 0.6, 0.06, s + 1, 2))
        k.put(np.clip(0.5 + 0.9 * flame, 0, 1) * np.clip((x - 0.095) / 0.035, 0, 1), k.c1, C.BODY)
    else:
        w, n = k.pick(0.010, 0.016, 0.022), k.pick(2, 3, 4)
        for i in range(n):
            wide = w * (0.5 if i % 2 == 0 else 0.3)
            k.put(band(C.FAX - (0.105 + i * w * 1.9), wide), k.c1 if i % 2 == 0 else _second(k), C.BODY)
    k.flat_back(0.5)
    _trims(k, 0.12)


def stripes_grow(k):  # thin in the middle, wider towards the sides
    q = np.sqrt(C.FAX / 0.20)
    k.put(step(np.sin(q * 2 * np.pi * k.pick(3, 4)) * 0.02, 0.004), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.7)
    _trims(k, 0.45)


def stripes_three(k):  # three colours in turn
    w = float(k.r.uniform(0.034, 0.046))
    i = np.floor((C.FX + w / 2) / w) % 4
    k.put(i == 1, k.c1, C.BODY)
    k.put(i == 3, _second(k), C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.5)


def stripes_glow(k):  # stripes soft on both edges, or with edges like fur
    w = float(k.r.uniform(0.05, 0.075))
    f = 0.75 * np.cos(C.FX * 2 * np.pi / (2 * w) + k.pick(0, np.pi))
    if k.chance(0.5):  # level hairs, each its own length
        n = noise(C.FX * 0.10, C.FY, 0.0035, int(k.r.integers(999)), 2)
        k.put(step(f + 0.9 * n, 0.08), k.c1, C.BODY)
    else:
        k.put(np.clip(0.5 + f, 0, 1), k.c1, C.BODY)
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
            "zebra": 0.8,
            "splinters": 0.8,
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
    f = np.clip((1.21 - C.FY) / 0.22, 0, 1)
    k.put(step((g * 0.5 * f) - np.abs((C.FY % g) - g / 2)), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.3)


def hoops_few(k):  # two or three hoops on the belly
    n, w = k.pick(2, 3), k.pick(0.012, 0.018, 0.026)
    k.tonal(s=0.7)
    for i in range(n):
        k.put(band(C.FY - (1.155 - i * w * 3.2), w), k.c1 if i != 1 else _second(k), C.BODY)
    _trims(k, 0.12)


def hoops_soft(k):  # hoops fading into each other
    g = k.pick(0.09, 0.12)
    f = (C.FY % g) / g
    k.put(np.where(f < 0.55, f / 0.55, 0) * 0.95, k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.6)
    _trims(k, 0.4)


def sash_many(k):  # three or four narrow bands side by side
    dr, n = k.pick(-1, 1), k.pick(2, 3, 4)
    w = k.pick(0.009, 0.013)
    d = (C.FX * dr - (C.FY - 1.25)) * 0.78
    k.tonal(s=0.7)
    for i in range(n):
        k.put(band(d - (i - (n - 1) / 2) * w * 3.1, w), k.c1 if i % 2 == 0 else _second(k), C.FRONT)
    _trims(k, 0.15)


def sash_fade(k):  # a sash strong on the shoulder, gone at the hem
    dr, w = k.pick(-1, 1), k.pick(0.045, 0.06)
    d = (C.FX * dr - (C.FY - 1.25)) * 0.78
    f = np.clip((C.FY - 1.05) / 0.25, 0, 1)
    k.put(band(d, w) * (f if k.chance(0.6) else 1 - f), k.c1, C.FRONT)
    if k.chance(0.5):
        k.tonal(s=0.8)
    _trims(k, 0.18)


def corner_lines(k):  # slanting lines filling one lower corner
    dr, g = k.pick(-1, 1), k.pick(0.016, 0.024, 0.034)
    d = C.FX * dr - 0.85 * (C.FY - 1.13)
    k.tonal(s=0.6)
    grow = np.clip(d / 0.22, 0, 1)
    k.put(step(grow * g * 0.36 - np.abs((d % g) - g / 2)) * (d > 0), k.c1, C.FRONT)
    _trims(k, 0.12)


def split_level(k):  # one colour above, another below, a line between
    y0 = k.pick(1.175, 1.36)
    d = C.FY - y0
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
        k.put(m * np.clip((1.24 - C.FY) / 0.02, 0, 1) if how == "ridges" else m, k.c1, C.BODY)
        k.print_name = how
    elif how == "peaks":
        for i, y in enumerate((1.16, 1.11, 1.06)):
            k.put(
                step(y + 0.05 * tri(C.FX / 0.055 + 0.5 * i) - C.FY),
                k.base * (0.66 - 0.33 * i) + k.c1 * (0.34 + 0.33 * i),
                C.BODY,
            )
    elif how == "flames":
        top = 1.07 + 0.16 * np.clip(noise(C.FX, np.full_like(C.FX, 0.5), 0.028, s, 2) + 0.3, 0, 1)
        k.put(np.clip((top - C.FY) / 0.05, 0, 1), k.c1, C.BODY)
    else:
        x = np.abs((C.FX / 0.062) % 1 - 0.5)
        k.put(
            (C.FY < 1.13) & ~((C.FY < 1.075 + 0.045 * np.sqrt(np.clip(1 - (x / 0.34) ** 2, 0, 1))) & (x < 0.34)),
            k.c1,
            C.BODY,
        )
    k.flat_back(0.4)
    _trims(k, 0.15)


def drips(k):  # paint running down from the shoulders, or bars rising from the hem
    g, s = k.pick(0.009, 0.014, 0.02), int(k.r.integers(99))
    c = np.floor(C.FX / g)
    if k.chance(0.5):
        end = 1.415 - 0.075 * P.hash2(c, 1, s) ** 1.5
        k.put(C.FY > end, k.c1, C.BODY)
        k.img[C.SLEEVE] = k.c1
    else:
        end = 1.03 + 0.15 * P.hash2(c, 1, s) ** 1.8
        k.put(C.FY < end, k.c1, C.BODY)
    _trims(k, 0.2, False)


def glow_sides(k):  # the flanks melting into the second colour
    f = np.clip((C.REL - 0.42) / 0.5, 0, 1) ** 1.3
    k.put(f, k.c1, C.BODY)
    if k.chance(0.5):
        k.img[C.SLEEVE] = k.c1
    k.tonal(s=0.8)
    _trims(k, 0.2)


def spotlight(k):  # light round the chest, deeper at the edges
    d = np.hypot(C.FX * 1.2, C.FY - 1.27)
    k.put(np.clip((d - 0.08) / 0.24, 0, 1), k.pick(k.c1, shade(k.base, 2.8)), C.BODY)
    if k.chance(0.6):
        k.tonal(s=0.9, names={"rays": 2, "dots": 1, "lattice": 1, "ripple": 1, "diamonds": 1})
    k.img[C.SLEEVE] = k.img[C.BODY & C.FRONT & (C.FY > 1.42)].mean(0)
    _trims(k, 0.25)


def centre_glow(k):  # a soft column down the middle
    w = k.pick(0.05, 0.08)
    k.put(np.exp(-((C.FX / w) ** 2)), k.c1, C.BODY)
    if k.chance(0.6):
        k.tonal(s=0.9)
    k.flat_back(0.7)
    _trims(k, 0.25)


def centre_art(k):  # a column of ornament
    w = k.pick(0.022, 0.034, 0.05)
    k.img[C.BODY & (C.FAX < w)] = shade(k.base, 0.9)
    k.bold(
        k.c1,
        C.BODY & (C.FAX < w),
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
    k.put(band(C.FAX - w, 0.0022), k.c1, C.BODY)
    k.flat_back(1)
    _trims(k, 0.15)


def side_art(k):  # one side of the front in a print
    d = C.FX * k.pick(-1, 1) - k.pick(0.045, 0.07)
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
    m = C.BODY & (C.FY < 1.40) & (C.REL > k.pick(0.66, 0.74))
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
    q = np.clip((C.FY - 1.0) / 0.45, 0, 1)
    x0 = {
        "in": 0.155 - 0.05 * np.sin(q * np.pi),
        "out": 0.105 + 0.06 * (2 * q - 1) ** 2,
        "double": 0.15 - 0.045 * np.sin(q * np.pi),
    }[how]
    k.tonal(s=0.7)
    if k.chance(0.4):
        k.img[C.BODY & (C.FAX > x0) & (C.FY < 1.45)] = k.c1
        k.put(band(C.FAX - x0, 0.002), _second(k), C.BODY & (C.FY < 1.45))
    else:
        k.put(band(C.FAX - x0, 0.0026), k.c1, C.BODY & (C.FY < 1.45))
        if how == "double":
            k.put(band(C.FAX - x0 - 0.011, 0.0016), _second(k), C.BODY & (C.FY < 1.45))
    _trims(k, 0.06)


def halves_fade(k):  # two colours melting in the middle, softly or a stripe at a time
    d = C.FX * k.pick(-1, 1)
    if k.chance(0.5):
        k.put(np.clip(np.floor(d / 0.034 + 0.5) / 6 + 0.5, 0, 1), k.c1)
    else:
        k.put(np.clip(d / 0.12 + 0.5, 0, 1), k.c1)
    if k.chance(0.7) or "print" in k.opts:
        k.tonal(s=0.9)
    k.flat_back(0.5)
    _trims(k, 0.45, False)


def halves_print(k):  # one half in a print
    d = C.FX * k.pick(-1, 1)
    k.bold(k.c1, C.SHIRT & (d > 0))
    k.flat_back(0.8)
    _trims(k, 0.3, False)


def tricolour(k):  # three bands together: down one side, across, or slanting
    w, how = k.pick(0.010, 0.016), k.pick("side", "across", "slant", "middle")
    d = {"side": C.FX - 0.075, "across": C.FY - 1.36, "slant": (C.FX - (C.FY - 1.25)) * 0.78, "middle": C.FX}[how]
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
    y = C.FY - 1.01 - s * np.clip(C.FX * dr + 0.17, 0, 1) ** 2 * 3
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
        k.put(band(C.RAG_D - i * w * 3.6, w), k.c1 if i % 2 == 0 else _second(k), C.SHIRT & (C.FAX > 0.05))
    _trims(k, 0.05)


def pins_v(k):  # pinstripes hanging from a V on the chest
    g = k.pick(0.02, 0.03, 0.042)
    y0 = k.pick(1.35, 1.40) + k.pick(0.3, -0.3, 0.7) * C.FAX
    m = _pins(k, g, 0.0019)
    k.put(m * (C.FY < y0), k.c1, C.BODY)
    if k.chance(0.5):
        k.put(band(C.FY - y0, 0.002), k.c1, C.BODY)
    k.flat_back(0.5)
    _trims(k, 0.06)


def pins_fade(k):  # pinstripes dying out upwards or downwards
    g = k.pick(0.018, 0.028, 0.04)
    f = np.clip((C.FY - 1.08) / 0.3, 0, 1) if k.chance(0.5) else np.clip((1.40 - C.FY) / 0.3, 0, 1)
    k.put(_pins(k, g, 0.0022) * f, k.c1, C.BODY)
    k.flat_back(0.5)
    _trims(k, 0.05)


def brush_band(k):  # one stroke of paint across the chest, or slanting
    a, s = k.pick(0.0, 0.0, 0.45, -0.45), int(k.r.integers(999))
    if a == 0:
        _in_band(k, 1.265, 0.050)
    d = (C.FY - 1.265) - a * C.FX
    n = noise(C.FX * 0.4, C.FY * 2.6, 0.035, s, 4)
    end = np.clip((0.17 - np.abs(C.FX + 0.05 * n)) / 0.02, 0, 1)
    k.put(
        step(0.066 + 0.02 * n - np.abs(d), 0.003) * (noise(C.FX * 0.25, C.FY * 5, 0.03, s + 1, 3) > -0.62) * end,
        k.c1,
        C.FRONT,
    )
    _trims(k, 0.3)


def blocks(k):  # flat angular pieces, two shades and the second colour
    dr = k.pick(-1, 1)
    x, y = C.FX * dr, C.FY - 1.25
    k.put(step(x + 0.55 * y - 0.05), shade(k.base, 1.2), C.FRONT)
    k.put(step(-y - 0.9 * x - 0.10), shade(k.base, 2.0), C.FRONT)
    k.put(step(x - 0.55 * y - 0.135), k.c1, C.FRONT)
    k.put(step(-x - 0.7 * y - 0.17), k.c1, C.FRONT)
    k.put(band(x - 0.55 * y - 0.128, 0.0022), _second(k), C.FRONT)
    _trims(k, 0.18)


def lines_middle(k):  # upright lines close together in the middle, thinning out
    q = np.abs(C.FX)
    x = np.sign(C.FX) * q**1.5 * 6
    k.put(band((x * 9) % 1 - 0.5, 0.16) * np.clip((0.15 - q) / 0.03, 0, 1), k.c1, C.BODY)
    k.flat_back(0.7)
    _trims(k, 0.15)


def echo(k):  # rings spreading from the crest or from below
    cx, cy = k.pick((0, 0.95), (0.17, 1.02), (-0.17, 1.02))
    g = k.pick(0.03, 0.045)
    d = np.hypot(C.FX - cx, C.FY - cy)
    f = np.clip((0.27 - d) / 0.12, 0, 1)  # gone before the sponsor
    k.put(band((d % g) - g / 2, g * 0.17) * f, k.c1 if k.chance(0.6) else shade(k.base, 2.4), C.FRONT)
    _trims(k, 0.12)


def dissolve(k):  # squares or dots breaking away between two colours, across the body
    s = k.pick(0.012, 0.018, 0.026)
    i, j = np.floor(C.FX / s), np.floor(C.FY / s)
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


# what the real shirts farthest from all the recipes above showed, traced on their textures: points in millimetres,
# across from the middle and up from the ground

SPLINTERS = (
    ((-200, 1262), (10, 1438), (-208, 885), (-245, 885), (-198, 1060), (-193, 1150)),
    ((-15, 1505), (150, 1505), (198, 1450), (208, 1370), (192, 1150), (198, 1060), (177, 985), (12, 1440)),
    ((-82, 1205), (177, 985), (140, 885), (-150, 885), (0, 975)),
    ((-255, 1055), (-198, 1080), (-213, 975)),
    ((255, 1055), (198, 1080), (203, 1000), (245, 885), (255, 885)),
)
RIDGE = (
    (
        (-225, 1335),
        (-220, 1322),
        (-170, 1316),
        (-145, 1303),
        (-90, 1321),
        (-25, 1359),
        (20, 1351),
        (60, 1321),
        (106, 1280),
    )
    + ((150, 1294), (190, 1301), (211, 1322), (225, 1337), (223, 1326), (196, 1296), (150, 1287), (107, 1274))
    + ((58, 1313), (18, 1345), (-22, 1351), (-88, 1313), (-146, 1298), (-170, 1309), (-222, 1316)),
    ((-150, 1303), (-90, 1320), (-22, 1357), (-35, 1335), (-42, 1305), (-85, 1286), (-55, 1276), (-100, 1287)),
    ((112, 1281), (104, 1274), (88, 1264)),
)
LANES = (
    (((-127, 870), (-127, 1188), (-102, 1198), (-102, 870)), ((-186, 1510), (-186, 1461), (-160, 1471), (-160, 1510))),
    (((33, 870), (33, 1156), (58, 1166), (58, 870)), ((-18, 1510), (-18, 1383), (6, 1396), (6, 1510))),
)
LANE_LINES = (
    ((-240, 1385), (-240, 870)),
    ((240, 1385), (240, 870)),
    ((-208, 1452), (-128, 1483), (-128, 870)),
    ((-102, 870), (-102, 1198)),
    ((-128, 1188), (-18, 1230), (-18, 1510)),
    ((-18, 1383), (8, 1396)),
    ((8, 1510), (8, 1147), (122, 1190), (122, 1400)),
    ((33, 870), (33, 1156)),
    ((58, 870), (58, 1166)),
    ((-186, 1510), (-186, 1461)),
    ((-160, 1510), (-160, 1471)),
)


def _cut(pieces, side=1, down=0.0):
    """a mask of those polygons"""
    s = Sheet()
    for p in pieces:
        s.poly([(side * x / 1000, y / 1000 - down) for x, y in p])
    return s.mask()


def _flip(points):
    return [(-x, y) for x, y in points]


def _curve(points):
    """a smooth line through points in millimetres, from the top down"""
    x, y = np.array(points, float).T / 1000
    v = np.linspace(y[0], y[-1], 60)
    u = np.interp(v[::-1], y[::-1], x[::-1])[::-1]
    u[5:-5] = np.convolve(u, np.ones(11) / 11, "valid")
    return list(zip(u, v, strict=True))


def chevrons_all(k):  # great arrows, solid and hatched in turn: every edge is made of level lines
    s, g = k.pick(1.6, 1.6, 1.1) * k.pick(1, 1, -1), k.pick(0.0125, 0.016)
    q = ((C.V - s * np.abs(C.U) - k.pick(0.94, 1.02)) / k.pick(0.26, 0.21)) % 1
    m = band((C.V / g) % 1 - 0.5, 0.20 + 0.32 * step(0.24 - np.abs(q - 0.5), 0.05))
    fades = k.chance(0.3)
    k.put(m * k.rise(1.40, 0.3) if fades else m, k.c1, C.BODY)
    k.flat_back(0.7)
    _trims(k, 0.25 if fades else 0.5)


def diagonal_bars(k):  # steep bars joined and cut like the walls of a maze
    side, w, s = k.pick(-1, 1), k.pick(0.105, 0.125), int(k.r.integers(99))
    b = (C.U * side + (C.V - 1.2) / 1.62) / w
    i, x = np.floor(b), b % 1
    v = C.V / 0.27 + P.hash2(i, i, s)
    level = np.abs(v % 1 - 0.5) < 0.09  # where the wall is cut, or the lane closed
    odd = P.hash2(i, np.floor(v), s + 1)
    k.put(np.where(x < 0.52, ~(level & (odd < 0.45)), level & (odd > 0.5)), k.c1, C.BODY)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    k.flat_back(0.7)
    _trims(k, 0.5)


def wedges(k):  # the front cut into great splinters of two colours, piping along the sides
    side = k.pick(-1, 1)
    k.tonal(s=0.4)
    k.put(_cut(SPLINTERS, side), k.c1, C.FRONT)
    line = Sheet()
    edge = [(-150, 1505), (-198, 1450), (-210, 1370), (-192, 1150), (-198, 1060), (-245, 885)]
    for d in (-1, 1):
        line.line(_curve([(d * x, y) for x, y in edge]), 0.0045)
    k.put(line.mask(), _second(k), C.FRONT)
    _trims(k, 0.3)


def deep_v(k):  # a great V, an arm in the second colour, the other nearly in the shade, a thin light edge
    s, wide, side = k.pick(1.73, 1.73, 1.4), k.pick(0.21, 0.16), k.pick(-1, 1)
    d = C.V - k.pick(1.07, 1.10) - s * np.abs(C.U)
    arm = step(np.minimum(d, wide - d))
    k.tonal(s=0.4)
    k.put(arm, k.c1, C.FRONT)
    if k.chance(0.6):
        dark = np.clip(0.25 + (C.V - 1.20) / 0.25, 0, 0.8) * (C.U * side < 0)
        k.put(arm * dark, shade(k.base, 1.0), C.FRONT)
    k.put(band(np.minimum(d, wide - d), 0.0022), k.pick(_second(k), shade(k.c1, 2.5)), C.FRONT)
    k.collars = {"v": 3, "crew": 1}
    _trims(k, 0.25)


def stripes_raster(k):  # a few stripes whose edges break up into tiny checks
    p, half, s = k.pick(0.124, 0.105), k.pick(0.022, 0.028), 0.0042
    x = np.abs((C.U + p / 2) % p - p / 2)
    checks = (np.floor((C.U + p / 2) / s) + np.floor(C.V / s)) % 2 == 0
    k.put((x < half) | ((x < half + 3 * s) & checks), k.c1, C.BODY & (np.abs(C.U) < 1.5 * p))
    _stripe_sleeves(k, p / 2)
    k.flat_back()
    _trims(k, 0.4)


def stripes_hatched(k):  # stripes made of short level lines, that wave all over the shoulders
    p, g = k.pick(0.066, 0.085), k.pick(0.008, 0.0105)
    x = np.abs(C.U % p - p / 2)
    yoke = step(C.V - 1.40 + 1.6 * C.U**2 + 0.02 * x / p, 0.004) * k.pick(1, 1, 0)
    wave = 0.0035 * np.sin(C.U * 2 * np.pi / 0.022) * yoke
    m = band(((C.V + wave) / g) % 1 - 0.5, 0.24) * np.maximum(step(p * 0.23 - x), yoke)
    k.put(m, k.c1, C.BODY)
    _stripe_sleeves(k, p / 2)
    k.flat_back()
    _trims(k, 0.35)


def stripes_shift(k):  # large squares, every second one hatched with steep lines, or full
    w, h = k.pick((0.094, 0.094), (0.075, 0.075), (0.062, 0.125))
    m = (np.floor(C.U / w + 0.5) + np.floor((C.V - 0.92) / h)) % 2
    if k.chance(0.65):
        m = m * band(((C.U + 0.28 * C.V) / k.pick(0.0115, 0.015)) % 1 - 0.5, 0.26)
    k.put(m, k.c1, C.BODY)
    k.flat_back(0.7)
    _trims(k, 0.4)


def checks_low(k):  # broad stripes, cut lower and lower down by taller and taller levels where the colours change place
    w = k.pick(0.106, 0.085)
    swap = np.zeros(C.V.shape, bool)
    for at, half in ((1.335, 0.004), (1.277, 0.006), (1.222, 0.010), (1.155, 0.017), (1.074, 0.030), (0.985, 0.012)):
        swap |= np.abs(C.V - at) < half
    k.put((np.floor(C.U / w + 0.5) % 2 == 0) ^ swap, k.c1, C.BODY)
    k.flat_back(0.6)
    _trims(k, 0.45)


def serrated(k):  # a strip down the middle, its edges like a saw, a zigzag seam on each half
    p, wide = k.pick(0.022, 0.030), k.pick(0.030, 0.038)
    x, z = np.abs(C.U), tri(C.V / p)
    k.tonal(s=0.5)
    colour = k.pick(k.c1, shade(k.base, 2.2), shade(k.base, 2.2))
    m = step(wide + 0.026 * z - x)
    for at in (-0.004, wide * 0.55):
        m = m * (1 - 0.55 * band(x - at - 0.024 * (1 - z), 0.0022))
    k.put(m, colour, C.FRONT)
    _trims(k, 0.15)


def medallion(k):  # a calendar of stone, as wide as the shirt: rings of signs, arms, a border of patterns
    y = C.V - k.pick(1.295, 1.27)
    d, a = np.hypot(C.U, y), np.arctan2(C.U, y)
    turn = a / (2 * np.pi)

    def signs(n, wide, off=0.0):  # n short marks around
        return np.abs((turn * n + off) % 1 - 0.5) < wide

    def ring(at, half):
        return band(d - at, half) > 0.5

    m = (d < 0.040) & ~(np.abs(d - 0.021 - 0.011 * np.cos(5 * a)) < 0.0035)
    m |= ring(0.050, 0.0035) & signs(14, 0.36)
    m |= ring(0.064, 0.007)
    m |= ring(0.086, 0.012) & ~((np.abs(np.abs(d - 0.086) - 0.004) < 0.002) & signs(20, 0.32))
    q = np.abs((turn * 4) % 1 - 0.5)  # four arms aslant
    arm = (q < 0.062 + 0.35 * (d - 0.10)) & (d > 0.103) & (d < 0.178)
    m |= arm & ~((np.abs(np.abs(d - 0.150) - 0.010) < 0.0035) & (q < 0.07))
    q = np.abs((turn * 4 + 0.5) % 1 - 0.5)  # four points between them
    point = (q < (0.196 - d) * 1.25) & (d > 0.103)
    m |= point & ~((q < (0.178 - d) * 1.0) & (d > 0.122))
    for i in range(8):
        b = (i + 0.5) * np.pi / 4 + (0.09 if i % 2 else -0.09)
        e = np.hypot(C.U - 0.178 * np.sin(b), y - 0.178 * np.cos(b))
        m |= (np.abs(e - 0.012) < 0.003) | (e < 0.0045)
    m |= ring(0.215, 0.014) & ~((np.abs(np.abs(d - 0.215) - 0.0045) < 0.0025) & signs(20, 0.24))
    m |= ring(0.236, 0.002)
    x = np.abs((turn * 44) % 1 - 0.5)
    m |= ring(0.258, 0.013) & ~(np.abs(np.abs(d - 0.258) / 0.013 - 2 * x) < 0.24)
    u = np.hypot(((turn * 40) % 1 - 0.5) * 0.047, np.minimum(d - 0.300, 0))  # a row of arches
    m |= ring(0.300, 0.018) & (np.abs(u - 0.013) < 0.004)
    g = (d - 0.330) / 0.011  # steps and keys, as far as the shirt goes
    key = np.where(np.floor(g / 4) % 2, turn * 30, turn * 30 + 0.5) % 1
    m |= (d > 0.330) & ((np.floor(g) % 4 == 0) | ((key < 0.16) & (g % 4 < 3)) | ((key > 0.45) & (g % 4 > 2)))
    k.put(m, k.c1 if k.chance(0.2) else shade(k.base, k.pick(1.6, 2.2)), C.FRONT)
    _trims(k, 0.1)


def body_map(k):  # a knitted structure where the body warms up: a point down the front and a leaf under each arm
    centre = (np.abs(C.U) < 0.115 * (C.V - 0.95) / 0.42) & (C.V < 1.44)
    leaf = [
        (-255, 1375),
        (-200, 1380),
        (-150, 1320),
        (-108, 1235),
        (-112, 1105),
        (-150, 1125),
        (-205, 1220),
        (-255, 1290),
    ]
    side = _cut([leaf, _flip(leaf)]) > 0.5
    k.put(band((C.V / 0.0105) % 1 - 0.5, 0.2) * ~(centre | side), shade(k.base, 0.35), C.FRONT)
    k.img[C.FRONT & side] = shade(k.base, 0.7)
    knits = {"dots": 1, "scales": 1, "hatch": 1, "triangles": 1, "basket": 1, "knit": 1, "tread": 0.7}
    k.tonal(C.FRONT & (centre | side), s=1.1, names=knits)
    if k.chance(0.4):
        k.pipe = k.pick(k.c1, k.acc)
    _trims(k, 0.05)


def horizon(k):  # the ridge of a mountain drawn with one stroke, or a wave, or a heartbeat
    how, low, s = k.pick("hills", "hills", "wave", "beat"), k.pick(0.20, 0.23), Sheet()
    if how == "hills":
        for piece in RIDGE:
            s.poly([(x / 1000, y / 1000 - low) for x, y in piece])
    else:
        x = np.linspace(-0.3, 0.3, 241)
        beat = 0.10 * np.maximum(1 - np.abs(x - 0.03) / 0.022, 0) - 0.05 * np.maximum(1 - np.abs(x) / 0.016, 0)
        y = 1.32 - low + (beat if how == "beat" else 0.03 * np.sin(x * 2 * np.pi / 0.19))
        s.line(list(zip(x, y, strict=True)), k.pick(0.005, 0.008))
    k.put(s.mask(), k.c1, C.FRONT)
    _trims(k, 0.08)


def angles(k):  # black lines that run down and turn aslant, two of them opening into a coloured stripe
    side = k.pick(-1, 1)
    k.tonal(s=0.4)
    k.put(_cut(LANES[0], side), _second(k), C.FRONT)
    k.put(_cut(LANES[1], side), k.c1, C.FRONT)
    s = Sheet()
    for p in LANE_LINES:
        s.line([(side * x / 1000, y / 1000) for x, y in p], 0.0032)
    k.put(s.mask(), k.pick(k.c1, k.acc, shade(k.base, 3.5)), C.FRONT)
    _trims(k, 0.12)


def diagonal_lines(k):  # a few thin lines aslant across a plain shirt, far apart, two colours
    side, w, d = k.pick(-1, 1), k.pick(0.0018, 0.0024, 0.0034), C.U * 0.707
    d = d * side - 0.707 * (C.V - 1.22)
    two = _second(k)
    for i, at in enumerate((-0.270, -0.156, -0.042, 0.105, 0.218, 0.330)):
        k.put(band(d - at, w), two if i in (1, 5) else k.c1, C.FRONT)
    _trims(k, 0.1)


def plume(k):  # the ribs of a palm leaf: curved blades that rise from the middle to both sides
    g, x = k.pick(0.10, 0.125), np.abs(C.U)
    q = ((C.V - 0.13 * (1 - np.exp(-x / 0.05)) - 0.30 * x) / g) % 1 - 0.5
    c = k.c1 if k.chance(0.4) else shade(k.base, 1.9)
    k.put(band(q, 0.25 * np.clip(0.35 + x / 0.09, 0, 1)), c, C.FRONT)
    _trims(k, 0.2)


def lightning(k):  # leaning stripes with the edges of a thunderbolt, their dark twin behind them
    side, p, tooth = k.pick(-1, 1), k.pick(0.145, 0.125), k.pick(0.095, 0.075)
    d = C.U * side - 0.38 * (C.V - 1.25)
    d = d + 0.034 * ((C.V + 1.5 * d) / tooth % 1)
    x = np.abs(d % p - p / 2)
    k.put(step(0.049 - x), shade(k.base, 1.6), C.BODY)
    k.put(step(0.034 - x), k.c1, C.BODY)
    k.put(band(x - 0.018, 0.0025), shade(k.c1, 0.9), C.BODY)
    k.flat_back(0.7)
    _trims(k, 0.5)


def mosaic(k):  # pieces of glass of many colours on three upright stripes, plain where the sponsor goes
    (a, b, _), i = voronoi(k.pick(0.055, 0.066), k.r)
    x = np.abs(C.U)
    where = ((x > 0.125) | ((x < 0.040) & ((C.V > 1.375) | (C.V < 1.285)))) & C.FRONT
    piece = where & (b - a > 0.0075)
    two = _second(k)
    n = np.floor(P.hash2(i, i, 5) * 5)
    for j, colour in enumerate((k.c1, two, shade(k.c1, 1.8), shade(two, 1.8), shade(k.base, 2.6))):
        k.img[piece & (n == j)] = colour
    k.img[C.SLEEVE & (b - a > 0.0075) & (n < 2)] = k.c1
    _trims(k, 0.3)


# the groups of real shirts that had nothing like them here


def wide_band(k):  # a block of colour as high as the chest, the sponsor inside, a dark line on both edges
    y, h = k.pick(1.292, 1.275), k.pick(0.070, 0.060, 0.085)
    d = np.abs(C.V - y)
    k.tonal(s=0.6)
    k.put(step(h - d), k.c1, C.BODY)
    if k.chance(0.7):
        k.put(band(d - h, k.pick(0.0055, 0.004)), _second(k), C.BODY)
    if k.chance(0.25):  # what is below in a colour of its own
        k.put(step(y - h - 0.004 - C.V), shade(k.base, 1.6), C.BODY)
    _trims(k, 0.35)


def stripes_panel(k):  # three broad stripes with a thin edge, that leave a plain block for the sponsor
    p, half = k.pick(0.108, 0.120), k.pick(0.031, 0.036)
    x = np.abs((C.U + p / 2) % p - p / 2)
    low, high = k.pick((1.215, 1.33), (1.215, 1.33), (0.8, 1.30))
    where = C.BODY & (np.abs(C.U) < 1.5 * p) & ~((C.V > low) & (C.V < high) & C.FRONT)
    k.put(step(half - x), k.c1, where)
    if k.chance(0.5):
        k.put(band(x - half - 0.004, 0.002), _second(k), where)
    _stripe_sleeves(k, p / 2)
    k.flat_back()
    _trims(k, 0.3)


def hoops_grow(
    k,
):  # level lines, a little unsteady: thin on the chest, so thick at the hem that the colours change place
    g, s = k.pick(0.0165, 0.021, 0.028), int(k.r.integers(999))
    f = np.clip((1.45 - C.V) / 0.50, 0, 1)
    if k.chance(0.3):
        f = 1 - f
    v = C.V + 0.010 * noise(C.U * 0.5, C.V, 0.10, s, 1)
    k.put(band((v / g) % 1 - 0.5, 0.05 + 0.36 * f), k.c1, C.BODY)
    k.flat_back(0.6)
    _trims(k, 0.45)


def hoops_fade(k):  # hoops painted with a wide brush: full on one side, torn into bristles on the other
    p, side, s = k.pick(0.113, 0.090), k.pick(-1, 1), int(k.r.integers(999))
    u = C.U * side
    y = np.abs(C.V % p - p / 2) / (0.21 * p)
    torn = 1.7 * noise(C.U * 0.035, C.V, 0.0035, s, 1) + 0.8 * noise(C.U * 0.10, C.V, 0.013, s + 1, 1)
    k.put(step(1 - y - np.maximum((u + 0.10) / 0.27, 0) * (0.75 - torn), 0.06), k.c1, C.FRONT)
    _trims(k, 0.3)


def chest_waves(k):  # three wavy lines, one under the other, from side to side across the chest
    long, g, n = k.pick(0.058, 0.080), k.pick(0.025, 0.030), k.pick(3, 3, 2, 4)
    d = C.V - 1.352 - 0.0060 * np.sin(C.U * 2 * np.pi / long)
    if k.chance(0.25):
        d = d + 0.25
    two = _second(k) if k.chance(0.25) else k.c1
    k.tonal(s=0.4)
    for i in range(n):
        k.put(band(d + i * g, g * 0.25), two if i % 2 else k.c1, C.BODY)
    _trims(k, 0.15)


def belt(k):  # a band of lozenges woven one over the other across the chest, or an ornament between two lines
    if k.chance(0.6):
        p, y = k.pick(0.068, 0.085), C.V - 1.365
        z = tri(C.U / p)
        inside = step(0.040 + 0.027 * z - np.abs(y))
        weave = np.abs((np.abs(y) / 0.067 - z + 1) % 1 - 0.5)
        thread = 0.55 + 0.45 * band((C.U / 0.0042) % 1 - 0.5, 0.28)
        c = k.pick(k.c1, shade(k.base, -1.6), shade(k.base, 1.8))
        k.put(inside * thread * (0.55 + 0.9 * weave), c, C.FRONT)
    else:
        d, h = C.V - k.pick(1.365, 1.12), k.pick(0.030, 0.042)
        k.put(band(d, h), k.c1, C.BODY)
        folk = {"kente": 1, "nordic": 1, "aztec": 1, "greek": 1, "bogolan": 1, "tiles": 1, "zigzag": 1, "azulejo": 1}
        k.bold(_second(k), (np.abs(d) < h - 0.005) & C.BODY, names=folk)
        k.put(band(np.abs(d) - h - 0.006, 0.0016), k.c1, C.BODY)
    _trims(k, 0.15)


def funnel(k):  # a plain front between two lines that follow the waist and die out at both ends
    v = (C.V - 1.24) / 0.16
    d = 0.174 + 0.007 * v**2 - np.abs(C.U)
    if k.chance(0.5):
        k.tonal(C.FRONT & (d < 0), s=1.2)
    else:
        k.tonal(s=0.4)
    k.put(
        step(0.0034 * np.clip(1.1 - np.abs(v) ** 3, 0, 1) - np.abs(d)), k.pick(k.c1, k.c1, shade(k.base, 2.5)), C.FRONT
    )
    _trims(k, 0.08)


def side_shields(k):  # two shields on each side, under the arm: one in the accent, a larger one in the second colour
    low = [(-262, 1252), (-188, 1296), (-179, 1235), (-179, 1180), (-262, 1124)]
    high = [(-262, 1392), (-230, 1362), (-205, 1330), (-192, 1307), (-262, 1262)]
    k.tonal(s=0.4)
    down = k.pick(0, 0, 0.09)
    k.put(_cut([low, _flip(low)], down=down), k.c1, C.FRONT)
    k.put(_cut([high, _flip(high)], down=down), _second(k), C.FRONT)
    _trims(k, 0.15)


def side_track(k):  # one stripe down one side between two thin lines
    x, w = -C.U - k.pick(0.100, 0.115), k.pick(0.030, 0.022)  # not under the crest
    k.tonal(s=0.4)
    k.put(band(x, w), k.c1, C.FRONT)
    if k.chance(0.8):
        k.put(band(np.abs(x) - w - 0.0075, 0.003), k.pick(_second(k), k.acc), C.FRONT)
    _trims(k, 0.2)


def halves_bolt(k):  # two halves divided by a flash, with a thin echo beside it
    side, s = k.pick(-1, 1), 0.36
    y = C.FY - k.pick(1.315, 1.29)
    x = C.FX * side - s * y + 0.062 * np.clip(y / 0.022, -1, 1) - 0.03 + 0.024 * ((y / 0.105) % 1)
    k.put(step(-x), k.c1, C.BODY)
    k.put(band(x - 0.009, 0.0028) * (np.abs(y) > 0.012), k.c1, C.FRONT)
    k.img[C.SLEEVE & (C.FX * side < 0)] = k.c1
    k.flat_back(0.6)
    _trims(k, 0.5)


def spatter(k):  # three broad stripes that crumble into drops on their way down
    s, g = int(k.r.integers(999)), k.pick(0.105, 0.120)
    i = np.round(C.FX / g)
    d = np.abs(C.FX - i * g)
    f = np.clip((C.FY - np.where(i == 0, 1.20, 1.245)) / 0.23, -0.7, 1)
    drops = noise(C.FX, C.FY * 0.8, 0.0062, s, 2)
    m = step(drops + 1.15 * f - 0.36 - 9 * np.maximum(d - 0.027, 0), 0.06) * (np.abs(i) < 2)
    k.put(np.where(i == 0, m, 0), k.c1, C.FRONT)
    k.put(np.where(i != 0, m, 0), _second(k), C.FRONT)
    _trims(k, 0.3)


def cut_sash(k):  # a broad sash torn off before the sponsor, its other end by the hem
    side, s = k.pick(-1, 1), int(k.r.integers(999))
    d = C.FX * side - 0.72 * (C.FY - 1.30) - 0.055
    torn = 0.020 * noise(C.FX, C.FY * 0.25, 0.007, s, 2)
    band_ = band(d, 0.058)
    k.put(band_ * step(C.FY + torn - 1.345), k.c1, C.FRONT)
    k.put(band_ * step(1.125 + torn - C.FY), k.pick(k.c1, _second(k)), C.FRONT)
    k.flat_back()
    _trims(k, 0.2)


def discs(k):  # two great discs that come in from opposite corners
    side = k.pick(-1, 1)
    x = C.FX * side
    k.put(step(k.pick(0.195, 0.22) - np.hypot(x + 0.135, C.FY - 1.50)), k.c1, C.FRONT)
    k.put(step(0.185 - np.hypot(x - 0.12, C.FY - 0.945)), _second(k), C.FRONT)
    if k.chance(0.4):
        k.tonal(s=0.5)
    _trims(k, 0.2)


def hoops_brush(k):  # broad level strokes of paint, a paler coat showing at their edges and drops around
    p, s = k.pick(0.130, 0.155), int(k.r.integers(999))
    d = np.abs((C.FY - 1.40) % p - p / 2) / p
    hair = noise(C.FX * 0.05, C.FY, 0.005, s, 2)
    rough = noise(C.FX, C.FY, 0.008, s + 1, 3)
    k.put(step(0.31 + 0.13 * hair + 0.05 * rough - d, 0.02), k.base * 0.55 + k.c1 * 0.45, C.BODY)
    k.put(step(0.24 + 0.10 * hair + 0.14 * rough - d, 0.02), k.c1, C.BODY)
    k.flat_back(0.7)
    k.img[C.SLEEVE] = k.pick(k.base, k.c1)
    _trims(k, 0.5)


def pins_glow(k):  # upright bars that light up along a great V and die out above and below
    g, low = k.pick(0.0285, 0.035), k.pick(1.12, 1.16)
    d = C.FY - (low + 0.60 * np.minimum(C.FAX, 0.2))
    glow = np.clip(1.15 - np.abs(d) / k.pick(0.18, 0.14), 0, 1) ** 1.2
    k.put(band((C.FX / g) % 1 - 0.5, 0.27) * glow, k.c1, C.BODY)
    if k.chance(0.5):  # short bars again under the collar
        k.put(band((C.FX / g) % 1 - 0.5, 0.27) * np.clip((C.FY - 1.42 - 0.5 * C.FAX) / 0.05, 0, 1), k.c1, C.FRONT)
    k.flat_back()
    _trims(k, 0.2)


def speed_bars(k):  # level bars that come in from one side and end in slanting combs
    side = k.pick(-1, 1)
    x = C.FX * side
    for y, long in ((1.415, 0.02), (1.165, -0.065), (1.090, -0.085), (1.015, -0.105)):
        v = C.FY - y
        f = (x - long - 0.45 * v) / 0.09
        comb = np.maximum(step(f - 0.42, 0.05), band((v / 0.0072) % 1 - 0.5, 0.28) * step(f, 0.05))
        m = band(v, 0.023) * comb
        k.put(m, k.c1, C.FRONT)
        k.put(m * np.clip((f - 0.9) / 0.9, 0, 1), _second(k), C.FRONT)
    k.flat_back()
    _trims(k, 0.2)


def stripes_arrow(k):  # broad stripes cut to a point above and below the sponsor
    p, low, high = k.pick(0.128, 0.145), k.pick(1.17, 1.20), 1.355
    x = np.abs((C.U + p / 2) % p - p / 2)
    tip = 0.62 * (0.031 - x)
    gone = (C.V > low + tip) & (C.V < high - tip) & C.FRONT
    k.put(step(0.033 - x) * ~gone, k.c1, C.BODY)
    if k.chance(0.5):
        k.put(band(x, 0.0022) * ~gone, k.base, C.BODY)
    _stripe_sleeves(k, p / 2)
    k.flat_back()
    _trims(k, 0.35)


def _mirror(points):
    """the outline whose left half this is, from the top down"""
    return [*points, *((-x, y) for x, y in points[::-1])]


def keeper_shield(k):  # a plain shield down the front, a print all round it and on the sleeves
    low = k.pick(1019, 1019, 1075)
    m = _cut([_mirror([(-232, 1440), (-222, 1380), (-150, low + 60), (-112, low + 6), (-98, low)])])
    if k.chance(0.7):
        k.tonal(s=1.5, names={"nested_cells": 3, "angular": 1, "facets": 1, "labyrinth": 1, "bent_lines": 1})
    else:
        k.bold(shade(k.base, 3), names={"nested_cells": 1, "shard_panels": 1})
    k.put(m, k.base, C.FRONT)
    k.put(1.0, k.base, C.BODY & (C.FY > 1.44))
    k.cover, k.trim, k.cuff = 0.1, k.base, k.pick(k.base, k.c1)


def vase(k):  # the front a vase in the second colour: narrow at the neck, wide under the arms, narrow at the hem
    v = [1.60, 1.499, 1.455, 1.40, 1.330, 1.23, 1.121, 1.02, 0.933, 0.80]
    u = [0.10, 0.125, 0.175, 0.225, 0.242, 0.222, 0.169, 0.135, 0.110, 0.105]
    k.put(1.0, k.c1)
    d = np.interp(C.V, v[::-1], u[::-1]) - np.abs(C.U)
    k.put(step(d), k.base, C.FRONT)
    k.tonal(C.FRONT & (d > 0), s=0.8)
    if k.chance(0.5):
        k.put(band(d, 0.0022), _second(k), C.FRONT)
    k.trim, k.cuff, k.cover = k.pick(k.base, k.c1), k.c1, 0.45


def side_blades(k):  # a wedge that comes in at the waist from each side, a bright blade under it
    wedge = [(-262, 1410), (-133, 1172), (-262, 960)]
    blade = [(-178, 1096), (-133, 1172), (-262, 930), (-262, 1010)]
    k.tonal(s=0.4)
    under, over = k.pick((shade(k.base, 2.2), k.c1), (k.c1, _second(k)))
    k.put(_cut([wedge, _flip(wedge)]), under, C.FRONT)
    k.put(_cut([blade, _flip(blade)]), over, C.FRONT)
    _trims(k, 0.15)


def star_drift(k):  # a flight of stars, small at the shoulder and larger towards the opposite side of the hem
    side, stars = k.pick(-1, 1), []
    for i in range(9):
        for j in range(int(1.6 + i * 0.75)):
            x = -205 + j * 58 + k.r.uniform(-14, 14)
            y = 1375 - i * 52 + k.r.uniform(-14, 14)
            size, a = 15 + 1.7 * i + k.r.uniform(0, 7), k.r.uniform(0, 1.2)
            t = a + np.arange(10) * np.pi / 5
            q = size * np.where(np.arange(10) % 2, 0.38, 1.0)
            stars.append(list(zip(x + 1.15 * q * np.cos(t), y + q * np.sin(t), strict=True)))
    m = _cut(stars, side)
    k.put(m, k.pick(k.c1, shade(k.base, 2.2), shade(k.base, 2.2)), C.FRONT)
    _trims(k, 0.15)


def folk_band(k):  # a band over the chest between two woven ribbons, a print in the yoke above it
    dark, bright = k.c1 * 0.25, _second(k) if lum(_second(k)) > 90 else as_cloth(hexrgb("#f0f0f0"))
    k.tonal(C.SHIRT & (C.FY > 1.44), s=1.2, names={"greek": 1, "bogolan": 1, "kente": 1, "nordic": 1, "zigbands": 1})
    k.put(band(C.FY - 1.385, 0.052), k.c1, C.BODY)
    for y in (1.445, 1.325):
        k.put(band(C.FY - y, 0.013), dark, C.BODY)
        x = np.abs((C.FX / 0.030) % 1 - 0.5) * 0.030
        k.put(step(0.0085 - x - np.abs(C.FY - y)), bright, C.BODY)
        k.put(band(np.abs(C.FY - y) - 0.0115, 0.0012), bright, C.BODY)
    _trims(k, 0.25)


def smear(k):  # two smears of light blown in from one side, one colour over the other
    side, s = k.pick(-1, 1), int(k.r.integers(999))
    x = C.FX * side
    blow = 0.05 * noise(C.FX * 0.12, C.FY, 0.011, s, 2) + 0.05 * noise(C.FX, C.FY, 0.06, s + 1, 2)
    k.tonal(s=0.4)
    for y, high, reach, colour in ((1.375, 0.085, 0.02, k.c1), (1.21, 0.10, 0.05, _second(k))):
        away = np.maximum(np.abs(C.FY - y - 0.25 * (x - 0.2)) - high, 0)
        k.put(np.clip((x - reach + blow - 1.6 * away) / 0.13, 0, 1) ** 1.2, colour, C.FRONT)
    _trims(k, 0.2)


def peaks(k):  # the line of a mountain chain across the front, snow on one side of each top
    top = [(-262, 1318), (-223, 1322), (-185, 1300), (-140, 1290), (-92, 1306), (-52, 1346), (-25, 1357), (38, 1342)]
    top += [(72, 1312), (110, 1279), (163, 1300), (200, 1312), (225, 1332), (262, 1322)]
    snow = [6, 9, 8, 5, 9, 38, 5, 4, 4, 5, 9, 8, 7, 6]
    side, down = k.pick(-1, 1), k.pick(0, 0.20, 0.25)
    k.tonal(s=0.5)
    jag = k.r.uniform(0.7, 1.3, len(top))
    low = [(x - 5, y - h * j) for (x, y), h, j in zip(top, snow, jag, strict=True)]
    if k.chance(0.5):  # and the mountain itself, a shade away
        k.put(_cut([[*top, (262, 700), (-262, 700)]], side, down), shade(k.base, 1.4), C.FRONT)
    k.put(_cut([[*top, *low[::-1]]], side, down), k.c1, C.FRONT)
    _trims(k, 0.08)


def sash_scratched(k):  # a sash scraped along its way: loose scratches beside it, folds of shade behind
    side = k.pick(-1, 1)
    x, y = 0.86 * C.FX * side - 0.51 * (C.FY - 1.25), 0.51 * C.FX * side + 0.86 * (C.FY - 1.25)
    k.put(np.clip(np.sin(x / 0.013 + 2.5 * np.sin(y * 7)) - 0.35, 0, 1) * 0.8, shade(k.base, 1.2), C.FRONT)
    k.put(step(0.043 - np.abs(x)), k.c1, C.BODY)
    k.put(band(x - 0.018 + 0.02 * y, 0.0035 * np.clip(1.2 - np.abs(y) * 4, 0, 1)), shade(k.c1, 2), C.BODY)
    for at, middle, long in ((-0.062, 0.12, 0.10), (-0.085, -0.02, 0.14), (0.060, -0.12, 0.11), (0.082, 0.03, 0.08)):
        q = np.clip(1 - ((y - middle - k.r.uniform(-0.03, 0.03)) / long) ** 2, 0, 1)
        k.put(band(x - at, 0.0045 * q) * (q > 0), k.c1, C.FRONT)
    k.flat_back(0.4)
    _trims(k, 0.25)


def ribbon_cut(k):  # an embroidered ribbon down the middle, cut to a point above and below the sponsor
    x = np.abs(C.FX)
    m = (C.FY > 1.375 + 0.5 * x) | (C.FY < 1.075 - 0.5 * x)
    k.put(step(0.042 - x) * m, k.base, C.FRONT)
    k.put(step(0.030 - x) * m, k.c1, C.FRONT)
    k.put(band(x - 0.036, 0.0045) * (tri(C.FY / 0.0085) > 0.35) * m, _second(k), C.FRONT)
    y = (C.FY / 0.046) % 1 * 0.046 - 0.023
    d, a = np.hypot(C.FX, y), np.arctan2(C.FX, y)
    wheel = np.maximum(band(d - 0.0145, 0.0018), step(0.013 - d) * (np.cos(6 * a) > 0.45) * (d > 0.003))
    k.put(wheel * m, k.base, C.FRONT)
    _trims(k, 0.15)


def lozenge_column(k):  # lozenges one and two in turn down the middle, that leave the sponsor its place
    g = 0.0385
    j = np.floor((C.FY - 1.42) / g)
    x = C.FX - np.where(j % 2, 0.0185 * np.sign(C.FX), 0)
    y = C.FY - 1.42 - (j + 0.5) * g
    one = step(1 - np.abs(x) / 0.0135 - np.abs(y) / 0.0175, 0.08)
    row = 1.42 + (j + 0.5) * g
    k.tonal(s=0.4)
    k.put(one * ((row > 1.355) | (row < 1.10)) * (row < 1.44), k.c1, C.FRONT)
    _trims(k, 0.05)


def stripes_under(k):  # three stripes from under the sponsor to the hem, two wings of the same colour at the neck
    wing = [(-205, 1560), (-117, 1350), (-36, 1350), (-36, 1420), (-62, 1450), (-75, 1560)]
    k.put(_cut([wing, _flip(wing)]), k.c1, C.FRONT)
    x = np.abs((C.FX + 0.057) % 0.114 - 0.057)
    k.put(step(0.029 - x) * (C.FY < k.pick(1.154, 1.13)) * (np.abs(C.FX) < 0.16), k.c1, C.FRONT)
    _trims(k, 0.25)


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
        chevrons_all,
        diagonal_bars,
        wedges,
        deep_v,
        stripes_raster,
        stripes_hatched,
        stripes_shift,
        checks_low,
        serrated,
        medallion,
        body_map,
        horizon,
        angles,
        diagonal_lines,
        plume,
        lightning,
        mosaic,
        wide_band,
        stripes_panel,
        hoops_grow,
        hoops_fade,
        chest_waves,
        belt,
        funnel,
        side_shields,
        side_track,
        halves_bolt,
        spatter,
        cut_sash,
        discs,
        hoops_brush,
        pins_glow,
        speed_bars,
        stripes_arrow,
        keeper_shield,
        vase,
        side_blades,
        star_drift,
        folk_band,
        smear,
        peaks,
        sash_scratched,
        ribbon_cut,
        lozenge_column,
        stripes_under,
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
W |= {
    "chevrons_all": (0.6, 0.5, 0.8),
    "diagonal_bars": (0.6, 0, 0.5),
    "wedges": (0.5, 0.7, 0.8),
    "deep_v": (0.5, 0.6, 0.4),
    "stripes_raster": (1, 0, 0.5),
    "stripes_hatched": (1, 0.5, 0.6),
    "stripes_shift": (0.5, 0, 0.5),
    "checks_low": (0.4, 0.6, 0.7),
    "serrated": (0.5, 0.7, 0.6),
    "medallion": (0.6, 0.8, 0.9),
    "body_map": (2, 2.2, 1.5),
    "horizon": (0.4, 0.7, 0.6),
    "angles": (0.7, 0.8, 0.6),
    "diagonal_lines": (0.5, 1, 0.8),
    "plume": (0.4, 0.6, 0.8),
    "lightning": (0.5, 0.4, 0.8),
    "mosaic": (0.4, 0.7, 0.9),
    "wide_band": (1.2, 1, 0.7),
    "stripes_panel": (1.3, 0, 0.4),
    "hoops_grow": (0.6, 0.6, 0.8),
    "hoops_fade": (0.4, 0.5, 0.8),
    "chest_waves": (0.4, 0.7, 0.6),
    "belt": (0.6, 0.8, 0.7),
    "funnel": (1.8, 2, 1.4),
    "side_shields": (0.6, 0.9, 0.6),
    "side_track": (0.6, 1, 0.8),
    "halves_bolt": (0.5, 0.6, 0.5),
    "spatter": (0.4, 0.4, 0.6),
    "cut_sash": (0.4, 0.6, 0.6),
    "discs": (0.2, 0.5, 0.6),
    "hoops_brush": (0.7, 0.3, 0.5),
    "pins_glow": (0.5, 0.6, 0.5),
    "speed_bars": (0.2, 0.6, 0.6),
    "stripes_arrow": (0.8, 0, 0.3),
    "keeper_shield": (0.5, 0.7, 0.8),
    "vase": (0.5, 0.6, 0.6),
    "side_blades": (0.6, 0.8, 0.7),
    "star_drift": (0.2, 0.4, 0.5),
    "folk_band": (0.3, 0.4, 0.5),
    "smear": (0.2, 0.5, 0.8),
    "peaks": (0.2, 0.4, 0.5),
    "sash_scratched": (0.6, 0.6, 0.4),
    "ribbon_cut": (0.4, 0.5, 0.4),
    "lozenge_column": (0.4, 0.5, 0.4),
    "stripes_under": (0.7, 0, 0.3),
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
        "stripes_raster",
        "stripes_hatched",
        "stripes_shift",
        "stripes_panel",
        "stripes_arrow",
        "stripes_under",
    ),
    "hoops": ("hoops", "hoops_shrink", "hoops_soft", "hoops_brush"),
    "sash": ("sash", "sash_many", "sash_fade", "sash_scratched"),
    "halves": ("halves", "halves_bolt", "halves_fade", "quarters"),
    "pinstripes": ("pinstripes", "pinstripes_duo", "pins_v", "pins_fade"),
    "sleeves": ("raglan", "set_in", "sleeve_ends"),
    "band": ("chest_band",),
    "chevron": ("chest_v", "big_v", "v_yoke", "chevrons_low", "chevrons_all", "deep_v"),
    "vband": ("centre_band", "centre_art", "centre_glow"),
    "plain": ("tone_all", "tone_body", "tone_sides", "clean"),
}


# the shirt with the town's motif: tone on tone, or on a shirt of two strong colours, as often as on the others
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
    "stripes_print": 2,
    "sash_print": 0.6,
    "halves": 1.5,
    "halves_fade": 0.8,
    "quarters": 0.8,
    "slant": 0.9,
    "split_level": 1,
    "sash": 1,
    "body_map": 0.8,
    "wedges": 0.6,
    "deep_v": 0.5,
    "angles": 0.6,
    "funnel": 1.2,
    "side_shields": 0.6,
    "wide_band": 0.8,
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
    "chevrons_all",
    "diagonal_bars",
    "wedges",
    "deep_v",
    "stripes_shift",
    "serrated",
    "diagonal_lines",
    "lightning",
    "mosaic",
    "hoops_fade",
    "hoops_grow",
    "belt",
    "side_track",
    "halves_bolt",
    "spatter",
    "cut_sash",
    "hoops_brush",
    "speed_bars",
    "folk_band",
    "smear",
    "peaks",
    "sash_scratched",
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
    "body_map",
    "angles",
    "checks_low",
    "horizon",
    "funnel",
    "side_shields",
    "wide_band",
    "stripes_panel",
    "stripes_arrow",
    "keeper_shield",
    "vase",
    "side_blades",
    "stripes_under",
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
    "body_map": 1.5,
    "medallion": 1,
    "wedges": 0.8,
    "plume": 0.8,
    "checks_low": 0.7,
    "funnel": 1.5,
    "hoops_grow": 0.8,
    "side_shields": 0.8,
    "keeper_shield": 2,
    "vase": 1,
    "side_blades": 0.8,
    "smear": 0.7,
}


def draw(k: Shirt, name: str, n: int = 0) -> None:
    """the recipe `name` on the shirt, with its look n (variants.py)"""
    k.look, k.recipe = variants.of_recipe(name, n), name
    with C.reshaped(variants.cloth(k.look)):
        RECIPES[name](k)
    if k.sponsor_box and (k.look.turn or k.look.bow):  # less room in a band that leans or bends
        w, h, y = k.sponsor_box
        k.sponsor_box = (int(w * 0.75), int(h * 0.7), y)
