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
from flkm.fantasy import details, fabric, marks, shops, signs, variants
from flkm.fantasy.brands import clean_name
from flkm.fantasy.colour import BLACK, WHITE, as_cloth, cdist, hexrgb, hexs, lum, lums, shade
from flkm.fantasy.marks import Logos
from flkm.fantasy.plan import KITS, SHIRTS, number, plan
from flkm.fantasy.readable import standout
from flkm.fantasy.recipes import Shirt, draw
from flkm.fantasy.run import Run, pick
from flkm.photokit import texture

CREST_Y, CREST_H, CREST_W = 1153, 95, 110  # as on the real kits: crest and maker on the same line
CHEST, LEG = np.s_[1100:1206, 1086:1206], np.s_[1650:1730, 90:160]  # the cloth under the crest, on shirt and shorts
SPONSOR_Y, SPONSOR_GAP = 1315, 45  # the sponsor's middle, and the least shirt between crest and sponsor
BELOW, SHOULDER_Y = 46, 1068  # shirt between two sponsors; the middle of those beside the neck
COLLARS = {"p": {"crew": 5, "v": 3.5, "polo": 1.5}, "g": {"crew": 6, "v": 2.5}}  # how often each shape is drawn
# which of a team's shirts have the same collar, home, away and third: how often, on the 488 teams with three real kits
# in the game
ALIKE = {"aaa": 0.25, "aab": 0.21, "aba": 0.09, "abb": 0.13, "abc": 0.32}
HIDES = 110  # a mark on cloth this near its colour is lost
BITTEN = 0.008  # of a mark, in pieces larger than a thin line: as much as part of a letter
PALE = 0.55  # of a logo in its own colours: more wears a line
LOST = {"mono": 0.12, "color": 0.8}  # the most of a mark that may be: more is hard to read
SHUT = 60  # a colour of a logo that stands out less than this from the cloth is not seen
LINED = ("hoop_lines", "art_all", "art_body", "art_rise")  # recipes whose lines would cross the sponsor


def _differs(a, b, d=90) -> bool:
    return np.abs(a - b).sum() > d


def paint(run: Run, team: dict, slot: str, out, logos: Logos) -> dict:
    """paints and saves the kit; what kit.json says of it"""
    memory = run.memory(team["id"])
    info = paint_picture(run, team, slot, out, logos)
    note(out, team["id"], slot, info, memory)
    return info


def paint_picture(run: Run, team: dict, slot: str, out, logos: Logos) -> dict:
    """paints and saves the picture alone; what note must write of it"""
    folder = Path(out) / str(team["id"])
    picture, info = compose(run, team, slot, logos)
    folder.mkdir(parents=True, exist_ok=True)
    picture.save(folder / f"{slot}.png")
    return info


def note(out, team_id: int, slot: str, info: dict, memory: dict) -> None:
    """the kit in the team's kit.json and memory.json: by one process at a time"""
    folder = Path(out) / str(team_id)
    _add(folder / "kit.json", slot, info, indent=1)
    _add(folder / "memory.json", slot, memory)


def decide(run: Run, team: dict, slot: str) -> dict:
    """all that the run must know of a kit before the next one (colours, recipe, print, their looks), without painting
    it: within cloth.reshaped(cloth.sketch()) it takes a moment. Returns what the run remembered before it, from which
    the kit can be painted by itself, at any time, the same as in its turn"""
    memory = run.memory(team["id"])
    _designed(run, team, slot)
    return memory


def _designed(run: Run, team: dict, slot: str) -> tuple:
    """(its plan, its number in the dice, the dice, the shirt with its design on, the design's look)"""
    p = plan(run, team, slot)
    n = number(p["twin"] or slot)  # the dice of the kit it is like
    r = run.rng(team, n, 4)
    k = Shirt(run, team, slot, r, p["base"], p["c1"], p["acc"], p["opts"])
    k.dice = run.rng(team, n, 7)
    ten = p["opts"].get("variant")
    ten = variants.choose(run, k.dice, "rv", p["recipe"]) if ten is None else ten
    draw(k, p["recipe"], ten)
    p["made"] = {"variant": ten} | ({"print": k.print_name, "print_variant": k.print_look} if k.print_name else {})
    if k.print_name and not p["twin"]:
        for kind in ("pr", "bo"):
            run.count(kind, k.print_name)
    return p, n, r, k, ten


def compose(run: Run, team: dict, slot: str, logos: Logos) -> tuple[Image.Image, dict]:
    """(the picture, what kit.json says of it)"""
    p, n, r, k, ten = _designed(run, team, slot)
    model, shape, line = _collar_and_cuffs(k, slot, p, r)
    maker = team.get("maker") or {}
    wears = signs.worn(run.rng(team, n, 6), maker, slot, logos)
    if wears["shirt"]:
        colour = signs.readable(k.img, wears["shirt"], (k.c1, k.acc, k.base))
        ground = max((k.base, k.c1, k.acc), key=lambda c: cdist(c, colour))
        last = signs.SLEEVE_END if team.get("sleeve_sponsor") else signs.LAST
        for where, sign in wears["shirt"]:
            mark = marks.mark({"logo": wears["small"]}, logos) if wears["small"] else None
            signs.on_shirt(k.img, where, sign, colour, ground, mark, last)
    if wears["logo"] != maker.get("logo"):
        team = team | {"maker": maker | {"logo": wears["logo"]}}
    _shorts(k, p, r, wears["shorts"])
    _socks(k, p, r, wears["socks"])
    _collar_strip(k, model, line)
    whole = run.rng(team, 0, 8)  # what is the same on all the kits of a team
    if whole.random() < details.often(team)["seams"]:
        k.img = details.sewn(k.img)
    grain = pick(r, fabric.LAYOUTS)
    lost: dict = {}
    placed = _marks(k, team, p, logos, lost)
    canvas = Image.fromarray(fabric.apply(k.img, grain).clip(0, 255).round().astype(np.uint8)).convert("RGBA")
    with Image.open(team["crest"]) as im:
        crest = im.convert("RGBA")
    crest = crest.crop(crest.getchannel("A").getbbox())
    ink = next((o["color"] for (_, _, y), o in placed if y == CREST_Y and "color" in o), None)  # the maker's
    placed += _small_marks(k, team, p, logos, crest, whole)
    dice = run.rng(team, n, 5)
    chest, legs, look = crests.dress(crest, slot, dice, k.img[CHEST], k.img[LEG], ink)
    texture.paste_logo(canvas, chest, 1146, CREST_Y + details.lower(team), **marks.fit(chest, CREST_W, CREST_H))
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
    every = sorted((known | {slot: value}).items(), key=lambda kit: KITS.index(kit[0]))  # painted in any order
    file.write_text(json.dumps(dict(every), indent=indent), encoding="utf-8")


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


def _team_collar(run, team, slot) -> int:
    """the model on that shirt of the team, which others of its shirts may have too"""
    r, models = run.rng(team, number(slot[0] + "0"), 8), []
    alike = pick(r, ALIKE)
    while len(models) < 3:
        some = C.COLLAR_MODELS[pick(r, COLLARS["p"])]
        if (model := some[r.integers(len(some))]) not in models:
            models.append(model)
    return models["abc".index(alike[number(slot) - 1])]


def _shape(model: int) -> str:
    return next((n for n, v in C.COLLAR_MODELS.items() if model in v), "crew")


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
        model, shape = shape, _shape(shape)
    else:
        models = C.COLLAR_MODELS[shape]
        model = models[r.integers(len(models))]
        if slot in SHIRTS and not p["opts"].get("collar"):
            its = _team_collar(k.run, k.team, slot)
            if _shape(its) in (k.collars or COLLARS["p"]):  # else the recipe wants another shape
                model, shape = its, _shape(its)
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
    """the maker's sign, sometimes with an edge at the foot; else plain, or one of the designs of real ones"""
    colour = p["shorts"]
    other = next((c for c in (k.c1, k.base, k.acc) if _differs(colour, c)), shade(colour, 2))
    k.img[C.ZONE["shorts"]] = colour
    how = pick(r, {"": 7, "hem": 3} if sign else details.SHORTS)
    k.img[details.shorts_design(how)] = other
    if sign:
        signs.on_shorts(k.img, sign, other)


def _socks(k, p, r, sign=""):
    """the maker's sign; else plain, a turnover, lines, or hoops; three rings are adidas's (signs.py)"""
    colour, zone, y = p["socks"], C.ZONE["socks"], C.YS - 590
    other = next((c for c in (k.c1, k.base, k.acc) if _differs(colour, c)), shade(colour, 2))
    k.img[zone] = colour
    how = pick(r, {"plain": 3, "turnover": 3, "lines": 2, "hoops": 1.5 if k.cover >= 0.45 else 0.3})
    if sign:
        signs.on_socks(k.img, sign, other)
        return
    where = {
        "plain": y < 0,
        "turnover": y < 122,
        "lines": (y > 150) & (y < 160) | (y > 172) & (y < 176),
        "hoops": (y // 64) % 2 == 1,
    }[how]
    k.img[zone & where] = other


# ---------------------------------------------------------------- the marks


def _marks(k, team, p, logos, lost=None) -> list:
    """[(arguments, options) of texture.paste_logo] for sponsors and maker; the cloth under them is cleared where no
    colour would read on it. The sponsor first: its field may change the cloth. lost: a dict that gets, for each mark,
    its mode and how much of it the cloth hides"""
    place, out, said = _Placer(k, team, p, logos), [], []
    names = team.get("brand_info", {})

    def put(name, *args, **options):
        out.append(place(*args, **options))
        said.append(name)

    def version(n, where):
        return marks.variant(dict(team[n], name=clean_name(names.get(n, {}).get("name", ""))), logos, k.img[where])

    sponsor, back = (
        version(n, where) if team.get(n) else None
        for n, where in (("sponsor", np.s_[1230:1400, 850:1200]), ("back_sponsor", np.s_[170:260, 850:1200]))
    )
    if sponsor:
        if k.cover >= 0.05 and _too_thin(sponsor, logos):
            sponsor = {"text": sponsor["name"], "name": sponsor["name"]}
        y, w, h = _sponsor_box(k, sponsor, logos)
        put("sponsor", sponsor, 1024, y, w, h, size=240, panel=True)
        low = y + _height(marks.mark(sponsor, logos, stack=True), w, h) / 2  # the lowest point so far
        field = place.field
    else:  # only the user may want one below the chest's place and none in it
        low, field = SPONSOR_Y, None
    if back:  # upside down, under the number
        w, h = marks.room(marks.mark(back, logos, stack=True), 26000, 340, 120)
        put("back_sponsor", back, 1024, 215, w, h, rotate=180, panel=True)
    maker = team.get("maker")
    if maker:
        logo = marks.mark(maker, logos)
        put("maker", maker, 902, CREST_Y, *marks.room(logo, 5200, 124, 66))
        put("maker_shorts", maker, 1950, 1645, 34, 60, rotate=90)  # on the shorts, under the number
        for name, x in (("maker_left", 265), ("maker_right", 1783)):
            put(name, maker, x, 935, *marks.room(logo, 3600, 80, 56))
    # after the others, so that these take the colours they had without them
    if team.get("top_sponsor"):  # near the collar, over the name
        top = version("top_sponsor", np.s_[780:860, 890:1160])
        w, h = marks.room(marks.mark(top, logos, stack=True), 17000, 260, 80)
        put("top_sponsor", top, 1024, 822, w, h, rotate=180, panel=True)
    if team.get("sleeve_sponsor"):  # the left arm's outer side, read from the cuff's side; short sleeves, then long
        logo = marks.mark(team["sleeve_sponsor"], logos)
        for name, x, y, size in (("sleeve_sponsor", 1440, 965, 1), ("sleeve_sponsor_long", 1500, 392, 0.85)):
            w, h = marks.room(logo, 9500 * size**2, 200 * size, 104 * size)
            put(name, team["sleeve_sponsor"], x, y, h, w, rotate=90, panel=True)
    for n in ("second_sponsor", "third_sponsor"):  # one below the other, smaller than the first
        if team.get(n) and (sponsor or team[n].get("own")):
            top = round(low + BELOW)
            below = version(n, np.s_[top : top + 90, 870:1180])
            logo = marks.mark(below, logos, stack=True)
            w, h = marks.room(logo, 26000, 330, 96)
            tall = _height(logo, w, h)
            if field:  # one plain field for all of them, as wide as the widest
                (ys, xs), colour = field
                half = max(1024 - xs.start, xs.stop - 1024, round(tall * logo.width / logo.height / 2) + 26)
                around = slice(ys.start, round(top + tall) + 26), slice(1024 - half, 1024 + half)
                k.img[around] = colour
                field = around, colour
            place.field = None
            put(n, below, 1024, round(top + tall / 2), w, h, panel=True)
            field, low = place.field or field, top + tall
    if team.get("shoulder_sponsor"):  # the same on both sides of the neck, over maker and crest
        for name, x in (("shoulder_left", 896), ("shoulder_right", 1152)):
            mark = version("shoulder_sponsor", np.s_[SHOULDER_Y - 20 : SHOULDER_Y + 20, x - 50 : x + 50])
            box = marks.room(marks.mark(mark, logos, stack=True), 3600, 112, 42)
            put(name, mark, x, SHOULDER_Y, *box, panel=True)
    for name, x, y, turn, box in (  # on the shorts: over the crest (the number is on the other leg), and behind
        ("shorts_sponsor", 190, 1735, -90, (9000, 185, 72)),
        ("shorts_back_sponsor", 105, 1400, -90, (11000, 200, 78)),
        ("shorts_back_sponsor", 1942, 1400, 90, (11000, 200, 78)),
    ):
        if team.get(name):  # as large as on real ones: a long name on two lines
            mark = team[name] | {"name": clean_name(names.get(name, {}).get("name", ""))}
            logo = marks.mark(mark, logos, stack=True)
            w, h = marks.room(logo, *box)
            if name == "shorts_sponsor":
                x += round(_height(logo, w, h) / 2)
            mode, keep = mark.get("mode", "mono") if "logo" in mark else "mono", mark.get("keep", False)
            mark = {"image": logo, "mode": mode, "keep": keep}
            put(f"{name}_left" if name in said else name, mark, x, y, h, w, rotate=turn)
    if lost is not None:
        lost |= dict(zip(said, place.lost))
    return out


def _small_marks(k, team, p, logos, crest, r) -> list:
    """as _marks: behind the neck, at the hem, over the crest and in the middle of the chest (details.py)"""
    place, out = _Placer(k, team, p, logos), []

    def put(mark, x, y, w, h, **options):
        out.append(place(mark, x, y, w, h, **options))

    def cloth(x, y, w, h):
        return k.img[y - h // 2 : y + h // 2, x - w // 2 : x + w // 2]

    behind = details.nape(team, r, crest, np.median(cloth(1024, details.NAPE_Y, *details.NAPE), axis=(0, 1)), logos)
    if behind:
        w, h = details.NAPE if behind.get("text") else (details.NAPE_CREST,) * 2
        put(behind, 1024, details.NAPE_Y, w, h, rotate=180)
    for mark, x, w, h in details.hem(team, r, logos, np.median(cloth(1024, details.HEM_Y, 400, 40), axis=(0, 1))):
        put(mark, x, details.HEM_Y, w, h)
    if worn := details.stars_of(team):
        y = details.STARS_Y + details.lower(team)
        put(
            details.printed(details.stars(*worn, cloth(1146, y, 100, 20))),
            1146,
            y,
            min(24 * worn[0], 120),
            details.STAR,
        )
    if team.get("emblem"):
        put(team["emblem"] | {"box": True}, 1024, details.BADGE_Y, *details.BADGE)
    return out


def _height(logo, w, h) -> float:
    """how high a mark comes out in a box"""
    return min(h, w * logo.height / logo.width)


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


def _bitten(logo, cloth, rotate, colour) -> float:
    """how much of a mark in that colour goes lost where a band or a patch of the cloth is of the same"""
    a = logo.getchannel("A").rotate(rotate, expand=True).resize(cloth.shape[1::-1], Image.BILINEAR)
    on = np.asarray(a) > 128
    gone = ndimage.binary_opening(on & (np.abs(cloth - colour).sum(-1) < HIDES), iterations=2)
    return float(gone.sum() / max(on.sum(), 1))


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
    """a white wordmark lines would eat: its name in bold letters instead; not an invented logo, drawn to be read,
    nor one of the user's"""
    if sponsor.get("own") or sponsor.get("logo", "").startswith(shops.PREFIX):
        return False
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
        self.prefer = [k.c1, k.base, k.acc, WHITE, BLACK, *club]
        self.sponsor = None  # its colour, once it is placed
        self.field = None  # (where, colour) of the last plain field made for a mark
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
            if not d.get("keep") and (
                alone or lost > LOST["color"]
            ):  # its shape in a colour that reads, unless it is a full box
                shape = Image.new("RGBA", logo.size, "white")
                shape.putalpha(logo.getchannel("A"))
                if np.asarray(shape.getchannel("A")).mean() < (0.6 if _written(logo) else 0.85) * 255:
                    return self(d | {"image": shape, "mode": "mono"}, cx, cy, w, h, rotate, size, panel)
            if lost > PALE:  # little of it stands out: a line round it
                options["outline"] = {"color": marks.contrast(self.k.img[ys, xs].mean((0, 1))), "width": 3}
            self.lost.append(("color", 0.0 if "outline" in options else round(lost, 3)))
        else:
            options["color"], outline = self._ink(ys, xs, panel, cy)
            if outline:
                options["outline"] = {"color": outline, "width": 3 if ww > 200 else 2}
            if panel and not rotate:
                self.sponsor = options["color"]
            cloth = self.k.img[ys, xs]
            share = float((np.abs(cloth - hexrgb(options["color"])).sum(-1) < HIDES).mean())
            hidden = share > LOST["mono"] or (panel and _between(hexrgb(options["color"]), cloth))
            hidden |= _bitten(logo, cloth, rotate, hexrgb(options["color"])) > BITTEN
            if hidden and "outline" not in options:  # a line round it, where the cloth hides it
                options["outline"] = {"color": marks.contrast(hexrgb(options["color"])), "width": 3 if ww > 200 else 2}
            self.lost.append(("mono", 0.0 if "outline" in options else round(share, 3)))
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
