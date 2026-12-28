"""Another motif on a shirt already painted (remotif.py): only the drawing changes, or the shirt is left as it is."""

import json

import numpy as np
import pytest
from fake_cloth import team, wear
from PIL import Image

from flkm.fantasy import cloth, drawings, paint, plan, remotif
from flkm.fantasy.colour import hexrgb
from flkm.fantasy.marks import Logos
from flkm.fantasy.run import Run

NEW = {"kind": "sea", "why": "typical of the country", "town": None}


@pytest.fixture
def made(tmp_path, monkeypatch):
    """(team, slot, its line of kit.json, its picture, logos): a shirt with the motif of its town all over"""
    wear(monkeypatch, whole=True)
    logos = Logos(tmp_path / "logos")
    t = team(tmp_path)
    slot = plan.city_slot(Run(), t)
    t["kits"] = {slot: {"recipe": "tone_all", "print": "city"}}
    info = paint.paint(Run(), t, slot, tmp_path / "out", logos)
    assert info["texture"] == "city"
    with Image.open(tmp_path / "out" / "7" / f"{slot}.png") as im:
        return t, slot, info, np.asarray(im.convert("RGB")), logos


def test_only_the_drawing_changes(made):
    t, slot, info, now, logos = made
    got, motif, why = remotif.change(t, slot, info, now, NEW, logos)
    assert why is None and motif["kind"] == "sea" and got.shape == now.shape
    moved = (got != now).any(-1)
    assert moved.any()
    for zone in ("shorts", "socks", "collar", "cuff"):
        assert not moved[cloth.ZONE[zone]].any()


def test_what_was_corrected_by_hand_stays(made):
    t, slot, info, now, logos = made
    by_hand = now.copy()
    by_hand[1690:1720, 110:140] = (1, 2, 3)  # on the shorts
    got, _, why = remotif.change(t, slot, info, by_hand, NEW, logos)
    assert why is None and (got[1690:1720, 110:140] == (1, 2, 3)).all()


def test_a_shirt_that_does_not_come_out_as_it_is_is_left(made):
    t, slot, info, now, logos = made
    other = now.copy()
    other[1300:1500, 900:1150] = 255 - other[1300:1500, 900:1150]
    got, _, why = remotif.change(t, slot, info, other, NEW, logos)
    assert got is None and why.startswith("does not come out as it is")
    assert remotif.change(t, slot, info | {"collar": -1}, now, NEW, logos)[2] == "another collar"
    same = {"kind": t["motif"]["kind"], "why": "another reason"}
    assert remotif.change(t, slot, info, now, same, logos)[2] == "the motif does not show"


def test_the_drawing_that_hides_the_marks_least(made, monkeypatch):
    t, slot, info, now, logos = made
    few = dict(list(drawings.VARIANTS["sea"].items())[:2])
    monkeypatch.setitem(drawings.VARIANTS, "sea", few)
    real, seen = paint.compose, []

    def compose(run, team_, slot_, logos_, choices=None):
        out = real(run, team_, slot_, logos_, choices)
        if team_.get("motif_was"):
            seen.append(remotif.named(team_["motif"])[1])
            choices["hidden"] = [h + (0.3 if len(seen) < 3 else 0.0) for h in choices["hidden"]]
        return out

    monkeypatch.setattr(paint, "compose", compose)
    _, motif, why = remotif.change(t, slot, info, now, NEW, logos)
    assert len(seen) == 3 and seen[0] == "first" and motif["drawing"] == seen[2] and why is None
    monkeypatch.setattr(remotif, "WORSE", -9.0)
    got, _, why = remotif.change(t, slot, info, now, NEW, logos)
    assert got is None and why.startswith("the marks would read worse")


def test_the_first_kits_had_the_tape_on_a_straight_ridge(made, tmp_path):
    t, slot, info, _, logos = made
    first = t | {"maker": t["maker"] | {"ridge": remotif.RIDGES[0]}}
    picture, _ = paint.compose(Run(), first, slot, logos)
    now = np.asarray(picture)
    got, _, why = remotif.change(t, slot, info, now, NEW, logos)
    assert why is None and got is not None
    plain = {k: v for k, v in t.items() if k != "maker"}  # no maker, no tape: nothing to try
    info = paint.paint(Run(), plain, slot, tmp_path / "plain", logos)
    with Image.open(tmp_path / "plain" / "7" / f"{slot}.png") as im:
        now = np.asarray(im)
    assert remotif.change(plain, slot, info, now, NEW, logos)[2] is None


def test_a_shirt_with_no_marks_in_one_colour(made, tmp_path):
    t, slot, *_, logos = made
    bare = {k: v for k, v in t.items() if k not in ("maker", "sponsor")}
    info = paint.paint(Run(), bare, slot, tmp_path / "bare", logos)
    with Image.open(tmp_path / "bare" / "7" / f"{slot}.png") as im:
        now = np.asarray(im)
    assert remotif.change(bare, slot, info, now, NEW, logos)[2] is None


def test_the_plan_as_kit_json_says_it(tmp_path, monkeypatch):
    wear(monkeypatch, whole=True)
    t = team(tmp_path)
    slot = plan.city_slot(Run(), t)
    now = np.zeros((2048, 2048, 3), np.int16)
    info = {"base": "#c01020", "c1": "#f4f4f2", "element": "tone_all"}
    p = remotif._planned(t, slot, info, now)
    traced = {"variant": 0, "print_variant": 0}  # a shirt of before the looks
    assert p["opts"] == {"print": "city"} | traced and p["recipe"] == "tone_all" and p["from"] is None
    other = next(s for s in ("p1", "p2", "p3") if s != slot)
    assert remotif._planned(t, other, info, now)["opts"] == traced
    assert remotif._planned(t | {"kits": {slot: {"acc": "#00ff00"}}}, slot, info, now)["acc"].tolist() == [0, 255, 0]
    red, white, dark = (hexrgb(c) for c in ("#c01020", "#f4f4f2", "#101418"))
    assert remotif._accent(t, "p3", red, white).tolist() == [244, 244, 242]
    assert remotif._accent(t, "p3", white, red).sum() < 700
    assert np.array_equal(remotif._accent(t, "p1", dark, white), white)  # the accent is the shirt's own colour


def test_a_run_that_draws_only_the_motif():
    run = remotif._Same()
    assert run.fresh({"a": 1, "b": 2}, "pr") == {"city": 1.0} and run.fresh({"a": 1}, "rc") == {"a": 1}


# ---------------------------------------------------------------- one team


def job(tmp_path, t, motif=NEW, game=None):
    return tmp_path / "out", tmp_path / "new", t, motif, Logos(tmp_path / "logos"), game


def test_a_team_and_what_is_said_of_it(made, tmp_path, monkeypatch):
    t, slot, *_ = made
    before = (tmp_path / "out" / "7" / f"{slot}.png").read_bytes()
    row = remotif.one(job(tmp_path, t))
    assert "left" not in row and row["slot"] == slot and row["was"] == t["motif"] and row["motif"]["kind"] == "sea"
    assert (tmp_path / "new" / "7" / f"{slot}.png").is_file()
    assert (tmp_path / "out" / "7" / f"{slot}.png").read_bytes() == before
    assert remotif.one(job(tmp_path, t, t["motif"]))["left"] == "the same drawing"
    assert remotif.one(job(tmp_path, t | {"id": 9}))["left"] == "no shirt with a motif"
    monkeypatch.setattr(remotif, "change", lambda *_: (None, NEW, "because"))
    assert remotif.one(job(tmp_path, t))["left"] == "because"
    monkeypatch.setattr(remotif, "change", lambda *_: 1 / 0)
    assert "ZeroDivisionError" in remotif.one(job(tmp_path, t))["left"]


def test_only_the_shirt_that_is_in_the_game(made, tmp_path, monkeypatch):
    t, slot, _, now, _ = made
    folder = tmp_path / "game"

    class Kit:
        def __init__(self, picture):
            self.slot, self.seen = slot, picture

        def picture(self, _):
            return Image.fromarray(self.seen)

    assert remotif.one(job(tmp_path, t, game=""))["left"] == "not in the game"
    assert remotif.installed(now, 7, slot, folder) == "not in the game"
    folder.mkdir()
    monkeypatch.setattr(remotif.kits, "folder_kits", lambda *_: [Kit(now)])
    assert remotif.installed(now, 7, slot, folder) is None
    assert "left" not in remotif.one(job(tmp_path, t, game=str(folder)))
    other = now.copy()
    other[1200:1400, 900:1100] = 255 - other[1200:1400, 900:1100]
    monkeypatch.setattr(remotif.kits, "folder_kits", lambda *_: [Kit(other)])
    assert remotif.one(job(tmp_path, t, game=str(folder)))["left"].startswith("another picture in the game")
    monkeypatch.setattr(remotif.kits, "folder_kits", lambda *_: [])
    assert remotif.installed(now, 7, slot, folder) == "not in the game"


def test_kit_json_says_which_shirt_has_the_motif():
    assert remotif.slot_of({"p1": {"texture": "maze"}, "p3": {"texture": "city"}}) == "p3"
    assert remotif.slot_of({}) is None
    assert json.dumps(remotif.named({"kind": "sea"})) == '["sea", "first"]'
