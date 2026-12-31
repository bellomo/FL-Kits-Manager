"""A shirt from its texture, on a made-up body that lies flat like the texture's chart (no game data)."""

from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

import fake_cloth
from fake_shirt import mesh
from flkm import mannequin
from flkm.fantasy import cloth
from flkm.photokit import fm
from flkm.posters import shirt

RED, YELLOW = (200, 20, 20), (240, 220, 0)
STRIP = (900, 1900, 1150, 2000)  # the collar's texels


def quad(part, u0, v0, u1, v1, z, at=None):
    """a flat piece of the shirt that shows those texels, where the fake cloth has them (or at: x0, y1, x1, y0)"""
    x0, y1, x1, y0 = at or [(u0 - 1024) / cloth.PX, 1.55 - (v0 - 1012) / cloth.PX] + [
        (u1 - 1024) / cloth.PX,
        1.55 - (v1 - 1012) / cloth.PX,
    ]
    uv = np.array([[u0, v0], [u1, v0], [u1, v1], [u0, v1]]) / fm.TEXELS
    return mesh(part, [[x0, y1, z], [x1, y1, z], [x1, y0, z], [x0, y0, z]], uv, [0, 0, 1])


def body(files, models):
    collar = quad("collar_001", *STRIP, 0.11, (-0.05, 1.55, 0.05, 1.50))
    return [quad("shirt_out", 400, 1012, 1650, 1880, 0.1), collar, quad("pants_001", 0, 0, 9, 9, 0.2)]


@pytest.fixture
def files(monkeypatch):
    monkeypatch.setattr(mannequin, "load", body)
    cloth.use(*fake_cloth.points())
    shirt._collar.cache_clear()
    yield SimpleNamespace(find=lambda path: path.endswith(("collar_001.fmdl", "collar_012.fmdl")))
    shirt._collar.cache_clear()


def test_collars_are_measured_once_and_the_shirt_shows_them(files, home):
    asked = []

    def run(work, jobs):
        asked.extend(j[1] for j in jobs)
        return map(work, jobs)

    # 77: a collar the game does not have
    assert shirt.measured(files, [12, 77], run) == {1: 1, 12: 12, 77: 1}
    assert sorted(asked) == [1, 12] and sorted(p.name for p in (home / "collars").iterdir()) == ["1.npz", "12.npz"]
    assert shirt.measured(files, [12], run) == {1: 1, 12: 12} and len(asked) == 2

    texture = Image.new("RGB", (2048, 2048), RED)
    texture.paste(YELLOW, STRIP)
    picture = shirt.shirt(texture, 12)
    assert picture.mode == "RGBA" and picture.getchannel("A").getbbox() == (0, 0, *picture.size)
    a = np.asarray(picture).astype(int)
    solid = a[..., 3] > 200
    yellow = solid & (a[..., 1] > 100) & (a[..., 0] > 100)
    red = solid & (a[..., 1] < 90) & (a[..., 0] > 100)
    assert red.sum() > 5 * yellow.sum() > 0
    rows, columns = np.nonzero(yellow)  # at the neck
    assert rows.max() < picture.height / 4 and abs(np.median(columns) - picture.width / 2) < picture.width / 20


def test_a_shirt_as_a_football_manager_kit_image(files):
    """a 420 square with the shirt where the FC'12 template has it (but the neck, made up here)"""
    shirt.measured(files, [1])
    picture = shirt.fm_image(Image.new("RGB", (2048, 2048), RED), 1)
    assert picture.size == (420, 420) and picture.mode == "RGBA" and picture.getpixel((0, 0))[3] == 0
    solid, template = (a[70:] for a in (np.asarray(picture)[..., 3] > 127, fm.silhouette(420)))
    assert (solid & template).sum() > 0.97 * (solid | template).sum()
