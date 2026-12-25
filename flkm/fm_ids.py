"""Which Football Manager club each team of the game is: a table of pairs (team id, FM id), so that the images of FM
packs, which name clubs by their id, find their team.

The clubs come from tables of the user's (TSV: country, comp, league, fm_id, name; comp tells two leagues of the same
name apart). In each country:
1. a game league is linked to the FM league with most names in common;
2. names are paired inside linked leagues, the most alike first;
3. then in the whole country, with a higher bar (promoted and relegated teams);
4. then the one team left on both sides of a linked league.
A pair is "sure" when the names are nearly the same, else "check": to be looked at. The user's decisions win: a review
table (fl_id, fm_id, decision: ok or no, valid for that pair only) and a table of pairs made by hand.
"""

import csv
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import astuple, dataclass
from difflib import SequenceMatcher
from pathlib import Path

from flkm.catalog import NATIONAL_TEAM
from flkm.photokit import PhotoKitError

COLUMNS = ("fl_id", "fl_name", "country", "fm_id", "fm_name", "status", "how")
LINK = 0.85  # names this alike link their leagues, and are sure in linked leagues
IN_LEAGUE, IN_COUNTRY, SURE_IN_COUNTRY = 0.6, 0.8, 0.95
_LETTERS = str.maketrans({"đ": "dj", "Đ": "Dj", "ø": "o", "ß": "ss"})
# words that say "club", not which one
_CLUB = set(
    "fk fc nk hnk gnk ofk sk sc se ac cf cd ca club klub fudbalski football futbol futebol sport sportski sv sd ud afc "
    "the de del la 1".split()
)
_RESERVES = set("ii b u19 u21 u23 reserves jong 2 under sub academy".split())


@dataclass(frozen=True)
class Club:
    fm_id: str
    name: str
    country: str
    comp: str
    league: str


@dataclass(frozen=True)
class Pair:
    team_id: int
    name: str
    country: str
    fm_id: str
    fm_name: str
    status: str  # sure, or check
    how: str


def words(name: str) -> list[str]:
    text = unicodedata.normalize("NFKD", name.translate(_LETTERS)).encode("ascii", "ignore").decode().lower()
    return [w for w in re.findall(r"[a-z0-9]+", text.replace(".", "")) if w not in _CLUB]


def score(a: str, b: str) -> float:
    """how alike two club names are, 0 to 1.01; a reserve team is not its first team"""
    a, b = words(a), words(b)
    if not a or not b:
        return 0
    alike = SequenceMatcher(None, " ".join(a), " ".join(b)).ratio()
    a, b = set(a), set(b)
    long_a, long_b = ({w for w in s if len(w) > 2} or s for s in (a, b))
    shared = max(len(a & b) / min(len(a), len(b)), len(long_a & long_b) / min(len(long_a), len(long_b)))
    value = max(alike, shared * 0.95) + alike / 100
    return value / 2 if bool(a & _RESERVES) != bool(b & _RESERVES) else value


def _pair_country(teams: list, clubs: dict[str, Club]) -> dict[int, tuple[str, float, str]]:
    """team id -> (FM id, score, how) in one country"""
    scores = {(t.id, f): score(t.name, c.name) for t in teams for f, c in clubs.items()}
    league = {t.id: t.league for t in teams}
    votes = Counter((league[t], clubs[f].comp) for (t, f), s in scores.items() if s >= LINK)
    link: dict[str, str] = {}
    for (name, comp), _ in votes.most_common():
        if name not in link and comp not in link.values():
            link[name] = comp
    out, used = {}, set()
    for how, bar in (("league", IN_LEAGUE), ("country", IN_COUNTRY)):
        for s, t, f in sorted(((s, t, f) for (t, f), s in scores.items() if s >= bar), reverse=True):
            if t in out or f in used or (how == "league" and clubs[f].comp != link.get(league[t])):
                continue
            out[t] = (f, s, how)
            used.add(f)
    for name, comp in link.items():
        lone = [t for t in league if league[t] == name and t not in out]
        left = [f for f, c in clubs.items() if c.comp == comp and f not in used]
        if len(lone) == len(left) == 1:
            out[lone[0]] = (left[0], scores[lone[0], left[0]], "left")
            used.add(left[0])
    return out


def in_a_league(team) -> bool:
    return bool(team.league) and team.league != NATIONAL_TEAM


def _sure(s: float, how: str) -> bool:
    return (how == "league" and s >= LINK) or (how == "country" and s >= SURE_IN_COUNTRY)


def pair(teams: list, clubs: list[Club]) -> list[Pair]:
    """the teams (catalog.Team; national teams and teams in no league left out) with a club found, by id"""
    of_country, fm = defaultdict(list), defaultdict(dict)
    for t in teams:
        if in_a_league(t):
            of_country[t.country].append(t)
    for c in clubs:
        fm[c.country].setdefault(c.fm_id, c)
    out = []
    for country, some in of_country.items():
        names = {t.id: t.name.strip() for t in some}
        for t, (f, s, how) in _pair_country(some, fm[country]).items():
            c = fm[country][f]
            status = "sure" if _sure(s, how) else "check"
            out.append(Pair(t, names[t], country, f, c.name, status, f"{how} {s:.2f} | {c.league}"))
    return sorted(out, key=lambda p: p.team_id)


def decided(pairs: list[Pair], review: dict[tuple[int, str], str], manual: list[Pair]) -> list[Pair]:
    """the pairs with the user's decisions: ok makes a pair sure, no drops it, a pair made by hand takes its place"""
    out = {}
    for p in pairs:
        decision = review.get((p.team_id, p.fm_id))
        if decision == "ok":
            p = Pair(*astuple(p)[:5], "sure", f"{p.how} | reviewed")
        if decision != "no":
            out[p.team_id] = p
    out |= {p.team_id: p for p in manual}
    return [out[t] for t in sorted(out)]


def read_tsv(path, columns) -> list[dict[str, str]]:
    """the rows of a table of the user's; raises PhotoKitError when it has not got the columns"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        lost = [c for c in columns if c not in (reader.fieldnames or [])]
        if lost:
            raise PhotoKitError(f"{Path(path).name}: no column {', '.join(lost)}")
        return list(reader)


def write_tsv(path, columns, rows) -> None:
    lines = ["\t".join(columns), *("\t".join(map(str, r)) for r in rows)]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_clubs(paths) -> list[Club]:
    """the clubs of several tables; one told twice in a country counts as the first says"""
    out = {}
    for path in paths:
        for r in read_tsv(path, ("country", "comp", "league", "fm_id", "name")):
            out.setdefault(
                (r["country"], r["fm_id"]), Club(r["fm_id"], r["name"], r["country"], r["comp"], r["league"])
            )
    return list(out.values())


def read_review(path) -> dict[tuple[int, str], str]:
    return {(int(r["fl_id"]), r["fm_id"]): r["decision"] for r in read_tsv(path, ("fl_id", "fm_id", "decision"))}


def read_table(path) -> list[Pair]:
    return [Pair(int(r["fl_id"]), *(r[c] for c in COLUMNS[1:])) for r in read_tsv(path, COLUMNS)]


def write_table(path, pairs: list[Pair]) -> None:
    write_tsv(path, COLUMNS, map(astuple, pairs))
