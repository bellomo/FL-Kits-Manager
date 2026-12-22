"""A made-up body for the fantasy kits' tests (no game data): the texture's chart bent simply into a shirt, whole
(2048, what the painter needs) or one texel in 64 (the recipes and prints run on it in a moment)."""

import functools

import numpy as np

from flkm.fantasy import cloth
from flkm.photokit import texture


def points():
    """(the 3D point of each texel, the texels in use, {collar: its strip})"""
    _, xs, ys = texture.zone_masks()
    away = np.abs(ys - 1012) / cloth.PX
    x = (xs - 1024) / cloth.PX
    z = 0.12 * np.clip((ys - 1012) / 500, -1, 1)  # over the shoulders and the arms, from the back to the front
    pos = np.stack([x, 1.55 - away, z], -1).astype(np.float32)
    used = np.ones((2048, 2048), bool)
    used[:, :8] = False
    strip = np.zeros((2048, 2048), bool)
    strip[1960:2020, 700:1300] = True
    return pos, used, {n: strip for n in sum(cloth.COLLAR_MODELS.values(), [])}


@functools.cache
def _whole() -> dict:
    before = {n: cloth.__dict__[n] for n in cloth.NAMES if n in cloth.__dict__}
    cloth.use(*points())
    made = {n: cloth.__dict__.pop(n) for n in cloth.NAMES}
    cloth.__dict__.update(before)
    return made


def _thin(v):
    if isinstance(v, dict):
        return {k: _thin(q) for k, q in v.items()}
    return v[::4, ::16].copy() if isinstance(v, np.ndarray) else v


@functools.cache
def _small() -> dict:
    return _thin(_whole())


def wear(monkeypatch, whole=False) -> None:
    """the made-up cloth on, for this test"""
    for name, value in (_whole() if whole else _small()).items():
        monkeypatch.setitem(cloth.__dict__, name, value)


def team(tmp_path, team_id=7, **more) -> dict:
    """a team with a crest; its logos (a maker's bar and a sponsor's block) are in tmp_path/logos"""
    from PIL import Image, ImageDraw

    crest = Image.new("RGBA", (200, 220))
    ImageDraw.Draw(crest).ellipse((20, 20, 180, 200), fill=(180, 20, 30, 255), outline=(255, 255, 255, 255), width=12)
    file = tmp_path / "crests" / f"{team_id}.png"
    file.parent.mkdir(parents=True, exist_ok=True)
    crest.save(file)
    for name, size in (("bar", (300, 90)), ("block", (500, 200))):
        for kind, colour in (("mono", (255, 255, 255, 255)), ("color", (20, 60, 200, 255))):
            im = Image.new("RGBA", size)
            draw = ImageDraw.Draw(im)
            for x in range(10, size[0] - 40, 60):  # some letters
                draw.rectangle((x, 10, x + 40, size[1] - 10), fill=colour)
            (tmp_path / "logos" / kind).mkdir(parents=True, exist_ok=True)
            im.save(tmp_path / "logos" / kind / f"{name}.png")
    return {
        "id": team_id,
        "name": "Rudar Test",
        "league": "First League",
        "country": "Testland",
        "crest": str(file),
        "colours": {"primary": "#c01020", "secondary": "#f4f4f2", "accent": "#101418"},
        "motif": {"kind": "castle", "why": "Castle, 1 km from Test", "town": "Test"},
        "maker": {"logo": "bar", "text": "Bar", "style": "stripes3"},
        "sponsor": {"text": "Test Bank", "font": "arialbd.ttf"},
        "brand_info": {"sponsor": {"name": "Test Bank"}},
    } | more
