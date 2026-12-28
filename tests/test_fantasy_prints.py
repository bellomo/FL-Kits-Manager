import numpy as np
import pytest
from fake_cloth import team, wear

from flkm.fantasy import prints as P


@pytest.fixture
def t(tmp_path, monkeypatch):
    wear(monkeypatch)
    return team(tmp_path)


def test_every_print_covers_some_of_the_cloth_and_not_all(t):
    for name, f in P.PRINTS.items():
        for seed in range(6):
            m = np.asarray(f(t, np.random.default_rng(seed)), float)
            assert np.isfinite(m).all() and m.min() >= -1e-6 and m.max() <= 1.5, name
            assert m.max() - m.min() > 0.05, name


def test_the_same_dice_give_the_same_print(t):
    a, b, c = (P.PRINTS["roads"](t, np.random.default_rng(i)) for i in (1, 1, 2))
    assert np.array_equal(a, b) and not np.array_equal(a, c)


def test_every_family_names_prints_that_exist():
    for names in (P.TONAL, P.BOLD, P.FINE):
        assert set(names) <= set(P.PRINTS)


def test_every_print_may_be_drawn():
    assert set(P.PRINTS) == set(P.TONAL) and len(P.PRINTS) == 174


def test_noise_has_no_seam():
    x = np.linspace(-1, 1, 4001, dtype=np.float32)
    n = P.noise(x, np.zeros_like(x), 0.02)
    assert np.abs(np.diff(n)).max() < 0.2
