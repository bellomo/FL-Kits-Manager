import numpy as np
import pytest
from fake_cloth import wear
from fake_real import NAVY, RED, WHITE, YELLOW, array, kit, plain, shirt
from PIL import Image, ImageDraw

from flkm.fantasy import coherent
from flkm.fantasy.marks import Logos

TEAM = {"id": 5, "name": "Real Test", "league": "L"}


@pytest.fixture
def make(tmp_path, monkeypatch):
    """team_of with these shirts and corrections"""
    wear(monkeypatch, whole=True)
    logos = tmp_path / "logos"

    def run(hand=None, todo=("p3", "g1"), **shirts):
        for s, im in shirts.items():
            kit(tmp_path / "team", 5, s, im)
        return coherent.team_of(TEAM, tmp_path / "team", list(todo), hand or {}, Logos(logos), logos)

    run.logos = logos
    return run


def clean_logo(folder, name, points):
    im = Image.new("RGBA", (400, 200))
    ImageDraw.Draw(im).polygon(points, fill="white")
    for kind in ("mono", "color"):
        (folder / kind).mkdir(parents=True, exist_ok=True)
        im.save(folder / kind / f"{name}.png")


TRIANGLE = [(0, 199), (228, 0), (399, 199)]  # as shirt() prints it


def test_a_team_from_its_real_shirts(make):
    clean_logo(make.logos, "puma", TRIANGLE)
    t = make(p1=shirt(), p2=shirt(plain(NAVY)))
    assert t["todo"] == ["p3", "g1"] and set(t["plans"]) == {"p1", "p2"}
    assert np.abs(t["plans"]["p1"]["base"] - RED).max() < 12 and np.abs(t["plans"]["p2"]["base"] - NAVY).max() < 12
    assert set(t["plans"]["p1"]) == {"base", "c1", "recipe", "shorts", "socks"}
    assert t["sponsor"] == {"logo": "rm_5_sponsor_p1", "mode": "mono", "box": t["sponsor"]["box"]}
    assert abs(t["sponsor"]["box"][2] - 1320) < 6 and t["back_sponsor"]["logo"] == "rm_5_back_p1"
    assert t["maker"] == {"logo": "puma", "text": "Puma", "brand": "Puma"}
    assert (make.logos / "color" / "rm_5_sponsor_p1.png").is_file()


def test_a_maker_named_by_hand_is_never_guessed(make):
    """its logo is not in the folder of the work: the mark cut from the real shirt, not the maker it looks like"""
    clean_logo(make.logos, "puma", TRIANGLE)
    t = make({"logo": "kappa"}, p1=shirt(), p2=shirt(plain(NAVY)))
    assert t["maker"] == {"logo": "rm_5_maker", "text": "", "brand": None}
    assert (make.logos / "mono" / "rm_5_maker.png").is_file()


def test_a_team_without_real_shirts(make):
    assert make() is None


def test_marks_in_colours_have_a_version_for_each_shirt(make):
    def two(ground):
        im = shirt(ground, sponsor=None, back=None, maker=False)
        ImageDraw.Draw(im).rectangle((880, 1290, 1000, 1350), fill=YELLOW)
        ImageDraw.Draw(im).ellipse((1030, 1290, 1160, 1350), fill=WHITE)
        return im

    t = make(p1=two(plain()), p2=two(plain(NAVY)))
    assert t["sponsor"]["mode"] == "color" and len(t["sponsor"]["variants"]) == 2
    assert "maker" not in t and "back_sponsor" not in t
    t = make({"mono": 1}, p1=two(plain()))
    assert t["sponsor"]["mode"] == "mono"


def test_no_sponsor_as_on_the_real_shirt(make):
    t = make({"none": 1, "noback": 1, "logo": "-"}, p1=shirt())
    assert not {"sponsor", "back_sponsor", "maker"} & set(t)
    assert "sponsor" not in make(p1=shirt(sponsor=None))


def test_the_makers_mark_read_by_eye_or_as_it_was_cut(make):
    clean_logo(make.logos, "umbro", [(0, 0), (399, 0), (0, 199)])
    assert make({"logo": "umbro"}, p1=shirt())["maker"] == {"logo": "umbro", "text": "", "brand": "Umbro"}
    t = make(p1=shirt(), p2=shirt(plain(NAVY)))
    assert t["maker"] == {"logo": "rm_5_maker", "text": "", "brand": None}
    assert make({"maker": "p2"}, p1=shirt())["maker"]["logo"] == "rm_5_maker"


RECT = [5, 7, 45, 20]


def test_a_true_logo_or_letters_in_the_place_read_by_eye(make):
    clean_logo(make.logos, "good", TRIANGLE)
    t = make({"same": "good", "rect": RECT, "ink": "w"}, p1=shirt())
    assert t["sponsor"] == {"logo": "good", "mode": "color", "variants": ["good"], "box": [400, 130, 1325]}
    t = make({"same": ["none", "good"], "one": 1, "rect": RECT, "ink": "w", "y": 1400}, p1=shirt())
    assert t["sponsor"] == {"logo": "good", "mode": "mono", "box": [400, 130, 1400]}
    t = make({"text": "TEST", "rect": RECT, "ink": "w"}, p1=shirt())
    assert t["sponsor"]["text"] == "TEST" and t["brand_info"]["sponsor"]["name"] == "TEST"
    t = make({"same": "none", "rect": RECT, "ink": "w"}, p1=shirt())
    assert t["sponsor"]["logo"] == "rm_5_sponsor_p1"  # the file is not there: the cut stays


def test_what_is_hardly_a_sponsor_is_left_out():
    mark = {"score": 0.69, "rough": 0.69, "stray": 0, "im": Image.new("RGBA", (9, 9)), "one": False}
    assert coherent._mark_of({"p1": mark}, "sponsor", {}, 5, None) is None


def test_the_shirt_chosen_by_eye(make):
    t = make({"box": "p2"}, p1=shirt(), p2=shirt(plain(NAVY)))
    assert t["sponsor"]["logo"] == "rm_5_sponsor_p2"


def test_the_colours_of_a_club():
    red, white = np.array(RED, float), np.array(WHITE, float)
    got = coherent._club_colours({"p1": {"colours": [red]}, "p2": {"colours": [red + 5, white]}})
    assert (
        list(got) == ["primary", "secondary", "accent"] and got["primary"] == "#be1923" and got["accent"] == "#f5f5f5"
    )


def test_main_colours(monkeypatch):
    wear(monkeypatch, whole=True)
    a = array(plain())
    a[:, 1000:1100] = WHITE
    a[1300:1310] = NAVY  # a line: too little to count
    got = coherent.main_colours(a)
    assert len(got) == 2 and np.abs(got[0] - RED).max() < 2
    assert coherent.main_colours(a * 0)[0].tolist() == [0, 0, 0]


def test_a_shirt_the_team_has_not_got_counts_as_its_first(make):
    t = make(todo=["g1"], p1=shirt())
    assert t["plans"]["p3"] is t["plans"]["p1"] is t["plans"]["p2"]


def test_the_design_of_a_missing_shirt_chosen_by_hand(make):
    assert make({"kits": {"p3": {"recipe": "tone_all"}}}, p1=shirt())["kits"] == {"p3": {"recipe": "tone_all"}}
    assert "kits" not in make(p1=shirt())
