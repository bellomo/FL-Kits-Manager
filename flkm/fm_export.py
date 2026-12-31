"""Kits of the game for Football Manager: each kit of the teams chosen as

- 2d: a kit image of the FC'12 template, a PNG of 420 pixels, the shirt from the front on a transparent background
  (posters/shirt.py);
- 3d: a 3D kit of FM27, a PNG of 2048 pixels with the shirt, the shorts and the socks (photokit/fm3d.py).

    <out>\\2D\\<country>\\<league>\\<team>\\<team>_home.png
    <out>\\3D\\<country>\\<league>\\<team>\\<team>_home_3d.png

Of a team whose FM id is known (the table of fm_ids.py) the images begin with the id, and a config.xml beside them tells
FM whose they are: the folder works as it is in FM's graphics folder. FM has a home, an away and a third kit: a fourth
is made too, but is not in the config. The game is only read.
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from flkm.fantasy import cloth
from flkm.fantasy.install import safe
from flkm.fm_packs import SLOTS
from flkm.photokit import PhotoKitError, fm3d
from flkm.posters import shirt
from flkm.posters.shirts import collar_of, game_collars

FORMATS = {"2d": "2D", "3d": "3D"}  # format -> its folder
NAMES = {slot: name for name, slot in SLOTS.items()}
KITS_2D = ("home", "away", "third")  # the kit images FM shows
PLACE = {"2d": "graphics/pictures/team/{}/kits/{}", "3d": "graphics/pictures/team/{}/kit_textures/{}"}
CONFIG = """<record>
\t<boolean id="preload" value="false"/>
\t<boolean id="amap" value="false"/>

\t<list id="maps">
{}
\t</list>
</record>
"""


@dataclass
class Exported:
    teams: int = 0  # with at least an image made
    images: int = 0
    skipped: list[str] = field(default_factory=list)  # teams without any kit
    notes: list[str] = field(default_factory=list)  # kits not made, and why


def kit_name(slot: str) -> str:
    """home, away, third, gk_home, ... as FM calls them; kit4, gk4, ... the ones it has not got"""
    return NAMES.get(slot) or f"{'gk' if slot[0] == 'g' else 'kit'}{slot[1:]}"


def config(kind: str, fm_id: str, files: dict[str, str]) -> str:
    """the config.xml of a team's folder; files: kit name -> its image, without .png"""
    known = KITS_2D if kind == "2d" else tuple(SLOTS)
    lines = [
        f'\t\t<record from="{files[name]}" to="{PLACE[kind].format(fm_id, name)}"/>' for name in known if name in files
    ]
    return CONFIG.format("\n".join(lines))


def _folders(teams) -> dict[int, Path]:
    """team id -> its folder in each format's; two teams of the same name are told apart by their id"""
    out, taken = {}, set()
    for t in teams:
        name = safe(t.name)
        folder = Path(safe(t.country or "No country"), safe(t.league or "No league"), name)
        if str(folder).lower() in taken:
            folder = folder.with_name(f"{name} {t.id}")
        taken.add(str(folder).lower())
        out[t.id] = folder
    return out


def export(cat, teams, out, formats=tuple(FORMATS), ids=None, tell=lambda done, total: None, stop=None, jobs: int = 1):
    """the kits the teams wear in the game into out, as images of those formats; what was made (Exported).
    ids: team id -> FM id; tell(done, total) after each team; stop (an Event): no other team is begun"""
    out, ids, stop = Path(out).resolve(), ids or {}, stop or threading.Event()
    if out.is_relative_to(Path(cat.files.game_dir).resolve()):
        raise PhotoKitError(f"the folder must be outside the game: {out}")
    done, own, folders = Exported(), game_collars(cat.files), _folders(teams)
    kits = {t.id: cat.kits(t.id) for t in teams}
    real = {}
    with ThreadPoolExecutor(jobs) as pool:
        if "2d" in formats:
            cloth.ready(cat.files)
            real = shirt.measured(cat.files, [collar_of(k, own) for some in kits.values() for k in some], pool.map)

        def one(team) -> tuple[int, list[str]]:
            """(images made, notes)"""
            if stop.is_set():
                return 0, []
            made, notes = {kind: {} for kind in formats}, []
            stem = ids.get(team.id) or safe(team.name)
            for kit in kits[team.id]:
                name = kit_name(kit.slot)
                try:
                    texture, collar = kit.picture(fm3d.SIDE), collar_of(kit, own)
                    for kind in formats:
                        file = f"{stem}_{name}" + ("_3d" if kind == "3d" else "")
                        folder = out / FORMATS[kind] / folders[team.id]
                        folder.mkdir(parents=True, exist_ok=True)
                        image = shirt.fm_image(texture, real[collar]) if kind == "2d" else fm3d.to_fm(texture, collar)
                        image.save(folder / f"{file}.png")
                        made[kind][name] = file
                except (OSError, ValueError) as e:
                    notes.append(f"{team.id} {team.name.strip()}, {name}: {e}")
            for kind, files in made.items():
                if files and team.id in ids:
                    text = config(kind, ids[team.id], files)
                    (out / FORMATS[kind] / folders[team.id] / "config.xml").write_text(text, encoding="utf-8")
            return sum(map(len, made.values())), notes

        for n, (images, notes) in enumerate(pool.map(one, teams), 1):
            done.images += images
            done.teams += bool(images)
            done.notes += notes
            tell(n, len(teams))
    done.skipped = [t.name.strip() for t in teams if not kits[t.id]]
    return done
