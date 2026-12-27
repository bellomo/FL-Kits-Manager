"""The poster of the shirts of a league inspired by the towns, with where each motif comes from.

The texts are in a file, a line for each team: `<team id> | <motif> | <place> | <text>`; the order of the lines is the
order on the posters. Which shirt has the motif, and which drawing of it, is in the data folders of the fantasy kits
(workshop.py): `<folder>/<country>/teams.json` and `out/<id>/kit.json`."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import ImageDraw

from flkm.fantasy import install
from flkm.posters import PosterError, art

ROWS = {1: (1,), 2: (2,), 3: (3,), 4: (2, 2), 5: (3, 2), 6: (3, 3), 7: (2, 3, 2), 8: (3, 2, 3)}
MOST = max(ROWS)
PALE = (226, 232, 246)


def texts(file) -> dict[int, tuple[str, str, str]]:
    """team -> (motif, place, text)"""
    out = {}
    for n, line in enumerate(Path(file).read_text(encoding="utf-8-sig").splitlines(), 1):
        if line.strip() and line[0] != "#":
            parts = [x.strip() for x in line.split(" | ")]
            if len(parts) != 4 or not parts[0].isdigit():
                raise PosterError(f"{Path(file).name}, line {n}: not `id | motif | place | text`")
            out[int(parts[0])] = tuple(parts[1:])
    return out


@dataclass(frozen=True)
class Motif:
    kind: str
    slot: str  # the shirt that has it
    why: str  # as the generator wrote it (cities.py)
    drawing: str | None


def _made(folder: Path):
    """(team, the folder of its pictures) of a country's folder"""
    file = next((f for f in (folder / "teams3.json", folder / "teams.json") if f.is_file()), None)
    if file:
        now = folder / "current.txt"
        out = folder / (now.read_text(encoding="utf-8").strip() if now.is_file() else "out")
        for t in json.loads(file.read_text(encoding="utf-8")):
            yield t, out / str(t["id"])


def motifs(folders, country: str) -> dict[int, Motif]:
    """team -> the motif of its town or land on one of its shirts; the later folders win"""
    out = {}
    for name in ((folder, n) for folder in folders for n in dict.fromkeys(_spellings(country))):
        for t, made in _made(Path(name[0]) / name[1]):
            motif, file = t.get("motif") or {}, made / "kit.json"
            if not motif.get("why") or not file.is_file():
                continue
            kits = json.loads(file.read_text(encoding="utf-8"))
            slot = next((s for s in ("p1", "p2", "p3") if kits.get(s, {}).get("texture") == "city"), None)
            if slot:
                out[t["id"]] = Motif(motif["kind"], slot, motif["why"], motif.get("drawing"))
    return out


def _spellings(country: str) -> tuple[str, str]:
    """as a folder's name: the older data folders have no & either"""
    return install.safe(country).replace("&", "_"), install.safe(country)


# the texts speak of the first drawing of each motif; for another one (drawings.py) this is the word for what is seen
SHOWN = {
    "anchors": ("anchors", {"cargo": "ships", "cranes": "cranes", "wheel": "ship's wheels"}),
    "bolts_power": ("bolts", {"dam": "sluices", "pylon": "pylons"}),
    "rails": ("tracks", {"engine": "steam engines", "wheels": "winged wheels"}),
    "derricks": ("derricks", {"flame": "flames", "platform": "platforms", "pumpjack": "oil pumps"}),
    "gears": ("gears", {"factory": "chimneys", "wrench": "spanners"}),
    "grapes": ("grapes", {"bottle": "bottles", "vineleaf": "vine leaves"}),
    "hammers": (
        "hammers",
        {"cart": "mine carts", "gems": "cut stones", "headframe": "winding towers", "pickaxe": "picks"},
    ),
    "beans": ("beans", {"cup": "cups"}),
    "sea": ("curling waves|waves", {"shells": "shells"}),
    "gothic": ("arches|windows", {"steeple": "steeples"}),
    "columns": ("columns", {"stupa": "stupas"}),
    "domes": ("domes|dome", {"crescents": "crescents"}),
}


def as_drawn(text: str, motif: Motif) -> str:
    """the text with the word for what is seen: The anchors are the port -> The ships are the port"""
    word, others = SHOWN.get(motif.kind, ("", {}))
    if motif.drawing not in others:
        return text
    if motif.kind == "domes":
        text = re.sub(r"\b(the) dome is\b", r"\1 domes are", text, flags=re.I)
    verb = r"(?= (?:on the sleeves )?(?:are|lead|run|recall)\b)"
    seen = others[motif.drawing]
    return re.sub(rf"\b(the) (?:{word}){verb}", lambda m: f"{m[1]} {seen}", text, count=1, flags=re.I)


@dataclass(frozen=True)
class Entry:
    team: str
    kit: object
    kind: str
    place: str
    text: str


def entries(teams, kits_of, found: dict[int, Motif], known: dict) -> tuple[list[Entry], list[str]]:
    """the shirts to show, in the order of the texts; and what is missing, said. kits_of(team): its kits that may be
    shown"""
    out, notes = [], []
    order = {t: n for n, t in enumerate(known)}
    for t in sorted((t for t in teams if t.id in found), key=lambda t: order.get(t.id, len(order))):
        motif = found[t.id]
        kit = next((k for k in kits_of(t) if k.slot == motif.slot), None)
        if kit is None:
            notes.append(f"{t.name}: it no longer has the shirt with the motif")
        elif known.get(t.id, ("",))[0] != motif.kind:
            notes.append(f"{t.name} ({t.id}): no text for {motif.kind}: {motif.why}")
        else:
            _, place, text = known[t.id]
            out.append(Entry(t.name, kit, motif.kind, place, as_drawn(text, motif)))
    return out, notes


def varied(found: list[Entry]) -> list[Entry]:
    """the first of each motif before the others of the same"""
    seen, first, rest = set(), [], []
    for e in found:
        (rest if e.kind in seen else first).append(e)
        seen.add(e.kind)
    return first + rest


def _card(canvas, box, shirt, e: Entry) -> None:
    """the shirt on the left; on the right the team, the place and the text, as large as they fit"""
    x, y, w, h = box
    left = x + shirt.width + 34
    room = x + w - left - 14
    art.paste(canvas, shirt, x + 10 + shirt.width / 2, y + h / 2, 12)
    size = 32 if h < 500 else 37 if h < 700 else 44
    while True:
        big, small, body = art.font(round(size * 1.55)), art.font(round(size * 1.12)), art.typeface(art.BODY, size)
        head = [(s, big, "white", size * 1.7) for s in art.wrap(e.team, big, room)]
        head += [(s, small, art.LIME, size * 1.4) for s in art.wrap(e.place.upper(), small, room)]
        steps = head + [(s, body, PALE, size * 1.32) for s in art.wrap(e.text, body, room)]
        high = sum(s[3] for s in steps) + size * 0.4
        if high < h - 24 and max(f.getlength(s) for s, f, _, _ in steps) <= room or size < 17:
            break
        size -= 1
    d, at = ImageDraw.Draw(canvas), y + (h - high) / 2
    for i, (s, f, colour, step) in enumerate(steps):
        at += size * 0.4 if i == len(head) else 0
        d.text((left, at + step / 2), s, font=f, fill=colour, anchor="lm", stroke_width=2, stroke_fill=art.INK)
        at += step


def poster(found: list[Entry], shirts, emblem, league, country, badge):
    """one to MOST entries"""
    rows = ROWS[len(found)]
    high, wide = (art.H - art.FOOT) / len(rows), art.W / max(rows)
    made = shirts.make([e.kit for e in found], int(min(high * 0.93, wide * 0.60, 880)))
    canvas = art.background().copy()
    left = iter(zip(found, made, strict=True))
    for r, n in enumerate(rows):
        for i in range(n):
            e, shirt = next(left)
            _card(canvas, ((art.W - n * wide) / 2 + i * wide, r * high, wide, high), shirt, e)
    clubs = f"{len(found)} CLUB{'S' * (len(found) > 1)}"
    items = [("CITY KITS", clubs), ("INSPIRED BY", "HISTORY & LAND"), badge, ("FOOTBALL LIFE", "2027")]
    art.footer(canvas, league, country, emblem, items)
    return canvas
