"""The `status` command: which kits every team of the game has now and from where, read in map.txt, as a list by
league; the game is only read."""

import datetime

import pytest

from flkm import catalog, cli, status
from flkm.game import kitmap
from test_catalog import COUNTRIES, make_game

FANTASY = "FantasyKits\\Italy\\X"


def kind(line):
    entries = kitmap.parse(line).entries
    return status.source(next(iter(entries.values())) if entries else None)


@pytest.mark.parametrize(
    "line, expected",
    [
        ("", ("game", ())),
        ('1, "FotoKits3\\Italy\\X"   # FM27 3D', ("fm3d", ())),
        ('1, "FLKitsManager\\1 X"', ("app", ())),
        ('1, "FotoKits\\X"', ("photos", ())),
        ('1, "fan\\X"   # FL26 Mod Studio: Serie A/1 made', ("fan", ())),
        ('1, "_FL26Megapack\\X"   # FL26 Mod Studio: Serie A/1', ("pack", ())),
        ('1, "_FL26Megapack\\X"   # FL26 Mod Studio: Serie A/1 made', ("drawn", ())),
        (f'1, "{FANTASY}"   # X - fantasy kit | was: "fan\\X"', ("fantasy", ())),
        (f'1, "{FANTASY}"   # X - fantasy: p1, p2, p3, g1', ("fantasy", ())),
        (f'1, "{FANTASY}"', ("fantasy", ())),
        # real shirts kept, only the generic ones made anew: counted where the real ones come from
        (f'1, "{FANTASY}"   # X - fantasy: p3, g1 | was: "FotoKits3\\X"', ("fm3d", ("p3", "g1"))),
        (
            f'1, "{FANTASY}"   # X - fantasy: p3 | was: "fan\\X", was: "_FL26Megapack\\X" | x made',
            ("fan", ("p3",)),
        ),
        (  # its older lines, in no order of time: the pack all started from counts last
            f'1, "{FANTASY}"   # X - fantasy: g1 | was: "_FL26Megapack\\X", was: "FotoKits3\\X" | x made',
            ("fm3d", ("g1",)),
        ),
        (f'1, "{FANTASY}"   # X - fantasy: g1 | was: "FotoKits\\X", was: "fan\\X"', ("fan", ("g1",))),
    ],
)
def test_where_a_team_s_kits_come_from(line, expected):
    assert kind(line) == expected


@pytest.fixture
def full(game):
    """three Italian teams of a league (fantasy, FM 3D with its keeper made anew, the game's own), a national team and a
    team of no league, both without any kit"""
    lines = (
        f'1, "{FANTASY}"   # Alfa - fantasy kit | was: "_FL26Megapack\\A"\n'
        '2, "FantasyKits\\B"   # Beta - fantasy: g1 | was: "FotoKits3\\B"\n'
    )
    teams = [
        (1, "Alfa", "ALF", 50),
        (2, "Beta", "BET", 50),
        (3, "Gamma", "GAM", 50),
        (5, "Italy", "ITA", 50),
        (6, "Nowhere", "NOW"),
    ]
    make_game(game, teams, lines, [(10, "ITALY_D1_LEAGUE", 40)], [(1, 10), (2, 10), (3, 10)], COUNTRIES)
    for slot in ("p1", "p2", "g1"):
        folder = game / "SiderAddons" / "content" / "kits" / "FantasyKits" / "B" / slot
        folder.mkdir(parents=True)
        (folder / f"u2{slot}.ftex").write_bytes(b"")
    own = game / "SiderAddons" / "livecpk" / "own" / "Asset/model/character/uniform/texture/#windx11"
    own.mkdir(parents=True)
    (own / "u0003p1.ftex").write_bytes(b"")
    ini = game / "SiderAddons" / "sider.ini"
    ini.write_text(ini.read_text(encoding="utf-8") + '\ncpk.root = ".\\livecpk\\own"\n', encoding="utf-8")
    return game


def test_the_list_counts_every_team_once(full):
    text = status.report(catalog.load(full), datetime.date(2026, 12, 25))
    assert "2026-12-25" in text and "all 5 teams" in text
    assert "| Fantasy kits | 1 | 1 | 20.0% |" in text
    assert "| Football Manager 3D | 1 | 1 | 20.0% |" in text
    assert "| The game's own | 1 | 1 | 20.0% |" in text
    assert "| No kits at all | 2 | 0 | 40.0% |" in text  # leagues: national teams and teams of no league are none
    assert "| **Total** | **5** | **1** | **100%** |" in text
    assert "Fan kits" not in text  # only the sources there are


def test_the_list_by_league_names_every_team(full):
    text = status.report(catalog.load(full), datetime.date(2026, 12, 25))
    league = text[text.index("### Italy - Italy D1 (3)") :]
    assert "- **Fantasy kits (1):** Alfa (1) 0+0" in league
    assert "- **Football Manager 3D (1):** Beta (2) 2+1 [fantasy: g1]" in league
    assert "- **The game's own (1):** Gamma (3)" in league
    assert "### National teams (1)" in text and "### No league (1)" in text


def test_the_command_writes_the_list_and_only_reads_the_game(full, tmp_path):
    before = {p: p.stat().st_mtime_ns for p in full.rglob("*")}
    said = []
    out = tmp_path / "status.md"
    assert status.main(["--game", str(full), "--out", str(out)], said.append) == 0
    assert out.read_text(encoding="utf-8").startswith("# Kits in the game")
    assert said == [
        "Football Manager 3D: 1",
        "Fantasy kits: 1",
        "The game's own: 1",
        "No kits at all: 2",
        f"5 teams: {out}",
    ]
    assert {p: p.stat().st_mtime_ns for p in full.rglob("*")} == before


def test_only_some_teams(full, tmp_path):
    said, out = [], tmp_path / "status.md"
    argv = ["--game", str(full), "--out", str(out)]
    assert status.main([*argv, "--country", "italy", "--league", "Italy D1", "--team", "1,2"], said.append) == 0
    assert said == ["Football Manager 3D: 1", "Fantasy kits: 1", f"2 teams: {out}"]
    text = out.read_text(encoding="utf-8")
    assert "### Italy - Italy D1 (2)" in text and "Gamma" not in text and "National teams" not in text
    assert status.main([*argv, "--team", "77"], said.append) == 1 and said[-1] == "error: no team 77"


def test_without_a_game(tmp_path):
    said = []
    assert status.main(["--game", str(tmp_path), "--out", str(tmp_path / "s.md")], said.append) == 1
    assert said == [f"error: no game in {tmp_path}"]


def test_cli_runs_the_status_command_without_a_window(monkeypatch):
    seen = []
    monkeypatch.setattr(status, "main", lambda argv: seen.append(argv) or 0)
    assert cli.main(["status", "--out", "x"]) == 0 and seen == [["--out", "x"]]
