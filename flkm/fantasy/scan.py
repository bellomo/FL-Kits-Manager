"""Which teams need fantasy kits: every shirt the game shows now is looked at, and the generic ones are named with why:

S  a file of Mod Studio's kit maker (the same bytes as one in a folder with kitmaker.txt, or in a "made" folder)
P  its style in another file: flat cloth, only the crest
F  made by a fan pack's generator: flat cloth, a maker, at most a name in letters
M  missing (the goalkeeper's)

P and F are told by how little there is in the texture (its size in the file, flat cloth, no edges on the chest); what
that gets wrong was looked at by eye and is in the corrections (real_shirts, generic_shirts). The fantasy kits already
installed are not counted: the kits under them are."""

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from flkm.fantasy.tables import table
from flkm.game import kits
from flkm.game.ftex import FtexError

FONT = re.compile(r"_(back|leg|chest|name)\.ftex$", re.I)
PACK = "_FL26Megapack"  # where Mod Studio builds
SMALL = 150_000  # a texture of this many bytes or more has a real shirt's cloth in it
FAN = 43_500  # below: nothing but the crest
SHIRT = re.compile(r"[pg]\d")


def _hash(file: Path) -> str:
    return hashlib.md5(file.read_bytes()).hexdigest()


def drawn_files(kits_folder: Path, folders) -> set[str]:
    """the hashes of the shirts Mod Studio drew: those of its kit maker's folders. Only in its own pack: copies of those
    folders elsewhere keep kitmaker.txt with real shirts put in"""
    where = {p.parent for p in (kits_folder / PACK).rglob("kitmaker.txt")} | {kits_folder / f for f in folders}
    files = [p for d in sorted(where) for p in d.rglob("*.ftex") if not FONT.search(p.name)]
    with ThreadPoolExecutor(12) as pool:
        return set(pool.map(_hash, files))


def _edges(a) -> float:
    down, across = np.abs(a[1:, :-1] - a[:-1, :-1]).max(-1), np.abs(a[:-1, 1:] - a[:-1, :-1]).max(-1)
    return round(100 * float((np.maximum(down, across) > 70).mean()), 2)


def _three_colours(front) -> float:
    """how much of the front, without the crest, its three main colours cover"""
    top = front[:75].reshape(-1, 3)[np.tile(np.arange(front.shape[1]) < 170, 75)]
    left = np.concatenate([top, front[75:].reshape(-1, 3)])
    total, covered = len(left), 0
    for _ in range(3):
        if len(left) < 50:
            return (covered + len(left)) / total
        key = (left // 4).astype(int) @ np.array([4096, 64, 1])
        u, n = np.unique(key, return_counts=True)
        near = np.abs(left - left[key == u[n.argmax()]].mean(0)).max(-1) <= 6
        covered += near.sum()
        left = left[~near]
    return covered / total


def looks_generic(kit: kits.Kit) -> str | None:
    """P, F or None for a shirt that is no file of Mod Studio"""
    size = kit.file.stat().st_size
    if size >= SMALL:
        return None
    try:
        im = kit.picture(1024).convert("RGB").resize((1024, 1024))
    except (FtexError, OSError):
        return None
    a = np.asarray(im, np.float32)
    front = a[540:850, 345:680]
    step = [np.abs(np.diff(front, axis=i)).max(-1) <= 1.5 for i in (1, 0)]
    flat = float((step[0][1:] & step[1][:, 1:]).mean())
    if round(flat, 3) <= 0.9:
        return None
    maker = a[525:615, 345:490]
    off = float(np.abs(maker - np.median(maker, (0, 1))).max(-1).mean())
    if size < 92_000 and _edges(maker) < 0.03 and round(off, 1) < 1.5:
        return "P" if size < FAN else "F"
    return "F" if size < 82_000 and round(_three_colours(a[540:1000, 340:684]), 4) > 0.93 else None


def _team(job) -> tuple[int, dict]:
    team_id, folder, drawn = job
    real = table("corrections")["real_shirts"].get(str(team_id), [])
    found, have = {}, set()
    for k in kits.folder_kits(team_id, folder, ""):
        have.add(k.slot)
        if _hash(k.file) in drawn:
            found[k.slot] = "S"
        elif SHIRT.fullmatch(k.slot) and k.slot not in real and (why := looks_generic(k)):
            found[k.slot] = why
    unread = not have & {"g1", "p1"}  # a folder whose files are not where it says: nothing to go by
    if not unread and not any(s[0] == "g" for s in have):
        found["g1"] = "M"
    found |= table("corrections")["generic_shirts"].get(str(team_id), {})
    return team_id, dict(sorted(found.items(), key=lambda x: (x[0][0] == "g", x[0])))


def scan(kit_map, pool, only=None) -> dict[int, dict[str, str]]:
    """team id -> {generic shirt: why}, only teams with one; kit_map without the fantasy lines (install.base_map);
    pool: something with map (a process pool); only: these teams (None: all)"""
    made = {e.folder for e in kit_map.entries.values() if e.drawn}
    drawn = drawn_files(kit_map.kits_folder, made)
    jobs = [
        (t, kit_map.path_of(t), drawn)
        for t in kit_map.entries
        if (only is None or t in only) and kit_map.path_of(t).is_dir()
    ]
    return {t: found for t, found in pool.map(_team, jobs) if found}
