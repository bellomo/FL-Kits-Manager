"""Paints one fantasy kit on the game's kit texture (2048, the PES 2021 layout).

The plan (plan.py) gives colours and recipe; the recipe paints the cloth; here come what it leaves open (collar, cuffs,
shorts, socks, the maker's tape), the marks where real kits have them, in colours that read, and the cloth's grain.
Written: <out>/<team>/<slot>.png, kit.json (the collar for the game's config.txt, colours, recipe) and memory.json
(what the run remembered before each kit: `replay` paints it again, identical)."""

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.fantasy import cloth as C
from flkm.fantasy import crest as crests
from flkm.fantasy import fabric, marks, signs, variants
from flkm.fantasy.brands import clean_name
from flkm.fantasy.colour import BLACK, WHITE, as_cloth, cdist, hexrgb, hexs, lum, lums, shade
from flkm.fantasy.marks import Logos
from flkm.fantasy.plan import SHIRTS, number, plan
from flkm.fantasy.readable import standout
from flkm.fantasy.recipes import Shirt, draw
from flkm.fantasy.run import Run, pick
from flkm.photokit import texture

CREST_Y, CREST_H, CREST_W = 1153, 95, 110  # as on the real kits: crest and maker on the same line
CHEST, LEG = np.s_[1100:1206, 1086:1206], np.s_[1650:1730, 90:160]  # the cloth under the crest, on shirt and shorts
SPONSOR_Y, SPONSOR_GAP = 1315, 45  # the sponsor's middle, and the least shirt between crest and sponsor
COLLARS = {"p": {"crew": 5, "v": 3.5, "polo": 1.5}, "g": {"crew": 6, "v": 2.5}}  # how often each shape is drawn
HIDES = 110  # a mark on cloth this near its colour is lost
PALE = 0.55  # of a logo in its own colours: more wears a line
LOST = {"mono": 0.12, "color": 0.8}  # the most of a mark that may be: more is hard to read
SHUT = 60  # a colour of a logo that stands out less than this from the cloth is not seen
LINED = ("hoop_lines", "art_all", "art_body", "art_rise")  # recipes whose lines would cross the sponsor


def _differs(a, b, d=90) -> bool:
    return np.abs(a - b).sum() > d


def paint(run: Run, team: dict, slot: str, out, logos: Logos) -> dict:
    """paints and saves the kit; what kit.json says of it"""
    folder = Path(out) / str(team["id"])
    memory = run.memory(team["id"])
    picture, info = compose(run, team, slot, logos)
    folder.mkdir(parents=True, exist_ok=True)
    picture.save(folder / f"{slot}.png")
    _add(folder / "kit.json", slot, info, indent=1)
    _add(folder / "memory.json", slot, memory)
    return info


def _once(choices: dict | None, key: str, make):
    """what `make` gives, or what it gave the first time if `choices` keeps it"""
    if choices is None:
        return make()
    if key not in choices:
        choices[key] = make()
    return choices[key]


def compose(run: Run, team: dict, slot: str, logos: Logos, choices: dict | None = None) -> tuple[Image.Image, dict]:
    """(the picture, what kit.json says of it). choices: a dict that gets what was chosen by looking at the cloth (the
    colours of the marks and the tape, the plain fields, the crest); given again, the same is done on another cloth.
    Its "hidden" says, mark by mark, how much of the cloth there is too near its colour"""
    p = plan(run, team, slot)
    r = run.rng(team, number(slot), 4)
    k = Shirt(run, team, slot, r, p["base"], p["c1"], p["acc"], p["opts"])
    k.dice = run.rng(team, number(slot), 7)
    ten = p["opts"].get("variant")
    ten = variants.choose(run, k.dice, "rv", p["recipe"]) if ten is None else ten
    draw(k, p["recipe"], ten)
    if k.print_name:
        for kind in ("pr", "bo"):
            run.count(kind, k.print_name)
    model, shape, line = _collar_and_cuffs(k, slot, p, r)
    maker = team.get("maker") or {}
    wears = signs.worn(run.rng(team, number(slot), 6), maker, slot, logos)
    style = maker.get("style")  # a team prepared before the makers' signs: its kits stay as they are
    if style or wears["shirt"]:
        under = k.img[C.SHIRT & C.SHOULDER].mean(0)
        far = (k.c1, k.acc, k.base)
        colour = _once(
            choices,
            "tape",
            lambda: max(far, key=lambda c: cdist(c, under)) if style else signs.readable(k.img, wears["shirt"], far),
        )
        ground = max((k.base, k.c1, k.acc), key=lambda c: cdist(c, colour))
        if style:
            fabric.taping(style, k.img, colour, maker.get("ridge"))
        last = signs.SLEEVE_END if team.get("sleeve_sponsor") else signs.LAST
        for where, sign in wears["shirt"]:
            mark = marks.mark({"logo": wears["small"]}, logos) if wears["small"] else None
            signs.on_shirt(k.img, where, sign, colour, ground, mark, last)
    if wears["logo"] != maker.get("logo"):
        team = team | {"maker": maker | {"logo": wears["logo"]}}
    _shorts(k, p, r, wears["shorts"])
    _socks(k, p, r, wears["socks"], anybody="brand" not in maker)
    _collar_strip(k, model, line)
    grain = pick(r, fabric.LAYOUTS)
    lost: dict = {}
    placed = _marks(k, team, p, logos, choices, lost)
    canvas = Image.fromarray(fabric.apply(k.img, grain).clip(0, 255).round().astype(np.uint8)).convert("RGBA")
    with Image.open(team["crest"]) as im:
        crest = im.convert("RGBA")
    crest = crest.crop(crest.getchannel("A").getbbox())
    ink = next((o["color"] for (_, _, y), o in placed if y == CREST_Y and "color" in o), None)  # the maker's
    dice = run.rng(team, number(slot), 5)
    chest, legs, look = _once(choices, "crest", lambda: crests.dress(crest, slot, dice, k.img[CHEST], k.img[LEG], ink))
    texture.paste_logo(canvas, chest, 1146, CREST_Y, **marks.fit(chest, CREST_W, CREST_H))
    texture.paste_logo(canvas, legs, 125, 1690, h=64, rotate=-90)
    for args, options in placed:
        texture.paste_logo(canvas, *args, **options)
    return canvas.convert("RGB"), {
        "collar": int(model),
        "shape": shape,
        "element": p["recipe"],
        "variant": ten,
        "texture": k.print_name,
        "print_variant": k.print_look,
        "theme": p["from"],
        "fabric": grain,
        "crest": look,
        "base": hexs(k.base),
        "c1": hexs(k.c1),
        "lost": lost,
    }


def hard_to_read(info: dict) -> list[str]:
    """the marks of a kit the cloth would hide, from what kit.json says of it"""
    return [name for name, (mode, share) in info.get("lost", {}).items() if share > LOST[mode]]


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


def _shorts(k, p, r, sign=""):
    """the maker's sign; else plain, or an edge at the foot"""
    colour, zone, x = p["shorts"], C.ZONE["shorts"], C.XS
    other = next((c for c in (k.c1, k.base, k.acc) if _differs(colour, c)), shade(colour, 2))
    k.img[zone] = colour
    how = r.integers(4)
    if sign:
        signs.on_shorts(k.img, sign, other)
    elif how == 0:
        k.img[zone & ((x < 26) | (x >= 2022))] = other
    elif how == 1:
        k.img[zone & (((x >= 12) & (x < 20)) | ((x >= 2028) & (x < 2036)))] = other


def _socks(k, p, r, sign="", anybody=True):
    """the maker's sign; else plain, a turnover, lines, or hoops; three rings are adidas's (anybody: as before 0.9)"""
    colour, zone, y = p["socks"], C.ZONE["socks"], C.YS - 590
    other = next((c for c in (k.c1, k.base, k.acc) if _differs(colour, c)), shade(colour, 2))
    k.img[zone] = colour
    three = {"three": 2} if anybody else {}
    how = pick(r, {"plain": 3, "turnover": 3, "lines": 2, **three, "hoops": 1.5 if k.cover >= 0.45 else 0.3})
    if sign:
        signs.on_socks(k.img, sign, other)
        return
    where = {
        "plain": y < 0,
        "turnover": y < 122,
        "lines": (y > 150) & (y < 160) | (y > 172) & (y < 176),
        "three": (y > 62) & (y < 114) & (((y - 62) % 20) < 12),
        "hoops": (y // 64) % 2 == 1,
    }[how]
    k.img[zone & where] = other


# ---------------------------------------------------------------- the marks


def _marks(k, team, p, logos, choices=None, lost=None) -> list:
    """[(arguments, options) of texture.paste_logo] for sponsors and maker; the cloth under them is cleared where no
    colour would read on it. The sponsor first: its field may change the cloth. lost: a dict that gets, for each mark,
    its mode and how much of it the cloth hides"""
    place, out = _Placer(k, team, p, logos, choices), []
    names = team.get("brand_info", {})

    def version(n, where):
        return marks.variant(dict(team[n], name=clean_name(names.get(n, {}).get("name", ""))), logos, k.img[where])

    sponsor, back = (
        _once(choices, n, lambda n=n, where=where: version(n, where)) if team.get(n) else None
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
    # after the others, so that these take the colours they had without them
    if team.get("top_sponsor"):  # near the collar, over the name
        top = version("top_sponsor", np.s_[780:860, 890:1160])
        w, h = marks.room(marks.mark(top, logos, stack=True), 17000, 260, 80)
        out.append(place(top, 1024, 822, w, h, rotate=180, panel=True))
    if team.get("sleeve_sponsor"):  # the left arm's outer side, read from the cuff's side; short sleeves, then long
        logo = marks.mark(team["sleeve_sponsor"], logos)
        for x, y, size in ((1440, 965, 1), (1500, 392, 0.85)):
            w, h = marks.room(logo, 9500 * size**2, 200 * size, 104 * size)
            out.append(place(team["sleeve_sponsor"], x, y, h, w, rotate=90, panel=True))
    if lost is not None:
        names = [n for n, there in (("sponsor", sponsor), ("back_sponsor", back)) if there]
        names += ["maker", "maker_shorts", "maker_left", "maker_right"] if maker else []
        names += ["top_sponsor"] if team.get("top_sponsor") else []
        names += ["sleeve_sponsor", "sleeve_sponsor_long"] if team.get("sleeve_sponsor") else []
        lost |= dict(zip(names, place.lost))
    return out


def _most(off, cover) -> int:
    """how much of the cloth, in hundredths, may be near a mark's colour: more where it is only thin lines"""
    if cover >= 0.1:
        return 6
    return 22 if ndimage.binary_opening(off < 75, iterations=6).mean() < 0.04 else 6


def _between(colour, cloth) -> bool:
    """a mid tone (red, green) on a cloth both light and dark: far from both, and still hard to read"""
    dark, light = np.percentile(lums(cloth), (10, 90))
    return light - dark > 130 and dark + 30 < lum(colour) < light - 30


def _shut(logo, cloth, rotate) -> float:
    """how much of a logo in its own colours is of the colour of the cloth under it"""
    size = cloth.shape[1::-1]
    a = np.asarray(logo.rotate(rotate, expand=True).resize(size, Image.BILINEAR), np.float32)
    on = a[..., 3] > 128
    return float((standout(a[on][:, :3], cloth[on]) < SHUT).mean()) if on.any() else 1.0


def _written(logo) -> bool:
    """a logo with something in another colour on it: the name on a badge, which its shape alone would lose"""
    a = np.asarray(logo.convert("RGBA"), np.float32)
    px = a[a[..., 3] > 200][:, :3]
    return bool(len(px)) and float((np.abs(px - np.median(px, axis=0)).sum(-1) > 200).mean()) > 0.08


def _one_colour(logo) -> bool:
    """a logo all of one colour: a wordmark, which real shirts print in the kit's own"""
    a = np.asarray(logo.convert("RGBA"), np.float32)
    px = a[a[..., 3] > 200][:, :3]
    return bool(len(px)) and float(np.percentile(np.abs(px - np.median(px, axis=0)).sum(-1), 97)) < 60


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

    def __init__(self, k, team, p, logos, choices=None):
        self.choices, self.n = choices, 0
        self.k, self.recipe, self.logos = k, p["recipe"], logos
        club = [as_cloth(hexrgb(c)) for c in team["colours"].values()]
        self.worn = [WHITE, k.c1, k.acc, BLACK, k.base]
        self.prefer = [k.c1, k.acc, WHITE, BLACK, k.base, *club]
        self.sponsor = None  # its colour, once it is placed
        self.lost: list[tuple[str, float]] = []
        self.busy = self.recipe in ("checks", "art_all", "art_body") and _differs(k.base, k.c1, 200)

    def __call__(self, d, cx, cy, w, h, rotate=0, size=200, panel=False):
        logo = marks.mark(d, self.logos, size, stack=panel)
        turned = rotate in (90, -90)
        fit = marks.fit(logo, w, h, turned=turned)
        lw, lh = (logo.height, logo.width) if turned else logo.size
        ww, hh = (fit["w"], fit["w"] * lh / lw) if "w" in fit else (fit["h"] * lw / lh, fit["h"])
        options = {**fit, "rotate": rotate}
        ys, xs = (slice(int(c - s / 2), int(c + s / 2) + 1) for c, s in ((cy, hh), (cx, ww)))
        if d.get("mode", "mono") == "color":
            lost = _shut(logo, self.k.img[ys, xs], rotate)
            alone = not d.get("box") and _one_colour(logo)
            if alone or lost > LOST["color"]:  # its shape in a colour that reads, unless it is a full box
                shape = Image.new("RGBA", logo.size, "white")
                shape.putalpha(logo.getchannel("A"))
                if np.asarray(shape.getchannel("A")).mean() < (0.6 if _written(logo) else 0.85) * 255:
                    return self(d | {"image": shape, "mode": "mono"}, cx, cy, w, h, rotate, size, panel)
            if lost > PALE:  # little of it stands out: a line round it
                options["outline"] = {"color": marks.contrast(self.k.img[ys, xs].mean((0, 1))), "width": 3}
            self.lost.append(("color", 0.0 if "outline" in options else round(lost, 3)))
        else:
            options["color"], outline = self._chosen(ys, xs, panel, cy)
            if outline:
                options["outline"] = {"color": outline, "width": 3 if ww > 200 else 2}
            if panel and not rotate:
                self.sponsor = options["color"]
            cloth = self.k.img[ys, xs]
            share = float((np.abs(cloth - hexrgb(options["color"])).sum(-1) < HIDES).mean())
            hidden = share > LOST["mono"] or (panel and _between(hexrgb(options["color"]), cloth))
            if hidden and "outline" not in options:  # a line round it, where the cloth hides it
                options["outline"] = {"color": marks.contrast(hexrgb(options["color"])), "width": 3 if ww > 200 else 2}
            self.lost.append(("mono", 0.0 if "outline" in options else round(share, 3)))
        return (logo, cx, cy), options

    def _chosen(self, ys, xs, panel, cy):
        """(colour, outline or None); the choice made on another cloth, when there is one, with its plain field"""
        self.n, self.field = self.n + 1, None
        ink, field = _once(self.choices, f"ink {self.n}", lambda: (self._ink(ys, xs, panel, cy), self.field))
        if field:
            self.k.img[field[0]] = field[1]
        if self.choices is not None:
            off = np.abs(self.k.img[ys, xs] - hexrgb(ink[0])).sum(-1)
            self.choices.setdefault("hidden", []).append(float((off < HIDES).mean()))
        return ink

    def _ink(self, ys, xs, panel, cy):
        """(colour, outline or None) in that box; a plain field for a sponsor where nothing reads"""
        k, img = self.k, self.k.img
        here = img[ys, xs]
        colour, outline = marks.ink(here, self.prefer, share=0.93)
        framed = bool(outline)
        busy = self.busy and panel
        if not busy and outline:
            # thin lines crossing it do not matter; else the colour that stands out most, if enough
            low = [float(np.percentile(off := np.abs(lums(here) - lum(c)), _most(off, k.cover))) for c in self.prefer]
            if max(low) >= (100 if panel and k.cover >= 0.4 else 75):
                colour, outline, framed = hexs(self.prefer[int(np.argmax(low))]), None, False
        framed |= busy
        if panel and self._needs_field(here, framed):
            around = self._around(ys, xs, 26)
            self.field = around, self._field(around)
            img[around] = self.field[1]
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
