import numpy as np
import pytest
from fake_cloth import team, wear

from flkm.fantasy import cloth as C
from flkm.fantasy import drawn as D

NAMES = ("lasers", "strokes", "veins", "linocut", "roses", "splinters", "flashes", "vines")


@pytest.fixture
def t(tmp_path, monkeypatch):
    wear(monkeypatch)
    return team(tmp_path)


@pytest.mark.parametrize("name", NAMES)
def test_a_drawn_print_marks_the_front_without_filling_it(name, t):
    for seed in range(4):
        m = getattr(D, name)(t, np.random.default_rng(seed))
        assert m.shape == C.U.shape and m.min() >= 0 and m.max() <= 1
        assert 0.03 < (m[C.FRONT] > 0.3).mean() < 0.7, seed


def test_the_same_dice_draw_the_same(t):
    a, b, c = (D.splinters(t, np.random.default_rng(i)) for i in (1, 1, 2))
    assert np.array_equal(a, b) and not np.array_equal(a, c)


def test_a_sheet_puts_a_shape_where_the_cloth_has_it(t):
    s = D.Sheet()
    s.poly([(-0.05, 1.2), (0.05, 1.2), (0.05, 1.3), (-0.05, 1.3)])
    m = s.mask()
    inside = (np.abs(C.U) < 0.045) & (np.abs(C.V - 1.25) < 0.045)
    assert inside.any() and m[inside].min() > 0.9
    assert m[(np.abs(C.U) > 0.06) | (np.abs(C.V - 1.25) > 0.06)].max() == 0
