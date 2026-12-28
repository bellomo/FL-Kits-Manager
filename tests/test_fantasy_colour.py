import numpy as np
import pytest

from flkm.fantasy import colour as K
from flkm.fantasy.run import Run


def test_hex_there_and_back():
    assert K.hexs(K.hexrgb("#12ab9f")) == "#12ab9f"


def test_lab_there_and_back():
    for c in ("#ffffff", "#000000", "#c01020", "#21d47a", "#0b0c30"):
        assert np.abs(K.from_lab(K.lab1(K.hexrgb(c))) - K.hexrgb(c)).max() <= 2


def test_cloth_colours_are_real_ones():
    neon = K.as_cloth(K.hexrgb("#ff0000"))
    assert neon[0] > 150 and neon[1] < 80 and K.hexs(neon) != "#ff0000"


def test_shades_go_darker_on_light_cloth_and_lighter_on_dark():
    assert K.lum(K.shade(K.hexrgb("#c03040"))) < K.lum(K.hexrgb("#c03040"))
    assert K.lum(K.shade(K.hexrgb("#101020"))) > K.lum(K.hexrgb("#101020"))
    yellow = K.shade(K.hexrgb("#ffd820"))
    assert 255 - yellow[0] < 216 - yellow[1]  # a yellow leans to orange


def test_hue_of_greys_is_none():
    assert K.hue(K.hexrgb("#808080")) is None and K.hue(K.hexrgb("#ffffff")) is None
    assert K.hue(K.hexrgb("#ff0000")) == 0


@pytest.mark.parametrize("c", ["#7a5a20", "#6b6b30", "#909090", "#705050"])
def test_dull_colours(c):
    assert K.dull(K.hexrgb(c)) and K.muddy(K.hexrgb(c))


@pytest.mark.parametrize("c", ["#f02030", "#ffffff", "#0a0a0a", "#2060f0"])
def test_colours_for_a_shirt(c):
    assert not K.dull(K.hexrgb(c)) and not K.muddy(K.hexrgb(c))


def test_plum_is_muddy():
    assert K.muddy(K.hexrgb("#5a0a1a")) and K.muddy(K.hexrgb("#b07a10"))


def test_thirds_keep_away_from_the_club_and_from_each_other():
    run, club = Run(), [K.hexrgb("#c01020"), K.hexrgb("#f4f4f2")]
    got = [K.third_pair(run, np.random.default_rng(i), club) for i in range(6)]
    for b, c, source in got:
        assert K.far(b, club, 130) and abs(K.lum(b) - K.lum(c)) >= 45 and not K.muddy(c) and source != "made"
    assert min(np.linalg.norm(a[0] - b[0]) for i, a in enumerate(got) for b in got[:i]) > 10


def test_a_third_made_from_a_hue_when_no_real_one_suits(monkeypatch):
    monkeypatch.setattr(K, "palettes", lambda: {"p3": [], "p2": []})
    run = Run()
    pairs = [K.third_pair(run, np.random.default_rng(i), [K.hexrgb("#c01020")]) for i in range(12)]
    assert all(p[2] == "made" and not K.dull(p[0]) for p in pairs)
    assert len(run.made("thirds")) == 24
    assert K.away_pair(run, np.random.default_rng(1), [K.WHITE], [K.WHITE]) is None


def test_a_theme_when_not_even_a_made_one_suits(monkeypatch):
    monkeypatch.setattr(K, "_made_up", lambda *a: None)
    b, c = K.made_up_pair(Run(), np.random.default_rng(1), [])
    assert f"{K.hexs(b)} {K.hexs(c)}" in K.THEMES


def test_an_away_pair_contrasts_with_the_home_shirt():
    club = [K.as_cloth(K.hexrgb(c)) for c in ("#c01020", "#f4f4f2", "#101418")]
    run = Run()
    got = [K.away_pair(run, np.random.default_rng(i), club, [club[0]]) for i in range(5)]
    assert any(got)
    for b, c, _ in filter(None, got):
        assert abs(K.lum(b) - K.lum(club[0])) >= 60 and abs(K.lum(b) - K.lum(c)) >= 60


def test_an_away_shirt_in_a_colour_of_its_own_keeps_one_of_the_club():
    """a club in red and white may play away in yellow or sky blue, with red, white or black on it"""
    club = [K.as_cloth(K.hexrgb(c)) for c in ("#c01020", "#f4f4f2", "#101418")]
    other = 0
    for i in range(60):
        b, c, _ = K.away_pair(Run(), np.random.default_rng(i), club, [club[0]])
        if K.hue(b) is not None and min(np.abs(b - q).sum() for q in club) > 100:
            other += 1
            assert K.hue(c) is None or any(np.array_equal(c, q) for q in club)
    assert 6 < other < 40


def test_a_keeper_clashes_with_nobody():
    worn = [(K.hexrgb("#c01020"), 1), (K.hexrgb("#f4f4f2"), 1), (K.hexrgb("#20c060"), 1), (K.hexrgb("#101418"), 0.55)]
    run = Run()
    got = [K.keeper_pair(run, np.random.default_rng(i), worn, no_brown=bool(i % 2))[0] for i in range(6)]
    for b in got:
        assert min(np.linalg.norm(b - q) for q, _ in worn) > 60
    assert len({K.hexs(b) for b in got}) >= 4  # not the same for every team


def test_a_keeper_when_everything_is_taken():
    every = [(K.hexrgb(p[0]), 0.1) for p in K.KEEPER]
    b, _ = K.keeper_pair(Run(), np.random.default_rng(0), every)
    assert b.shape == (3,)
