import copy

import pytest

from flkm.fantasy import corrections, tables

TABLE = {
    "names": {"Telekom of X": "Telekom", "Same": "Same"},
    "logos": {"Beer": {"file": "Beer.svg"}, "Cola": {"file": "Cola.svg", "mode": "color"}},
    "teams": {"3": {"tradition": "stripes"}},
    "coherent": {"9": {"none": 1}},
}


@pytest.fixture(autouse=True)
def table(monkeypatch):
    monkeypatch.setattr(corrections, "table", lambda name: TABLE)


def team(i, front, **mark):
    info = {"sponsor": {"name": front, "q": "Q1", "from": "town"}}
    return {"id": i, "name": f"T{i}", "country": "X", "sponsor": mark or {"text": front}, "brand_info": info}


def test_names_put_right():
    teams = [team(1, "Telekom of X"), team(6, "Telekom of X", logo="t"), team(7, "Same"), team(8, "Ok")]
    said = corrections.fix_names(teams)
    fronts = [t["sponsor"].get("text") for t in teams]
    assert fronts == ["Telekom", None, "Same", "Ok"] and said == ["1 T1: sponsor Telekom of X -> Telekom"]


def test_true_logos_in_place_of_letters():
    teams = [team(1, "a", text="Beer"), team(2, "b", text="Cola"), team(3, "c", text="Other")]
    corrections.true_logos(teams, lambda name, title: (name, "mono"))
    assert teams[0]["sponsor"] == {"logo": "real_beer", "mode": "mono"} and teams[1]["sponsor"]["mode"] == "color"
    assert teams[2]["sponsor"] == {"text": "Other"} and teams[0]["brand_info"]["sponsor"]["name"] == "Beer"
    was = copy.deepcopy(teams[2:] + [team(4, "a", text="Beer")])
    now = copy.deepcopy(was)
    corrections.true_logos(now, lambda name, title: None)  # it does not come: the letters stay
    assert now == was


def test_choices_for_one_team():
    teams = [team(3, "a"), team(4, "a")]
    corrections.by_team(teams)
    assert teams[0]["tradition"] == "stripes" and "tradition" not in teams[1]
    assert corrections.coherent(9) == {"none": 1} and corrections.coherent(8) == {}


def test_a_team_can_be_given_none(monkeypatch):
    fixed = {"sponsor": None, "back_sponsor": {"text": "ACME"}, "motif": None}
    monkeypatch.setitem(TABLE["teams"], "3", fixed)
    t = team(3, "a") | {"back_sponsor": {"logo": "x"}, "motif": {"kind": "castle"}}
    t["brand_info"]["back_sponsor"] = {"name": "X"}
    corrections.by_team([t])
    assert "sponsor" not in t and "motif" not in t and t["back_sponsor"] == {"text": "ACME"}
    assert t["brand_info"] == {}  # the companies whose place they take


def test_the_apps_own_table_is_whole():
    """every key the docstring explains, and no other; every logo name a file could have"""
    table = tables._app("corrections") if hasattr(tables, "_app") else tables.table("corrections")
    assert set(table) == {
        "stars",
        "names",
        "no_sponsor",
        "logos",
        "levels",
        "teams",
        "real_shirts",
        "generic_shirts",
        "coherent",
        "no_logo",
        "in_colour",
    }
    keys = {k for t in table["coherent"].values() for k in t}
    explained = corrections.__doc__.split("coherent        ")[1]
    assert all(k in explained for k in keys)
    written = {k for t in table["teams"].values() for k in t}
    assert not written & set(
        corrections.MARKS
    )  # it would cover the logo found, unseen by the rule on repeated companies
    assert all(v in (0, 1, 2, 3) for c in table["levels"].values() for v in c.values())


def test_the_apps_own_cuts_can_be_made():
    """a rectangle read by eye says its ink too, or nothing can be cut; marks put right on the shirts seen wrong"""
    own = tables._read("corrections")["coherent"]
    assert [t for t, hand in own.items() if "rect" in hand and "ink" not in hand] == []
    assert own["74105"]["logo"] == "kappa"  # adidas before
    assert own["74199"]["noback"]  # upside down
    assert own["74587"]["sponsor"] == "p1"  # the away shirt's came with the arrows round it
