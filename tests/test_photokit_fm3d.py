"""Football Manager 3D kits (square textures of FM's own 3D kit layout) -> the game's 2048 kit texture, by a fixed
pixel map per FM version: fm27-3d for FM26 and FM27 kits, fm24-3d for FM18 to FM24 kits."""

import numpy as np
import pytest
from PIL import Image

from flkm.photokit import PhotoKitError, fm3d

RED = (200, 30, 40)


@pytest.mark.parametrize("method", fm3d.LAYOUTS)
@pytest.mark.parametrize("side", [1024, 2048])
def test_a_plain_kit_gives_a_plain_texture_of_the_game(method, side):
    out = fm3d.convert(Image.new("RGB", (side, side), RED), method)
    assert out.size == (2048, 2048) and out.mode == "RGB"
    assert np.abs(np.asarray(out).astype(int) - RED).max() <= 1


@pytest.mark.parametrize("method", fm3d.LAYOUTS)
def test_each_pixel_comes_from_where_the_map_says(method):
    """an image whose red tells x/8 and green y/8: every pixel of the texture reads the place of its map"""
    y, x = np.mgrid[0:2048, 0:2048]
    image = Image.fromarray(np.dstack([x // 8, y // 8, np.zeros_like(x)]).astype(np.uint8), "RGB")
    out = np.asarray(fm3d.convert(image, method)).astype(float)
    mx, my = fm3d.pixel_map(method)
    assert np.percentile(np.abs(out[..., 0] - mx // 8), 99) <= 1
    assert np.percentile(np.abs(out[..., 1] - my // 8), 99) <= 1


@pytest.mark.parametrize("method", fm3d.LAYOUTS)
def test_every_pixel_of_the_texture_has_a_place_in_the_fm_image(method):
    """the pixels the map has not got take the nearest mapped one"""
    mx, my = fm3d.pixel_map(method)
    assert mx.shape == my.shape == (2048, 2048)
    assert mx.min() >= 0 and my.min() >= 0 and mx.max() < 2048 and my.max() < 2048


def test_the_maps_are_read_once():
    assert fm3d.pixel_map("fm27-3d")[0] is fm3d.pixel_map("fm27-3d")[0]


def test_an_unknown_layout():
    with pytest.raises(PhotoKitError, match="no FM 3D layout fm99-3d"):
        fm3d.convert(Image.new("RGB", (1024, 1024)), "fm99-3d")


@pytest.mark.parametrize("size", [(1024, 512), (128, 128)])
def test_only_square_3d_textures(size):
    with pytest.raises(PhotoKitError, match=f"not a Football Manager 3D kit: {size[0]}x{size[1]}"):
        fm3d.check(Image.new("RGB", size))


def test_a_3d_texture_passes_the_check():
    fm3d.check(Image.new("RGBA", (1024, 1024)))


# --- the other way round: the game's texture -> an FM27 3D kit


def test_a_plain_texture_gives_a_plain_fm_kit():
    out = fm3d.to_fm(Image.new("RGB", (1024, 1024), RED))
    assert out.size == (2048, 2048) and out.mode == "RGB"
    assert (np.asarray(out) == RED).all()


def test_an_fm_kit_made_here_and_converted_back_is_the_texture_again():
    """the two maps were measured apart: on the shirt's front each place comes back near itself (32 pixels of 2048)"""
    y, x = np.mgrid[0:2048, 0:2048]
    texture = Image.fromarray(np.dstack([x // 8, y // 8, np.zeros_like(x)]).astype(np.uint8), "RGB")
    back = np.asarray(fm3d.convert(fm3d.to_fm(texture), "fm27-3d")).astype(int)
    front = np.abs(back - np.asarray(texture).astype(int))[1200:1800, 750:1300]
    assert np.percentile(front, 95) <= 4


def test_each_collar_has_its_own_strip():
    """a collar that was not measured has the strip of collar 1"""
    one, two, other = (fm3d.fm_map(n)[0] for n in (1, 2, 99))
    changed = np.argwhere(one != two)
    assert len(changed) > 1000 and (changed.min(0) >= (1060, 900)).all() and (changed.max(0) <= (1460, 1700)).all()
    assert (one == other).all()
