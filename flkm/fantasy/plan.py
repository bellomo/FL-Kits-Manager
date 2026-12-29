"""What a team's fantasy kit will be before it is painted: colours, recipe, shorts and socks.

A plan looks at the club's other kits: the away kit contrasts with the home one (light against dark, shorts and socks
too), the third has a theme of its own in colours the club does not wear, the goalkeeper's colours clash with none of
the three; his second kit is the first in other colours. A team may fix things in its json: "tradition"
(recipes.FAMILY), "kits": {"p1": {"recipe", "print", "collar", "base", "c1", "acc"}}. "todo" (the
generic shirts of a team that has real ones, coherent.py) keeps to the recipes that suit a real, large sponsor."""

import numpy as np

from flkm.fantasy.colour import (
    BLACK,
    WHITE,
    as_cloth,
    away_pair,
    cdist,
    contrast,
    dull,
    far,
    hexrgb,
    keeper_pair,
    lum,
    shade,
    third_pair,
)
from flkm.fantasy.recipes import CALM, CITY_RECIPES, CROSSING, FAMILY, KEEPER_W, RECIPES, W
from flkm.fantasy.run import pick

SHIRTS = ("p1", "p2", "p3")
KEEPERS = ("g1", "g2")
KITS = SHIRTS + KEEPERS
TWIN = 5 / 6  # a goalkeeper's two kits of one design: how often, on the 426 real teams in the game that have both
REAL = 0.7  # away shirts in the colours of a real one; the others in the club's that is farthest from the home shirt
# recipes that cover much of the shirt with the second colour: not away when that is the home shirt's colour
COVERING = """art_all art_body diagonal_all halves_print stripes_fade stripes_torn hoops_soft hoops_shrink v_yoke yoke
    grade_top glow_sides spotlight raglan chevrons_all wedges deep_v stripes_hatched""".split()
# shorts and socks as real kits pair them: all in one colour, other shorts, both other, neutral shorts, other socks
PAIRS = {
    "p1": (5, 2, 1.8, 0.7, 0.6),
    "p2": (7, 1.1, 0.8, 0.3, 0.6),
    "p3": (5.8, 1, 2.6, 0.3, 0.2),
    "g1": (8, 1.2, 0.5, 0, 0.3),
    "g2": (8, 1.2, 0.5, 0, 0.3),
}


def number(slot: str) -> int:
    """the slot's number in the dice: p1 1, p2 2, p3 3, g1 11, g2 12"""
    return int(slot[1:]) + 10 * (slot[0] == "g")


def city_slot(run, team) -> str | None:
    """the shirt that carries the motif of the team's town (cities.py); the others may still get it by chance"""
    if not team.get("motif", {}).get("why"):
        return None
    return ("p1", "p1", "p2", "p3", "p3")[run.rng({"id": team["id"]}, 41).integers(5)]


def plan(run, team, slot, r=None) -> dict:
    """{"base", "c1", "acc", "recipe", "opts", "from", "shorts", "socks", "pair" (which of PAIRS), "twin" (of the kit
    of that slot, or None)}, made once per run"""
    key = (team["id"], slot)
    if key not in run.plans:
        run.plans[key] = _plan(run, team, slot, r or run.rng(team, number(slot)))
    return run.plans[key]


def _plan(run, team, slot, r) -> dict:
    col = team["colours"]
    club = [hexrgb(col["primary"]), hexrgb(col["secondary"]), hexrgb(col.get("accent", col["secondary"]))]
    own = [as_cloth(c) for c in club]
    fixed = dict(team.get("kits", {}).get(slot, {}))
    twin = "g1" if slot == "g2" and _twins(run, team, fixed) else None
    make = {"p1": _home, "p2": _away, "p3": _third, "g1": _keeper, "g2": _second_keeper}[slot]
    base, c1, acc, w, source = make(run, team, r, club, own, fixed)
    base, c1, acc = (hexrgb(fixed[n]) if n in fixed else v for n, v in (("base", base), ("c1", c1), ("acc", acc)))
    if abs(lum(acc) - lum(base)) < 35 or np.abs(acc - base).sum() < 90:
        acc = c1
    if slot == city_slot(run, team) and not {"recipe", "print"} & set(fixed) and "tradition" not in team:
        fixed["print"] = "city"  # this shirt is about the town: a recipe that shows the print well
        w = {n: CITY_RECIPES[n] * (v > 0) for n, v in w.items() if n in CITY_RECIPES}
    if team.get("plans"):
        coloured = team.get("sponsor", {}).get("mode") == "color"
        w = {n: v for n, v in w.items() if n not in CROSSING and (n in CALM or not coloured)}
    p = {"base": base, "c1": c1, "acc": acc, "from": source, "twin": twin}
    before = [plan(run, team, s) for s in KITS[: KITS.index(slot)]]
    if twin:
        first = before[-1]
        p |= {"recipe": first["recipe"], "opts": first.get("made", {}) | fixed, "pair": first["pair"]}
        p["shorts"], p["socks"] = _pairs(base, c1)[p["pair"]]
        return p
    recipe = fixed.get("recipe") or pick(r, run.fresh({n: v for n, v in w.items() if v > 0}, "rc"))
    run.count("rc", recipe)
    p |= {"recipe": recipe, "opts": fixed}
    p["pair"], p["shorts"], p["socks"] = legs(p, before, slot, r)
    return p


def _twins(run, team, fixed) -> bool:
    return not {"recipe", "print"} & set(fixed) and run.rng(team, number("g2"), 1).random() < TWIN


def _home(run, team, r, club, own, fixed):
    base, c1, acc = own
    if np.abs(base - c1).sum() < 90:
        c1 = acc if np.abs(acc - base).sum() > 90 else hexrgb(contrast(base))
    return base, c1, acc, {n: W[n][0] for n in FAMILY.get(team.get("tradition"), RECIPES)}, None


def _away(run, team, r, club, own, fixed):
    home = plan(run, team, "p1")
    shown = [home["base"]] + ([home["c1"]] if W[home["recipe"]][1] == 0 else [])
    neutral = [as_cloth(hexrgb(c)) for c in ("#f5f5f3", "#ece6d6", "#15171b", "#1a2240")]
    cands = neutral + [c for c in own if not dull(c)]
    score = [
        min(cdist(c, h) for h in shown) + (25 if i > 3 else 0) - (12 if i == 1 else 0) for i, c in enumerate(cands)
    ]
    top = [i for i in np.argsort(score)[::-1][:3] if score[i] >= max(score) - 14]
    base = cands[top[r.integers(len(top))]]
    shows = max(own, key=lambda c: abs(lum(c) - lum(base)))
    c1 = next((c for c in own if abs(lum(c) - lum(base)) > 60 and far(c, [base], 100)), shows)
    if abs(lum(c1) - lum(base)) < 45:
        c1 = hexrgb(contrast(base))
    source = None
    if "base" not in fixed and r.random() < REAL:
        base, c1, source = away_pair(run, r, own, shown) or (base, c1, None)
    w = {n: v[1] for n, v in W.items()}
    if min(cdist(c1, h) for h in shown) < 60:  # the home colour may trim the away shirt, not cover half of it
        w |= dict.fromkeys(COVERING, 0)
    return base, c1, own[2], w | {home["recipe"]: 0}, source


def _third(run, team, r, club, own, fixed):
    home, away = plan(run, team, "p1"), plan(run, team, "p2")
    base, c1, source = third_pair(run, r, club + [home["base"], away["base"]])
    acc = np.array([244, 244, 242], np.float32) if lum(base) < 150 else shade(c1, 1.5)
    w = {n: v[2] for n, v in W.items()} | {away["recipe"]: 0, home["recipe"]: 0}
    return base, c1, acc, w, source


def _keeper(run, team, r, club, own, fixed, before=()):
    worn = [plan(run, team, s) for s in SHIRTS]
    others = [(q["base"], 1) for q in worn] + [(q["c1"], 0.55) for q in worn]
    worn += (keepers := [plan(run, team, s) for s in before])
    others += [(q["base"], 1) for q in keepers]
    base, c1 = keeper_pair(run, r, others, no_brown=bool(team.get("plans")))
    acc = as_cloth(WHITE) if lum(base) < 150 else as_cloth(BLACK)
    return base, c1, acc, KEEPER_W | dict.fromkeys([q["recipe"] for q in worn], 0), None


def _second_keeper(*args):
    return _keeper(*args, before=("g1",))


def _pairs(b, c) -> list[tuple]:
    """(shorts, socks) for a shirt of those colours, in the order of PAIRS"""
    neutral = as_cloth(WHITE) if lum(b) < 140 else as_cloth(BLACK)
    return [(b, b), (c, b), (c, c), (neutral, b), (b, c)]


def legs(p, before, slot, r):
    """(which pair, shorts, socks) as real kits pair them, kept apart from the club's other kits"""
    pairs = _pairs(p["base"], p["c1"])
    w = np.array(PAIRS[slot], float)
    for i, pair in enumerate(pairs):
        for q in before:
            for v, o in zip(pair, (q["shorts"], q["socks"])):
                if cdist(v, o) < 95:
                    w[i] *= 0.003
    n = int(r.choice(len(pairs), p=w / w.sum()))
    return n, *pairs[n]
