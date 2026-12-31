"""The name and numbers of a kit: what is read from its folder, what is given back changed, and where they are drawn."""

import numpy as np
import pytest
from PIL import Image

from flkm.fantasy import fontstore
from flkm.game import ftex, ftex_write
from flkm.photokit import PhotoKitError, kitfolder, lettering

GREEN, WHITE, RED = (0, 120, 60), (255, 255, 255), (220, 30, 30)
KEY = "f019244"  # a font of the app


def strip(kind, colour=WHITE, size=None, upright=False):
    with Image.open(fontstore.APP / f"{KEY}_{kind}.png") as im:
        shape = im.convert("L").resize(size or im.size)
    if upright:  # the digits one under the other
        tall = Image.new("L", (128, 2048))
        for i, x in enumerate([80, 250, *range(420, 1821, 200)]):
            tall.paste(shape.crop((x - 80, 0, x + 80, 256)).resize((100, 200)), (14, round(204.8 * i)))
        shape = tall
    image = Image.new("RGBA", shape.size, (*colour, 0))
    image.putalpha(shape)
    return ftex_write.encode_strip(image)


NUM, NAME = strip("num"), strip("name")


@pytest.fixture
def folder(tmp_path):
    def make(chest="", leg="u1p1_leg", **more):
        folder = tmp_path / "p1"
        folder.mkdir()
        lines = ["; a kit", "KitFile=u1p1", "BackNumbersFile=u1p1_back", f"LegNumbersFile={leg}"]
        lines += [f"ChestNumbersFile={chest}", "NameFontFile=u1p1_name", *(f"{k}={v}" for k, v in more.items())]
        (folder / "config.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        ftex_write_texture(folder / "u1p1.ftex")
        for n, data in (("back", NUM), ("leg", NUM), ("name", NAME)):
            (folder / f"u1p1_{n}.ftex").write_bytes(data)
        return lettering.load(folder, "u1p1.ftex")

    return make


def ftex_write_texture(path, colour=GREEN):
    path.write_bytes(ftex_write.encode(Image.new("RGBA", (64, 64), (*colour, 255))))


def picture():
    return Image.new("RGB", (512, 512), GREEN)


def config(files, key):
    m = kitfolder._value(files["config.txt"].decode("utf-8"), key)
    return m and m.group(2)


def marks(kit, colour=WHITE, name="ROSSI", number=10):
    """(left, top, right, bottom) of what is drawn in colour on the texture; None: nothing"""
    a = np.asarray(kit.drawn(picture(), name, number), int)
    ys, xs = np.nonzero(np.abs(a - colour).max(2) < 60)
    return (xs.min(), ys.min(), xs.max(), ys.max()) if len(xs) else None


def only(kit, key):
    kit.shown = {k: k == key for k in kit.shown}
    return kit


def test_what_the_kit_has(folder):
    kit = folder(NameY=31, NameSize="big")
    assert kit.values["NameY"] == 31 and kit.values["NameSize"] == 9  # not a number: the usual one
    assert kit.shown == {"name": True, "back": True, "chest": False, "shorts": True}
    assert kit.colour("back") == WHITE and kit.colour("chest") is None and not kit.changed
    assert kit.result() == kit.files | {"config.txt": kit.result()["config.txt"]}


def test_a_name_that_is_off(folder):
    kit = folder(Name=1)
    assert not kit.shown["name"]
    kit.shown["name"] = True
    assert kit.changed and config(kit.result(), "Name") == "0"


def test_values_go_into_config_and_the_rest_of_it_stays(folder):
    kit = folder(NameY=31)
    kit.put("NameY", 34)
    kit.put("BackNumberSize", 20)
    files = kit.result()
    assert config(files, "NameY") == "34" and config(files, "BackNumberSize") == "20"
    assert files["config.txt"].startswith(b"; a kit") and config(files, "ShortsNumberX") is None
    kit.reset()
    assert not kit.changed and kit.values["NameY"] == 31


def test_a_colour_changes_that_writing_only(folder):
    kit = folder()
    kit.recolour("back", RED)
    assert kit.colour("back") == pytest.approx(RED, abs=8) and kit.colour("shorts") == WHITE
    files = kit.result()
    assert files["u1p1_back.ftex"] != NUM and files["u1p1_leg.ftex"] == NUM
    assert kit.own_font("back") == NUM


def test_a_font_two_writings_share_is_not_changed_for_both(folder):
    kit = folder(leg="u1p1_back")
    kit.recolour("shorts", RED)
    files = kit.result()
    assert config(files, "LegNumbersFile") == "u1p1_leg" and config(files, "BackNumbersFile") == "u1p1_back"
    assert files["u1p1_back.ftex"] == NUM and files["u1p1_leg.ftex"] != NUM


def test_a_writing_the_kit_did_not_have(folder):
    kit = folder()
    shape = Image.open(fontstore.APP / f"{KEY}_num.png")
    kit.use_shape("chest", shape)
    kit.shown["chest"] = True
    files = kit.result()
    assert config(files, "ChestNumbersFile") == "u1p1_chest" and kit.colour("chest") == WHITE
    assert ftex.parse(files["u1p1_chest.ftex"]).width == 2048
    kit.use_shape("back", shape, RED)
    assert kit.colour("back") == pytest.approx(RED, abs=8)


def test_a_writing_taken_away(folder):
    kit = folder()
    kit.shown["shorts"] = kit.shown["name"] = False
    files = kit.result()
    assert config(files, "LegNumbersFile") == "" and config(files, "Name") == "1"
    assert config(files, "NameFontFile") == "u1p1_name"


def test_a_font_that_cannot_be_written_as_it_is_is_put_on_a_usual_strip(folder, monkeypatch):
    kit, real = folder(), lettering.numbers.recolour
    tries = []

    def recolour(data, colour):
        tries.append(data)
        if len(tries) == 1:
            raise ftex.FtexError("sides")
        return real(data, colour)

    monkeypatch.setattr(lettering.numbers, "recolour", recolour)
    kit.recolour("name", RED)
    assert kit.colour("name") == pytest.approx(RED, abs=8) and len(tries) == 2


def test_the_font_of_another_kit(folder, tmp_path):
    kit = folder()
    (tmp_path / "other.ftex").write_bytes(strip("num", RED))
    kit.use_file("back", tmp_path / "other.ftex")
    assert kit.colour("back") == pytest.approx(RED, abs=8)
    (tmp_path / "names.ftex").write_bytes(NAME)
    kit.use_file("name", tmp_path / "names.ftex")
    (tmp_path / "bad.ftex").write_bytes(b"no")
    ftex_write_texture(tmp_path / "kit.ftex")
    for name, says in (("bad.ftex", "cannot be read"), ("none.ftex", "cannot be read"), ("kit.ftex", "not a font")):
        with pytest.raises(PhotoKitError, match=says):
            kit.use_file("name", tmp_path / name)
    with pytest.raises(PhotoKitError, match="font of numbers"):
        kit.use_file("back", tmp_path / "kit.ftex")


def test_the_glyphs_of_a_font():
    assert "".join(lettering.digits(lettering._alpha(NUM))) == "0123456789"
    assert "".join(lettering.digits(lettering._alpha(strip("num", upright=True)))) == "0123456789"
    assert "".join(lettering.letters(lettering._alpha(NAME))) == "".join(lettering.LETTERS)
    solid = Image.new("RGBA", (2048, 512), (255, 255, 255, 255))  # letters that touch
    assert len(lettering.letters(solid)) == 27
    assert lettering.letters(Image.new("RGBA", (2048, 512))) == lettering.digits(Image.new("RGBA", (2048, 256))) == {}


def test_a_name_is_written_with_the_letters_the_fonts_have():
    assert lettering.plain("Müller-Núñez Jr.") == "MULLERNUNEZ JR."


def test_the_back_is_drawn_upside_down_higher_values_nearer_the_collar(folder):
    kit = only(folder(BackNumberY=10, BackNumberSize=23), "back")
    x0, y0, x1, y1 = marks(kit)
    assert (x0 + x1) / 2 == pytest.approx(1024, abs=8) and (y0 + y1) / 2 == pytest.approx(447, abs=12)
    assert y1 - y0 == pytest.approx(23 * 13.5 * 224 / 256, abs=12)
    kit.put("BackNumberY", 14)
    assert marks(kit)[1] == pytest.approx(y0 + 4 * lettering.STEP, abs=2)
    kit.put("BackNumberSize", 12)
    assert marks(kit)[2] < x1
    a = np.asarray(only(kit, "back").drawn(picture(), "", 7).crop((900, 300, 1150, 700)).convert("L"), int)
    rows = np.flatnonzero((a > 200).any(1))  # the bar of the 7, wide, is at the bottom of the texture
    assert (a[rows[-10]] > 200).sum() > (a[rows[10]] > 200).sum()


def test_the_room_between_two_digits(folder):
    kit = only(folder(BackNumberSpacing=0), "back")
    x0, _, x1, _ = marks(kit)
    kit.put("BackNumberSpacing", 10)
    a0, _, a1, _ = marks(kit)
    assert (a1 - a0) - (x1 - x0) == pytest.approx(40, abs=3)


def test_the_name_its_width_and_its_arc(folder):
    kit = only(folder(NameY=31, NameSize=9, NameStretch=0), "name")
    straight = marks(kit, name="A B")
    assert (straight[1] + straight[3]) / 2 == pytest.approx(674, abs=12)
    kit.put("NameStretch", 3)
    wide = marks(kit, name="A B")
    assert wide[2] - wide[0] > straight[2] - straight[0]
    kit.put("NameShape", 3)
    arc = marks(kit, name="ROSSI ROSSI")
    assert arc[3] - arc[1] > wide[3] - wide[1]
    assert marks(kit, name="") is None
    kit.put("NameSize", 0)
    assert marks(kit) is None


def test_the_chest_and_the_two_legs(folder):
    kit = only(folder(chest="u1p1_back"), "chest")
    x0, y0, x1, y1 = marks(kit)
    assert (x0 + x1) / 2 == pytest.approx(1024, abs=8) and 1200 < y0 < y1 < 1500
    kit.put("ChestNumberX", 20)
    kit.put("ChestNumberY", 20)
    assert marks(kit)[0] == pytest.approx(x0 + 85, abs=2) and marks(kit)[1] == pytest.approx(y0 - 102, abs=2)
    kit = only(kit, "shorts")
    left = marks(kit)
    kit.put("ShortsNumberSide", 1)
    right = marks(kit)
    assert left[0] > 1700 and right[2] < 348
    assert left[0] == pytest.approx(2048 - right[2], abs=4)


def test_a_texture_of_the_usual_size_and_a_new_one(folder, tmp_path):
    kit = folder()
    assert kit.drawn(Image.new("RGB", (2048, 2048)), "X", 1).size == (2048, 2048)
    ftex_write_texture(tmp_path / "new.ftex", RED)
    new = (tmp_path / "new.ftex").read_bytes()
    assert lettering.load(tmp_path / "p1", "u1p1.ftex", new).files["u1p1.ftex"] == new
