import copy

import pytest

from flkm.fantasy import corrections, tables

TABLE = {
    "names": {"Telekom of X": "Telekom", "Same": "Same"},
    "swap": {"X": {"Ministry": "Beer", "Office": ["One", "Two"]}},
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


def test_names_and_companies_put_right():
    teams = [team(1, "Telekom of X"), team(2, "Ministry", logo="wd_ministry", mode="mono")]
    teams += [team(i, "Office") for i in (3, 4, 5)] + [
        team(6, "Telekom of X", logo="t"),
        team(7, "Same"),
        team(8, "Ok"),
    ]
    said = corrections.fix_names(teams)
    fronts = [t["sponsor"].get("text") for t in teams]
    assert fronts == ["Telekom", "Beer", "One", "Two", "One", None, "Same", "Ok"]
    assert len(said) == 5 and teams[1]["brand_info"]["sponsor"]["from"] == "corrections"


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


def test_the_apps_own_table_is_whole():
    """every key the docstring explains, and no other; every logo name a file could have"""
    table = tables._app("corrections") if hasattr(tables, "_app") else tables.table("corrections")
    assert set(table) == {
        "names",
        "swap",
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
    assert all(v in (0, 1, 2, 3) for c in table["levels"].values() for v in c.values())
