import numpy as np
import pytest
from fake_real import NAVY, RED, WHITE, YELLOW, array, hooped, kit, plain, shirt, striped, write
from PIL import Image, ImageDraw

from flkm.fantasy import shirtmarks as S
from flkm.fantasy.marks import Logos


def colours(mark):
    a = np.asarray(mark["im"], float)
    return a[a[..., 3] > 200][:, :3]


def near(got, x, y, d=6):
    return abs(got["x"] - x) < d and abs(got["y"] - y) < d


def test_the_sponsor_of_a_plain_shirt():
    m = S.sponsor(array(shirt()))
    assert near(m, 1024, 1320) and m["one"] and 280 < m["im"].width < 420 and m["score"] < 0.1
    assert np.median(np.abs(colours(m) - WHITE)) < 2 and (np.abs(colours(m) - WHITE) > 90).mean() < 0.05  # no red cloth


def test_the_sponsor_on_stripes():
    m = S.sponsor(array(shirt(striped(RED, NAVY), colour=YELLOW)))
    assert near(m, 1024, 1320) and np.median(np.abs(colours(m) - YELLOW)) < 25


def test_the_sponsor_on_hoops():
    m = S.sponsor(array(shirt(hooped(RED, NAVY, 90), colour=WHITE)))
    assert near(m, 1024, 1320, 25) and np.median(np.abs(colours(m) - WHITE)) < 40


def test_a_chest_with_nothing_printed():
    assert S.sponsor(array(shirt(sponsor=None))) is None
    assert S.boxed(array(plain())) is None


def test_a_two_colour_sponsor_keeps_its_colours():
    im = shirt(sponsor=None)
    write(im, "BANK", 930, 1320, 62, WHITE)
    write(im, "PLUS", 1120, 1320, 62, NAVY)
    m = S.sponsor(array(im))
    assert not m["one"] and near(m, 1024, 1320, 25)


def test_a_printed_plate_keeps_the_letters_in_it():
    im = shirt(sponsor=None)
    ImageDraw.Draw(im).rectangle((870, 1270, 1180, 1370), fill=WHITE)
    write(im, "BANK", 1024, 1320, 60, RED)  # letters of the cloth's colour
    m = S.sponsor(array(im))
    a = np.asarray(m["im"])
    red = (a[..., 0] > 150) & (a[..., 1] < 90) & (a[..., 3] > 200)
    assert red.mean() > 0.1


def test_on_cloth_it_cannot_explain_the_box_is_taken():
    r = np.random.default_rng(3)
    noise = np.kron(r.integers(0, 2, (64, 64)), np.ones((32, 32), int)).astype(bool)
    im = np.empty((2048, 2048, 3), np.uint8)
    im[:], im[noise] = RED, NAVY
    m = S.sponsor(array(shirt(Image.fromarray(im), colour=WHITE)))
    assert m is None or m["score"] > 0.3


def test_a_boxed_sponsor():
    m = S.boxed(array(shirt()))
    assert m["boxed"] and near(m, 1024, 1320, 12) and np.asarray(m["im"])[..., 3].min() == 255
    dot = shirt(sponsor=None)
    ImageDraw.Draw(dot).rectangle((1000, 1300, 1030, 1320), fill=WHITE)
    assert S.boxed(array(dot)) is None  # too small to be one


def test_the_back_sponsor_is_turned_and_the_maker_found():
    a = array(shirt())
    back, maker = S.back(a), S.maker(a)
    assert near(back, 1024, 200) and maker["one"] and near(maker, 895, 1153, 12)
    left = np.asarray(back["im"])[..., 3][:, :25]
    assert left[: len(left) // 2].mean() < left[len(left) // 2 :].mean() * 1.2  # an L first, upright
    assert S.back(array(shirt(back=None))) is None and S.maker(array(shirt(maker=False))) is None


def test_cut_with_a_line_above_which_only_what_is_tied_stays():
    im = shirt(sponsor=None)
    write(im, "BANK", 1024, 1330, 62, WHITE)
    ImageDraw.Draw(im).rectangle((1010, 1200, 1040, 1215), fill=WHITE)
    a = array(im)

    def every(*_):
        return True

    box = (690, 1130, 1358, 1760)
    assert S.cut(a, box, every)["im"].height > S.cut(a, box, every, top=1224)["im"].height
    assert S.cut(a, box, lambda *_: False) is None
    nearest = S.cut(a, box, every, 50, one=3, at=(1024, 1207))
    assert abs(nearest["y"] - 1207) < 6


def test_stripes_are_no_mark():
    im = plain()
    d = ImageDraw.Draw(im)
    d.rectangle((800, 1240, 830, 1500), fill=WHITE)  # a pillar that does not run on
    a = array(im)
    assert S.cut(a, (690, 1130, 1358, 1760), lambda *_: True) is None


def test_faint_specks_do_not_count_and_a_thin_mark_keeps_its_own_colour():
    im = plain()
    d = ImageDraw.Draw(im)
    for x in range(900, 1100, 4):  # strokes one pixel wide
        d.line((x, 1300, x, 1320), fill=(230, 110, 110))
    d.point((1200, 1500), fill=WHITE)
    m = S.cut(array(im), (690, 1130, 1358, 1760), lambda x, *_: x < 1150, 100)
    assert m["stray"] == 0 and m["im"].width > 150


def test_one_colour():
    cloth = np.array(RED, float)
    col = np.full((9, 9, 3), 240.0)
    assert S.one_colour(col, np.ones((9, 9)), cloth) and not S.one_colour(col, np.zeros((9, 9)), cloth)
    col[:4] = (20, 30, 200)
    assert not S.one_colour(col, np.ones((9, 9)), cloth)


def test_a_piece_of_cloth_is_no_mark():
    assert S._plain(Image.new("RGBA", (50, 50), "red"))
    two = Image.new("RGBA", (50, 50), "red")
    two.paste("blue", (0, 0, 25, 50))
    assert not S._plain(two) and not S._plain(Image.new("RGBA", (50, 50)))


def test_a_small_makers_mark_is_known_by_its_shape(tmp_path):
    (tmp_path / "mono").mkdir()
    big = Image.new("RGBA", (400, 200))
    ImageDraw.Draw(big).polygon([(0, 199), (250, 0), (399, 199)], fill="white")
    ring = Image.new("RGBA", (400, 220))
    ImageDraw.Draw(ring).ellipse((0, 0, 399, 219), outline="white", width=30)
    tall = Image.new("RGBA", (100, 400), "white")
    for name, im in (("puma", big), ("umbro", ring), ("kappa", tall)):
        im.save(tmp_path / "mono" / f"{name}.png")
    small = big.resize((48, 24))
    assert S.known_maker(small, Logos(tmp_path))[:2] == ("puma", "Puma")
    assert S.known_maker(small, Logos(tmp_path / "none")) == (None, None, 0.0)


# ---------------------------------------------------------------- by hand


RECT = (5, 7, 45, 20)  # x 824-1224, y 1260-1390


@pytest.mark.parametrize("ink", ["w", "#f4f4f2", "w,k"])
def test_a_rectangle_and_an_ink_read_by_eye(ink):
    m = S.by_hand(array(shirt()), RECT, ink)
    assert near(m, 1024, 1320) and m["one"] == ("," not in ink) and not m["boxed"]
    assert np.abs(colours(m) - WHITE).mean() < 8


def test_a_box_a_disc_and_nothing():
    a = array(shirt())
    box, disc = S.by_hand(a, RECT, "b"), S.by_hand(a, RECT, "o")
    assert box["boxed"] and box["im"].size == (400, 130) and np.asarray(box["im"])[0, 0, 3] == 255
    assert np.asarray(disc["im"])[0, 0, 3] == 0 and np.asarray(disc["im"])[65, 200, 3] == 255
    assert S.by_hand(a, RECT, "#00ff00") is None


def test_by_hand_what_is_not_inside_the_rectangle_is_the_cloths():
    im = shirt()
    ImageDraw.Draw(im).rectangle((788, 1224, 800, 1236), fill=WHITE)
    assert S.by_hand(array(im), RECT, "w")["im"].size == S.by_hand(array(shirt()), RECT, "w")["im"].size


def test_specks_far_from_the_mark_go():
    im = Image.new("RGBA", (300, 200))
    ImageDraw.Draw(im).rectangle((10, 10, 150, 60), fill="white")
    ImageDraw.Draw(im).rectangle((290, 190, 293, 193), fill="white")
    m = {"im": im, "x": 1000.0, "y": 1300.0}
    S.trim(m)
    assert m["im"].size == (141, 51) and (m["x"], m["y"]) == (1000 + (10 + 151 - 300) / 2, 1300 + (10 + 61 - 200) / 2)
    empty = {"im": Image.new("RGBA", (9, 9)), "x": 0, "y": 0}
    S.trim(empty)
    assert empty["im"].size == (9, 9)


# ---------------------------------------------------------------- a team


@pytest.fixture
def folder(tmp_path):
    t = tmp_path / "team"
    kit(t, 5, "p1", shirt(small="since 1921 in town"), name="home kit")
    kit(t, 5, "p2", shirt(plain(NAVY)))
    return t


def test_the_texture_config_txt_names(folder, tmp_path):
    assert S.texture_of(folder, "p1").size == (2048, 2048) and S.texture_of(folder, "p3") is None
    (folder / "p2" / "config.txt").write_text("Collar=1\n")
    assert S.texture_of(folder, "p2") is None
    kit(folder, 5, "p3", plain().resize((512, 512)))
    assert S.texture_of(folder, "p3").size == (2048, 2048)


def test_all_of_a_team(folder):
    got = S.of_team(folder, ["p1", "p2", "p3"], {})
    assert list(got) == ["p1", "p2"]
    for v in got.values():
        assert near(v["sponsor"], 1024, 1345, 40) and v["back"] and v["maker"]


def test_a_team_with_corrections(folder):
    got = S.of_team(folder, ["p1", "p2"], {"rect": RECT, "ink": "b", "sponsor": "p2", "asis": 1, "nosmall": 1})
    assert got["p2"]["sponsor"]["boxed"] and not got["p1"]["sponsor"].get("boxed")
    got = S.of_team(folder, ["p1"], {"box": "p1"})
    assert not got["p1"]["sponsor"]["boxed"]  # the cloth of the box is gone
    kit(folder, 5, "p2", shirt(back=None))
    assert S.of_team(folder, ["p2"], {})["p2"]["back"] is None
    got = S.of_team(folder, ["p1"], {"clear": [[780, 1200, 1200, 1500]]})
    assert got["p1"]["sponsor"] is None
