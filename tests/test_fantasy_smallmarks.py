import numpy as np
import pytest
from fake_real import NAVY, RED, WHITE, array, plain, shirt, striped, write
from PIL import Image, ImageDraw

from flkm.fantasy import shirtmarks, smallmarks


def box(a, x0, y0, x1, y1, **more):
    im = Image.fromarray(a[y0:y1, x0:x1].astype(np.uint8), "RGB").convert("RGBA")
    return {"im": im, "x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "boxed": True} | more


def test_the_cloth_under_a_mark_is_worked_out():
    for cloth in (plain(), striped(RED, NAVY, 40)):
        clean = array(cloth)
        a = array(shirt(cloth.copy()))
        b, edge = smallmarks.ground(a, 824, 1260, 1224, 1390)
        assert edge > 0.9 and np.abs(b - clean[1260:1390, 824:1224]).mean() < 8


def test_a_box_of_the_shirts_own_cloth_loses_it():
    a = array(shirt())
    m = smallmarks.unbox(a, box(a, 824, 1260, 1224, 1390))
    alpha = np.asarray(m["im"])[..., 3]
    assert not m["boxed"] and m["im"].height < 80 and (alpha < 50).mean() > 0.2


def test_a_box_with_nothing_in_it_stays():
    a = array(plain())
    m = box(a, 824, 1260, 1224, 1390)
    assert smallmarks.unbox(a, m) is m


def plate(corner=0):
    im = plain()
    ImageDraw.Draw(im).rounded_rectangle((850, 1270, 1200, 1380), corner, fill=WHITE)
    write(im, "BANK", 1024, 1325, 60, NAVY)
    return array(im)


def test_a_printed_box_stays_and_loses_the_cloth_at_its_corners():
    a = plate(30)
    m = smallmarks.unbox(a, box(a, 846, 1266, 1205, 1385))
    alpha = np.asarray(m["im"])[..., 3]
    assert m["im"].width > 330 and alpha[0, 0] < 60 and alpha[8, 180] == 255
    a = plate()
    whole = box(a, 850, 1270, 1201, 1381)
    assert smallmarks.unbox(a, whole)["im"].size == whole["im"].size


def test_letters_run_together_with_the_pattern_of_the_cloth():
    im = plain()
    d = ImageDraw.Draw(im)
    write(im, "BANK", 1024, 1325, 60, WHITE)
    d.rectangle((824, 1300, 832, 1310), fill=NAVY)  # runs out of the box on the left
    a = array(im)
    m = smallmarks.unbox(a, box(a, 824, 1260, 1224, 1390))
    assert m["im"].width < 260  # only the word


def test_a_plate_with_no_plate_in_it():
    m = {"im": None}
    assert smallmarks._plate(np.zeros((9, 9, 3)), m, np.zeros((9, 9)), 0, 0) is m
    half = np.zeros((90, 90))
    half[20:70, 10:40] = 1  # letters, not a plate
    assert smallmarks._plate(np.zeros((90, 90, 3)), m, half, 0, 0) is m


def test_noise_is_not_cloth():
    r = np.random.default_rng(0)
    a = r.integers(0, 255, (2048, 2048, 3)).astype(np.float32)
    m = box(a, 824, 1260, 1224, 1390)
    assert smallmarks.unbox(a, m)["im"].size == m["im"].size


def cut_without_small(small, where=1372, size=17):
    """(texture, the large word as the first cut gives it)"""
    first = shirtmarks.sponsor(array(shirt()))
    im = shirt()
    if small:
        write(im, small, 1024, where, size, WHITE)
    return array(im), first


def test_the_small_writing_comes_back():
    a, first = cut_without_small("since 1921 in town")
    m = smallmarks.small(a, first)
    assert m["im"].height > first["im"].height + 15 and m["y"] > first["y"]


def test_without_small_writing_nothing_changes():
    a, first = cut_without_small(None)
    assert smallmarks.small(a, first) is first


def test_a_lone_speck_is_no_writing():
    a, first = cut_without_small(None)
    a[1368:1374, 1020:1026] = WHITE
    assert smallmarks.small(a, first) is first


def test_marks_it_does_not_look_at():
    a, first = cut_without_small(None)
    outside = dict(first, y=1180.0)
    assert smallmarks.small(a, outside) is outside
    p = plate()
    full = box(p, 850, 1270, 1201, 1381)
    assert smallmarks.small(p, full) is full
    noisy = a + np.random.default_rng(0).normal(0, 14, a.shape).astype(np.float32)
    assert smallmarks.small(noisy, first) is first


@pytest.mark.parametrize(("h", "w", "line"), [(30, 4, True), (3, 80, True), (20, 12, False)])
def test_lines_of_the_cloth(h, w, line):
    assert smallmarks._is_line(h, w) == line
