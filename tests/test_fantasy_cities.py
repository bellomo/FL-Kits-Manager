import pytest

from flkm.fantasy import cities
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
    assert cities.town_of(web, "FK Radnički Niš", "RS") == {"name": "nis", "coord": (43.3, 21.9), "pop": None}
    assert cities.town_of(web, "Real Santa Cruz", "RS")["name"] == "santa cruz"
    assert cities.town_of(web, "Nothing Known", "RS") is None
    big = Known(places=[("bor", 5, 1, 1), ("zrenjanin", 70, 2, 2), ("kikinda", 30, 3, 3)])
    assert cities.town_of(big, "Kikinda Zrenjanin", "RS")["name"] == "zrenjanin"


def motif(web, name, iso="RS", used=None):
    return cities.motif(web, name, iso, {} if used is None else used)


def test_a_trade_in_the_clubs_name():
    assert motif(Known(), "Rudar Pljevlja")["why"] == "the club's name"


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
    ("kind", "wanted"), [("inland sea", "sea"), ("reservoir lake", "fishes"), ("watercourse", "river")]
)
def test_the_water_it_stands_on(kind, wanted):
    waters = [["Big Water", kind, 43.3, 21.9], ["Other", kind, 48.0, 21.9]]
    got = motif(Known(places=[NIS], waters=waters), "Nish")
    assert got == {"kind": wanted, "why": "Big Water, on which Nish stands", "town": "Nish"}


def test_a_large_city_has_its_towers():
    city = ("riyadh", 7e6, 24.7, 46.7)
    sights = [[f"Mosque {i}", "domes", 1, 24.7, 46.7] for i in range(8)]
    got = {motif(Known(places=[city], sights=sights), f"Riyadh {i}", "SA")["kind"] for i in range(30)}
    assert got == {"towers", "domes"}


def test_with_nothing_known_what_the_country_is_known_for():
    assert motif(Known(), "Sloga")["why"] == "typical of the country"
    assert motif(Known(places=[NIS]), "Nish")["why"] == "typical of the country (Nish)"
    assert motif(Known(countries=None), "Sloga")["town"] is None


def test_a_motif_the_league_has_comes_back_seldom():
    used = {}
    got = [motif(Known(), f"Club {i}", used=used)["kind"] for i in range(12)]
    assert len(set(got)) >= 3 and sum(used.values()) == 12
