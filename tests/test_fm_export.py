"""The kits of the game as pictures for Football Manager: 2D (FC'12 template) and 3D (FM27), a folder for each team."""

import threading

import pytest
from PIL import Image

from conftest import build_ftex, dxt5_block
from flkm import fm_export, fm_packs
from flkm.catalog import Team
from flkm.fantasy import cloth
from flkm.photokit import PhotoKitError
from flkm.posters import shirt
from test_export import BARI, INTER, MILAN, kits_game


@pytest.fixture
def cat(game, monkeypatch):
    """Milan with its home kit (and a fourth one), Inter with a home and a goalkeeper's, Bari with none"""
    cat = kits_game(game)
    kits = game / "SiderAddons" / "content" / "kits"
    texture = build_ftex(4, 4, 4, [dxt5_block(0)])
    for file in kits.rglob("*.ftex"):
        file.write_bytes(texture)
    for slot in ("p1", "g1"):  # named with four digits
        config = kits / "FLKitsManager" / "2 Inter" / slot / "config.txt"
        config.write_text(f"KitFile=u0002{slot}\n", encoding="utf-8")
    fourth = kits / "Serie A" / "Milan" / "p4"
    fourth.mkdir()
    (fourth / "u1p4.ftex").write_bytes(texture)
    (fourth.parent / "order.ini").write_text("p1\np4\n", encoding="utf-8")
    monkeypatch.setattr(cloth, "ready", lambda files: None)
    monkeypatch.setattr(shirt, "measured", lambda files, collars, run: {c: c for c in collars})
    monkeypatch.setattr(shirt, "fm_image", lambda texture, collar: Image.new("RGBA", (420, 420)))
    return cat


@pytest.fixture
def out(tmp_path):
    return tmp_path / "fm"


def files(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def test_each_kit_becomes_a_2d_and_a_3d_picture(cat, out):
    said = []
    done = fm_export.export(cat, [MILAN, INTER, BARI], out, tell=lambda *n: said.append(n))
    assert files(out) == [
        "2D/Italy/Serie A/Inter/Inter_gk_home.png",
        "2D/Italy/Serie A/Inter/Inter_home.png",
        "2D/Italy/Serie A/Milan/Milan_home.png",
        "2D/Italy/Serie A/Milan/Milan_kit4.png",
        "3D/Italy/Serie A/Inter/Inter_gk_home_3d.png",
        "3D/Italy/Serie A/Inter/Inter_home_3d.png",
        "3D/Italy/Serie A/Milan/Milan_home_3d.png",
        "3D/Italy/Serie A/Milan/Milan_kit4_3d.png",
    ]
    assert (done.teams, done.images, done.skipped, done.notes) == (2, 8, ["Bari"], [])
    assert said == [(1, 3), (2, 3), (3, 3)]
    with Image.open(out / "3D/Italy/Serie A/Milan/Milan_home_3d.png") as im:
        assert im.size == (2048, 2048)


def test_with_the_fm_ids_the_folder_is_ready_for_fm(cat, out):
    """the 3D pack reads back as one (fm_packs); a kit FM has not got is not in the config"""
    fm_export.export(cat, [MILAN, INTER], out, ids={1: "1099"})
    pack = fm_packs.read(out / "3D")
    assert {i: list(kits) for i, kits in pack.items()} == {"1099": ["p1"]}
    config = (out / "2D/Italy/Serie A/Milan/config.xml").read_text(encoding="utf-8")
    assert 'from="1099_home" to="graphics/pictures/team/1099/kits/home"' in config and "kit4" not in config
    assert not (out / "2D/Italy/Serie A/Inter/config.xml").exists()


def test_only_one_format(cat, out):
    fm_export.export(cat, [INTER], out, ["3d"])
    assert [p.name for p in out.iterdir()] == ["3D"]


def test_teams_of_the_same_name_do_not_share_a_folder(cat, out, monkeypatch):
    twin = Team(9, "Inter", "INT", "Serie A", "Italy", "UEFA")
    kits = cat.kits(2)
    monkeypatch.setattr(cat, "kits", lambda team: kits)
    fm_export.export(cat, [INTER, twin], out, ["3d"])
    assert sorted(p.name for p in (out / "3D/Italy/Serie A").iterdir()) == ["Inter", "Inter 9"]


def test_a_kit_that_cannot_be_read_does_not_stop_the_others(cat, out):
    cat.kits(1)[0].file.write_bytes(b"no texture")
    done = fm_export.export(cat, [MILAN], out, ["3d"], {1: "1099"})
    assert done.images == 1 and [n.split(":")[0] for n in done.notes] == ["1 Milan, home"]


def test_a_team_with_an_id_and_no_kit_made_has_no_config(cat, out):
    cat.kits(2)[0].file.write_bytes(b"no")
    cat.kits(2)[1].file.write_bytes(b"no")
    assert fm_export.export(cat, [INTER], out, ["3d"], {2: "44"}).teams == 0
    assert not files(out)


def test_stopped_no_other_team_is_begun(cat, out):
    stop = threading.Event()
    stop.set()
    assert fm_export.export(cat, [MILAN], out, stop=stop).images == 0 and not files(out)


def test_never_into_the_game(cat, game):
    with pytest.raises(PhotoKitError, match="outside the game"):
        fm_export.export(cat, [MILAN], game / "fm")


def test_the_names_of_the_kits():
    assert [fm_export.kit_name(s) for s in ("p1", "p4", "g2", "g4")] == ["home", "kit4", "gk_away", "gk4"]
