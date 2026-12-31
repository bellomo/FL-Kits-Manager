"""The `fm` command: whole Football Manager packs without the window: ids (which FM club each team is), scan (what a
pack has for the game), build (its teams converted into a folder), measure (a new image template)."""

import pytest
from PIL import Image

import fake_fm
from conftest import build_ftex, dxt5_block
from flkm import cli, fm_cli, fm_ids
from test_catalog import COUNTRIES, make_game


@pytest.fixture
def italy(game):
    teams = [
        (1, "Bologna FC", "BOL", 50),
        (2, "Udinese", "UDI", 50),
        (3, "Sampdoria Genova", "SAM", 50),
        (4, "Lost", "LOS", 50),
    ]
    lines = "".join(f'{t}, "fan\\{t}"\n' for t in (1, 2, 3))
    make_game(game, teams, lines, [(10, "ITALY_D1_LEAGUE", 40)], [(t, 10) for t in (1, 2, 3, 4)], COUNTRIES)
    for t in (1, 2, 3):
        folder = game / "SiderAddons" / "content" / "kits" / "fan" / str(t) / "p1"
        folder.mkdir(parents=True)
        (folder / "config.txt").write_text(f"KitFile=u{t}p1\n", encoding="utf-8")
        (folder / f"u{t}p1.ftex").write_bytes(build_ftex(4, 4, 4, [dxt5_block(0)]))
    return game


@pytest.fixture
def clubs(tmp_path):
    path = tmp_path / "clubs.tsv"
    rows = [("10", "Bologna"), ("20", "Udinese"), ("30", "Sampdorio"), ("99", "Unknown")]
    path.write_text(
        "country\tcomp\tleague\tfm_id\tname\n" + "".join(f"Italy\t1\tSerie A\t{i}\t{n}\n" for i, n in rows),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def pack(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    for i in ("10", "20", "30", "77"):
        Image.new("RGB", (256, 256), (200, 30, 40)).save(folder / f"{i}_home_3d.png")
    return folder


def run(*argv):
    said = []
    code = fm_cli.main([str(a) for a in argv], said.append)
    return code, said


@pytest.fixture
def ids(italy, clubs, tmp_path):
    out = tmp_path / "ids.tsv"
    assert run("ids", "--game", italy, "--clubs", clubs, "--out", out)[0] == 0
    return out


def test_ids_writes_the_table_and_says_what_is_left_to_look_at(italy, clubs, tmp_path):
    code, said = run("ids", "--game", italy, "--clubs", clubs, "--out", tmp_path / "ids.tsv")
    assert code == 0
    assert said[:2] == ["check: 3 Sampdoria Genova = 30 Sampdorio?", "check: 4 Lost = 99 Unknown?"]
    assert said[-1] == f"4 teams paired, 2 to check, 0 without a club: {tmp_path / 'ids.tsv'}"


def test_ids_with_the_user_s_decisions(italy, clubs, tmp_path):
    (tmp_path / "review.tsv").write_text("fl_id\tfm_id\tdecision\n3\t30\tok\n4\t99\tno\n", encoding="utf-8")
    fm_ids.write_table(tmp_path / "hand.tsv", [fm_ids.Pair(2, "Udinese", "Italy", "21", "U", "sure", "by hand")])
    out = tmp_path / "ids.tsv"
    code, said = run(
        *("ids", "--game", italy, "--clubs", clubs, "--out", out),
        *("--review", tmp_path / "review.tsv", "--manual", tmp_path / "hand.tsv"),
    )
    assert code == 0 and said == [f"3 teams paired, 0 to check, 1 without a club: {out}"]
    assert {p.team_id: p.fm_id for p in fm_ids.read_table(out)} == {1: "10", 2: "21", 3: "30"}


def test_scan_lists_the_teams_of_a_pack(ids, pack, tmp_path):
    code, said = run("scan", "--pack", pack, "--ids", ids, "--out", tmp_path / "list.tsv")
    assert code == 0
    assert said == ["FM clubs of no team: 30, 77", f"4 clubs in the pack, 2 teams, 2 kits: {tmp_path / 'list.tsv'}"]
    code, said = run("scan", "--pack", pack, "--ids", ids, "--check", "--out", tmp_path / "list.tsv")
    assert said[-1].startswith("4 clubs in the pack, 3 teams, 3 kits")


def test_scan_when_every_club_has_its_team(ids, pack, tmp_path):
    for i in ("30", "77"):
        (pack / f"{i}_home_3d.png").unlink()
    assert len(run("scan", "--pack", pack, "--ids", ids, "--out", tmp_path / "list.tsv")[1]) == 1


def test_build_converts_the_teams_of_the_list(italy, ids, pack, tmp_path):
    run("scan", "--pack", pack, "--ids", ids, "--out", tmp_path / "list.tsv")
    out = tmp_path / "FM3D"
    base = ("build", "--game", italy, "--list", tmp_path / "list.tsv", "--jobs", 1)
    code, said = run(*base, "--out", out)
    assert code == 0 and said[-1] == f"2 teams of 2, 2 kits: {out}"
    assert (out / "Italy" / "Italy D1" / "Bologna FC" / "p1" / "u1p1.ftex").is_file()
    code, said = run(*base, "--out", tmp_path / "one", "--team", "2", "--layout", "fm24-3d")
    assert code == 0 and said[-1].startswith("1 teams of 1")


def test_build_with_a_model_for_the_teams_without_kits(italy, pack, tmp_path):
    (tmp_path / "list.tsv").write_text("fl_id\tslot\timage\n4\tp1\tpack\\10_home_3d.png\n", encoding="utf-8")
    argv = ("build", "--game", italy, "--list", tmp_path / "list.tsv", "--out", tmp_path / "O", "--jobs", 1)
    assert run(*argv)[0] == 1
    assert run(*argv, "--model", 1)[0] == 0
    assert (tmp_path / "O" / "Italy" / "Italy D1" / "Lost" / "p1" / "u4p1.ftex").is_file()


def test_build_says_how_far_it_is(capsys):
    said = []
    for n in range(1, 121):
        fm_cli.told(said.append)(n, 120, f"{n} X")
    assert said == ["50 of 120 teams", "100 of 120 teams", "120 of 120 teams"]


def test_build_is_an_error_when_a_team_is_not_made(italy, tmp_path):
    (tmp_path / "bad.png").write_bytes(b"no picture")
    (tmp_path / "list.tsv").write_text("fl_id\tslot\timage\n1\tp1\tbad.png\n", encoding="utf-8")
    out = tmp_path / "O"
    code, said = run("build", "--game", italy, "--list", tmp_path / "list.tsv", "--out", out, "--jobs", 1)
    assert code == 1 and said[-1] == f"0 teams of 1, 0 kits: {out}"


def test_build_without_the_teams_asked(italy, tmp_path):
    (tmp_path / "list.tsv").write_text("fl_id\tslot\timage\n1\tp1\ta.png\n", encoding="utf-8")
    argv = ("build", "--game", italy, "--list", tmp_path / "list.tsv", "--out", tmp_path / "O", "--team", "4")
    assert run(*argv) == (1, ["error: none of those teams is in list.tsv"])


def test_measure_writes_the_measures(tmp_path):
    (tmp_path / "in").mkdir()
    fake_fm.wide(sleeves=fake_fm.WHITE).save(tmp_path / "in" / "a.png")
    code, said = run("measure", "--pack", tmp_path / "in", "--out", tmp_path / "t.npz")
    assert code == 0 and (tmp_path / "t.npz").is_file() and (tmp_path / "t.png").is_file()
    assert said[0] == "axis: 209.5" and any(s.startswith("armpit: 300") for s in said)
    assert said[-1] == f"1 images: {tmp_path / 't.npz'}, {tmp_path / 't.png'}"


def test_errors_are_said_with_exit_code_1(tmp_path):
    code, said = run("measure", "--pack", tmp_path, "--out", tmp_path / "t.npz")
    assert code == 1 and said[0].startswith("error: no square pictures")
    code, said = run("scan", "--pack", tmp_path, "--ids", tmp_path / "none.tsv", "--out", tmp_path / "l.tsv")
    assert code == 1 and said[0].startswith("error: ")


@pytest.mark.parametrize("argv", [["ids", "--out", "x"], ["scan", "--out", "x"], ["build", "--out", "x"]])
def test_each_step_says_what_it_needs(argv, capsys):
    with pytest.raises(SystemExit):
        fm_cli.parse_args(argv)
    assert f"{argv[0]} needs" in capsys.readouterr().err


def test_cli_runs_the_fm_command_without_a_window(monkeypatch):
    seen = []
    monkeypatch.setattr(fm_cli, "main", lambda argv: seen.append(argv) or 0)
    assert cli.main(["fm", "scan"]) == 0 and seen == [["scan"]]


def test_export_makes_the_kits_for_football_manager(italy, clubs, ids, tmp_path):
    """the sure pairs of the table are named by FM id; a team without kits is said"""
    out = tmp_path / "fm"
    code, said = run("export", "--game", italy, "--ids", ids, "--out", out, "--format", "3d", "--jobs", 1)
    assert code == 0 and said == ["4 of 4 teams", "no kits in the game: Lost", f"3 images of 3 teams: {out}"]
    names = sorted(p.name for p in out.rglob("*.png"))
    assert names == ["10_home_3d.png", "20_home_3d.png", "Sampdoria Genova_home_3d.png"]


def test_export_of_a_kit_that_cannot_be_read(italy, tmp_path):
    (italy / "SiderAddons/content/kits/fan/1/p1/u1p1.ftex").write_bytes(b"no")
    code, said = run("export", "--game", italy, "--team", 1, "--out", tmp_path / "fm", "--format", "3d")
    assert code == 1 and said[1].startswith("not made: 1 Bologna FC, home: ")
