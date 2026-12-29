"""The poster of a league: every kit of every team, once."""

import pytest

from fake_posters import FakeShirts, has, kit
from flkm.posters import art, league
from flkm.posters.shirts import View

COLOURS = {"p1": (201, 1, 1), "p2": (1, 201, 1), "p3": (1, 1, 201)}


@pytest.mark.parametrize("n", [1, 2, 7, 20, 64])
def test_every_team_has_a_place_on_the_poster(n):
    spots, high = league.places(n)
    assert len(set(spots)) == n == sum(league.rows_of(n))
    assert all(0 < x < art.W and 0 < y < art.H - art.FOOT for x, y, _ in spots) and high > 0


@pytest.mark.parametrize("who", [league.CLUBS, league.NATIONS])
def test_the_kits_of_every_team_are_drawn(who):
    shirts = FakeShirts(COLOURS)
    teams = [("Alfa", [kit(1, s) for s in COLOURS]), ("Beta", [kit(2, "p1"), kit(2, "p2")]), ("Gamma", [kit(3)])]
    picture = league.poster(teams, shirts, None, "Serie A", "Italy", ("KITS", "HERE"), who)
    assert picture.size == (art.W, art.H)
    assert [(k.team_id, k.slot) for k in shirts.asked[0]] == [
        (1, "p1"),
        (1, "p2"),
        (1, "p3"),
        (2, "p1"),
        (2, "p2"),
        (3, "p1"),
    ]
    assert all(has(picture, c) for c in COLOURS.values())


def test_the_two_shirts_of_a_national_team_are_centred_on_its_name():
    def middle(who):
        teams = [("Alfa", [kit(1, "p1"), kit(1, "p2")])]
        picture = league.poster(teams, FakeShirts(COLOURS), None, "X", "Y", ("A", "B"), who)
        body = [x for x in range(art.W) if picture.getpixel((x, 600)) in COLOURS.values()]
        return (body[0] + body[-1]) / 2

    assert abs(middle(league.NATIONS) - art.W / 2) < 3
    assert middle(league.CLUBS) < art.W / 2 - 50


def test_kits_wider_than_usual_stay_in_their_place():
    view = View("shorts", ("front", "back"))
    shirts = FakeShirts(COLOURS, view=view)
    make = shirts.make
    shirts.make = lambda kits, height: [s.resize((s.width * 2, s.height)) for s in make(kits, height)]
    teams = [(f"T{i}", [kit(i, s) for s in COLOURS]) for i in range(5)]
    picture = league.poster(teams, shirts, None, "X", "Y", ("A", "B"))
    for x, y, step in league.places(5, view)[0]:
        row = [picture.getpixel((i, round(y))) for i in range(round(x - step / 2), round(x + step / 2))]
        counts = [row.count(c) for c in COLOURS.values()]
        assert max(counts) - min(counts) < counts[0] / 8
        assert row[0] not in COLOURS.values() and row[-1] not in COLOURS.values()


@pytest.mark.parametrize("wear", ["shirt", "shorts", "socks"])
@pytest.mark.parametrize("sides", [("front",), ("front", "back")])
@pytest.mark.parametrize("n", [1, 5, 16, 24])
def test_whole_kits_are_side_by_side_and_all_in_sight(wear, sides, n):
    view = View(wear, sides)
    if view.fan:
        return  # shirts only, from one side: one over the other
    teams = [(f"T{i}", [kit(i, s) for s in COLOURS]) for i in range(n)]
    shirts = FakeShirts(COLOURS, view=view)
    picture = league.poster(teams, shirts, None, "X", "Y", ("A", "B"))
    for x, y, step in league.places(n, view)[0]:
        row = [picture.getpixel((i, round(y))) for i in range(round(x - step / 2), round(x + step / 2))]
        counts = [row.count(c) for c in COLOURS.values()]
        assert max(counts) - min(counts) < counts[0] / 8 and counts[0] > 20
        assert row.index(COLOURS["p1"]) < row.index(COLOURS["p2"]) < row.index(COLOURS["p3"])


@pytest.mark.parametrize("slots", [("p1",), ("p1", "p2"), ("p1", "p2", "p3")])
def test_of_turned_shirts_the_sleeve_on_the_right_is_never_covered(slots):
    teams = [(f"T{i}", [kit(i, s) for s in slots]) for i in range(12)]
    shirts = FakeShirts(COLOURS, turned=True)
    picture = league.poster(teams, shirts, None, "X", "Y", ("A", "B"))
    x, y, step = league.places(12)[0][0]
    row = [picture.getpixel((i, round(y))) for i in range(round(x - step / 2), round(x + step / 2))]
    ends = [max(i for i, c in enumerate(row) if c == COLOURS[s]) for s in slots]
    assert ends == sorted(ends)  # home, away, third from the left, each over the next
    assert row.count(COLOURS["p1"]) == max(row.count(COLOURS[s]) for s in slots)
    assert abs((row.index(COLOURS["p1"]) + ends[-1]) / 2 - step / 2) < 10  # centred on the name
