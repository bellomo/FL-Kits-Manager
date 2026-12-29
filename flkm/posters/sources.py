r"""Where the kits of the posters come from: the game, or the folder of a kit pack.

- Game: the kits every team wears now, whatever they are (kitserver folders, livecpk, CPKs).
- Folder: every folder with kits in it (`p1`, `p2`, ... with a texture) is a team, `<country>\<league>\<team>` (or
  `<league>\<team>`, or only `<team>`). Names are matched with the game's, for the exact spelling, the id and the
  league's logo; a team the game does not have takes its name from the folder and its id from the pack's `map*.txt`.
  leagues made of teams of several folders can be named in a list, a JSON file: `{"<country> - <league>": [[<team id>,
  "<name>", "<folder>"], ...]}`, the folders inside the pack's or beside it.

Both give: leagues (country, league) -> teams; nationals; kits(team); emblem(country, league); fantasy(country,
league): every kit of every team of the league is an invented one."""

import json
import re
from pathlib import Path, PureWindowsPath

from flkm import catalog
from flkm.catalog import NATIONAL_TEAM, Catalog, Team
from flkm.fantasy import install
from flkm.game import kitmap, kits, logos
from flkm.game.kits import Kit
from flkm.posters import PosterError, nations

Key = tuple[str, str]  # country, league
NATIONS, OTHER = "National teams", "Other teams"  # the teams of no league
_SLOT = re.compile(r"[pg]\d+")
_TEXTURE = re.compile(r"u(\d+)[pg]\d+\.ftex", re.IGNORECASE)


def same(text: str) -> str:
    """for comparing names: no capitals, no accents"""
    return catalog._fold(text)


def players(found: list[Kit]) -> list[Kit]:
    """the first three kits that are not a goalkeeper's"""
    return [k for k in found if k.slot[0] == "p"][:3]


def _by_league(teams) -> dict[Key, list[Team]]:
    out: dict[Key, list[Team]] = {}
    for t in sorted(teams, key=lambda t: same(t.name)):
        if t.league and t.league != NATIONAL_TEAM:
            out.setdefault((t.country or "", t.league), []).append(t)
    return dict(sorted(out.items()))


def part(n: int, whole: int) -> str:
    """for the name of the file: only n teams of a league that has more"""
    return f" - {n} team{'' if n == 1 else 's'}" if n < whole else ""


class Game:
    def __init__(self, cat: Catalog):
        self.cat, self.files, self.name = cat, cat.files, "Football Life 2027"
        self.leagues = _by_league(t for t in cat.teams if t.country)
        self.nationals = [t for t in cat.teams if t.league == NATIONAL_TEAM]
        placed = {t.id for v in self.leagues.values() for t in v} | {t.id for t in self.nationals}
        self.others = [t for t in cat.teams if t.id not in placed]  # of no league

    def kits(self, team: Team) -> list[Kit]:
        return self.cat.kits(team.id)

    def emblem(self, country: str, league: str):
        comp = next((x for x in self.cat.competitions if x.name == league and (x.country or "") == country), None)
        variants = ("w", "", "b") if comp else ()  # the white one first: the poster is dark
        found = next((f for v in variants if (f := logos.find_emblem(self.files, comp.id, v))), None)
        return logos.picture(found) if found else None

    def invented(self, team: Team, kit: Kit) -> bool:
        """a kit of the fantasy command; in a folder where only some are, map.txt or the app's mark in the
        kit's folder says which"""
        entry = self.cat.kit_map.entries.get(team.id)
        folder = self.cat.kit_map.path_of(team.id)
        return bool(kit.file and entry and folder.is_dir()) and kit.slot in install.fantasy_slots(entry, folder)

    def fantasy(self, country: str, league: str) -> bool:
        worn = [(t, self.kits(t)) for t in self.leagues[country, league]]
        return all(found and all(self.invented(t, k) for k in found) for t, found in worn)


class New(Game):
    """the game, but some teams with their new fantasy kits (fantasy/job.py), not in it yet: team id -> Made"""

    def __init__(self, cat: Catalog, made: dict):
        super().__init__(cat)
        self.made = made

    def kits(self, team: Team) -> list[Kit]:
        new = self.made.get(team.id)
        return kits.folder_kits(team.id, new.built, "") if new else super().kits(team)

    def invented(self, team: Team, kit: Kit) -> bool:
        new = self.made.get(team.id)
        return kit.slot in new.slots if new else super().invented(team, kit)


class Chosen(Game):
    """the game, but only the teams chosen, by id; the national ones by zone, under NATIONS"""

    def __init__(self, cat: Catalog, ids):
        super().__init__(cat)
        self.whole = {k: len(v) for k, v in self.leagues.items()}
        wanted = [t for i in dict.fromkeys(ids) if (t := cat.get(i))]
        nationals = [t for t in wanted if t.league == NATIONAL_TEAM]
        zones = nations.by_zone(nationals)
        self.whole |= {(NATIONS, z): len(v) for z, v in nations.by_zone(self.nationals).items()}
        clubs = _by_league(t for t in wanted if t.league and t.country)
        placed = {t.id for v in clubs.values() for t in v} | {t.id for t in nationals}
        other = sorted((t for t in wanted if t.id not in placed), key=lambda t: same(t.name))
        self.leagues = clubs | {(NATIONS, z): v for z, v in zones.items()} | ({("", OTHER): other} if other else {})

    def part(self, key: Key) -> str:
        """for the name of the file, when only some teams of the league are there: not the one of the whole league"""
        return part(len(self.leagues[key]), self.whole.get(key, 0))


class Folder:
    def __init__(self, folder, cat: Catalog, invented: bool = False, listed=None):
        self.folder, self.game, self.files = Path(folder).resolve(), Game(cat), cat.files
        self.name, self.all_invented = self.folder.name, invented
        if not self.folder.is_dir():
            raise PosterError(f"no folder {folder}")
        self._folders: dict[int, Path] = {}  # team id -> its folder
        teams = [self._team(d) for d in self._scan()]
        self.nationals = [t for t in teams if t.league == NATIONAL_TEAM]
        self.leagues, self.others = _by_league(teams), []
        self.listed = self._listed(Path(listed)) if listed else {}
        self.leagues = dict(sorted((self.leagues | self.listed).items()))
        if not self.leagues and not self.nationals:
            raise PosterError(f"no kits in {folder} (folders of teams, with p1, p2, ... in them)")

    def _scan(self) -> list[Path]:
        self._known = {}
        for (country, league), teams in [*self.game.leagues.items(), *self._zones()]:
            for t in teams:
                for name in (install.safe(t.name), f"{install.safe(t.name)} {t.id}"):
                    self._known.setdefault(self._key(country, league, name), t)
        self._spelling = {self._key(*k): k for k in self.game.leagues}
        self._ids = []  # (the parts of a folder of the pack's own map, team id)
        for file in sorted(self.folder.glob("map*.txt")):
            for i, e in kitmap.load(file).entries.items():
                self._ids.append((tuple(map(same, PureWindowsPath(e.folder).parts)), i))
        return sorted({f.parent.parent for f in self.folder.rglob("*.ftex") if _SLOT.fullmatch(f.parent.name)})

    def _zones(self):
        return [((t.country, NATIONAL_TEAM), [t]) for t in self.game.nationals]

    @staticmethod
    def _key(*names: str) -> tuple:
        return tuple(same(install.safe(n)) for n in names)

    def _team(self, d: Path) -> Team:
        """the game's team of that country, league and name, else one made of the folder's names"""
        parts = d.relative_to(self.folder).parts
        *above, name = parts or (self.name,)
        country, league = ["", *(above or [self.name])][-2:]
        team = self._known.get(self._key(country, league, name))
        if team is None or team.id in self._folders:
            country, league = self._spelling.get(self._key(country, league), (country, league))
            mine = tuple(map(same, parts))
            found = next((i for where, i in self._ids if mine and where[-len(mine) :] == mine), None)
            if found is None or found in self._folders:
                found = -1 - len(self._folders)
            team = Team(found, name, "", league, country, None)
        self._folders[team.id] = d
        return team

    def _listed(self, file: Path) -> dict[Key, list[Team]]:
        out = {}
        for title, rows in json.loads(file.read_text(encoding="utf-8")).items():
            country, _, league = title.partition(" - ")
            teams = []
            for i, name, where in rows:
                inside = next((d for d in (self.folder / where, self.folder.parent / where) if d.is_dir()), None)
                if inside is None:
                    raise PosterError(f"{file.name}: no folder {where} ({name})")
                self._folders[i] = inside
                teams.append(Team(i, name, "", league, country, None))
            out[country, league] = sorted(teams, key=lambda t: same(t.name))
        return out

    def kits(self, team: Team) -> list[Kit]:
        """the pack's; a texture without a config.txt that names it may have another team's id in its name"""
        folder = self._folders[team.id]
        found = kits.folder_kits(team.id, folder, self.name)
        if not found:
            ids = {int(m.group(1)) for f in folder.glob("*/*.ftex") if (m := _TEXTURE.fullmatch(f.name))}
            found = next((k for i in sorted(ids) if (k := kits.folder_kits(i, folder, self.name))), [])
        return found

    def emblem(self, country: str, league: str):
        return self.game.emblem(country, league)

    def invented(self, team: Team, kit: Kit) -> bool:
        return True  # a pack is shown as it is

    def fantasy(self, country: str, league: str) -> bool:
        """said by the user for the whole pack; not for a league the pack has only some teams of (one of the
        list has the teams the list says)"""
        mine = {t.id for t in self.leagues[country, league]}
        there = set() if (country, league) in self.listed else self.game.leagues.get((country, league), [])
        return self.all_invented and {t.id for t in there} <= mine
