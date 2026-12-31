import json

import numpy as np
import pytest
from fake_cloth import team, wear
from PIL import Image, ImageDraw

from flkm.fantasy import cloth, marks, paint, plan
from flkm.fantasy.colour import hexs
from flkm.fantasy.marks import Logos
from flkm.fantasy.recipes import Shirt
from flkm.fantasy.run import Run


@pytest.fixture
def out(tmp_path):
    return tmp_path / "out"


def picture(out, slot, t=7):
    with Image.open(out / str(t) / f"{slot}.png") as im:
        return np.asarray(im)


def test_the_same_seed_gives_the_same_picture_and_another_seed_another(tmp_path, out, monkeypatch):
    wear(monkeypatch, whole=True)
    t, logos = team(tmp_path), Logos(tmp_path / "logos")
    paint.paint(Run(), t, "p1", out, logos)
    paint.paint(Run(), t, "p1", tmp_path / "again", logos)
    paint.paint(Run(5), t, "p1", tmp_path / "other", logos)
    a, b, c = picture(out, "p1"), picture(tmp_path / "again", "p1"), picture(tmp_path / "other", "p1")
    assert a.shape == (2048, 2048, 3) and np.array_equal(a, b) and not np.array_equal(a, c)
    info = json.loads((out / "7" / "kit.json").read_text(encoding="utf-8"))["p1"]
    assert info["collar"] in cloth.COLLARS and info["element"] and info["base"][0] == "#"


def test_a_recoloured_crest_takes_the_makers_colour_and_kit_json_says_so(tmp_path, out, monkeypatch):
    wear(monkeypatch, whole=True)
    asked = []

    def dress(crest, slot, r, chest, shorts, ink):
        asked.append((slot, chest.shape, shorts.shape, ink))
        green = Image.new("RGBA", crest.size, (0, 255, 0, 255))
        return green, green, "mark"

    monkeypatch.setattr(paint.crests, "dress", dress)
    paint.paint(Run(), team(tmp_path), "p2", out, Logos(tmp_path / "logos"))
    a = picture(out, "p2")
    assert a[paint.CREST_Y, 1146].tolist() == a[1690, 125].tolist() == [0, 255, 0]
    assert asked[0][0] == "p2" and asked[0][3][0] == "#"
    assert json.loads((out / "7" / "kit.json").read_text(encoding="utf-8"))["p2"]["crest"] == "mark"


def test_a_recoloured_crest_of_another_shape_stays_within_its_place(tmp_path, out, monkeypatch):
    wear(monkeypatch, whole=True)
    wide = Image.new("RGBA", (300, 100), (0, 255, 0, 255))
    monkeypatch.setattr(paint.crests, "dress", lambda *_: (wide, wide, "mark"))
    paint.paint(Run(), team(tmp_path), "p2", out, Logos(tmp_path / "logos"))
    row = picture(out, "p2")[paint.CREST_Y, 1000:1300]
    assert (row == (0, 255, 0)).all(-1).sum() == paint.CREST_W


def test_a_kit_is_painted_again_alone_from_its_memory(tmp_path, out, monkeypatch):
    wear(monkeypatch, whole=True)
    logos, run = Logos(tmp_path / "logos"), Run()
    other, t = team(tmp_path, 8), team(tmp_path)
    paint.paint(run, other, "p1", out, logos)  # what it gets, the next team avoids
    paint.paint(run, t, "p1", out, logos)
    paint.replay(t, "p1", out, tmp_path / "again", logos)
    assert np.array_equal(picture(out, "p1"), picture(tmp_path / "again", "p1"))
    memory = json.loads((out / "7" / "memory.json").read_text(encoding="utf-8"))["p1"]
    assert memory["seed"] == 0 and ["rc"] == [k for k, *_ in memory["used"]][:1]


def test_a_keeper_differs_from_the_shirts_as_painted(tmp_path, out, monkeypatch):
    wear(monkeypatch, whole=True)
    folder = out / "7"
    folder.mkdir(parents=True)
    info = {s: {"base": c, "c1": "#101010", "element": "clean"} for s, c in zip(("p1", "p2", "p3"), COLOURS)}
    (folder / "kit.json").write_text(json.dumps(info), encoding="utf-8")
    for s, c in zip(info, COLOURS):
        Image.new("RGB", (2048, 2048), c).save(folder / f"{s}.png")
    t, run = team(tmp_path), Run()
    paint.drawn(run, t, out)
    assert run.plans[7, "p2"]["shorts"].tolist() == [32, 192, 96]
    paint.paint(run, t, "g1", out, Logos(tmp_path / "logos"))
    kit = json.loads((folder / "kit.json").read_text(encoding="utf-8"))
    assert set(kit) == {"p1", "p2", "p3", "g1"} and kit["g1"]["element"] != "clean"


def test_the_goalkeepers_two_kits_are_one_design(tmp_path, out, monkeypatch):
    """recipe, print, their looks, collar, cloth; the colours are others"""
    wear(monkeypatch, whole=True)
    monkeypatch.setattr(plan, "TWIN", 1)
    logos = Logos(tmp_path / "logos")
    same = ("element", "variant", "texture", "print_variant", "collar", "fabric", "crest")
    for i in range(6):
        t, run = team(tmp_path, 20 + i), Run()
        one, two = (paint.paint(run, t, s, out, logos) for s in ("g1", "g2"))
        assert [one[k] for k in same] == [two[k] for k in same] and one["base"] != two["base"]
        assert run.used["rc", one["element"]] == 1  # one design for those who come next
        paint.replay(t, "g2", out, tmp_path / "again", logos)
        name = f"{t['id']}/g2.png"
        assert (out / name).read_bytes() == (tmp_path / "again" / name).read_bytes()


COLOURS = ("#c01020", "#20c060", "#2040c0")


# ---------------------------------------------------------------- the parts, on their own


def shirt(t, r=1, slot="p1", **opts):
    k = Shirt(Run(), t, slot, np.random.default_rng(r), *(np.array(c, np.float32) for c in BASES), opts)
    p = {"opts": opts, "recipe": "clean", "shorts": BASES[0], "socks": BASES[1], "from": None}
    return k, p


BASES = ((190, 20, 35), (240, 240, 238), (20, 24, 28))


def test_collars_of_every_shape(tmp_path, monkeypatch):
    wear(monkeypatch)
    t, shapes = team(tmp_path), set()
    for r in range(40):
        k, p = shirt(t | {"id": r}, r)
        k.pipe = np.array([0, 255, 0.0]) if r % 2 else None
        model, shape, line = paint._collar_and_cuffs(k, "p1", p, k.r)
        paint._collar_strip(k, model, line)
        assert model in cloth.COLLAR_MODELS[shape]
        shapes.add(shape)
    assert shapes == {"crew", "v", "polo"}


def test_the_shirts_of_a_team_share_their_collar_as_often_as_real_ones(tmp_path):
    t, run, seen = team(tmp_path), Run(), {}
    for i in range(1500):
        home, away, third = (paint._team_collar(run, t | {"id": i}, s) for s in ("p1", "p2", "p3"))
        assert paint._team_collar(run, t | {"id": i}, "p2") == away  # each by itself, without the others
        for name, alike in (("p1p2", home == away), ("p1p3", home == third), ("p2p3", away == third)):
            seen[name] = seen.get(name, 0) + alike / 1500
        seen["all"] = seen.get("all", 0) + (home == away == third) / 1500
    # measured on the 488 teams with three real kits in the game
    real = {"p1p2": 0.46, "p1p3": 0.34, "p2p3": 0.38, "all": 0.25}
    assert all(abs(seen[name] - share) < 0.05 for name, share in real.items())


def test_which_shirts_wear_the_team_s_collar(tmp_path, monkeypatch):
    wear(monkeypatch)
    monkeypatch.setattr(paint, "_team_collar", lambda run, team, slot: 26)  # a polo
    t = team(tmp_path)

    def worn(slot="p1", own=None, **opts):
        k, p = shirt(t, slot=slot, **opts)
        k.collars = own
        return paint._collar_and_cuffs(k, slot, p, k.r)[:2]

    assert worn() == (26, "polo") == worn(own={"polo": 1, "v": 1})
    assert worn(own={"v": 1})[1] == "v"  # the recipe wants another shape
    assert worn(collar=12) == (12, "crew")  # chosen for the team
    assert worn("g1", own={"crew": 1})[1] == "crew"


def test_a_collar_chosen_for_the_team(tmp_path, monkeypatch):
    wear(monkeypatch)
    t = team(tmp_path)
    for want, shape in ((26, "polo"), ("v", "v"), (999, "crew")):
        k, p = shirt(t, collar=want)
        model, got, _ = paint._collar_and_cuffs(k, "p1", p, k.r)
        assert got == shape and (want == "v" or model == want)


def test_trims_a_recipe_chose_are_kept(tmp_path, monkeypatch):
    wear(monkeypatch)
    for trim, cuff in ((9, None), (9, 8), (None, 8)):
        k, p = shirt(team(tmp_path))
        k.trim = trim and np.full(3, float(trim))
        k.cuff = cuff and np.full(3, float(cuff))
        paint._collar_and_cuffs(k, "p1", p, k.r)
        assert trim is None or k.trim[0] == 9
        assert k.cuff[0] == 8 if cuff else k.cuff is k.trim


def test_shorts_and_socks_in_every_way(tmp_path, monkeypatch):
    wear(monkeypatch)
    looks = set()
    for r in range(40):
        k, p = shirt(team(tmp_path), r)
        k.cover = r % 2
        paint._shorts(k, p, k.r)
        paint._socks(k, p, k.r)
        looks.add((k.img[cloth.ZONE["shorts"]].tobytes(), k.img[cloth.ZONE["socks"]].tobytes()))
    assert len(looks) >= 8


def placed(tmp_path, monkeypatch, cloth_of, sponsor=None, recipe="clean", cover=0.0, box=None, **more):
    """[(arguments, options)] of the marks on a shirt whose cloth is cloth_of(img)"""
    wear(monkeypatch, whole=True)
    t = team(tmp_path, **{"sponsor": sponsor or {"text": "Test Bank"}} | more)
    k, p = shirt(t)
    cloth_of(k.img)
    k.cover, k.sponsor_box, p["recipe"] = cover, box, recipe
    return k, paint._marks(k, t, p, Logos(tmp_path / "logos"))


def plain(img):
    img[:] = BASES[0]


def bands(wide):
    def paint_it(img):
        img[:] = BASES[0]
        img[:, (np.arange(2048) // wide) % 2 == 0] = BASES[1]

    return paint_it


def test_marks_on_plain_cloth_read_without_a_field(tmp_path, monkeypatch):
    im = Image.new("RGBA", (300, 100), (250, 210, 20, 255))
    im.paste((20, 60, 200, 255), (0, 0, 150, 100))
    k, got = placed(tmp_path, monkeypatch, plain, back_sponsor={"logo": "x", "image": im, "mode": "color"})
    assert len(got) == 6  # sponsor, back, maker on the chest, the shorts and both sleeves
    (logo, x, y), options = got[0]
    assert x == 1024 and y >= paint.SPONSOR_Y and "outline" not in options and options["color"] == "#f0f0ee"
    assert "color" not in got[1][1] and got[1][1]["rotate"] == 180  # its own colours
    assert (k.img == np.array(BASES[0], np.float32)).all()


def test_on_wide_stripes_the_sponsor_gets_a_plain_field(tmp_path, monkeypatch):
    k, got = placed(tmp_path, monkeypatch, bands(40), cover=0.5)
    y = int(got[0][0][2])
    assert np.ptp(k.img[y, 900:1150], axis=0).sum() == 0
    k, got = placed(tmp_path, monkeypatch, bands(40), recipe="checks", cover=0.5)
    assert np.ptp(k.img[int(got[0][0][2]), 900:1150], axis=0).sum() == 0
    k, got = placed(tmp_path, monkeypatch, bands(40), recipe="side_art")
    assert np.ptp(k.img[int(got[0][0][2]), 900:1150], axis=0).sum() == 0


def test_the_maker_on_two_colours_changes_colour_not_the_cloth(tmp_path, monkeypatch):
    def striped(img):  # light blue and navy: only white reads on both
        img[:] = (98, 194, 249)
        img[:, np.arange(2048) % 60 < 30] = (9, 36, 103)

    k, got = placed(tmp_path, monkeypatch, striped, cover=0.5)
    untouched = np.zeros_like(k.img)
    striped(untouched)
    box = np.s_[paint.CREST_Y - 60 : paint.CREST_Y + 60, 800:1000]
    assert np.array_equal(k.img[box], untouched[box])
    maker = next(o for (_, x, y), o in got if (x, y) == (902, paint.CREST_Y))
    assert min(maker["color"][1::2]) >= "e" and "outline" not in maker


def test_the_maker_where_no_colour_reads_gets_a_thin_outline_and_no_field(tmp_path, monkeypatch):
    k, got = placed(tmp_path, monkeypatch, all_greys, cover=0.2)
    untouched = np.zeros_like(k.img)
    all_greys(untouched)
    box = np.s_[paint.CREST_Y - 60 : paint.CREST_Y + 60, 800:1000]
    assert np.array_equal(k.img[box], untouched[box])
    maker = next(o for (_, x, y), o in got if (x, y) == (902, paint.CREST_Y))
    assert maker["outline"]["width"] == 2
    assert maker["outline"]["color"] in (hexs(k.base), hexs(k.c1)) and maker["color"] != maker["outline"]["color"]


def test_the_maker_on_light_and_dark_is_not_black_where_black_hardly_reads(tmp_path, monkeypatch):
    def checks(img):
        img[:] = (250, 250, 250)
        img[:, np.arange(2048) % 60 < 30] = (20, 130, 60)

    _, got = placed(tmp_path, monkeypatch, checks, cover=0.5)
    maker = next(o for (_, x, y), o in got if (x, y) == (902, paint.CREST_Y))
    assert "outline" in maker


def all_greys(img):
    img[:] = np.array([5, 65, 128, 190, 250])[np.arange(2048) // 6 % 5][None, :, None]


def test_a_small_dark_mark_needs_more_contrast_than_a_light_one():
    black, white = (np.array(c, np.float32) for c in ((17, 17, 17), (255, 255, 255)))
    for green, colour in (((20, 130, 60), black), ((90, 160, 90), white)):  # both about 125 apart
        got = marks.clearest(np.zeros((4, 4, 3), np.float32) + green, [colour])
        assert (got is None) == (colour is black)


def test_a_mark_does_not_lose_a_letter_on_a_narrow_stripe_of_its_own_colour():
    cloth = np.zeros((20, 100, 3), np.float32) + (0, 0, 120)
    cloth[:, :5] = 255
    assert marks.clearest(cloth, [(255, 255, 255)]) is None


def test_a_dull_grey_or_a_colour_near_the_cloths_is_not_chosen():
    cloth = np.zeros((20, 100, 3), np.float32)
    cloth[:, 50:] = 255
    assert marks.clearest(cloth, [(130, 130, 130)]) is None
    cloth[:, :50] = (231, 22, 16)
    assert marks.clearest(cloth, [(98, 194, 249)]) is None  # light blue on red and white


def test_yellow_on_white_and_white_on_yellow_do_not_read():
    cloth, yellow = np.zeros((10, 10, 3), np.float32) + 255, (246, 214, 24)
    assert marks.clearest(cloth, [yellow]) is None
    assert marks.clearest(cloth - 255 + yellow, [(255, 255, 255)]) is None


def test_the_maker_takes_the_sponsors_colour_when_it_reads_as_well():
    cloth = np.zeros((10, 10, 3), np.float32) + (20, 30, 90)
    colours = [np.array(c, np.float32) for c in ((255, 255, 255), (250, 240, 120))]
    assert marks.clearest(cloth, colours) == "#ffffff"
    assert marks.clearest(cloth, colours, first="#faf078") == "#faf078"
    assert marks.clearest(cloth, colours, first="#101a50") == "#ffffff"


def test_an_outline_where_the_cloth_is_two_tone_and_no_field_helps(tmp_path, monkeypatch):
    def faint(img):
        img[:] = 128
        img[:, (np.arange(2048) // 40) % 2 == 0] = 150

    _, got = placed(tmp_path, monkeypatch, bands(100), cover=0.2)
    assert any("outline" in options for _, options in got)
    _, got = placed(tmp_path, monkeypatch, faint, cover=0.5)
    assert all("color" in options for _, options in got)


def test_thin_lines_across_a_mark_do_not_change_its_colour(tmp_path, monkeypatch):
    def lined(img):
        img[:] = BASES[0]
        img[:, np.arange(2048) % 40 < 4] = BASES[1]

    k, got = placed(tmp_path, monkeypatch, lined, cover=0.05)
    assert got[0][1]["color"] in ("#f0f0ee", "#f4f4f3", "#ffffff") and "outline" not in got[0][1]
    assert np.ptp(k.img[int(got[0][0][2]), 900:1150], axis=0).sum() > 0  # no field under it


def test_a_wide_band_across_a_mark_is_no_thin_line(tmp_path, monkeypatch):
    """yellow on blue, but a white band crosses it: the yellow letters went lost there"""

    def banded(img):
        img[:] = (10, 60, 120)
        img[:, 960:1040] = 250

    k, got = placed(tmp_path, monkeypatch, banded, cover=0.05)
    assert "outline" in got[0][1]


def test_a_logo_of_the_cloths_colour_takes_another(tmp_path, monkeypatch):
    def black(img):
        img[:] = 0

    ring = Image.new("RGBA", (300, 100))
    ring.paste((0, 0, 0, 255), (0, 0, 300, 20))
    ring.paste((0, 0, 0, 255), (0, 80, 300, 100))
    whole = Image.new("RGBA", (300, 100), (0, 0, 0, 255))
    got = []
    for im in (ring, whole):
        d = {"logo": "x", "image": im, "mode": "color"}
        monkeypatch.setattr(marks, "variant", lambda *a, d=d: d)
        got.append(placed(tmp_path, monkeypatch, black, sponsor=d)[1][0][1])
    assert min(got[0]["color"][1::2]) >= "c"  # its shape, in a light colour
    assert "color" not in got[1] and got[1]["outline"]["color"] == "#ffffff"  # a full box: a line round it


def test_a_badge_with_little_that_stands_out_wears_a_line(tmp_path, monkeypatch):
    """a blue badge with a light band, on a blue shirt"""

    def blue(img):
        img[:] = (40, 80, 200)

    im = Image.new("RGBA", (300, 100), (40, 80, 200, 255))
    im.paste((240, 240, 240, 255), (0, 40, 300, 75))
    d = {"logo": "x", "image": im, "mode": "color"}
    monkeypatch.setattr(marks, "variant", lambda *a: d)
    got = placed(tmp_path, monkeypatch, blue, sponsor=d)[1][0][1]
    assert "outline" in got and "color" not in got


def test_letters_the_cloth_hides_wear_an_outline(tmp_path, monkeypatch):
    """thin black lines, too many: black letters on green got lost among them"""

    def lined(img):
        img[:] = (150, 215, 50)
        img[:, np.arange(2048) % 24 < 5] = 10

    k, got = placed(tmp_path, monkeypatch, lined, cover=0.05)
    assert "outline" in got[0][1]


def test_a_mid_tone_mark_on_black_and_white_wears_an_outline(tmp_path, monkeypatch):
    """red letters on a cloth of black and white dashes: far from both, and still hard to read"""

    def dashes(img):
        img[:] = 245
        img[:, np.arange(2048) % 24 < 12] = 10

    def red(self, *_):
        return "#d0202a", None

    monkeypatch.setattr(paint._Placer, "_ink", red)
    k, got = placed(tmp_path, monkeypatch, dashes, cover=0.5)
    assert got[0][1]["color"] == "#d0202a" and "outline" in got[0][1]
    k, got = placed(tmp_path, monkeypatch, lambda img: img.__setitem__(slice(None), 245), cover=0.5)
    assert "outline" not in got[0][1]


def lost_on(tmp_path, monkeypatch, cloth_of, **marks):
    wear(monkeypatch, whole=True)
    t = team(tmp_path, **marks)
    k, p = shirt(t)
    cloth_of(k.img)
    lost = {}
    paint._marks(k, t, p, Logos(tmp_path / "logos"), lost)
    return lost


def test_kit_json_says_what_the_cloth_hides(tmp_path, monkeypatch):
    whole = {"sponsor": {"text": "Test"}, "back_sponsor": {"logo": "block", "mode": "color"}}
    lost = lost_on(tmp_path, monkeypatch, plain, **whole)
    assert list(lost) == ["sponsor", "back_sponsor", "maker", "maker_shorts", "maker_left", "maker_right"]
    assert lost["sponsor"] == ("mono", 0.0) and paint.hard_to_read({"lost": lost}) == []
    assert paint.hard_to_read({"lost": lost | {"maker": ["mono", 0.3]}}) == ["maker"]
    assert paint.hard_to_read({}) == []  # painted before


MARK = {"logo": "block", "mode": "mono"}


def test_the_sleeves_sponsor_is_on_the_left_arm_only_long_and_short(tmp_path, monkeypatch):
    before = placed(tmp_path, monkeypatch, plain)[1]
    got = placed(tmp_path, monkeypatch, plain, sleeve_sponsor=MARK)[1]
    assert len(got) == len(before) + 2
    (short, x, y), one = got[-2]
    (_, x2, y2), two = got[-1]
    assert 1380 < x < 1500 and 930 < y < 1000 and 1420 < x2 < 1580 and 340 < y2 < 440  # texture right: the left arm
    assert one["rotate"] == two["rotate"] == 90 and one["color"] == two["color"]


def test_the_sponsor_over_the_number_is_near_the_collar(tmp_path, monkeypatch):
    lost = lost_on(tmp_path, monkeypatch, plain, back_sponsor=MARK, top_sponsor=MARK, sleeve_sponsor=MARK)
    names = ["sponsor", "back_sponsor", "maker", "maker_shorts", "maker_left", "maker_right"]
    assert list(lost) == [*names, "top_sponsor", "sleeve_sponsor", "sleeve_sponsor_long"]
    got = placed(tmp_path, monkeypatch, plain, top_sponsor=MARK)[1]
    (_, x, y), options = got[-1]
    assert x == 1024 and 780 < y < 860 and options["rotate"] == 180


def test_more_sponsors_on_the_front_are_one_below_the_other(tmp_path, monkeypatch):
    before = placed(tmp_path, monkeypatch, plain, sponsor=MARK)[1]
    got = placed(tmp_path, monkeypatch, plain, sponsor=MARK, second_sponsor=MARK, third_sponsor=MARK)[1]
    assert len(got) == len(before) + 2 and got[0][0][1:] == before[0][0][1:]  # the first stays where it was

    def ends(args, options):
        logo, x, y = args
        tall = options["h"] if "h" in options else options["w"] * logo.height / logo.width
        assert x == 1024
        return y - tall / 2, y + tall / 2

    first, second, third = (ends(*got[i]) for i in (0, -2, -1))
    assert 30 < second[0] - first[1] < 60 and 30 < third[0] - second[1] < 60 and third[1] < 1800  # above the hem
    assert second[1] - second[0] <= first[1] - first[0]


def test_sponsors_one_below_the_other_share_one_plain_field(tmp_path, monkeypatch):
    """on stripes each had its own, as wide as its name: blocks like steps"""
    small = {"logo": "block", "mode": "mono", "box": [120, 60, 1315]}
    more = {"second_sponsor": {"text": "A longer name"}, "third_sponsor": MARK}
    k, got = placed(tmp_path, monkeypatch, bands(40), sponsor=small, cover=0.5, **more)
    middle, last = k.img[:, 1024], round(got[-1][0][2])
    plain_rows = [y for y in range(1290, last) if np.ptp(k.img[y, 1024 - 60 : 1024 + 60], axis=0).sum() == 0]
    assert len(plain_rows) == last - 1290 and len(np.unique(middle[1290:last], axis=0)) == 1
    wide = [(np.abs(k.img[y] - middle[y]).sum(-1) == 0)[1024:].argmin() for y in (1300, 1440, last)]
    assert len(set(wide)) == 1  # one width from the first to the last


def test_nothing_below_a_sponsor_that_is_not_there(tmp_path, monkeypatch):
    wear(monkeypatch, whole=True)
    t = team(tmp_path, second_sponsor=MARK)
    del t["sponsor"], t["maker"]
    k, p = shirt(t)
    assert paint._marks(k, t, p, Logos(tmp_path / "logos")) == []


def test_the_sponsor_beside_the_neck_is_on_both_sides_over_maker_and_crest(tmp_path, monkeypatch):
    lost = lost_on(tmp_path, monkeypatch, plain, shoulder_sponsor=MARK, second_sponsor=MARK)
    assert list(lost)[-3:] == ["second_sponsor", "shoulder_left", "shoulder_right"]
    got = placed(tmp_path, monkeypatch, plain, shoulder_sponsor=MARK)[1]
    (_, x, y), one = got[-2]
    (_, x2, y2), two = got[-1]
    assert 850 < x < 930 and 1120 < x2 < 1200 and 1040 < y == y2 < paint.CREST_Y - paint.CREST_H / 2 - 20
    assert one == two


def test_a_logo_with_nothing_to_see_is_lost():
    assert paint._shut(Image.new("RGBA", (20, 10)), np.zeros((10, 20, 3)), 0) == 1


def test_a_real_sponsor_keeps_its_size_and_place(tmp_path, monkeypatch):
    _, got = placed(tmp_path, monkeypatch, plain, sponsor={"logo": "block", "mode": "color", "box": [300, 120, 1400]})
    assert got[0][0][2] == 1400 and got[0][1].get("w", 0) == 300 or got[0][1].get("h") == 120
    _, got = placed(tmp_path, monkeypatch, plain, box=(200, 90, 1300))
    assert got[0][0][2] == 1300


def test_a_thin_wordmark_on_lines_is_written_in_letters(tmp_path, monkeypatch):
    team(tmp_path)
    im = Image.new("RGBA", (600, 160))
    for y in range(0, 160, 16):
        im.paste((255, 255, 255, 255), (0, y, 600, y + 3))
    im.save(tmp_path / "logos" / "mono" / "thin.png")
    _, got = placed(tmp_path, monkeypatch, bands(9), sponsor={"logo": "thin"}, cover=0.1)
    assert got[0][0][0].size != (600, 147)


def test_a_team_without_marks(tmp_path, monkeypatch):
    wear(monkeypatch)
    t = team(tmp_path)
    for key in ("maker", "sponsor", "brand_info"):
        del t[key]
    k, p = shirt(t)
    assert paint._marks(k, t, p, Logos(tmp_path / "logos")) == []


def test_a_name_in_place_of_a_logo_has_no_legal_form(tmp_path, monkeypatch):
    """a wordmark too thin for the cloth: "Signa Holding GmbH" was written whole"""
    monkeypatch.setattr(paint, "_too_thin", lambda *_: True)
    read = []
    real = paint.marks.mark
    monkeypatch.setattr(paint.marks, "mark", lambda d, *a, **k: read.append(d.get("text")) or real(d, *a, **k))
    info = {"sponsor": {"name": "Signa GmbH & Co. KG"}}
    placed(tmp_path, monkeypatch, plain, sponsor={"logo": "word"}, cover=0.1, brand_info=info)
    assert "Signa" in read and "Signa GmbH & Co. KG" not in read


def test_a_logo_of_one_colour_takes_the_kits_own(tmp_path, monkeypatch):
    """a dark brown wordmark on a red shirt: real shirts print it in white"""

    def logo(second):
        im = np.zeros((100, 400, 4), np.uint8)
        im[20:80, ::2] = (70, 10, 15, 255)
        im[20:80, :80:2] = (*second, 255)
        return Image.fromarray(im)

    def options(**d):
        wear(monkeypatch, whole=True)
        k, p = shirt(team(tmp_path))
        plain(k.img)
        d = {"logo": "x", "mode": "color"} | d
        return paint._Placer(k, team(tmp_path), p, Logos(tmp_path / "logos"))(d, 1024, 1300, 300, 80)[1]

    assert options(image=logo((74, 12, 15)))["color"] == "#f0f0ee"
    assert "color" not in options(image=logo((250, 210, 20)))  # two colours: a picture
    assert "color" not in options(image=logo((74, 12, 15)), box=[300, 80, 1300])  # a team's real sponsor


def test_a_round_badge_with_writing_in_it_is_never_a_blank_disc(tmp_path, monkeypatch):
    """a purple disc with a white name on a purple shirt became a plain pale disc"""

    def purple(img):
        img[:] = (100, 40, 200)

    im = Image.new("RGBA", (200, 200))
    ImageDraw.Draw(im).ellipse((0, 0, 199, 199), fill=(90, 50, 190, 255))
    im.paste((255, 255, 255, 255), (40, 80, 160, 115))
    d = {"logo": "x", "image": im, "mode": "color"}
    monkeypatch.setattr(marks, "variant", lambda *a: d)
    got = placed(tmp_path, monkeypatch, purple, sponsor=d)[1][0][1]
    assert "outline" in got and "color" not in got


def test_a_known_maker_wears_its_signs_and_nobody_else_its_rings(tmp_path, out, monkeypatch):
    wear(monkeypatch, whole=True)
    done = []
    monkeypatch.setattr(paint.signs, "on_shirt", lambda img, where, sign, *_: done.append(f"{where}:{sign}"))
    monkeypatch.setattr(paint.signs, "on_shorts", lambda img, sign, *_: done.append(f"shorts:{sign}"))
    monkeypatch.setattr(paint.signs, "on_socks", lambda img, sign, *_: done.append(f"socks:{sign}"))
    logos, t = Logos(tmp_path / "logos"), team(tmp_path)
    t["maker"] = {"logo": "bar", "text": "Hummel", "brand": "Hummel"}
    paint.paint(Run(), t, "p1", out, logos)
    assert done[0] in ("arms:chevrons", "sides:chevrons") and done[1:] == ["shorts:chevrons", "socks:chevrons"]


def test_the_other_mark_of_a_maker_goes_on_the_chest(tmp_path, out, monkeypatch):
    wear(monkeypatch, whole=True)
    t = team(tmp_path) | {"maker": {"logo": "bar", "text": "x", "brand": None}}
    worn = {"shirt": [("arms", "logo")], "shorts": "", "socks": "", "small": "bar", "logo": "block"}
    monkeypatch.setattr(paint.signs, "worn", lambda *_: worn)
    asked, marked = [], paint.marks.mark
    monkeypatch.setattr(paint.marks, "mark", lambda m, *a, **k: asked.append(m.get("logo")) or marked(m, *a, **k))
    paint.paint(Run(), t, "p2", out, Logos(tmp_path / "logos"))
    assert asked[0] == "bar" and "block" in asked[1:]


def test_three_rings_are_among_the_socks_of_adidas_only(tmp_path, out, monkeypatch):
    wear(monkeypatch, whole=True)
    offered, real = [], paint.pick
    monkeypatch.setattr(paint, "pick", lambda r, weights: offered.append(set(weights)) or real(r, weights))
    t = team(tmp_path)
    for maker in (t["maker"], {"logo": "bar", "text": "Nike", "brand": "Nike"}):
        paint.paint(Run(), t | {"maker": maker}, "p1", out, Logos(tmp_path / "logos"))
    assert ["three" in o for o in offered if "turnover" in o] == [False, False]


def test_letters_that_a_band_of_the_cloth_would_swallow():
    logo = Image.new("RGBA", (200, 40), "white")
    cloth_ = np.tile(np.array(BASES[0], np.float32), (40, 200, 1))
    assert paint._bitten(logo, cloth_, 0, np.array(BASES[1], np.float32)) == 0
    cloth_[:, 100:102] = BASES[1]  # a pinstripe
    assert paint._bitten(logo, cloth_, 0, np.array(BASES[1], np.float32)) == 0
    cloth_[:, 180:] = BASES[1]
    assert 0.08 < paint._bitten(logo, cloth_, 0, np.array(BASES[1], np.float32)) < 0.11


def test_the_maker_on_the_shorts_is_in_the_shirts_colour_before_the_accent(tmp_path, monkeypatch):
    wear(monkeypatch, whole=True)
    k, p = shirt(team(tmp_path))
    k.base, k.c1, k.acc = (np.array(c, np.float32) for c in ((8, 40, 140), (240, 240, 240), (214, 24, 165)))
    k.img[:] = k.c1
    _, options = paint._Placer(k, team(tmp_path), p, Logos(tmp_path / "logos"))(MARK, 1950, 1645, 34, 60, rotate=90)
    assert options["color"] == "#08288c"


# ---------------------------------------------------------------- the user's own sponsors


def test_a_users_thin_logo_stays_a_logo(tmp_path, monkeypatch):
    team(tmp_path)
    im = Image.new("RGBA", (600, 160))
    for y in range(0, 160, 16):
        im.paste((255, 255, 255, 255), (0, y, 600, y + 3))
    im.save(tmp_path / "logos" / "mono" / "thin.png")
    _, got = placed(tmp_path, monkeypatch, bands(9), sponsor={"logo": "thin", "own": True}, cover=0.1)
    assert got[0][0][0].size == (600, 147)


def test_a_logo_asked_in_its_colours_keeps_them(tmp_path, monkeypatch):
    team(tmp_path)
    (tmp_path / "logos" / "color").mkdir(exist_ok=True)
    im = Image.new("RGBA", (600, 160))
    ImageDraw.Draw(im).polygon([(0, 159), (300, 0), (599, 159)], fill=(200, 20, 30, 255))
    im.save(tmp_path / "logos" / "color" / "red.png")
    mark = {"logo": "red", "mode": "color"}
    for more, seen in (({}, "white"), ({"keep": True}, "red")):
        for place in ("sponsor", "shorts_sponsor"):
            got = placed(tmp_path, monkeypatch, plain, **{place: mark | more})[1]
            logo = got[0 if place == "sponsor" else -1][0][0].convert("RGB")
            assert (logo.getpixel((300, 100)) == (200, 20, 30)) == (seen == "red")


def test_a_users_logo_below_the_chest_without_one_on_it(tmp_path, monkeypatch):
    wear(monkeypatch, whole=True)
    t = team(tmp_path, second_sponsor=MARK | {"own": True})
    del t["sponsor"], t["maker"]
    k, p = shirt(t)
    (((_, x, y), _),) = paint._marks(k, t, p, Logos(tmp_path / "logos"))
    assert x == 1024 and 1340 < y < 1450
