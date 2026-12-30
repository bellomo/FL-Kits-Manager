"""The fantasy kits in the game: folders under content/kits/FantasyKits and lines of map.txt, in two marked blocks: one
before the app's own block, one after it, for the teams the app has a line for (the last line of a team wins). When the
app's window deploys again its block goes last: then install once more.

map.txt is backed up first; undo takes the lines out and every team goes back to the kits it had (the folders stay on
disk, unused). The game must be closed. The kits may be shared for free only, with their notice (KITS_TERMS.md)."""

import datetime
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath

from flkm.fantasy import FantasyError
from flkm.game import kitmap, process
from flkm.game.files import GameFiles

TOP = "FantasyKits"
BLOCKS = (
    ("# >>> Fantasy kits (invented, personal use) >>>", "# <<< Fantasy kits <<<"),
    (
        "# >>> Fantasy kits 2: after the FL Kits Manager lines, which would win (install_coherent.py) >>>",
        "# <<< Fantasy kits 2 <<<",
    ),
)
APP = "# >>> FL Kits Manager"
MARK = "fantasy.txt"  # in the folder of a kit the app has deployed: it is an invented one
TERMS_URL = "https://github.com/bellomo/FL-Kits-Manager/blob/main/KITS_TERMS.md"
NOTICE = f"""FANTASY KIT - NOT REAL
Made with FL Kits Manager for SP Football Life 2027. This kit is fiction: no club has worn or approved it.
The pairings of clubs with kit makers and sponsors are invented: they imply no agreement or endorsement.
Not affiliated with any club, league, company, Konami or the makers of SP Football Life.
All names, crests and logos are the property of their respective owners; no rights to them are claimed or given.
To be used and shared for free only, with this notice: never for sale, no commercial use, no merchandise.
Terms: {TERMS_URL}
"""  # what the mark says; the mark counts by being there, and the ones of older versions are empty
_SLOT = re.compile(r"[pg]\d")
_ANEW = re.compile(r"- fantasy: ([a-z0-9, ]+)")  # the note of a line: which of the folder's kits are
_LINE = re.compile(r"\s*(\d+)\s*,")


def safe(name: str) -> str:
    """as the name of a folder"""
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip(" .")


def map_file(game: Path) -> Path:
    return GameFiles(game).sider_folder / "content" / "kits" / "map.txt"


def read(file: Path) -> list[str]:
    text = file.read_bytes().decode("utf-8-sig") if file.is_file() else ""
    return re.split(r"\r?\n", text)


def _id(line: str) -> int | None:
    m = _LINE.match(line)
    return int(m.group(1)) if m else None


def without(lines: list[str], ids=None) -> list[str]:
    """the lines with those teams' (None: all) taken out of the fantasy blocks; an empty block goes too"""
    lines = list(lines)
    for begin, end in BLOCKS:
        if begin not in lines:
            continue
        a = lines.index(begin)
        if end not in lines[a:]:
            raise FantasyError(f"map.txt: the line {end!r} is missing")
        b = lines.index(end, a)
        keep = [x for x in lines[a + 1 : b] if ids is not None and _id(x) not in ids]
        lines = lines[:a] + ([begin, *keep, end] if keep else []) + lines[b + 1 :]
    return lines


def base_map(file: Path, ids=None) -> kitmap.KitMap:
    """the map as it is without the fantasy lines, and without the app's for a team whose shirts there are all
    invented: the kits under them"""
    text = "\n".join(without(read(file), ids))
    found = kitmap.parse(text, kits_folder=file.parent)
    under = kitmap.parse(kitmap.with_app_block(text, [])).entries
    for t, entry in list(found.entries.items()):
        if _top(entry) == kitmap.APP_FOLDER and t in under and (folder := found.path_of(t)).is_dir():
            if all(s in fantasy_slots(entry, folder) for s in _slots(folder) if s[0] == "p"):
                found.entries[t] = under[t]
    return found


def _top(entry: kitmap.Entry) -> str:
    return next(iter(PureWindowsPath(entry.folder).parts), "")


def _slots(folder: Path) -> list[str]:
    return sorted(d.name for d in folder.iterdir() if _SLOT.fullmatch(d.name))


def fantasy_slots(entry: kitmap.Entry, folder: Path) -> list[str]:
    """the invented kits in a team's folder: those its line names (all, when it names none), or those the app marked
    when it deployed them"""
    if _top(entry) == TOP:
        named = _ANEW.search(entry.comment)
        only = named and named.group(1).replace(" ", "").split(",")
        return [s for s in _slots(folder) if not only or s in only]
    return [s for s in _slots(folder) if (folder / s / MARK).is_file()]


def _last(lines: list[str]) -> list[str]:
    """the second block after the app's, where it belongs, also when the app's window has deployed since"""
    begin, end = BLOCKS[1]
    app = next((i for i, x in enumerate(lines) if x.startswith(APP)), -1)
    if begin not in lines or lines.index(begin) > app:
        return lines
    a, b = lines.index(begin), lines.index(end) + 1
    rest = lines[:a] + lines[b:]
    at = len(rest) - (rest[-1] == "")
    return rest[:at] + lines[a:b] + rest[at:]


def with_teams(lines: list[str], folders: dict[int, tuple[Path, str]]) -> list[str]:
    """the lines with the fantasy lines of those teams: id -> (folder under FantasyKits, note)"""
    lines = _last(lines)
    old = kitmap.parse("\n".join(lines)).entries
    lines = without(lines, set(folders))
    app = next((i for i, x in enumerate(lines) if x.startswith(APP)), len(lines) - (lines[-1] == ""))
    late = {_id(x) for x in lines[app:]}
    rows = {t: f'{t}, "{TOP}\\{str(f).replace("/", chr(92))}"   # {note}' for t, (f, note) in folders.items()}
    for (begin, end), after in ((BLOCKS[1], True), (BLOCKS[0], False)):  # the later one first: places stay right
        new = [row for t, row in rows.items() if (t in late) == after]
        if not new:
            continue
        if begin not in lines:
            at = len(lines) - (lines[-1] == "") if after else app
            lines[at:at] = [begin, end]
        at = lines.index(end)
        lines[at:at] = new
    got = kitmap.parse("\n".join(lines)).entries
    for t, (f, _) in folders.items():
        if got[t].folder != f"{TOP}\\{f}".replace("/", "\\"):
            raise FantasyError(f"map.txt: another line wins for team {t}")
    if any(got.get(t) is None or got[t].folder != e.folder for t, e in old.items() if t not in folders):
        raise FantasyError("map.txt: the lines of other teams would change")
    return lines


def _closed(running) -> None:
    if running() is not False:
        raise FantasyError("the game is running (or its state is unknown): close it first; nothing was written")


def _write(file: Path, lines: list[str]) -> Path:
    """the map written whole, the old one kept beside it"""
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = file.with_name(f"map.txt.bak-{stamp}-fantasy")
    shutil.copy2(file, backup)
    new = file.with_name("map.txt.fantasy-new")
    new.write_bytes(b"\xef\xbb\xbf" + "\r\n".join(lines).encode("utf-8"))
    new.replace(file)
    return backup


def install(file: Path, teams: list[tuple], dry=False, running=process.game_running) -> Path | None:
    """teams: [(id, built folder, folder under FantasyKits, note)]. Copies the folders and writes the lines; returns the
    backup of map.txt (None: nothing to change there)"""
    lines = read(file)
    new = with_teams(lines, {t: (rel, note) for t, _, rel, note in teams})
    if dry:
        return None
    _closed(running)
    target = file.parent / TOP
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda t: shutil.copytree(t[1], target / t[2], dirs_exist_ok=True), teams))
    (target / MARK).write_text(NOTICE, encoding="utf-8")
    return _write(file, new) if new != lines else None


def undo(file: Path, ids=None, running=process.game_running) -> Path | None:
    """the lines of those teams (None: all) out of the map; returns the backup (None: there were none)"""
    lines = read(file)
    new = without(lines, ids)
    if new == lines:
        return None
    _closed(running)
    return _write(file, new)
