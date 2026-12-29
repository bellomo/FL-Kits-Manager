"""The number and name fonts of the fantasy kits: data/fonts, in the app (SOURCES.txt there says whose they are). They
were cut from the real kits data/fonts.json names; `build` cuts them again from a game that has those kits into
<data>/fonts, which then wins. <key>_num.png, the digits 0-9 all of the same height and place, so config.txt can stay
the same for every font; <key>_name.png, the letters; fonts.json."""

import json
import re
import zlib
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.fantasy import FantasyError
from flkm.fantasy.tables import DATA, table
from flkm.game import ftex
from flkm.photokit import kitfolder

APP = DATA / "fonts"  # the fonts the app has
CENTRES = [80, 250, *range(420, 1821, 200)]  # where every font of the game has its digits, on a 2048x256 strip
TOP, HEIGHT = 15, 224
NAME_HEIGHT = 182  # the letters' height that goes with NameSize 9
MARKED = ("RSC Anderlecht Futures",)  # a club's or maker's name is cut into the foot of each digit
PLAIN = "Atlético Barinas"  # its letters go with a number font that has none


def _alpha(file: Path) -> Image.Image:
    return ftex.to_image(ftex.parse(file.read_bytes())).convert("RGBA").getchannel("A")


def digits(im: Image.Image) -> list[Image.Image]:
    """the ten digits of a strip, each cut out; a strip can also be upright, the digits one under the other"""
    upright = im.height > im.width
    k = max(im.size) / 2048
    out = []
    for i in range(10):
        middle = 101.9 + 204.8 * i if upright else CENTRES[i]
        half = 100 if upright else (80, 65)[i] if i < 2 else 98
        a, b = max(0, int((middle - half) * k)), int((middle + half) * k)
        q = np.asarray(im.crop((0, a, im.width, b) if upright else (a, 0, b, im.height)))
        ys = np.flatnonzero((q > 90).sum(1) > 0.02 * q.shape[1])
        xs = np.flatnonzero((q > 90).sum(0) > 0.02 * q.shape[0])
        if not len(ys) or not len(xs):
            raise FantasyError(f"no digit {i} in the font")
        out.append(Image.fromarray(q[ys[0] : ys[-1] + 1, xs[0] : xs[-1] + 1]))
    return out


def strip(im: Image.Image) -> Image.Image:
    """the digits at the same height and in the same places"""
    cut = digits(im)
    k = HEIGHT / max(d.height for d in cut)
    out = Image.new("L", (2048, 256))
    for middle, d in zip(CENTRES, cut):
        w, h = min(128 if middle == 250 else 150, round(d.width * k)), round(d.height * k)
        out.paste(d.resize((w, h), Image.LANCZOS), (round(middle - w / 2), TOP + HEIGHT - h))
    return out


def without_writing(im: Image.Image) -> Image.Image:
    """the digits without the small writing cut into them: the box around it is filled"""
    a = np.array(im)
    lab, _ = ndimage.label(a < 215, np.ones((3, 3)))
    small = [
        (y, x)
        for y, x in ndimage.find_objects(lab)
        if y.start > 190 and y.stop - y.start < 26 and x.stop - x.start < 60
    ]
    for middle in CENTRES:
        mine = [q for q in small if abs((q[1].start + q[1].stop) / 2 - middle) < 90]
        if mine:
            y0, y1 = min(y.start for y, _ in mine) - 1, max(y.stop for y, _ in mine) + 1
            x0, x1 = min(x.start for _, x in mine) - 1, max(x.stop for _, x in mine) + 1
            a[y0:y1, x0:x1] = 255
    return Image.fromarray(a)


def letters(file: Path) -> tuple[Image.Image, int]:
    """(the letters' strip, how tall they are)"""
    im = _alpha(file)
    im = im if im.size == (2048, 512) else im.resize((2048, 512), Image.LANCZOS)
    if (np.asarray(im)[:8, :8] > 20).any():  # a grey haze behind the letters
        im = im.point(lambda v: 0 if v < 110 else v)
    ys = np.flatnonzero((np.asarray(im)[:256] > 90).sum(1) > 12)
    return im, int(ys[-1] - ys[0] + 1) if len(ys) else NAME_HEIGHT


def key_of(team: str) -> str:
    return f"f{zlib.crc32(team.encode()) % 10**6:06d}"


def _name_font(folder: Path) -> Path | None:
    config = folder / "config.txt"
    text = config.read_text(encoding="utf-8-sig", errors="replace") if config.is_file() else ""
    m = kitfolder._value(text, "NameFontFile")
    file = folder / f"{m.group(2)}.ftex" if m else None
    return file if file and file.is_file() else None


def build(kits_folder: Path, out: Path) -> list[str]:
    """makes the fonts; returns the teams whose kit is not in this game (their fonts are left out)"""
    sources, info, missing = table("fonts"), {}, []
    plain = _name_font((kits_folder / sources[PLAIN]["file"]).parent)
    plain = letters(plain) if plain else None
    out.mkdir(parents=True, exist_ok=True)
    for team, font in sources.items():
        file = kits_folder / font["file"]
        names = _name_font(file.parent)
        if not file.is_file() or not (names or plain):
            missing.append(team)
            continue
        key, numbers = key_of(team), strip(_alpha(file))
        numbers = without_writing(numbers) if team in MARKED else numbers
        numbers.save(out / f"{key}_num.png")
        im, tall = letters(names) if names else plain
        im.save(out / f"{key}_name.png")
        size = max(7, min(13, round(9 * NAME_HEIGHT / tall)))
        info[key] = {"from": team, "maker": font["maker"], "third": font["third"], "name_size": size}
    if not any(not v["third"] for v in info.values()) or not any(v["third"] for v in info.values()):
        raise FantasyError("the kits the fonts are taken from are not in this game")
    (out / "fonts.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return missing


def store(data: Path) -> Path:
    """the folder of the fonts to use: those cut again into the data folder, else the app's"""
    own = Path(data) / "fonts"
    return own if (own / "fonts.json").is_file() else APP


def load(folder: Path) -> dict[str, dict]:
    file = folder / "fonts.json"
    if not file.is_file():
        raise FantasyError(f"no fonts in {folder}")
    return json.loads(file.read_text(encoding="utf-8"))


def give(teams: list[dict], info: dict[str, dict], seed=0) -> dict[int, tuple[str, str]]:
    """team id -> (font of its kits, font of its third): the maker's own style where it is known, else one that goes
    with any; one the league already has comes back seldom. "font" of a team wins."""
    used, out = {}, {}
    for t in teams:
        r = np.random.default_rng([*([seed] if seed else []), t.get("seed", t["id"]), 77])
        maker = t.get("maker") or {}
        maker = str(maker.get("logo") or maker.get("text") or "").lower()

        def draw(third):
            keys = [k for k, v in info.items() if v["third"] == third]
            weights = np.array([_fits(info[k]["maker"], maker) * 0.02 ** used.get((t["league"], k), 0) for k in keys])
            k = keys[r.choice(len(keys), p=weights / weights.sum())]
            used[t["league"], k] = used.get((t["league"], k), 0) + 1
            return k

        main = t.get("font") or draw(False)
        out[t["id"]] = (main, draw(True) if r.random() < 0.2 else main)
    return out


def _fits(of_font: str, maker: str) -> float:
    if not of_font:
        return 1
    return 40 if re.search(re.escape(of_font), maker) else 0.01
