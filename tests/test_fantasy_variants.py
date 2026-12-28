import numpy as np
import pytest
from fake_cloth import team, wear

from flkm.fantasy import cloth as C
from flkm.fantasy import prints as P
from flkm.fantasy import recipes as R
from flkm.fantasy import variants as V
from flkm.fantasy.colour import hexrgb
from flkm.fantasy.run import Run

COLOURS = [hexrgb(c) for c in ("#b01525", "#efefec", "#15181c")]


@pytest.fixture
def t(tmp_path, monkeypatch):
    wear(monkeypatch)
    return team(tmp_path)


def shirt(t, recipe, n, seed=3, **opts):
    k = R.Shirt(Run(), t, "p1", np.random.default_rng(seed), *COLOURS, opts)
    R.draw(k, recipe, n)
    return k


def test_every_design_has_ten_looks_all_different():
    for looks in (*V.PRINT_LOOKS.values(), *V.RECIPE_LOOKS.values()):
        assert len({V.Look(), *looks}) == V.COUNT


def test_every_design_is_in_one_family():
    names = sum(V.RECIPE_KINDS.values(), [])
    assert sorted(names) == sorted(R.RECIPES)
    prints = sum(V.PRINT_KINDS.values(), [])
    assert len(prints) == len(set(prints)) and set(prints) <= set(P.PRINTS)


@pytest.mark.parametrize("part", range(8))
def test_no_look_of_a_print_is_empty_or_like_another(part, t):
    for name in list(P.PRINTS)[part::8]:
        made = [V.print_mask(P.PRINTS[name], name, n, t, np.random.default_rng(3)) for n in range(V.COUNT)]
        assert np.array_equal(made[0], np.asarray(P.PRINTS[name](t, np.random.default_rng(3)), np.float32))
        for i, m in enumerate(made):
            assert np.isfinite(m).all() and m.min() >= -1e-6 and m.max() <= 1.5, (name, i)
            assert m[C.SHIRT].max() - m[C.SHIRT].min() > 0.05, (name, i)
            assert all(np.abs(m - o)[C.SHIRT].mean() > 0.002 for o in made[:i]), (name, i)


@pytest.mark.parametrize("part", range(4))
def test_every_look_of_a_recipe_paints_the_cloth(part, t):
    for name in list(R.RECIPES)[part::4]:
        made = [shirt(t, name, n).img for n in range(V.COUNT)]
        for i, img in enumerate(made):
            assert np.isfinite(img).all() and img.min() > -40 and img.max() < 300, (name, i)
            assert all(not np.array_equal(img, o) for o in made[:i]), (name, i)


def test_a_look_leaves_the_cloth_as_it_was(t):
    before = {n: C.__dict__[n] for n in V.FLAT}
    shirt(t, "stripes", 1)
    assert all(C.__dict__[n] is a for n, a in before.items())
    with pytest.raises(ZeroDivisionError), C.reshaped({"U": C.V}):
        1 / 0  # noqa: B018
    assert C.U is before["U"]


def test_narrow_stripes_are_more_and_the_print_in_them_is_not_squeezed(t):
    def stripes(n):
        row = shirt(t, "stripes", n).img[C.FRONT & (C.YS == C.YS[C.FRONT][0])][:, 1] > 100
        return np.count_nonzero(np.diff(row.astype(int)))

    assert stripes(1) > stripes(0) > stripes(2)
    k = shirt(t, "stripes", 1, print="maze")
    seen = []
    k.look = V.of_recipe("stripes", 1)
    P_maze = P.PRINTS["maze"]
    with C.reshaped(V.cloth(k.look)):
        assert C.U is not k.flat["U"]
        with pytest.MonkeyPatch.context() as mp:
            mp.setitem(P.PRINTS, "maze", lambda t, r: (seen.append(C.U), P_maze(t, r))[1])
            k.tonal()
    assert seen[0] is k.flat["U"]


def test_thicker_and_thinner_keep_the_share_asked_for():
    x = np.tile(np.arange(400), (300, 1))
    m = ((x % 40) < 16).astype(np.float32)
    here = np.ones_like(m, bool)
    for weight in (0.62, 1.35):
        assert abs(V.weighed(m, weight, here).mean() / m.mean() - weight) < 0.1
    shades = np.linspace(0, 1, 400)[None].repeat(3, 0)
    assert V.weighed(shades, 1.4, np.ones_like(shades, bool)).mean() > shades.mean()


def test_a_run_gives_the_same_design_in_another_look():
    run, r = Run(), np.random.default_rng(0)
    got = [V.choose(run, r, "rv", "stripes") for _ in range(10)]
    assert len(set(got)) >= 6
    run.variants = False
    assert V.choose(run, r, "rv", "stripes") == 0


def test_a_run_of_before_the_looks_has_none():
    memory = Run().memory(7)
    assert Run.recall(memory, 7).variants
    del memory["variants"]
    assert not Run.recall(memory, 7).variants
