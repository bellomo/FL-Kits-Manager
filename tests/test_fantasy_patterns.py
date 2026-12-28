import numpy as np
import pytest
from fake_cloth import team, wear

from flkm.fantasy import cloth as C
from flkm.fantasy import patterns as Q
from flkm.fantasy import prints as P

NAMES = """labyrinth honeycomb isobars slats fans zigwarp sketch shoals scaffold bubbles pinhoops beads sparks
    nested_cells lozenge_fade pixel_spine totem foliage""".split()


@pytest.fixture
def t(tmp_path, monkeypatch):
    wear(monkeypatch)
    return team(tmp_path)


@pytest.mark.parametrize("name", NAMES)
def test_a_pattern_marks_the_front_without_filling_it(name, t):
    assert P.PRINTS[name] is getattr(Q, name)
    for seed in range(4):
        m = np.asarray(getattr(Q, name)(t, np.random.default_rng(seed)), float)
        assert m.shape == C.U.shape and m.min() >= 0 and m.max() <= 1
        assert 0.02 < (m[C.FRONT] > 0.3).mean() < 0.85, seed


def test_a_field_repeats_at_its_wavelength(t):
    """the ways of a labyrinth are all about as wide: half a wave"""
    f = Q.field(np.random.default_rng(1), 0.05)
    row = f[C.U.shape[0] // 2] > 0
    u = C.U[C.U.shape[0] // 2]
    turns = np.flatnonzero(np.diff(row.astype(int)))
    wide = np.abs(np.diff(u[turns]))
    assert 0.012 < np.median(wide) < 0.06


def test_a_leaning_field_is_longer_along_its_lean(t):
    level, upright = (Q.field(np.random.default_rng(1), 0.09, lean=a) for a in (0, 90))
    assert np.abs(np.diff(level, axis=1)).mean() < 0.8 * np.abs(np.diff(upright, axis=1)).mean()
    assert np.abs(np.diff(upright, axis=0)).mean() < 0.8 * np.abs(np.diff(level, axis=0)).mean()
