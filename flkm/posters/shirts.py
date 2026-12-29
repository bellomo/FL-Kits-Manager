"""The shirts of many kits drawn at once, each with the collar the game gives it (shirt.py), by several processes."""

import functools
import re
import struct
import threading
import zlib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

from PIL import Image, ImageFilter

from flkm.fantasy import cloth
from flkm.game import ftex
from flkm.game.kits import Kit
from flkm.photokit import fm
from flkm.posters import shirt, turned

PARAMETERS = "common/character0/model/character/uniform/team/UniformParameter.bin"
_RECORD = re.compile(rb"(\d+)_DEF_(\d)(?:st|nd|rd|th)(_realUni)?\.bin")
_COLLAR = re.compile(r"^\s*Collar\s*=\s*(\d+)", re.MULTILINE)


def game_collars(files) -> dict[tuple[int, str], int]:
    """(team, slot) -> collar of the kits without a config.txt, from the game's UniformParameter.bin: a record for each
    kit, the collar is its byte 20 (21: the winter one)"""
    found = files.find(PARAMETERS)
    if not found:
        return {}
    data = zlib.decompress(found.read()[16:])  # 16: the WESYS header
    count, start = struct.unpack_from("<II", data)
    out = {}
    for i in range(count):
        at, _, name = struct.unpack_from("<III", data, start + 12 * i)
        m = _RECORD.match(data[name : name + 40])
        if m and (m.group(3) or (int(m.group(1)), f"p{m.group(2).decode()}") not in out):
            out[int(m.group(1)), f"p{m.group(2).decode()}"] = data[at + 20]
    return out


def collar_of(kit: Kit, own: dict) -> int:
    """from the config.txt beside the texture, for the game's own kits from own (game_collars); 1, a crew neck, when it
    is not written"""
    if not kit.file:
        return own.get((kit.team_id, kit.slot)) or 1
    config = kit.file.parent / "config.txt"
    m = _COLLAR.search(config.read_text(encoding="utf-8-sig", errors="replace")) if config.is_file() else None
    return m and int(m.group(1)) or 1


@dataclass(frozen=True)
class View:
    """how the kits of a poster are shown"""

    wear: str = "shirt"  # the shirt; "shorts": and the shorts; "socks": and the socks
    sides: tuple[str, ...] = ("front",)  # front, back
    turned: bool = False  # a little towards the left sleeve

    @property
    def name(self) -> str:
        """for the name of the file; nothing for the usual view"""
        said = {"shirt": [], "shorts": ["with shorts"], "socks": ["with shorts and socks"]}[self.wear]
        said += [" and ".join(self.sides)] if self.sides != ("front",) else []
        said += ["turned"] if self.turned else []
        return " - " + ", ".join(said) if said else ""

    @property
    def fan(self) -> bool:
        """a team's kits are one over the other; else side by side, all in sight"""
        return self.wear == "shirt" and len(self.sides) == 1

    @property
    def shape(self) -> float:
        """about how wide a kit's picture is, for one 1 high"""
        one = SHAPES[self.wear][self.turned]
        return one * 2 + APART if len(self.sides) == 2 else one

    def angles(self) -> list[int]:
        front, back = (turned.TURN, turned.BACK_TURNED) if self.turned else (turned.FRONT, turned.BACK)
        return [{"front": front, "back": back}[s] for s in self.sides]


SHAPES = {"shirt": (1.0, 0.9), "shorts": (0.74, 0.64), "socks": (0.44, 0.4)}  # straight, turned
APART = 0.03  # between the front and the back of a kit, for one 1 high: the sleeves do not touch


def draw(job) -> Image.Image:
    """a kit; of two views (its front and its back) the second is beside the first, a little apart"""
    data, collar, height, views = job
    im = ftex.to_image(ftex.parse(data), opaque=True)
    if im.size != (fm.TEXELS, fm.TEXELS):
        im = im.resize((fm.TEXELS, fm.TEXELS), Image.LANCZOS)
    made = []
    for view in views:
        s = view(im, collar)
        s = s.resize((round(s.width * height / s.height), height), Image.LANCZOS)
        made.append(s.filter(ImageFilter.UnsharpMask(1.2, 60, 2)))
    if len(made) == 1:
        return made[0]
    front, back = made
    at = front.width + max(1, round(APART * height))
    out = Image.new("RGBA", (at + back.width, height))
    out.paste(front, (0, 0))
    out.paste(back, (at, 0))
    return out


class Shirts:
    """draws kits with that many processes (1: in this one); several threads may ask at once"""

    def __init__(self, files, jobs: int = 1, view: View = View()):
        cloth.ready(files)
        self.files, self.own, self.lock = files, game_collars(files), threading.Lock()
        self.view = view
        self.pool = ProcessPoolExecutor(jobs, initializer=cloth.ready) if jobs > 1 else None

    def __enter__(self):
        return self

    def __exit__(self, *_) -> None:
        if self.pool:
            self.pool.shutdown(cancel_futures=True)

    def make(self, kits: list[Kit], height: int) -> list[Image.Image]:
        run = self.pool.map if self.pool else map
        collars = [collar_of(k, self.own) for k in kits]
        with self.lock:
            real, views = {}, []
            for angle in self.view.angles():
                if angle == turned.FRONT and self.view.wear == "shirt":
                    real |= shirt.measured(self.files, collars, run)
                    views.append(shirt.shirt)
                else:
                    how = {"angle": angle, "wear": self.view.wear}
                    real |= turned.measured(self.files, collars, run, **how)
                    views.append(functools.partial(turned.shirt, **how))
        data = [k.file.read_bytes() if k.file else k.found.read() for k in kits]
        jobs = [(d, real[c], height, views) for d, c in zip(data, collars)]
        return list(run(draw, jobs))
