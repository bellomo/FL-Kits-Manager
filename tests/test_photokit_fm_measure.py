"""The shape of a new Football Manager image template measured on many images of it (fm_measure.py): here images drawn
on the wide template, whose landmarks fm_templates.WIDE has."""

import numpy as np
import pytest
from PIL import Image

import fake_fm
from flkm.photokit import PhotoKitError, fm_measure, fm_templates

WIDE = fm_templates.WIDE
BLUE, WHITE, GREEN = (30, 60, 200), (235, 235, 235), (20, 140, 60)


@pytest.fixture(scope="module")
def pack(tmp_path_factory):
    folder = tmp_path_factory.mktemp("pack")
    for i, (body, sleeves, size) in enumerate(
        (
            (fake_fm.RED, WHITE, 420),
            (BLUE, WHITE, 420),
            (WHITE, GREEN, 840),
            (GREEN, BLUE, 420),
            (BLUE, fake_fm.RED, 420),
        )
    ):
        fake_fm.wide(body, sleeves, size=size).save(folder / f"{i}.png")
    Image.new("RGBA", (420, 420), (9, 9, 9, 255)).save(folder / "logo.png")  # another shape
    Image.new("RGBA", (420, 300), (9, 9, 9, 255)).save(folder / "banner.png")  # not square
    return folder


@pytest.fixture(scope="module")
def measured(pack):
    return fm_measure.measure(pack)


def near(point, expected, by):
    return np.hypot(*(np.array(point) - expected)) <= by


def test_only_the_images_of_the_same_drawing_count(measured):
    assert measured.images == 5


def test_the_outline_is_the_template_s(measured):
    shape = fm_templates.silhouette(WIDE, 420)
    assert (measured.shape & shape).sum() >= 0.98 * (measured.shape | shape).sum()


def test_the_landmarks(measured):
    m = measured.landmarks
    assert abs(m["axis"] - WIDE.axis) <= 1
    for name in ("cuff_out", "cuff_in", "hem_side"):
        assert near(m[name], getattr(WIDE, name), 6), name
    assert abs(m["armpit"][0] - 300) <= 1  # where the body is narrowest under the sleeve
    assert near(m["hem_mid"], (WIDE.axis, WIDE.hem), 4)
    assert (np.hypot(*(measured.outline - m["seam_top"]).T) == 0).any()  # on the outline


def test_the_seam_is_where_the_sleeves_change_colour(measured):
    ys = [y for _, y in WIDE.seam]
    at = np.interp(measured.seam[:, 1], ys, [x for x, _ in WIDE.seam])
    assert np.median(np.abs(measured.seam[:, 0] - at)) <= 3


def test_a_shirt_that_starts_lower_in_the_picture(tmp_path):
    """the seam ends at the shoulder: above it there is no shirt"""
    low = Image.new("RGBA", (500, 500))
    low.paste(fake_fm.wide(fake_fm.RED, WHITE), (40, 78))
    low.save(tmp_path / "low.png")
    seam = fm_measure.measure(tmp_path).seam
    assert 90 <= seam[0][1] <= 120


def test_the_folds_are_the_ones_taken_away_from_the_images(measured):
    inside = measured.shape & fm_templates.silhouette(WIDE, 420)
    difference = (measured.folds - fm_templates.folds(WIDE, 420))[inside]
    assert np.median(np.abs(difference - np.median(difference))) < 0.03


def test_saved_as_numbers_and_as_the_folds_picture_of_the_app(measured, tmp_path):
    assert fm_measure.save(measured, tmp_path / "new.npz") == [tmp_path / "new.npz", tmp_path / "new.png"]
    with np.load(tmp_path / "new.npz") as d:
        assert set(d) >= {"outline", "folds", "seam", "shape", "axis", "armpit", "hem_mid"}
    with Image.open(tmp_path / "new.png") as im:
        assert im.size == (420, 420) and im.mode == "L" and im.getpixel((0, 0)) == 128


def test_a_folder_without_images_of_one_drawing(tmp_path):
    with pytest.raises(PhotoKitError, match="no square pictures"):
        fm_measure.measure(tmp_path)
    Image.new("RGBA", (420, 420)).save(tmp_path / "empty.png")
    with pytest.raises(PhotoKitError, match="no shirt"):
        fm_measure.measure(tmp_path)


def test_pictures_that_are_no_shirt(tmp_path):
    Image.new("RGBA", (420, 420), (9, 9, 9, 255)).save(tmp_path / "full.png")
    with pytest.raises(PhotoKitError, match="no shirt"):
        fm_measure.measure(tmp_path)
