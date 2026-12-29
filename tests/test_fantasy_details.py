import numpy as np
import pytest
from fake_cloth import team, wear
from PIL import Image

from flkm.fantasy import cloth, details, paint
from flkm.fantasy.marks import Logos
from flkm.fantasy.tables import table

RED, NAVY = np.array([190.0, 20, 35]), np.array([10.0, 14, 40])
ALWAYS = {"label": 1, "cloth_name": 1, "nape": 1, "seams": 1, "flag": 0, "arms": 0}
NEVER = dict.fromkeys(ALWAYS, 0)


@pytest.fixture
def says(monkeypatch):
    """how often each detail is there; a test may change it"""
    now = {"else": dict(ALWAYS)}
    monkeypatch.setitem(table("brands"), "details", now)
    return now


def test_how_often_depends_on_the_country_then_on_its_region(says):
    says |= {"BR": {"nape": 0.1}, "andes": {"nape": 0.2}}
    got = [details.often({"brand_info": i})["nape"] for i in ({"iso": "BR"}, {"iso": "PE", "region": "andes"}, {})]
    assert got == [0.1, 0.2, 1] and details.often({})["label"] == 1


def test_the_figures_of_every_country_are_whole():
    from flkm.fantasy.tables import region_of

    known = table("brands")["details"]
    assert set(known) <= {"else", *region_of(), *region_of().values()} and set(known["else"]) == set(ALWAYS)
    assert all(set(k) <= set(ALWAYS) and all(0 <= v <= 1 for v in k.values()) for k in known.values())


def test_every_design_of_the_shorts_is_on_the_shorts_only(monkeypatch):
    wear(monkeypatch, whole=True)
    on = {n: details.shorts_design(n) for n in details.SHORTS}
    assert not on.pop("").any()
    assert all(m.any() and cloth.ZONE["shorts"][m].all() for m in on.values())
    assert all(m.sum() < 0.4 * cloth.ZONE["shorts"].sum() for m in on.values())


def test_seams_are_a_shade_of_the_cloth_they_cross(monkeypatch):
    wear(monkeypatch, whole=True)
    img = np.full((*cloth.SHIRT.shape, 3), RED, np.float32)
    apart = np.abs(details.sewn(img) - img).sum(-1)
    assert (apart > 0).any() and apart.max() < 80 and (apart > 0).mean() < 0.02


def test_the_word_behind_the_neck():
    r = np.random.default_rng(1)
    word = lambda name, **more: details.nape_word({"name": name} | more, r)  # noqa: E731
    assert word("FK Rudar Test") == "RUDAR TEST" and word("AC FC") == "AC FC"
    assert {word("Heidenheim 1846") for _ in range(20)} == {"1846", "HEIDENHEIM"}
    assert word("Universidad de San Martin", motif={"town": "Lima"}) == "LIMA"
    assert word("Universidad de San Martin", motif={"town": None}) == "UNIVERSIDAD MARTIN"


def test_what_is_behind_the_neck(tmp_path, says):
    t, logos, crest = team(tmp_path), Logos(tmp_path / "logos"), Image.new("RGBA", (90, 90), (200, 20, 30, 255))
    r = np.random.default_rng(2)
    for on in (RED, np.array([240.0] * 3)):
        got = [details.nape(t, r, crest, on, logos) for _ in range(60)]
        assert {next(iter(g)) for g in got} == {"text", "image", "logo"}
    got = [details.nape(t | {"maker": None}, r, crest, RED, logos) for _ in range(60)]
    assert {next(iter(g)) for g in got} == {"text", "image"}
    says["else"] = NEVER
    assert details.nape(t, r, crest, RED, logos) is None


def test_the_label_and_the_cloths_name_are_on_the_two_sides(tmp_path, says):
    t, logos = team(tmp_path, maker={"logo": "bar", "brand": "Puma"}), Logos(tmp_path / "logos")
    sizes = set()
    for seed in range(30):
        (label, x, *size), (name, x2, *_) = details.hem(t, np.random.default_rng(seed), logos, RED)
        assert {x, x2} == set(details.HEM_X) and name["text"] == "DRYCELL"
        sizes.add(tuple(size))
    assert len(sizes) == 3
    r = np.random.default_rng(3)
    ((label, *_),) = details.hem(t | {"maker": {"text": "Bar"}}, r, logos, RED)  # no logo, a cloth without a name
    ((label, *_),) = details.hem(t | {"maker": None}, r, logos, NAVY * 0)
    assert np.asarray(label["image"])[20, 50, :3].mean() > 150  # a light one on black
    says["else"] = NEVER
    assert details.hem(t, r, logos, RED) == []


def test_stars_only_for_the_teams_that_wear_them(monkeypatch):
    monkeypatch.setitem(table("corrections"), "stars", {"gold": {"7": 3}, "silver": {"8": 1}})
    assert [details.stars_of({"id": i}) for i in (7, 8, 9)] == [(3, "gold"), (1, "silver"), None]


def test_stars_that_read_on_the_cloth():
    for on, want in ((NAVY, (214, 172, 62)), ((250, 180, 60), (70, 58, 30))):
        im = details.stars(3, "gold", np.full((20, 100, 3), on, np.float32))
        assert im.size == (316, 96) and im.getpixel((48, 50)) == (*want, 255)


def small(tmp_path, monkeypatch, **more):
    wear(monkeypatch, whole=True)
    from test_fantasy_paint import plain, shirt

    t = team(tmp_path, **more)
    k, p = shirt(t)
    plain(k.img)
    crest = Image.open(t["crest"]).convert("RGBA")
    return paint._small_marks(k, t, p, Logos(tmp_path / "logos"), crest, np.random.default_rng(4))


def test_the_small_marks_of_a_shirt(tmp_path, monkeypatch, says):
    monkeypatch.setitem(table("corrections"), "stars", {"gold": {"7": 2}, "silver": {}})
    got = small(tmp_path, monkeypatch, emblem={"logo": "block", "mode": "color"})
    assert [a[1:] for a, _ in got][-2:] == [(1146, details.STARS_Y), (1024, details.BADGE_Y)]
    assert got[0][0][1:] == (1024, details.NAPE_Y) and got[0][1]["rotate"] == 180
    got = small(tmp_path, monkeypatch, shoulder_sponsor={"logo": "block"})
    assert got[-1][0][1:] == (1146, details.STARS_Y + details.LOWER)
    under_sponsor, over_crest = paint.SHOULDER_Y + 21, paint.CREST_Y + details.LOWER - paint.CREST_H / 2
    assert under_sponsor < got[-1][0][2] - details.STAR / 2 and got[-1][0][2] + details.STAR / 2 < over_crest
    monkeypatch.setitem(table("corrections"), "stars", {"gold": {}, "silver": {}})
    says["else"] = NEVER
    assert small(tmp_path, monkeypatch) == []


def test_all_the_kits_of_a_team_have_the_same_details(tmp_path, monkeypatch, says):
    from flkm.fantasy.run import Run

    wear(monkeypatch, whole=True)
    t, logos, seen = team(tmp_path), Logos(tmp_path / "logos"), []
    monkeypatch.setattr(paint, "_small_marks", lambda *a: seen.append(a[-1].random(4).tolist()) or [])
    sewn = []
    monkeypatch.setattr(details, "sewn", lambda img: sewn.append(1) or img)
    for slot in ("p1", "p2", "g1"):
        paint.compose(Run(), t, slot, logos)
    says["else"] = NEVER
    paint.compose(Run(), t, "p1", logos)
    assert seen[0] == seen[1] == seen[2] and len(sewn) == 3


def test_the_sponsor_on_the_front_of_the_shorts_is_on_the_leg_without_the_number(tmp_path, monkeypatch):
    from test_fantasy_paint import MARK, placed, plain

    from flkm.fantasy import kitfiles

    got = placed(tmp_path, monkeypatch, plain, shorts_sponsor=MARK, shorts_back_sponsor=MARK)[1][-3:]
    assert [(a[1], o["rotate"]) for a, o in got] == [(220, -90), (105, -90), (1942, 90)]
    long = {"text": "Commercial Bank of the Islands", "font": "bahnschrift.ttf"}
    (logo, *_), o = placed(tmp_path, monkeypatch, plain, shorts_sponsor=long)[1][-1]
    assert min(o.get("w", 185), 185) * logo.height / logo.width > 28 and logo.width < 7 * logo.height  # on two lines
    # 0: the wearer's left leg, on the right of the texture
    assert kitfiles.LAYOUT["ShortsNumberSide"] == kitfiles.SHORTS["ShortsNumberSide"] == 0


def test_the_designs_of_the_shorts_leave_the_numbers_room(monkeypatch):
    wear(monkeypatch, whole=True)
    room = (cloth.YS > 1670) & (cloth.XS > 1600) & (cloth.XS < 1960)
    assert not any((details.shorts_design(n) & room).any() for n in details.SHORTS)
