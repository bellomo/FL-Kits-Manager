"""The one poster of many leagues."""

import pytest
from PIL import Image

from fake_posters import FakeShirts, has, kit
from flkm.posters import summary

RED, GREEN = (201, 1, 1), (1, 201, 1)
ITEMS = [("2 LEAGUES", "1 COUNTRIES")]


@pytest.mark.parametrize("n", [1, 2, 5, 60, 212, 400])
def test_every_league_has_a_place(n):
    assert sum(summary.rows_of(n, 232 * summary.scale_of(n))) == n


def leagues(n, name="Serie", emblem=None):
    return [summary.League(f"{name} {i}", "Italy", [kit(i, "p1"), kit(i, "p2")], emblem) for i in range(n)]


def test_leagues_side_by_side_get_shirts_of_different_colours():
    picture = summary.poster(leagues(2), FakeShirts({"p1": RED, "p2": GREEN}), "ALL", "Here", ITEMS)
    assert picture.size == (summary.W, summary.H)
    half = summary.W // 2
    assert has(picture, RED, (0, 0, half, 2000)) and not has(picture, GREEN, (0, 0, half, 2000))
    assert has(picture, GREEN, (half, 0, summary.W, 2000)) and not has(picture, RED, (half, 0, summary.W, 2000))


@pytest.mark.parametrize("colour", [(250, 240, 0, 255), (20, 20, 20, 255), (0, 0, 0, 0)])
def test_logos_and_long_names(colour):
    logo = Image.new("RGBA", (100, 60), colour)
    name = "A league with a name that is really much too long to be written on a single line of the poster"
    picture = summary.poster(leagues(30, name, logo), FakeShirts(), "ALL", "Here", ITEMS)
    assert has(picture, colour[:3]) or not colour[3]
