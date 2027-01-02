"""The `fantasy` command (fantasy_cli.py): every step on a fake game, from the scan to the kits in map.txt and back."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pytest
from fake_cloth import wear
from fake_fantasy import logos, make, painted
from PIL import Image
from test_fantasy_job import small
from test_fantasy_logofiles import word
from test_fantasy_sponsorfolder import logo

from flkm import cli, fantasy_cli, mannequin, status
from flkm.fantasy import FantasyError, cloth, install, paint, painting, workshop
from flkm.game import kitmap


@pytest.fixture
def run(game, tmp_path, monkeypatch):
    """a step in this process, on the fake game and a data folder of its own"""
    wear(monkeypatch, whole=True)
    make(game, monkeypatch)
    monkeypatch.setattr(cloth, "ready", lambda files=None: None)
    monkeypatch.setattr(install.process, "game_running", lambda: False)
    monkeypatch.setattr(install.install, "__defaults__", (False, lambda: False))
    monkeypatch.setattr(install.undo, "__defaults__", (None, lambda: False))
    data = tmp_path / "data"

    def step(*argv, jobs="1"):
        said = []
        code = fantasy_cli.main([*argv, "--game", str(game), "--data", str(data), "--jobs", jobs], out=said.append)
        return code, said

    step.data, step.game, step.map = data, game, install.map_file(game)
    return step


def test_every_step_from_the_scan_to_the_game_and_back(run, monkeypatch):
    monkeypatch.setattr(workshop, "in_letters", lambda folder: ["Alfa"])
    before = run.map.read_bytes()
    logos(run.data)
    assert run("scan")[1] == ["2 teams with generic shirts, 5 shirts"]
    code, said = run("prepare", "--offline")
    assert code == 0 and said[-1] == "2 teams prepared" and "  written in letters, no logo: Alfa" in said
    code, said = run("paint")
    assert (code, said) == (0, ["2 teams painted"])
    pictures = {p.relative_to(run.data): p.read_bytes() for p in run.data.glob("*/*/out/*/*.png")}
    assert (
        sorted({p.name for p in pictures}) == [f"{s}.png" for s in ("g1", "g2", "p1", "p2", "p3")]
        and len(pictures) == 8
    )

    code, said = run("paint", "--replay", "--team", "102", "--out", str(run.data / "again"))
    assert (code, said) == (0, ["1 teams painted again, 0 not the same"])

    assert run("build")[1] == ["2 teams built"]
    assert run("install", "--dry")[1] == ["2 teams would be installed; nothing written"]
    assert run.map.read_bytes() == before
    code, said = run("install")
    assert code == 0 and "map.txt as it was" in said[0] and said[-1] == "2 teams installed in FantasyKits"
    assert run("install") == (0, ["2 teams installed in FantasyKits"])  # again: the map is as it must be
    assert run("check") == (0, ["2 teams, 0 wrong"])
    assert kitmap.load(run.map).entries[101].folder == "FantasyKits\\Serbia\\First League\\Rudar Test"
    now = kitmap.load(run.map).entries  # the line says where the real shirts kept come from
    assert status.source(now[101]) == ("fantasy", ()) and "was:" not in now[101].comment
    assert 'was: "real"' in now[102].comment and status.source(now[102]) == ("pack", ("p3", "g1", "g2"))
    assert run("scan")[1] == ["2 teams with generic shirts, 5 shirts"]  # the kits under the fantasy ones
    assert run("undo", "--team", "101")[1][-1] == "the teams are back to the kits they had"
    assert kitmap.load(run.map).entries[101].folder == "gen"
    assert run("undo")[0] == 0 and run.map.read_bytes().lstrip(b"\xef\xbb\xbf") == before
    assert run("undo")[1] == ["no fantasy kits in map.txt"]


# ---------------------------------------------------------------- all of them at once


def test_all_the_steps_in_one_but_the_game_stays_as_it_is(run, monkeypatch):
    small(monkeypatch, trouble=(102,))
    before = run.map.read_bytes()
    logos(run.data)
    monkeypatch.setattr(mannequin, "use", lambda files: True)
    argv = ("make", "--offline", "--league", "first league")  # capitals do not count
    code, said = run(*argv)
    assert code == 1 and "nothing is in the game" in said[-1] and "1 with something wrong" in said[-1]
    assert (
        "== Step 3 of 4 · Serbia: painting First League" in said and "  102 Real Test: failed: ValueError: no" in said
    )
    assert any(s.startswith("  103 Ghost: skipped: ") for s in said)
    assert "  101 Rudar Test: unreadable: p2: hard to read, sponsor" in said
    assert (run.data / "fantasy/Serbia/sheets/kits_1.png").is_file()
    assert (run.data / "fantasy/Serbia/install/Serbia/First League/Rudar Test/p1/config.txt").is_file()
    assert run.map.read_bytes() == before and not (run.map.parent / install.TOP).exists()


def test_one_team_and_what_there_is_not_to_make(run, monkeypatch):
    small(monkeypatch)
    monkeypatch.setattr(mannequin, "use", lambda files: True)
    logos(run.data)
    code, said = run("make", "--offline", "--team", "102", "--country", "serbia")
    assert code == 0 and "  102 Real Test: done: p3, g1, g2" in said and not any("101" in s for s in said)
    assert "  102 Real Test: done: p1, p2, p3, g1, g2" in run("make", "--offline", "--team", "102", "--real")[1]
    only = ("--real", "--kits", "Home,goalkeeper")
    assert "  102 Real Test: done: p1, g1, g2" in run("make", "--offline", "--team", "102", *only)[1]
    assert run("make", "--offline", "--team", "103")[1][-1].startswith("nothing to make")
    assert "no league Nowhere" in run("make", "--offline", "--league", "Nowhere")[1][0]


def test_a_site_that_does_not_answer_is_said(run):
    said = []
    command = fantasy_cli.Command(fantasy_cli.parse_args(["make"]), said.append)
    command._heard(fantasy_cli.job.Wait("a.org", 40), {})
    command._heard(fantasy_cli.job.Team(1, "working", "painting p1"), {1: "A"})
    command._heard(fantasy_cli.job.Line("Wikidata: the towns of Fiji…"), {})
    assert said == ["  a.org does not answer: asked again in 40 s", "  Wikidata: the towns of Fiji…"]


def test_a_league_by_itself(run):
    logos(run.data)
    run("scan")
    assert "is it the game's name?" in run("prepare", "--offline", "--league", "Nowhere")[1][0]
    file = run.data / "fantasy" / "Serbia" / "teams.json"
    assert run("prepare", "--offline", "--league", "First League")[0] == 0
    (mine,) = json.loads(file.read_text(encoding="utf-8"))
    other = mine | {"id": 7, "league": "Second League", "name": "Other"}
    file.write_text(json.dumps([mine, other]), encoding="utf-8")
    code, said = run("prepare", "--offline", "--league", "First League")
    assert "Serbia: 1 teams (fantasy)" in said
    assert [t["id"] for t in json.loads(file.read_text(encoding="utf-8"))] == [101, 7]  # the other league stays
    assert [t["id"] for g in painting.groups(file.parent, leagues=["Second League"])[0] for t, _ in g] == [7]
    assert "none of those teams" in run("undo", "--league", "Nowhere")[1][0]


# ---------------------------------------------------------------- the steps, one by one


def test_the_drawing_is_the_same_for_the_same_seed(run, monkeypatch):
    seen = []
    painted(run.data)
    painted(run.data, team_id=102)
    monkeypatch.setattr(painting, "paint_group", lambda job: seen.append(job) or [(t["id"], None) for t, _ in job[3]])
    assert run("paint", "--seed", "7", "--only", "shirts", "--out", str(run.data / "o")) == (0, ["2 teams painted"])
    ((data, out, seed, group),) = seen
    assert (seed, out) == (7, run.data / "o" / "fantasy" / "Serbia") and group[0][1] == ["p1", "p2", "p3"]
    run("paint", "--alone")
    assert len(seen) == 1 + 4  # two teams, their shirts and then their keepers


def test_some_teams_by_themselves(run, monkeypatch):
    painted(run.data)
    painted(run.data, team_id=102, todo=["g1"], plans={})
    seen = []
    monkeypatch.setattr(painting, "paint_again", lambda job: seen.append(job) or [(job[3]["id"], "trouble")])
    code, said = run("paint", "--team", "101,102", "--only", "shirts")
    assert code == 1 and said == ["101: trouble", "1 teams painted; 1 with something wrong"]
    assert seen[0][4] == ["p1", "p2", "p3"]
    assert run("paint", "--team", "5")[1] == ["error: none of those teams is prepared"]


def test_other_kits_for_one_team(run, monkeypatch):
    painted(run.data)
    seen = []
    monkeypatch.setattr(painting, "paint_group", lambda job: seen.append(job) or [(101, None)])
    out = run.data / "try"
    assert run("paint", "--team", "101", "--seed", "4", "--out", str(out)) == (0, ["1 teams painted"])
    run("paint", "--team", "101", "--alone")
    assert [(job[1], job[2]) for job in seen] == [
        (out / "fantasy" / "Serbia", 4),
        (run.data / "fantasy" / "Serbia" / "out", 0),
    ]
    assert seen[0][3][0][1] == ["p1", "p2", "p3", "g1", "g2"]


def test_many_teams_say_how_far_they_are(run):
    command = fantasy_cli.Command(fantasy_cli.parse_args(["scan"]), said := [].append)
    said = []
    command.say = said.append
    assert command.told((i, None) for i in range(401)) == 401 and said == ["200 teams", "400 teams"]


def test_sheets(run, monkeypatch):
    folder = painted(run.data)
    painted(run.data, team_id=102, slots=())
    assert run("sheet", "--close") == (0, [str(folder / "sheets" / "close_1.png"), "1 teams"])
    assert run("sheet")[1] == ["error: the game's models cannot be read"]
    monkeypatch.setattr(mannequin, "use", lambda files: True)
    assert run("sheet") == (0, [str(folder / "sheets" / "kits_1.png"), "1 teams"])


def test_a_logo_found_by_hand(run, tmp_path, monkeypatch):
    word().save(tmp_path / "a.png")
    code, said = run("logo", "--name", "mine", "--file", str(tmp_path / "a.png"), "--on-white", "--box", "0,0,50,100")
    assert code == 0 and said[0].endswith("mine, better as mono")
    with Image.open(run.data / "logos" / "color" / "mine.png") as im:
        assert im.width < 300
    asked = []
    data = (tmp_path / "a.png").read_bytes()
    monkeypatch.setattr(fantasy_cli.Web, "picture", lambda self, title: asked.append(title) or data)
    assert run("logo", "--name", "web", "--commons", "File:A.svg")[0] == 0 and asked == ["File:A.svg"]
    assert "no picture" in run("logo", "--name", "x", "--file", "none.png")[1][0]
    (tmp_path / "b.png").write_bytes(b"text")
    assert "cannot be read" in run("logo", "--name", "x", "--file", str(tmp_path / "b.png"))[1][0]


def test_steps_out_of_order_are_said(run):
    assert run("prepare")[1] == ["error: no scan yet: run the scan step first"]
    assert "nothing prepared" in run("paint")[1][0]
    (run.data / "scan.json").parent.mkdir(exist_ok=True)
    (run.data / "scan.json").write_text("{}")
    assert "whole countries" in run("prepare", "--team", "5")[1][0]
    painted(run.data)
    assert "not built" in run("install")[1][0]


def test_what_no_site_answered_is_said(run, monkeypatch):
    run("scan")
    monkeypatch.setattr("flkm.fantasy.brands.Chooser._gather", lambda self, *a: self.web.missed.update(x="busy"))
    assert "  no answer: busy" in run("prepare", "--offline")[1]


def test_logos_are_asked_for_again(run, monkeypatch):
    """the teams stay as they were prepared, but for the logos; which to paint again is said"""
    run("scan")
    run("prepare", "--offline")
    assert run("prepare", "--offline", "--again") == (0, ["0 teams with other logos"])
    monkeypatch.setattr("flkm.fantasy.brands.Chooser.again", lambda self, teams: [t["id"] for t in teams])
    code, said = run("prepare", "--offline", "--again")
    assert code == 0 and said[-1] == "2 teams with other logos"
    assert sum(len(s.split("--team ")[1].split(",")) for s in said[:-1]) == 2


def test_banks_may_be_asked_for(run, monkeypatch):
    run.data.mkdir()
    (run.data / "scan.json").write_text("{}")
    asked, real = [], workshop.Prepare
    monkeypatch.setattr(workshop, "Prepare", lambda *a, **k: asked.append(k) or real(*a, **k))
    assert run("prepare", "--offline")[0] == run("prepare", "--offline", "--banks")[0] == 0
    assert [k["banks"] for k in asked] == [False, True] and asked[0]["sponsors"] is None


def test_the_kits_of_another_data_folder_are_beside(run, tmp_path):
    run("scan")
    team = {"id": 5, "name": "X", "league": "L", "country": "Serbia", "motif": {"kind": "sea"}}
    workshop.write(tmp_path / "other" / "paesi" / "Serbia" / "teams.json", [team])
    code, said = run("prepare", "--offline", "--beside", str(tmp_path / "other"))
    assert code == 0 and "1 teams beside them" in said


def test_more_folders_may_be_beside(run, tmp_path):
    run("scan")
    rows = [{"id": n, "name": "X", "league": "L", "country": "Serbia", "motif": {"kind": "sea"}} for n in (5, 6)]
    workshop.write(tmp_path / "other5" / "paesi" / "Serbia" / "teams.json", rows[:1])
    workshop.write(tmp_path / "other6" / "paesi" / "Serbia" / "teams.json", rows)  # team 5's kits before: not counted
    said = run("prepare", "--offline", "--beside", f"{tmp_path / 'other5'},{tmp_path / 'other6'}")[1]
    assert said.count("1 teams beside them") == 2


def test_marks_hard_to_read_are_said(run, monkeypatch):
    run("scan")
    run("prepare", "--offline")
    monkeypatch.setattr("flkm.fantasy.paint.hard_to_read", lambda info: ["sponsor"])
    said = run("paint")[1]
    assert any(s.startswith("hard to read: ") and s.endswith(" p1: sponsor") for s in said)


def test_what_prepare_leaves_out_is_said(run):
    run.data.mkdir()
    (run.data / "scan.json").write_text(json.dumps({"103": {"p1": "S"}, "102": {"p3": "S"}}))
    logos(run.data)
    code, said = run("prepare", "--offline")
    assert code == 0 and "left out: 103 Ghost: the game's own kits, no kitserver folder" in said
    assert "Serbia: 1 teams (coherent)" in said


def test_the_fonts_cut_again_from_the_game_are_used_in_place_of_the_apps(run, monkeypatch):
    used = []
    monkeypatch.setattr(fantasy_cli.fontstore, "give", lambda teams, info: used.append(len(info)) or {101: None})
    monkeypatch.setattr(fantasy_cli.job, "build_team", lambda job: (101, None))
    painted(run.data)
    assert run("build")[0] == 0
    assert run("fonts") == (0, ["2 fonts"])
    assert run("build")[0] == 0
    assert used == [42, 2]


def test_a_font_that_is_not_in_the_game(run, monkeypatch):
    monkeypatch.setattr(fantasy_cli.fontstore, "build", lambda *a: ["Lost FC"])
    monkeypatch.setattr(fantasy_cli.fontstore, "load", lambda *a: {"a": 1})
    assert run("fonts")[1] == ["not in this game: the font of Lost FC", "1 fonts"]


def test_teams_that_cannot_be_built(run):
    painted(run.data, slots=("p1",))
    code, said = run("build")
    assert code == 1 and "not painted: p2, p3, g1" in said[0] and said[-1] == "1 teams built; 1 with something wrong"


def test_a_map_that_gives_other_kits(run):
    painted(run.data)
    code, said = run("check")
    assert code == 1 and "map.txt gives it" in said[0]


def test_what_is_wrong_in_the_kits(run, monkeypatch):
    folder = painted(run.data)
    now = Path("x")
    monkeypatch.setattr(fantasy_cli.kitfiles, "wrong", lambda made, now, todo: ["p1", "g1"])
    team = workshop.teams_of(folder)[0]
    assert fantasy_cli.check_team((folder, team, now, now)) == (101, "p1, g1")


# ---------------------------------------------------------------- options


def test_defaults():
    a = fantasy_cli.parse_args(["paint"])
    assert (a.seed, a.jobs, a.only, a.country, a.team) == (0, fantasy_cli.JOBS, "all", None, None)
    a = fantasy_cli.parse_args(["paint", "--country", "Mali, Chad", "--team", "1,2"])
    assert (a.country, a.team) == (["Mali", "Chad"], [1, 2])


@pytest.mark.parametrize(
    "argv",
    [
        ["dance"],
        ["paint", "--team", "x"],
        ["logo", "--name", "a"],
        ["logo", "--name", "a", "--file", "b", "--commons", "c"],
        ["logo", "--name", "a", "--file", "b", "--box", "1,2"],
        ["paint", "--replay"],
        ["paint", "--seed", "-1"],
        ["paint", "--jobs", "0"],
        ["make", "--replay", "--out", "x"],
        ["make", "--kits", "home,fourth"],
        ["paint", "--kits", "home"],
        ["prepare", "--again", "--league", "A"],
    ],
)
def test_options_that_make_no_sense(argv, capsys):
    with pytest.raises(SystemExit):
        fantasy_cli.parse_args(argv)
    assert "error" in capsys.readouterr().err


def test_the_game_folder(tmp_path, home):
    said = []
    assert fantasy_cli.main(["scan"], out=said.append) == 1 and "--game" in said[0]
    assert fantasy_cli.main(["scan", "--game", str(tmp_path)], out=said.append) == 1 and "no game in" in said[1]


def test_the_data_folder_is_the_apps_own(home):
    assert fantasy_cli.Command(fantasy_cli.parse_args(["scan"]), print).data == home / "fantasy"


def test_the_cloth_is_measured_from_the_game_only_once(run, home, monkeypatch):
    asked = []
    monkeypatch.setattr(cloth, "ready", asked.append)
    painted(run.data)
    monkeypatch.setattr(paint, "paint", lambda *a: None)
    monkeypatch.setattr(workshop, "ready", lambda data: None)
    run("paint", "--only", "shirts")
    cloth.cache_file().parent.mkdir(parents=True, exist_ok=True)
    cloth.cache_file().touch()
    run("paint", "--only", "shirts")
    assert asked[0] is not None and asked[1] is None


def test_more_processes(run, monkeypatch):
    args = fantasy_cli.parse_args(["paint", "--jobs", "2", "--data", str(run.data), "--game", str(run.game)])
    command = fantasy_cli.Command(args, print)
    for pool in (command.pool(), command.painters()):
        assert isinstance(pool, ProcessPoolExecutor)
        pool.shutdown()
    assert run("scan", jobs="2")[1] == ["2 teams with generic shirts, 5 shirts"]  # really in two


def test_the_command_of_the_app(monkeypatch):
    asked = []
    monkeypatch.setattr(fantasy_cli, "main", lambda argv: asked.append(argv) or 3)
    assert cli.main(["fantasy", "scan", "--jobs", "1"]) == 3 and asked == [["scan", "--jobs", "1"]]


def test_an_error_is_one_line(run, monkeypatch):
    def broken(self):
        raise FantasyError("a reason")

    monkeypatch.setattr(fantasy_cli.Command, "scan", broken)
    assert run("scan") == (1, ["error: a reason"])


# ---------------------------------------------------------------- the user's own sponsors


def test_a_folder_of_sponsors_is_looked_at_and_used(run, tmp_path, monkeypatch):
    small(monkeypatch)
    monkeypatch.setattr(mannequin, "use", lambda files: True)
    folder = tmp_path / "Sponsor"
    logo(folder / "Serbia" / "Elixir.png", (60, 20))
    code, said = run("sponsors", "--sponsors", str(folder))
    assert code == 0 and said[0] == f"1 logo in {folder}" and "1 for Serbia" in said
    assert "will look blurred" in said[2] and said[-1] == "0 not used, 1 to look at"
    logo(folder / "Nowhere" / "A.png")
    code, said = run("sponsors", "--sponsors", str(folder))
    assert code == 1 and "  not used: Nowhere: no country of that name" in said
    logos(run.data)
    given = ("--sponsors", str(folder), "--only-sponsors")
    assert run("make", "--offline", "--team", "101", *given)[0] == 0
    file = run.data / "fantasy" / "Serbia" / "teams.json"
    assert json.loads(file.read_text(encoding="utf-8"))[0]["brand_info"]["sponsor"]["name"] == "Elixir"
    run("scan")
    assert run("prepare", "--offline", *given)[0] == 0
    assert json.loads(file.read_text(encoding="utf-8"))[0]["sponsor"]["own"]


@pytest.mark.parametrize(
    "argv",
    [
        ("make", "--only-sponsors"),
        ("paint", "--sponsors", "x"),
        ("sponsors",),
        ("prepare", "--again", "--sponsors", "x"),
    ],
)
def test_the_folder_of_sponsors_goes_with_some_steps(argv):
    with pytest.raises(SystemExit):
        fantasy_cli.parse_args(list(argv))
