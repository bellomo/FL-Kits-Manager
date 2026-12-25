"""Game teams paired with Football Manager clubs (fm_ids.py): by name inside linked leagues first, then in the whole
country with a higher bar, then the one team left on both sides of a linked league; what the user decided wins."""

import pytest

from flkm import fm_ids
from flkm.catalog import Team
from flkm.fm_ids import Club, Pair
from flkm.photokit import PhotoKitError


def team(tid, name, league="Serie A", country="Italy"):
    return Team(tid, name, "", league, country, None)


def club(fm_id, name, league="Italian Serie A", country="Italy"):
    return Club(str(fm_id), name, country, league, league)


def found(teams, clubs):
    return {p.team_id: (p.fm_id, p.status) for p in fm_ids.pair(teams, clubs)}


def test_the_same_names_in_linked_leagues():
    teams = [team(1, "Bologna FC"), team(2, "Udinese Calcio"), team(3, "Bologna U21")]
    clubs = [club(10, "Bologna"), club(20, "Udinese Calcio"), club(11, "Bologna U21")]
    assert found(teams, clubs) == {1: ("10", "sure"), 2: ("20", "sure"), 3: ("11", "sure")}


def test_a_namesake_of_another_country_is_not_the_club():
    assert found([team(1, "Everton", country="England")], [club(10, "Everton", country="Chile")]) == {}


def test_letters_and_abbreviations_do_not_matter():
    teams = [team(1, "F.K. Đakovo"), team(2, "Brøndby IF")]
    assert found(teams, [club(10, "Djakovo"), club(20, "Brondby IF")]) == {1: ("10", "sure"), 2: ("20", "sure")}


def test_a_name_only_alike_is_to_check():
    teams = [team(1, "Bologna"), team(2, "Udinese"), team(3, "Sampdoria Genova")]
    clubs = [club(10, "Bologna"), club(20, "Udinese"), club(30, "Sampdorio")]
    assert found(teams, clubs)[3] == ("30", "check")


def test_a_team_in_another_league_there_needs_a_closer_name():
    teams = [team(1, "Bologna"), team(2, "Udinese"), team(3, "Sampdoria"), team(4, "Genoa Cricket")]
    clubs = [club(10, "Bologna"), club(20, "Udinese"), club(30, "Sampdoria", "Italian Serie B")]
    clubs.append(club(40, "Genola", "Italian Serie B"))
    assert found(teams, clubs) == {1: ("10", "sure"), 2: ("20", "sure"), 3: ("30", "sure")}


def test_the_one_left_on_both_sides_is_to_check():
    teams = [team(1, "Bologna"), team(2, "Udinese"), team(3, "Zebre")]
    clubs = [club(10, "Bologna"), club(20, "Udinese"), club(30, "Juventus")]
    pairs = {p.team_id: p for p in fm_ids.pair(teams, clubs)}
    assert (pairs[3].fm_id, pairs[3].status) == ("30", "check") and pairs[3].how.startswith("left")


def test_national_teams_teams_without_a_league_and_names_of_no_letters_are_left_out():
    teams = [team(1, "Italy", "National team"), team(2, "Bologna", None), team(3, "???")]
    assert found(teams, [club(10, "Italy"), club(20, "Bologna"), club(30, "Roma", "Other")]) == {}


def test_what_the_user_decided_wins():
    pairs = [Pair(t, f"T{t}", "Italy", str(t * 10), f"C{t}", "check", "league") for t in (1, 2, 3, 4)]
    manual = [Pair(4, "T4", "Italy", "99", "Other", "sure", "by hand"), Pair(5, "T5", "Italy", "50", "C5", "sure", "")]
    out = fm_ids.decided(pairs, {(1, "10"): "ok", (2, "20"): "no", (3, "31"): "ok"}, manual)
    assert [(p.team_id, p.fm_id, p.status) for p in out] == [
        (1, "10", "sure"),
        (3, "30", "check"),  # the decision was about another club
        (4, "99", "sure"),
        (5, "50", "sure"),
    ]


def test_tables_are_written_and_read_again(tmp_path):
    pairs = [Pair(1, "Čukarički", "Serbia", "10", "FK Čukarički", "sure", "league 1.01 | SuperLiga")]
    fm_ids.write_table(tmp_path / "ids.tsv", pairs)
    assert (tmp_path / "ids.tsv").read_text(encoding="utf-8").startswith("fl_id\tfl_name\tcountry\tfm_id\tfm_name\t")
    assert fm_ids.read_table(tmp_path / "ids.tsv") == pairs
    (tmp_path / "rev.tsv").write_text("fl_id\tfm_id\tdecision\n1\t10\tno\n", encoding="utf-8")
    assert fm_ids.read_review(tmp_path / "rev.tsv") == {(1, "10"): "no"}


def test_the_clubs_of_several_files_each_once(tmp_path):
    a, b = tmp_path / "a.tsv", tmp_path / "b.tsv"
    a.write_text("country\tcomp\tleague\tfm_id\tname\nItaly\t1\tSerie A\t10\tBologna\n", encoding="utf-8")
    b.write_text(
        "comp\tfm_id\tname\tcountry\tleague\n2\t10\tOther\tItaly\tB\n2\t20\tRoma\tItaly\tB\n", encoding="utf-8"
    )
    assert fm_ids.read_clubs([a, b]) == [
        Club("10", "Bologna", "Italy", "1", "Serie A"),
        Club("20", "Roma", "Italy", "2", "B"),
    ]


def test_a_table_without_a_column(tmp_path):
    (tmp_path / "a.tsv").write_text("fm_id\tname\n1\tX\n", encoding="utf-8")
    with pytest.raises(PhotoKitError, match="a.tsv: no column country, comp, league"):
        fm_ids.read_clubs([tmp_path / "a.tsv"])
