import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from flkm.fantasy import logofiles


def word(ground=(255, 255, 255, 255), size=(600, 200)):
    im = Image.new("RGBA", size, ground)
    d = ImageDraw.Draw(im)
    for x in range(50, size[0] - 60, 90):
        d.rectangle((x, 40, x + 50, size[1] - 40), fill=(20, 40, 160, 255))
        d.rectangle((x + 18, 70, x + 32, size[1] - 70), fill=(255, 255, 255, 255))  # white inside the letters
    return im


def opened(folder, kind):
    with Image.open(folder / kind / "x.png") as im:
        return np.asarray(im)


def test_the_white_round_a_logo_goes_and_the_white_in_it_stays(tmp_path):
    data = io.BytesIO()
    word().save(data, "PNG")
    assert logofiles.prepare(data.getvalue(), tmp_path, "x") == "x"
    colour, mono = opened(tmp_path, "color"), opened(tmp_path, "mono")
    assert colour.shape == (121, 501, 4)
    assert colour[60, 25].tolist() == [255, 255, 255, 255] and colour[60, 70, 3] == 0
    assert mono[5, 5].tolist() == [255, 255, 255, 255] and mono[60, 25, 3] == 0


def test_all_the_white_goes_when_asked(tmp_path):
    logofiles.prepare(word(), tmp_path, "x", on_white=True)
    assert opened(tmp_path, "color")[60, 25, 3] == 0


def test_a_part_of_a_picture(tmp_path):
    file = tmp_path / "a.png"
    word((0, 0, 0, 0)).save(file)
    logofiles.prepare(file, tmp_path, "x", box=(0, 0, 25, 100))
    assert opened(tmp_path, "color").shape[1] < 120


def test_a_dark_ground_is_part_of_the_logo(tmp_path):
    logofiles.prepare(word((30, 30, 30, 255)), tmp_path, "x")
    assert opened(tmp_path, "color")[0, 0].tolist() == [30, 30, 30, 255]


def test_what_can_be_used(tmp_path):
    logofiles.prepare(word(), tmp_path, "x")
    assert logofiles.usable(tmp_path, "x") and logofiles.mode(tmp_path, "x") == "mono"
    noise = np.random.default_rng(0).integers(0, 255, (300, 300, 4), np.uint8)
    noise[..., 3] = 255
    logofiles.prepare(Image.fromarray(noise, "RGBA"), tmp_path, "x")
    assert not logofiles.usable(tmp_path, "x")  # a photo


@pytest.mark.parametrize("size", [(30, 200), (100, 100), (900, 90)])
def test_too_small_or_too_long(tmp_path, size):
    logofiles.prepare(Image.new("RGBA", size, (200, 0, 0, 255)), tmp_path, "x")
    assert not logofiles.usable(tmp_path, "x")


def test_a_solid_badge_keeps_its_colours(tmp_path):
    im = word()
    ImageDraw.Draw(im).ellipse((10, 5, 590, 195), fill=(200, 30, 30, 255))
    logofiles.prepare(im, tmp_path, "x")
    assert logofiles.mode(tmp_path, "x") == "color"
