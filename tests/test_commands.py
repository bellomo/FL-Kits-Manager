"""What the commands without the window share: their options and which teams they mean."""

import pytest

from flkm import commands
from flkm.catalog import NATIONAL_TEAM, Team

TEAMS = [
    Team(1, "Alfa", "", "Série A", "Italy", None),
    Team(2, "Beta", "", "Serie B", "Italy", None),
    Team(3, "Gamma", "", "Serie A", "Brazil", None),
    Team(5, "Italy", "", NATIONAL_TEAM, "Italy", None),
    Team(9, "Classics", "", None, None, None),
]


def picked(*argv):
    p = commands.parser("try", "")
    commands.add_teams(p)
    return [t.id for t in commands.chosen(TEAMS, p.parse_args(argv))]


def test_only_the_teams_asked():
    assert picked() == [1, 2, 3, 5, 9]
    assert picked("--country", "ITALY") == [1, 2, 5]
    assert picked("--country", "italy, brazil", "--league", "serie a") == [1, 3]  # no capitals, no accents
    assert picked("--league", "Serie A", "--league", "Serie B") == [1, 2, 3]
    assert picked("--team", "9,2") == [2, 9] and picked("--country", "Brazil", "--team", "3") == [3]
    assert picked("--country", "No country") == picked("--league", "No league") == [9]


@pytest.mark.parametrize(
    "argv, why",
    [
        (("--country", "Itly"), "no country Itly. There are: Brazil, Italy, No country"),
        (("--country", "Brazil", "--league", "Serie B"), "no league Serie B. There are: Serie A"),
        (("--team", "2,77,78"), "no team 77, 78"),
        (("--country", "Brazil", "--team", "1"), "none of those teams is in the countries and leagues asked"),
    ],
)
def test_what_is_not_there_is_said(argv, why):
    with pytest.raises(commands.NotThere) as e:
        picked(*argv)
    assert str(e.value) == why


def test_of_many_names_only_the_nearest_are_said():
    there = [f"League {i}" for i in range(100)] + ["Serie BKT"]
    with pytest.raises(commands.NotThere) as e:
        commands.named(["Seria BKT"], there, "league")
    assert str(e.value) == "no league Seria BKT. The nearest: Serie BKT"
    with pytest.raises(commands.NotThere) as e:
        commands.named(["xyz"], there, "league")
    assert str(e.value) == "no league xyz"


def test_options_from_a_file(tmp_path):
    (tmp_path / "o.txt").write_text("# only Italy\n--country\nItaly\n\n--game\nD:\\My games\\FL\n", encoding="utf-8")
    p = commands.parser("try", "")
    commands.add_game(p)
    commands.add_teams(p)
    a = p.parse_args([f"@{tmp_path / 'o.txt'}", "--team", "1"])
    assert (a.country, a.game, a.team, a.league) == (["Italy"], "D:\\My games\\FL", [1], None)


def test_numbers_that_are_not(capsys):
    with pytest.raises(SystemExit):
        picked("--team", "x")
    assert "whole numbers" in capsys.readouterr().err
