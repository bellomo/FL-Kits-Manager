"""What a team's town is known for, and so the motif of its shirts: {"kind": a motif (motifs.CITY) or a print
(prints.PRINTS), "why": "Castle of San Felipe, 3 km from Cartagena", "town"}.

From the club's own name when it says a trade (Rudar = miner), then what stands within 20 km of the town, the better
known and nearer the likelier, then its river or sea; with no known town, what the whole country is known for. A motif
already used in the league comes back seldom."""

import math
import re

import numpy as np

from flkm.fantasy.tables import region_of, table
from flkm.fantasy.web import Web, WebError, km, norm

NOT_ON_A_SHIRT = re.compile(
    r"internment|concentration|\bcamp\b|extermination|genocide|massacre|prison|\bjail|cemetery|slave|crematori|"
    r"execution|killing",
    re.I,
)


def words_of(name: str) -> list[str]:
    """the words of a club's name that may be its town"""
    common = table("brands")["club_words"].split()
    return [w for w in norm(name).split() if w not in common and not w.isdigit()]


def town_of(web: Web, team_name: str, iso) -> dict | None:
    """{"name", "coord", "pop"}: where the team plays, from its country's clubs, else the biggest town its name names"""
    name, core = norm(team_name), words_of(team_name)
    for names, place, lat, lon in web.optional(web.clubs, iso):
        if name in names or (core and any(words_of(x) == core for x in names)):
            return {"name": norm(place), "coord": (lat, lon), "pop": None}
    towns = {p[0]: p for p in web.optional(web.places, iso)}
    words = name.split()
    for k in (3, 2, 1):  # "Santa Cruz" before "Santa"
        found = [towns.get(" ".join(words[i : i + k])) for i in range(len(words) - k + 1)]
        found = [t for t in found if t and len(t[0]) >= 4 and (k > 1 or t[0] in core)]
        if found:
            best = max(found, key=lambda t: t[1])
            return {"name": best[0], "coord": (best[2], best[3]), "pop": best[1]}
    return None


def _near(web, iso, town, add) -> None:
    where, close = town["name"].title(), 0
    kinds, muslim = table("brands")["sights"], table("brands")["muslim_regions"].split()
    for label, kind, links, lat, lon in web.optional(web.sights, iso):
        if NOT_ON_A_SHIRT.search(label or ""):
            continue
        d = km((lat, lon), town["coord"])
        weight = kinds[kind]["weight"] * math.log(1 + links) / (1 + d / 8)
        if kind == "domes" and region_of().get(iso) not in muslim:
            weight *= 0.2
        close += d < 10
        if d < 20 or (d < 70 and links > 3):  # further away only what is known
            add(kind, weight, f"{label or kind}, {d:.0f} km from {where}")
    for label, kind, lat, lon in web.optional(web.waters, iso):
        if km((lat, lon), town["coord"]) < 6:
            motif = "sea" if re.search(r"sea|ocean|gulf|bay|strait", kind) else "fishes" if "lake" in kind else "river"
            add(motif, 1.6, f"{label}, on which {where} stands")
    if (town["pop"] or 0) > 1.5e6 and close > 5:  # a real city, not a province of that name
        add("towers", 1.5, f"{where}, a city of {town['pop'] / 1e6:.1f} million")


def motif(web: Web, name: str, iso, used: dict) -> dict:
    """used: {motif: how many teams of the league have it already}, kept up to date here"""
    r = np.random.default_rng([sum(map(ord, name)), 5])
    found: dict[str, tuple] = {}

    def add(kind, weight, why):
        if weight > found.get(kind, (0,))[0]:
            found[kind] = (weight, why)

    for pattern, kind in table("brands")["club_names"]:
        if re.search(pattern, name, re.I):
            add(kind, 8, "the club's name")
    try:
        town = town_of(web, name, iso) if iso in web.countries() else None
    except WebError:
        town = None
    if town:
        _near(web, iso, town, add)
    where = town["name"].title() if town else None
    if not found:
        for kind in table("brands")["land"].get(region_of().get(iso), "waves tiles").split():
            add(kind, 1, "typical of the country" + (f" ({where})" if where else ""))
    kinds = list(found)
    p = np.array([found[k][0] ** 1.5 * 0.35 ** used.get(k, 0) for k in kinds])
    kind = kinds[r.choice(len(kinds), p=p / p.sum())]
    used[kind] = used.get(kind, 0) + 1
    return {"kind": kind, "why": found[kind][1], "town": where}
