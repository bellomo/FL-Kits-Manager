"""Paints one fantasy kit on the game's kit texture (2048, the PES 2021 layout).

The plan (plan.py) gives colours and recipe; the recipe paints the cloth; here come what it leaves open (collar, cuffs,
shorts, socks, the maker's tape), the marks where real kits have them, in colours that read, and the cloth's grain.
Written: <out>/<team>/<slot>.png, kit.json (the collar for the game's config.txt, colours, recipe) and memory.json
(what the run remembered before each kit: `replay` paints it again, identical)."""

import json
from pathlib import Path

import numpy as np
from PIL import Image

from flkm.fantasy import cloth as C
from flkm.fantasy import crest as crests
from flkm.fantasy import fabric, marks
from flkm.fantasy.colour import BLACK, WHITE, as_cloth, cdist, hexrgb, hexs, lum, lums, shade
from flkm.fantasy.marks import Logos
from flkm.fantasy.plan import SHIRTS, number, plan
from flkm.fantasy.recipes import RECIPES, Shirt
from flkm.fantasy.run import Run, pick
from flkm.photokit import texture

CREST_Y, CREST_H, CREST_W = 1153, 95, 110  # as on the real kits: crest and maker on the same line
CHEST, LEG = np.s_[1100:1206, 1086:1206], np.s_[1650:1730, 90:160]  # the cloth under the crest, on shirt and shorts
SPONSOR_Y, SPONSOR_GAP = 1315, 45  # the sponsor's middle, and the least shirt between crest and sponsor
COLLARS = {"p": {"crew": 5, "v": 3.5, "polo": 1.5}, "g": {"crew": 6, "v": 2.5}}  # how often each shape is drawn
LINED = ("hoop_lines", "art_all", "art_body", "art_rise")  # recipes whose lines would cross the sponsor


def _differs(a, b, d=90) -> bool:
    return np.abs(a - b).sum() > d


def paint(run: Run, team: dict, slot: str, out, logos: Logos) -> dict:
    """paints and saves the kit; what kit.json says of it"""
    folder = Path(out) / str(team["id"])
    memory = run.memory(team["id"])
    p = plan(run, team, slot)
    r = run.rng(team, number(slot), 4)
    k = Shirt(run, team, slot, r, p["base"], p["c1"], p["acc"], p["opts"])
    RECIPES[p["recipe"]](k)
    if k.print_name:
        for kind in ("pr", "bo"):
            run.count(kind, k.print_name)
    model, shape, line = _collar_and_cuffs(k, slot, p, r)
    style = team.get("maker", {}).get("style")
    if style:
        under = k.img[C.SHIRT & C.SHOULDER].mean(0)
        fabric.taping(style, k.img, max((k.c1, k.acc, k.base), key=lambda c: cdist(c, under)))
    _shorts(k, p, r)
    _socks(k, p, r)
    _collar_strip(k, model, line)
    grain = pick(r, fabric.LAYOUTS)
    placed = _marks(k, team, p, logos)
    canvas = Image.fromarray(fabric.apply(k.img, grain).clip(0, 255).round().astype(np.uint8)).convert("RGBA")
    with Image.open(team["crest"]) as im:
        crest = im.convert("RGBA")
    crest = crest.crop(crest.getchannel("A").getbbox())
    ink = next((o["color"] for (_, _, y), o in placed if y == CREST_Y and "color" in o), None)  # the maker's
    chest, legs, look = crests.dress(crest, slot, run.rng(team, number(slot), 5), k.img[CHEST], k.img[LEG], ink)
    texture.paste_logo(canvas, chest, 1146, CREST_Y, **marks.fit(chest, CREST_W, CREST_H))
    texture.paste_logo(canvas, legs, 125, 1690, h=64, rotate=-90)
    for args, options in placed:
        texture.paste_logo(canvas, *args, **options)
    folder.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(folder / f"{slot}.png")
    info = {
        "collar": int(model),
        "shape": shape,
        "element": p["recipe"],
        "texture": k.print_name,
        "theme": p["from"],
        "fabric": grain,
        "crest": look,
        "base": hexs(k.base),
        "c1": hexs(k.c1),
    }
    _add(folder / "kit.json", slot, info, indent=1)
    _add(folder / "memory.json", slot, memory)
    return info


def _add(file: Path, slot: str, value: dict, indent=None) -> None:
    known = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    file.write_text(json.dumps(known | {slot: value}, indent=indent), encoding="utf-8")


def replay(team: dict, slot: str, made, out, logos: Logos) -> dict:
    """the kit made in `made` before, painted again into `out` from its memory: the same picture"""
    memory = json.loads((Path(made) / str(team["id"]) / "memory.json").read_text(encoding="utf-8"))
    return paint(Run.recall(memory[slot], team["id"]), team, slot, out, logos)


def drawn(run: Run, team: dict, out) -> None:
    """the plans of the team's three shirts as they were painted (a goalkeeper's kit must differ from them): colours
    and recipe from kit.json, shorts and socks from the pictures"""
    folder = Path(out) / str(team["id"])
    info = json.loads((folder / "kit.json").read_text(encoding="utf-8"))
    for s in SHIRTS:
        with Image.open(folder / f"{s}.png") as im:
            legs = leg_colours(np.asarray(im.convert("RGB"), np.float32))
        run.plans[team["id"], s] = {
            "base": hexrgb(info[s]["base"]),
            "c1": hexrgb(info[s]["c1"]),
            "recipe": info[s]["element"],
            **legs,
        }


def leg_colours(a: np.ndarray) -> dict:
    """the main colour of a texture's shorts and socks"""
    return {z: np.median(a[C.ZONE[z]][::97], axis=0) for z in ("shorts", "socks")}


# ---------------------------------------------------------------- what the recipe left open


def _collar_and_cuffs(k, slot, p, r):
    """(collar model, its shape, the thin line's colour)"""
    base, c1, acc, img, zone = k.base, k.c1, k.acc, k.img, C.ZONE
    if k.trim is None:
        k.trim, cuff = [(c1, c1), (c1, base), (base, base), (acc, acc)][r.choice(4, p=[0.45, 0.15, 0.25, 0.15])]
        k.cuff = cuff if k.cuff is None else k.cuff
    k.cuff = k.trim if k.cuff is None else k.cuff
    if k.pipe is not None:
        img[C.BODY & (np.abs(C.RAG_D) < 0.0028) & (C.AX > 0.06)] = k.pipe
    shape = p["opts"].get("collar") or pick(r, k.collars or COLLARS[slot[0]])
    if isinstance(shape, int):  # a model of the game
        model, shape = shape, next((n for n, v in C.COLLAR_MODELS.items() if shape in v), "crew")
    else:
        models = C.COLLAR_MODELS[shape]
        model = models[r.integers(len(models))]
    line = acc if _differs(acc, k.trim) else base if _differs(base, k.trim) else c1
    if shape == "v":
        d = C.Y - (1.452 + 1.25 * C.AX)
        img[C.FRONT & (d > 0) & (C.Z > 0)] = k.trim
        if k.chance(0.5):
            img[C.FRONT & (np.abs(d + 0.005) < 0.002) & (C.Z > 0)] = line
    img[zone["collar"]] = k.trim
    img[zone["cuff"]] = k.cuff
    rel = texture._cuff_offset(C.XS)
    if k.chance(0.45):
        img[zone["cuff"] & (rel >= 9) & (rel < 13)] = line if _differs(line, k.cuff) else base
    return model, shape, line


def _collar_strip(k, model, line):
    """the texels of the collar itself, at the foot of the texture"""
    strip = C.COLLARS[model]
    k.img[strip] = k.trim
    top = C.YS[strip].min()
    if k.chance(0.6):
        k.img[strip & (C.YS >= top + 10) & (C.YS < top + 16)] = line


def _shorts(k, p, r):
    """plain, or a stripe down the side"""
    colour, zone, x = p["shorts"], C.ZONE["shorts"], C.XS
    other = next((c for c in (k.c1, k.base, k.acc) if _differs(colour, c)), shade(colour, 2))
    k.img[zone] = colour
    how = r.integers(4)
    if how == 0:
        k.img[zone & ((x < 26) | (x >= 2022))] = other
    elif how == 1:
        k.img[zone & (((x >= 12) & (x < 20)) | ((x >= 2028) & (x < 2036)))] = other


def _socks(k, p, r):
    """plain, a turnover, lines, or hoops"""
    colour, zone, y = p["socks"], C.ZONE["socks"], C.YS - 590
    other = next((c for c in (k.c1, k.base, k.acc) if _differs(colour, c)), shade(colour, 2))
    k.img[zone] = colour
    how = pick(r, {"plain": 3, "turnover": 3, "lines": 2, "three": 2, "hoops": 1.5 if k.cover >= 0.45 else 0.3})
    where = {
        "plain": y < 0,
        "turnover": y < 122,
        "lines": (y > 150) & (y < 160) | (y > 172) & (y < 176),
        "three": (y > 62) & (y < 114) & (((y - 62) % 20) < 12),
        "hoops": (y // 64) % 2 == 1,
    }[how]
    k.img[zone & where] = other


# ---------------------------------------------------------------- the marks


def _marks(k, team, p, logos) -> list:
    """[(arguments, options) of texture.paste_logo] for sponsors and maker; the cloth under them is cleared where no
    colour would read on it. The sponsor first: its field may change the cloth."""
    place, out = _Placer(k, team, p, logos), []
    names = team.get("brand_info", {})
    sponsor, back = (
        marks.variant(dict(team[n], name=names.get(n, {}).get("name", "")), logos, k.img[where])
        if team.get(n)
        else None
        for n, where in (("sponsor", np.s_[1230:1400, 850:1200]), ("back_sponsor", np.s_[170:260, 850:1200]))
    )
    if sponsor:
        if k.cover >= 0.05 and _too_thin(sponsor, logos):
            sponsor = {"text": sponsor["name"], "name": sponsor["name"]}
        out.append(place(sponsor, 1024, *_sponsor_box(k, sponsor, logos), size=240, panel=True))
    if back:  # upside down, under the number
        w, h = marks.room(marks.mark(back, logos, stack=True), 26000, 340, 120)
        out.append(place(back, 1024, 215, w, h, rotate=180, panel=True))
    maker = team.get("maker")
    if maker:
        logo = marks.mark(maker, logos)
        out.append(place(maker, 902, CREST_Y, *marks.room(logo, 5200, 124, 66)))
        out.append(place(maker, 1950, 1645, 34, 60, rotate=90))  # on the shorts, under the number
        for x in (265, 1783):
            out.append(place(maker, x, 935, *marks.room(logo, 3600, 80, 56)))
    return out


def _too_thin(sponsor, logos) -> bool:
    """a white wordmark lines would eat: its name in bold letters instead"""
    plain = sponsor.get("logo") and sponsor.get("mode", "mono") == "mono" and not sponsor.get("box") and sponsor["name"]
    return bool(plain) and marks.thin(marks.mark(sponsor, logos, stack=True))


def _sponsor_box(k, sponsor, logos) -> tuple:
    """(y of its middle, width, height)"""
    if k.sponsor_box:
        w, h, y = k.sponsor_box
    elif sponsor.get("box"):  # a team's real sponsor: its own size and place
        w, h, y = sponsor["box"]
    else:
        logo = marks.mark(sponsor, logos, stack=True)
        w, h = marks.front_room(logo)
        tall = min(h, w * logo.height / logo.width)
        y = sponsor.get("y", max(SPONSOR_Y, round(CREST_Y + CREST_H / 2 + SPONSOR_GAP + tall / 2)))
    return y, w, h


class _Placer:
    """finds the colour of each mark on the cloth where it goes"""

    def __init__(self, k, team, p, logos):
        self.k, self.recipe, self.logos = k, p["recipe"], logos
        club = [as_cloth(hexrgb(c)) for c in team["colours"].values()]
        self.worn = [WHITE, k.c1, k.acc, BLACK, k.base]
        self.prefer = [k.c1, k.acc, WHITE, BLACK, k.base, *club]
        self.sponsor = None  # its colour, once it is placed
        self.busy = self.recipe in ("checks", "art_all", "art_body") and _differs(k.base, k.c1, 200)

    def __call__(self, d, cx, cy, w, h, rotate=0, size=200, panel=False):
        logo = marks.mark(d, self.logos, size, stack=panel)
        turned = rotate in (90, -90)
        fit = marks.fit(logo, w, h, turned=turned)
        lw, lh = (logo.height, logo.width) if turned else logo.size
        ww, hh = (fit["w"], fit["w"] * lh / lw) if "w" in fit else (fit["h"] * lw / lh, fit["h"])
        options = {**fit, "rotate": rotate}
        if d.get("mode", "mono") != "color":
            ys, xs = (slice(int(c - s / 2), int(c + s / 2) + 1) for c, s in ((cy, hh), (cx, ww)))
            options["color"], outline = self._ink(ys, xs, panel, cy)
            if outline:
                options["outline"] = {"color": outline, "width": 3 if ww > 200 else 2}
            if panel and not rotate:
                self.sponsor = options["color"]
        return (logo, cx, cy), options

    def _ink(self, ys, xs, panel, cy):
        """(colour, outline or None) in that box; a plain field for a sponsor where nothing reads"""
        k, img = self.k, self.k.img
        here = img[ys, xs]
        colour, outline = marks.ink(here, self.prefer, share=0.93)
        framed = bool(outline)
        busy = self.busy and panel
        if not busy and outline:
            # thin lines crossing it do not matter; else the colour that stands out most, if enough
            low = [float(np.percentile(np.abs(lums(here) - lum(c)), 22 if k.cover < 0.1 else 6)) for c in self.prefer]
            if max(low) >= (100 if panel and k.cover >= 0.4 else 62):
                colour, outline, framed = hexs(self.prefer[int(np.argmax(low))]), None, False
        framed |= busy
        if panel and self._needs_field(here, framed):
            around = self._around(ys, xs, 26)
            img[around] = self._field(around)
            colour, outline = marks.ink(img[ys, xs], self.prefer)
        two = np.ptp(np.percentile(lums(here), (8, 92))) > 100  # light and dark both under it
        if (outline or two) and not panel and cy == CREST_Y:  # the maker there: the cloth stays as it is
            colour, outline = marks.clearest(here, self.worn, self.sponsor), None
            if colour is None:  # it reads on the shirt's main colour there, and wears a thin edge of it
                cloth = self._field(self._around(ys, xs, 22))
                colour, outline = marks.ink(cloth, self.prefer)[0], hexs(cloth)
        return colour, outline

    def _needs_field(self, here, framed) -> bool:
        light = lums(here)
        if self.recipe in ("halves_print", "side_art") and np.percentile(light, 90) - np.percentile(light, 10) > 100:
            return True
        lined = self.k.cover >= 0.4 or self.recipe in LINED
        return framed and lined and np.ptp(here.reshape(-1, 3), axis=0).sum() > 150

    def _around(self, ys, xs, q):
        return slice(ys.start - q, ys.stop + q), slice(xs.start - q, xs.stop + q)

    def _field(self, around):
        """of the shirt's two colours, the one that is most there"""
        inside = self.k.img[around].reshape(-1, 3)
        return min((self.k.base, self.k.c1), key=lambda c: np.abs(inside - c).sum(1).mean())
