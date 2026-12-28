"""Another motif on a shirt already made, and nothing else changed: for the kits without a memory.json, whose run cannot
be recalled (painting.paint_again does it for the others).

The shirt is painted twice from what kit.json says of it: with the motif it has, which must give the shirt as it is, and
with the new one, the marks chosen as on the first. Where the two pictures are the same the shirt stays as it is, to the
pixel; where they are not it takes the second. A shirt that does not come out as it is, or whose marks would read worse
on every drawing of the new motif, is left alone, and `change` says why."""

import json
from pathlib import Path

import numpy as np
from PIL import Image

from flkm.fantasy import cloth as C
from flkm.fantasy import drawings, paint
from flkm.fantasy.colour import as_cloth, hexrgb, lum, shade
from flkm.fantasy.marks import Logos
from flkm.fantasy.plan import SHIRTS, city_slot
from flkm.fantasy.run import Run
from flkm.game import kits

RIDGES = 0.025, None  # the arms' ridge the makers' tapes followed on the first kits, and the cloth's own
SAME = 12  # levels: what two paintings of a shirt may differ by (its colours are kept rounded)
OFF, MIXED = 0.02, 2000  # the most that may differ: share of what the motif covers, texels of the shirt at the end
WORSE = 0.05  # the most cloth that may come too near a mark's colour
# two scraps under the arms: the first kits had them wrong, and what is left of the old motif there must go
UNDER_ARMS = np.s_[1180:1500, 640:775], np.s_[1180:1500, 1273:1408]


class _Same(Run):
    """a run that can only draw the town's motif, with as many throws of the dice"""

    def fresh(self, weights, kind):
        return {"city": 1.0} if kind in ("pr", "bo") else super().fresh(weights, kind)


def slot_of(info: dict) -> str | None:
    """the shirt with the town's motif"""
    return next((s for s in SHIRTS if info.get(s, {}).get("texture") == "city"), None)


def named(motif: dict) -> tuple[str, str]:
    return motif["kind"], motif.get("drawing") or drawings.FIRST


def _accent(team, slot, base, c1):
    """as plan.py chooses it"""
    if slot == "p3":
        acc = np.array([244, 244, 242], np.float32) if lum(base) < 150 else shade(c1, 1.5)
    else:
        acc = as_cloth(hexrgb(team["colours"].get("accent", team["colours"]["secondary"])))
    return c1 if abs(lum(acc) - lum(base)) < 35 or np.abs(acc - base).sum() < 90 else acc


def _planned(team, slot, info, now) -> dict:
    """the shirt's plan (plan.py), from kit.json and its picture"""
    base, c1 = hexrgb(info["base"]), hexrgb(info["c1"])
    opts = dict(team.get("kits", {}).get(slot, {}))
    if slot == city_slot(Run(), team) and not {"recipe", "print"} & set(opts) and "tradition" not in team:
        opts["print"] = "city"
    opts |= {n: info.get(n, 0) for n in ("variant", "print_variant")}
    acc = hexrgb(opts["acc"]) if "acc" in opts else _accent(team, slot, base, c1)
    p = {"base": base, "c1": c1, "acc": acc, "recipe": info["element"], "opts": opts, "from": info.get("theme")}
    return p | paint.leg_colours(now)


def _far(a, b) -> np.ndarray:
    return np.abs(a - b).max(-1) > SAME


class _Again:
    """the shirt painted again, with this motif or that"""

    def __init__(self, team, slot, info, now, logos):
        self.team, self.slot, self.logos = team, slot, logos
        self.plan = _planned(team, slot, info, now)

    def __call__(self, choices, motif=None):
        run = _Same()
        run.plans[self.team["id"], self.slot] = dict(self.plan)
        team = self.team | ({"motif": motif, "motif_was": self.team["motif"]} if motif else {})
        picture, info = paint.compose(run, team, self.slot, self.logos, choices)
        return np.asarray(picture, np.int16), info["collar"]


def _as_it_is(team, slot, info, now, logos):
    """(the painter, its picture, the choices, the collar) with the arms' ridge that comes nearest"""
    found = []
    for ridge in RIDGES if team.get("maker", {}).get("style") else RIDGES[-1:]:
        mine = team if ridge is None else team | {"maker": team["maker"] | {"ridge": ridge}}
        again, choices = _Again(mine, slot, info, now, logos), {}
        picture, collar = again(choices)
        found.append((int((_far(now, picture) & C.SHIRT).sum()), again, picture, choices, collar))
        if found[-1][0] < MIXED:
            break
    return min(found, key=lambda f: f[0])[1:]


def _new(again, choices, motif, was):
    """(picture, collar, motif, how much worse the marks read): the new motif, or the drawing of it that covers them
    least"""
    others = (drawings.FIRST, *drawings.VARIANTS.get(motif["kind"], {}))
    tries = [motif] + [m for n in others if named(m := motif | {"drawing": n}) not in (named(motif), named(was))]
    found, before = [], choices["hidden"] if "hidden" in choices else []
    for m in tries:
        mine = {k: v for k, v in choices.items() if k != "hidden"}
        picture, collar = again(mine, m)
        worse = max((b - a for a, b in zip(before, mine.get("hidden", []))), default=0.0)
        found.append((picture, collar, m, worse))
        if worse <= WORSE:
            break
    return min(found, key=lambda f: f[3])


def change(team: dict, slot: str, info: dict, now: np.ndarray, motif: dict, logos: Logos):
    """(the shirt with the new motif, the motif with the drawing it got, None) or (None, motif, why not)"""
    now = now.astype(np.int16)
    again, old, choices, collar = _as_it_is(team, slot, info, now, logos)
    new, other, motif, worse = _new(again, choices, motif, team["motif"])
    if {collar, other} != {info["collar"]}:
        return None, motif, "another collar"
    changed = (old != new).any(-1)
    if not changed.any():
        return None, motif, "the motif does not show"
    off = float(_far(now, old)[changed].mean())
    shirt = C.SHIRT & ~C.ZONE["shorts"] & ~C.ZONE["socks"]
    arms = np.zeros_like(shirt)
    for box in UNDER_ARMS:
        arms[box] = shirt[box]
    made = np.where((changed | arms & _far(now, old))[..., None], new, now)
    mixed = int((_far(made, new) & shirt).sum())
    if off > OFF or mixed > MIXED:
        return None, motif, f"does not come out as it is ({off:.1%}, {mixed} texels)"
    if worse > WORSE:
        return None, motif, f"the marks would read worse ({worse:.0%})"
    return made.astype(np.uint8), motif, None


def installed(now: np.ndarray, team_id: int, slot: str, folder: Path | None) -> str | None:
    """why the kit in the game is not this picture, or None"""
    found = {k.slot: k for k in kits.folder_kits(team_id, folder, "")} if folder and folder.is_dir() else {}
    if slot not in found:
        return "not in the game"
    small = [
        im.resize((512, 512), Image.BOX) for im in (Image.fromarray(now), found[slot].picture(2048).convert("RGB"))
    ]
    d = np.abs(np.subtract(*(np.asarray(im, float) for im in small))).max(-1)
    wrong = int((d > 40).sum())
    return f"another picture in the game ({wrong})" if wrong > 60 else None


def one(job) -> dict:
    """a team's shirt with its new motif, into out\\<id>\\<slot>.png; what was done or why not"""
    made, out, team, motif, logos, game = job
    row = {"id": team["id"], "name": team["name"], "league": team["league"], "was": team["motif"], "motif": motif}
    file = made / str(team["id"]) / "kit.json"
    info = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    slot = slot_of(info)
    if slot is None or named(motif) == named(team["motif"]):
        return row | {"left": "no shirt with a motif" if slot is None else "the same drawing"}
    row["slot"] = slot
    try:
        with Image.open(file.parent / f"{slot}.png") as im:
            now = np.asarray(im.convert("RGB"))
        if game is not None and (why := installed(now, team["id"], slot, Path(game))):
            return row | {"left": why}
        picture, row["motif"], why = change(team, slot, info[slot], now, motif, logos)
    except Exception as e:  # noqa: BLE001 one team's trouble must not stop the others
        return row | {"left": repr(e)}
    if why:
        return row | {"left": why}
    target = out / str(team["id"]) / f"{slot}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(picture).save(target)
    return row
