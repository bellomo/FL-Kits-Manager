import json

import numpy as np
import pytest
from fake_cloth import wear
from fake_fantasy import logos, make, painted
from fake_real import NAVY, plain, shirt, team
from PIL import Image

from flkm.fantasy import FantasyError, cloth, workshop
from flkm.fantasy import run as runs
from flkm.fantasy.colour import hexrgb
from flkm.fantasy.corrections import MARKS
from flkm.fantasy.web import Web
from flkm.game import kits


def teams_file(data, where, rows, name="teams.json"):
    f = data / where / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rows), encoding="utf-8")
    return f.parent


ROW = {"id": 1, "name": "A", "league": "L"}


def test_the_countries_folders(tmp_path):
    a, b = teams_file(tmp_path, "fantasy/Mali", [ROW]), teams_file(tmp_path, "coherent/Mali", [ROW])
    c = teams_file(tmp_path, "Chad", [ROW])
    assert workshop.folders(tmp_path) == sorted([a, b, c])
    assert workshop.folders(tmp_path, ["Mali"]) == [b, a] and workshop.folders(tmp_path, ["fantasy/Mali"]) == [a]
    with pytest.raises(FantasyError, match="Nowhere"):
        workshop.folders(tmp_path, ["Nowhere"])


def test_the_teams_of_a_country(tmp_path):
    plans = {"p1": {"base": runs._plain(np.array([1.0, 2, 3])), "recipe": "clean"}}
    d = teams_file(tmp_path, "fantasy/Mali", [ROW, ROW | {"id": 2, "todo": ["p3"], "plans": plans}])
    a, b = workshop.teams_of(d)
    assert a["todo"] == workshop.ALL and a["country"] == "Mali" and a["crest"].endswith("1.png")
    assert b["plans"]["p1"]["base"].tolist() == [1, 2, 3] and b["plans"]["p1"]["recipe"] == "clean"
    teams_file(tmp_path, "fantasy/Mali", [ROW], "teams3.json")
    assert len(workshop.teams_of(d)) == 1  # the later file wins


def test_a_place_for_each_team(tmp_path):
    d = teams_file(tmp_path, "fantasy/Mali", [ROW, ROW | {"id": 2, "name": "a"}, ROW | {"id": 3, "league": None}])
    assert [p.as_posix() for _, _, p in workshop.places([d])] == ["Mali/L/A", "Mali/L/a 2", "Mali/-/A"]


def test_colours_of_a_club():
    red = {"body": np.array([200.0, 20, 30]), "sleeve": np.array([200.0, 20, 30])}
    kit = {"p1": red | dict.fromkeys(("shorts", "collar", "socks"), np.array([244.0] * 3))}
    crest = Image.new("RGBA", (96, 96), (20, 40, 160, 255))
    got = workshop.club_colours(kit, crest)
    assert got == {"primary": "#c8141e", "secondary": "#f4f4f4", "accent": "#1428a0"}
    one = {"p1": dict.fromkeys(("body", "sleeve", "shorts", "collar", "socks"), np.array([10.0] * 3))}
    got = workshop.club_colours(one, Image.new("RGBA", (96, 96), (12, 12, 12, 255)))
    assert got == {"primary": "#0a0a0a", "secondary": "#f4f4f2", "accent": "#d4af37"}


def test_the_colours_of_the_kits_now(tmp_path):
    t = team(tmp_path / "t", 1, p1=plain(NAVY).resize((256, 256)))
    got = workshop.kit_colours({k.slot: k for k in kits.folder_kits(1, t, "")})
    assert list(got) == ["p1"] and np.abs(got["p1"]["shorts"] - NAVY).max() < 10


def test_has_a_team_a_real_shirt(tmp_path):
    t = team(tmp_path / "t", 1, p1=plain().resize((64, 64)))
    assert workshop.kit_real(t, ["p2"]) and not workshop.kit_real(t, ["p1"])
    (t / "p1" / "u1p1.ftex").unlink()
    assert not workshop.kit_real(t, [])


def test_the_scan_comes_first(tmp_path):
    with pytest.raises(FantasyError, match="scan step"):
        workshop.generic_shirts(tmp_path)
    workshop.write(tmp_path / "scan.json", {"1": {"p1": "S"}})
    assert workshop.generic_shirts(tmp_path) == {"1": {"p1": "S"}}


def test_what_every_process_needs(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(cloth, "ready", lambda: asked.append("cloth"))
    monkeypatch.setattr(workshop, "use_own", asked.append)
    workshop.ready(tmp_path)
    assert asked == [tmp_path, "cloth"]


# ---------------------------------------------------------------- prepare


GENERIC = {
    "101": {"p1": "S", "p2": "S", "g1": "S"},
    "102": {"p3": "S", "g1": "M", "p4": "S"},
    "103": {"p1": "S"},
}


@pytest.fixture
def work(game, tmp_path, monkeypatch):
    wear(monkeypatch, whole=True)
    make(game, monkeypatch)
    data = tmp_path / "data"
    logos(data)
    said = []
    w = workshop.Prepare(data, game, Web(data / "brands_cache", None, said.append), said.append)
    w.said = said
    return w


def test_teams_by_what_they_have(work):
    got = work.teams(GENERIC)
    assert {k: [(t["id"], t["todo"]) for t in v] for k, v in got.items()} == {
        ("coherent", "Serbia"): [(102, ["p3", "g1"])],
        ("fantasy", "Serbia"): [(101, workshop.ALL)],
    }
    assert work.skipped == ["103 Ghost: the game's own kits, no kitserver folder"]
    assert work.teams(GENERIC, ["Mali"]) == {}
    assert work.teams({"102": {"p4": "S"}}) == {}  # nothing of what is made


def test_an_invented_team_prepared(work):
    folder = work.country("fantasy", "Serbia", work.teams(GENERIC)["fantasy", "Serbia"])
    (t,) = workshop.teams_of(folder)
    assert np.abs(hexrgb(t["colours"]["primary"]) - NAVY).max() < 10
    assert t["motif"]["why"] == "the club's name" and t["maker"]["text"] and t["sponsor"]["text"]
    assert (folder / "crests" / "101.png").is_file()
    assert set(workshop.in_letters(folder)) == {t[k]["text"] for k in MARKS if "text" in t.get(k, {})} != set()


def test_the_kits_beside_count_as_used(work, tmp_path):
    beside = tmp_path / "beside"
    mine = {"id": 101, "name": "Me", "league": "L", "motif": {"kind": "sea"}}  # prepared now: it does not count
    info = {"sponsor": {"name": "MTS", "q": "Q7", "kind": "telecom"}, "back_sponsor": {"name": "Shop", "q": None}}
    maker = {"text": "NIKE"}
    other = mine | {"id": 5, "motif": {"kind": "peaks", "drawing": "hills"}, "maker": maker, "brand_info": info}
    old = mine | {"id": 6, "motif": {"kind": "sea"}, "maker": {}}  # as they were before the drawings
    like_real = {"id": 7, "name": "R", "league": "L", "plans": {}}
    workshop.write(beside / "paesi" / "Serbia" / "teams.json", [mine, other, old, like_real])
    assert work.beside(beside, {101}) == 2
    assert work.motifs["Serbia", "L"] == {"peaks": 1, "peaks/hills": 1, "sea": 1}
    used = work.chooser.by_league["Serbia", "L"]
    assert used == {"Nike": 1, "Q7": 1, "kind:telecom": 1, "Shop": 1}
    assert work.chooser.by_country["Serbia"] == {"Q7": 1, "Shop": 1}


def test_a_team_made_like_its_real_shirt(work):
    folder = work.country("coherent", "Serbia", work.teams(GENERIC)["coherent", "Serbia"])
    (t,) = workshop.teams_of(folder)
    assert t["sponsor"]["logo"] == "rm_102_sponsor_p1" and t["maker"]["text"] == "Puma"
    assert np.abs(t["plans"]["p1"]["base"] - NAVY).max() < 12
    assert workshop.in_letters(folder) == []


def test_teams_that_cannot_be_prepared(work, monkeypatch):
    rows = [{"id": i, "name": "X", "league": "L", "country": "Serbia", "todo": workshop.ALL} for i in (101, 999)]
    monkeypatch.setattr(kits, "folder_kits", lambda *a: [])
    work.country("fantasy", "Serbia", rows)
    monkeypatch.setattr(workshop.coherent, "team_of", lambda *a: None)
    work.country("coherent", "Serbia", [rows[0]])
    assert [s.split(": ")[1] for s in work.skipped] == [
        "no crest in the game",
        "no kit to read its colours from",
        "its real shirts cannot be read",
    ]


def test_makers_logos_and_true_logos_from_the_web(work, monkeypatch):
    from test_fantasy_brands import Market

    work.web = work.chooser.web = Market(broken=("Nike",))
    work.makers()
    have = {p.stem for p in (work.data / "logos" / "mono").iterdir()}
    assert {"puma", "adidas", "kappa"} <= have and "wd_nike" not in have
    assert work._true_logo("real_x", "good.svg") == ("real_x", "mono") and work._true_logo("real_y", "bad.svg") is None
    monkeypatch.setattr(Market, "by_name", lambda self, name: {"logo": None})
    work.makers()
    assert "wd_nike" not in {p.stem for p in (work.data / "logos" / "mono").iterdir()}


def test_names_put_right_are_said(work, monkeypatch):
    monkeypatch.setattr(workshop.corrections, "fix_names", lambda teams: ["101: A -> B"])
    work.country("fantasy", "Serbia", work.teams(GENERIC)["fantasy", "Serbia"])
    assert "101: A -> B" in work.said


def test_a_painted_team_of_the_tests_is_a_prepared_one(tmp_path):
    folder = painted(tmp_path)
    assert workshop.teams_of(folder)[0]["id"] == 101 and shirt()
