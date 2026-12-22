"""Real shirts for the fantasy kits' tests: textures with a sponsor, a maker and a back sponsor printed on them, and
kitserver folders of small made-up kits. Nothing of the game."""

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from flkm.game import ftex, ftex_write

RED, WHITE, NAVY, YELLOW = (190, 25, 35), (244, 244, 242), (20, 28, 80), (240, 200, 30)


def striped(a=RED, b=WHITE, wide=60):
    """the cloth: upright stripes"""
    im = np.empty((2048, 2048, 3), np.uint8)
    im[:] = a
    im[:, (np.arange(2048) // wide) % 2 == 1] = b
    return Image.fromarray(im)


def hooped(a=RED, b=NAVY, wide=60):
    return Image.fromarray(np.asarray(striped(a, b, wide)).transpose(1, 0, 2))


def plain(colour=RED):
    return Image.new("RGB", (2048, 2048), colour)


def write(im, text, x, y, size, colour, turned=False, font="arialbd.ttf"):
    """a word with its middle at (x, y)"""
    f = ImageFont.truetype(font, size)
    box = f.getbbox(text)
    word = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]))
    ImageDraw.Draw(word).text((-box[0], -box[1]), text, font=f, fill=(*colour, 255))
    word = word.rotate(180) if turned else word
    im.paste(word, (x - word.width // 2, y - word.height // 2), word)
    return word.size


def shirt(ground=None, sponsor="TEST BANK", colour=WHITE, maker=True, back="LOGISTIK", small=None):
    """a real shirt's texture: the marks where shirts have them"""
    im = ground or plain()
    if sponsor:
        write(im, sponsor, 1024, 1320, 62, colour)
    if small:
        write(im, small, 1024, 1372, 17, colour)
    if maker:
        ImageDraw.Draw(im).polygon([(860, 1170), (900, 1135), (930, 1170)], fill=colour)
    if back:
        write(im, back, 1024, 200, 50, colour, turned=True)
    return im


def array(im):
    return np.asarray(im, np.float32).copy()


def font(colour=(240, 240, 240), size=(512, 64)):
    """a number strip: something at each digit's place"""
    im = Image.new("RGBA", size, (*colour, 0))
    k = size[0] / 2048
    for x in (80, 250, *range(420, 1821, 200)):
        im.paste((*colour, 255), (round((x - 40) * k), size[1] // 8, round((x + 40) * k), size[1] * 7 // 8))
    return ftex_write.encode_strip(im)


def kit(folder, team_id, slot, picture, name=None, extra=""):
    """a kitserver kit: config.txt, its texture and fonts"""
    d = folder / slot
    d.mkdir(parents=True, exist_ok=True)
    name = name or f"u{team_id}{slot}"
    text = f"KitFile={name}\nBackNumbersFile={name}_back\nLegNumbersFile={name}_leg\nNameFontFile={name}_name\n"
    (d / "config.txt").write_text(text + f"Collar=2\nWinterCollar=2\nNameSize=9\n{extra}", encoding="utf-8")
    im = picture.convert("RGBA")
    mips, w = [], im.width
    while w >= 1:
        m = im.resize((max(w, 4), max(w, 4)))
        mips.append(ftex_write._dxt5(m))
        w //= 2
    (d / f"{name}.ftex").write_bytes(ftex_write.build(ftex.DXT5, im.width, im.width, mips))
    for part in ("back", "leg", "name"):
        (d / f"{name}_{part}.ftex").write_bytes(font())
    return d


def team(folder, team_id, lists=True, **slots):
    """a team's folder: slot -> picture"""
    for s, picture in slots.items():
        kit(folder, team_id, s, picture)
    if lists:
        for name, kind in (("order.ini", "p"), ("gk_order.ini", "g")):
            some = [s for s in slots if s[0] == kind]
            if some:
                (folder / name).write_text("\n".join(some) + "\n", encoding="utf-8")
    return folder
