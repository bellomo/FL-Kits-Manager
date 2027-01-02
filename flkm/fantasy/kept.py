"""The sets of fantasy kits the user accepted for a team, all of them: each is one of the places the team's kits can
come from ("Kits from", on its page), so that one can be tried after the other.
<app data>/fantasy_kept/<team id>/<number>/:

    kits/       a kitserver folder: the whole one, or only the slots made when the others stay
    kept.json   when, which slots, whether they are all the team's, what its other kits came from

A set is called "Fantasy kits #<number>"; a number is never given twice. The ones a Deploy put in the game before there
were sets are called "Fantasy kits": number 0, kept the first time another set takes their place (adopt)."""

import datetime
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from flkm.fantasy import install
from flkm.game import kits
from flkm.kit_sources import SOURCE_FILE
from flkm.photokit import kitfolder

SOURCE = "Fantasy kits"


@dataclass(frozen=True)
class Kept:
    name: str  # as "Kits from" and the changes call it
    folder: Path
    made: str  # when (ISO time), "" when not known
    slots: tuple[str, ...]
    whole: bool  # all the team's kits; else the others come from base
    base: str  # a kitserver folder as map.txt names it, "Game", or another set

    @property
    def kits(self) -> Path:
        return self.folder / "kits"

    @property
    def label(self) -> str:
        """for the user: its name, when, and which kits when not all"""
        when = f" · {datetime.datetime.fromisoformat(self.made):%d/%m/%Y %H:%M}" if self.made else ""
        return self.name + when + ("" if self.whole else f" ({', '.join(map(kits.slot_name, self.slots))})")


def _team(home: Path, team_id: int) -> Path:
    return Path(home) / "fantasy_kept" / str(team_id)


def _name(n: int) -> str:
    return f"{SOURCE} #{n}" if n else SOURCE


def number(name: str) -> int:
    return int(name.rpartition("#")[2]) if "#" in name else 0


def _read(folder: Path) -> Kept | None:
    try:
        says = json.loads((folder / "kept.json").read_text(encoding="utf-8"))
        return Kept(_name(int(folder.name)), folder, says["made"], tuple(says["slots"]), says["whole"], says["base"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def sets(home: Path, team_id: int) -> list[Kept]:
    """the team's sets, the oldest first"""
    folder = _team(home, team_id)
    found = [d for d in folder.iterdir() if d.name.isdigit()] if folder.is_dir() else []
    return [k for d in sorted(found, key=lambda d: int(d.name)) if (k := _read(d))]


def _files(folder: Path) -> dict[str, bytes]:
    return {f.relative_to(folder).as_posix(): f.read_bytes() for f in folder.rglob("*") if f.is_file()}


def _write(folder: Path, files: dict[str, bytes], **says) -> Kept:
    for name, data in files.items():
        (folder / "kits" / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / "kits" / name).write_bytes(data)
    (folder / "kept.json").write_text(json.dumps(says, indent=2), encoding="utf-8")  # last: a set cut short is none
    return _read(folder)


def keep(home: Path, team_id: int, built: Path, slots, whole: bool, base: str, made: str | None = None) -> Kept:
    """the kits just accepted as a new set; the same ones accepted again are the set they already are"""
    files = {n: data for n, data in _files(built).items() if whole or n.split("/")[0] in slots}
    for k in sets(home, team_id):
        if (k.slots, k.whole) == (tuple(slots), whole) and _files(k.kits) == files:
            return k
    team = _team(home, team_id)
    last = team / "last.txt"
    n = 1 + (int(last.read_text(encoding="utf-8")) if last.is_file() else 0)
    team.mkdir(parents=True, exist_ok=True)
    last.write_text(str(n), encoding="utf-8")
    made = made or datetime.datetime.now().isoformat(timespec="seconds")
    return _write(team / str(n), files, made=made, slots=list(slots), whole=whole, base=base)


def adopt(home: Path, team_id: int, folder: Path) -> None:
    """the fantasy kits the game has from before there were sets, whose folder is this: another set takes their place"""
    if any(k.name == SOURCE for k in sets(home, team_id)):
        return
    files = {n: data for n, data in _files(folder).items() if n != SOURCE_FILE}
    slots = sorted((d.parent.name for d in folder.glob("*/config.txt")), key=kits._slot_key)
    _write(_team(home, team_id) / "0", files, made="", slots=slots, whole=True, base="")


def delete(home: Path, team_id: int, name: str) -> None:
    for k in sets(home, team_id):
        if k.name == name:
            shutil.rmtree(k.folder)


def can_delete_kit(k: Kept, slot: str) -> bool:
    """a whole set keeps a shirt and a goalkeeper's kit, without which it cannot go into the game"""
    return not k.whole or sum(s[0] == slot[0] for s in k.slots) > 1


def delete_kit(home: Path, team_id: int, k: Kept, slot: str) -> None:
    """one kit of a set; the set too, when it was its only one"""
    if k.slots == (slot,):
        delete(home, team_id, k.name)
        return
    take_out(k.kits, slot)
    says = json.loads((k.folder / "kept.json").read_text(encoding="utf-8"))
    says["slots"].remove(slot)
    (k.folder / "kept.json").write_text(json.dumps(says, indent=2), encoding="utf-8")


def take_out(folder: Path, slot: str) -> None:
    """a kit out of a kitserver folder of the app's, and of its lists"""
    shutil.rmtree(folder / slot)
    for path in (p for p in (folder / "order.ini", folder / "gk_order.ini") if p.is_file()):
        path.write_text(kitfolder.without_slot(path.read_text(encoding="utf-8-sig"), slot), encoding="utf-8")


def marked(notice: str, name: str) -> str:
    """the text of a kit's mark (install.MARK), with the set it is of"""
    return f"{notice}\nKept as: {name}\n"


def of_kit(folder: Path | None, slot: str) -> str | None:
    """the set a kit of the team's folder in the game is of"""
    mark = folder / slot / install.MARK if folder else None
    text = mark.read_text(encoding="utf-8") if mark and mark.is_file() else ""
    return next((line.removeprefix("Kept as: ") for line in text.splitlines() if line.startswith("Kept as: ")), None)


def in_folder(some: list[Kept], folder: Path | None) -> str | None:
    """the newest of these sets all of whose kits the team's folder in the game has, by their marks"""
    return next((k.name for k in reversed(some) if all(of_kit(folder, slot) == k.name for slot in k.slots)), None)
