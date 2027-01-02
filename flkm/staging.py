"""The staging area: kits chosen to replace the game's, kept (with a copy of each file) until Deploy installs them.

<folder>/staging.json lists the changes. A change is one kit of one team, either
- "texture": a new texture only, <folder>/files/u<team><slot>.ftex (Replace…), or
- "kit": a whole kitserver kit from a pack, <folder>/files/u<team><slot>/ with config.txt and its textures.
- "logo": a team's crest (slot "crest") or a competition's logo (slot "emblem", team_id = the competition's id),
  <folder>/files/<slot>_<id>/<game path of each PNG>.
- "source": where all the team's kits come from (slot "source", no files): a kitserver folder as map.txt names it,
  or "Game" for the game's own kits (kit_sources.py).
- "team": all the kits of a team (slot "team"), <folder>/files/team_<id>/, a whole kitserver folder that takes the place
  of the one the team has (fantasy kits).
- "remove": the team's kit of that slot taken away (no files).
A new change for the same kit replaces the old one; a new logo keeps the staged files it does not replace.
"""

import contextlib
import json
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from flkm.game import ftex, ftex_write, kits

LOGO_FOLDER = "common/render/symbol/"  # crests and competition logos are below this game folder
SOURCE = "source"  # the slot of a source change
TEAM = "team"  # the slot of a change of all the team's kits

REMOVE = "remove"  # the kind of a change that takes a kit away


@dataclass(frozen=True)
class Change:
    team_id: int
    team_name: str
    slot: str
    file: str  # name of the copy in <folder>/files (a file for a texture, a folder for a kit)
    source: str  # where it comes from: the file the user chose, or the pack and its team folder
    kind: str = "texture"  # "texture", "kit", "logo", "source", "team" or "remove"
    texture: str = ""  # kit: the name of the kit's texture in its folder


def _plain(name: str) -> bool:
    return bool(name) and name not in (".", "..") and not any(c in name for c in "/\\:")


class Staging:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.changes: list[Change] = self._load()
        self._held = False  # together: the list is written once

    def _load(self) -> list[Change]:
        try:
            data = json.loads((self.folder / "staging.json").read_text(encoding="utf-8"))
            return [Change(**c) for c in data["changes"]]
        except (OSError, ValueError, TypeError, KeyError):
            return []

    @contextlib.contextmanager
    def together(self):
        """many changes one after the other: the list of them all is written at the end, not at each"""
        self._held = True
        try:
            yield
        finally:
            self._held = False
            self._save()

    def _save(self) -> None:
        if self._held:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        data = {"changes": [asdict(c) for c in self.changes]}
        (self.folder / "staging.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def path(self, change: Change) -> Path:
        return self.folder / "files" / change.file

    def texture_path(self, change: Change) -> Path:
        """the kit's texture: the file of a texture change, the texture in the folder of a kit change"""
        return self.path(change) / change.texture if change.kind == "kit" else self.path(change)

    def _drop(self, change: Change) -> None:
        target = self.path(change)
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink(missing_ok=True)

    def _put(self, change: Change) -> Change:
        instead = {SOURCE: TEAM, TEAM: SOURCE}.get(change.slot)  # all the kits from one place
        for old in [c for c in self.changes if c.team_id == change.team_id and c.slot in (change.slot, instead)]:
            if old.file != change.file:
                self._drop(old)
            self.changes.remove(old)
        self.changes.append(change)
        self._save()
        self.forget_aside(change.team_id, None if change.slot in (SOURCE, TEAM) else change.slot)
        return change

    # --- what the user took out of Deploy, still shown on the team's page to be added again ---

    @property
    def aside(self) -> "Staging":
        """a staging area of its own, that no Deploy reads"""
        return Staging(self.folder / "aside")

    def set_aside(self, team_id: int, slot: str) -> None:
        """a change out of Deploy, kept"""
        self._move(self, self.aside, team_id, slot)

    def bring_back(self, team_id: int, slot: str) -> None:
        """a change set aside, in Deploy again"""
        self._move(self.aside, self, team_id, slot)

    def copy_from(self, other: "Staging", team_id: int, slot: str) -> None:
        """stages a change of another area, which keeps it"""
        for change in [c for c in other.changes if (c.team_id, c.slot) == (team_id, slot)]:
            self._copy(other, change)

    @staticmethod
    def _move(here: "Staging", there: "Staging", team_id: int, slot: str) -> None:
        for change in [c for c in here.changes if (c.team_id, c.slot) == (team_id, slot)]:
            there._copy(here, change)
            here.remove(team_id, slot)

    def forget_aside(self, team_id: int, slot: str | None = None) -> None:
        """what was set aside of the team's slot, or of the whole team"""
        aside = self.aside
        for c in [c for c in aside.changes if c.team_id == team_id and slot in (None, c.slot)]:
            aside.remove(team_id, c.slot)

    def add(self, team_id: int, team_name: str, slot: str, src: Path, header: bytes | None = None) -> Change:
        """stages src (.ftex as it is, .png or .dds made into an FTEX with the header of the kit it replaces) as the
        texture of the team's slot; raises FtexError if src cannot be a kit texture"""
        data = ftex_write.kit_texture(Path(src), header)
        change = Change(team_id, team_name, slot, f"u{team_id}{slot}.ftex", str(src))
        self.path(change).parent.mkdir(parents=True, exist_ok=True)
        self.path(change).write_bytes(data)
        return self._put(change)

    def add_kit(
        self, team_id: int, team_name: str, slot: str, files: dict[str, bytes], texture: str, source: str
    ) -> Change:
        """stages a whole kit (file name -> bytes, texture = the kit's texture among them); raises ValueError for a
        file name with a folder in it or a missing texture, FtexError for a texture that cannot be read"""
        bad = [name for name in files if not _plain(name)]
        if bad:
            raise ValueError(f"Not a plain file name in the kit: {bad[0]!r}")
        if texture not in files:
            raise ValueError(f"The kit has no {texture}.")
        ftex.parse(files[texture])
        change = Change(team_id, team_name, slot, f"u{team_id}{slot}", source, kind="kit", texture=texture)
        self._drop(change)
        folder = self.path(change)
        folder.mkdir(parents=True)
        for name, data in files.items():
            (folder / name).write_bytes(data)
        return self._put(change)

    def add_logo(self, owner_id: int, name: str, slot: str, files: dict[str, bytes], source: str) -> Change:
        """stages logo files (game path -> PNG) of a team ("crest") or competition ("emblem"); files staged before
        for the same logo and not given again are kept. Raises ValueError for a path outside the logo folders."""
        for path in files:
            parts = path.split("/")
            if not path.startswith(LOGO_FOLDER) or not all(_plain(p) for p in parts):
                raise ValueError(f"Not a logo file: {path!r}")
        old = self.logo(slot, owner_id)
        merged = (self.logo_files(old) if old else {}) | files
        change = Change(owner_id, name, slot, f"{slot}_{owner_id}", source, kind="logo")
        self._drop(change)
        for path, data in merged.items():
            target = self.path(change) / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return self._put(change)

    def add_source(self, team_id: int, team_name: str, folder: str) -> Change:
        """stages where all the team's kits come from: a kitserver folder (as map.txt names it) or "Game"; all of them:
        none is to be taken away any more"""
        self._keep_all(team_id)
        return self._put(Change(team_id, team_name, SOURCE, f"{SOURCE}_{team_id}", folder, kind=SOURCE))

    def add_team(self, team_id: int, team_name: str, folder: Path, source: str) -> Change:
        """stages a whole kitserver folder, copied, in place of all the team's kits and of what was staged for them"""
        for slot in self.for_team(team_id):
            self.remove(team_id, slot)
        self._keep_all(team_id)
        change = Change(team_id, team_name, TEAM, f"{TEAM}_{team_id}", source, kind=TEAM)
        self._drop(change)
        shutil.copytree(folder, self.path(change))
        return self._put(change)

    def add_removal(self, team_id: int, team_name: str, slot: str) -> Change:
        """stages a kit to take away, in place of a new one staged for that slot"""
        return self._put(Change(team_id, team_name, slot, f"{REMOVE}_{team_id}{slot}", "", kind=REMOVE))

    def removed(self, team_id: int) -> set[str]:
        """the slots of the team's kits to take away"""
        return {c.slot for c in self.changes if c.team_id == team_id and c.kind == REMOVE}

    def _keep_all(self, team_id: int) -> None:
        for slot in self.removed(team_id):
            self.remove(team_id, slot)

    def team_for(self, team_id: int) -> Change | None:
        return next((c for c in self.changes if c.kind == TEAM and c.team_id == team_id), None)

    def team_kits(self, team_id: int) -> dict[str, kits.Kit]:
        """the kits of the whole folder staged for a team, by slot"""
        change = self.team_for(team_id)
        found = kits.folder_kits(team_id, self.path(change), change.source) if change else []
        return {k.slot: k for k in found}

    def source_for(self, team_id: int) -> Change | None:
        return next((c for c in self.changes if c.kind == SOURCE and c.team_id == team_id), None)

    def logo(self, slot: str, owner_id: int) -> Change | None:
        return next((c for c in self.changes if c.kind == "logo" and (c.slot, c.team_id) == (slot, owner_id)), None)

    def logo_files(self, change: Change) -> dict[str, bytes]:
        folder = self.path(change)
        return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}

    def for_team(self, team_id: int) -> dict[str, Change]:
        """the team's kits waiting for Deploy, by slot"""
        return {c.slot: c for c in self.changes if c.team_id == team_id and c.kind in ("texture", "kit")}

    def remove(self, team_id: int, slot: str) -> None:
        for c in [c for c in self.changes if (c.team_id, c.slot) == (team_id, slot)]:
            self._drop(c)
            self.changes.remove(c)
        self._save()

    def keep_copy(self, folder: Path) -> None:
        """copies the staged changes (list and files) to folder, a staging area of its own"""
        copy = Staging(folder)
        copy.folder.mkdir(parents=True, exist_ok=True)
        if (self.folder / "files").is_dir():  # not with source changes only
            shutil.copytree(self.folder / "files", copy.folder / "files")
        copy.changes = list(self.changes)
        copy._save()

    def take(self, folder: Path) -> list[Change]:
        """stages the changes of another staging area (keep_copy), replacing what is staged for the same kits"""
        other = Staging(folder)
        for change in other.changes:
            self._copy(other, change)
        return other.changes

    def _copy(self, other: "Staging", change: Change) -> None:
        self._drop(change)
        src, dst = other.path(change), self.path(change)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst)
        elif src.is_file():  # a source change has no file
            shutil.copy2(src, dst)
        self._put(change)

    def clear(self) -> None:
        for name in ("files", "aside"):
            shutil.rmtree(self.folder / name, ignore_errors=True)
        self.changes = []
        self._save()
