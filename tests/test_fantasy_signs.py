import numpy as np
import pytest
from fake_cloth import wear
from PIL import Image, ImageDraw
from scipy import ndimage

from flkm.fantasy import cloth, signs
from flkm.fantasy.tables import table

RED, WHITE, BLUE = [200.0, 0.0, 0.0], [255.0, 255.0, 255.0], [0.0, 0.0, 200.0]


class Logos:
    """every logo is there, or none"""

    def __init__(self, there=True):
        self.there = there

    def file(self, name):
        return name if self.there else None


def kits(maker, slot="p1", logos=None, n=60):
    maker = {"brand": maker, "logo": table("brands")["makers"][maker].get("logo")}
    return [signs.worn(np.random.default_rng(i), maker, slot, logos or Logos()) for i in range(n)]


def flat(monkeypatch, sign):
    """the made-up shoulders are flat: this sign in their middle"""
    monkeypatch.setitem(cloth.__dict__, "ZMID", np.full_like(cloth.ZMID, -signs.FORWARD.get(sign, 0)))


def painted(monkeypatch, draw, *a):
    """the texels a sign colours"""
    wear(monkeypatch, whole=True)
    if a[0] == "arms":
        flat(monkeypatch, a[1])
    if a[0] == "cuffs":  # the made-up sleeves are longer
        monkeypatch.setitem(cloth.__dict__, "AX", cloth.AX - 0.05)
    img = np.full((2048, 2048, 3), WHITE, np.float32)
    draw(img, *a)
    return (img != 255).any(-1)


def test_three_stripes_and_three_rings_are_only_adidas():
    for name in table("brands")["makers"]:
        got = kits(name)
        stripes = {w["shorts"] == "stripes" or ("arms", "stripes") in w["shirt"] for w in got}
        rings = {w["socks"] == "rings" for w in got}
        assert (True in stripes, True in rings) == (name == "adidas", name == "adidas"), name
    assert all(w["shirt"] == [("arms", "stripes")] for w in kits("adidas"))


def test_each_maker_has_its_own_signs():
    assert {s for w in kits("Puma") for s in w["shirt"]} == {("arms", "high")}
    assert all(w["shorts"] == w["socks"] == "chevrons" for w in kits("Hummel"))
    assert {s for w in kits("Hummel") for s in w["shirt"]} == {("arms", "chevrons"), ("sides", "chevrons")}
    assert any(w["shirt"] == [("arms", "logo"), ("sides", "band")] for w in kits("Kappa"))
    umbro = [w["shirt"] for w in kits("Umbro")]
    assert {str(s) for s in umbro} == {"[]", "[('cuffs', 'diamonds')]"} and umbro.count([]) > 30  # plain shoulders
    kappa = [w["shirt"] for w in kits("Kappa")]
    assert sum(("arms", "logo") in s for s in kappa) > 2 * sum(("arms", "row") in s for s in kappa) > 0
    assert any(w["shirt"] == [("arms", "logo")] for w in kits("Mizuno"))
    assert {w["small"] for w in kits("Jako")} == {"mk_jako_sign"}
    assert all(not w["shirt"] for w in kits("Nike"))
    assert {w["small"] for w in kits("Givova")} == {"mk_givova_sign"}


def test_the_trefoil_only_on_away_and_third_shirts_and_not_always():
    assert {w["logo"] for w in kits("adidas")} == {w["logo"] for w in kits("adidas", "g1")} == {"mk_adidas"}
    assert {w["logo"] for w in kits("adidas", "p3")} == {"mk_adidas", "mk_adidas_trefoil"}


def test_a_mark_whose_picture_is_not_there_is_not_worn():
    assert all(not w["shirt"] and w["small"] is None for w in kits("Puma", logos=Logos(False)))
    assert {w["logo"] for w in kits("adidas", "p2", Logos(False))} == {"mk_adidas"}


@pytest.mark.parametrize("maker", [None, {}, {"logo": "bar", "style": "stripes3"}, {"brand": None, "logo": "bar"}])
def test_an_unknown_maker_or_a_team_prepared_before_has_no_signs(maker):
    got = signs.worn(np.random.default_rng(1), maker, "p2", Logos())
    logo = (maker or {}).get("logo")
    assert got == {"shirt": [], "shorts": "", "socks": "", "small": logo, "logo": logo}


@pytest.mark.parametrize("sign", ["stripes", "chevrons", "dashes", "dots"])
def test_a_sign_on_the_shoulders_is_on_both_and_only_there(monkeypatch, sign):
    on = painted(monkeypatch, signs.on_shirt, "arms", sign, RED, WHITE)
    assert (on & (cloth.X > 0)).any() and (on & (cloth.X < 0)).any()
    assert not (on & ~(cloth.SHIRT & cloth.SHOULDER)).any()


def test_the_stripes_stop_before_the_cuff(monkeypatch):
    on = painted(monkeypatch, signs.on_shirt, "arms", "stripes", RED, WHITE)
    assert cloth.AX[on].max() <= signs.SLEEVE_END


def _ridge(monkeypatch, sign, mark=None):
    """(metres off the shoulders' ridge, towards the front, metres from the neck) of the texels of a sign, one side"""
    wear(monkeypatch, whole=True)
    monkeypatch.setitem(cloth.__dict__, "ZMID", np.zeros_like(cloth.ZMID))
    img = np.full((2048, 2048, 3), WHITE, np.float32)
    signs.on_shirt(img, "arms", sign, RED, WHITE, mark)
    on = (img[..., 1] < 128) & (cloth.X > 0)
    return cloth.Z[on], cloth.AX[on]


def test_the_three_stripes_are_as_wide_and_as_far_apart_as_on_real_shirts(monkeypatch):
    off, _ = _ridge(monkeypatch, "stripes")
    off = np.unique(off.round(5))
    first, *others = np.split(off, np.flatnonzero(np.diff(off) > 0.004) + 1)
    assert len(others) == 2
    middles = [s.mean() for s in (first, *others)]
    assert np.diff(middles) == pytest.approx([0.0245, 0.0245], abs=0.001) and middles[1] == pytest.approx(
        0.009, abs=0.001
    )
    assert np.ptp(first) == pytest.approx(0.013, abs=0.0015)


@pytest.mark.parametrize(("sign", "along"), [("high", 0.17), ("logo", 0.235)])
def test_the_makers_mark_is_astride_the_ridge_and_wide(monkeypatch, sign, along):
    off, away = _ridge(monkeypatch, sign, Image.new("RGBA", (120, 60), "white"))
    assert abs(off.mean()) < 0.002 and 0.045 < np.ptp(off) < 0.07
    assert away.mean() == pytest.approx(along, abs=0.003)


@pytest.mark.parametrize("sign", ["row", "band", "dashes"])
def test_a_long_row_stops_before_the_sponsor_of_the_sleeve(monkeypatch, sign):
    wear(monkeypatch, whole=True)
    flat(monkeypatch, sign)
    img = np.full((2048, 2048, 3), WHITE, np.float32)
    mark = Image.new("RGBA", (60, 60), "white")
    signs.on_shirt(img, "arms", sign, RED, WHITE, mark, last=signs.SLEEVE_END)
    on = (img[..., 1] < 128) & (cloth.X > 0)
    assert on.any() and cloth.AX[on].max() <= signs.SLEEVE_END + 0.001


def test_three_chevrons_on_each_shoulder(monkeypatch):
    wear(monkeypatch, whole=True)
    flat(monkeypatch, "chevrons")
    img = np.full((2048, 2048, 3), WHITE, np.float32)
    signs.on_shirt(img, "arms", "chevrons", RED, WHITE)
    on = (img[..., 1] < 128) & (cloth.X > 0) & (np.abs(cloth.Z) < 0.002)
    away = np.unique(cloth.AX[on].round(4))
    assert (np.diff(away) > 0.01).sum() == 2 and away.max() < 0.24


@pytest.mark.parametrize("sign", ["chevrons", "dashes"])
def test_a_sign_down_the_sides_stays_under_the_arms(monkeypatch, sign):
    wear(monkeypatch, whole=True)
    monkeypatch.setitem(cloth.__dict__, "Y", cloth.Y - 0.25)  # the made-up body has its side seam higher
    img = np.full((2048, 2048, 3), WHITE, np.float32)
    signs.on_shirt(img, "sides", sign, RED, WHITE)
    on = (img != 255).any(-1)
    assert on.any() and cloth.Y[on].max() < 1.34 and cloth.SHIRT[on].all()


@pytest.mark.parametrize(("sign", "least", "most"), [("logo", 1, 1), ("high", 1, 1), ("row", 3, 9), ("band", 3, 12)])
def test_marks_on_the_shoulders_one_or_a_row_or_on_a_band(monkeypatch, sign, least, most):
    wear(monkeypatch, whole=True)
    flat(monkeypatch, sign)
    img = np.full((2048, 2048, 3), WHITE, np.float32)
    signs.on_shirt(img, "arms", sign, RED, BLUE, Image.new("RGBA", (60, 60), "white"))
    colour = BLUE if sign == "band" else RED
    here = (np.abs(img - colour).max(-1) < 60) & (cloth.X > 0)
    assert least <= ndimage.label(here)[1] <= most
    assert (np.abs(img - RED).max(-1) < 60).any()


@pytest.mark.parametrize("sign", ["stripes", "dashes", "chevrons", "hem"])
def test_signs_of_the_shorts(monkeypatch, sign):
    on = painted(monkeypatch, signs.on_shorts, sign, RED)
    assert on.any() and cloth.ZONE["shorts"][on].all()


@pytest.mark.parametrize("sign", ["rings", "ring", "diamonds", "chevrons"])
def test_signs_of_the_socks(monkeypatch, sign):
    on = painted(monkeypatch, signs.on_socks, sign, RED)
    assert on.any() and cloth.ZONE["socks"][on].all()
    runs = {"rings": 3, "ring": 1, "chevrons": 2}.get(sign)
    if runs:
        column = on[:, signs.SHIN[0]].astype(int)
        assert (np.diff(column) == 1).sum() == runs


def test_the_colour_of_a_sign_reads_on_all_the_cloth_under_it(monkeypatch):
    wear(monkeypatch, whole=True)
    flat(monkeypatch, "stripes")
    img = np.full((2048, 2048, 3), WHITE, np.float32)
    img[cloth.AX < 0.2] = BLUE  # shoulders of two colours, and a third free
    colour = signs.readable(img, [("arms", "stripes")], [np.array(WHITE), np.array(RED), np.array(BLUE)])
    assert colour.tolist() == RED
    faint = np.array([60.0, 60, 255])  # it reads a little on both, white well on the most of it
    img[:] = BLUE
    img[cloth.AX > 0.24] = WHITE
    assert signs.readable(img, [("arms", "row")], [faint, np.array(WHITE)]).tolist() == WHITE
    # neither of the two reads everywhere: the one that reads on most of it; on the sides, what is there counts
    img[:] = BLUE
    img[cloth.AX > 0.24] = WHITE
    assert signs.readable(img, [("arms", "row")], [np.array(BLUE), np.array(WHITE)]).tolist() == WHITE
    img[:] = WHITE
    monkeypatch.setitem(cloth.__dict__, "Y", cloth.Y - 0.25)  # the made-up body has its side seam higher
    assert signs.readable(img, [("sides", "band")], [np.array(WHITE), np.array(BLUE)]).tolist() == BLUE


def test_a_sign_is_black_or_white_when_no_colour_of_the_team_reads(monkeypatch):
    wear(monkeypatch, whole=True)
    img = np.full((2048, 2048, 3), WHITE, np.float32)
    assert signs.readable(img, [("arms", "row")], [np.array(WHITE), np.array([250.0, 250, 240])]).max() < 40


def _discs(monkeypatch, mark):
    """the pieces of Jako's sign on the front half of one shoulder, from the neck outwards"""
    wear(monkeypatch, whole=True)
    flat(monkeypatch, "dots")
    img = np.full((2048, 2048, 3), WHITE, np.float32)
    signs.on_shirt(img, "arms", "dots", RED, WHITE, mark)
    here = (img[..., 1] < 200) & (cloth.X > 0)
    pieces, n = ndimage.label(here)
    order = np.argsort(ndimage.mean(cloth.AX, pieces, range(1, n + 1)))
    return img, [pieces == i + 1 for i in order]


def test_jakos_six_discs_get_smaller_away_from_the_neck(monkeypatch):
    img, discs = _discs(monkeypatch, None)
    sizes = [d.sum() for d in discs]
    assert len(sizes) == 6 and sizes == sorted(sizes, reverse=True) and sizes[0] > 2.5 * sizes[-1]
    assert img[discs[0]].min(0).tolist() == RED and 40 < img[discs[1]][:, 1].min() < 160  # the others are paler


def test_the_first_disc_has_the_makers_sign_cut_out_of_it(monkeypatch):
    sign = Image.new("RGBA", (200, 200))
    d = ImageDraw.Draw(sign)
    d.ellipse((0, 0, 199, 199), outline="white", width=8)
    d.rectangle((70, 70, 130, 130), fill="white")
    whole = _discs(monkeypatch, None)[1][0]
    img, _ = _discs(monkeypatch, sign)
    first = img[whole]
    assert 0.05 < (first[:, 1] > 200).mean() < 0.3 and (first[:, 1] < 40).mean() > 0.6


def test_diamonds_round_the_end_of_both_sleeves(monkeypatch):
    on = painted(monkeypatch, signs.on_shirt, "cuffs", "diamonds", RED, WHITE)
    assert (on & (cloth.X > 0)).any() and (on & (cloth.X < 0)).any()
    assert cloth.SLEEVE[on].all() and not (on & cloth.ZONE["cuff"]).any()
