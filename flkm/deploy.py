"""Deploy: installs the staged kits into the game; Undo puts back what the last deploy changed.

Where a kit goes:
- the team has a kitserver folder: the folder is copied once to content/kits/FLKitsManager/<id> <name> (later
  deploys change the copy) and the new texture replaces the slot's; the app's block at the end of map.txt points the
  team to the copy (the kitserver takes the last line of a team);
- otherwise (kits from the game files): the texture goes to livecpk/FLKitsManager/<game path>, and that root is put
  first in sider.ini (the first root wins).
A new source for all the team's kits (kit_sources.py) is installed first: the team's folder in the app gets exactly
the files of the kitserver folder chosen, plus source.txt naming it; for the game's own kits it keeps only
source.txt saying "Game" (no kit list: the kitserver leaves the game its kits), and it goes away when map.txt names
no other folder for the team or the source chosen is the one map.txt names.
A change of all the team's kits (fantasy kits) makes the team's folder in the app exactly the one staged. The folder of
each invented kit has a fantasy.txt that says so (fantasy/install.py); a texture put over that kit takes it away.
A kit taken away leaves the team's folder in the app (a copy, as above): its slot folder and its lines in the kit
lists. The game's own kits cannot be taken away, nor the last shirt or the last goalkeeper's kit.
Crests and competition logos always go to livecpk/FLKitsManager/<game path>.

Nothing is written while the game runs, unless the user wants it (anyway): the kitserver reads map.txt again when asked,
sider.ini only when the game starts. A deploy that fails halfway (a file the game keeps open) puts back what it had
written. map.txt and sider.ini get a <file>.bak-<date> copy before their first change
of the day. Each deploy is recorded in <app data>/deploys/<id>: manifest.json lists every file it wrote, whether it
existed and what it holds after the deploy (a hash), before/ keeps a copy of the ones that existed, staged/ the
changes it installed. Undo puts the files back, newest deploy first, after checking that no other tool changed them
since; an undone deploy stays in the history, and Re-apply stages its changes again for the next Deploy.

When another tool wrote map.txt without the app's lines, relink writes them again, or use_map keeps map.txt as it is:
the app's folders it does not name are set aside (listed in FLKitsManager/not_used.txt, not deleted), and no later
deploy points a team to them. A deploy for such a team starts from the kits of map.txt, not from the folder set aside.
"""

import datetime
import hashlib
import json
import re
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from flkm import kit_sources
from flkm.fantasy.install import MARK
from flkm.game import kitmap, kits, process, sider_ini
from flkm.photokit import kitfolder
from flkm.staging import REMOVE, Staging

APP_ROOT = ".\\livecpk\\" + kitmap.APP_FOLDER  # the app's root as sider.ini names it
_UNSAFE = re.compile(r'[<>:"/\\|?*]')
_BOM = b"\xef\xbb\xbf"


class DeployError(Exception):
    pass


class GameRunning(DeployError):
    pass


class GameStateUnknown(DeployError):
    pass


class NothingToUndo(DeployError):
    pass


class FilesChanged(DeployError):
    """files a deploy wrote that another tool (or the user) changed since: Undo would lose those changes"""

    def __init__(self, files: list[str]):
        super().__init__("Changed since the deploy: " + ", ".join(files))
        self.files = files  # paths below SiderAddons


@dataclass(frozen=True)
class Deployment:
    id: str
    changes: int  # staged kits and logos it installed (0 for a relink)
    files: int  # files it wrote
    logos: int = 0  # how many of the changes were logos
    teams: int = 0  # how many were all the kits of a team
    undone: bool = False
    reapply: bool = False  # undone, with its changes kept: they can be staged again
    items: tuple[str, ...] = ()  # what it installed: "<team>: <kit>"
    size: int = 0  # bytes its record takes in the app data
    own_map: bool = False  # not a deploy: the user's map.txt taken as it is (use_map)

    @property
    def when(self) -> datetime.datetime:
        return datetime.datetime.strptime(self.id[:15], "%Y%m%d-%H%M%S")


@dataclass(frozen=True)
class Status:
    block_lost: bool  # the app has kit folders but map.txt does not point to them
    root_lost: bool  # the app has textures in its root but sider.ini does not list it first
    other_kits: int = 0  # how many teams with a kit folder of the app get other kits from map.txt

    @property
    def ok(self) -> bool:
        return not (self.block_lost or self.root_lost)


class _Paths:
    def __init__(self, game_dir: Path):
        self.sider = Path(game_dir) / "SiderAddons"
        self.ini = self.sider / "sider.ini"
        self.kits = self.sider / "content" / "kits"
        self.map = self.kits / "map.txt"
        self.app_kits = self.kits / kitmap.APP_FOLDER
        self.app_root = self.sider / "livecpk" / kitmap.APP_FOLDER
        self.not_used = self.app_kits / kitmap.NOT_USED
        self.aside = kitmap.set_aside(self.kits)

    def app_folders(self) -> list[tuple[int, str]]:
        """(team id, folder name) of the app's kit folders in use, named "<id> <name>" """
        return [(t, name) for t, name in kitmap.all_app_folders(self.kits) if name not in self.aside]

    def app_folder(self, team_id: int) -> Path | None:
        return next((self.app_kits / name for tid, name in self.app_folders() if tid == team_id), None)

    def root_used(self) -> bool:
        return self.app_root.is_dir() and any(p.is_file() for p in self.app_root.rglob("*"))


class _Journal:
    """records every file a deploy writes, keeping a copy of what was there"""

    def __init__(self, paths: _Paths, folder: Path):
        self.paths, self.folder = paths, folder
        self.files: list[dict] = []
        self._seen: set[str] = set()

    def before_write(self, path: Path) -> None:
        rel = path.relative_to(self.paths.sider).as_posix()
        if rel in self._seen:
            return
        self._seen.add(rel)
        existed = path.is_file()
        if existed:
            keep = self.folder / "before" / rel
            keep.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, keep)
            keep.chmod(0o666)  # a read-only file's copy is not: it has to go when the deploy fails
        self.files.append({"path": rel, "existed": existed})

    def write(self, path: Path, data: bytes) -> None:
        self.before_write(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def remove(self, path: Path) -> None:
        self.before_write(path)
        path.unlink()


def _check(game_running: Callable[[], bool | None], anyway: bool) -> None:
    """anyway: the user was asked and wants to go on"""
    if anyway:
        return
    state = game_running()
    if state:
        raise GameRunning("SP Football Life 2027 is running.")
    if state is None:
        raise GameStateUnknown("Cannot tell whether SP Football Life 2027 is running.")


def _safe(name: str) -> str:
    return _UNSAFE.sub("_", name).strip(" .") or "team"


def _read(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes() if path.is_file() else b""
    return raw.decode("utf-8-sig"), raw.startswith(_BOM)


def _backup(path: Path, today: datetime.date) -> None:
    bak = path.with_name(f"{path.name}.bak-{today:%Y%m%d}")
    if path.is_file() and not bak.exists():
        shutil.copy2(path, bak)


def _write_text(journal: _Journal, path: Path, text: str, bom: bool, today: datetime.date) -> None:
    _backup(path, today)
    journal.write(path, (_BOM if bom else b"") + text.encode("utf-8"))


def _link(paths: _Paths, journal: _Journal, today: datetime.date) -> None:
    """map.txt and sider.ini point to what the app has installed"""
    text, bom = _read(paths.map)
    new = kitmap.with_app_block(text, paths.app_folders())
    if new != text:
        _write_text(journal, paths.map, new, bom, today)
    text, bom = _read(paths.ini)
    new = sider_ini.with_root(text, APP_ROOT) if paths.root_used() else sider_ini.without_root(text, APP_ROOT)
    if new != text:
        _write_text(journal, paths.ini, new, bom, today)


def _new_folder(paths: _Paths, journal: _Journal, change) -> Path:
    """the app's folder for a team that has none in use: empty, also when one of that name was set aside"""
    folder = paths.app_kits / f"{change.team_id} {_safe(change.team_name)}"
    if folder.name in paths.aside:
        for f in sorted(p for p in folder.rglob("*") if p.is_file()):
            journal.remove(f)
        paths.aside.discard(folder.name)
        _write_aside(paths, journal)
    return folder


def _write_aside(paths: _Paths, journal: _Journal) -> None:
    if paths.aside:
        journal.write(paths.not_used, "\n".join(sorted(paths.aside)).encode("utf-8"))
    elif paths.not_used.is_file():
        journal.remove(paths.not_used)


def _game_marker(folder: Path) -> bool:
    """the app's folder of a team only says that its kits are the game's own"""
    marker = folder / kit_sources.SOURCE_FILE
    return marker.is_file() and marker.read_text(encoding="utf-8").strip() == kit_sources.GAME


def _kit_folder(paths: _Paths, kit_map: kitmap.KitMap, team_id: int) -> Path | None:
    """the team's kitserver folder: the app's copy (None when it says the game's own kits), else the folder map.txt
    names (if it exists)"""
    folder = paths.app_folder(team_id)
    if folder is not None:
        return None if _game_marker(folder) else folder
    source = kit_map.path_of(team_id)
    return source if source is not None and source.is_dir() else None


def _list_kit(journal: _Journal, folder: Path, slot: str) -> None:
    """adds the kit to order.ini (players) or gk_order.ini (goalkeepers) when it is not listed"""
    path = folder / ("gk_order.ini" if slot.startswith("g") else "order.ini")
    raw = path.read_bytes() if path.is_file() else b""
    text = kitfolder.with_slot(raw.decode("utf-8-sig"), slot)
    if text != raw.decode("utf-8-sig"):  # in the team's own list, before the competitions' (a BOM kept)
        journal.write(path, (_BOM if raw.startswith(_BOM) else b"") + text.encode("utf-8"))


def _put_kit(journal: _Journal, folder: Path, staging: Staging, change, listed: bool) -> None:
    """the kit's folder gets exactly the staged kit's files"""
    slot_dir = folder / change.slot
    if slot_dir.is_dir():
        for f in sorted(p for p in slot_dir.iterdir() if p.is_file()):
            journal.remove(f)
    for f in sorted(staging.path(change).iterdir()):
        journal.write(slot_dir / f.name, f.read_bytes())
    if listed:
        _list_kit(journal, folder, change.slot)


def _take_away(journal: _Journal, folder: Path, slot: str) -> None:
    """the kit out of the team's folder and of its lists"""
    for f in sorted(p for p in (folder / slot).rglob("*") if p.is_file()):
        journal.remove(f)
    for path in (folder / "order.ini", folder / "gk_order.ini"):
        raw = path.read_bytes() if path.is_file() else b""
        text = raw.decode("utf-8-sig")
        if (new := kitfolder.without_slot(text, slot)) != text:
            journal.write(path, (_BOM if raw.startswith(_BOM) else b"") + new.encode("utf-8"))
    _empty_folders(folder)


def _source_folder(paths: _Paths, folder: str) -> Path | None:
    """the kitserver folder of a source change (None: the game's own kits)"""
    return None if folder == kit_sources.GAME else paths.kits / PureWindowsPath(folder)


def _base_folder(paths: _Paths, staging: Staging, kit_map: kitmap.KitMap, team_id: int) -> Path | None:
    """the kitserver folder the team's kits come from: of the source staged, else the one it has"""
    chosen = staging.source_for(team_id)
    return _source_folder(paths, chosen.source) if chosen else _kit_folder(paths, kit_map, team_id)


def _empty_folders(folder: Path) -> None:
    """removes the empty folders in folder, and folder itself when it is left empty"""
    for d in sorted((p for p in folder.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    if not any(folder.iterdir()):
        folder.rmdir()


def _put_source(paths: _Paths, journal: _Journal, original: kitmap.KitMap, change) -> None:
    """the team's folder in the app gets the kits of the source chosen (see the module's text)"""
    folder = paths.app_folder(change.team_id) or _new_folder(paths, journal, change)
    for f in sorted(p for p in folder.rglob("*") if p.is_file()) if folder.is_dir() else []:
        journal.remove(f)
    entry = original.entries.get(change.team_id)
    source = _source_folder(paths, change.source)
    if source is not None and not (entry and entry.folder.lower() == change.source.lower()):
        for f in sorted(p for p in source.rglob("*") if p.is_file()):
            journal.write(folder / f.relative_to(source), f.read_bytes())
    if (source is not None or entry) and not (entry and entry.folder.lower() == change.source.lower()):
        journal.write(folder / kit_sources.SOURCE_FILE, change.source.encode("utf-8"))
    if folder.is_dir():
        _empty_folders(folder)


def _put_team(paths: _Paths, journal: _Journal, staging: Staging, change) -> None:
    """the team's folder in the app gets exactly the files of the folder staged, and where they come from"""
    folder = paths.app_folder(change.team_id) or _new_folder(paths, journal, change)
    for f in sorted(p for p in folder.rglob("*") if p.is_file()) if folder.is_dir() else []:
        journal.remove(f)
    source = staging.path(change)
    for f in sorted(p for p in source.rglob("*") if p.is_file()):
        journal.write(folder / f.relative_to(source), f.read_bytes())
    journal.write(folder / kit_sources.SOURCE_FILE, change.source.split(": ")[0].encode("utf-8"))
    _empty_folders(folder)


def _own_copy(paths: _Paths, journal: _Journal, source: Path | None, change) -> Path:
    """a new folder of the app for the team, with what its kitserver folder has"""
    folder = _new_folder(paths, journal, change)
    for f in sorted(p for p in source.rglob("*") if p.is_file()) if source else []:
        journal.write(folder / f.relative_to(source), f.read_bytes())
    return folder


def _install(paths: _Paths, journal: _Journal, staging: Staging) -> None:
    """writes the staged kits, whole kits first (a texture may go into a kit folder they make); _check_slots has made
    sure that every texture for a kitserver team has a kit to go into"""
    original = kitmap.parse(kitmap.with_app_block(_read(paths.map)[0], []))
    for change in (c for c in staging.changes if c.kind == "source"):
        _put_source(paths, journal, original, change)
    for change in (c for c in staging.changes if c.kind == "team"):
        _put_team(paths, journal, staging, change)
    kit_map = kitmap.load(paths.map)
    made: set[Path] = set()  # kit folders this deploy makes from nothing (it keeps their kit lists)
    for change in (c for c in staging.changes if c.kind == "logo"):
        for path, data in staging.logo_files(change).items():
            journal.write(paths.app_root / path, data)
    for change in sorted((c for c in staging.changes if c.kind in ("kit", "texture")), key=lambda c: c.kind != "kit"):
        folder = paths.app_folder(change.team_id)
        if folder is not None and _game_marker(folder):
            if change.kind == "kit":  # a kit of its own: the folder is no longer a mark
                journal.remove(folder / kit_sources.SOURCE_FILE)
                made.add(folder)
            else:
                folder = None
        if folder is None:
            source = _kit_folder(paths, kit_map, change.team_id)
            if source is not None or change.kind == "kit":
                folder = _own_copy(paths, journal, source, change)
                if source is None:
                    made.add(folder)
        if folder is None:
            data = staging.path(change).read_bytes()
            journal.write(paths.app_root / kits.TEXTURES / f"u{change.team_id:04d}{change.slot}.ftex", data)
        elif change.kind == "kit":
            listed = folder in made or any((folder / n).is_file() for n in ("order.ini", "gk_order.ini"))
            _put_kit(journal, folder, staging, change, listed)
        else:
            kit = next(k for k in kits.folder_kits(change.team_id, folder, "") if k.slot == change.slot)
            journal.write(kit.file, staging.path(change).read_bytes())
            if (mark := kit.file.parent / MARK).is_file():
                journal.remove(mark)
    for change in (c for c in staging.changes if c.kind == REMOVE):  # _check_slots: the team has a kitserver folder
        folder = paths.app_folder(change.team_id)
        if folder is None:
            folder = _own_copy(paths, journal, _base_folder(paths, staging, kit_map, change.team_id), change)
        _take_away(journal, folder, change.slot)


def _check_slots(paths: _Paths, staging: Staging) -> None:
    """refuses, before anything is written, a source folder that is gone and a texture for a kit that the team's
    kitserver folder will not have; and a kit to take away that the team cannot do without"""
    kit_map = kitmap.load(paths.map)
    for change in (c for c in staging.changes if c.kind == "source"):
        source = _source_folder(paths, change.source)
        if source is not None and not source.is_dir():
            raise DeployError(f"{change.team_name}: the kit folder {change.source} is gone.")
    for change in (c for c in staging.changes if c.kind == "texture"):
        folder = _base_folder(paths, staging, kit_map, change.team_id)
        new_kits = any(c.kind in ("kit", "team") for c in staging.changes if c.team_id == change.team_id)
        if folder is None and not new_kits:
            continue  # kits from the game files: the texture goes to the app's livecpk root
        have = {k.slot for k in kits.folder_kits(change.team_id, folder, "")} if folder else set()
        have = set(staging.team_kits(change.team_id)) or have
        if change.slot not in have:
            raise DeployError(
                f"{change.team_name}: the new {kits.slot_name(change.slot)} texture needs a kit to go into, and the "
                f"team's kitserver folder has no {change.slot} kit. Import a whole kit for it from a pack instead."
            )
    for team_id, name in {c.team_id: c.team_name for c in staging.changes if c.kind == REMOVE}.items():
        _check_left(paths, staging, kit_map, team_id, name)


def _check_left(paths: _Paths, staging: Staging, kit_map: kitmap.KitMap, team_id: int, name: str) -> None:
    """refuses kits to take away that are the game's own, or the last of their kind: without any the kitserver would
    give the team the game's own kits back"""
    folder = _base_folder(paths, staging, kit_map, team_id)
    now = kits.folder_kits(team_id, folder, "") if folder else []
    have = set(staging.team_kits(team_id)) or {k.slot for k in now}
    have |= {s for s, c in staging.for_team(team_id).items() if c.kind == "kit"}
    if not have:
        raise DeployError(f"{name}: its kits are the game's own, and cannot be removed.")
    left = {s[0] for s in have - staging.removed(team_id)}
    for kind, what in (("p", "shirt"), ("g", "goalkeeper's kit")):
        if kind in {s[0] for s in staging.removed(team_id)} - left:
            raise DeployError(f"{name}: no {what} would be left. Keep at least one.")


def _new_id() -> str:
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def _hash(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _finish(home: Path, journal: _Journal, deploy_id: str, changes: list[dict], **more) -> Deployment:
    for entry in journal.files:  # what each file holds now: Undo checks that nobody changed it since
        entry["after"] = _hash(journal.paths.sider / entry["path"])
    manifest = {"id": deploy_id, "changes": changes, "files": journal.files, "undone": False, **more}
    _write_manifest(journal.folder, manifest)
    return Deployment(deploy_id, len(changes), len(journal.files), sum(c.get("kind") == "logo" for c in changes))


def _write_manifest(folder: Path, manifest: dict) -> None:
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def _roll_back(home: Path, journal: _Journal) -> None:
    """puts back what a failed deploy wrote and forgets it; what cannot be put back now stays recorded, for Undo"""
    stuck = []
    for entry in reversed(journal.files):
        kept = journal.folder / "before" / entry["path"]
        try:
            if _hash(journal.paths.sider / entry["path"]) != _hash(kept):  # no copy kept: there was no file
                _restore(journal.paths, journal.folder, entry)
        except OSError:
            stuck.append(entry)
    if not stuck:
        shutil.rmtree(journal.folder)
        return
    journal.files = stuck[::-1]
    _finish(home, journal, journal.folder.name, [])
    raise DeployError(
        "It failed halfway, and these files could not be put back: "
        + ", ".join(e["path"] for e in journal.files)
        + ".\n\nClose the game, then Changes > Undo last deploy puts them back."
    )


@contextmanager
def _recorded(paths: _Paths, home: Path) -> Iterator[_Journal]:
    """the journal of a new deploy: all of it is written, or nothing"""
    journal = _Journal(paths, Path(home) / "deploys" / _new_id())
    journal.folder.mkdir(parents=True)
    try:
        yield journal
    except Exception:
        _roll_back(home, journal)
        raise


def deploy(
    game_dir: Path,
    staging: Staging,
    home: Path,
    game_running: Callable[[], bool | None] = process.game_running,
    anyway: bool = False,
    today: datetime.date | None = None,
) -> Deployment:
    if not staging.changes:
        raise DeployError("Nothing to deploy.")
    _check(game_running, anyway)
    paths = _Paths(game_dir)
    _check_slots(paths, staging)
    changes = [
        {"team_id": c.team_id, "team_name": c.team_name, "slot": c.slot, "kind": c.kind, "source": c.source}
        for c in staging.changes
    ]
    with _recorded(paths, home) as journal:
        _install(paths, journal, staging)
        _link(paths, journal, today or datetime.date.today())
        result = _finish(home, journal, journal.folder.name, changes)
        staging.keep_copy(journal.folder / "staged")  # for Re-apply after an Undo
    staging.clear()
    return result


def relink(
    game_dir: Path,
    home: Path,
    game_running: Callable[[], bool | None] = process.game_running,
    anyway: bool = False,
    today: datetime.date | None = None,
    bring_back: bool = False,
) -> Deployment:
    """writes again the app's block in map.txt and its root in sider.ini (after a Mod Studio Build); bring_back: also
    for the folders set aside by use_map"""
    _check(game_running, anyway)
    paths = _Paths(game_dir)
    back = [t for t, name in kitmap.all_app_folders(paths.kits) if name in paths.aside] if bring_back else []
    with _recorded(paths, home) as journal:
        if bring_back:
            paths.aside.clear()
            _write_aside(paths, journal)
        _link(paths, journal, today or datetime.date.today())
        return _finish(home, journal, journal.folder.name, [], brought_back=back)


def _other_kits(paths: _Paths) -> list[tuple[int, str]]:
    """the app's folders in use whose team gets other kits from map.txt"""
    kit_map = kitmap.load(paths.map)
    return [(t, name) for t, name in paths.app_folders() if not kitmap.names_app_folder(kit_map, t, name)]


def use_map(game_dir: Path, home: Path) -> Deployment:
    """map.txt stays as it is and is what counts: the app's folders it does not name are set aside. Only the app's own
    list of them is written, which the game does not read: it may be running"""
    paths = _Paths(game_dir)
    others = _other_kits(paths)
    paths.aside |= {name for _, name in others}
    with _recorded(paths, home) as journal:
        _write_aside(paths, journal)
        return _finish(home, journal, journal.folder.name, [], set_aside=[t for t, _ in others])


def set_aside(game_dir: Path) -> int:
    """how many of the app's kit folders are set aside"""
    return len(_Paths(game_dir).aside)


def status(game_dir: Path) -> Status:
    paths = _Paths(game_dir)
    block = kitmap.app_block(_read(paths.map)[0]) or []
    others = len(_other_kits(paths))
    roots = sider_ini.parse(_read(paths.ini)[0]).cpk_roots
    return Status(
        block_lost=others > 0 or any(not (paths.app_kits / name).is_dir() for _, name in block),
        root_lost=paths.root_used() and (not roots or roots[0] != APP_ROOT),
        other_kits=others,
    )


def _folder(home: Path, deploy_id: str) -> Path:
    return Path(home) / "deploys" / deploy_id


def _records(home: Path) -> list[Path]:
    """the folders of the deploys, newest first; one without its manifest was cut short, and is no deploy"""
    folder = Path(home) / "deploys"
    found = folder.iterdir() if folder.is_dir() else []
    return sorted((d for d in found if (d / "manifest.json").is_file()), reverse=True)


def _manifest(folder: Path) -> dict:
    return json.loads((folder / "manifest.json").read_text(encoding="utf-8"))


def _item(c: dict) -> str:
    if c.get("kind") == "source":
        return f"{c['team_name']}: kits from {c['source']}"
    if c.get("kind") == "team":
        return f"{c['team_name']}: all its kits"
    if c.get("kind") == REMOVE:
        return f"{c['team_name']}: {kits.slot_name(c['slot'])} removed"
    what = {"crest": "crest", "emblem": "logo"}.get(c["slot"]) or kits.slot_name(c["slot"])
    return f"{c['team_name']}: {what}"


def history(home: Path) -> list[Deployment]:
    """every deploy recorded, newest first (undone ones too)"""
    out = []
    for d in _records(home):
        m = _manifest(d)
        undone = m.get("undone", False)
        out.append(
            Deployment(
                m["id"],
                len(m["changes"]),
                len(m["files"]),
                sum(c.get("kind") == "logo" for c in m["changes"]),
                sum(c.get("kind") == "team" for c in m["changes"]),
                undone=undone,
                reapply=undone and bool(m["changes"]) and (d / "staged").is_dir(),
                items=tuple(_item(c) for c in m["changes"]),
                size=sum(f.stat().st_size for f in d.rglob("*") if f.is_file()),
                own_map="set_aside" in m,
            )
        )
    return out


def installed_all(home: Path) -> dict[int, dict[str, str]]:
    """team -> slot -> the source of the kit the app has in the game now: the newest deploy not undone that installed
    it (a kit no deploy installed is not here: the game has its own; nor one set aside since by use_map)"""
    out: dict[int, dict[str, str]] = {}
    aside: set[int] = set()
    back: set[int] = set()
    replaced: set[int] = set()  # teams that got all their kits anew: those of the deploys before are gone
    for d in _records(home):
        m = _manifest(d)
        if m.get("undone", False):
            continue
        back.update(m.get("brought_back", []))
        aside.update(t for t in m.get("set_aside", []) if t not in back)
        for c in m["changes"]:
            if c.get("kind") not in ("logo", "source", "team") and c["team_id"] not in aside | replaced:
                source = None if c.get("kind") == REMOVE else c["source"]  # taken away: not the one before it either
                out.setdefault(c["team_id"], {}).setdefault(c["slot"], source)
        replaced.update(c["team_id"] for c in m["changes"] if c.get("kind") == "team")
    there = {t: {s: source for s, source in its.items() if source is not None} for t, its in out.items()}
    return {t: its for t, its in there.items() if its}


def installed(home: Path, team_id: int) -> dict[str, str]:
    """slot -> the source of the team's kit the app has in the game now (installed_all)"""
    return installed_all(home).get(team_id, {})


def _prune(path: Path, stop: set[Path]) -> None:
    """removes the empty folders above a removed file, up to the folders the app writes into"""
    parent = path.parent
    while parent not in stop and parent.is_dir() and not any(parent.iterdir()):
        parent.rmdir()
        parent = parent.parent


def _changed(paths: _Paths, manifests: list[dict]) -> list[str]:
    """the files of the deploys to undo (newest first) that no longer hold what the newest of them wrote"""
    expected: dict[str, str | None] = {}
    for m in manifests:
        for entry in m["files"]:
            if "after" in entry:  # recorded by an older version of the app: nothing to check
                expected.setdefault(entry["path"], entry["after"])
    return sorted(rel for rel, after in expected.items() if _hash(paths.sider / rel) != after)


def _restore(paths: _Paths, folder: Path, entry: dict) -> None:
    """one file as it was before the deploy recorded in folder"""
    target = paths.sider / entry["path"]
    if entry["existed"]:
        target.parent.mkdir(parents=True, exist_ok=True)  # an emptied kit folder may have been removed
        shutil.copy2(folder / "before" / entry["path"], target)
    else:
        target.unlink(missing_ok=True)
        _prune(target, {paths.kits, paths.sider / "livecpk", paths.sider})


def _check_writable(paths: _Paths, manifests: list[dict]) -> None:
    """raises OSError, before anything is put back, when a file cannot be written (the game may keep it open)"""
    for path in {paths.sider / entry["path"] for m in manifests for entry in m["files"]}:
        if path.is_file():
            path.open("r+b").close()


def _put_back(paths: _Paths, folder: Path, manifest: dict) -> None:
    for entry in reversed(manifest["files"]):
        _restore(paths, folder, entry)
    shutil.rmtree(folder / "before", ignore_errors=True)  # no longer needed: what stays is for Re-apply
    _write_manifest(folder, {**manifest, "undone": True})


def undo(
    game_dir: Path,
    home: Path,
    game_running: Callable[[], bool | None] = process.game_running,
    anyway: bool = False,
    to: str | None = None,
    force: bool = False,
) -> list[Deployment]:
    """puts back what the deploys (and relinks) still installed changed, newest first, down to the deploy `to`
    (default: the last one only). Raises FilesChanged, before writing anything, when another tool changed a file
    since (force: put them back anyway). Returns the deploys undone."""
    installed = [d for d in history(home) if not d.undone]
    if to is None and installed:
        to = installed[0].id
    ids = [d.id for d in installed]
    if to not in ids:
        raise NothingToUndo("That deploy is already undone." if to else "Nothing to undo.")
    chosen = installed[: ids.index(to) + 1]
    _check(game_running, anyway)
    paths = _Paths(game_dir)
    manifests = [_manifest(_folder(home, d.id)) for d in chosen]
    changed = _changed(paths, manifests)
    if changed and not force:
        raise FilesChanged(changed)
    _check_writable(paths, manifests)
    for d, m in zip(chosen, manifests):
        _put_back(paths, _folder(home, d.id), m)
    return chosen


def reapply(home: Path, deploy_id: str, staging: Staging) -> list:
    """stages again the changes of an undone deploy (they replace what is staged for the same kits); returns them"""
    folder = _folder(home, deploy_id)
    m = _manifest(folder)
    if not m.get("undone", False):
        raise DeployError("That deploy is still installed: undo it first.")
    if not m["changes"] or not (folder / "staged").is_dir():
        raise DeployError("That deploy has nothing to re-apply.")
    return staging.take(folder / "staged")


def to_clear(deploys: list[Deployment], chosen: set[str]) -> set[str]:
    """the deploys to delete from the history for the chosen ones: a deploy still installed takes with it the older
    installed ones (going back to them needs it undone first)"""
    out = set(chosen)
    installed = [d.id for d in deploys if not d.undone]  # newest first
    for i, d in enumerate(installed):
        if d in chosen:
            out.update(installed[i:])
    return out


def clear_history(home: Path, chosen: set[str]) -> set[str]:
    """deletes the records of the chosen deploys (and what to_clear adds): they can no longer be undone or re-applied;
    the game files are not touched. Returns the deploys deleted."""
    gone = to_clear(history(home), chosen)
    for deploy_id in gone:
        shutil.rmtree(_folder(home, deploy_id))
    return gone
