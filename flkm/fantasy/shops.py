"""The logos of the small shops of a town, which are as invented as the shops: a drawing of the trade beside, above or
over the name, or in a badge. The same shop has always the same one.

data/brands.json, "shop_trades": trade -> the words of the shops' names (town_shops) that say it."""

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from flkm.fantasy import logofiles
from flkm.fantasy.run import pick
from flkm.fantasy.tables import table
from flkm.fantasy.web import slug
from flkm.photokit.texture import render_text

PREFIX = "shop_"  # of its file
SIDE = 800  # of a drawing, in pixels; its measures are in hundredths
LETTERS = 260
FONTS = (
    "georgiab.ttf segoeuib.ttf impact.ttf bahnschrift.ttf arialbd.ttf trebucbd.ttf constanb.ttf verdanab.ttf".split()
)
LAYOUTS = {"beside": 4, "above": 4, "badge": 2, "bar": 2}
LONGEST = 4  # in heights: a longer logo is too low to read on a shirt
INKS = ((20, 60, 130), (150, 25, 35), (15, 95, 60), (30, 30, 34), (120, 60, 20), (90, 35, 110))


def trade(shop: str) -> str:
    """what a shop sells, by the words of its name"""
    words = shop.split()
    return next((t for t, says in table("brands")["shop_trades"].items() if set(says.split()) & set(words)), "market")


def add(folder: Path, shop: str) -> str:
    """the logo of that shop, drawn into the folder of the logos the first time; its name there"""
    name = PREFIX + slug(shop)
    if not (folder / "mono" / f"{name}.png").is_file():
        logofiles.prepare(draw(shop), folder, name)
    return name


def draw(shop: str) -> Image.Image:
    """the logo, in one ink on nothing"""
    r = np.random.default_rng(list(shop.encode()))
    font, layout = str(r.choice(FONTS)), pick(r, LAYOUTS)
    sign = _icon(trade(shop))
    kind, town = _parts(shop)
    shape = _shape(layout, sign, kind, town, font)
    if shape.width > LONGEST * shape.height:
        shape = _shape("above", sign, kind, town, font)
    out = Image.new("RGBA", shape.size, INKS[r.integers(len(INKS))] + (0,))
    out.putalpha(shape)
    return out


def _shape(layout: str, sign: Image.Image, kind: str, town: str, font: str) -> Image.Image:
    if layout == "badge":
        return _badge(sign, town, font)
    if layout == "beside":
        return _row(_high(sign, 330), _column(_words(kind, font, 0.55), _town(town, font), left=True))
    if layout == "above":
        return _column(_high(sign, 330), _words(kind, font, 0.55), _town(town, font))
    return _column(_row(_high(sign, 200), _words(kind, font, 0.8)), _bar(_town(town, font)))


def _parts(shop: str) -> tuple[str, str]:
    """(the trade's words, the town's), wherever they are in the name"""
    known = {w for says in table("brands")["shop_trades"].values() for w in says.split()}
    words = shop.split()
    return " ".join(w for w in words if w in known), " ".join(w for w in words if w not in known)


# ---------------------------------------------------------------- putting together; all are masks, 255 = ink


def _words(text: str, font: str, size=1.0) -> Image.Image:
    im = render_text(text.upper(), font, round(LETTERS * size)).getchannel("A")
    return im.crop(im.getbbox())


def _town(name: str, font: str) -> Image.Image:
    """the town, a long one of more words on two lines"""
    words = name.split()
    if len(name) < 11 or len(words) < 2:
        return _words(name, font)
    cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    return _column(*(_words(" ".join(w), font) for w in (words[:cut], words[cut:])))


def _high(im: Image.Image, h: int) -> Image.Image:
    im = im.crop(im.getbbox())
    return im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)


def _row(*parts, gap=45) -> Image.Image:
    out = Image.new("L", (sum(p.width for p in parts) + gap * (len(parts) - 1), max(p.height for p in parts)))
    x = 0
    for p in parts:
        out.paste(p, (x, (out.height - p.height) // 2))
        x += p.width + gap
    return out


def _column(*parts, gap=38, left=False) -> Image.Image:
    out = Image.new("L", (max(p.width for p in parts), sum(p.height for p in parts) + gap * (len(parts) - 1)))
    y = 0
    for p in parts:
        out.paste(p, (0 if left else (out.width - p.width) // 2, y))
        y += p.height + gap
    return out


def _bar(words: Image.Image) -> Image.Image:
    """the words cut out of a bar"""
    out = Image.new("L", (words.width + 120, words.height + 90))
    ImageDraw.Draw(out).rounded_rectangle((0, 0, out.width - 1, out.height - 1), 40, 255)
    out.paste(0, (60, 45), words)
    return out


def _badge(sign: Image.Image, town: str, font: str) -> Image.Image:
    """a ring with the drawing in it, and the town on a band across its foot"""
    d = 900
    out = Image.new("L", (d, d))
    pen = ImageDraw.Draw(out)
    pen.ellipse((0, 0, d - 1, d - 1), 255)
    pen.ellipse((36, 36, d - 37, d - 37), 0)
    sign = sign.crop(sign.getbbox())
    sign.thumbnail((500, 400), Image.LANCZOS)
    out.paste(sign, ((d - sign.width) // 2, 320 - sign.height // 2), sign)
    words = _words(town, font, 0.7)
    band = _bar(words)
    wide = Image.new("L", (max(d, band.width), d))
    wide.paste(out, ((wide.width - d) // 2, 0))
    at = (wide.width - band.width) // 2, 580
    ImageDraw.Draw(wide).rectangle((at[0], at[1] - 26, at[0] + band.width, at[1] + band.height + 26), 0)
    wide.paste(band, at)
    return wide


# ---------------------------------------------------------------- the drawings


class Pen:
    """draws in hundredths of the side, ink or (ink=False) nothing"""

    def __init__(self):
        self.im = Image.new("L", (SIDE, SIDE))
        self.d = ImageDraw.Draw(self.im)

    def _at(self, points):
        return [tuple(v * SIDE / 100 for v in p) for p in points]

    def shape(self, *points, ink=True):
        self.d.polygon(self._at(points), 255 if ink else 0)

    def box(self, x0, y0, x1, y1, round_=0, ink=True):
        self.d.rounded_rectangle(self._at([(x0, y0), (x1, y1)]), round_ * SIDE / 100, 255 if ink else 0)

    def oval(self, x0, y0, x1, y1, ink=True):
        self.d.ellipse(self._at([(x0, y0), (x1, y1)]), 255 if ink else 0)

    def arc(self, x, y, radius, start, end, width):
        box = self._at([(x - radius, y - radius), (x + radius, y + radius)])
        self.d.arc(box, start, end, 255, round(width * SIDE / 100))

    def line(self, *points, width, ink=True):
        self.d.line(self._at(points), 255 if ink else 0, round(width * SIDE / 100), "curve")
        for x, y in points:  # round ends
            self.oval(x - width / 2, y - width / 2, x + width / 2, y + width / 2, ink)


def _bakery(p):  # a loaf with its cuts
    p.box(5, 32, 95, 76, 22)
    for x in (28, 48, 68):
        p.line((x + 5, 40), (x - 5, 60), width=6, ink=False)


def _hotel(p):  # a bed under a moon
    p.line((8, 40), (8, 88), width=8)
    p.line((92, 66), (92, 88), width=8)
    p.box(8, 62, 92, 77)
    p.oval(15, 43, 33, 59)
    p.box(37, 45, 92, 60, 6)
    p.oval(55, 6, 83, 34)
    p.oval(47, 2, 73, 28, ink=False)


def _tools(p):  # a hammer and a spanner, crossed
    p.line((26, 26), (82, 88), width=10)
    p.shape((8, 32), (32, 6), (46, 18), (22, 44))
    p.line((76, 24), (20, 86), width=15, ink=False)
    p.line((74, 26), (20, 86), width=9)
    p.oval(62, 6, 94, 38)
    p.shape((78, 22), (86, 0), (100, 14), ink=False)


def _pharmacy(p):  # the cross of the chemists' signs, in its outline: a plain red one is not theirs
    for edge, ink in ((0, True), (6, False), (12, True)):
        p.box(32 + edge, 4 + edge, 68 - edge, 96 - edge, 4, ink)
        p.box(4 + edge, 32 + edge, 96 - edge, 68 - edge, 4, ink)


def _radio(p):  # a mast and its waves
    p.oval(42, 28, 58, 44)
    p.shape((47, 44), (53, 44), (70, 95), (60, 95), (50, 62), (40, 95), (30, 95))
    for radius in (20, 34):
        p.arc(50, 36, radius, -45, 45, 6)
        p.arc(50, 36, radius, 135, 225, 6)


def _food(p):  # fork and knife
    p.line((30, 40), (30, 92), width=9)
    for x in (18, 30, 42):
        p.line((x, 8), (x, 32), width=5)
    p.box(15.5, 30, 44.5, 46, 7)
    p.line((70, 50), (70, 92), width=9)
    p.shape((66, 6), (74, 6), (84, 24), (84, 56), (66, 56))


def _truck(p):
    p.box(2, 24, 60, 70, 3)
    p.shape((64, 36), (82, 36), (97, 54), (97, 70), (64, 70))
    p.shape((70, 41), (80, 41), (89, 53), (70, 53), ink=False)
    for x in (22, 78):
        p.oval(x - 14, 58, x + 14, 86, ink=False)
        p.oval(x - 10, 62, x + 10, 82)


def _clinic(p):  # a heart with its beat
    p.oval(6, 12, 54, 58)
    p.oval(46, 12, 94, 58)
    p.shape((10, 46), (90, 46), (50, 92))
    p.shape((30, 30), (70, 30), (80, 50), (50, 60), (20, 50))
    p.line((10, 48), (34, 48), (43, 30), (55, 66), (63, 48), (90, 48), width=5, ink=False)


def _market(p):  # a trolley
    p.line((4, 14), (18, 14), (32, 66), (84, 66), width=7)
    p.shape((22, 24), (94, 24), (84, 56), (31, 56))
    for x in (45, 60, 75):
        p.line((x, 28), (x, 52), width=3, ink=False)
    for x in (40, 76):
        p.oval(x - 8, 76, x + 8, 92)


def _cafe(p):  # a cup that smokes
    p.box(12, 42, 70, 86, 16)
    p.box(12, 42, 70, 60)
    p.arc(70, 58, 17, -90, 90, 7)
    p.box(4, 90, 80, 96, 3)
    for x in (28, 42, 56):
        p.line((x, 32), (x + 4, 25), (x - 3, 17), (x + 1, 9), width=4)


def _car(p):
    p.shape((22, 46), (34, 24), (68, 24), (82, 46))
    p.box(3, 44, 97, 70, 9)
    p.shape((32, 44), (39, 30), (49, 30), (49, 44), ink=False)
    p.shape((54, 44), (54, 30), (65, 30), (73, 44), ink=False)
    for x in (24, 76):
        p.oval(x - 14, 56, x + 14, 84, ink=False)
        p.oval(x - 10, 60, x + 10, 80)


def _taxi(p):  # the car with its light and its chequers
    _car(p)
    p.box(40, 13, 62, 21, 2)
    for i in range(6):
        x = 28 + 7 * i
        p.box(x, 50 + 5 * (i % 2), x + 7, 55 + 5 * (i % 2), ink=False)


def _dairy(p):  # a milk churn
    p.box(32, 4, 68, 14, 3)
    p.box(37, 14, 63, 28)
    p.shape((37, 26), (63, 26), (78, 44), (22, 44))
    p.box(22, 42, 78, 95, 6)
    p.box(22, 52, 78, 56, ink=False)
    p.oval(42, 70, 58, 86, ink=False)
    p.shape((50, 60), (57, 74), (43, 74), ink=False)


def _wood(p):  # a saw's blade
    teeth, points = 14, []
    for i in range(teeth):
        for radius, turn in ((47, 0.0), (36, 0.25)):
            a = 2 * math.pi * (i + turn) / teeth
            points.append((50 + radius * math.cos(a), 50 + radius * math.sin(a)))
    p.shape(*points)
    p.oval(38, 38, 62, 62, ink=False)
    p.oval(45, 45, 55, 55)


def _beer(p):  # a mug and its froth
    p.box(18, 34, 66, 94, 5)
    p.arc(66, 62, 19, -90, 90, 8)
    for x, y, radius in ((24, 28, 12), (41, 20, 15), (59, 28, 12)):
        p.oval(x - radius, y - radius, x + radius, y + radius)
    for x in (30, 42, 54):
        p.line((x, 50), (x, 82), width=5, ink=False)


def _farm(p):  # an ear of wheat
    p.line((50, 40), (50, 97), width=5)
    p.shape((50, 2), (60, 16), (50, 30), (40, 16))
    for y in (30, 48, 66):
        for s in (-1, 1):
            p.shape((50 + 3 * s, y + 14), (50 + 8 * s, y - 2), (50 + 30 * s, y - 10), (50 + 24 * s, y + 8))


ICONS = {
    "bakery": _bakery,
    "hotel": _hotel,
    "tools": _tools,
    "pharmacy": _pharmacy,
    "radio": _radio,
    "food": _food,
    "truck": _truck,
    "clinic": _clinic,
    "market": _market,
    "cafe": _cafe,
    "car": _car,
    "taxi": _taxi,
    "dairy": _dairy,
    "wood": _wood,
    "beer": _beer,
    "farm": _farm,
}


def _icon(what: str) -> Image.Image:
    pen = Pen()
    ICONS[what](pen)
    return pen.im
