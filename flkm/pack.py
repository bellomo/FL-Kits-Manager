"""Kit packs as fans distribute them, read only: a folder or a zip with kitserver team folders.

A team folder has one sub folder per kit (p1, p2, ... players; g1, ... goalkeepers) with config.txt and its textures;
order.ini and gk_order.ini list the kits (else the kit folders are taken in order). The kit's texture is KitFile in
config.txt, else the file named u<id><slot>.ftex. The map lines to copy into map.txt (`186, "League\\Team"`), when the
pack has them in a .txt file, give the team's id in the patch the pack was made for: ids change between patches, so
match() checks each team by name too, and by the country and the league its folder is in. A pack may be a whole world:
thousands of teams, a hundred thousand files.
"""

import difflib
import functools
import os
import re
import unicodedata
import zipfile
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import numpy as np

from flkm.catalog import Team
from flkm.game.kits import KIT_FILE

_SLOT = re.compile(r"^[pg]\d+$")
READERS = 16  # small files read at the same time: one after the other the antivirus makes them slow
_MAP_LINE = re.compile(r'^\s*(\d+)\s*,\s*"([^"]+)"', re.MULTILINE)
# words that say what kind of club it is, not which one: left out when names are compared
_GENERIC = set(
    "fc ac afc cf sc ss ssc us as ac calcio club football futbol futebol fk sk bk cd ud sd rc rcd ca cs sv vfb vfl"
    " tsg bv sl sporting de del la el le the and".split()
)


ALIKE = 0.9  # how much of the spelling of two names is the same, for them to be the same name


class PackError(Exception):
    pass


@dataclass(frozen=True)
class PackTeam:
    path: str  # where the team folder is in the pack, folders separated by "/"
    name: str  # the folder's name
    slots: tuple[str, ...]  # its usable kits, in order
    map_id: int | None  # the team's id in the pack's map lines


def _slot_key(slot: str) -> tuple[bool, int]:
    return (slot[0] == "g", int(slot[1:]))


def _text(data: bytes) -> str:
    return data.decode("utf-8-sig", errors="replace")


def _join(*parts: str) -> str:
    """a path in the pack (the pack's root is the empty string)"""
    return "/".join(p for p in parts if p)


class Pack:
    def __init__(self, files: dict[str, Callable[[], bytes]], sizes: dict[str, int] | None = None):
        """files: path in the pack ("a/b/c.txt") -> function reading its bytes; sizes: path -> how many they are"""
        self._files, self._sizes = files, sizes or {}
        self._tree: dict[str, tuple[set[str], set[str]]] = {}  # folder -> names of its files and of its folders
        for path in files:
            folder, _, name = path.rpartition("/")
            self._tree.setdefault(folder, (set(), set()))[0].add(name)
            while folder:  # and the folders above
                above, _, name = folder.rpartition("/")
                known = above in self._tree and name in self._tree[above][1]
                self._tree.setdefault(above, (set(), set()))[1].add(name)
                folder = "" if known else above
        small = [p for p in files if p.lower().endswith(".txt") or p.endswith(("/order.ini", "/gk_order.ini"))]
        with ThreadPoolExecutor(READERS) as pool:
            self._texts = dict(zip(small, map(_text, pool.map(self.read, small))))
        self._textures: dict[tuple[str, str], str] = {}
        self.teams = self._find_teams()

    @property
    def paths(self) -> list[str]:
        """every file in the pack"""
        return list(self._files)

    def read(self, path: str) -> bytes:
        try:
            return self._files[path]()
        except RuntimeError as e:  # zipfile: encrypted member
            raise PackError(f"The zip is password protected: extract it, then import the folder. ({e})") from e

    def _children(self, folder: str) -> tuple[set[str], set[str]]:
        """names of the files and of the folders directly in a folder of the pack"""
        return self._tree.get(folder, (set(), set()))

    def _texture(self, folder: str, slot: str) -> str | None:
        files, _ = self._children(_join(folder, slot))
        if "config.txt" not in files:
            return None
        named = KIT_FILE.search(self._texts[_join(folder, slot, "config.txt")])
        if named:
            name = named.group(1) + ".ftex"
            return name if name in files else None
        default = sorted(f for f in files if re.fullmatch(rf"u\d+{slot}\.ftex", f))
        return default[0] if default else None

    def _find_teams(self) -> list[PackTeam]:
        folders = sorted({str(PurePosixPath(p).parent.parent) for p in self._files if p.endswith("/config.txt")})
        map_ids = self._map_ids()
        teams = []
        for folder in folders:
            folder = "" if folder == "." else folder
            files, subfolders = self._children(folder)
            textures = {s: self._texture(folder, s) for s in subfolders if _SLOT.match(s)}
            found = {s: name for s, name in textures.items() if name}
            self._textures |= {(folder, s): name for s, name in found.items()}
            listed = [
                line.strip()
                for name in ("order.ini", "gk_order.ini")
                if name in files
                for line in self._texts[_join(folder, name)].splitlines()
                if line.strip()
            ]
            slots = tuple(s for s in listed if s in found) if listed else tuple(sorted(found, key=_slot_key))
            if slots:
                name = PurePosixPath(folder).name
                teams.append(PackTeam(folder, name, slots, map_ids.get(folder.casefold())))
        return teams

    def _map_ids(self) -> dict[str, int]:
        """team folder (lower case) -> id, from the map lines in the pack's .txt files"""
        lines = []
        for path, text in self._texts.items():
            if path.lower().endswith(".txt") and not path.lower().endswith("/config.txt"):
                lines += _MAP_LINE.findall(text)
        folders = {str(PurePosixPath(p).parent.parent).casefold() for p in self._files if p.endswith("/config.txt")}
        ends: dict[str, list[str]] = {}  # the last parts of a folder, one or more -> the folders that end so
        for folder in folders:
            parts = folder.split("/")
            for i in range(len(parts)):
                ends.setdefault("/".join(parts[i:]), []).append(folder)
        out = {}
        for team_id, target in lines:
            for folder in ends.get(target.replace("\\", "/").strip("/").casefold(), ()):
                out[folder] = int(team_id)
        return out

    def size(self, team: PackTeam) -> int:
        """bytes of the team's kits"""
        folders = [_join(team.path, slot) for slot in team.slots]
        return sum(self._sizes[_join(f, name)] for f in folders for name in self._children(f)[0])

    def texture_name(self, team: PackTeam, slot: str) -> str:
        return self._textures[(team.path, slot)]

    def kit_files(self, team: PackTeam, slot: str) -> dict[str, bytes]:
        """the files of one kit: name -> bytes"""
        files, _ = self._children(_join(team.path, slot))
        return {name: self.read(_join(team.path, slot, name)) for name in sorted(files)}


def _safe(name: str) -> bool:
    parts = PurePosixPath(name).parts
    return bool(parts) and not name.startswith(("/", "\\")) and ".." not in parts and ":" not in parts[0]


def _below(folder, name: str) -> Iterable[tuple[str, str, int]]:
    """the files of a folder and of those in it: path in the pack, file, size"""
    with os.scandir(folder) as entries:
        for e in entries:
            if e.is_dir():
                yield from _below(e.path, _join(name, e.name))
            else:
                yield _join(name, e.name), e.path, e.stat().st_size


def open_pack(source: Path) -> Pack:
    """a pack from a folder or a .zip file"""
    source = Path(source)
    if source.is_dir():
        found = sorted((path, file, size) for path, file, size in _below(source, source.name))
        return Pack({path: Path(file).read_bytes for path, file, _ in found}, {path: size for path, _, size in found})
    if not source.is_file():
        raise PackError(f"{source} not found.")
    try:
        archive = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError) as e:
        raise PackError(f"{source} cannot be read as a zip: {e}") from e
    sizes = {i.filename: i.file_size for i in archive.infolist() if not i.is_dir() and _safe(i.filename)}
    return Pack({n: (lambda n=n: archive.read(n)) for n in sizes}, sizes)


# --- matching ---------------------------------------------------------------------------------------------------------


@functools.lru_cache(50_000)
def _plain(name: str) -> tuple[str, ...]:
    """its words, lower case, without accents and signs"""
    folded = "".join(c for c in unicodedata.normalize("NFKD", name.casefold()) if not unicodedata.combining(c))
    return tuple(w for w in re.split(r"[^a-z0-9]+", folded.replace("&", " and ")) if w)


def _words(name: str) -> list[str]:
    return [w for w in _plain(name) if w not in _GENERIC]


def same_name(a: str, b: str) -> bool:
    """whether two names are the same team's: the same words leaving out FC, Calcio, ... (one name may have more
    words, like a year), or nearly the same spelling"""
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    if set(wa) <= set(wb) or set(wb) <= set(wa):
        return True
    return _alike(wa, wb) >= ALIKE


def _alike(a: list[str], b: list[str]) -> float:
    """how much of their spelling is the same, 0 to 1"""
    return difflib.SequenceMatcher(None, " ".join(a), " ".join(b)).ratio()


@dataclass(frozen=True)
class Match:
    pack_team: PackTeam
    team: Team | None  # the game's team it goes to
    how: str  # "id and name", "name", "id", "none"
    sure: bool  # False: the user should check it
    note: str = ""


class _Names:
    """the game's teams, to find quickly the ones with nearly a name: same_name is asked only of those it could fit"""

    def __init__(self, teams: list[Team]):
        self.teams = teams
        self.by_name: dict[tuple, list[Team]] = {}
        for t in teams:
            self.by_name.setdefault(_plain(t.name), []).append(t)
        self.by_word: dict[str, set[int]] = {}
        for i, t in enumerate(self.teams):
            for w in _words(t.name):
                self.by_word.setdefault(w, set()).add(i)
        self.letters = np.array([self._letters(_words(t.name)) for t in self.teams]).reshape(-1, 37)
        self.long = self.letters.sum(1)

    @staticmethod
    def _letters(words: list[str]) -> np.ndarray:
        """how many times each letter, digit and space is in a name"""
        codes = np.frombuffer(" ".join(words).encode(), np.uint8)
        return np.bincount(np.where(codes == 32, 36, np.where(codes < 58, codes - 22, codes - 97)), minlength=37)

    def like(self, name: str) -> list[Team]:
        words = _words(name)
        if not words:  # FC, SV Sporting: nothing that says which one, only the whole name
            return self.by_name.get(_plain(name), []) if name else []
        near = set().union(*(self.by_word.get(w, ()) for w in words))
        letters = self._letters(words)
        # the spelling is the same for ALIKE of it only when the letters are, whatever their order
        other = np.abs(self.letters - letters).sum(1)
        near |= set(np.flatnonzero(other <= (1 - ALIKE) * (self.long + letters.sum()) + 1e-6).tolist())
        return [self.teams[i] for i in sorted(near) if same_name(name, self.teams[i].name)]


def _of_the_folder(named: list[Team], where: set) -> list[Team]:
    """of teams with nearly the same name, those of the country and of the league the folder is in, if there are any"""
    for of in (lambda t: t.country, lambda t: t.league):
        named = [t for t in named if of(t) and _plain(of(t)) in where] or named
    return named


def match(pack_teams: list[PackTeam], game_teams: list[Team]) -> list[Match]:
    by_id = {t.id: t for t in game_teams}
    names, countries = _Names(game_teams), {_plain(t.country) for t in game_teams if t.country}
    out = []
    for pt in pack_teams:
        id_team = by_id.get(pt.map_id) if pt.map_id is not None else None
        same = names.like(pt.name)
        where = {_plain(folder) for folder in pt.path.split("/")[:-1]}
        words = _words(pt.name)
        named = sorted(  # the same words first, then the nearest spelling
            _of_the_folder(same, where),
            key=lambda t: (set(_words(t.name)) != set(words), -_alike(words, _words(t.name)), _words(t.name)),
        )
        whole = [t for t in named if _plain(t.name) == _plain(pt.name)]
        named = whole if len(whole) == 1 else named
        if id_team is not None and id_team in same:
            out.append(Match(pt, id_team, "id and name", True))
        elif named:
            notes = [f"the pack's id {pt.map_id} is {id_team.name} in this game"] if id_team else []
            if len(named) > 1:
                notes.append("also " + ", ".join(t.name for t in named[1:]))
            more = set(words) - set(_words(named[0].name))
            if _alike(words, _words(named[0].name)) < ALIKE and not all(w.isdigit() for w in more):
                notes.append(f"named {named[0].name} in this game")  # Milan Futuro is not AC Milan
            country = named[0].country
            if country and where & countries and _plain(country) not in where:
                notes.append(f"of {country} in this game")
            out.append(Match(pt, named[0], "name", not notes, "; ".join(notes)))
        elif id_team is not None:
            out.append(Match(pt, id_team, "id", False, f"named {id_team.name} in this game"))
        else:
            out.append(Match(pt, None, "none", False, "no team with this id or name"))
    return out
