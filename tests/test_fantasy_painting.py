import json

import numpy as np
import pytest
from fake_cloth import team, wear

from flkm.fantasy import FantasyError, paint, painting, workshop
from flkm.fantasy.workshop import ALL

PLANS = {
    s: {"base": [1, 2, 3], "c1": [9, 9, 9], "recipe": "clean", "shorts": [1, 1, 1], "socks": [1, 1, 1]}
    for s in ("p1", "p2")
}


def country(tmp_path, rows):
    d = tmp_path / "data" / "fantasy" / "Land"
    d.mkdir(parents=True, exist_ok=True)
    (d / "teams.json").write_text(json.dumps(rows), encoding="utf-8")
    return d


def rows(n, league, first=1, **more):
    return [{"id": first + i, "name": f"T{first + i}", "league": league} | more for i in range(n)]


def ids(runs):
    return [[t["id"] for t, _ in g] for g in runs]


def test_leagues_stay_together_and_keepers_come_after(tmp_path):
    d = country(tmp_path, rows(3, "B") + rows(40, "A", 10) + rows(2, "C", 60) + rows(1, "D", 70))
    shirts, keepers = painting.groups(d)
    assert ids(shirts) == [list(range(10, 50)), [1, 2, 3], [60, 61, 70]]
    assert [len(g) for g in keepers] == [30, 16] and keepers[0][0][1] == ["g1", "g2"]
    assert all(s == ["p1", "p2", "p3"] for g in shirts for _, s in g)
    assert painting.groups(d, "shirts")[1] == [] and painting.groups(d, "keepers")[0] == []
    alone, _ = painting.groups(d, alone=True)
    assert len(alone) == 46


def test_teams_with_real_shirts_by_league_twelve_a_run(tmp_path):
    d = country(tmp_path, rows(14, "A", todo=["p3", "g1"], plans=PLANS) + rows(1, "B", 50, todo=["g1"], plans=PLANS))
    shirts, keepers = painting.groups(d)
    assert [len(g) for g in shirts] == [12, 2, 1] and shirts[0][0][1] == ["p3", "g1"] and keepers == []
    assert ids(painting.groups(d, "shirts")[0]) == [list(range(1, 13)), [13, 14]]
    assert len(painting.groups(d, alone=True)[0]) == 15


def test_prepared_before_the_plans_were_there(tmp_path):
    d = country(tmp_path, rows(1, "A", todo=["p3"]))
    with pytest.raises(FantasyError, match="prepare step again"):
        painting.groups(d)


# ---------------------------------------------------------------- one run


@pytest.fixture
def world(tmp_path, monkeypatch):
    """two prepared teams, on the whole made-up cloth"""
    wear(monkeypatch, whole=True)
    data = tmp_path / "data"
    monkeypatch.setattr(painting, "logos_of", lambda d: workshop.Logos(tmp_path / "logos"))
    return data, [team(tmp_path, i) | {"todo": ALL} for i in (7, 8)]


def test_a_run_begins_from_what_the_teams_painted_before_have(world, tmp_path):
    data, (a, b) = world
    folder = country(tmp_path, [a, b])
    out = folder / "out"
    painting.paint_group((data, out, 0, [(a, ["p1", "p2"])]))
    first = painting.remembered(folder, b["league"], {8}, "p")
    assert first["used"] and painting.remembered(folder, b["league"], {8}, "g") is None
    assert painting.remembered(folder, b["league"], {7, 8}, "p") is None  # no others
    assert painting.paint_group((data, out, 0, [(b, ["p1"])], first)) == [(8, None)]
    known = json.loads((out / "8" / "memory.json").read_text())["p1"]["used"]
    assert known == first["used"]  # what the other team has counts from the start


def png(folder, t, s):
    return (folder / str(t) / f"{s}.png").read_bytes()


def test_a_run_again_and_a_team_by_itself(world, tmp_path):
    data, (a, b) = world
    out, again = tmp_path / "out", tmp_path / "again"
    group = [(a, ["p1", "p2"]), (b, ["p1"])]
    assert painting.paint_group((data, out, 0, group)) == [(7, None), (8, None)]
    assert painting.paint_again((data, out, again, b, ["p1"])) == [(8, None)]
    assert png(out, 8, "p1") == png(again, 8, "p1")  # from its memory: also what the other team had got
    assert painting.replay((data, out, again, a, ["p1", "p2"])) == [(7, None)]
    memory = json.loads((out / "7" / "memory.json").read_text())
    assert list(memory) == ["p1", "p2"]


def test_kits_decided_together_and_painted_in_any_order_are_the_same(world, tmp_path):
    data, (a, b) = world
    turn, apart = tmp_path / "turn", tmp_path / "apart"
    group = [(a, ["p1", "p2"]), (b, ["p1", "p3"])]
    painting.paint_group((data, turn, 0, group))
    kits, wrong = painting.decide_group((data, apart, 0, group))
    assert [(t["id"], s) for *_, t, s, _ in kits] == [(7, "p1"), (7, "p2"), (8, "p1"), (8, "p3")] and wrong == []
    for kit in kits[::-1]:
        team_id, slot, info, why = painting.paint_kit(kit)
        assert why is None and png(turn, team_id, slot) == png(apart, team_id, slot)
        paint.note(apart, team_id, slot, info, kit[-1])
    for t in ("7", "8"):
        for name in ("kit.json", "memory.json"):
            assert (turn / t / name).read_bytes() == (apart / t / name).read_bytes()


def test_a_kit_that_cannot_be_decided_painted_or_waited_for(world, tmp_path, monkeypatch):
    data, (a, b) = world
    kits, wrong = painting.decide_group((data, tmp_path, 0, [({"id": 7}, ["p1"]), (b, ["p1"])]))
    assert [i for i, _ in wrong] == [7] and "KeyError" in wrong[0][1] and len(kits) == 1
    assert "FileNotFoundError" in painting.paint_kit((*kits[0][:2], b | {"crest": "none.png"}, *kits[0][3:]))[3]
    monkeypatch.setitem(painting._listener, "stopped", lambda: True)
    assert painting.paint_kit(kits[0]) == (8, "p1", None, None)
    assert painting.paint_group((data, tmp_path, 0, [(a, ["p1"])])) == []


def test_a_team_without_memory_has_a_run_of_its_own(world, tmp_path):
    data, (a, _) = world
    assert painting.paint_again((data, tmp_path / "none", tmp_path / "out", a, ["p1"])) == [(7, None)]
    assert (tmp_path / "out" / "7" / "p1.png").is_file()


def stub(monkeypatch):
    """painting without painting: what is asked"""
    asked = []

    def fake(run, t, slot, out, logos):
        if t.get("broken"):
            raise ValueError("no crest")
        asked.append((t["id"], slot, sorted(s for i, s in run.plans if i == t["id"]), run.seed))
        (out / str(t["id"])).mkdir(parents=True, exist_ok=True)
        (out / str(t["id"]) / f"{slot}.png").write_bytes(f"{slot}{t.get('look', '')}".encode())

    monkeypatch.setattr(paint, "paint", fake)
    monkeypatch.setattr(paint, "drawn", lambda run, t, out: run.plans.update({(t["id"], s): {} for s in ("p1", "p2")}))
    return asked


def test_the_run_knows_the_teams_other_shirts(tmp_path, monkeypatch):
    asked = stub(monkeypatch)
    plans = {s: {k: np.array(v) if k != "recipe" else v for k, v in p.items()} for s, p in PLANS.items()}
    real, invented = {"id": 1, "plans": plans}, {"id": 2}
    painting.paint_group((tmp_path, tmp_path / "out", 4, [(real, ["p3"]), (invented, ["g1"]), (invented, ["p1"])]))
    assert asked == [(1, "p3", ["p1", "p2"], 4), (2, "g1", ["p1", "p2"], 4), (2, "p1", ["p1", "p2"], 4)]


def test_one_teams_trouble_does_not_stop_the_others(tmp_path, monkeypatch):
    stub(monkeypatch)
    done = painting.paint_group(
        (tmp_path, tmp_path / "out", 0, [({"id": 1, "broken": 1}, ["p1"]), ({"id": 2}, ["p1"])])
    )
    assert "no crest" in done[0][1] and done[1] == (2, None)


def memory(made, *slots):
    (made / "5").mkdir(parents=True)
    kept = {"seed": 3, "used": [], "colours": {}, "plans": {}}
    from flkm.fantasy.run import Run

    kept = Run(3).memory(5)
    (made / "5" / "memory.json").write_text(json.dumps(dict.fromkeys(slots, kept)))


def test_shirts_and_keeper_each_from_their_own_memory(tmp_path, monkeypatch):
    asked = stub(monkeypatch)
    memory(tmp_path / "made", "p1", "p2")
    job = (tmp_path, tmp_path / "made", tmp_path / "out", {"id": 5}, ["p1", "p2", "g1"])
    assert painting.paint_again(job) == [(5, None)]
    assert [(s, seed) for _, s, _, seed in asked] == [("p1", 3), ("p2", 3), ("g1", 0)]
    ((_, wrong),) = painting.paint_again((*job[:3], {"id": 5, "broken": 1}, ["p1"]))
    assert "no crest" in wrong


def test_a_kit_that_is_another_picture_now(tmp_path, monkeypatch):
    stub(monkeypatch)
    memory(tmp_path / "made", "p1", "p2")
    for s in ("p1", "p2"):
        (tmp_path / "made" / "5" / f"{s}.png").write_bytes(s.encode())
    job = (tmp_path, tmp_path / "made", tmp_path / "out")
    assert painting.replay((*job, {"id": 5}, ["p1", "p2"])) == [(5, None)]
    ((_, wrong),) = painting.replay((*job, {"id": 5, "look": "new"}, ["p1", "p2", "g1"]))
    assert "p1 is another picture, p2 is another picture, g1: cannot be painted again" in wrong
