"""Which leagues, teams and kits the posters show: of the game, or of a kit pack's folder."""

import json
from types import SimpleNamespace

import pytest

from fake_posters import write_kits
from flkm import catalog
from flkm.game import logos
from flkm.posters import PosterError, sources
from test_catalog import COUNTRIES, make_game
from test_game_logos import png

TEAMS = [
    (1, "Zeta", "ZET", 50),
    (2, "Èta: FC", "ETA", 50),
    (3, "Gamma", "GAM", 50),
    (5, "Italy", "ITA", 50),
    (6, "Nowhere", "NOW"),
]
MAP = (
    '1, "FantasyKits\\Z"   # Zeta - fantasy kit\n'
    '2, "FantasyKits\\E"   # Eta - fantasy: p3, g1 | was: "fan\\E"\n'
    '3, "fan\\G"\n'
)
ITALY = ("Italy", "Italy D1")


def small_game(game, lines=MAP):
    make_game(game, TEAMS, lines, [(10, "ITALY_D1_LEAGUE", 40)], [(1, 10), (2, 10), (3, 10)], COUNTRIES)
    for folder, team in (("FantasyKits/Z", 1), ("FantasyKits/E", 2), ("fan/G", 3)):
        write_kits(game / "SiderAddons" / "content" / "kits" / folder, team)
    return catalog.load(game)


@pytest.fixture
def cat(game):
    return small_game(game)


def test_the_new_kits_of_a_team_in_place_of_those_it_wears(cat, tmp_path):
    built = write_kits(tmp_path / "new", 3)
    source = sources.New(cat, {3: SimpleNamespace(built=built, slots=("p1", "p2"))})
    new = {k.slot: k for k in source.kits(cat.get(3))}
    assert new["p1"].file.is_relative_to(built) and source.leagues.keys() == {ITALY}
    assert source.invented(cat.get(3), new["p1"]) and not source.invented(cat.get(3), new["p3"])
    old = source.kits(cat.get(1))[0]
    assert not old.file.is_relative_to(built) and source.invented(cat.get(1), old)


def test_only_the_teams_chosen_by_league_and_zone(cat):
    zone = "Southern Europe and Mediterranean"
    source = sources.Chosen(cat, [3, 5, 1, 99])  # 99: gone
    assert {k: [t.id for t in v] for k, v in source.leagues.items()} == {ITALY: [3, 1], ("National teams", zone): [5]}
    assert source.part(ITALY) == " - 2 teams" and source.part(("National teams", zone)) == ""
    assert sources.Chosen(cat, [1]).part(ITALY) == " - 1 team"
    assert sources.Chosen(cat, [1, 2, 3]).part(ITALY) == ""


def test_a_team_of_no_league_has_a_poster_too(cat, monkeypatch):
    lost = sources.Team(900, "Classics", "", None, None, None)
    monkeypatch.setattr(type(cat), "get", lambda self, i: lost if i == 900 else None)
    source = sources.Chosen(cat, [900, 1])
    assert source.leagues == {("", "Other teams"): [lost]} and source.part(("", "Other teams")) == ""


def test_the_leagues_and_the_national_teams_of_the_game(cat):
    source = sources.Game(cat)
    assert {k: [t.name for t in v] for k, v in source.leagues.items()} == {ITALY: ["Èta: FC", "Gamma", "Zeta"]}
    assert [t.name for t in source.nationals] == ["Italy"]
    assert [k.slot for k in sources.players(source.kits(cat.get(1)))] == ["p1", "p2", "p3"]


def test_which_kits_of_the_game_are_invented(cat):
    source = sources.Game(cat)

    def invented(team):
        return [k.slot for k in source.kits(cat.get(team)) if source.invented(cat.get(team), k)]

    assert (invented(1), invented(2), invented(3)) == (["p1", "p2", "p3", "g1"], ["p3", "g1"], [])
    assert not source.fantasy(*ITALY)


def test_a_league_is_all_fantasy_when_every_kit_is(game):
    lines = "".join(f'{i}, "FantasyKits\\{f}"\n' for i, f in ((1, "Z"), (2, "E"), (3, "G")))
    cat = small_game(game, lines)
    assert not sources.Game(cat).fantasy(*ITALY)  # the third team has no kits there
    write_kits(game / "SiderAddons" / "content" / "kits" / "FantasyKits" / "G", 3)
    assert sources.Game(catalog.load(game)).fantasy(*ITALY)


def test_the_logo_of_a_league(cat, game):
    source = sources.Game(cat)
    assert source.emblem(*ITALY) is None and source.emblem("Italy", "Other") is None
    file = game / "SiderAddons" / "livecpk" / "_World" / logos.emblem_files(10)["b", 256]
    file.parent.mkdir(parents=True)
    file.write_bytes(png(8, (9, 9, 9)))
    assert source.emblem(*ITALY).getpixel((0, 0))[:3] == (9, 9, 9)


def test_a_pack_s_teams_are_the_game_s_by_country_league_and_name(cat, tmp_path):
    pack = tmp_path / "Pack"
    write_kits(pack / "Italy" / "Italy D1" / "Eta_ FC", 9)
    write_kits(pack / "Italy" / "Italy D1" / "Zeta 1", 9)
    source = sources.Folder(pack, cat)
    assert source.name == "Pack" and [(t.id, t.name) for t in source.leagues[ITALY]] == [(2, "Èta: FC"), (1, "Zeta")]
    # the textures have another team's id in their names, and are the pack's
    found = source.kits(cat.get(2))
    assert [k.slot for k in found] == ["p1", "p2", "p3", "g1"] and found[0].file.is_relative_to(pack)
    assert source.emblem(*ITALY) is None and source.invented(cat.get(2), found[0])


def test_the_pack_s_word_that_all_is_invented_counts_only_for_whole_leagues(cat, tmp_path):
    pack = tmp_path / "Pack"
    write_kits(pack / "Italy" / "Italy D1" / "Zeta", 1)
    write_kits(pack / "Kenya" / "NSL" / "BB FC", 90001)
    source = sources.Folder(pack, cat, invented=True)
    assert not source.fantasy(*ITALY) and source.fantasy("Kenya", "NSL")
    assert not sources.Folder(pack, cat).fantasy("Kenya", "NSL")


def test_teams_the_game_does_not_have(cat, tmp_path):
    pack = tmp_path / "Pack"
    for parts, team in (
        (("Kenya", "NSL", "BB FC"), 1),
        (("Kenya", "NSL", "Équity"), 1),
        (("italy", "italy d1", "New"), 8),
    ):
        write_kits(pack.joinpath(*parts), team)
    write_kits(pack / "Serie X" / "Alone", 1)
    write_kits(pack / "Lone", 1)
    (pack / "map_Kenya.txt").write_text('90001, "FantasyKits\\Kenya\\NSL\\BB FC"\n', encoding="utf-8")
    source = sources.Folder(pack, cat)
    shown = {k: [t.name for t in v] for k, v in source.leagues.items()}
    assert shown == {
        ("", "Pack"): ["Lone"],
        ("", "Serie X"): ["Alone"],
        ITALY: ["New"],  # the league spelt as in the game
        ("Kenya", "NSL"): ["BB FC", "Équity"],
    }
    bb, equity = source.leagues["Kenya", "NSL"]
    assert bb.id == 90001 and equity.id < 0
    assert len(source.kits(equity)) == 4


def test_the_folder_may_be_one_team_or_national_teams(cat, tmp_path):
    lone = write_kits(tmp_path / "Lone", 7)
    source = sources.Folder(lone, cat)
    assert [t.name for t in source.leagues["", "Lone"]] == ["Lone"]
    write_kits(tmp_path / "Nations" / "Italy" / "National team" / "Italy", 5)
    source = sources.Folder(tmp_path / "Nations", cat)
    assert [t.id for t in source.nationals] == [5] and source.leagues == {}


def test_a_list_makes_leagues_of_teams_of_several_folders(cat, tmp_path):
    write_kits(tmp_path / "Pack" / "Kenya" / "NSL" / "BB FC", 90001)
    write_kits(tmp_path / "Other" / "Zeta", 1)
    rows = [[1, "Zeta", "Other/Zeta"], [90001, "BB FC", "Kenya/NSL/BB FC"]]
    (tmp_path / "list.json").write_text(json.dumps({"Italy - Italy D1": rows}), encoding="utf-8")
    source = sources.Folder(tmp_path / "Pack", cat, True, tmp_path / "list.json")
    assert [t.name for t in source.leagues[ITALY]] == ["BB FC", "Zeta"] and ("Kenya", "NSL") in source.leagues
    assert all(len(source.kits(t)) == 4 for t in source.leagues[ITALY])
    assert source.fantasy(*ITALY)  # the league is the one the list says
    (tmp_path / "list.json").write_text(json.dumps({"A - B": [[1, "Zeta", "Nowhere"]]}), encoding="utf-8")
    with pytest.raises(PosterError, match="no folder Nowhere"):
        sources.Folder(tmp_path / "Pack", cat, True, tmp_path / "list.json")


def test_a_folder_without_kits(cat, tmp_path):
    with pytest.raises(PosterError, match="no folder"):
        sources.Folder(tmp_path / "none", cat)
    (tmp_path / "empty").mkdir()
    with pytest.raises(PosterError, match="no kits"):
        sources.Folder(tmp_path / "empty", cat)
    team = tmp_path / "odd" / "Team" / "p1"
    team.mkdir(parents=True)
    (team / "other.ftex").write_bytes(b"")
    source = sources.Folder(tmp_path / "odd", cat)
    assert source.kits(source.leagues["", "odd"][0]) == []
