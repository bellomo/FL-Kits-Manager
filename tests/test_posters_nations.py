"""The zones of the national teams."""

from types import SimpleNamespace

from flkm.posters import nations


def test_every_national_team_is_in_one_zone():
    names = [n for v in nations.ZONES.values() for n in v.split(", ")]
    assert len(names) == len(set(names))


def test_teams_are_divided_and_none_is_lost():
    teams = [SimpleNamespace(name=n) for n in ("Atlantis", "Peru", "Italy", "Brazil")]
    zones = {z: [t.name for t in ts] for z, ts in nations.by_zone(teams).items()}
    assert zones == {
        "Southern Europe and Mediterranean": ["Italy"],
        "South America": ["Brazil", "Peru"],
        nations.OTHERS: ["Atlantis"],
    }
