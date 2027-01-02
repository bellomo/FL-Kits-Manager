from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw

from flkm.fantasy import brands
from flkm.fantasy.brands import Chooser
from flkm.fantasy.sponsorfolder import SponsorFolder
from flkm.fantasy.tables import table
from flkm.fantasy.web import WebError
from test_fantasy_logofiles import word
from test_fantasy_sponsorfolder import logo as sponsorfolder_logo


def company(name, links=5, labels="business", logo=None, coord=None, emp=None):
    return {
        "q": "Q" + str(sum(map(ord, name))) + name[:1],
        "name": name,
        "logo": logo,
        "emp": emp,
        "coord": coord,
        "links": links,
        "labels": labels,
    }


class Market:
    """a made-up web: some companies in each country"""

    def __init__(self, companies=None, places=(), broken=()):
        self.all, self.towns, self.broken, self.found = companies or {}, places, broken, {}
        self.missed, self.ahead = {}, set()

    def together(self, *lists):
        self.ahead |= set(lists)

    def optional(self, ask, iso):
        return ask(iso)

    def companies(self, iso):
        return self.all.get(iso, [])

    def clubs(self, iso):
        return []

    def places(self, iso):
        return self.towns

    def countries(self):
        return {"RS": {"name": "Serbia"}, "ML": {"name": "Mali"}}

    def iso_of(self, name):
        return {"Serbia": "RS", "Mali": "ML", "North": "KP", "Saudi": "SA", "The Northern Republic": "KP"}.get(name)

    def by_name(self, name):
        if name in self.broken:
            raise WebError("no")
        return company(name, 40, "beer brewery" if "Heineken" in name else "business", logo=f"{name}.svg")

    def find_logos(self, names):
        return {}

    def look_ahead(self, names):
        """nothing to know before"""

    def picture(self, title):
        if "bad" in title:
            return b"not a picture"
        if "tiny" in title:
            return _png(Image.new("RGBA", (30, 30), "red"))
        return _png(word())


def tables_as_they_are():
    import json
    from importlib.resources import files

    return json.loads((files("flkm.fantasy") / "data" / "brands.json").read_text(encoding="utf-8"))


def _png(im):
    import io

    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


SERBIA = [
    company(f"{n} {k}", 30 - i, k, coord=(44.8, 20.4) if i % 3 else None, emp=9000 if i % 5 == 0 else None)
    for i, (n, k) in enumerate(
        (n, k)
        for n in ("Alfa", "Beta", "Gama", "Delta")
        for k in ("bank", "telecommunications", "insurance company", "supermarket", "airline", "food manufacturer")
    )
]


def foods(iso, n=30):
    return [company(f"{iso} {i}", 40, "food") | {"q": f"Q{iso}{i}"} for i in range(n)]


BELGRADE = [("beograd", 1.6e6, 44.8, 20.4)]


def teams(n=12, country="Serbia", league="Super League", first=1, name="Beograd"):
    return [
        {
            "id": first + i,
            "name": f"{name} {'ABCDEFGHIJKLMNOPQRSTUVWXYZ'[i % 26]}",
            "league": league,
            "country": country,
        }
        for i in range(n)
    ]


@pytest.fixture(autouse=True)
def places(monkeypatch):
    """where the teams have sponsors besides the chest: under the number, as before; a test may change it"""
    now = {"front": {"1": 1}, "shoulder": 0, "back": {"back_sponsor": 1}, "sleeve": 0, "shorts": {"": 1}}
    monkeypatch.setitem(table("brands"), "places", {"else": now})
    return now


def choose(tmp_path, web, ts):
    return Chooser(web, tmp_path / "logos", lambda s: None).choose(ts)


def test_what_is_no_company():
    """seen on shirts: a car model, a shop of a novel, a consumers' association"""
    labels = (
        "automotive industry|car model",
        "shop in the Harry Potter universe",
        "brewing industry|consumer organization",
    )
    assert not any(brands._brand({"name": "X", "labels": n}) for n in (*labels, "business|nonprofit organization"))
    assert not brands._brand({"name": "X", "labels": "company|offshore company|front organization"})
    assert brands._brand({"name": "X", "labels": "automotive industry|business"})
    names = (
        "KB INDELA",
        "Forges de Zeebrugge",
        "Taiwan Tobacco and Liquor Corporation",
        "Caisse nationale des assurances",
    )
    assert not any(brands._brand({"name": n, "labels": "enterprise|business"}) for n in names)


def test_every_team_has_a_maker_and_two_sponsors_of_its_own(tmp_path):
    got = choose(tmp_path, Market({"RS": SERBIA}, BELGRADE), teams())
    fronts = [g["brand_info"]["sponsor"]["name"] for g in got.values()]
    assert len(got) == 12 and len(set(fronts)) >= 10
    for g in got.values():
        info = g["brand_info"]
        assert g["maker"]["text"] and info["sponsor"]["q"] != info["back_sponsor"]["q"]
        assert info["town"] == "beograd" and info["tier"] == 0


def test_the_same_teams_get_the_same(tmp_path):
    web = Market({"RS": SERBIA}, BELGRADE)
    assert choose(tmp_path, web, teams()) == choose(tmp_path, web, teams())


def test_famous_sponsors_for_the_top_league(tmp_path):
    ts = teams(8) + teams(8, league="Zone League West", first=50)
    got = choose(tmp_path, Market({"RS": [c | {"logo": "good.svg"} for c in SERBIA]}, BELGRADE), ts)
    fame = {c["name"]: c["links"] for c in SERBIA}

    def mean(ids):
        seen = [fame.get(got[i]["brand_info"]["sponsor"]["name"], 0) for i in ids]
        return sum(seen) / len(seen)

    assert mean(range(1, 9)) > mean(range(50, 58))


def test_a_poor_country_is_helped_by_its_region_and_the_continent(tmp_path):
    from flkm.fantasy.tables import region_of, table

    region = region_of()["ML"]
    other = next(i for i in table("brands")["regions"][region].split() if i != "ML")
    near = [company(f"Near {i}", 20, "food") for i in range(5)] + [company("Radio Next", 20, "television")]
    got = choose(tmp_path, Market({other: near}, broken=("MTN",)), teams(6, "Mali", name="Club"))
    where = {g["brand_info"][s]["from"] for g in got.values() for s in ("sponsor", "back_sponsor")}
    assert where & {"region", "multinational"} and not where & {"town"}
    assert not any(g["brand_info"]["sponsor"]["name"] == "Radio Next" for g in got.values())
    assert any("logo" in g["sponsor"] for g in got.values())


def test_a_country_with_companies_enough_asks_for_no_other(tmp_path):
    rich = [company(f"Firm {i}", 9, "food", logo=f"{i}.svg") for i in range(24)]
    web = Market({"RS": rich})
    where = {w for _, _, w, _ in Chooser(web, tmp_path).pool("RS", None, 1)}
    assert where == {"country"} and not web.ahead


def test_the_companies_of_the_neighbours_are_asked_together(tmp_path):
    from flkm.fantasy.tables import region_of, table

    web = Market()
    Chooser(web, tmp_path).pool("ML", None, 1)
    near = set(table("brands")["regions"][region_of()["ML"]].split())
    assert web.ahead >= {("companies", i) for i in near - {"ML", "IL"}}


def test_multinationals_that_the_web_does_not_know(tmp_path):
    from flkm.fantasy.tables import table

    every = [n for names in table("brands")["multinationals"].values() for n in names]
    assert Chooser(Market(broken=every), tmp_path).pool("RS", None, 1) == []


def test_shops_of_the_town_for_the_low_leagues(tmp_path):
    ts = teams(26, league="Zone League West", name="Vranje")
    got = choose(tmp_path, Market({"RS": SERBIA[:5], "HR": foods("HR")}, [("vranje", 30000, 44.1, 22.1)]), ts)
    shops = [g for g in got.values() if g["brand_info"]["sponsor"]["from"] == "shop"]
    assert shops and all("Vranje" in g["brand_info"]["sponsor"]["name"] for g in shops)
    assert all((tmp_path / "logos" / "mono" / f"{g['sponsor']['logo']}.png").is_file() for g in shops)
    assert {g["sponsor"]["mode"] for g in shops} == {"mono"}  # the name is cut out of it: in any colour it reads
    long = [("konstantinovka grad", 5, 1, 1)]
    got = choose(tmp_path, Market({"RS": SERBIA[:5]}, long), teams(3, name="Konstantinovka Grad"))
    assert not any(g["brand_info"]["sponsor"]["from"] == "shop" for g in got.values())


def test_no_company_of_israel_on_its_neighbours_shirts_nor_the_other_way(tmp_path):
    near = {"IL": [company("Dairy One", 40, "food")], "LB": [company("Dairy Two", 40, "food")]}
    names = {
        iso: {c["name"] for c, _, where, _ in Chooser(Market(near), tmp_path).pool(iso, None, 0) if where == "region"}
        for iso in ("SY", "IL")
    }
    assert names == {"SY": {"Dairy Two"}, "IL": set()}


def test_a_shop_writes_its_town_with_the_accents(tmp_path):
    ts = teams(26, league="Zone League West", name="SpVgg Čačak")
    got = choose(tmp_path, Market({"RS": SERBIA[:5], "HR": foods("HR")}, [("cacak", 30000, 44.1, 22.1)]), ts)
    shops = [g for g in got.values() if g["brand_info"]["sponsor"]["from"] == "shop"]
    assert shops and all("Čačak" in g["brand_info"]["sponsor"]["name"] for g in shops)


def test_nothing_foreign_in_north_korea_and_no_beer_where_it_is_forbidden(tmp_path):
    north = {"KP": [company("Air Koryo", 20, "airline")]}
    got = choose(tmp_path, Market(north), teams(1, "North"))[1]
    assert got["brand_info"]["sponsor"]["name"] == "Air Koryo"
    dry = {
        "SA": [
            company("Gulf Beer", 90, "brewery"),
            company("Best Bet Co", 90, "business"),
            company("Gulf Foods", 1, "food"),
        ]
    }
    pool = Chooser(Market(dry), tmp_path).pool("SA", None, 0)
    names = [c["name"] for c, *_ in pool]
    assert "Gulf Foods" in names and not {"Gulf Beer", "Best Bet Co", "Heineken"} & set(names)


def test_no_sponsor_at_all_when_there_is_no_company(tmp_path):
    t = teams(1, "The Northern Republic", name="X")
    assert "sponsor" not in choose(tmp_path, Market(), t)[1]


def test_what_is_no_sponsor():
    bad = [
        company("Ministry of Mines"),
        company("Q123"),
        company(""),
        company("bridge over it"),
        company("Partizan", labels="football club"),
        company("Nike X", labels="sportswear"),
        company("Thing", labels=""),
    ]
    assert not [c["name"] for c in bad if brands._suits(c, brands._kind(c), "country", "RS")]
    air = company("Air Vista airline", labels="")  # its own name says what it does
    assert brands._kind(air) == "airline" and brands._suits(air, "airline", "country", "RS")
    assert not brands._suits(company("A Company With A Very Long Name", labels="food"), "food", "region", "RS")


def test_logos_that_cannot_be_used_are_refused_once(tmp_path):
    said = []
    ch = Chooser(Market(), tmp_path / "logos", said.append)
    assert ch.logo(company("Good", logo="good.svg")) == "wd_good" == ch.logo(company("Good", logo="good.svg"))
    assert ch.logo(company("None")) is None
    for bad in ("bad", "tiny"):
        assert ch.logo(company(bad, logo=f"{bad}.svg")) is None and ch.logo(company(bad, logo=f"{bad}.svg")) is None
    assert len(said) == 1


def no_multinationals():
    from flkm.fantasy.tables import table

    return [n for names in table("brands")["multinationals"].values() for n in names]


def numbered(firms):
    """with the kind of Q numbers Wikidata has"""
    return [c | {"q": f"Q{i}"} for i, c in enumerate(firms)]


def rich(**logos):
    """enough companies that no other country's are asked for"""
    return [c | {"q": f"Q{i}", "logo": logos.get(c["name"].split()[0])} for i, c in enumerate(SERBIA)]


def test_a_logo_wikidata_does_not_have_is_looked_for(tmp_path, monkeypatch):
    """the company stays the one drawn"""
    plain = choose(tmp_path, Market({"RS": rich()}, BELGRADE, no_multinationals()), teams(1))[1]
    monkeypatch.setattr(Market, "find_logos", lambda self, names: dict.fromkeys(names, "good.svg"))
    got = choose(tmp_path, Market({"RS": rich()}, BELGRADE, no_multinationals()), teams(1))[1]
    name = got["brand_info"]["sponsor"]["name"]
    assert got["brand_info"]["sponsor"] == plain["brand_info"]["sponsor"] and "text" in plain["sponsor"]
    assert got["sponsor"] == {"logo": "wp_" + brands.slug(name), "mode": "mono"}


@pytest.mark.parametrize("bad", [None, "bad.svg"])
def test_a_company_without_a_logo_gives_way_to_the_next(tmp_path, monkeypatch, bad):
    asked = []

    def find(self, names):
        asked.append(list(names))
        return {n: "good.svg" if n.startswith("Gama") else bad for n in names}

    monkeypatch.setattr(Market, "find_logos", find)
    monkeypatch.setattr(brands, "TRIES", 24)
    got = choose(tmp_path, Market({"RS": rich()}, BELGRADE, no_multinationals()), teams(1))[1]
    assert all(got["brand_info"][k]["name"].startswith("Gama") for k in ("sponsor", "back_sponsor"))
    assert "logo" in got["sponsor"] and "logo" in got["back_sponsor"]
    assert all(len(a) == 1 for a in asked) and asked[-1][0].startswith("Gama")  # none after the one that has it


def test_the_likeliest_companies_of_a_country_are_asked_for_together(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(Market, "look_ahead", lambda self, names: asked.append(names))
    monkeypatch.setattr(brands, "AHEAD", 3)
    firms = [c | {"q": f"Q{i}"} for i, c in enumerate(SERBIA)]
    firms[0] |= {"logo": "good.svg"}
    choose(tmp_path, Market({"RS": firms}, BELGRADE, no_multinationals()), teams(2))
    assert len(asked[0]) == 10 and firms[0]["name"] not in asked[0]  # twice as many as the places, with the spare ones


def test_the_logos_for_a_whole_country_are_looked_for_before_its_teams_choose(tmp_path, monkeypatch, places):
    """as many as its shirts have places, not one more; those of Commons one by one"""
    places |= {"back": {"back_sponsor": 1}, "sleeve": 0, "shoulder": 0, "front": {"1": 1}, "shorts": {"": 1}}
    asked = []

    def find(self, names):
        asked.extend(names)
        self.found |= dict.fromkeys(names.values(), "good.svg")
        return dict.fromkeys(names, "good.svg")

    monkeypatch.setattr(Market, "find_logos", find)
    web = Market({"RS": numbered(foods("RS", 60))}, broken=no_multinationals())
    got = choose(tmp_path, web, teams(4) + teams(4, league="First League", first=50))
    assert len(asked) == len(set(asked)) == 20  # 8 teams, 2 places each, and a quarter more
    names = [n for n, _ in given(got)]
    assert len(names) == 16 == len(set(names)) and set(names) <= set(asked)  # nor twice in the country
    assert all("logo" in g["sponsor"] and g["sponsor"]["logo"].startswith("wp_") for g in got.values())


def test_a_logo_that_cannot_be_used_does_not_keep_the_neighbours_away(tmp_path):
    firms = [c | ({"logo": "bad.svg"} if i < 3 else {}) for i, c in enumerate(numbered(foods("RS", 20)))]
    near = [c | {"logo": "good.svg", "links": 40, "emp": 90000} for c in foods("HR", 30)]
    web = Market({"RS": firms, "HR": near}, broken=no_multinationals())
    got = choose(tmp_path, web, teams(8))
    assert sum("text" in g[s] for g in got.values() for s in ("sponsor", "back_sponsor")) <= 3


def test_lesser_companies_of_the_neighbours_when_logos_are_few(tmp_path):
    """only those with a logo that some know of"""
    lesser = [c | {"links": 5, "logo": "good.svg"} for c in foods("HR", 30)]
    others = [c | {"links": 5, "name": "No " + c["name"]} for c in foods("HR", 5)]
    unknown = [c | {"links": 1, "logo": "good.svg", "name": "Who " + c["name"], "q": c["q"] + "w"} for c in lesser]
    web = Market({"RS": SERBIA[:2], "HR": lesser + others + unknown}, broken=no_multinationals())
    ch = Chooser(web, tmp_path, print)
    assert {c["name"][:2] for c, _, where, _ in ch.pool("RS", None, 0, 1) if where == "region"} == {"HR"}
    assert not [c for c, _, where, _ in ch.pool("RS", None, 0) if where == "region"]


def test_a_site_that_does_not_answer_is_not_asked_for_every_company(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(Market, "find_logos", lambda self, names: asked.append(names) or {})
    web = Market({"RS": numbered(foods("RS", 60))}, broken=no_multinationals())
    web.missed = {"a question": "busy"}
    Chooser(web, tmp_path, print)._gather("RS", 0, 5)
    assert not asked


def test_the_first_company_in_letters_when_the_next_ones_have_no_logo_either(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(Market, "find_logos", lambda self, names: asked.append(list(names)) or {})
    got = choose(tmp_path, Market({"RS": rich()}, BELGRADE, no_multinationals()), teams(1))[1]
    n = 1 + brands.TRIES  # the first one, then the others one by one
    asked = asked[-2 * n :]  # before them, for the whole country
    assert [len(a) for a in asked] == [1] * 2 * n
    assert [got["brand_info"][k]["name"] for k in ("sponsor", "back_sponsor")] == [a[0] for a in asked[::n]]
    assert "text" in got["sponsor"] and "text" in got["back_sponsor"]


def test_a_logo_known_already_before_a_search_among_the_others(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(Market, "find_logos", lambda self, names: asked.append(list(names)) or {})
    firms = rich(Beta="bad.svg", Delta="good.svg")
    got = choose(tmp_path, Market({"RS": firms}, BELGRADE, no_multinationals()), teams(1))[1]
    assert all(
        got["brand_info"][k]["name"].startswith("Delta") and "logo" in got[k] for k in ("sponsor", "back_sponsor")
    )
    assert all(len(a) == 1 for a in asked)  # only for the one drawn first


def given(got):
    """the companies on the shirts, with where they come from"""
    slots = brands.SLOTS
    return [(g["brand_info"][k]["name"], g["brand_info"][k]["from"]) for g in got.values() for k in slots if k in g]


def test_the_one_company_with_a_logo_does_not_dress_the_whole_league(tmp_path):
    firms = rich()
    firms[3]["logo"] = "good.svg"
    names = [n for n, _ in given(choose(tmp_path, Market({"RS": firms}, BELGRADE), teams(8)))]
    assert len(names) == 16 == len(set(names))


@pytest.mark.parametrize(
    "far, want",
    [
        ({"HR": 60, "PL": 60, "JP": 60}, {"region"}),  # Croatia is next to Serbia
        ({"PL": 60, "JP": 60}, {"continent"}),
        ({"HR": 4, "PL": 60}, {"region", "continent"}),
    ],
)
def test_companies_of_the_neighbours_then_of_the_continent_before_one_twice(tmp_path, far, want):
    """in a league no company is on two teams' shirts, also when the country has too few"""
    web = Market({"RS": SERBIA[:20]} | {iso: foods(iso, n) for iso, n in far.items()}, broken=no_multinationals())
    got = given(choose(tmp_path, web, teams(24, name="Vrh")))
    names, where = [n for n, _ in got], {w for _, w in got}
    assert len(names) == 48 == len(set(names)) and want <= where <= want | {"country", "shop"}
    assert not any(n.startswith("JP") for n in names)


class Signs(Market):
    """every logo is a sign, but a "long" one"""

    def picture(self, title):
        im = Image.new("RGBA", (1000, 1000))
        ImageDraw.Draw(im).ellipse((50, 400, *((950, 520) if "long" in title else (350, 660))), "red")
        return _png(im)


def everywhere(places):
    places |= {"front": {"3": 1}, "shoulder": 1, "back": {"back_sponsor+top_sponsor": 1}, "sleeve": 1}
    places["shorts"] = {"shorts_sponsor+shorts_back_sponsor": 1}


def test_every_place_of_a_shirt_has_another_company(tmp_path, places):
    everywhere(places)
    web = Signs({"RS": [c | {"logo": "good.svg"} for c in foods("RS", 60)]}, BELGRADE, no_multinationals())
    got = choose(tmp_path, web, teams(5))
    for g in got.values():
        assert set(brands.SLOTS) <= set(g) and len({g["brand_info"][s]["name"] for s in brands.SLOTS}) == 9
    assert len({n for n, _ in given(got)}) == 45  # nor in the rest of the league


def test_what_is_no_sponsor_in_a_country_is_never_picked(tmp_path, monkeypatch):
    monkeypatch.setitem(
        table("corrections"), "no_sponsor", {"RS": ["Alfa telecommunications"], "ML": ["Beta telecommunications"]}
    )
    names = {
        c["name"] for c, *_ in Chooser(Market({"RS": SERBIA}), tmp_path / "logos", lambda s: None).pool("RS", None, 0)
    }
    assert "Alfa telecommunications" not in names and "Beta telecommunications" in names


def test_one_brand_under_two_names_is_not_twice_on_a_shirt(tmp_path, places):
    everywhere(places)
    two = [company(n, 40, "food") | {"q": n} for n in ("Zeta", "Zeta Mali", "Alpha")]
    for i in range(1, 9):
        got = choose(tmp_path, Market({"KP": two}), teams(1, "The Northern Republic", first=i, name="Xy"))
        assert sorted(n.split()[0] for n, _ in given(got)) == ["Alpha", "Zeta"]


def test_one_brand_under_two_names_is_not_on_two_teams_of_a_league(tmp_path):
    two = [company(n, 40, "food") | {"q": n} for n in ("Zeta", "Zeta Mali", "Zeta S.A.")]
    got = choose(tmp_path, Market({"KP": two}), teams(3, "The Northern Republic", name="Xy"))
    assert len(given(got)) == 1


@pytest.mark.parametrize(
    "names, kits",
    [
        (("Marjane Group", "Marjane Market"), 1),
        (("Coca-Cola FEMSA", "Coca-Cola"), 1),
        (("Tata Power", "Tata Steel"), 2),  # no company is Tata itself: they may be two
        (("Banco", "Banco Unido"), 2),  # a word that is nobody's name
        (("Abc", "Abc Foods"), 2),
        (("Zeta Mali", "Zeta Algérie"), 1),
        (("Cameroon Radio and Television of the State", "Cameroon Development"), 2),
    ],
)
def test_the_branches_of_a_brand_are_not_on_two_teams_of_a_league(tmp_path, names, kits):
    two = [company(n, 40, "food") | {"q": n} for n in names]
    got = choose(tmp_path, Market({"KP": two}), teams(2, "The Northern Republic", name="Xy"))
    assert len(given(got)) == kits


@pytest.mark.parametrize("broken, there", [((), True), (("Orange S.A.",), False)])
def test_a_branch_without_a_logo_has_the_one_of_its_multinational(tmp_path, broken, there):
    web = Market({"KP": [company("Orange Mali", 40, "telecommunications") | {"q": "Q1"}]}, broken=broken)
    got = choose(tmp_path, web, teams(1, "The Northern Republic", name="Xy"))[1]
    assert got["brand_info"]["sponsor"]["name"] == "Orange Mali" and ("logo" in got["sponsor"]) == there


def test_a_brand_when_the_countries_are_not_known(tmp_path, monkeypatch):
    def none(self):
        raise WebError("no")

    monkeypatch.setattr(Market, "countries", none)
    assert Chooser(Market({}), tmp_path, print)._mark("Orange Mali S.A.", None) == "orange mali"


def test_every_chest_has_its_sponsor_before_the_other_places(tmp_path, places):
    everywhere(places)
    few = {"KP": [company(f"Firm {i}", 20, "food") for i in range(4)]}
    got = choose(tmp_path, Market(few), teams(3, "The Northern Republic", name="Xy"))
    assert all("sponsor" in g for g in got.values()) and len(given(got)) == 4


def test_real_shirts_do_not_all_have_sponsors_everywhere(tmp_path, places, monkeypatch):
    places |= tables_as_they_are()["places"]["else"]
    many = [c | {"logo": "good.svg"} for c in foods("RS", 400)]
    got = choose(tmp_path, Signs({"RS": many}, broken=no_multinationals()), teams(100)).values()
    share = {s: sum(s in g for g in got) / 100 for s in brands.SLOTS}
    assert share["sponsor"] == 1 and 0.4 < share["back_sponsor"] < 0.65 and 0.25 < share["top_sponsor"] < 0.5
    assert 0.4 < share["sleeve_sponsor"] < 0.7 and 0.1 < share["shoulder_sponsor"] < 0.4
    assert 0.1 < share["second_sponsor"] < 0.35 and 0 < share["third_sponsor"] < share["second_sponsor"]
    assert 0.2 < sum(not {"back_sponsor", "top_sponsor"} & set(g) for g in got) / 100 < 0.5


def test_where_the_sponsors_are_depends_on_the_country(monkeypatch):
    """the country's own figures, else its region's, else those of all the real teams"""
    known = tables_as_they_are()["places"]
    monkeypatch.setitem(table("brands"), "places", known)

    def share(iso):
        r = np.random.default_rng(5)
        got = [brands._other_places(r, iso) for _ in range(400)]
        return {s: sum(s in g for g in got) / 400 for s in brands.SLOTS}

    england, brazil, mexico, kenya = map(share, ("GB", "BR", "MX", "KE"))
    assert england["second_sponsor"] == 0 and england["sleeve_sponsor"] > 0.8
    assert 0.45 < brazil["second_sponsor"] < 0.65 and 0.5 < brazil["shoulder_sponsor"] < 0.75
    assert mexico["third_sponsor"] > 0.4 and 0.14 < kenya["second_sponsor"] < 0.3
    assert 0.6 < share("JP")["shorts_sponsor"] < 0.75 and england["shorts_sponsor"] < 0.4
    assert (
        share("CN")["sleeve_sponsor"] == share("US")["shorts_back_sponsor"] == 0 and share(None).keys() == kenya.keys()
    )


def test_the_figures_of_every_country_are_whole():
    from flkm.fantasy.tables import region_of

    known = tables_as_they_are()["places"]
    assert set(known) <= {"else", *region_of(), *region_of().values()}
    for says in known.values():
        assert set(says) == {"front", "shoulder", "sleeve", "back", "shorts"} and set(says["front"]) <= {"1", "2", "3"}
        assert all(abs(sum(says[k].values()) - 1) < 0.011 for k in ("front", "back", "shorts"))


def test_on_the_sleeve_a_sign_never_letters_nor_a_long_wordmark(tmp_path, places):
    """a company without one gives way to the next; none at all when nobody has a sign"""
    everywhere(places)

    def sleeves(*logos):
        firms = [c | {"logo": logos[i % len(logos)]} for i, c in enumerate(foods("RS", 40))]
        web = Signs({"RS": firms}, broken=no_multinationals())
        folder = tmp_path / str(logos)
        ch = Chooser(web, folder, lambda s: None)
        return [g.get("sleeve_sponsor") for g in ch.choose(teams(6)).values()], folder

    got, folder = sleeves("long.svg", None, "sign.svg")
    assert sum(bool(g) for g in got) >= 4 and all("logo" in g for g in got if g)
    for g in filter(None, got):
        with Image.open(folder / g["mode"] / f"{g['logo']}.png") as im:
            assert im.width < 1.5 * im.height
    assert sleeves("long.svg", None)[0] == [None] * 6


def test_a_sign_for_the_sleeve_comes_from_the_neighbours_when_the_country_has_none(tmp_path, places):
    everywhere(places)
    asked = []

    class Near(Signs):
        def find_logos(self, names):
            asked.extend(names)
            return {}

    near = [c | {"logo": "sign.svg", "links": 40, "emp": 90000} for c in foods("HR", 12)]
    web = Near({"RS": foods("RS", 60), "HR": near}, broken=no_multinationals())
    got = choose(tmp_path, web, teams(6)).values()
    assert all(g["brand_info"]["sleeve_sponsor"]["name"].startswith("HR") for g in got)
    assert {g["brand_info"][s]["name"][:2] for g in got for s in brands.SLOTS} == {"RS", "HR"}
    assert not [n for n in asked if n.startswith("HR")]  # their logos are known: nothing to look for


def test_no_sponsor_rather_than_one_twice(tmp_path):
    north = {"KP": [company("Air Koryo", 20, "airline")], "KR": foods("KR")}
    names = [n for n, _ in given(choose(tmp_path, Market(north), teams(3, "The Northern Republic", name="Xy")))]
    assert names.count("Air Koryo") == 1 and len(names) == len(set(names))
    assert not any(n.startswith("KR") for n in names)


def test_another_league_may_have_the_same_companies(tmp_path):
    ts = teams(12) + teams(12, league="Zone League West", first=50)
    web = Market({"RS": SERBIA}, broken=no_multinationals())
    got = choose(tmp_path, web, ts)
    first = {n for n, _ in given({i: g for i, g in got.items() if i < 50})}
    assert first & {n for n, _ in given({i: g for i, g in got.items() if i >= 50})}


def test_a_logo_found_since_takes_the_place_of_the_letters(tmp_path, monkeypatch):
    """a shop of the town is no company to look for: its logo is invented"""
    monkeypatch.setattr(Market, "company_logos", lambda self: {}, raising=False)
    monkeypatch.setattr(Market, "find_logos", lambda self, names: dict.fromkeys(names, "good.svg"))
    made = []
    for i, (name, q, where) in enumerate([("Alfa", "Q1", "near"), ("Beta", None, "real"), ("Bar", "Bar", "shop")]):
        info = {"name": name, "q": q, "from": where, "kind": "food"}
        letters = {"text": name, "font": "x.ttf"}
        made.append({"id": i, "country": "Serbia", "sponsor": letters, "brand_info": {"sponsor": info}})
    assert Chooser(Market(), tmp_path / "logos").again(made) == [0, 1, 2]
    assert [t["sponsor"].get("logo") for t in made] == ["wp_alfa", "wp_beta", "shop_bar"]


def test_logos_asked_for_again(tmp_path, monkeypatch):
    """teams already made: a logo that did not come takes the place of the letters, one refused since goes, and the
    companies stay"""
    from flkm.fantasy import tables

    def team(i, mark, company, where="near"):
        info = {"name": company, "q": "Q1" if company == "Alfa" else "Q2", "from": where, "kind": "beer"}
        return {"id": i, "country": "Serbia", "sponsor": mark, "brand_info": {"sponsor": info}}

    table = tables.table("corrections") | {
        "no_logo": {"wd_photo": "a photograph"},
        "in_colour": {"wd_disc": "a disc"},
    }
    monkeypatch.setattr(brands, "table", lambda name: table if name == "corrections" else tables.table(name))
    monkeypatch.setattr(Market, "company_logos", lambda self: {"Q1": "good.svg"}, raising=False)
    letters = {"text": "Alfa", "font": "x.ttf"}
    made = [
        team(1, dict(letters), "Alfa"),
        team(2, {"text": "Beta", "font": "x.ttf"}, "Beta"),
        team(3, {"logo": "wd_photo", "mode": "mono"}, "Photo"),
        team(4, {"logo": "wd_fine", "mode": "color"}, "Fine"),
        {"id": 5, "country": "Serbia", "brand_info": {}},
        team(6, {"logo": "wd_disc", "mode": "mono"}, "Disc"),
        team(7, {"logo": "wd_disc", "mode": "color"}, "Disc"),
    ]
    names = [t["brand_info"].get("sponsor") for t in made]
    ch = Chooser(Market(), tmp_path / "logos")
    assert ch.again(made) == [1, 3, 6]
    assert made[0]["sponsor"]["logo"] == "wd_alfa" and made[1]["sponsor"]["text"] == "Beta"
    assert made[2]["sponsor"]["text"] == "Photo" and made[2]["sponsor"]["font"]
    assert made[3]["sponsor"] == {"logo": "wd_fine", "mode": "color"}
    assert made[5]["sponsor"] == made[6]["sponsor"] == {"logo": "wd_disc", "mode": "color"}
    assert [t["brand_info"].get("sponsor") for t in made] == names


def test_a_logo_refused_by_eye_is_not_used(tmp_path, monkeypatch):
    from flkm.fantasy import tables

    table = tables.table("corrections") | {"no_logo": {"wd_good": "blurred"}}
    monkeypatch.setattr(brands, "table", lambda name: table if name == "corrections" else tables.table(name))
    ch = Chooser(Market(), tmp_path / "logos")
    assert ch.logo(company("Good", logo="good.svg")) is None
    assert ch.logo(company("Better", logo="better.svg")) == "wd_better"


def makers(ch, n=60):
    return [ch.maker(np.random.default_rng(i), "RS", 0, {}) for i in range(n)]


class NoPictures(Market):
    def picture(self, title):
        raise WebError("not now")


def test_a_maker_whose_logo_does_not_come(tmp_path):
    every = [n + s for n in table("brands")["makers"] for s in ("", " sportswear")]
    got = makers(Chooser(NoPictures(broken=every), tmp_path), 12)
    assert not any("logo" in m for m in got) and len({m["text"] for m in got}) > 3


def test_a_maker_has_its_mark_from_the_table_and_says_which_it_is(tmp_path):
    names = table("brands")["makers"]
    got = makers(Chooser(Market(), tmp_path))
    macron = next(m for m in got if m["text"] == "Macron")
    assert macron["logo"] == "mk_macron" and macron["brand"] == "Macron" and "style" not in macron
    assert {m["brand"] for m in got} <= set(names)
    for m in got:
        for logo in names[m["brand"]].get("files", {}):
            assert (tmp_path / "mono" / f"{logo}.png").is_file()


def test_a_makers_mark_is_asked_for_once(tmp_path):
    asked = []

    class Counting(Market):
        def picture(self, title):
            asked.append(title)
            return super().picture(title)

    ch = Chooser(Counting(), tmp_path)
    files = {"mk_a": "a.svg", "mk_b": {"file": "b.svg", "box": [0, 0, 50, 100]}}
    ch._own_files(files)
    ch._own_files(files)
    assert asked == ["a.svg", "b.svg"]
    with Image.open(tmp_path / "mono/mk_a.png") as a, Image.open(tmp_path / "mono/mk_b.png") as b:
        assert b.width < a.width


@pytest.mark.parametrize(
    ("name", "wanted"),
    [
        ("Orange Serbia", "Orange"),
        ("Delta Holding d.o.o.", "Delta"),
        ("AWI-Ability With Innovation", "AWI"),
        ("Telenor of Mali (old)", "Telenor"),
        ("Hemofarm Pharmaceutical Industry Vrsac", "Hemofarm"),
        ("Zeta Alfa Pharmaceutical Industry", "Zeta Alfa"),
        ("Abc Pharmaceuticalindustries", "Abc Pharmaceuticalindustries"),
        ("Société Nationale des Eaux du Mali Occidental", "SNEMO"),
        ("La Compagnie des Lampes", "La Compagnie des Lampes"),
        ("Établissements Julien Lévy", "ÉJL"),
        ("Hungarian State Railways", "HSR"),
        ("Bavaria State Railways Museum", "Bavaria"),
        ("Adolf Deichsel's Steel Wire Factory", "Adolf Deichsel"),
        ("International Antarctic Centre", "IAC"),
        ("Fábrica Uruguaya de Neumáticos", "FUN"),
        ("PSLab Sal", "PSLab"),
        ("Beholder Kft.", "Beholder"),
    ],
)
def test_names_as_a_shirt_shows_them(name, wanted):
    assert brands.shirt_text(Market(), name) == wanted


def test_the_level_of_a_league():
    got = [brands.level("Nowhere", n) for n in ("Super League", "Second Division", "Zone West", "Serie B", "Liga 3")]
    assert got == [0, 1, 2, 1, 2]
    from flkm.fantasy.tables import table

    country, leagues = next((c, v) for c, v in table("corrections")["levels"].items() if 3 in v.values())
    assert brands.level(country, next(k for k, v in leagues.items() if v == 3)) == 3


# ---------------------------------------------------------------- banks, only when asked for

BANKS = [
    company("Alfa Bank", 20, "commercial bank|public company|financial services"),
    company("Banka Beta", 9, "business"),
    company("Banco Omega", 9, "financial services|enterprise"),
]
NO_BANKS = [
    company("National Bank of Serbia", 30, "central bank|bank"),
    company("Reserve Bank", 30, "bank|business"),
    company("Delta Bank Cricket Club", 30, "sporting activities|sports club"),
    company("Continent Development Bank", 30, "multilateral development bank|bank"),
    company("Post Office One", 30, "post office|banking services"),
    company("Bank Museum", 30, "museum|bank"),
    company("Banks Brewery", 30, "business"),
    company("Bankers Petroleum", 30, "public company|business"),
    company("Banco", 30, "place"),
]


def of_kind_bank(tmp_path, **more):
    pool = Chooser(Market({"RS": BANKS + NO_BANKS}), tmp_path, **more).pool("RS", None, 0)
    return {c["name"] for c, _, where, kind in pool if kind == "bank" and where == "country"}


def test_banks_are_sponsors_only_when_asked_for(tmp_path):
    assert of_kind_bank(tmp_path) == set()
    assert of_kind_bank(tmp_path, banks=True) == {c["name"] for c in BANKS}


def test_banks_change_nothing_where_there_are_none(tmp_path):
    firms = [company(f"Firm {i}", 9, "food", logo=f"{i}.svg") | {"q": f"Q{i}"} for i in range(30)]
    web = Market({"RS": firms}, BELGRADE)
    with_banks = Chooser(web, tmp_path / "logos", lambda s: None, banks=True).choose(teams())
    assert with_banks == choose(tmp_path, web, teams())


# ---------------------------------------------------------------- the user's own sponsors


@pytest.fixture
def mine(tmp_path):
    """a folder of the user's sponsors: files, as "country/league/logo"; the chooser that uses it"""

    def make(*files, only=False, web=None, teams_=None):
        for f in files:
            sponsorfolder_logo(tmp_path / "Sponsor" / f, (300, 300) if "sign" in f else (900, 300))
        ts = teams_ or teams(8)
        known = [SimpleNamespace(**t) for t in ts]
        folder = SponsorFolder(tmp_path / "Sponsor", known)
        web = web or Market({"RS": [c | {"logo": "good.svg"} for c in SERBIA]}, BELGRADE)
        chooser = Chooser(web, tmp_path / "logos", lambda s: None, folder=folder, only=only)
        return chooser, chooser.choose(ts)

    return make


def names_on(got, slot="sponsor"):
    return {i: g["brand_info"][slot]["name"] for i, g in got.items() if slot in g["brand_info"]}


def test_the_users_sponsors_come_first_then_those_of_the_web(mine):
    chooser, got = mine("Serbia/Super League/Alpha One.png", "Serbia/Bravo Two.png", "_World/Charlie Three.png")
    fronts = names_on(got)
    assert len(set(fronts.values())) == 8 and {"Alpha One", "Bravo Two", "Charlie Three"} < set(fronts.values())
    its = next(g for g in got.values() if g["brand_info"]["sponsor"]["name"] == "Alpha One")
    assert its["sponsor"]["own"] and its["brand_info"]["sponsor"]["from"] == brands.FOLDER
    assert its["brand_info"]["sponsor"]["q"] is None and its["maker"]["text"]
    backs = [g["brand_info"]["back_sponsor"] for g in got.values()]
    assert all(b["from"] != brands.FOLDER for b in backs)  # none left: a league has none of them twice
    again = Chooser(chooser.web, chooser.logos, folder=chooser.folder)
    for t in teams(8):
        again.seen(t | got[t["id"]])
    assert again.by_country == chooser.by_country


def test_a_company_of_the_web_with_the_name_of_a_users_sponsor_is_not_names_on(mine):
    _, got = mine("Serbia/Alfa bank.png", web=Market({"RS": [company("Alfa bank", logo="a.svg")] + SERBIA[8:]}))
    everyone = [n for s in ("sponsor", "back_sponsor") for n in names_on(got, s).values()]
    assert everyone.count("Alfa bank") == 1


def test_only_the_users_sponsors_and_no_company_is_looked_for(mine):
    class NoCompanies(Market):
        def look_ahead(self, names):
            raise AssertionError("companies looked for")

    files = [f"Serbia/Super League/{n}.png" for n in ("Alpha One", "Bravo Two", "Charlie Three")]
    chooser, got = mine(*files, only=True, web=NoCompanies({"RS": SERBIA}, BELGRADE))
    assert sorted(names_on(got).values()) == ["Alpha One", "Bravo Two", "Charlie Three"]
    assert not names_on(got, "back_sponsor") and all(g["maker"]["text"] for g in got.values())
    assert sum("sponsor" in g for g in got.values()) == 3


def test_a_teams_own_logos_where_the_user_says_also_the_same_twice(mine):
    its = "Serbia/Super League/3 Beograd C"
    _, got = mine(
        f"{its}/chest - Elixir.png", f"{its}/third - Elixir.png", f"{its}/Second one.png", "Serbia/Elixir.png"
    )
    assert got[3]["brand_info"]["sponsor"]["name"] == got[3]["brand_info"]["third_sponsor"]["name"] == "Elixir"
    assert got[3]["brand_info"]["back_sponsor"]["name"] == "Second one"
    assert (
        list(names_on(got).values()).count("Elixir") == 1
    )  # the country's has the same name: the league has it already


def test_leagues_share_the_countrys_logos_out(mine):
    ts = teams(2) + teams(2, league="Second League", first=50)
    files = [f"Serbia/{n}.png" for n in ("Alpha One", "Bravo Two", "Charlie Three", "Delta Four")]
    _, got = mine(*files, only=True, teams_=ts)
    assert len(set(names_on(got).values())) == 4  # rather than the same in both leagues


def test_a_sleeve_wants_a_sign(mine, places):
    places |= {"sleeve": 1, "back": {"": 1}}
    files = ("Serbia/Super League/Wide.png", "Serbia/Super League/Wider.png")
    ts = teams(1)
    _, got = mine(*files, "_World/The sign.png", teams_=ts)
    assert names_on(got, "sleeve_sponsor") == {1: "The sign"}  # from farther away, rather than a wordmark
    (got_only,) = mine(only=True, teams_=ts)[1].values()
    assert got_only["brand_info"]["sleeve_sponsor"]["name"] == "The sign"


def test_a_wordmark_on_a_sleeve_when_there_is_no_other(mine, places):
    places |= {"sleeve": 1, "back": {"": 1}}
    files = ("Serbia/Wide.png", "Serbia/Wider.png")
    _, got = mine(*files, only=True, teams_=teams(1))
    assert set(names_on(got, "sleeve_sponsor").values()) | set(names_on(got).values()) == {"Wide", "Wider"}


def test_a_users_logo_that_cannot_be_read_leaves_its_place_to_others(mine, tmp_path):
    bad = tmp_path / "Sponsor" / "Serbia" / "Super League" / "1 Beograd A" / "Bad.png"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"no")
    (tmp_path / "Sponsor" / "_World").mkdir()
    (tmp_path / "Sponsor" / "_World" / "Bad too.png").write_bytes(b"no")
    chooser, got = mine()
    assert got[1]["brand_info"]["sponsor"]["from"] != brands.FOLDER
    assert {f.name for f in chooser.unusable} == {"Bad.png", "Bad too.png"}


def test_a_name_in_another_alphabet_is_a_name(mine):
    _, got = mine("Serbia/Млекара.png", "Serbia/Пекара.png", only=True, teams_=teams(2))
    assert sorted(names_on(got).values()) == ["Млекара", "Пекара"]
