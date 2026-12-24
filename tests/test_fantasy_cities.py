import pytest

from flkm.fantasy import cities, drawings
from flkm.fantasy.web import WebError


class Known:
    """a country as the web would tell it"""

    def __init__(self, clubs=(), places=(), sights=(), waters=(), countries=("RS", "SA")):
        self.lists = {"clubs": clubs, "places": places, "sights": sights, "waters": waters}
        self.known = countries

    def __getattr__(self, name):
        return lambda iso: self.__dict__["lists"][name]

    def optional(self, ask, iso):
        return ask(iso)

    def countries(self):
        if self.known is None:
            raise WebError("no answer")
        return self.known


NIS = ("nish", 200000, 43.3, 21.9)


def test_the_town_of_a_club():
    web = Known(clubs=[[["fk radnicki nis", "radnicki"], "Niš", 43.3, 21.9]], places=[NIS, ("santa cruz", 9, 1, 1)])
    assert cities.town_of(web, "FK Radnički Niš", "RS") == {
        "name": "nis",
        "label": "Niš",
        "coord": (43.3, 21.9),
        "pop": None,
    }
    for label in ("Buca ilçesi", "Buca District"):
        district = Known(clubs=[[["bucaspor"], label, 38.4, 27.2]])
        assert cities.town_of(district, "Bucaspor", "TR")["label"] == "Buca"
    assert cities.town_of(web, "Real Santa Cruz", "RS")["name"] == "santa cruz"
    assert cities.town_of(web, "Nothing Known", "RS") is None
    big = Known(places=[("bor", 5, 1, 1), ("zrenjanin", 70, 2, 2), ("kikinda", 30, 3, 3)])
    assert cities.town_of(big, "Kikinda Zrenjanin", "RS")["name"] == "zrenjanin"


def motif(web, name, iso="RS", used=None):
    return cities.motif(web, name, iso, {} if used is None else used)


def test_a_trade_in_the_clubs_name():
    assert motif(Known(), "Rudar Pljevlja")["why"] == "the club's name"
    named = {"Al-Mina'a Sports Club": "anchors", "Harbour City": "anchors", "Sundowns": "sun", "Minas FC": "hammers"}
    assert {n: motif(Known(), n)["kind"] for n in named} == named
    for name in ("Harborough Town", "GIF Sundsvall"):  # words that only look like a harbour, like the sun
        assert motif(Known(), name)["why"] != "the club's name"


def test_what_stands_near_the_town():
    sights = [
        ["Niš Fortress", "castle", 40, 43.32, 21.9],
        ["Crveni Krst concentration camp", "castle", 90, 43.3, 21.9],
        ["Far hamlet bridge", "arches", 2, 43.7, 21.9],
        ["Far mosque", "domes", 30, 43.8, 21.9],
        ["Lost wheel", "arches", 1, 43.3, 28.0],
        [None, "peaks", 50, 50.0, 30.0],
    ]
    got = {motif(Known(places=[NIS], sights=sights), f"Sloga Nish {i}")["why"] for i in range(30)}
    assert "Niš Fortress, 2 km from Nish" in got and not any("camp" in w or "hamlet" in w for w in got)


def test_a_mosque_is_a_motif_mostly_where_mosques_are_usual():
    def seen(iso):
        web = Known(places=[NIS], sights=[["Mosque", "domes", 9, 43.3, 21.9], ["Bridge", "arches", 9, 43.3, 21.9]])
        web.known = (iso,)
        return sum(motif(web, f"Nish {i}", iso)["kind"] == "domes" for i in range(60))

    assert seen("SA") > 2 * seen("FR")


@pytest.mark.parametrize(
    ("kind", "wanted"),
    [("inland sea", "sea"), ("natural harbour", "sea"), ("reservoir lake", "fishes"), ("watercourse", "river")],
)
def test_the_water_it_stands_on(kind, wanted):
    waters = [["Big Water", kind, 43.3, 21.9], ["Other", kind, 48.0, 21.9]]
    got = motif(Known(places=[NIS], waters=waters, countries=("FR",)), "Nish", "FR")
    assert (got["kind"], got["why"], got["town"]) == (wanted, "Big Water, on which Nish stands", "Nish")


def test_a_harbour_is_the_sea_whatever_it_is_called_in_the_list():
    waters = [["Waitematā Harbour", "body of water", 43.3, 21.9]]
    assert motif(Known(places=[NIS], waters=waters, countries=("FR",)), "Nish", "FR")["kind"] == "sea"


def test_a_large_city_has_its_towers():
    city = ("riyadh", 7e6, 24.7, 46.7)
    sights = [[f"Mosque {i}", "domes", 1, 24.7, 46.7] for i in range(8)]
    got = {motif(Known(places=[city], sights=sights), f"Riyadh {i}", "SA")["kind"] for i in range(30)}
    assert {"towers", "domes"} <= got <= {"towers", "domes"} | set(drawings.of_land("SA"))


def test_with_nothing_known_what_the_country_is_known_for():
    assert motif(Known(), "Sloga")["why"].startswith("typical of the country")
    assert motif(Known(places=[NIS]), "Nish")["why"].startswith("typical of the country (Nish)")
    assert motif(Known(countries=None), "Sloga")["town"] is None


def test_a_motif_the_league_has_comes_back_seldom():
    used = {}
    got = [motif(Known(), f"Club {i}", used=used)["kind"] for i in range(12)]
    assert len(set(got)) >= 3 and sum(n for k, n in used.items() if "/" not in k) == 12


def test_a_drawing_does_not_come_back_in_the_league_while_there_are_others():
    used = {}
    sights = [["Mount Kaukau", "peaks", 9, 43.3, 21.9]]
    web = Known(places=[NIS], sights=sights, countries=("FR",))
    got = [motif(web, f"Nish {i}", "FR", used)["drawing"] for i in range(4)]
    assert len(set(got)) == 4


def test_what_only_that_land_has():
    web = Known(countries=("NZ",))
    got = [motif(web, f"Club {i}", "NZ") for i in range(40)]
    own = {t["kind"] for t in got}
    assert {"kiwi", "kowhaiwhai"} <= own and not own & {"yurt", "llama"}
    assert any(t["why"].startswith("typical of the country: the kiwi") for t in got)
    near = Known(places=[NIS], sights=[["Fort", "castle", 9, 43.3, 21.9]], countries=("NZ",))
    assert {motif(near, f"Nish {i}", "NZ")["kind"] for i in range(40)} & set(drawings.LOCAL)  # beside the sights too
    assert motif(web, "Rudar", "NZ")["kind"] == "hammers"  # a trade in the club's name comes first
