"""The `kits` command: kits from photos in a terminal (and in Claude sessions), without the window. It reads the game
(never writes it) and writes only into --out: the textures, the notes, report.txt and, with --preview, a picture
per kit."""

import pytest
from PIL import Image

from conftest import build_ftex, dxt5_block, shirt_photo
from flkm import cli, kits_cli, settings
from flkm.photokit import models
from flkm.photokit.team import MadeTeam
from flkm.game.files import GameFiles
from test_mannequin import game_with_models

CREST_COLOUR = (20, 60, 160, 255)
RED, CREAM, BLUE, BLACK = (200, 30, 40), (240, 230, 210), (30, 60, 160), (10, 10, 10)


@pytest.fixture
def fake_game(game):
    """a fake game whose livecpk has the 512 px crest of team 186"""
    (game / "SiderAddons" / "sider.ini").write_text('cpk.root = ".\\livecpk\\_World"\n', encoding="utf-8")
    flag = game / "SiderAddons" / "livecpk" / "_World" / "common" / "render" / "symbol" / "flag"
    flag.mkdir(parents=True)
    Image.new("RGBA", (512, 512), CREST_COLOUR).save(flag / "e_000186_r_ll.png")
    (game / "Data").mkdir()
    return game


@pytest.fixture
def photos(tmp_path):
    src = tmp_path / "photos"
    src.mkdir()
    shirt_photo(size=600, collar=RED).save(src / "home_1.png")
    Image.new("RGB", (60, 60), BLACK).save(src / "home_shorts_1.jpg")
    shirt_photo(size=600, body=CREAM, collar=CREAM, sleeve=BLUE).save(src / "away_1.png")
    (src / "notes.txt").write_text("not a photo", encoding="utf-8")
    Image.new("RGB", (40, 40), BLUE).save(src / "stadium.png")  # a picture whose name says no kit
    return src


def run(argv, method="drawn"):
    """the command with the method given (the drawn one: the mapping needs the game's models)"""
    lines = []
    code = kits_cli.main(argv + ["--method", method], out=lines.append)
    return code, lines


def test_parse_args_defaults():
    a = kits_cli.parse_args(["--game", "G", "--team", "186", "--photos", "P", "--out", "O"])
    assert (a.game, a.team, a.photos, a.out) == ("G", 186, "P", "O")
    assert a.method == "mapping" and a.kits is None and a.preview is False and a.makers is None


def test_parse_args_kits_and_options():
    a = kits_cli.parse_args(
        ["--game", "G", "--team", "1", "--photos", "P", "--out", "O", "--kits", "home,gk", "--preview", "--makers", "M"]
    )
    assert (a.kits, a.preview, a.makers) == (["home", "gk"], True, "M")


def test_without_a_game_the_one_of_the_window(fake_game, photos, tmp_path):
    argv = ["--team", "186", "--photos", str(photos), "--out", str(tmp_path / "out"), "--method", "drawn"]
    code, lines = run(argv)
    assert code == 1 and lines[-1] == "error: say where the game is with --game"
    settings.save(settings.Settings(game_dir=str(fake_game)))
    assert run(argv)[0] == 0


def test_parse_args_rejects_an_unknown_kit():
    with pytest.raises(SystemExit):
        kits_cli.parse_args(["--game", "G", "--team", "1", "--photos", "P", "--out", "O", "--kits", "home,fourth"])


def test_photos_of_a_folder(photos):
    found, ignored = kits_cli.photos_of(photos)
    assert found == {
        "home": {"shirt": [photos / "home_1.png"], "shorts": [photos / "home_shorts_1.jpg"]},
        "away": {"shirt": [photos / "away_1.png"]},
    }
    assert ignored == ["stadium.png"]  # pictures only: notes.txt is not one


def test_photos_of_only_the_kits_asked(photos):
    found, _ = kits_cli.photos_of(photos, ["away"])
    assert found == {"away": {"shirt": [photos / "away_1.png"]}}


def test_photos_of_the_ref_folder_the_app_made(tmp_path, photos):
    """--photos can be the app's work folder of a team: its photos are in ref\\"""
    work = tmp_path / "work"
    (work / "ref").mkdir(parents=True)
    (photos / "home_1.png").replace(work / "ref" / "home_1.png")
    (photos / "away_1.png").replace(work / "ref" / "back_away_1.png")
    Image.new("RGB", (64, 64), RED).save(work / "home.png")  # the texture made last: not a photo
    Image.new("RGB", (64, 64), RED).save(work / "crest.png")
    found, ignored = kits_cli.photos_of(work)
    assert found == {
        "home": {"shirt": [work / "ref" / "home_1.png"]},
        "away": {"back": [work / "ref" / "back_away_1.png"]},
    }
    assert ignored == []


def test_kits_end_to_end_writes_only_into_out(fake_game, photos, tmp_path):
    before = sorted(p.relative_to(fake_game) for p in fake_game.rglob("*"))
    out = tmp_path / "out"
    code, lines = run(["--game", str(fake_game), "--team", "186", "--photos", str(photos), "--out", str(out)])
    assert code == 0
    assert sorted(p.relative_to(fake_game) for p in fake_game.rglob("*")) == before  # the game is only read
    for kit in ("home", "away"):
        with Image.open(out / f"{kit}.png") as t:
            assert t.size == (2048, 2048)
    assert not (out / "third.png").exists()
    assert (out / "makers").is_dir()  # the makers' cache of this run: in --out unless --makers says
    report = (out / "report.txt").read_text(encoding="utf-8")
    assert report.splitlines() == lines
    assert "method: drawn" in lines and "team: 186" in lines
    assert f"p1 home: {out / 'home.png'}" in lines and f"p2 away: {out / 'away.png'}" in lines
    assert "missing: third, gk" in lines
    assert "ignored (no kit in the name): stadium.png" in lines
    assert any(line.startswith("time: ") and line.endswith(" s") for line in lines)
    assert not list(out.glob("preview_*.png"))


def test_kits_progress_bar_is_shown_but_not_in_the_report(fake_game, photos, tmp_path):
    out, lines, steps = tmp_path / "out", [], []
    argv = ["--game", str(fake_game), "--team", "186", "--photos", str(photos), "--out", str(out), "--method", "drawn"]
    assert kits_cli.main(argv, out=lines.append, steps=steps.append) == 0
    assert steps == [
        "[....................] 0/5 draft from the photos",
        "[####................] 1/5 home, away: logos on the photos",
        "[########............] 2/5 maker's logo",
        "[############........] 3/5 home: drawing",
        "[################....] 4/5 away: drawing",
        "[####################] 5/5 done",
    ]
    assert (out / "report.txt").read_text(encoding="utf-8").splitlines() == lines


def test_kits_preview_pictures(fake_game, photos, tmp_path):
    out = tmp_path / "out"
    code, lines = run(
        ["--game", str(fake_game), "--team", "186", "--photos", str(photos), "--out", str(out), "--preview"]
    )
    assert code == 0
    assert "note: the game's kit models were not found: the previews show no mannequin" in lines
    with Image.open(out / "preview_away.png") as p:  # one photo, then the texture
        assert p.size == (2 * kits_cli.PREVIEW, kits_cli.PREVIEW)
    for kit in ("home", "away"):
        assert f"preview: {out / f'preview_{kit}.png'}" in lines


def test_kits_preview_with_the_mannequin(fake_game, photos, tmp_path, make_cpk):
    game_with_models(fake_game, make_cpk)
    out = tmp_path / "out"
    code, lines = run(
        ["--game", str(fake_game), "--team", "186", "--photos", str(photos), "--out", str(out), "--preview"]
    )
    assert code == 0 and not any("models were not found" in line for line in lines)
    with Image.open(out / "preview_away.png") as p:  # photo, mannequin (front, side, back), texture
        assert p.height == kits_cli.PREVIEW and p.width > 3 * kits_cli.PREVIEW


def test_kits_only_the_kits_asked_and_a_makers_folder(fake_game, photos, tmp_path):
    out, makers = tmp_path / "out", tmp_path / "makers"
    code, lines = run(
        ["--game", str(fake_game), "--team", "186", "--photos", str(photos), "--out", str(out), "--kits", "away"]
        + ["--makers", str(makers)]
    )
    assert code == 0
    assert (out / "away.png").is_file() and not (out / "home.png").exists()
    assert makers.is_dir() and not (out / "makers").exists()
    assert not any(line.startswith("missing") for line in lines)  # only the kits asked count


def test_kits_asked_without_a_photo_are_missing(fake_game, photos, tmp_path):
    out = tmp_path / "out"
    code, lines = run(
        ["--game", str(fake_game), "--team", "186", "--photos", str(photos), "--out", str(out), "--kits", "away,gk"]
    )
    assert code == 0 and "missing: gk" in lines


def test_kits_without_photos_of_the_kits_asked(fake_game, photos, tmp_path):
    out = tmp_path / "out"
    code, lines = run(
        ["--game", str(fake_game), "--team", "186", "--photos", str(photos), "--out", str(out), "--kits", "gk"]
    )
    assert code == 1
    assert lines[-1] == f"error: no photo of the kits asked (gk) in {photos}"
    assert (out / "report.txt").read_text(encoding="utf-8").splitlines() == lines


def test_kits_error_of_the_kit_making(fake_game, photos, tmp_path):
    """a team without a crest in the game: the drawn method needs one"""
    out = tmp_path / "out"
    code, lines = run(["--game", str(fake_game), "--team", "7", "--photos", str(photos), "--out", str(out)])
    assert code == 1
    assert lines[-1] == "error: the game has no crest for team 7"


def test_kits_photos_folder_missing(fake_game, tmp_path):
    code, lines = run(
        ["--game", str(fake_game), "--team", "186", "--photos", str(tmp_path / "nope"), "--out", str(tmp_path / "o")]
    )
    assert code == 1
    assert lines[-1].startswith("error: ") and "nope" in lines[-1]


def test_main_prints_by_default(fake_game, tmp_path, capsys):
    code = kits_cli.main(["--game", str(fake_game), "--team", "186", "--photos", str(tmp_path), "--out", str(tmp_path)])
    assert code == 1
    assert "error: no photo" in capsys.readouterr().out


def test_game_files_are_only_read(fake_game):
    """the command opens the game like the window does"""
    assert isinstance(kits_cli.open_game(str(fake_game)), GameFiles)


def test_cli_runs_the_kits_command_without_a_window(monkeypatch):
    seen = []
    monkeypatch.setattr(kits_cli, "main", lambda argv: seen.append(argv) or 3)
    monkeypatch.setattr(cli, "QApplication", None)  # no window, no Qt application
    assert cli.main(["kits", "--team", "1"]) == 3
    assert seen == [["--team", "1"]]


def kitserver_team(game, config):
    """team 186 in the kitserver map, its home kit with the config.txt given"""
    kits_dir = game / "SiderAddons" / "content" / "kits"
    (kits_dir / "Test" / "p1").mkdir(parents=True)
    (kits_dir / "map.txt").write_text('186, "Test"\n', encoding="utf-8")
    (kits_dir / "Test" / "p1" / "config.txt").write_text(config, encoding="utf-8")
    (kits_dir / "Test" / "p1" / "u186p1.ftex").write_bytes(b"x")


def test_team_models_from_the_config_of_its_kits(fake_game):
    kitserver_team(fake_game, "Collar=40\nShortsModel=14\nTightKit=1\n")
    found = kits_cli.team_models(GameFiles(fake_game), 186)
    assert found == {"p1": models.KitModels(40, 14, True)}
    assert kits_cli.team_models(GameFiles(fake_game), 7) == {}


def test_kits_by_mapping_on_the_kits_own_models(fake_game, photos, tmp_path, monkeypatch, make_cpk):
    game_with_models(fake_game, make_cpk)
    kitserver_team(fake_game, "Collar=40\n")
    asked, pictures = [], []

    def make_team(game, team_id, folder, makers, method, kit_models, progress):
        asked.append((method, kit_models))
        png = folder / "home.png"
        Image.new("RGB", (64, 64), RED).save(png)
        return MadeTeam(folder, {"p1": png, "g1": png}, None, method=method, models={"p1": kit_models["p1"]})

    def picture(img, view, height, kit_models=None, long_sleeves=False, plain=False):
        assert plain  # no stadium: a preview is to look at the kit
        pictures.append((kit_models, long_sleeves))
        return img.resize((height, height))

    monkeypatch.setattr(kits_cli.photo_team, "make_team", make_team)
    monkeypatch.setattr(kits_cli.render, "picture", picture)
    photos_gk = tmp_path / "gk"
    photos_gk.mkdir()
    shirt_photo(size=200).save(photos_gk / "home_1.png")
    shirt_photo(size=200).save(photos_gk / "gk_1.png")
    out = tmp_path / "out"
    code, lines = run(
        ["--game", str(fake_game), "--team", "186", "--photos", str(photos_gk), "--out", str(out), "--preview"],
        method="mapping",
    )
    assert code == 0 and "method: mapping" in lines
    assert asked == [("mapping", {"p1": models.KitModels(collar=40)})]
    assert pictures == [(models.KitModels(collar=40), False), (None, True)]  # the goalkeeper with long sleeves


@pytest.mark.parametrize("method", ["fm27-3d", "fm24-3d"])
def test_parse_args_takes_the_fm_3d_methods(method):
    a = kits_cli.parse_args(["--game", "G", "--team", "1", "--photos", "P", "--out", "O", "--method", method])
    assert a.method == method


def test_kits_from_fm_3d_kits(fake_game, tmp_path):
    """FM 3D kits named like the photos (home.png...): converted, no crest needed (team 7 has none)"""
    src = tmp_path / "fm"
    src.mkdir()
    Image.new("RGB", (1024, 1024), RED).save(src / "home.png")
    out = tmp_path / "out"
    code, lines = run(
        ["--game", str(fake_game), "--team", "7", "--photos", str(src), "--out", str(out), "--preview"], "fm24-3d"
    )
    assert code == 0, lines
    assert "method: fm24-3d" in lines and f"p1 home: {out / 'home.png'}" in lines
    with Image.open(out / "home.png") as t:
        assert t.size == (2048, 2048)
    assert (out / "preview_home.png").is_file()


def test_kits_team_folder_ready_to_install(fake_game, tmp_path):
    """--team-folder: <out>\\team = the team's kitserver folder with the kits made put in (kitfolder.py)"""
    kits_dir = fake_game / "SiderAddons" / "content" / "kits"
    (kits_dir / "Test" / "p1").mkdir(parents=True)
    (kits_dir / "map.txt").write_text('186, "Test"\n', encoding="utf-8")
    (kits_dir / "Test" / "p1" / "config.txt").write_text("KitFile=u186p1\nShirtColor1=#000000\n", encoding="utf-8")
    (kits_dir / "Test" / "p1" / "u186p1.ftex").write_bytes(build_ftex(4, 4, 4, [dxt5_block(0)]))
    (kits_dir / "Test" / "order.ini").write_text("p1\n", encoding="utf-8")
    src = tmp_path / "fm"
    src.mkdir()
    Image.new("RGB", (1024, 1024), RED).save(src / "home.png")
    Image.new("RGB", (1024, 1024), BLUE).save(src / "away.png")
    out = tmp_path / "out"
    argv = ["--game", str(fake_game), "--team", "186", "--photos", str(src), "--out", str(out), "--team-folder"]
    code, lines = run(argv, "fm27-3d")
    assert code == 0, lines
    team = out / "team"
    assert "ShirtColor1=#c81e28" in (team / "p1" / "config.txt").read_text(encoding="utf-8")
    assert (team / "p2" / "u186p2.ftex").is_file() and (team / "order.ini").read_text(encoding="utf-8") == "p1\np2\n"
    assert f"team folder: {team}" in lines and "note: p2: a new kit (made from p1)" in lines
    assert (kits_dir / "Test" / "order.ini").read_text(encoding="utf-8") == "p1\n"  # the game only read


def test_kits_team_folder_of_a_team_with_the_games_own_kits(fake_game, tmp_path):
    src = tmp_path / "fm"
    src.mkdir()
    Image.new("RGB", (1024, 1024), RED).save(src / "home.png")
    argv = [
        "--game",
        str(fake_game),
        "--team",
        "7",
        "--photos",
        str(src),
        "--out",
        str(tmp_path / "o"),
        "--team-folder",
    ]
    code, lines = run(argv, "fm24-3d")
    assert code == 1 and lines[-1] == "error: the team's kits are the game's own: no kitserver folder to copy"
