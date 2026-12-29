"""The team catalog of the installed game: the teams of the active Team.bin with their league, country and federation.
All of it from the game's own tables, Mod Studio's or not: the comments of the kitserver map and Mod Studio's own files
are not read. Read only.

- League: the team's domestic league in CompetitionEntry.bin, with the name the game shows for it, in
  CompetitionRegulation.bin; without one, a name made from its code (ITALY_D1_LEAGUE -> Italy D1), else the code.
- Country: Team.bin has the country of every team. A competition has a number for its country (its region), and the
  country is the one most teams of its leagues have; a team in a league goes with the league (Montréal in the MLS: USA).
- A team in no league named after its country is a national team: "National team" is its league.
- The made-up teams of the game (Classics, ML Default...) have no country.
- Federation: the confederation of the country in Country.bin.
"""

import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from flkm.game import kitmap, kits, pesdb
from flkm.game.files import GameFiles

PESDB = "common/etc/pesdb/"
NATIONAL_TEAM = "National team"  # the league shown for a national team (in no league, named after its country)
TEAM_BIN = PESDB + "Team.bin"
# national teams whose name is not the country's name in Country.bin
_NATIONAL_ALIASES = {"United States": "USA", "South Korea": "REPUBLIC OF KOREA", "North Korea": "KOREA DPR"}
# the game's made-up teams: Classics, ML Default (Europe, Latin America, Asia), The Old Boys, World Selection. Team.bin
# gives them a country as to any other team, and nothing in it tells them apart
_MADE_UP = {*range(900, 911), 140, 2469, 2696, 4971, 5129}
_LOWER = {"AND", "OF", "THE"}
_UPPER = {"DPR", "DR", "USA", "UAE", "FYR"}


@dataclass(frozen=True)
class Team:
    id: int
    name: str
    abbr: str
    league: str | None
    country: str | None
    federation: str | None


def _fold(text: str) -> str:
    """lower case without accents, for searching and matching"""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


def pretty_country(name: str) -> str:
    """the game's upper case country name in title case: TURKS AND CAICOS IS. -> Turks and Caicos Is."""

    def word(w: str) -> str:
        if w in _LOWER:
            return w.lower()
        if w in _UPPER:
            return w
        return "-".join("d'" + p[2:].capitalize() if p.startswith("D'") else p.capitalize() for p in w.split("-"))

    return " ".join(word(w) for w in name.split())


def _sorted(groups: dict) -> dict:
    """by name, None last"""
    return dict(sorted(groups.items(), key=lambda kv: (kv[0] is None, _fold(kv[0] or ""))))


@dataclass(frozen=True)
class Competition:
    id: int
    code: str  # the game's code name, e.g. ITALY_D1_CUP
    name: str  # as the game shows it (a league as the team list names it), else the code
    country: str | None
    federation: str | None


class Catalog:
    def __init__(
        self,
        game_files: GameFiles,
        kit_map: kitmap.KitMap,
        teams: list[Team],
        competitions: list[Competition] | None = None,
    ):
        self.files = game_files
        self.kit_map = kit_map
        self.teams = teams
        self.competitions = competitions or []
        self._by_id = {t.id: t for t in teams}
        self._comps = {c.id: c for c in self.competitions}

    def competition(self, comp_id: int) -> Competition | None:
        return self._comps.get(comp_id)

    def competitions_by_federation(self) -> dict[str | None, dict[str | None, list[Competition]]]:
        """federation -> country -> competitions sorted by name; names sorted with None last"""
        groups: dict = {}
        for c in sorted(self.competitions, key=lambda c: _fold(c.name)):
            groups.setdefault(c.federation, {}).setdefault(c.country, []).append(c)
        return _sorted({f: _sorted(cs) for f, cs in groups.items()})

    def search_competitions(self, text: str) -> list[Competition]:
        q = _fold(text.strip())
        if not q:
            return self.competitions
        return [c for c in self.competitions if q in _fold(c.name) or q in _fold(c.code) or q == str(c.id)]

    def get(self, team_id: int) -> Team | None:
        return self._by_id.get(team_id)

    def _by_name(self) -> list[Team]:
        return sorted(self.teams, key=lambda t: _fold(t.name))

    def by_league(self) -> dict[str | None, list[Team]]:
        """leagues by name, teams without a league last; teams sorted by name"""
        groups: dict[str | None, list[Team]] = {}
        for t in self._by_name():
            groups.setdefault(t.league, []).append(t)
        return _sorted(groups)

    def by_federation(
        self, teams: list[Team] | None = None
    ) -> dict[str | None, dict[str | None, dict[str | None, list[Team]]]]:
        """federation -> country -> league -> teams (all, or the given ones, e.g. found by search); names sorted with
        None last, teams sorted by name"""
        groups: dict = {}
        for t in sorted(self.teams if teams is None else teams, key=lambda t: _fold(t.name)):
            groups.setdefault(t.federation, {}).setdefault(t.country, {}).setdefault(t.league, []).append(t)
        return _sorted({f: _sorted({c: _sorted(leagues) for c, leagues in cs.items()}) for f, cs in groups.items()})

    def search(self, text: str, groups: bool = False) -> list[Team]:
        """the teams by name or id; groups: also by the name of their league or country"""
        q = _fold(text.strip())
        if not q:
            return self.teams

        def found(t: Team) -> bool:
            names = (t.name, t.league, t.country) if groups else (t.name,)
            return q == str(t.id) or any(q in _fold(n) for n in names if n)

        return [t for t in self.teams if found(t)]

    def drawn_kits(self, team_id: int) -> bool:
        """the kits the game uses for the team were drawn by Mod Studio (map.txt), not real ones"""
        entry = self.kit_map.entries.get(team_id) if self.kit_map else None
        return bool(entry and entry.drawn)

    def kits(self, team_id: int) -> list[kits.Kit]:
        return kits.team_kits(team_id, self.kit_map, self.files)


def _table(gf: GameFiles, name: str, reader):
    found = gf.find(PESDB + name)
    return reader(found.read()) if found else []


def load(game_dir: Path) -> Catalog:
    gf = GameFiles(game_dir)
    km = kitmap.load(gf.sider_folder / "content" / "kits" / "map.txt")
    base = _table(gf, "Team.bin", pesdb.teams)
    comps = {c.id: c for c in _table(gf, "Competition.bin", pesdb.competitions)}
    countries = {c.key: c for c in _table(gf, "Country.bin", pesdb.countries)}
    records: dict[int, list[pesdb.Regulation]] = {}
    for r in _table(gf, "CompetitionRegulation.bin", pesdb.regulations):
        records.setdefault(r.competition_id, []).append(r)
    league_of: dict[int, pesdb.Competition] = {}
    for e in _table(gf, "CompetitionEntry.bin", pesdb.competition_entries):
        if e.competition_id in comps and comps[e.competition_id].is_league:
            league_of.setdefault(e.team_id, comps[e.competition_id])

    votes: dict[int, Counter] = {}
    for t in base:
        if t.id in league_of and t.country in countries:
            votes.setdefault(league_of[t.id].region, Counter())[t.country] += 1
    country_of = {region: countries[v.most_common(1)[0][0]] for region, v in votes.items()}

    def shown(comp: pesdb.Competition) -> str:
        """the name of the record with the competition's code, else of its first stage (ITALY_D1_LEAGUE_SPLIT_TOTAL...),
        else of the first one (Mod Studio's have no code)"""
        found = records.get(comp.id)
        if found:
            return min(found, key=lambda r: (r.code != comp.name, not r.code.startswith(comp.name + "_"))).name
        country = country_of.get(comp.region)
        return f"{pretty_country(country.name)} D{comp.division}" if country and comp.division else comp.name

    def place(country: pesdb.Country | None) -> tuple[str | None, str | None]:
        """the country's name and federation"""
        return (pretty_country(country.name), country.federation) if country else (None, None)

    names = {c.id: shown(c) for c in comps.values()}
    competitions = [Competition(c.id, c.name, names[c.id], *place(country_of.get(c.region))) for c in comps.values()]
    teams = []
    for t in base:
        if t.id in league_of:
            league, country = names[league_of[t.id].id], country_of.get(league_of[t.id].region)
        else:
            country = None if t.id in _MADE_UP else countries.get(t.country)
            national = country and _fold(_NATIONAL_ALIASES.get(t.name, t.name)) == _fold(country.name)
            league = NATIONAL_TEAM if national else None
        teams.append(Team(t.id, t.name, t.abbr, league, *place(country)))
    return Catalog(gf, km, teams, competitions)
