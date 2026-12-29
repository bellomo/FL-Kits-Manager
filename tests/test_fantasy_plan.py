import numpy as np
import pytest
from fake_cloth import team

from flkm.fantasy import plan as N
from flkm.fantasy.colour import cdist, hue, lum
from flkm.fantasy.recipes import CALM, CROSSING, FAMILY
from flkm.fantasy.run import Run

COLOURS = [
    {"primary": "#c01020", "secondary": "#f4f4f2", "accent": "#101418"},
    {"primary": "#f4f4f2", "secondary": "#f0f0ee", "accent": "#e8e8e6"},
    {"primary": "#0a0a0c", "secondary": "#f2d020", "accent": "#7a5a20"},
    {"primary": "#1040a0", "secondary": "#1548a8"},
]


def plans(tmp_path, n=24, **more):
    run, out = Run(), []
    for i in range(n):
        t = team(tmp_path, 100 + i, **{"colours": COLOURS[i % 4]} | more)
        out.append([N.plan(run, t, s) for s in (*N.SHIRTS, "g1")])
    return out


def test_slot_numbers():
    assert [N.number(s) for s in ("p1", "p2", "p3", "g1", "g2")] == [1, 2, 3, 11, 12]


def test_the_four_kits_of_a_team_differ(tmp_path):
    for home, away, third, keeper in plans(tmp_path):
        # far from the home shirt's first colour, or from its second one when it shows two (stripes, halves)
        assert max(cdist(away["base"], home[k]) for k in ("base", "c1")) > 60
        assert np.abs(third["base"] - home["base"]).sum() > 100
        assert len({p["recipe"] for p in (home, away, third)}) == 3
        assert keeper["recipe"] not in {p["recipe"] for p in (home, away, third)}
        for p in (home, away, third, keeper):
            assert abs(lum(p["acc"]) - lum(p["base"])) >= 35 or np.array_equal(p["acc"], p["c1"])


def test_the_goalkeepers_second_kit_is_the_first_in_other_colours(tmp_path):
    """as on five real teams in six of those that have both; the others have another design"""
    run, twins, apart = Run(), 0, []
    for i in range(60):
        t = team(tmp_path, 100 + i, colours=COLOURS[i % 4])
        *shirts, first, second = (N.plan(run, t, s) for s in N.KITS)
        apart.append(min(cdist(second["base"], p["base"]) for p in (*shirts, first)))
        assert (second["recipe"] == first["recipe"]) == (second["twin"] == "g1")
        assert second["recipe"] not in {p["recipe"] for p in shirts}
        if second["twin"]:
            twins += 1
            assert second["pair"] == first["pair"]
    assert 0.65 < twins / 60 < 0.95 and min(apart) > 20 and np.median(apart) > 55
    own = team(tmp_path, 7, kits={"g2": {"recipe": "sash"}})
    assert N.plan(Run(), own, "g2")["recipe"] == "sash" and N.plan(Run(), own, "g2")["twin"] is None


def test_nearly_every_away_shirt_is_light_against_dark(tmp_path):
    assert np.mean([abs(lum(h["base"]) - lum(a["base"])) > 30 for h, a, *_ in plans(tmp_path)]) > 0.8


def test_the_home_colour_never_covers_the_away_shirt(tmp_path):
    three = {"primary": "#ffffff", "secondary": "#108040", "accent": "#e8d020"}
    covered = 0
    for i in range(40):
        run, t = Run(), team(tmp_path, i + 1, colours=three)
        home, away = N.plan(run, t, "p1"), N.plan(run, t, "p2")
        if away["recipe"] in N.COVERING:
            covered += 1
            assert cdist(away["c1"], home["base"]) >= 60
    assert covered  # with a colour of its own it may


def test_shorts_and_socks_differ_too(tmp_path):
    got = [cdist(h["shorts"], a["shorts"]) > 60 or cdist(h["socks"], a["socks"]) > 60 for h, a, *_ in plans(tmp_path)]
    assert np.mean(got) > 0.9


def test_a_plan_is_made_once(tmp_path):
    run, t = Run(), team(tmp_path)
    assert N.plan(run, t, "p2") is N.plan(run, t, "p2")


def test_the_town_is_on_one_shirt(tmp_path):
    run = Run()
    t = team(tmp_path)
    slot = N.city_slot(run, t)
    assert slot in N.SHIRTS and N.plan(run, t, slot)["opts"]["print"] == "city"
    assert N.city_slot(run, team(tmp_path, motif={"kind": "castle"})) is None  # no reason given: no motif of the town


def test_a_town_on_the_home_shirt_does_not_always_mean_one_colour(tmp_path):
    """as many shirts of two strong colours as the others and the real ones have: a quarter"""
    two = "halves quarters slant split_level halves_fade stripes_print sash".split()
    drawn = ((Run(), team(tmp_path, i + 1)) for i in range(400))
    bold = [N.plan(run, t, "p1")["recipe"] in two for run, t in drawn if N.city_slot(run, t) == "p1"]
    assert 0.17 < np.mean(bold) < 0.35


def test_away_shirts_have_as_many_colours_as_real_ones(tmp_path):
    """on real ones 43% are white, 17% black: not nearly all of them"""
    away = [p[1]["base"] for p in plans(tmp_path, 120)]
    white, black = (
        np.mean([hue(b) is None and f(lum(b)) for b in away]) for f in (lambda v: v > 200, lambda v: v < 60)
    )
    assert 0.3 < white < 0.6 and 0.05 < black < 0.3 and 0.25 < 1 - white - black


def test_a_teams_own_choices_win(tmp_path):
    t = team(tmp_path, tradition="hoops", kits={"p2": {"base": "#00ff00", "c1": "#000000", "recipe": "sash"}})
    run = Run()
    assert N.plan(run, t, "p1")["recipe"] in FAMILY["hoops"]
    away = N.plan(run, t, "p2")
    assert away["recipe"] == "sash" and away["base"].tolist() == [0, 255, 0]


@pytest.mark.parametrize("mode", ["mono", "color"])
def test_beside_real_shirts_nothing_crosses_the_sponsor(tmp_path, mode):
    run = Run()
    for i in range(20):
        t = team(tmp_path, i + 1, plans={"p1": {}}, sponsor={"logo": "block", "mode": mode})
        recipe = N.plan(run, t, "p3")["recipe"]
        assert recipe not in CROSSING and (mode == "mono" or recipe in CALM)
