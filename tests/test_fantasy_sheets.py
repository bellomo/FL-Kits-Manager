import pytest
from fake_real import NAVY, WHITE, plain, shirt, team
from PIL import Image, ImageFont

from flkm import mannequin
from flkm.fantasy import sheets
from flkm.fantasy.marks import Logos


@pytest.fixture
def made(tmp_path):
    d = tmp_path / "made"
    d.mkdir()
    for s, c in (("p1", NAVY), ("g1", WHITE)):
        plain(c).save(d / f"{s}.png")
    return d


def test_the_kits_worn_the_keeper_also_from_behind(made, monkeypatch):
    asked = []

    def worn(texture, high, kit_models, long_sleeves):
        asked.append(long_sleeves)
        return Image.new("RGB", (900, high), "red")

    monkeypatch.setattr(mannequin, "kit_picture", worn)
    row = sheets.worn(made, "7 Name")
    assert row.size == (3 * 300 + 8, sheets.HEIGHT + sheets.LABEL) and asked == [False, True]
    assert sheets.worn(made, "7 Name", ["p1"]).width == 300 + 8  # the keeper's is of a run before
    monkeypatch.setattr(mannequin, "kit_picture", lambda *a: Image.new("RGB", (320, 320)))
    assert sheets.worn(made, "7 Name").width == 2 * 320 + 8  # no models: the textures


def test_the_chests_beside_the_real_one(made, tmp_path):
    t = team(tmp_path / "team", 7, p1=shirt())
    for kind, name in (("color", "a"), ("mono", "b")):
        (tmp_path / "logos" / kind).mkdir(parents=True)
        Image.new("RGBA", (200, 90), "yellow").save(tmp_path / "logos" / kind / f"{name}.png")
    row = {
        "id": 7,
        "name": "N",
        "todo": ["p3"],
        "sponsor": {"logo": "a"},
        "maker": {"logo": "b"},
        "back_sponsor": {"text": "x"},
    }
    logos = Logos(tmp_path / "logos")
    beside = sheets.close(made, row, t, logos)
    assert beside.width == 200 + 120 + 2 * 204 + 8 and beside.getpixel((1, sheets.LABEL + 1)) == (255, 0, 0)
    assert sheets.close(made, row, None, logos).width == 2 * 204 + 8  # an invented team
    assert sheets.close(made, row, None, logos, ["g1"]).width == 204 + 8


def test_rows_on_sheets(tmp_path):
    rows = [Image.new("RGB", (300, 200), "blue")] * 5
    files = sheets.save(rows, tmp_path / "s", "kits", high=400)
    sizes = []
    for f in files:
        with Image.open(f) as im:
            sizes.append(im.size)
    assert [f.name for f in files] == ["kits_1.png", "kits_2.png"] and sizes == [(600, 400), (600, 200)]
    assert sheets.save([], tmp_path / "s", "none") == []


def test_without_the_font_of_windows(monkeypatch):
    def none(*a):
        raise OSError

    monkeypatch.setattr(ImageFont, "truetype", none)
    monkeypatch.setattr(ImageFont, "load_default", lambda size: "default")
    assert sheets._font() == "default"
