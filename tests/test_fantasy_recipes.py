import numpy as np
import pytest
from fake_cloth import team, wear

from flkm.fantasy import recipes as R
from flkm.fantasy.colour import hexrgb
from flkm.fantasy.run import Run

RED, WHITE, BLACK = (hexrgb(c) for c in ("#b01525", "#efefec", "#15181c"))


def shirt(t, seed, base=RED, c1=WHITE, acc=BLACK, slot="p1", **opts):
    return R.Shirt(Run(), t, slot, np.random.default_rng(seed), base, c1, acc, opts)


@pytest.mark.parametrize("part", range(4))
def test_every_recipe_paints_the_cloth(part, tmp_path, monkeypatch):
    wear(monkeypatch)
    t = team(tmp_path)
    for name in list(R.RECIPES)[part::4]:
        for seed in range(14):
            k = shirt(t, seed, *((RED, WHITE, BLACK), (BLACK, RED, WHITE), (WHITE, BLACK, RED))[seed % 3])
            R.RECIPES[name](k)
            assert k.img.shape[-1] == 3 and np.isfinite(k.img).all(), name
            assert k.img.min() > -40 and k.img.max() < 300, name
            assert 0 <= k.cover <= 1, name


def test_the_tables_name_recipes_that_exist():
    every = set(R.RECIPES)
    assert set(R.W) == every
    for some in (R.CITY_RECIPES, R.CROSSING, R.CALM, R.KEEPER_W, *R.FAMILY.values()):
        assert set(some) <= every
    assert not R.CROSSING & R.CALM


def test_a_team_without_a_motif_gets_no_town(tmp_path, monkeypatch):
    wear(monkeypatch)
    k = shirt(team(tmp_path, motif=None), 1)
    assert k.known({"city": 1, "maze": 2}) == {"maze": 2} and k.known({"city": 1}) == {"dots_fade": 1}


def test_two_far_hues_in_a_small_print_become_shades(tmp_path, monkeypatch):
    wear(monkeypatch)
    k = shirt(team(tmp_path), 1, base=hexrgb("#d02020"), print="maze")
    k.bold(hexrgb("#2050d0"))
    blue = (k.img[..., 2] > k.img[..., 0]).mean()
    assert blue < 0.01


def test_a_print_all_over_never_mixes_two_far_hues(tmp_path, monkeypatch):
    wear(monkeypatch)
    t = team(tmp_path)
    for seed in range(6):
        k = shirt(t, seed, base=hexrgb("#c02020"), c1=hexrgb("#2060d0"), print="maze")
        R.RECIPES["art_all"](k)
        assert not ((k.img[..., 0] > 80) & (k.img[..., 2] > 80)).any()  # no purple


def test_side_panels_with_a_line(tmp_path, monkeypatch):
    wear(monkeypatch)
    k = shirt(team(tmp_path), 1)
    k.side(line=BLACK)
    colours = {tuple(c) for c in k.img.reshape(-1, 3)[::3]}
    assert {tuple(RED), tuple(WHITE), tuple(BLACK)} <= colours
