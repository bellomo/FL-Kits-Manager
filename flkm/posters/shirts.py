"""The shirts of many kits drawn at once, each with the collar the game gives it (shirt.py), by several processes."""

import re
import struct
import threading
import zlib
from concurrent.futures import ProcessPoolExecutor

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


def draw(job) -> Image.Image:
    data, collar, height, view = job
    im = ftex.to_image(ftex.parse(data), opaque=True)
    if im.size != (fm.TEXELS, fm.TEXELS):
        im = im.resize((fm.TEXELS, fm.TEXELS), Image.LANCZOS)
    s = view(im, collar)
    s = s.resize((round(s.width * height / s.height), height), Image.LANCZOS)
    return s.filter(ImageFilter.UnsharpMask(1.2, 60, 2))


class Shirts:
    """draws kits with that many processes (1: in this one); several threads may ask at once. turned: a
    little towards the left sleeve, in place of the front"""

    def __init__(self, files, jobs: int = 1, turned: bool = False):
        cloth.ready(files)
        self.files, self.own, self.lock = files, game_collars(files), threading.Lock()
        self.turned = turned
        self.pool = ProcessPoolExecutor(jobs, initializer=cloth.ready) if jobs > 1 else None

    def __enter__(self):
        return self

    def __exit__(self, *_) -> None:
        if self.pool:
            self.pool.shutdown(cancel_futures=True)

    def make(self, kits: list[Kit], height: int) -> list[Image.Image]:
        run = self.pool.map if self.pool else map
        view = turned if self.turned else shirt
        collars = [collar_of(k, self.own) for k in kits]
        with self.lock:
            real = view.measured(self.files, collars, run)
        data = [k.file.read_bytes() if k.file else k.found.read() for k in kits]
        jobs = [(d, real[c], height, view.shirt) for d, c in zip(data, collars)]
        return list(run(draw, jobs))
