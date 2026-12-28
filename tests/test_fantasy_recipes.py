import numpy as np
import pytest
from fake_cloth import team, wear

from flkm.fantasy import cloth as C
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


LEARNED = """chevrons_all diagonal_bars wedges deep_v stripes_raster stripes_hatched stripes_shift checks_low serrated
    medallion body_map horizon angles diagonal_lines plume lightning mosaic
    wide_band stripes_panel hoops_grow hoops_fade chest_waves belt funnel side_shields side_track
    halves_bolt spatter cut_sash discs hoops_brush pins_glow speed_bars stripes_arrow
    keeper_shield vase side_blades star_drift folk_band smear peaks
    sash_scratched ribbon_cut lozenge_column stripes_under""".split()


@pytest.mark.parametrize("name", LEARNED)
def test_a_design_of_the_real_shirts_shows_on_the_front(name, tmp_path, monkeypatch):
    """each marks the front it is on, and never fills it"""
    wear(monkeypatch)
    assert sum(R.W[name]) > 0
    for seed in range(12):
        k = shirt(team(tmp_path), seed)
        R.RECIPES[name](k)
        share = (np.abs(k.img - RED).sum(-1) > 12)[R.C.FRONT].mean()
        assert 0.005 < share < 0.95, (seed, share)


def test_a_team_without_a_motif_gets_no_town(tmp_path, monkeypatch):
    wear(monkeypatch)
    k = shirt(team(tmp_path, motif=None), 1)
    assert k.known({"city": 1, "maze": 2}) == {"maze": 2} and k.known({"city": 1}) == {"dots_fade": 1}


def test_the_towns_shirt_always_shows_its_motif(tmp_path, monkeypatch):
    wear(monkeypatch)
    for recipe in R.CITY_RECIPES:
        for seed in range(4):
            k = shirt(team(tmp_path), seed, print="city")
            R.RECIPES[recipe](k)
            assert k.print_name == "city", recipe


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


@pytest.mark.parametrize("name", ["stripes", "hoops", "sash", "checks", "big_v", "stripes_raster", "wide_band"])
def test_a_design_follows_the_cloth_not_the_bend_of_the_body(name, tmp_path, monkeypatch):
    """so its lines are as straight as on the textures of real kits"""
    wear(monkeypatch)
    drawn = []
    for bend in (0, 0.3):
        for key, value in {"X": C.X * (1 - bend * C.Y), "Y": C.Y + bend * C.X**2}.items():
            monkeypatch.setitem(C.__dict__, key, value.astype(np.float32))
        k = shirt(team(tmp_path), 3, print="shadow_hoops")
        R.RECIPES[name](k)
        drawn.append(k.img[C.BODY])
    assert np.array_equal(*drawn)
