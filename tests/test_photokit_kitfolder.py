"""A new texture as a whole kitserver kit (kitfolder.py), for every method: the kit's folder with the texture, its
fonts recoloured where they would not read, the kit's colours in config.txt, and a slot the team has not got made
from the nearest one."""

import numpy as np
import pytest
from PIL import Image

from conftest import build_ftex, dxt5_block
from flkm.game import ftex, ftex_write, kits
from flkm.photokit import kitfolder

WHITE, NAVY, RED = (245, 245, 245), (20, 30, 90), (200, 30, 40)


def font(colour=(240, 240, 240)) -> bytes:
    strip = Image.new("RGBA", (64, 16), (*colour, 0))
    strip.paste((*colour, 255), (8, 2, 24, 14))
    return ftex_write.encode_strip(strip)


def slot_folder(team, slot, tid=186, config=None):
    folder = team / slot
    folder.mkdir(parents=True)
    text = config or (
        f"KitFile=u{tid}{slot}\nBackNumbersFile=u{tid}{slot}_back\nNameFontFile=u{tid}{slot}_name\n"
        "ShirtColor1=#000000\nShortsColor = #000000 ; the shorts\nCollar=2\n"
    )
    (folder / "config.txt").write_text(text, encoding="utf-8")
    (folder / f"u{tid}{slot}.ftex").write_bytes(build_ftex(4, 4, 4, [dxt5_block(0)]))
    (folder / f"u{tid}{slot}_back.ftex").write_bytes(font())
    (folder / f"u{tid}{slot}_name.ftex").write_bytes(font())
    return folder


@pytest.fixture
def team(tmp_path):
    """a kitserver team folder: p1, p2 and g1, order.ini with a competition's list after the team's"""
    t = tmp_path / "Test FC"
    for slot in ("p1", "p2", "g1"):
        slot_folder(t, slot)
    (t / "order.ini").write_text("\ufeffp1\np2\n\n[UEFA]\np1\n", encoding="utf-8")
    (t / "gk_order.ini").write_text("g1\n", encoding="utf-8")
    return t


def kits_of(folder):
    return {k.slot: k for k in kits.folder_kits(186, folder, "")}


def png(tmp_path, colour, name="tex.png", size=256):
    path = tmp_path / name
    Image.new("RGB", (size, size), colour).save(path)
    return path


def cfg(files):
    return files["config.txt"].decode("utf-8")


def test_fonts_whose_names_do_not_say_what_they_are_stay_apart(tmp_path):
    """ "EFL BLACK" for the numbers and "EFL WHITE" for the names: two files, not one over the other"""
    t = tmp_path / "T"
    folder = slot_folder(
        t, "p2", config="KitFile=away\nBackNumbersFile=EFL BLACK\nNameFontFile=EFL WHITE\nLegNumbersFile=EFL BLACK\n"
    )
    for old, new in (("u186p2", "away"), ("u186p2_back", "EFL BLACK"), ("u186p2_name", "EFL WHITE")):
        (folder / f"{old}.ftex").rename(folder / f"{new}.ftex")
    (folder / "EFL WHITE.ftex").write_bytes(font(RED))
    made = kitfolder.kit_files(png(tmp_path, NAVY), "p3", 186, kits_of(t))
    named = [line.split("=")[1] for line in cfg(made.files).splitlines() if "File=" in line]
    assert len({named[0], named[1], named[2]}) == 3 and all(f"{n}.ftex" in made.files for n in named)


def test_the_kit_of_the_slot_with_its_texture_fonts_and_colours(team, tmp_path):
    made = kitfolder.kit_files(png(tmp_path, WHITE), "p1", 186, kits_of(team))
    assert (made.texture, made.new) == ("u186p1.ftex", False)
    assert sorted(made.files) == ["config.txt", "u186p1.ftex", "u186p1_back.ftex", "u186p1_name.ftex"]
    tex = ftex.parse(made.files["u186p1.ftex"])
    assert tex.width == 256 and made.files["u186p1.ftex"][:4] == (team / "p1" / "u186p1.ftex").read_bytes()[:4]
    glyph = ftex.to_image(ftex.parse(made.files["u186p1_back.ftex"])).getpixel((16, 8))
    assert max(glyph[:3]) < 60  # dark numbers on the white kit
    text = cfg(made.files)
    assert "ShirtColor1=#f5f5f5" in text and "ShortsColor = #f5f5f5 ; the shorts" in text and "Collar=2" in text
    for key in ("ShirtColor2", "UndershirtColor", "SocksColor", "UniColor_Color1", "UniColor_Color2"):
        assert f"{key}=#f5f5f5" in text  # added when the config had not got them
    assert made.notes == []


def test_fonts_that_read_are_kept(team, tmp_path):
    made = kitfolder.kit_files(png(tmp_path, NAVY), "p1", 186, kits_of(team))
    assert made.files["u186p1_back.ftex"] == (team / "p1" / "u186p1_back.ftex").read_bytes()
    assert "ShirtColor1=#141e5a" in cfg(made.files)


def test_a_font_that_cannot_be_written_keeps_its_colour(team, tmp_path, monkeypatch):
    def refuse(data, colour):
        raise ftex.FtexError("1536x384: not a power of two")

    monkeypatch.setattr(kitfolder.numbers, "recolour", refuse)
    made = kitfolder.kit_files(png(tmp_path, WHITE), "p1", 186, kits_of(team))
    assert made.files["u186p1_back.ftex"] == (team / "p1" / "u186p1_back.ftex").read_bytes()
    assert made.notes == [
        "p1: u186p1_back.ftex keeps its colour (1536x384: not a power of two)",
        "p1: u186p1_name.ftex keeps its colour (1536x384: not a power of two)",
    ]


def test_a_new_slot_from_the_nearest_one(team, tmp_path):
    """p3 from p2: its files named for p3, the references of config.txt with them"""
    made = kitfolder.kit_files(png(tmp_path, RED), "p3", 186, kits_of(team))
    assert (made.texture, made.new) == ("u186p3.ftex", True)
    assert sorted(made.files) == ["config.txt", "u186p3.ftex", "u186p3_back.ftex", "u186p3_name.ftex"]
    text = cfg(made.files)
    assert "KitFile=u186p3\n" in text and "BackNumbersFile=u186p3_back" in text and "NameFontFile=u186p3_name" in text
    assert "ShirtColor1=#c81e28" in text


@pytest.mark.parametrize(("slot", "have", "source"), [("g2", ("p1", "g1"), "g1"), ("g3", ("p1",), "p1")])
def test_a_goalkeeper_slot_from_the_nearest(tmp_path, slot, have, source):
    t = tmp_path / "T"
    for s in have:
        slot_folder(t, s)
    made = kitfolder.kit_files(png(tmp_path, WHITE), slot, 186, kits_of(t))
    assert made.new and f"KitFile=u186{slot}" in cfg(made.files)


def test_a_new_slot_whose_kit_file_is_not_named(tmp_path):
    """a config.txt without KitFile: the texture is u<id><slot>.ftex; a font it names but has not got stays named"""
    t = tmp_path / "T"
    slot_folder(t, "p1", config="BackNumbersFile=shared_back\nLegNumbersFile=\n")
    made = kitfolder.kit_files(png(tmp_path, WHITE), "p2", 186, kits_of(t))
    assert sorted(made.files) == ["config.txt", "u186p2.ftex"]
    assert "BackNumbersFile=shared_back" in cfg(made.files) and "LegNumbersFile=\n" in cfg(made.files)


def test_no_kit_folder_to_make_from(tmp_path):
    """the game's own kits (no config.txt, or no kitserver file): None, the texture alone"""
    game_kit = kits.Kit(186, "p1", "game", file=None)
    assert kitfolder.kit_files(png(tmp_path, WHITE), "p1", 186, {"p1": game_kit}) is None
    assert kitfolder.kit_files(png(tmp_path, WHITE), "p2", 186, {"p1": game_kit}) is None
    loose = tmp_path / "u186p1.ftex"
    loose.write_bytes(build_ftex(4, 4, 4, [dxt5_block(0)]))
    assert kitfolder.kit_files(png(tmp_path, WHITE), "p1", 186, {"p1": kits.Kit(186, "p1", "k", file=loose)}) is None
    assert kitfolder.kit_files(png(tmp_path, WHITE), "p5", 186, {}) is None


def test_a_slot_with_no_nearest_takes_one_of_its_kind(team, tmp_path):
    made = kitfolder.kit_files(png(tmp_path, WHITE), "p5", 186, kits_of(team))
    assert made.new and made.texture == "u186p5.ftex"


def test_colours_from_the_texture_zones():
    tex = np.zeros((2048, 2048, 3), float)
    tex[:] = RED
    c = kitfolder.colours(tex)
    assert c == {k: "#c81e28" for k in kitfolder.COLOUR_KEYS}
    small = np.zeros((256, 256, 3), float)
    small[:] = NAVY
    assert kitfolder.colours(small)["SocksColor"] == "#141e5a"  # any size: read at the game's


@pytest.mark.parametrize(
    ("text", "slot", "after"),
    [
        ("p1\np2\n\n[UEFA]\np1\n", "p3", "p1\np2\np3\n\n[UEFA]\np1\n"),
        ("p1\np2\n", "p2", "p1\np2\n"),
        ("", "g2", "g2\n"),
        ("[UEFA]\np1\n", "p2", "p2\n[UEFA]\np1\n"),
    ],
)
def test_with_slot_goes_into_the_teams_own_list(text, slot, after):
    assert kitfolder.with_slot(text, slot) == after


def test_team_folder_copies_the_team_and_puts_the_kits(team, tmp_path):
    target = tmp_path / "out" / "team"
    target.mkdir(parents=True)
    (target / "old.txt").write_text("from before", encoding="utf-8")
    textures = {"p1": png(tmp_path, WHITE, "home.png"), "p3": png(tmp_path, RED, "third.png")}
    notes = kitfolder.team_folder(target, 186, kits_of(team), textures)
    assert not (target / "old.txt").exists()
    assert (target / "p2" / "u186p2.ftex").read_bytes() == (team / "p2" / "u186p2.ftex").read_bytes()
    assert ftex.parse((target / "p1" / "u186p1.ftex").read_bytes()).width == 256
    assert (target / "p3" / "u186p3.ftex").is_file()
    assert (target / "order.ini").read_text(encoding="utf-8-sig") == "p1\np2\np3\n\n[UEFA]\np1\n"
    assert (target / "gk_order.ini").read_text(encoding="utf-8") == "g1\n"
    assert notes == ["p3: a new kit (made from p2)"]
    assert (team / "order.ini").read_text(encoding="utf-8-sig") == "p1\np2\n\n[UEFA]\np1\n"  # the source untouched


def test_team_folder_a_new_goalkeeper_kit_without_a_list(tmp_path):
    t = tmp_path / "T"
    slot_folder(t, "p1")
    slot_folder(t, "g1")
    target = tmp_path / "team"
    kitfolder.team_folder(target, 186, kits_of(t), {"g2": png(tmp_path, RED)})
    assert (target / "g2" / "config.txt").is_file() and not (target / "gk_order.ini").exists()


def test_team_folder_of_a_team_without_kits_from_another_team_s_kit(team, tmp_path):
    target = tmp_path / "team"
    textures = {"p1": png(tmp_path, WHITE, "home.png"), "g1": png(tmp_path, RED, "keeper.png")}
    kitfolder.team_folder(target, 900, {}, textures, model=team / "p1")
    assert sorted(p.name for p in target.iterdir()) == ["g1", "gk_order.ini", "order.ini", "p1"]  # no other kit of it
    assert (target / "order.ini").read_text(encoding="utf-8") == "p1\n"
    assert (target / "gk_order.ini").read_text(encoding="utf-8") == "g1\n"
    made = {k.slot: k for k in kits.folder_kits(900, target, "")}
    assert made["p1"].file.name == "u900p1.ftex" and made["g1"].texture().width == 256
    assert not [p for p in target.rglob("*") if "186" in p.name]


def test_team_folder_of_a_team_with_the_games_own_kits(tmp_path):
    with pytest.raises(kitfolder.PhotoKitError, match="the team's kits are the game's own: no kitserver folder"):
        kitfolder.team_folder(tmp_path / "team", 186, {"p1": kits.Kit(186, "p1", "game")}, {})


def test_a_kit_out_of_every_list():
    text = "p1\np3 ; the third\n\n[UEFA]\np3\np3-uefa\n"
    assert kitfolder.without_slot(text, "p3") == "p1\n\n[UEFA]\np3-uefa\n"
    assert kitfolder.without_slot("p1\r\np2", "p3") == "p1\r\np2"
