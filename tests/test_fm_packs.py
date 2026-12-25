"""Packs of Football Manager 3D kits (fm_packs.py): which image is which club's kit, the teams of the game they are
for, and all of them converted into kitserver folders with their map.txt lines, outside the game."""

import pytest
from PIL import Image

from conftest import build_ftex, dxt5_block
from flkm import fm_packs
from flkm.catalog import Catalog, Team
from flkm.fm_ids import Pair
from flkm.game import kitmap, kits
from flkm.game.files import GameFiles
from flkm.photokit import PhotoKitError

RED = (200, 30, 40)


def picture(path, colour=RED, size=256):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (size, size), colour).save(path)
    return path


def config(folder, *records):
    folder.mkdir(parents=True, exist_ok=True)
    lines = [f'<record from="{f}" to="graphics/pictures/{to}"/>' for f, to in records]
    (folder / "config.xml").write_text("\n".join(lines), encoding="utf-8")


# ------------------------------------------------------------------ the images of a pack


def test_the_kits_the_pack_s_config_names(tmp_path):
    home = picture(tmp_path / "Italy" / "bologna_1.png")
    keeper = picture(tmp_path / "Italy" / "GK" / "bologna_gk.png")
    config(
        tmp_path / "Italy",
        ("bologna_1", "team/1101/kit_textures/home"),
        ("GK/bologna_gk", "team/1101/kit_textures/gk_home"),
        ("lost", "team/1101/kit_textures/away"),  # no such image
        ("bologna_1", "team/1101/kits/third"),  # a 2D kit
        ("bologna_1", "sleeves/3d/11/default"),
    )
    assert fm_packs.read(tmp_path) == {"1101": {"p1": home, "g1": keeper}}


def test_the_image_beside_the_config_first_then_below_then_elsewhere(tmp_path):
    for place in ("a", "b", "b/sub", "c"):
        picture(tmp_path / place / "home.png")
    elsewhere = picture(tmp_path / "images" / "away.png")
    config(tmp_path / "b", ("home", "team/1/kit_textures/home"), ("away", "team/1/kit_textures/Away"))
    (tmp_path / "c" / "home.png").rename(tmp_path / "c" / "x.png")
    below = picture(tmp_path / "c" / "sub" / "home.png")
    config(tmp_path / "c", ("home", "team/2/kit_textures/home"))
    assert fm_packs.read(tmp_path) == {
        "1": {"p1": tmp_path / "b" / "home.png", "p2": elsewhere},
        "2": {"p1": below},
    }


def test_images_named_after_the_club_need_no_config(tmp_path):
    home, keeper = picture(tmp_path / "1101_home_3d.png"), picture(tmp_path / "1101_gk_away_3d.png")
    picture(tmp_path / "1101_home.png")  # a 2D kit
    picture(tmp_path / "1101_bench_3d.png")
    assert fm_packs.read(tmp_path) == {"1101": {"p1": home, "g2": keeper}}


def test_no_folder_or_no_3d_kit(tmp_path):
    with pytest.raises(PhotoKitError, match="no folder"):
        fm_packs.read(tmp_path / "none")
    with pytest.raises(PhotoKitError, match="no 3D kit"):
        fm_packs.read(tmp_path)


# ------------------------------------------------------------------ the teams they are for


def ids(*rows):
    return [Pair(t, f"T{t}", "Italy", fm, f"C{fm}", status, "") for t, fm, status in rows]


def test_teams_of_a_pack_only_the_sure_pairs_unless_asked(tmp_path):
    pack = {"10": {"p1": tmp_path / "a.png"}, "20": {"p2": tmp_path / "b.png"}, "30": {"p1": tmp_path / "c.png"}}
    table = ids((1, "10", "sure"), (2, "20", "check"), (3, "99", "sure"))
    assert fm_packs.teams(pack, table) == ({1: pack["10"]}, ["20", "30"])
    assert fm_packs.teams(pack, table, check=True) == ({1: pack["10"], 2: pack["20"]}, ["30"])


def test_the_list_of_a_pack_is_written_and_read_again(tmp_path):
    found = {1: {"p1": tmp_path / "a.png", "g1": tmp_path / "b.png"}, 2: {"p1": tmp_path / "c.png"}}
    fm_packs.write_list(tmp_path / "pack.tsv", found, ids((1, "10", "sure"), (2, "20", "sure")))
    assert (tmp_path / "pack.tsv").read_text(encoding="utf-8").splitlines()[0] == "fl_id\tslot\timage\tfl_name\tfm_id"
    assert fm_packs.read_list(tmp_path / "pack.tsv") == found


def test_a_list_by_hand_needs_only_team_slot_and_image(tmp_path):
    (tmp_path / "l.tsv").write_text("fl_id\tslot\timage\n7\tp1\tkits\\a.png\n", encoding="utf-8")
    assert fm_packs.read_list(tmp_path / "l.tsv") == {7: {"p1": tmp_path / "kits" / "a.png"}}
    (tmp_path / "l.tsv").write_text("fl_id\tslot\timage\n7\thome\ta.png\n", encoding="utf-8")
    with pytest.raises(PhotoKitError, match="l.tsv: home is not a kit"):
        fm_packs.read_list(tmp_path / "l.tsv")


# ------------------------------------------------------------------ converted


def slot_folder(team_dir, slot, tid):
    folder = team_dir / slot
    folder.mkdir(parents=True)
    (folder / "config.txt").write_text(f"KitFile=u{tid}{slot}\n", encoding="utf-8")
    (folder / f"u{tid}{slot}.ftex").write_bytes(build_ftex(4, 4, 4, [dxt5_block(0)]))


@pytest.fixture
def cat(game):
    """teams 1, 2 and 4 with kitserver folders (1 and 2 of the same name), team 3 with the game's own kits"""
    kits = game / "SiderAddons" / "content" / "kits"
    for tid in (1, 2, 4):
        slot_folder(kits / "fan" / str(tid), "p1", tid)
        (kits / "fan" / str(tid) / "order.ini").write_text("p1\n", encoding="utf-8")
    (kits / "map.txt").write_text("".join(f'{t}, "fan\\{t}"\n' for t in (1, 2, 4)), encoding="utf-8")
    teams = [Team(t, n, "", "Lega: 1", "Italy", None) for t, n in ((1, "Same"), (2, "Same "), (3, "Own"))]
    teams.append(Team(4, "Lone", "", None, None, None))
    return Catalog(GameFiles(game), kitmap.load(kits / "map.txt"), teams)


def test_every_team_gets_a_folder_and_a_line(cat, tmp_path):
    image = picture(tmp_path / "in" / "a.png")
    out = tmp_path / "FM3D"
    found = {1: {"p1": image, "p2": image}, 2: {"p1": image}, 3: {"p1": image}, 4: {"p1": image}, 9: {"p1": image}}
    said = []
    made = fm_packs.build(cat, found, out, "fm27-3d", said.append)
    assert made == {1: ["p1", "p2"], 2: ["p1"], 4: ["p1"]}
    first = out / "Italy" / "Lega_ 1" / "Same"
    assert (first / "p2" / "u1p2.ftex").is_file() and (first / "order.ini").read_text(encoding="utf-8") == "p1\np2\n"
    assert "ShirtColor1=#c81e28" in (first / "p1" / "config.txt").read_text(encoding="utf-8")
    m = kitmap.parse((out / "map.txt").read_text(encoding="utf-8"))
    assert {t: e.folder for t, e in m.entries.items()} == {
        1: "FM3D\\Italy\\Lega_ 1\\Same",
        2: "FM3D\\Italy\\Lega_ 1\\Same 2",
        4: "FM3D\\No country\\No league\\Lone",
    }
    assert "3 Own: no kits in the game: a model is needed" in said and "9: not a team of this game" in said
    assert any(s.startswith("1 Same: p2: a new kit") for s in said)
    assert (out / "notes.txt").read_text(encoding="utf-8").splitlines() == said


def test_a_team_without_any_kit_is_made_like_the_model(cat, game, tmp_path):
    image, out, said = picture(tmp_path / "a.png"), tmp_path / "FM3D", []
    assert fm_packs.build(cat, {3: {"p1": image}}, out, "fm27-3d", said.append, model=2) == {3: ["p1"]}
    assert (out / "Italy" / "Lega_ 1" / "Own" / "p1" / "u3p1.ftex").is_file()
    assert (out / "Italy" / "Lega_ 1" / "Own" / "order.ini").read_text(encoding="utf-8") == "p1\n"
    with pytest.raises(PhotoKitError, match="team 3 has no kit folder"):
        fm_packs.build(cat, {3: {"p1": image}}, out, "fm27-3d", print, model=3)


def test_a_team_with_the_game_s_own_kits_is_left_also_with_a_model(cat, tmp_path, monkeypatch):
    own = [kits.Kit(3, "p1", "Data\\dt34.cpk")]
    monkeypatch.setattr(kits, "team_kits", lambda t, m, f, real=kits.team_kits: own if t == 3 else real(t, m, f))
    said = []
    found = {3: {"p1": picture(tmp_path / "a.png")}}
    assert fm_packs.build(cat, found, tmp_path / "O", "fm27-3d", said.append, model=2) == {}
    assert said == ["3 Own: the game's own kits, left as they are"]


def test_built_again_the_other_teams_stay(cat, tmp_path):
    image, out = picture(tmp_path / "a.png"), tmp_path / "FM3D"
    fm_packs.build(cat, {1: {"p1": image}, 4: {"p1": image}}, out, "fm27-3d", print)
    fm_packs.build(cat, {2: {"p1": image}, 4: {"p1": image}}, out, "fm24-3d", print)
    m = kitmap.parse((out / "map.txt").read_text(encoding="utf-8"))
    assert sorted(m.entries) == [1, 2, 4] and m.duplicates == []
    assert m.entries[2].folder.endswith("\\Same 2")  # the folder of team 1 is not taken over


def test_an_image_that_does_not_open_leaves_the_kit_and_the_others_go_on(cat, tmp_path):
    good, bad = picture(tmp_path / "a.png"), tmp_path / "b.png"
    bad.write_bytes(b"not a picture")
    said = []
    made = fm_packs.build(cat, {1: {"p1": bad, "p2": good}, 2: {"p1": bad}}, tmp_path / "O", "fm27-3d", said.append)
    assert made == {1: ["p2"]}
    assert any(s.startswith("1 Same: p1: ") for s in said) and any(s.startswith("2 Same: p1: ") for s in said)
    assert not (tmp_path / "O" / "Italy" / "Lega_ 1" / "Same 2").exists()


def test_a_team_built_before_keeps_its_line_when_its_new_images_do_not_open(cat, tmp_path):
    out, bad = tmp_path / "O", tmp_path / "b.png"
    bad.write_bytes(b"not a picture")
    fm_packs.build(cat, {1: {"p1": picture(tmp_path / "a.png")}}, out, "fm27-3d", print)
    assert fm_packs.build(cat, {1: {"p1": bad}}, out, "fm27-3d", print) == {}
    assert list(kitmap.parse((out / "map.txt").read_text(encoding="utf-8")).entries) == [1]


def test_a_team_that_fails_is_left_out_of_the_map(cat, tmp_path, monkeypatch):
    def fail(target, *_):
        target.mkdir(parents=True)
        raise ValueError("cut short")

    monkeypatch.setattr(fm_packs.kitfolder, "team_folder", fail)
    said = []
    out = tmp_path / "O"
    assert fm_packs.build(cat, {4: {"p1": picture(tmp_path / "a.png")}}, out, "fm27-3d", said.append) == {}
    assert said == ["4 Lone: not made: ValueError('cut short')"]
    assert not (out / "No country" / "No league" / "Lone").exists()
    assert kitmap.parse((out / "map.txt").read_text(encoding="utf-8")).entries == {}


def test_several_processes_make_the_same(cat, tmp_path):
    image = picture(tmp_path / "a.png")
    made = fm_packs.build(cat, {1: {"p1": image}, 4: {"p1": image}}, tmp_path / "O", "fm27-3d", print, processes=2)
    assert made == {1: ["p1"], 4: ["p1"]}


def test_never_into_the_game(cat, game, tmp_path):
    with pytest.raises(PhotoKitError, match="outside the game"):
        fm_packs.build(cat, {}, game / "SiderAddons" / "content" / "kits" / "FM3D", "fm27-3d", print)


def test_how_far_it_is(cat, tmp_path):
    steps = []
    image = picture(tmp_path / "a.png")
    fm_packs.build(cat, {1: {"p1": image}}, tmp_path / "O", "fm27-3d", print, progress=lambda *a: steps.append(a))
    assert steps == [(1, 1, "1 Same")]
