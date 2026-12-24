import re

import numpy as np
import pytest
from fake_cloth import team, wear

from flkm.fantasy import drawings as D
from flkm.fantasy import motifs, prints
from flkm.fantasy.tables import region_of, table

ALL = [(k, n) for k, v in D.VARIANTS.items() for n in v]


def kinds_of_towns() -> set:
    brands = table("brands")
    return set(brands["sights"]) | {k for _, k in brands["club_names"]} | set(" ".join(brands["land"].values()).split())


def test_every_drawing_draws_something(tmp_path, monkeypatch):
    wear(monkeypatch)
    t = team(tmp_path)
    for name, f in [*((f"{k}/{n}", D.VARIANTS[k][n]) for k, n in ALL), *D.LOCAL.items()]:
        for seed in range(2):
            m = np.asarray(f(t, np.random.default_rng(seed)), float)
            assert m.min() >= 0 and m.max() <= 1 and 0.03 < m.mean() < 0.9, name


def test_every_motif_a_town_can_get_has_more_drawings():
    assert kinds_of_towns() <= set(D.VARIANTS)
    assert set(D.VARIANTS) <= set(motifs.CITY) | set(prints.PRINTS)


def test_a_motif_of_one_land_has_a_name_of_its_own():
    assert not set(D.LOCAL) & (set(motifs.CITY) | set(prints.PRINTS) | set(motifs.OLD))


def test_every_place_and_word_named_exists():
    regions = set(region_of().values())
    for where in [w for w, _ in D.WHERE.values()] + [w for w, _ in D.FITS.values()]:
        assert all(w in regions or re.fullmatch("[A-Z]{2}", w) for w in where.split()), where
    for (kind, name), (_, words) in D.FITS.items():
        assert name == D.FIRST or name in D.VARIANTS[kind]
        re.compile(words)


def test_the_print_of_a_team_is_the_drawing_chosen(tmp_path, monkeypatch):
    wear(monkeypatch)

    def shown(**motif):
        return np.asarray(prints.city(team(tmp_path, motif=motif), np.random.default_rng(1)), float)

    same = np.array_equal
    assert same(shown(kind="castle"), motifs.castle(None, np.random.default_rng(1)))  # made before: as it was
    assert same(shown(kind="castle", drawing=D.FIRST), shown(kind="castle"))
    assert not same(shown(kind="castle", drawing="keep"), shown(kind="castle"))
    assert same(shown(kind="koru"), D.LOCAL["koru"](None, np.random.default_rng(1)))


def chosen(kind, why, iso, used=None) -> set:
    return {D.choose(kind, why, iso, dict(used or {}), np.random.default_rng(i)) for i in range(60)}


@pytest.mark.parametrize(
    ("kind", "why", "iso", "likely", "never"),
    [
        ("peaks", "Maungakiekie / One Tree Hill, 0 km from Auckland", "NZ", "cone", D.FIRST),  # no snow on it
        ("castle", "Fort James, 1 km from Saint John's", "AG", "starfort", "hilltop"),
        ("gothic", "Church of St George, 1 km from Arilje", "RS", "orthodox", "mission"),
        ("domes", "Grand Mosque, 1 km from Bamako", "ML", "sahel", "onion"),
    ],
)
def test_the_drawing_suits_the_place(kind, why, iso, likely, never):
    got = chosen(kind, why, iso)
    assert likely in got and never not in got


def test_a_drawing_the_league_has_gives_way_to_another():
    used = {f"peaks/{n}": 1 for n in D.VARIANTS["peaks"] if n != "hills"} | {"peaks/first": 1}
    got = [D.choose("peaks", "Hill", "FR", dict(used), np.random.default_rng(i)) for i in range(40)]
    assert got.count("hills") > 35


def test_a_motif_with_one_drawing_has_none_to_choose():
    used = {}
    assert D.choose("koru", "", "NZ", used, np.random.default_rng(1)) is None and not used


def test_the_country_itself_comes_before_its_region():
    assert D.of_land("NZ")["koru"][0] == 2 and D.of_land("NZ")["turtle"][0] == 1
    assert "koru" not in D.of_land("FR") and D.of_land(None) == {}


def test_where_none_belongs_the_first_is_taken():
    assert chosen("stepped", "a pyramid, 3 km from Lyon", "FR") == {D.FIRST}


def test_the_league_has_spent_a_motif_when_it_has_all_that_suits():
    assert not D.spent("koru", "", "NZ", {}) and D.spent("koru", "", "NZ", {"koru": 1})
    assert not D.spent("stepped", "", "EG", {"stepped/first": 1})
    assert D.spent("stepped", "", "EG", {"stepped/first": 1, "stepped/giza": 1})
