import numpy as np
import pytest
from fake_cloth import wear

from flkm.fantasy import cloth, fabric


@pytest.mark.parametrize("layout", list(fabric.LAYOUTS))
def test_the_grain_is_fine_and_leaves_the_colour(layout, monkeypatch):
    wear(monkeypatch, whole=True)
    img = np.full((2048, 2048, 3), 120, np.float32)
    out = fabric.apply(img, layout)
    assert abs(out[cloth.SHIRT].mean() - 120) < 5 and out[cloth.SHIRT].std() > 0.2
    outside = ~(cloth.SHIRT | cloth.ZONE["collar"] | cloth.ZONE["cuff"] | cloth.ZONE["socks"] | cloth.ZONE["shorts"])
    assert (out[outside] == 120).all()


def test_mesh_panels_only_on_modern_shirts(monkeypatch):
    wear(monkeypatch)
    assert not fabric.mesh_zone("knit").any() and not fabric.mesh_zone("pique").any()
    a, b = fabric.mesh_zone("modern"), fabric.mesh_zone("modern_back")
    assert a.any() and b.any() and (a != b).any()


@pytest.mark.parametrize("style", ["stripes3", "tape", "chevrons", "diamonds", "side"])
def test_the_makers_tape(style, monkeypatch):
    wear(monkeypatch)
    img = np.zeros((*cloth.X.shape, 3), np.float32)
    fabric.taping(style, img, 255)
    assert 0 < (img[..., 0] == 255).mean() < 0.2
    assert not img[~cloth.SHIRT].any()


def test_an_unknown_tape_is_none(monkeypatch):
    wear(monkeypatch)
    img = np.zeros((*cloth.X.shape, 3), np.float32)
    fabric.taping("something else", img, 255)
    assert not img.any()
