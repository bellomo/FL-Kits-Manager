"""The generic shirts of a team that has real ones, as fantasy shirts of the same family: its real sponsors and maker
(shirtmarks.py), its crest, its number fonts; the new shirts' colours are kept apart from the real ones'.

team_of reads the team's real shirts once and gives what paint.py needs: the team as in teams.json, with "todo" (the
shirts to make) and "plans" (the real shirts, as the plans the new ones must differ from)."""

from pathlib import Path

import numpy as np
from PIL import Image

from flkm.fantasy import cloth as C
from flkm.fantasy import shirtmarks
from flkm.fantasy.colour import hexs
from flkm.fantasy.marks import Logos
from flkm.fantasy.paint import CREST_H, CREST_Y, leg_colours
from flkm.fantasy.plan import SHIRTS

LOWEST = CREST_Y + CREST_H / 2 + 22  # the sponsor's top is not above this line: the crest is there


def save(folder: Path, name: str, im: Image.Image) -> str:
    """a cut mark among the logos: in its colours, and as a white shape"""
    white = Image.new("RGBA", im.size, "white")
    white.putalpha(im.getchannel("A"))
    for kind, q in (("color", im), ("mono", white)):
        (folder / kind).mkdir(parents=True, exist_ok=True)
        q.resize((q.width * 2, q.height * 2), Image.LANCZOS).save(folder / kind / f"{name}.png")
    return name


def main_colours(a) -> list[np.ndarray]:
    """the main colours of a real shirt, at most three"""
    c = a[::6, ::6][(C.SHIRT & ~C.ZONE["collar"])[::6, ::6]]
    c = c[c.max(1) > 12]  # the empty black beside some shirts
    out = []
    while len(c) > 60 and len(out) < 3:
        key = (c // 24).astype(int) @ np.array([4096, 64, 1])
        u, n = np.unique(key, return_counts=True)
        m = np.median(c[key == u[n.argmax()]], axis=0)
        near = np.abs(c - m).sum(1) < 110
        out.append((int(near.sum()), m))
        c = c[~near]
    seen = sum(n for n, _ in out)
    return [m for i, (n, m) in enumerate(out) if i == 0 or n > 0.06 * seen] or [np.zeros(3, np.float32)]


def _plans(real, todo) -> dict[str, dict]:
    plans = {}
    for s, v in real.items():
        c = main_colours(v["img"])
        plans[s] = {"base": c[0], "c1": c[min(1, len(c) - 1)], "recipe": "clean", **leg_colours(v["img"])}
        v["colours"] = c
    for s in SHIRTS:  # a shirt the team does not have, and that is not to be made: as its first one
        if s not in todo and s not in real:
            plans[s] = plans[min(real)]
    return plans


def plans_beside(folder, todo) -> dict[str, dict]:
    """the shirts of the folder that are not made again, as the plans the new ones must differ from; {} without any"""
    there = {s: shirtmarks.texture_of(folder, s) for s in SHIRTS if s not in todo}
    worn = {s: {"img": np.array(im, np.float32)} for s, im in there.items() if im}
    return _plans(worn, todo) if worn else {}


def _club_colours(real) -> dict[str, str]:
    """three colours that stand apart, the home shirt's first; white and black when there are not as many"""
    seen = [c for s in sorted(real) for c in real[s]["colours"]]
    chosen = seen[:1]
    for c in seen[1:]:
        if all(np.abs(c - q).sum() > 110 for q in chosen):
            chosen.append(c)
    chosen = (chosen + [np.array([245.0] * 3), np.array([20.0] * 3)])[:3]
    return dict(zip(("primary", "secondary", "accent"), map(hexs, chosen)))


def _score(mark, slot) -> float:
    """lower is better: the home shirt's own mark, unless another is much cleaner"""
    return mark.get("score", mark["rough"] + 0.012 * mark["stray"]) + 0.12 * (slot != "p1")


def _mark_of(have, kind, hand, team_id, folder):
    """(the mark as teams.json says it, slot) of the best of a team's cut sponsors, or None"""
    by_eye = hand.get(kind) or (kind == "sponsor" and hand.get("box"))
    score = {s: _score(m, s) for s, m in have.items()}
    s = by_eye if by_eye in have else min(have, key=score.get)
    if kind == "sponsor" and score[s] > 0.645 and not any(hand.get(q) for q in ("box", "keep", "sponsor")):
        return None  # what is left at that point is cloth, in nearly every team looked at
    near = [q for q in have if q == s or not by_eye and score[q] < min(score[s] + 0.13, 0.6)]
    names = {q: save(folder, f"rm_{team_id}_{kind}_{q}", have[q]["im"]) for q in near}
    if have[s]["one"]:
        return {"logo": names[s], "mode": "mono"}, s
    alike = all(have[q]["one"] for q in near)
    return {"logo": names[s], "mode": "color", "variants": [names[s]] if alike else list(names.values())}, s


def _from_hand(hand, logos: Logos) -> dict | None:
    """the same sponsor cut cleaner from another team, or its true logo, or its name in letters"""
    if hand.get("text"):
        mark = {"text": hand["text"]}
    else:
        same = [hand["same"]] if isinstance(hand.get("same"), str) else hand.get("same") or []
        same = [n for n in same if logos.file(n) and logos.file(n, "color")]
        if not same:
            return None
        mark = {"logo": same[0], "mode": "mono"} if hand.get("one") else {"logo": same[0], "mode": "color"}
        if not hand.get("one"):
            mark["variants"] = same
    x0, y0, x1, y1 = (10 * q for q in hand["rect"])
    return mark | {"box": [x1 - x0, y1 - y0, int(max((y0 + y1) / 2 + 1190, LOWEST + (y1 - y0) / 2))]}


def _maker(real, hand, team_id, logos: Logos, folder) -> dict | None:
    if hand.get("logo") == "-":  # what was cut there is no maker
        return None
    if hand.get("logo") and logos.file(hand["logo"]):  # read by eye on the real shirt
        return {"logo": hand["logo"], "text": "", "brand": shirtmarks.KNOWN.get(hand["logo"])}
    have = {s: v["maker"] for s, v in real.items() if v["maker"]}
    if not have:
        return None
    known = {s: shirtmarks.known_maker(m["im"], logos) for s, m in have.items()}
    s = max(have, key=lambda s: (known[s][2] > 0.6, known[s][2] if known[s][2] > 0.6 else -have[s]["rough"]))
    if known[s][2] <= 0.6 and "p1" in have and have["p1"]["rough"] < 0.35:
        s = "p1"
    s = hand["maker"] if hand.get("maker") in have else s
    name, brand, like = known[s]
    if like > 0.6 and not hand.get("logo"):  # named by hand, its file not there: no other maker
        return {"logo": name, "text": brand, "brand": brand}
    return {"logo": save(folder, f"rm_{team_id}_maker", have[s]["im"]), "text": "", "brand": None}


def team_of(team: dict, folder, todo, hand: dict, logos: Logos, marks_folder: Path) -> dict | None:
    """The team (id, name, league, crest...) with what its real shirts in folder say: colours, maker, sponsors, plans;
    None when it has no real shirt. The cut marks go to marks_folder; logos looks there too."""
    real = shirtmarks.of_team(folder, [s for s in SHIRTS if s not in todo], hand)
    if not real:
        return None
    for v in real.values():
        if hand.get("mono") and v["sponsor"]:  # its colours are letters of one name: one ink on every cloth
            v["sponsor"]["one"] = True
        if hand.get("none"):
            v["sponsor"] = None
        if hand.get("noback"):  # what was cut there is no mark
            v["back"] = None
    t = dict(team, todo=sorted(todo, key=lambda s: (s[0] == "g", s)), brand_info={}, plans=_plans(real, todo))
    t["colours"] = _club_colours(real)
    for kind, key in (("sponsor", "sponsor"), ("back", "back_sponsor")):
        have = {s: v[kind] for s, v in real.items() if v[kind]}
        found = _mark_of(have, kind, hand, team["id"], marks_folder) if have else None
        if found:
            t[key], s = found
            t["brand_info"][key] = {"name": "", "from": f"{s}, score {_score(have[s], s):.2f}"}
            if kind == "sponsor":
                w, h = have[s]["im"].size
                t[key]["box"] = [w, h, int(max(have[s]["y"], LOWEST + h / 2))]
    if hand.get("same") or hand.get("text"):
        mark = _from_hand(hand, logos)
        if mark:
            t["sponsor"] = mark
            t["brand_info"]["sponsor"] = {"name": hand.get("text", ""), "from": "corrections"}
    if hand.get("y") and t.get("sponsor"):
        t["sponsor"]["box"][2] = hand["y"]
    if hand.get("kits"):
        t["kits"] = hand["kits"]
    maker = _maker(real, hand, team["id"], logos, marks_folder)
    return t | ({"maker": maker} if maker else {})
