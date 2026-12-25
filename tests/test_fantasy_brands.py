import pytest
from PIL import Image

from flkm.fantasy import brands
from flkm.fantasy.brands import Chooser
from flkm.fantasy.web import WebError
from test_fantasy_logofiles import word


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
        self.all, self.towns, self.broken = companies or {}, places, broken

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

    def picture(self, title):
        if "bad" in title:
            return b"not a picture"
        if "tiny" in title:
            return _png(Image.new("RGBA", (30, 30), "red"))
        return _png(word())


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
    assert brands._brand({"name": "X", "labels": "automotive industry|business"})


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
    got = choose(tmp_path, Market({"RS": SERBIA}, BELGRADE), ts)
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
    where = {w for _, _, w, _ in Chooser(Market({"RS": rich}), tmp_path).pool("RS", None, 1)}
    assert where == {"country"}


def test_multinationals_that_the_web_does_not_know(tmp_path):
    from flkm.fantasy.tables import table

    every = [n for names in table("brands")["multinationals"].values() for n in names]
    assert Chooser(Market(broken=every), tmp_path).pool("RS", None, 1) == []


def test_shops_of_the_town_for_the_low_leagues(tmp_path):
    ts = teams(26, league="Zone League West", name="Vranje")
    got = choose(tmp_path, Market({"RS": SERBIA[:5]}, [("vranje", 30000, 44.1, 22.1)]), ts)
    shops = [g for g in got.values() if g["brand_info"]["sponsor"]["from"] == "shop"]
    assert shops and all("Vranje" in g["sponsor"]["text"] for g in shops)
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
    got = choose(tmp_path, Market({"RS": SERBIA[:5]}, [("cacak", 30000, 44.1, 22.1)]), ts)
    shops = [g for g in got.values() if g["brand_info"]["sponsor"]["from"] == "shop"]
    assert shops and all("Čačak" in g["sponsor"]["text"] for g in shops)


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


def test_logos_wikidata_does_not_have_are_looked_for(tmp_path, monkeypatch):
    """all together, once the companies are chosen: the choice is the same"""
    asked = []

    def find(self, names):
        asked.append(names)
        first, second, *_ = names
        return {first: "good.svg", second: "bad.svg"} | dict.fromkeys(list(names)[2:])

    firms = [c | {"q": f"Q{i}"} for i, c in enumerate(SERBIA)]
    plain = choose(tmp_path, Market({"RS": firms}, BELGRADE), teams())
    monkeypatch.setattr(Market, "find_logos", find)
    got = choose(tmp_path, Market({"RS": firms}, BELGRADE), teams())
    (names,) = asked
    first, second, *_ = names
    for i, t in got.items():
        assert t["brand_info"] == plain[i]["brand_info"]
        for k in ("sponsor", "back_sponsor"):
            if t["brand_info"][k]["name"] == first:
                assert t[k] == {"logo": "wp_" + brands.slug(first), "mode": "mono"}
            else:
                assert t[k] == plain[i][k]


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


def test_a_maker_whose_logo_does_not_come(tmp_path):
    import numpy as np

    from flkm.fantasy.tables import table

    every = [n + s for n in table("brands")["makers"] for s in ("", " sportswear")]
    ch = Chooser(Market(broken=every), tmp_path)
    got = [ch.maker(np.random.default_rng(i), "RS", 0, {}) for i in range(12)]
    assert not any("logo" in m for m in got) and len({m["text"] for m in got}) > 3
    name, m = next((n, m) for n, m in table("brands")["makers"].items() if m.get("logo"))
    (tmp_path / "mono").mkdir()
    for x in table("brands")["makers"].values():
        if x.get("logo"):
            (tmp_path / "mono" / f"{x['logo']}.png").touch()
    got = [ch.maker(np.random.default_rng(i), "RS", 0, {}) for i in range(12)]
    assert any("logo" in m for m in got)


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
    web = Market({"RS": [company(f"Firm {i}", 9, "food", logo=f"{i}.svg") for i in range(24)]}, BELGRADE)
    with_banks = Chooser(web, tmp_path / "logos", lambda s: None, banks=True).choose(teams())
    assert with_banks == choose(tmp_path, web, teams())
