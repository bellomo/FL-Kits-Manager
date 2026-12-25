"""Packs of Football Manager 3D kits, whole: which image is which club's kit, the game's teams they are for (by the
table of fm_ids.py), and every team converted.

- read: a pack's config.xml files say which image goes to graphics/pictures/team/<FM id>/kit_textures/<kit>; images
  named <FM id>_<kit>_3d.png need no config. Kits: home, away, third, gk_home, gk_away, gk_third.
- teams, write_list, read_list: the teams of the pack, as a list the user can correct or write by hand (TSV: fl_id,
  slot, image).
- build: each team's kitserver folder (the one the game uses now, with the kits converted put in: fm3d.py,
  kitfolder.py) in <out>\\<country>\\<league>\\<team>, and <out>\\map.txt, the lines to add at the end of the game's
  map.txt once <out> is in content\\kits. A team with the game's own kits is left as it is; one without any kit in the
  game is made like the home kit of a model team (its config.txt, its fonts). Nothing is written into the game.
"""

import re
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from PIL import Image

from flkm.fantasy.install import safe
from flkm.fm_ids import Pair, read_tsv, write_tsv
from flkm.game import kitmap
from flkm.photokit import PhotoKitError, fm3d, kitfolder

SLOTS = {"home": "p1", "away": "p2", "third": "p3", "gk_home": "g1", "gk_away": "g2", "gk_third": "g3"}
LIST = ("fl_id", "slot", "image")
_RECORD = re.compile(r'from="([^"]+)"\s+to="[^"]*team/\s*(\d+)/kit_textures/(\w+)"', re.IGNORECASE)
_NAMED = re.compile(r"(\d+)_(\w+)_3d$", re.IGNORECASE)


def read(pack) -> dict[str, dict[str, Path]]:
    """FM id -> slot -> its image"""
    pack = Path(pack)
    if not pack.is_dir():
        raise PhotoKitError(f"no folder {pack}")
    images: dict[str, list[Path]] = {}
    for p in sorted(pack.rglob("*.png")):
        images.setdefault(p.stem.lower(), []).append(p)

    def image(folder: Path, name: str) -> Path | None:
        beside = folder / f"{name}.png"
        if beside.is_file():
            return beside
        same = images.get(PureWindowsPath(name).name.lower(), [])
        return next((p for p in same if p.is_relative_to(folder)), same[0] if same else None)

    out: dict[str, dict[str, Path]] = {}
    for config in sorted(pack.rglob("config.xml")):
        for name, fm_id, kit in _RECORD.findall(config.read_text(encoding="utf-8", errors="replace")):
            found = image(config.parent, name)
            if found and kit.lower() in SLOTS:
                out.setdefault(fm_id, {}).setdefault(SLOTS[kit.lower()], found)
    for stem, files in images.items():
        m = _NAMED.match(stem)
        if m and m.group(2) in SLOTS:
            out.setdefault(m.group(1), {}).setdefault(SLOTS[m.group(2)], files[0])
    if not out:
        raise PhotoKitError(f"no 3D kit of a club in {pack}")
    return out


def teams(pack: dict, ids: list[Pair], check: bool = False) -> tuple[dict[int, dict[str, Path]], list[str]]:
    """(team id -> slot -> image, the FM ids of no team) of a pack; check: also the pairs still to check"""
    pairs = [p for p in ids if p.fm_id in pack and (check or p.status == "sure")]
    known = {p.fm_id for p in pairs}
    return {p.team_id: pack[p.fm_id] for p in pairs}, [f for f in pack if f not in known]


def write_list(path, found: dict[int, dict[str, Path]], ids: list[Pair]) -> None:
    of = {p.team_id: p for p in ids}
    rows = [(t, slot, png, of[t].name, of[t].fm_id) for t, kits in found.items() for slot, png in kits.items()]
    write_tsv(path, (*LIST, "fl_name", "fm_id"), rows)


def read_list(path) -> dict[int, dict[str, Path]]:
    """images not given whole are beside the list"""
    out: dict[int, dict[str, Path]] = {}
    for r in read_tsv(path, LIST):
        if r["slot"] not in SLOTS.values():
            raise PhotoKitError(f"{Path(path).name}: {r['slot']} is not a kit ({', '.join(SLOTS.values())})")
        out.setdefault(int(r["fl_id"]), {})[r["slot"]] = Path(path).parent / r["image"]
    return out


@dataclass(frozen=True)
class Job:
    team_id: int
    label: str  # for the notes
    target: Path
    kits: dict  # slot -> the team's Kit now
    images: dict  # slot -> the FM image
    layout: str  # fm3d.LAYOUTS
    model: Path | None = None  # the kit folder of another team, for a team without kits


def convert_team(job: Job) -> tuple[Job, list[str], list[str]]:
    """(the job, the slots made, notes); without any slot made there is no folder"""
    textures, notes = {}, []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for slot, image in sorted(job.images.items()):
                try:
                    with Image.open(image) as img:
                        fm3d.check(img)
                        tex = fm3d.convert(img, job.layout)
                except (PhotoKitError, OSError) as e:
                    notes.append(f"{slot}: {e}")
                    continue
                textures[slot] = Path(tmp) / f"{slot}.png"
                tex.save(textures[slot], compress_level=1)
            if textures:
                notes += kitfolder.team_folder(job.target, job.team_id, job.kits, textures, job.model)
    except Exception as e:  # noqa: BLE001 one team's trouble must not stop the others
        shutil.rmtree(job.target, ignore_errors=True)
        return job, [], [*notes, f"not made: {e!r}"]
    return job, list(textures), notes


def _model(cat, team_id: int) -> Path:
    """the folder of the team's first kit"""
    folder = next((k.file.parent for k in cat.kits(team_id) if k.file), None)
    if folder is None or not (folder / "config.txt").is_file():
        raise PhotoKitError(f"team {team_id} has no kit folder: it cannot be the model")
    return folder


def _jobs(cat, found: dict, out: Path, layout: str, lines: dict[int, str], say, model: Path | None) -> list[Job]:
    taken = {folder.lower() for t, folder in lines.items() if t not in found}
    jobs = []
    for tid, images in found.items():
        team = cat.get(tid)
        if team is None:
            say(f"{tid}: not a team of this game")
            continue
        name = team.name.strip()
        kits = {k.slot: k for k in cat.kits(tid)}
        if not kits and model is None:
            say(f"{tid} {name}: no kits in the game: a model is needed")
            continue
        if kits and not any(k.file for k in kits.values()):
            say(f"{tid} {name}: the game's own kits, left as they are")
            continue
        parts = [safe(team.country or "No country"), safe(team.league or "No league"), safe(name)]
        if "\\".join([out.name, *parts]).lower() in taken:
            parts[-1] += f" {tid}"
        folder = "\\".join([out.name, *parts])
        taken.add(folder.lower())
        lines[tid] = folder
        jobs.append(Job(tid, f"{tid} {name}", out.joinpath(*parts), kits, images, layout, None if kits else model))
    return jobs


def build(
    cat, found: dict, out, layout: str, say, processes: int = 1, progress=None, model: int | None = None
) -> dict[int, list[str]]:
    """team id -> the slots made, of the teams found (team id -> slot -> image) into out; teams built there before stay.
    say(line): what was left out or changed, also written into notes.txt; progress(done, total, team);
    model: the team the ones without any kit are made like"""
    out = Path(out).resolve()
    if out.is_relative_to(Path(cat.files.game_dir).resolve()):
        raise PhotoKitError(f"--out must be outside the game: {out}")
    out.mkdir(parents=True, exist_ok=True)
    notes = []

    def note(line: str) -> None:
        notes.append(line)
        say(line)

    lines = {t: e.folder for t, e in kitmap.load(out / "map.txt").entries.items()}
    jobs = _jobs(cat, found, out, layout, lines, note, None if model is None else _model(cat, model))
    made = {}
    if processes == 1:
        results = map(convert_team, jobs)
        _collect(results, len(jobs), made, lines, note, progress)
    else:
        with ProcessPoolExecutor(processes) as pool:
            _collect(pool.map(convert_team, jobs), len(jobs), made, lines, note, progress)
    (out / "notes.txt").write_text("".join(f"{n}\n" for n in notes), encoding="utf-8")
    text = [f"# FM 3D kits: put this folder in content\\kits as {out.name}, these lines at the end of its map.txt"]
    text += [f'{t}, "{folder}"' for t, folder in sorted(lines.items())]
    (out / "map.txt").write_text("\n".join(text) + "\n", encoding="utf-8")
    return made


def _collect(results, total: int, made: dict, lines: dict, note, progress) -> None:
    for n, (job, slots, notes) in enumerate(results, 1):
        for x in notes:
            note(f"{job.label}: {x}")
        if slots:
            made[job.team_id] = slots
        elif not job.target.is_dir():  # one made before is still there
            del lines[job.team_id]
        if progress:
            progress(n, total, job.label)
