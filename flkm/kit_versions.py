"""Kit versions: every kit of a team can have several versions, kept in <app data>/versions/<team id>/<slot>/<name>/:

- "default": the game's own kit (its texture as the game has it without the app's installs), kept the first time a
  version of that kit is made;
- "mapping 1", "mapping 2", "drawn 1", ...: the kits made from photos, one version each time they are accepted, named
  by the method and numbered; each keeps its texture (texture.png), the photos it was made from (photos/),
  the kit as made before its shorts and socks colours were changed (made.png, when they were) and version.json
  (the method, when, the notes, the colours chosen).

Choosing a version stages its texture like Replace... does (the change's source is the version's texture), and Deploy
installs it. Which version the game has is read from the deploys (deploy.installed): the version whose texture the
newest deploy not undone installed, else "default" when no deploy installed that kit; so an Undo needs no bookkeeping.
"""

import copy
import datetime
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from flkm.game import kitmap, kits
from flkm.game.files import GameFiles

DEFAULT = "default"
METHOD_ORDER = (DEFAULT, "mapping", "fm", "drawn")
TEXTURES = ("texture.ftex", "texture.png")  # default: the game's FTEX; made from photos: a PNG
AS_MADE = "made.png"  # a version whose shorts and socks colours were changed: the kit as made


@dataclass(frozen=True)
class Version:
    name: str  # "default", "mapping 1", ...
    folder: Path
    texture: Path
    method: str  # "default", "mapping", "fm" or "drawn"
    made: str = ""  # when (ISO time)
    notes: tuple = ()
    photos: tuple = field(default=(), compare=False)  # the photos it was made from
    as_made: Path | None = field(default=None, compare=False)  # the kit before its colours were changed
    colours: dict = field(default_factory=dict, compare=False, hash=False)  # part -> colour chosen ("#rrggbb")

    @property
    def number(self) -> int:
        return int(self.name.rsplit(" ", 1)[1]) if " " in self.name else 0


def folder(home: Path, team_id: int) -> Path:
    return Path(home) / "versions" / str(team_id)


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _version(d: Path) -> Version | None:
    texture = next((d / t for t in TEXTURES if (d / t).is_file()), None)
    if texture is None:
        return None
    info = _read(d / "version.json")
    method = DEFAULT if d.name == DEFAULT else d.name.rsplit(" ", 1)[0]
    photos = tuple(sorted(p for p in (d / "photos").iterdir() if p.is_file())) if (d / "photos").is_dir() else ()
    as_made = d / AS_MADE if (d / AS_MADE).is_file() else None
    notes, colours = tuple(info.get("notes", [])), info.get("colours", {})
    return Version(d.name, d, texture, method, info.get("made", ""), notes, photos, as_made, colours)


def _key(v: Version) -> tuple:
    order = METHOD_ORDER.index(v.method) if v.method in METHOD_ORDER else len(METHOD_ORDER)
    return (order, v.method, v.number)


class TeamVersions:
    def __init__(self, home: Path, team_id: int):
        self.team_id = team_id
        self.folder = folder(home, team_id)

    def slots(self) -> list[str]:
        """the slots with at least one version"""
        if not self.folder.is_dir():
            return []
        return sorted((d.name for d in self.folder.iterdir() if d.is_dir() and self.list(d.name)), key=kits._slot_key)

    def list(self, slot: str) -> list[Version]:
        """the slot's versions: default first, then mapping, then drawn, each by its number"""
        d = self.folder / slot
        found = [_version(v) for v in sorted(d.iterdir()) if v.is_dir()] if d.is_dir() else []
        return sorted((v for v in found if v), key=_key)

    def get(self, slot: str, name: str) -> Version | None:
        return next((v for v in self.list(slot) if v.name == name), None)

    def keep_default(self, slot: str, data: bytes) -> Version:
        """keeps the game's own texture (FTEX bytes) as the slot's default version, unless it has one already"""
        d = self.folder / slot / DEFAULT
        if not (d / TEXTURES[0]).is_file():
            d.mkdir(parents=True, exist_ok=True)
            (d / TEXTURES[0]).write_bytes(data)
        return self.get(slot, DEFAULT)

    def add(
        self,
        slot: str,
        method: str,
        png: Path,
        photos=(),
        notes=(),
        now: datetime.datetime | None = None,
        as_made: Path | None = None,
        colours: dict | None = None,
    ):
        """a new version of the slot made from photos: "<method> <n>", n one more than the highest so far; png and
        the photos are copied into it, and as_made (the kit before its shorts and socks colours were changed) with
        the colours chosen (part -> "#rrggbb") when given. The same texture accepted again (the kits not made again)
        is the version it already is."""
        if method == DEFAULT or not method or " " in method:
            raise ValueError(f"Not a method: {method!r}")
        data = Path(png).read_bytes()
        same = next((v for v in self.list(slot) if v.method == method and v.texture.read_bytes() == data), None)
        if same:
            return same
        n = 1 + max((v.number for v in self.list(slot) if v.method == method), default=0)
        d = self.folder / slot / f"{method} {n}"
        d.mkdir(parents=True)
        shutil.copyfile(png, d / TEXTURES[1])
        if photos:
            (d / "photos").mkdir()
            for p in photos:
                shutil.copyfile(p, d / "photos" / Path(p).name)
        if as_made:
            shutil.copyfile(as_made, d / AS_MADE)
        made = (now or datetime.datetime.now()).isoformat(timespec="seconds")
        info = {"method": method, "made": made, "notes": list(notes)} | ({"colours": colours} if colours else {})
        (d / "version.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
        return self.get(slot, d.name)

    def delete(self, slot: str, name: str) -> None:
        """removes a version made from photos (never the default)"""
        version = self.get(slot, name)
        if version is None or version.method == DEFAULT:
            raise ValueError("it is the game's own kit, or it is gone.")
        shutil.rmtree(version.folder)

    def of_source(self, slot: str, source: str | None) -> str | None:
        """the version whose texture source is (a staged or deployed change's source), else None"""
        if not source:
            return None
        path = Path(source)
        version = self.get(slot, path.parent.name)
        return version.name if version and path.name in TEXTURES and path.parent == version.folder else None

    def in_game(self, slot: str, installed: dict[str, str]) -> str | None:
        """the version the game has (installed: deploy.installed): default when no deploy installed the kit, None
        when the app installed something that is not a version (Replace..., a pack)"""
        return self.of_source(slot, installed[slot]) if slot in installed else DEFAULT


def original_kits(files: GameFiles, team_id: int) -> list[kits.Kit]:
    """the team's kits as the game has them without what the app installed: map.txt without the app's block, the
    game files without the app's livecpk root"""
    map_path = files.sider_folder / "content" / "kits" / "map.txt"
    text = map_path.read_text(encoding="utf-8-sig") if map_path.is_file() else ""
    kit_map = kitmap.parse(kitmap.with_app_block(text, []), kits_folder=map_path.parent)
    app_root = (files.sider_folder / "livecpk" / kitmap.APP_FOLDER).resolve()
    plain = copy.copy(files)
    plain.roots = [r for r in files.roots if Path(r).resolve() != app_root]
    return kits.team_kits(team_id, kit_map, plain)
