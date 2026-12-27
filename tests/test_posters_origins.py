"""The poster of the shirts inspired by the towns."""

import json
from types import SimpleNamespace

import pytest

from fake_posters import FakeShirts, has, kit
from flkm.posters import PosterError, art, origins


def test_the_texts_are_read_in_their_order(tmp_path):
    file = tmp_path / "texts.txt"
    file.write_text("# note\n\n7 | sea | The bay | Waves.\n3 | river | The Nile | Lines.\n", encoding="utf-8")
    assert list(origins.texts(file).items()) == [
        (7, ("sea", "The bay", "Waves.")),
        (3, ("river", "The Nile", "Lines.")),
    ]


@pytest.mark.parametrize("line", ["7 | sea | The bay", "x | sea | The bay | Waves."])
def test_a_wrong_line_is_said(tmp_path, line):
    (tmp_path / "texts.txt").write_text(f"# note\n{line}\n", encoding="utf-8")
    with pytest.raises(PosterError, match="texts.txt, line 2"):
        origins.texts(tmp_path / "texts.txt")


def country(folder, teams, kits, name="teams.json", out="out"):
    folder.mkdir(parents=True)
    (folder / name).write_text(json.dumps(teams), encoding="utf-8")
    for team, slots in kits.items():
        (folder / out / str(team)).mkdir(parents=True)
        (folder / out / str(team) / "kit.json").write_text(json.dumps(slots), encoding="utf-8")


def motif(kind, **more):
    return {"kind": kind, "why": f"{kind}, 1 km away", **more}


def test_which_shirt_has_the_motif_is_read_in_the_data_folders(tmp_path):
    city = {"texture": "city"}
    old, new = tmp_path / "old", tmp_path / "new"
    teams = [{"id": 1, "motif": motif("sea")}, {"id": 2, "motif": motif("river")}, {"id": 3}, {"id": 4, "motif": None}]
    country(old / "A _ B", teams, {1: {"p1": city}, 2: {"p1": {}, "p3": city}, 3: {"p1": city}}, "teams3.json", "out2")
    (old / "A _ B" / "current.txt").write_text("out2\n", encoding="utf-8")
    teams = [{"id": 1, "motif": motif("domes", drawing="crescents")}, {"id": 5, "motif": motif("sea")}]
    country(new / "A & B", [*teams, {"id": 6, "motif": motif("sea")}], {1: {"p2": city}, 5: {"p1": {}}})
    assert origins.motifs([old, new], "A & B") == {
        1: origins.Motif("domes", "p2", "domes, 1 km away", "crescents"),  # the later folder wins
        2: origins.Motif("river", "p3", "river, 1 km away", None),
    }  # 5 has no shirt with a motif, 6 no kits
    assert origins.motifs([old, new], "Nowhere") == {}


@pytest.mark.parametrize(
    "kind, drawing, text, shown",
    [
        ("anchors", "cargo", "The anchors are the port.", "The ships are the port."),
        ("anchors", None, "The anchors are the port.", "The anchors are the port."),
        ("domes", "crescents", "The dome is the mosque's.", "The crescents are the mosque's."),
        ("castle", "tower", "The walls are old.", "The walls are old."),
    ],
)
def test_the_text_speaks_of_the_drawing_there_is(kind, drawing, text, shown):
    assert origins.as_drawn(text, origins.Motif(kind, "p1", "", drawing)) == shown


def test_the_entries_follow_the_texts_and_the_missing_ones_are_said():
    teams = [SimpleNamespace(id=i, name=f"T{i}") for i in range(1, 6)]
    found = {i: origins.Motif("sea", "p2", "the sea", None) for i in (1, 2, 3, 4)}
    known = {3: ("sea", "Bay", "Waves."), 1: ("sea", "Port", "Waves."), 2: ("river", "Nile", "Lines.")}
    kits = {i: [kit(i, "p1"), kit(i, "p2")] for i in (1, 2, 3)} | {4: [kit(4, "p1")]}
    entries, notes = origins.entries(teams, lambda t: kits[t.id], found, known)
    assert [(e.team, e.kit.slot, e.place) for e in entries] == [("T3", "p2", "Bay"), ("T1", "p2", "Port")]
    assert notes == ["T2 (2): no text for sea: the sea", "T4: it no longer has the shirt with the motif"]


def entry(n, kind="sea", text="The waves are the bay's."):
    return origins.Entry(f"Team {n}", kit(n), kind, "The bay", text)


def test_different_motifs_come_first():
    found = [entry(1), entry(2), entry(3, "river"), entry(4)]
    assert [e.team for e in origins.varied(found)] == ["Team 1", "Team 3", "Team 2", "Team 4"]


@pytest.mark.parametrize("n", range(1, 9))
def test_a_poster_of_one_to_eight_teams(n):
    shirts = FakeShirts({"p1": (201, 1, 1)})
    picture = origins.poster([entry(i) for i in range(n)], shirts, None, "Serie A", "Italy", ("KITS", "HERE"))
    assert picture.size == (art.W, art.H) and len(shirts.asked[0]) == n and has(picture, (201, 1, 1))


def test_a_text_too_long_for_its_place_is_still_drawn_small():
    long = entry(1, text="A sentence that goes on and on about the history of the town. " * 40)
    picture = origins.poster([long] * 8, FakeShirts(), None, "Serie A", "Italy", ("KITS", "HERE"))
    assert has(picture, origins.PALE)
