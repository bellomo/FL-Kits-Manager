"""Kit sources: where a team's kits can come from.

- "Game": the game's own kits (its files, CPKs and livecpk roots, the app's root left out);
- a kitserver folder, by the top folder it is in (the source's name): `fan`, `_FL26Megapack` (Mod Studio), `FotoKits`,
  ...; the one map.txt gives the team (the one the game uses), and every other folder with kits under content/kits that
  has the team's name. The comments of map.txt are not read; the ids in the names of the kit files say nothing, many
  are of an older database, where they were another team's. The app's own folders are copies, not sources;
- "FLKitsManager" (the app's folder): the kits made from photos in the app (kit_versions.py).

A team takes all its kits from one source (its folder in map.txt); Deploy copies the folder chosen into the app's folder
of the team and writes there SOURCE_FILE, the folder it came from; for the game's own kits of a team that map.txt
gives a folder, the app's folder keeps only SOURCE_FILE saying "Game" (a folder without order.ini: the
kitserver leaves the game its kits). The team list can be filtered by source.
"""

import copy
import os
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

from flkm.catalog import Team, _fold
from flkm.game import kitmap, kits

GAME = "Game"
PHOTOS = kitmap.APP_FOLDER  # the kits made from photos in the app: named by the app's folder
SOURCE_FILE = "source.txt"  # in the app's folder of a team: the folder (as map.txt names it) its kits were copied from
_SLOT = re.compile(r"^[pg]\d+$", re.IGNORECASE)  # the folder of a kit in a team's folder
_ORDERS = {"order.ini", "gk_order.ini"}
_GAME_KIT = re.compile(r"^u(\d+)[pg]\d+\.ftex$", re.IGNORECASE)  # a kit texture of the game: u<team><slot>.ftex


@dataclass(frozen=True)
class Source:
    name: str  # "Game", "FLKitsManager", or the top folder of a kitserver folder ("fan", "fan 2" for a second one)
    folder: str | None  # the kitserver folder as map.txt names it; None for the game and the photos


def source_name(folder: str) -> str:
    """the source of a kitserver folder: its top folder under the kits folder"""
    return PureWindowsPath(folder).parts[0]


def _words(text: str) -> str:
    """the words of a name, without accents and signs: Admira/Wacker and Admira_Wacker are the same"""
    return " ".join(re.findall(r"[^\W_]+", _fold(text)))


def _with_kits(folder: Path, name: str = "") -> Iterator[str]:
    """the folders with kits (order.ini or a slot folder: p1, g1...) under the kits folder, as map.txt names them; the
    app's own left out"""
    entries = sorted(os.scandir(folder), key=lambda e: e.name.lower())
    inside = [e for e in entries if e.is_dir()]
    if name and (any(_SLOT.match(e.name) for e in inside) or any(e.name.lower() in _ORDERS for e in entries)):
        yield name
        return
    for e in inside:
        if name or e.name != kitmap.APP_FOLDER:
            yield from _with_kits(Path(e.path), f"{name}\\{e.name}" if name else e.name)


def _team_of(folder: str, called: dict[str, dict[int, Team]]) -> int | None:
    """the team a folder has the name of; when more teams have it, the only one whose league, else whose country, is in
    the names of the folders it is in (the source's left out)"""
    *above, last = PureWindowsPath(folder).parts
    teams = list(called.get(_words(last), {}).values())
    path = [f" {_words(p)} " for p in above[1:]]
    for place in ("league", "country"):
        if len(teams) > 1:
            here = [t for t in teams if (n := getattr(t, place)) and any(f" {_words(n)} " in p for p in path)]
            teams = here or teams
    return teams[0].id if len(teams) == 1 else None


def team_folders(kits_folder: Path, teams: Iterable[Team], used: dict[int, str]) -> dict[int, list[str]]:
    """team -> its kitserver folders: the one map.txt gives it (used) first, then the others with its name, which is the
    one it has in the game or the one of the folder it uses"""
    called: dict[str, dict[int, Team]] = {}
    for t in teams:
        for name in {t.name, PureWindowsPath(used.get(t.id, t.name)).name}:
            called.setdefault(_words(name), {})[t.id] = t
    out = {team: [folder] for team, folder in used.items()}
    for folder in _with_kits(kits_folder) if kits_folder.is_dir() else ():
        team = _team_of(folder, called)
        if team is not None and PureWindowsPath(folder) != PureWindowsPath(used.get(team, "")):
            out.setdefault(team, []).append(folder)
    return out


def team_sources(kits_folder: Path, folders: list[str], game: bool, photos: bool) -> list[Source]:
    """the team's sources: its kitserver folders still on disk (a second folder of the same source is "<name> 2"),
    then the game's own kits and the kits from photos when it has them"""
    out = []
    count: dict[str, int] = {}
    for folder in folders:
        if source_name(folder) == kitmap.APP_FOLDER or not (Path(kits_folder) / PureWindowsPath(folder)).is_dir():
            continue
        name = source_name(folder)
        count[name] = count.get(name, 0) + 1
        out.append(Source(name if count[name] == 1 else f"{name} {count[name]}", folder))
    return out + ([Source(GAME, None)] if game else []) + ([Source(PHOTOS, None)] if photos else [])


def in_game(app_folder: Path | None, original: str | None) -> str | None:
    """the kitserver folder the team's kits in the game come from (None: the game's own): the one the app's folder
    was copied from (SOURCE_FILE; without it, the original one), else the one map.txt names outside the app's block"""
    marker = app_folder / SOURCE_FILE if app_folder else None
    if marker and marker.is_file():
        folder = marker.read_text(encoding="utf-8").strip()
        return None if folder == GAME else folder
    if app_folder and original is None:  # kits the app put in a folder of its own (Import of whole kits)
        return f"{kitmap.APP_FOLDER}\\{app_folder.name}"
    return original


def keep_team(have: set, chosen: set, only: bool = False) -> bool:
    """the team list filter: no source chosen keeps every team; else the team's sources (the ones it has, or the
    ones its kits in the game come from) must include one chosen, or with `only` be all among the chosen"""
    if not chosen:
        return True
    return bool(have) and (have <= chosen if only else bool(have & chosen))


def game_teams(files) -> set[int]:
    """the teams with kits of their own in the game's files: the CPKs and the livecpk roots (not the app's root)"""
    app_root = (files.sider_folder / "livecpk" / kitmap.APP_FOLDER).resolve()
    out: set[int] = set()
    for root in files.roots:
        folder = Path(root) / Path(*kits.TEXTURES.rstrip("/").split("/"))
        if Path(root).resolve() != app_root and folder.is_dir():
            out |= {int(m.group(1)) for name in os.listdir(folder) if (m := _GAME_KIT.match(name))}
    prefix = kits.TEXTURES.lower()
    for archive in files.archives:
        for entry in archive.entries:
            path = entry.path.lower()
            if path.startswith(prefix) and (m := _GAME_KIT.match(path[len(prefix) :])):
                out.add(int(m.group(1)))
    return out


@dataclass
class Index:
    """the sources of every team, read once (build)"""

    kits_folder: Path
    folders: dict[int, list[str]] = field(default_factory=dict)  # team_folders
    original: dict[int, str] = field(default_factory=dict)  # the folder map.txt uses outside the app's block
    app: dict[int, Path] = field(default_factory=dict)  # the app's folder of the team, unless it is set aside
    game: set[int] = field(default_factory=set)  # game_teams
    photos: set[int] = field(default_factory=set)  # teams with kits made from photos
    photos_now: set[int] = field(default_factory=set)  # teams with a kit made from photos in the game
    _names: dict[int, set[str]] = field(default_factory=dict, repr=False)

    def sources(self, team_id: int) -> list[Source]:
        folders = self.folders.get(team_id, [])
        return team_sources(self.kits_folder, folders, team_id in self.game, team_id in self.photos)

    def names(self, team_id: int) -> set[str]:
        """the team's sources by name ("fan" for a second fan folder too)"""
        if team_id not in self._names:
            self._names[team_id] = {source_name(s.folder) if s.folder else s.name for s in self.sources(team_id)}
        return self._names[team_id]

    def all_names(self) -> list[str]:
        """every source some team has, the game and the photos first, the others by name"""
        teams = set(self.folders) | self.game | self.photos
        found = set().union(*(self.names(t) for t in teams)) - {GAME, PHOTOS}
        return [GAME, PHOTOS, *sorted(found, key=str.lower)]

    def now_folder(self, team_id: int) -> str | None:
        """the kitserver folder its kits in the game come from (None: the game's own)"""
        return in_game(self.app.get(team_id), self.original.get(team_id))

    def now(self, team_id: int) -> set[str]:
        """the sources of the team's kits in the game: its folder's (or the game), and the photos when a kit made
        from photos is installed"""
        folder = self.now_folder(team_id)
        return {source_name(folder) if folder else GAME} | ({PHOTOS} if team_id in self.photos_now else set())


def build(files, teams: Iterable[Team], home: Path, installed: dict[int, dict[str, str]]) -> Index:
    """the sources of every team (teams: the catalog's): map.txt and the kits folder, the game's files, the kits made
    from photos (home's versions) and what the deploys installed (installed: team -> slot -> source,
    deploy.installed_all)"""
    kits_folder = files.sider_folder / "content" / "kits"
    path = kits_folder / "map.txt"
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    plain = kitmap.parse(kitmap.with_app_block(text, []))
    aside = kitmap.set_aside(kits_folder)
    app = {t: kits_folder / kitmap.APP_FOLDER / n for t, n in kitmap.all_app_folders(kits_folder) if n not in aside}
    versions = Path(home) / "versions"
    photos = set()
    for team in versions.iterdir() if versions.is_dir() else []:
        if not (team.is_dir() and team.name.isdigit()):
            continue
        made = [v for slot in team.iterdir() if slot.is_dir() for v in slot.iterdir() if v.is_dir()]
        if any(v.name != "default" for v in made):
            photos.add(int(team.name))
    inside = str(versions).lower()
    photos_now = {t for t, slots in installed.items() if any(s.lower().startswith(inside) for s in slots.values())}
    used = {t: e.folder for t, e in plain.entries.items()}
    return Index(
        kits_folder,
        team_folders(kits_folder, teams, used),
        used,
        app,
        game_teams(files),
        photos,
        photos_now,
    )


def source_kits(files, team_id: int, folder: str | None) -> list[kits.Kit]:
    """the team's kits in a source: a kitserver folder (as map.txt names it), or the game's own (None: the game files
    without the app's livecpk root)"""
    if folder is not None:
        path = files.sider_folder / "content" / "kits" / PureWindowsPath(folder)
        return kits.folder_kits(team_id, Path(path), folder) if Path(path).is_dir() else []
    app_root = (files.sider_folder / "livecpk" / kitmap.APP_FOLDER).resolve()
    plain = copy.copy(files)
    plain.roots = [r for r in files.roots if Path(r).resolve() != app_root]
    return kits.team_kits(team_id, kitmap.KitMap(), plain)
