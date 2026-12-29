"""The small things real kits have besides design, sponsors and maker, as often as on 1000 real home kits of the game,
looked at one by one: panels on the shorts, seams, the maker's label and the cloth's name at the hem, a word or the
crest behind the neck, stars over the crest, a flag or the town's arms in the middle of the chest.

data/brands.json says how often ("details": by country, else by its region, else "else") and the names of the makers'
cloths ("cloth" in "makers"); data/corrections.json which teams wear stars their crest does not show ("stars")."""

import re

import numpy as np
from PIL import Image, ImageDraw

from flkm.fantasy import cloth as C
from flkm.fantasy import crest as crests
from flkm.fantasy import marks
from flkm.fantasy.colour import BLACK, WHITE, as_cloth, lum, lums, shade_all
from flkm.fantasy.run import pick
from flkm.fantasy.tables import table

SIDE = 1580  # the row of the texture where the shorts' side seam lies: the front is below it, the back above
# how often each design is on shorts without the maker's sign ("" = plain)
SHORTS = {
    "": 38, "hem": 14, "hem_line": 5, "band": 14, "band_low": 6, "band_high": 4, "triangle": 5, "blade": 4,
    "blade_low": 3, "diamond": 3, "curve": 2, "lines": 2,
}  # fmt: skip
NAPE_Y, NAPE = 893, (150, 17)  # behind the neck, over the top sponsor: the middle, and the most a word may be
NAPE_CREST = 34
HEM_Y, HEM_X = 1795, (800, 1248)  # the label and the cloth's name, one on each side
BADGE_Y, BADGE = 1150, (66, 62)
STAR, STARS_Y = 19, 1092  # always over the crest
LOWER = 12  # both go down this much where a sponsor beside the neck needs the room
METAL = {"gold": (214, 172, 62), "silver": (190, 194, 200)}
TOWNLESS = 4  # words of a name shorter than this (FC, SK, de) are not what a neck says


def often(team: dict) -> dict:
    """how often a team of that part of the world has each detail"""
    says, info = table("brands")["details"], team.get("brand_info", {})
    return says["else"] | (says.get(info.get("iso")) or says.get(info.get("region")) or {})


def printed(picture: Image.Image) -> dict:
    """a mark that keeps its own colours whatever the cloth"""
    return {"image": picture, "mode": "color", "box": True}


# ---------------------------------------------------------------- shorts


def shorts_design(name: str) -> np.ndarray:
    """where a design of the shorts is, on the whole texture"""
    up = np.minimum(C.XS, 2047 - C.XS)  # texels up from the hem
    off = C.YS - SIDE
    side = np.abs(off)
    return (
        C.ZONE["shorts"]
        & {
            "": lambda: up < 0,
            "hem": lambda: up < 46,
            "hem_line": lambda: (up >= 14) & (up < 24),
            "band": lambda: side < 28,
            "band_low": lambda: (side < 28) & (up < 190 - 0.6 * off),
            "band_high": lambda: (side < 28) & (up > 150 + 0.6 * off),
            "triangle": lambda: side < 0.5 * (120 - up),
            "blade": lambda: side < 0.16 * (up - 60),
            "blade_low": lambda: side < 42 - 0.15 * up,
            "diamond": lambda: side < 74 * (1 - np.abs(up - 300) / 170),
            "curve": lambda: (np.abs(up - 20 - 380 * (np.clip(off + 330, 0, None) / 350) ** 2) < 30) & (off > -330),
            "lines": lambda: np.abs(side - 15) < 4,
        }[name]()
    )


# ---------------------------------------------------------------- seams


def seams() -> np.ndarray:
    """how deep each texel is in a seam, 0..1: round the arms, down the sides, over the hems"""
    slope = 0.176 + 0.05 * np.clip((C.Y - 1.36) / 0.14, 0, 1) ** 2  # the armhole leans out at the shoulder
    up = np.minimum(C.XS, 2047 - C.XS)
    line = np.zeros(C.SHIRT.shape, np.float32)
    line[C.SHIRT & (C.Y > 1.34) & (np.abs(C.AX - slope) < 0.0011)] = 1
    line[C.BODY & (np.abs(C.V - 0.932) < 0.0009) & (C.XS % 7 < 5)] = 0.8  # stitches
    line[C.ZONE["shorts"] & (np.abs(up - 30) < 1.2) & (C.YS % 7 < 5)] = 0.8
    line[C.ZONE["shorts"] & (np.abs(C.YS - SIDE) < 1.2)] = 0.7
    return line


def sewn(img: np.ndarray) -> np.ndarray:
    """the kit with its seams, in a shade of the cloth each one crosses"""
    line = seams()[..., None]
    return img + (shade_all(img, 0.9) - img) * line


# ---------------------------------------------------------------- behind the neck


def nape_word(team: dict, r) -> str:
    """what is written there: the club's year when its name says it, else its name without FC and the like, else its
    town"""
    words = team["name"].split()
    year = next((w for w in words if re.fullmatch(r"1[89]\d\d|20[012]\d", w)), None)
    if year and r.random() < 0.5:
        return year
    name = " ".join(w for w in words if len(w.strip(".")) >= TOWNLESS and w != year) or team["name"]
    town = team.get("motif", {}).get("town") or ""
    return (town if town and len(name) > 16 else name).upper()


def nape(team: dict, r, crest: Image.Image, cloth, logos) -> dict | None:
    """the mark behind the neck: a word, the crest in one ink or the maker's; None = nothing there"""
    if r.random() >= often(team)["nape"]:
        return None
    how = pick(r, {"word": 5, "crest": 3, "maker": 1})
    maker = (team.get("maker") or {}).get("logo")
    if how == "maker" and maker and logos.file(maker):
        return {"logo": maker}
    if how == "crest":
        ink = as_cloth(BLACK if lum(cloth) > 128 else WHITE)
        return printed(crests.printed(crest, ink, dark=lum(cloth) > 128))
    return {"text": nape_word(team, r), "font": marks.FONT}


# ---------------------------------------------------------------- the hem


def label(kind: str, maker: Image.Image | None, light: bool) -> Image.Image:
    """the maker's label, sewn or pressed on: its mark and lines too small to read; wide, tall or bare"""
    size = {"wide": (264, 116), "tall": (124, 176), "bare": (100, 128)}[kind]
    ground, ink = ((196, 198, 202), (60, 62, 66)) if light else ((22, 22, 25), (205, 200, 188))
    out = Image.new("RGBA", size)
    d = ImageDraw.Draw(out)
    d.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), 26 if kind == "bare" else 12, (*ground, 255))
    d.rounded_rectangle((7, 7, size[0] - 8, size[1] - 8), 20 if kind == "bare" else 8, outline=(*ink, 110), width=3)
    if kind == "bare":
        return out
    lines = (148, 30, 238) if kind == "wide" else (24, 116, 100)
    for i, y in enumerate(range(lines[1], size[1] - 24, 20)):
        d.rectangle((lines[0], y, lines[2] - 22 * (i % 2), y + 8), (*ink, 210))
    if maker:
        mark = maker.copy()
        mark.thumbnail((112, 76) if kind == "wide" else (92, 72), Image.LANCZOS)
        shape = Image.new("RGBA", mark.size, (*ink, 255))
        shape.putalpha(mark.getchannel("A"))
        middle = (74, 58) if kind == "wide" else (62, 62)
        out.alpha_composite(shape, (middle[0] - mark.width // 2, middle[1] - mark.height // 2))
    return out


def hem(team: dict, r, logos, cloth) -> list[tuple]:
    """[(mark, x, width, height)] at the foot of the shirt; the same on all the kits of a team when `r` is"""
    says, out, maker = often(team), [], team.get("maker") or {}
    has, named = r.random() < says["label"], r.random() < says["cloth_name"]
    kind, left, light = pick(r, {"wide": 5, "tall": 3, "bare": 2}), r.random() < 0.55, r.random() < 0.25
    here, there = HEM_X if left else HEM_X[::-1]
    if has:
        file = maker.get("logo") and logos.file(maker["logo"])
        mark = marks.mark({"logo": maker["logo"]}, logos) if file else None
        size = {"wide": (66, 29), "tall": (33, 47), "bare": (26, 34)}[kind]
        light |= lum(cloth) < 50  # a black one is not seen on black
        out.append((printed(label(kind, mark, light)), here, *size))
    name = table("brands")["makers"].get(maker.get("brand"), {}).get("cloth")
    if named and name:
        out.append(({"text": name, "font": marks.FONT}, there, 74, 12))
    return out


# ---------------------------------------------------------------- the chest


def stars_of(team: dict) -> tuple[int, str] | None:
    """(how many, "gold" or "silver") the team wears and its crest does not show"""
    says = table("corrections")["stars"]
    return next(((says[m][str(team["id"])], m) for m in METAL if str(team["id"]) in says[m]), None)


def lower(team: dict) -> int:
    """how much the crest goes down to have its stars between it and the sponsor beside the neck"""
    return LOWER if team.get("shoulder_sponsor") and stars_of(team) else 0


def stars(n: int, metal: str, cloth) -> Image.Image:
    """a row of them, in a shade that reads on the cloth"""
    colour = METAL[metal]
    if np.abs(np.median(lums(cloth)) - lum(np.array(colour, float))) < 40:
        colour = (70, 58, 30)
    out = Image.new("RGBA", (96 * n + 14 * (n - 1), 96))
    d = ImageDraw.Draw(out)
    turn = np.arange(10) * np.pi / 5 - np.pi / 2
    far = np.where(np.arange(10) % 2, 19, 47)
    for i in range(n):
        d.polygon([(48 + 110 * i + f * np.cos(t), 50 + f * np.sin(t)) for f, t in zip(far, turn)], (*colour, 255))
    return out
