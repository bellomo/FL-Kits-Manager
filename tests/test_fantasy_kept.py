"""Every set of fantasy kits accepted for a team stays in the app, until the user deletes it: one can be chosen after
the other"""

import pytest

from flkm.fantasy import install, kept


def made(tmp_path, name, *slots, text="kit"):
    folder = tmp_path / name
    for s in slots:
        (folder / s).mkdir(parents=True)
        (folder / s / "config.txt").write_text(f"KitFile={text}{s}\n", encoding="utf-8")
    (folder / "order.ini").write_text("p1\n", encoding="utf-8")
    return folder


def test_each_set_accepted_is_another_one(tmp_path, home):
    one = kept.keep(
        home, 186, made(tmp_path, "a", "p1", "g1"), ("p1", "g1"), True, "fan\\Bologna", "2027-01-02T18:40:00"
    )
    two = kept.keep(home, 186, made(tmp_path, "b", "p1", "g1", text="other"), ("p1", "g1"), True, "Game")
    assert [k.name for k in kept.sets(home, 186)] == ["Fantasy kits #1", "Fantasy kits #2"] == [one.name, two.name]
    assert (one.slots, one.whole, one.base, one.made) == (("p1", "g1"), True, "fan\\Bologna", "2027-01-02T18:40:00")
    assert one.kits.joinpath("p1", "config.txt").read_text(encoding="utf-8") == "KitFile=kitp1\n"
    assert kept.sets(home, 98) == []


def test_the_same_kits_accepted_again_are_the_set_they_are(tmp_path, home):
    folder = made(tmp_path, "a", "p1")
    one = kept.keep(home, 186, folder, ("p1",), True, "Game")
    assert kept.keep(home, 186, folder, ("p1",), True, "Game") == one
    assert len(kept.sets(home, 186)) == 1


def test_only_some_kits(tmp_path, home):
    k = kept.keep(home, 186, made(tmp_path, "a", "p1", "p3", "g1"), ("p3", "g1"), False, "Game")
    assert sorted(f.name for f in k.kits.iterdir()) == ["g1", "p3"]
    assert k.label.endswith("(Third, Goalkeeper)") and k.label.startswith("Fantasy kits #1")


def test_the_number_of_a_set_deleted_is_not_given_again(tmp_path, home):
    kept.keep(home, 186, made(tmp_path, "a", "p1"), ("p1",), True, "Game")
    kept.delete(home, 186, "Fantasy kits #1")
    kept.delete(home, 186, "Fantasy kits #1")  # gone already
    assert kept.sets(home, 186) == []
    assert kept.keep(home, 186, made(tmp_path, "b", "p1"), ("p1",), True, "Game").name == "Fantasy kits #2"


@pytest.mark.parametrize("text", ["{", "[]", '{"slots": ["p1"]}'])
def test_a_set_that_cannot_be_read_is_left_out(tmp_path, home, text):
    k = kept.keep(home, 186, made(tmp_path, "a", "p1"), ("p1",), True, "Game")
    (k.folder / "kept.json").write_text(text, encoding="utf-8")
    (k.folder.parent / "something").mkdir()
    assert kept.sets(home, 186) == []


def test_which_set_the_game_has(tmp_path, home):
    """told by the marks of the kits: also when it is only some of the team's kits, whatever the others are"""
    k = kept.keep(home, 186, made(tmp_path, "a", "p1", "p3"), ("p3",), False, "Game")
    team = made(tmp_path, "game", "p1", "p3")
    assert kept.in_folder([k], team) is None is kept.in_folder([k], None)
    (team / "p3" / install.MARK).write_text(kept.marked("x", k.name), encoding="utf-8")
    assert kept.in_folder([k], team) == k.name
    (team / "p3" / install.MARK).write_text(kept.marked("x", "Fantasy kits #11"), encoding="utf-8")
    assert kept.in_folder([k], team) is None


def test_the_kits_of_before_the_sets_are_kept_too(tmp_path, home):
    team = made(tmp_path, "game", "p1", "g1")
    (team / "source.txt").write_text("Fantasy kits", encoding="utf-8")
    kept.adopt(home, 186, team)
    kept.adopt(home, 186, team)
    (k,) = kept.sets(home, 186)
    assert (k.name, k.whole, k.slots) == ("Fantasy kits", True, ("p1", "g1"))
    assert k.label == "Fantasy kits" and not (k.kits / "source.txt").exists()
    assert kept.keep(home, 186, made(tmp_path, "b", "p1"), ("p1",), True, "Game").name == "Fantasy kits #1"


def test_one_kit_of_a_set_deleted(tmp_path, home):
    k = kept.keep(home, 186, made(tmp_path, "a", "p1", "p3", "g1"), ("p1", "p3", "g1"), True, "Game")
    (k.kits / "order.ini").write_text("p1\np3\n", encoding="utf-8")
    assert [kept.can_delete_kit(k, s) for s in k.slots] == [True, True, False]
    kept.delete_kit(home, 186, k, "p3")
    (k,) = kept.sets(home, 186)
    assert k.slots == ("p1", "g1") and not (k.kits / "p3").exists()
    assert (k.kits / "order.ini").read_text(encoding="utf-8") == "p1\n"


def test_the_only_kit_of_a_set_deleted_with_it(tmp_path, home):
    k = kept.keep(home, 186, made(tmp_path, "a", "p3"), ("p3",), False, "Game")
    assert kept.can_delete_kit(k, "p3")
    kept.delete_kit(home, 186, k, "p3")
    assert kept.sets(home, 186) == []
