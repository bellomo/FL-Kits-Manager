import json
import struct

import numpy as np
import pytest
from fake_real import NAVY, RED, WHITE, kit, plain, striped, team
from PIL import Image

from flkm.fantasy import fontstore, kitfiles
from flkm.fantasy.plan import KITS
from flkm.game import ftex, kits

SMALL = (256, 256)


def small(im):
    return im.resize(SMALL, Image.NEAREST)


@pytest.fixture
def made(tmp_path):
    """painted kits (small ones): p1, p3 and g1"""
    d = tmp_path / "made"
    d.mkdir()
    info = {}
    for i, (s, im) in enumerate({"p1": plain(RED), "p3": striped(RED, WHITE, 64), "g1": plain(WHITE)}.items()):
        small(im).save(d / f"{s}.png")
        info[s] = {"collar": 20 + i}
    (d / "kit.json").write_text(json.dumps(info))
    return d


@pytest.fixture
def store(tmp_path):
    folder = tmp_path / "fonts"
    folder.mkdir()
    for key in ("a", "t"):
        Image.new("L", (2048, 256), 255).save(folder / f"{key}_num.png")
        Image.new("L", (2048, 512), 255).save(folder / f"{key}_name.png")
    return folder, {"a": {"name_size": 8}, "t": {"name_size": 11}}


def colours(file):
    a = np.asarray(ftex.to_image(ftex.parse(file.read_bytes())).convert("RGBA"))
    return a[a[..., 3] > 200][:, :3]


# ---------------------------------------------------------------- the texture


def test_the_texture_keeps_thin_two_colour_lines():
    a = np.zeros((64, 64, 3), np.uint8)
    a[:] = RED
    a[::3, :] = NAVY
    a[:, 40:] = np.arange(64)[:, None, None] * 4
    data = kitfiles.dxt5(a)
    assert len(data) == 64 * 64
    from flkm.game import ftex_write

    back = np.asarray(ftex.to_image(ftex.parse(ftex_write.build(ftex.DXT5, 64, 64, [data]))).convert("RGB"), int)
    assert np.abs(back - a)[:, :40].max() <= 8 and np.abs(back - a).mean() < 4


def test_the_texture_with_its_smaller_sizes(made):
    data = kitfiles.texture(made / "p1.png", b"FTEX".ljust(0x40, b"\0"))
    t = ftex.parse(data)
    assert (t.width, len(t.mips)) == (256, 9)


# ---------------------------------------------------------------- numbers that read


def rgb(im):
    return np.asarray(im, float)


def test_numbers_in_a_colour_of_the_kit_that_reads():
    a = rgb(plain(RED))
    a[1500:] = WHITE
    fill, edge = kitfiles.choose(a, "back")
    assert edge is None and fill.min() > 230


def test_numbers_with_an_edge_where_no_colour_reads_everywhere():
    a = rgb(striped((255, 255, 255), (0, 0, 0), 30))
    fill, edge = kitfiles.choose(a, "back")
    assert edge is not None and abs(fill.mean() - edge.mean()) > 150


def test_a_font_in_another_colour_shape_and_with_an_edge():
    from fake_real import font

    shape = Image.new("L", (1024, 128))
    shape.paste(255, (100, 20, 300, 100))
    im = ftex.to_image(ftex.parse(kitfiles.recoloured(font(), np.array(RED, float), np.zeros(3), shape)))
    a = np.asarray(im.convert("RGBA"), int)
    assert np.abs(a[60, 200, :3] - RED).max() < 12 and a[60, 98, :3].max() < 60 and a[60, 98, 3] > 60
    plain_ = ftex.to_image(ftex.parse(kitfiles.recoloured(font(), np.array(RED, float), None)))
    assert plain_.size == (512, 64)


@pytest.mark.parametrize("size", [(512, 8192), (4255, 737), (1536, 384), (1024, 128)])
def test_a_font_of_the_store_has_its_own_measures(size):
    """the kit's own font may be upright, or of sides that cannot be written again: nothing of it is kept"""
    old = b"FTEX" + struct.pack("<fHHHH", 2.03, 4, *size, 1)  # and not whole: its picture is not even read
    shape = Image.new("L", (2048, 256))
    shape.paste(255, (100, 20, 300, 200))
    im = ftex.to_image(ftex.parse(kitfiles.recoloured(old.ljust(0x40, b"\0"), np.array(RED, float), None, shape)))
    a = np.asarray(im.convert("RGBA"), int)
    assert im.size == (2048, 256) and a[100, 200, 3] > 250 and a[100, 600, 3] == 0


# ---------------------------------------------------------------- a team's folder


def values(folder, slot):
    text = (folder / slot / "config.txt").read_text(encoding="utf-8")
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def build(made, source, target, todo, *fonts):
    """the whole folder, as job.build_team"""
    for s in kitfiles.lay(made, source, target, 5, todo):
        kitfiles.fill(made, source, target, 5, todo, s, *(fonts or (None, None, None)))


def test_new_kits_in_place_of_all_the_generic_ones(made, store, tmp_path):
    source = team(tmp_path / "source", 5, p1=small(plain(NAVY)), g1=small(plain(NAVY)))
    (source / "kitmaker.txt").write_text("x")
    target = tmp_path / "target"
    build(made, source, target, KITS, ("a", "t"), *store)
    assert sorted(p.name for p in target.iterdir()) == ["g1", "gk_order.ini", "order.ini", "p1", "p3"]
    p1, p3, g1 = (values(target, s) for s in ("p1", "p3", "g1"))
    assert (p1["Collar"], p1["NameSize"], p3["NameSize"]) == ("20", "8", "11")
    assert g1["LongSleevesType"] == "62" and p1["ShortsNumberX"] == "16"
    assert colours(target / "p1" / "u5p1_back.ftex").min() > 200  # white numbers on red
    assert kitfiles.wrong(made, target, ["p1", "p3", "g1"]) == []


def test_the_numbers_a_generic_kit_has_not_got(made, store, tmp_path):
    """no font for the shorts, or named and not there: the new kit has them all, in files of its own"""
    source = team(tmp_path / "source", 5, p1=small(plain(NAVY)), g1=small(plain(NAVY)))
    config = source / "p1" / "config.txt"
    config.write_text(config.read_text().replace("LegNumbersFile=u5p1_leg", "LegNumbersFile="))
    (source / "p1" / "u5p1_leg.ftex").unlink()
    (source / "g1" / "u5g1_name.ftex").unlink()
    target = tmp_path / "target"
    build(made, source, target, KITS, ("a", "t"), *store)
    assert values(target, "p1")["LegNumbersFile"] == "u5p1_leg"
    assert colours(target / "p1" / "u5p1_leg.ftex").min() > 200
    assert ftex.load(target / "g1" / "u5g1_name.ftex").width == 2048
    assert kitfiles.wrong(made, target, ["p1", "p3", "g1"]) == []


def test_a_name_font_of_its_own_where_the_old_kit_named_its_numbers(made, store, tmp_path):
    """one file for both would hold the letters only, and the numbers would be letters"""
    source = team(tmp_path / "source", 5, p1=small(plain(NAVY)), g1=small(plain(NAVY)))
    config = source / "p1" / "config.txt"
    text = config.read_text(encoding="utf-8")
    config.write_text(text.replace("NameFontFile=u5p1_name", "NameFontFile=U5P1_back"), encoding="utf-8")
    target = tmp_path / "target"
    build(made, source, target, KITS, ("a", "t"), *store)
    p1 = values(target, "p1")
    sizes = [ftex.load(target / "p1" / f"{p1[k]}.ftex").height for k in ("BackNumbersFile", "NameFontFile")]
    assert sizes == [256, 512]
    assert kitfiles.wrong(made, target, ["p1"]) == []


def test_nothing_of_the_old_kits_is_left(made, store, tmp_path):
    """notes, pictures and textures no config.txt names: they were of the generic kit, or of a real one before it"""
    source = team(tmp_path / "source", 5, p1=small(plain(NAVY)), g1=small(plain(NAVY)))
    for name in ("modstudio-copy.txt", "back.png", "p1/home_real.png", "p1/old_srm.ftex", "p1/config.txt.bak"):
        (source / name).write_bytes(b"x")
    target = tmp_path / "target"
    build(made, source, target, KITS, ("a", "t"), *store)
    assert sorted(p.name for p in target.iterdir()) == ["g1", "gk_order.ini", "order.ini", "p1", "p3"]
    names = ["config.txt", "u5p1.ftex", "u5p1_back.ftex", "u5p1_leg.ftex", "u5p1_name.ftex"]
    assert sorted(p.name for p in (target / "p1").iterdir()) == names


def test_no_kit_of_the_old_ones_is_left(made, store, tmp_path):
    """a fourth shirt, a second goalkeeper's, a competition's own: real ones, among the invented"""
    old = {s: small(plain(NAVY)) for s in ("p1", "p3", "p4", "g1", "g2")}
    source = team(tmp_path / "source", 5, **old)
    kit(source, 5, "p1-uefa", small(plain(NAVY)))
    (source / "order.ini").write_text("p1\np3\np4\n\n[UEFA]\np1-uefa\n\n[FA]\np3\np4\n")
    text = (source / "p1" / "config.txt").read_text()
    odd = "ShortsNumberSide=1\nName=1\nChestNumbersFile=u5p1_leg\n"
    (source / "p1" / "config.txt").write_text(text + odd)
    target = tmp_path / "target"
    build(made, source, target, KITS, ("a", "t"), *store)
    assert sorted(p.name for p in target.iterdir() if p.is_dir()) == ["g1", "p1", "p3"]
    assert (target / "order.ini").read_text().split() == ["p1", "p3"]
    assert (target / "gk_order.ini").read_text().split() == ["g1"]
    p1 = values(target, "p1")
    assert (p1["ShortsNumberSide"], p1["Name"], p1["ChestNumbersFile"]) == ("0", "0", "")


def test_some_invented_kits_beside_generic_ones(made, store, tmp_path):
    """the kits that stay are not touched, and lend neither numbers nor names"""
    old = {s: small(plain(NAVY)) for s in ("p1", "p2", "p4", "g1")}
    source = team(tmp_path / "source", 5, **old)
    (source / "kitmaker.txt").write_text("x")
    target = tmp_path / "target"
    assert kitfiles.lay(made, source, target, 5, ["p3"], own=True) == ["p3"]
    kitfiles.fill(made, source, target, 5, ["p3"], "p3", ("a", "t"), *store, own=True)
    for s in old:
        for f in (source / s).iterdir():
            assert (target / s / f.name).read_bytes() == f.read_bytes()
    assert values(target, "p3")["NameSize"] == "11" and not (target / "kitmaker.txt").exists()
    assert "p3" in (target / "order.ini").read_text().split()
    assert kitfiles.wrong(made, target, ["p3"]) == []


def test_new_kits_beside_the_real_one(made, tmp_path):
    source = team(tmp_path / "source", 5, p1=small(plain(NAVY)), p3=small(plain()))
    (source / "gk_order.ini").unlink(missing_ok=True)
    target = tmp_path / "target"
    (target / "old").mkdir(parents=True)
    build(made, source, target, ["p3", "g1"])
    for f in (source / "p1").iterdir():
        assert (target / "p1" / f.name).read_bytes() == f.read_bytes()  # the real shirt is not touched
    assert not (target / "old").exists()
    assert (target / "gk_order.ini").read_text().split() == ["g1"]
    assert [k.slot for k in kits.folder_kits(5, target, "")] == ["p1", "p3", "g1"]
    assert values(target, "g1")["ShortsNumberSize"] == "14" and "NameSize" in values(target, "g1")
    assert kitfiles.wrong(made, target, ["p3", "g1"]) == []


def test_a_kit_without_some_fonts(tmp_path):
    d = kit(tmp_path, 5, "p1", small(plain()))
    (d / "u5p1_leg.ftex").unlink()
    text = (d / "config.txt").read_text().replace("NameFontFile=u5p1_name\n", "")
    (d / "config.txt").write_text(text)
    name = (d / "u5p1_name.ftex").read_bytes()
    kitfiles.fonts(d, rgb(plain(WHITE)))
    assert colours(d / "u5p1_back.ftex").max() < 90 and (d / "u5p1_name.ftex").read_bytes() == name


def test_what_is_wrong_in_the_game(made, tmp_path):
    source = team(tmp_path / "source", 5, p1=small(plain(NAVY)))
    target = tmp_path / "target"

    def again():
        build(made, source, target, ["p3", "g1"])

    again()
    small(plain(NAVY)).save(made / "g1.png")  # painted again since
    assert kitfiles.wrong(made, target, ["p3", "g1"]) == ["g1"]
    again()
    config = target / "p3" / "config.txt"
    text = config.read_text(encoding="utf-8")
    config.write_text(text + "LegNumbersFile=u5p3_back\n", encoding="utf-8")  # the back's numbers on the shorts too
    assert kitfiles.wrong(made, target, ["p3"]) == []
    config.write_text(text.replace("NameFontFile=u5p3_name", "NameFontFile=u5p3_back"), encoding="utf-8")
    assert kitfiles.wrong(made, target, ["p3"]) == ["p3"]  # one font over the other
    again()
    (target / "order.ini").write_text("p1\n")
    (target / "g1" / "u5g1_back.ftex").unlink()
    assert kitfiles.wrong(made, target, ["p3", "g1"]) == ["p3", "g1"]
    again()
    (target / "p3" / "config.txt").unlink()
    (target / "gk_order.ini").unlink()
    assert kitfiles.wrong(made, target, ["p3", "g1"]) == ["p3", "g1"]


def test_which_kits_are_painted(made):
    assert kitfiles.slots_of(made) == ["p1", "p3", "g1"]
    assert fontstore.key_of("x") == fontstore.key_of("x")
