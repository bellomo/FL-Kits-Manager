"""The user's own sponsors: a folder of logos, whose place in it says whom they are for.

    _World\\                       any team
    Serbia\\                       the teams of that country
      SuperLiga Srbije\\           those of that league
        74794 FK Macva\\           that team: its id counts, the name is for who reads

Countries and leagues are named as the app shows them; capitals, accents and punctuation do not count. A picture's name
is the sponsor's, so that two teams of a league never have the same; at its end [color] keeps the logo's colours, [mono]
paints it in one, of the kit's. In a team's folder the name may begin with the place: "chest - Acme.png".

Any size and shape will do: a logo is made as large as its place wants. `check` says, before any kit is made, what was
found, what goes nowhere, and which logos will not look well. No Qt here."""

import difflib
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


from flkm.fantasy import FantasyError, logofiles, marks
from flkm.fantasy.install import safe
from flkm.fantasy.web import norm

WORLD = "_World"
NO_COUNTRY, NO_LEAGUE = "No country", "No league"  # as the app shows them
PICTURES = (".png", ".jpg", ".jpeg", ".webp")
NOT_YET = (".svg", ".ai", ".eps", ".pdf", ".gif", ".bmp", ".tif", ".tiff")  # pictures, but not read here
PLACES = {  # as a file's name says them
    "chest": "sponsor",
    "back": "back_sponsor",
    "top": "top_sponsor",
    "sleeve": "sleeve_sponsor",
    "second": "second_sponsor",
    "third": "third_sponsor",
    "shoulder": "shoulder_sponsor",
    "shorts": "shorts_sponsor",
    "shorts back": "shorts_back_sponsor",
}
ORDER = tuple(  # where a team's logos without a place go, after those its shirts would have
    PLACES[p] for p in ("chest", "back", "sleeve", "shorts", "second", "third", "shoulder", "top", "shorts back")
)
MODE = re.compile(r"\s*\[(colou?r|mono)\]\s*$", re.I)
PLACE = re.compile(rf"({'|'.join(sorted(PLACES, key=len, reverse=True))})(?:\s*-\s*(.+))?", re.I)
BLURRED = 1.5  # a logo made larger than this on the chest is seen to be blurred


@dataclass(frozen=True)
class Logo:
    file: Path
    name: str  # the sponsor's
    mode: str | None = None  # "color", "mono"; None: as the logo itself wants
    slot: str | None = None  # its place, for a team's


@dataclass(frozen=True)
class Report:
    found: list[str]  # how many logos, and for whom
    problems: list[str]  # folders that are nobody's, files that cannot be used
    warnings: list[str]  # logos used all the same


def _key(name: str) -> str:
    return norm(safe(name or "")) or safe(name or "").casefold()


def _logo(file: Path, places=False) -> Logo:
    name, mode, slot = file.stem, None, None
    if m := MODE.search(name):
        name, mode = name[: m.start()], "mono" if m[1].lower() == "mono" else "color"
    if places and (m := PLACE.fullmatch(name.strip())):
        name, slot = m[2] or name, PLACES[m[1].lower()]
    return Logo(file, name.strip() or file.stem, mode, slot)


class SponsorFolder:
    def __init__(self, folder: Path, teams: Iterable):
        """teams: all those of the game (id, name, league, country), to know whose each folder is"""
        self.folder = Path(folder)
        if not self.folder.is_dir():
            raise FantasyError(f"the folder of the sponsors is not there: {self.folder}")
        self.world: list[Logo] = []
        self.countries: dict[str, list[Logo]] = {}  # by _key
        self.leagues: dict[tuple[str, str], list[Logo]] = {}
        self.teams: dict[int, list[Logo]] = {}
        self.problems: list[str] = []
        self._teams = {t.id: t for t in teams}
        self._known: dict[str, tuple[str, dict[str, str]]] = {}  # country -> (its name, league -> its name)
        for t in self._teams.values():
            country, league = t.country or NO_COUNTRY, t.league or NO_LEAGUE
            self._known.setdefault(_key(country), (country, {}))[1].setdefault(_key(league), league)
        try:
            self._read()
        except OSError as e:
            raise FantasyError(f"the folder of the sponsors cannot be read: {e}") from e

    # ---------------------------------------------------------------- reading it

    def _read(self) -> None:
        names = [name for name, _ in self._known.values()]
        self._pictures(self.folder, None)
        for d in _folders(self.folder):
            if d.name.casefold() == WORLD.casefold():
                self.world = self._pictures(d)
                self._nobodys(d, "in it: the logos for any team are all together")
            elif known := self._known.get(_key(d.name)):
                self.countries.setdefault(_key(d.name), []).extend(self._pictures(d))
                self._country(d, *known)
            else:
                self.problems.append(f"{d.name}: no country of that name{_like(d.name, names)}")

    def _country(self, folder: Path, country: str, leagues: dict[str, str]) -> None:
        for d in _folders(folder):
            if _key(d.name) in leagues:
                here = _key(country), _key(d.name)
                self.leagues.setdefault(here, []).extend(self._pictures(d))
                for team in _folders(d):
                    self._team(team, here)
            else:
                self.problems.append(
                    f"{self._at(d)}: no league of {country} of that name{_like(d.name, leagues.values())}"
                )

    def _team(self, folder: Path, league: tuple[str, str]) -> None:
        """the number its name begins with is the team's id; "1. FC Koeln" begins with one that is not"""
        m = re.match(r"(\d+)\W*(.*)", folder.name)
        team_id = int(m[1]) if m else None
        t = self._teams.get(team_id)
        if t is None or _place(t) != league and _key(m[2]) != _key(t.name):
            near = _like(folder.name, [f"{x.id} {x.name.strip()}" for x in self._teams.values() if _place(x) == league])
            why = "no team of the league has that id" if m else "its name must begin with the team's id"
            self.problems.append(f"{self._at(folder)}: {why}{near}")
            return
        mine, taken = self.teams.setdefault(team_id, []), set()
        for logo in self._pictures(folder, True):
            if logo.slot and logo.slot in taken | {x.slot for x in mine}:
                self.problems.append(f"{self._at(logo.file)}: another logo has that place already")
            elif len(mine) == len(ORDER):
                self.problems.append(f"{self._at(logo.file)}: the team has a logo in every place already")
            else:
                mine.append(logo)
        self._nobodys(folder, "in the folder of a team")

    def _nobodys(self, folder: Path, why: str) -> None:
        self.problems += [f"{self._at(d)}: a folder {why}" for d in _folders(folder)]

    def _pictures(self, folder: Path, places: bool | None = False) -> list[Logo]:
        """the logos in a folder, by name. places: may their names say where they go? None: none belongs there"""
        out = []
        for f in sorted((f for f in folder.iterdir() if f.is_file()), key=lambda f: f.name.casefold()):
            if f.suffix.lower() in NOT_YET:
                self.problems.append(f"{self._at(f)}: not a PNG, JPG or WEBP: convert it first")
            elif f.suffix.lower() in PICTURES and places is None:
                self.problems.append(f"{f.name}: it is nobody's here: put it in {WORLD}, or in a country's folder")
            elif f.suffix.lower() in PICTURES:
                out.append(_logo(f, places))
        return out

    def _at(self, path: Path) -> str:
        return str(path.relative_to(self.folder))

    # ---------------------------------------------------------------- whose they are

    def of_team(self, team_id: int, usual: Iterable[str] = ()) -> dict[str, Logo]:
        """place -> its logo, of the team's own folder; usual: where its shirts have sponsors besides the chest"""
        mine = self.teams.get(team_id, [])
        out = {logo.slot: logo for logo in mine if logo.slot}
        free = [s for s in dict.fromkeys(["sponsor", *usual, *ORDER]) if s not in out]
        return out | dict(zip(free, [logo for logo in mine if not logo.slot]))

    def for_league(self, country: str, league: str) -> list[list[Logo]]:
        """the logos any team of the league may have, the nearest first: the league's, the country's, the world's"""
        c, n = _key(country), _key(league)
        return [x for x in (self.leagues.get((c, n), []), self.countries.get(c, []), self.world) if x]

    def all(self) -> list[Logo]:
        some = (*self.countries.values(), *self.leagues.values(), *self.teams.values())
        return [*self.world, *(logo for x in some for logo in x)]

    # ---------------------------------------------------------------- before any kit is made

    def check(self, logos: Path) -> Report:
        """what is in it; every logo is prepared on the way (into logos), and looked at"""
        found = [f"{_count(len(self.all()), 'logo')} in {self.folder}"]
        found += [f"{len(self.world)} for any team"] if self.world else []
        found += [f"{len(x)} for {self._known[c][0]}" for c, x in self.countries.items() if x]
        found += [
            f"{len(x)} for {self._known[c][1][n]} ({self._known[c][0]})" for (c, n), x in self.leagues.items() if x
        ]
        found += [f"{len(x)} for {self._teams[i].name.strip()}" for i, x in self.teams.items() if x]
        problems, warnings = list(self.problems), []
        for logo in self.all():
            try:
                name = logofiles.own(logos, logo.file)
            except FantasyError as e:
                problems.append(f"{self._at(logo.file.parent)}: {e}")
                continue
            warnings += [f"{self._at(logo.file)}: {why}" for why in _looks(logos, name)]
        return Report(found, problems, warnings)


def mark(logos: Path, logo: Logo) -> dict:
    """the logo as a mark of a kit (marks.py); "own": never replaced by its name in letters"""
    name = logofiles.own(logos, logo.file)
    out = {"logo": name, "mode": logo.mode or logofiles.mode(logos, name), "own": True}
    return out | ({"keep": True} if logo.mode == "color" else {})


def _looks(logos: Path, name: str) -> list[str]:
    """what will not look well on a shirt"""
    out = []
    im = marks.mark({"logo": name, "mode": "color"}, marks.Logos(logos))
    w, h = im.size
    if w > marks.LONG * h:
        out.append("very long and low: it may be thin and hard to read")
    room_w, room_h = marks.front_room(im)
    larger = min(room_w / w, room_h / h)
    if larger > BLURRED:
        out.append(f"small ({w} x {h}): it will look blurred on the chest, better {round(w * larger)} wide or more")
    if logofiles.boxed(im):
        out.append("it has a background of its own: it will be a patch on the shirt; better a PNG without one")
    return out


def make_folders(folder: Path, teams: Iterable) -> int:
    """the empty folders of these teams, with the right names, and the one for any team; those there stay. How many are
    new"""
    new = 0
    wanted = [Path(WORLD)]
    for t in teams:
        name = f"{t.id} {safe(t.name)}".strip()
        wanted.append(Path(safe(t.country or NO_COUNTRY), safe(t.league or NO_LEAGUE), name))
    try:
        for d in wanted:
            place = Path(folder) / d
            its = d.name.split(" ")[0].casefold()
            there = [x for x in _folders(place.parent) if x.name.split(" ")[0].casefold() == its]
            if not there:  # a team's may have been given another name since
                place.mkdir(parents=True)
                new += 1
    except OSError as e:
        raise FantasyError(f"the folders cannot be made: {e}") from e
    return new


def _folders(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted((d for d in folder.iterdir() if d.is_dir()), key=lambda d: d.name.casefold())


def _like(name: str, known: Iterable[str]) -> str:
    by_key = {_key(n): n for n in known}
    near = difflib.get_close_matches(_key(name), by_key, 1, 0.6)
    return f" (is it {by_key[near[0]]}?)" if near else ""


def _place(team) -> tuple[str, str]:
    return _key(team.country or NO_COUNTRY), _key(team.league or NO_LEAGUE)


def _count(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"
