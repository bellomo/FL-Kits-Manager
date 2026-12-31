"""The writings of a kit: the player's name and number on the back, the numbers on the chest and on the shorts. Their
font, colour, place and size, read from the kit's folder (config.txt and the font files it names), changed, drawn on
the kit's texture as the game puts them, and given back as the files of a whole kit. No Qt here.

config.txt has no unit: how far one step moves a writing is not written anywhere. The measures below come from
pictures taken in the game (Rapid Wien with NameY 31, NameSize 6, BackNumberY 10, BackNumberSize 23, ShortsNumberY 7;
Egypt for the chest) and from where the installed kits leave room for each value. The preview is close, not exact; what
is written in config.txt is exactly what was chosen.
"""

import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import Image

from flkm.game import ftex, ftex_write
from flkm.photokit import PhotoKitError, kitfolder, numbers

SIZE = 2048  # the texture the measures are of
STEP = 17  # texels one step of a height moves a writing (and the chest number sideways): about 1.3 cm
ALPHA = 60  # a font's pixel that belongs to a glyph
LETTERS = ("ABCDEFGHIJKLMN", "OPQRSTUVWXYZ.")  # the two rows of a name font
STRIPS = {"name": (2048, 512)}  # the sides of a font made again, by writing (the others: a row of digits)
DIGITS = (2048, 256)
NUMBER_GAP = 4  # texels between two digits for one step of BackNumberSpacing
USUAL_GAP = 8  # the step of the numbers that have none of their own
NAME_GAP = 0.05  # between two letters, a fraction of the letters' row
SPACE = 0.35  # a space, the same
STRETCH = (0.6, 0.7, 0.8, 0.9)  # NameStretch -> how wide the letters are
CURVES = (None, 1000, 520, 330)  # NameShape -> the radius of the arc, in texels


class Setting(NamedTuple):
    key: str  # in config.txt
    title: str
    low: int
    high: int
    usual: int  # what a kit without the key is taken to have
    tip: str
    choices: tuple[str, ...] = ()  # the names of the values, when they are not a measure


class Writing(NamedTuple):
    key: str
    title: str
    file: str  # the config.txt key of its font
    back: bool  # seen from the back
    texels: float  # height of the font's row, in texels, for one step of its size
    settings: tuple[Setting, ...]


UP = "Higher values move it up"
BIG = "Higher values make it larger"
WRITINGS = {
    w.key: w
    for w in (
        Writing(
            "name",
            "Name on the back",
            "NameFontFile",
            True,
            13.5,
            (
                Setting("NameY", "Height", 0, 39, 12, UP),
                Setting("NameSize", "Size", 0, 20, 9, BIG),
                Setting("NameStretch", "Width", 0, 3, 1, "How wide the letters are"),
                Setting(
                    "NameShape", "Shape", 0, 3, 0, "Straight, or on an arc", ("Straight", "Light", "Medium", "Extreme")
                ),
            ),
        ),
        Writing(
            "back",
            "Number on the back",
            "BackNumbersFile",
            True,
            13.5,
            (
                Setting("BackNumberY", "Height", 0, 29, 19, UP),
                Setting("BackNumberSize", "Size", 0, 28, 25, BIG),
                Setting("BackNumberSpacing", "Spacing", 0, 14, 8, "The room between the two digits"),
            ),
        ),
        Writing(
            "chest",
            "Number on the chest",
            "ChestNumbersFile",
            False,
            9.5,
            (
                Setting("ChestNumberY", "Height", 0, 29, 14, UP),
                Setting("ChestNumberX", "Side", 0, 29, 15, "15 is the middle of the chest"),
                Setting("ChestNumberSize", "Size", 0, 28, 14, BIG),
            ),
        ),
        Writing(
            "shorts",
            "Number on the shorts",
            "LegNumbersFile",
            False,
            10.0,
            (
                Setting("ShortsNumberSide", "Leg", 0, 1, 0, "The player's left or right leg", ("Left", "Right")),
                Setting("ShortsNumberY", "Height", 0, 17, 8, UP),
                # the comment in config.txt says 14, but nearly every kit has 16 or more
                Setting("ShortsNumberX", "Side", 0, 26, 16, "Higher values move it towards the outer side of the leg"),
                Setting("ShortsNumberSize", "Size", 0, 28, 16, BIG),
            ),
        ),
    )
}
SETTINGS = {s.key: s for w in WRITINGS.values() for s in w.settings}


def _alpha(data: bytes) -> Image.Image:
    return ftex.to_image(ftex.parse(data)).convert("RGBA")


def _runs(on: np.ndarray) -> list[tuple[int, int]]:
    """(first, last + 1) of each run of True"""
    edges = np.flatnonzero(np.diff(np.r_[False, on, False].astype(int)))
    return [(int(a), int(b)) for a, b in zip(edges[::2], edges[1::2])]


def _cut(cell: Image.Image) -> Image.Image | None:
    """a glyph's cell without the empty columns at its sides; None: nothing in it"""
    on = np.flatnonzero((np.asarray(cell)[..., 3] > ALPHA).any(0))
    return cell.crop((int(on[0]), 0, int(on[-1]) + 1, cell.height)) if len(on) else None


def digits(font: Image.Image) -> dict[str, Image.Image]:
    """the glyphs of a number font, as high as its row; the digits can also be one under the other"""
    w, h = font.size
    out = {}
    if h > w:
        cells = [font.crop((0, h * i // 10, w, h * (i + 1) // 10)) for i in range(10)]
    else:  # where the digits of every font of the game are, on a strip of 2048
        middles, halves = [80, 250, *range(420, 1821, 200)], [80, 65] + [98] * 8
        k = w / 2048
        cells = [font.crop((round(max(0, m - a) * k), 0, round((m + a) * k), h)) for m, a in zip(middles, halves)]
    for i, cell in enumerate(cells):
        if (glyph := _cut(cell)) is not None:
            out[str(i)] = glyph
    return out


def letters(font: Image.Image) -> dict[str, Image.Image]:
    """the glyphs of a name font, as high as one of its two rows"""
    out = {}
    for row, names in enumerate(LETTERS):
        strip = font.crop((0, font.height * row // 2, font.width, font.height * (row + 1) // 2))
        runs = _runs((np.asarray(strip)[..., 3] > ALPHA).any(0))
        runs = [r for r in runs if r[1] - r[0] > font.width / 512]  # not a speck
        if len(runs) < len(names):  # letters that touch: cut in equal parts
            n = len(LETTERS[0])
            runs = [(strip.width * i // n, strip.width * (i + 1) // n) for i in range(n)]
        for name, (a, b) in zip(names, runs):
            if (glyph := _cut(strip.crop((a, 0, b, strip.height)))) is not None:
                out[name] = glyph
    return out


def plain(text: str) -> str:
    """a name with the characters the fonts have"""
    flat = unicodedata.normalize("NFKD", text.upper())
    return "".join(c for c in flat if c in " ." or "A" <= c <= "Z")


def _row(glyphs: dict, text: str, height: float, gap: float, wide: float = 1, radius: float | None = None):
    """the text drawn upright, its middle in the middle of the picture; None: nothing to draw"""
    placed, x = [], 0.0
    for c in text:
        glyph = glyphs.get(c)
        if glyph is None:
            x += SPACE * height
            continue
        k = height / glyph.height
        w, h = max(1, round(glyph.width * k * wide)), max(1, round(height))
        placed.append((x + w / 2, glyph.resize((w, h), Image.Resampling.LANCZOS)))
        x += w + gap
    if not placed:
        return None
    long = x - gap
    side = int(long + 2 * height) + 2
    out = Image.new("RGBA", (side, side))
    for middle, glyph in placed:
        off, drop = middle - long / 2, 0.0
        if radius:
            angle = off / radius
            off, drop = radius * np.sin(angle), radius * (1 - np.cos(angle))
            glyph = glyph.rotate(-np.degrees(angle), Image.Resampling.BICUBIC, expand=True)
        at = (round(side / 2 + off - glyph.width / 2), round(side / 2 + drop - glyph.height / 2))
        out.alpha_composite(glyph, (max(0, at[0]), max(0, at[1])))
    return out


@dataclass
class Lettering:
    """the writings of one kit, as they are now"""

    files: dict[str, bytes]  # the kit's folder as it is
    texture: str  # the texture's name among them
    values: dict[str, int] = field(default_factory=dict)  # config.txt key -> value
    fonts: dict[str, bytes | None] = field(default_factory=dict)  # writing -> its font (None: the kit has none)
    shown: dict[str, bool] = field(default_factory=dict)

    def __post_init__(self):
        self.text = self.files["config.txt"].decode("utf-8-sig", errors="replace")
        self.reset()

    def reset(self) -> None:
        """all as in the kit's folder"""
        self._glyphs: dict[str, tuple[bytes, dict]] = {}
        for s in SETTINGS.values():
            found = self._config(s.key)
            self.values[s.key] = int(found) if found.lstrip("-").isdigit() else s.usual
        for w in WRITINGS.values():
            self.fonts[w.key] = self.files.get(self._file(w.key))
            self.shown[w.key] = self.fonts[w.key] is not None
        self.shown["name"] &= self._config("Name") != "1"
        self._start = (dict(self.values), dict(self.fonts), dict(self.shown))

    def _config(self, key: str) -> str:
        m = kitfolder._value(self.text, key)
        return m.group(2).strip('"') if m else ""

    def _file(self, writing: str) -> str:
        """the name of the writing's font file in the kit's folder, as it is there ("": it names none)"""
        stem = self._config(WRITINGS[writing].file)
        return next((n for n in self.files if stem and n.lower() == f"{stem}.ftex".lower()), "")

    @property
    def changed(self) -> bool:
        return (self.values, self.fonts, self.shown) != self._start

    def own_font(self, writing: str) -> bytes | None:
        """the font the kit's folder has for it"""
        return self._start[1][writing]

    def put(self, key: str, value: int) -> None:
        self.values[key] = value

    def colour(self, writing: str) -> tuple[int, int, int] | None:
        """the colour of its glyphs; None without a font"""
        data = self.fonts[writing]
        found = numbers.font_colour(_alpha(data)) if data else None
        return None if found is None else tuple(int(round(v)) for v in found)

    def recolour(self, writing: str, colour) -> None:
        data = self.fonts[writing]
        try:
            self.fonts[writing] = numbers.recolour(data, colour)
        except ftex.FtexError:  # sides the game reads but that cannot be written: on a strip of the usual ones
            image = _alpha(data)
            image = image.resize(STRIPS.get(writing, DIGITS), Image.Resampling.LANCZOS)
            self.fonts[writing] = numbers.recolour(ftex_write.encode_strip(image, header=data[:0x40]), colour)

    def use_shape(self, writing: str, shape: Image.Image, colour=None) -> None:
        """another font, given as its coverage (the app's own: fontstore.py), in the colour of the one it replaces"""
        colour = colour or self.colour(writing) or (255, 255, 255)
        image = Image.new("RGBA", shape.size, (*colour, 0))
        image.putalpha(shape.convert("L"))
        old = self.fonts[writing]
        self.fonts[writing] = ftex_write.encode_strip(image, header=old[:0x40] if old else None)

    def use_file(self, writing: str, file: Path) -> None:
        """the font of another kit, with its own colours; raises PhotoKitError for a file that is not one"""
        try:
            data = Path(file).read_bytes()
            image = _alpha(data)
        except (OSError, ValueError) as e:
            raise PhotoKitError(f"{Path(file).name} cannot be read: {e}") from e
        glyphs = letters(image) if writing == "name" else digits(image)
        if len(glyphs) < 10 or max(image.size) < 2 * min(image.size):
            raise PhotoKitError(f"{Path(file).name} is not a font of {'names' if writing == 'name' else 'numbers'}.")
        self.fonts[writing] = data

    def result(self) -> dict[str, bytes]:
        """the files of the kit with the changes: config.txt with the values, a file for each font changed (never one
        that another writing goes on using)"""
        values, fonts, shown = self._start
        files = dict(self.files)
        new = {k: str(v) for k, v in self.values.items() if v != values[k]}
        stems = {w: self._config(WRITINGS[w].file) for w in WRITINGS}
        for key, w in WRITINGS.items():
            data = self.fonts[key]
            if data is not None and data != fonts[key]:
                name = self._file(key)
                shared = any(stems[o].lower() == stems[key].lower() for o in WRITINGS if o != key)
                if not name or shared:
                    name = f"{Path(self.texture).stem}{kitfolder.FILE_ENDS[w.file]}.ftex"
                    new[w.file] = Path(name).stem
                files[name] = data
            if self.shown[key] != shown[key]:
                if key == "name":
                    new["Name"] = "0" if self.shown[key] else "1"
                elif not self.shown[key]:
                    new[w.file] = ""
        files["config.txt"] = kitfolder.with_colours(self.text, new).encode("utf-8")
        return files

    # --- the preview -----------------------------------------------------------------------------------------------

    def drawn(self, texture: Image.Image, name: str, number: int) -> Image.Image:
        """the kit's texture with its writings on it, for a player of that name and number"""
        out = texture.convert("RGB").resize((SIZE, SIZE)) if texture.size != (SIZE, SIZE) else texture.convert("RGB")
        for key in WRITINGS:
            if self.shown[key] and self.fonts[key]:
                self._draw(out, key, plain(name) if key == "name" else str(number))
        return out

    def _of_font(self, key: str) -> dict:
        data = self.fonts[key]
        if self._glyphs.get(key, (None,))[0] is not data:
            image = _alpha(data)
            self._glyphs[key] = (data, letters(image) if key == "name" else digits(image))
        return self._glyphs[key][1]

    def _draw(self, out: Image.Image, key: str, text: str) -> None:
        v, w = self.values, WRITINGS[key]
        size = {"name": "NameSize", "back": "BackNumberSize", "chest": "ChestNumberSize", "shorts": "ShortsNumberSize"}
        height = v[size[key]] * w.texels
        if height < 1:
            return
        if key == "name":
            wide, radius = STRETCH[min(v["NameStretch"], 3)], CURVES[min(v["NameShape"], 3)]
            row = _row(self._of_font(key), text, height, NAME_GAP * height, wide, radius)
        else:
            gap = NUMBER_GAP * (v["BackNumberSpacing"] if key == "back" else USUAL_GAP)
            row = _row(self._of_font(key), text, height, gap)
        if row is None:
            return
        # the back is upside down on the texture, the two legs lie on their sides, their hems outwards
        if key == "name":
            turn, x, y = 180, 1024, 674 + STEP * (v["NameY"] - 31)
        elif key == "back":
            turn, x, y = 180, 1024, 447 + STEP * (v["BackNumberY"] - 10)
        elif key == "chest":
            turn, x, y = 0, 1024 + STEP * (v["ChestNumberX"] - 15), 1357 - STEP * (v["ChestNumberY"] - 14)
        else:
            x, y = 1907 - STEP * (v["ShortsNumberY"] - 7), 1705 - 8 * (v["ShortsNumberX"] - 16)
            turn = 90
            if v["ShortsNumberSide"] == 1:
                turn, x, y = -90, SIZE - x, y
        row = row.rotate(turn, expand=True)
        out.paste(row, (round(x - row.width / 2), round(y - row.height / 2)), row)


def load(folder: Path, texture: str, change: bytes | None = None) -> Lettering:
    """the writings of the kit in that folder; change: a new texture waiting for Deploy, in place of its own"""
    files = {p.name: p.read_bytes() for p in sorted(Path(folder).iterdir()) if p.is_file()}
    if change is not None:
        files[texture] = change
    return Lettering(files, texture)
