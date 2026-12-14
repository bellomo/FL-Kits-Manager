"""Kit sources: where a team's kits can come from.

- "Game": the game's own kits (its files, CPKs and livecpk roots, the app's root left out);
- a kitserver folder map.txt names for the team, by the top folder it is in (the source's name): `fan`,
  `_FL26Megapack` (Mod Studio), `FotoKits`, ...; map.txt names it on the team's line, on a line commented out
  (`#73241, "..."`) or in a note of a line (`was: "..."`); the app's own folders (its block) are copies, not sources;
- "FLKitsManager" (the app's folder): the kits made from photos in the app (kit_versions.py).

A team takes all its kits from one source (its folder in map.txt); Deploy copies the folder chosen into the app's folder
of the team and writes there SOURCE_FILE, the folder it came from; for the game's own kits of a team that map.txt
names a folder for, the app's folder keeps only SOURCE_FILE saying "Game" (a folder without order.ini: the
kitserver leaves the game its kits). The team list can be filtered by source.
"""

import copy
import os
import re
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

from flkm.game import kitmap, kits

GAME = "Game"
PHOTOS = kitmap.APP_FOLDER  # the kits made from photos in the app: named by the app's folder
SOURCE_FILE = "source.txt"  # in the app's folder of a team: the folder (as map.txt names it) its kits were copied from
_LINE = re.compile(r'^\s*(#?)\s*(\d+)\s*,\s*"([^"]*)"(.*)$')
_WAS = re.compile(r'was:\s*"([^"]*)"')
_GAME_KIT = re.compile(r"^u(\d+)[pg]\d+\.ftex$", re.IGNORECASE)  # a kit texture of the game: u<team><slot>.ftex


@dataclass(frozen=True)
class Source:
    name: str  # "Game", "FLKitsManager", or the top folder of a kitserver folder ("fan", "fan 2" for a second one)
    folder: str | None  # the kitserver folder as map.txt names it; None for the game and the photos


def source_name(folder: str) -> str:
    """the source of a kitserver folder: its top folder under the kits folder"""
    return PureWindowsPath(folder).parts[0]


def folders_by_team(text: str) -> dict[int, list[str]]:
    """team -> the kitserver folders map.txt names for it (outside the app's block), each once: the one in use (its
    last line) first, then the others in the order of the file"""
    lines = kitmap.with_app_block(text, []).splitlines()
    used: dict[int, str] = {}
    named: dict[int, list[str]] = {}
    for line in lines:
        hit = _LINE.match(line)
        if not hit:
            continue
        team, folder = int(hit.group(2)), hit.group(3)
        if not hit.group(1):
            used[team] = folder
        named.setdefault(team, []).extend([folder, *_WAS.findall(hit.group(4))])
    out = {}
    for team, folders in named.items():
        first = [used[team]] if team in used else []
        seen: set[str] = set()
        out[team] = [f for f in first + folders if not (f.lower() in seen or seen.add(f.lower()))]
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
    folders: dict[int, list[str]] = field(default_factory=dict)  # folders_by_team
    original: dict[int, str] = field(default_factory=dict)  # the folder map.txt uses outside the app's block
    app: dict[int, Path] = field(default_factory=dict)  # the app's folder of the team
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


def build(files, home: Path, installed: dict[int, dict[str, str]]) -> Index:
    """the sources of every team: map.txt and the kits folder, the game's files, the kits made from photos (home's
    versions) and what the deploys installed (installed: team -> slot -> source, deploy.installed_all)"""
    kits_folder = files.sider_folder / "content" / "kits"
    path = kits_folder / "map.txt"
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    plain = kitmap.parse(kitmap.with_app_block(text, []))
    app_kits = kits_folder / kitmap.APP_FOLDER
    app = {}
    for d in sorted(app_kits.iterdir()) if app_kits.is_dir() else []:
        head = d.name.split(" ", 1)[0]
        if d.is_dir() and head.isdigit():
            app[int(head)] = d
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
    return Index(
        kits_folder,
        folders_by_team(text),
        {t: e.folder for t, e in plain.entries.items()},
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
