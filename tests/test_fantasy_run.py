import numpy as np

from flkm.fantasy.run import Run, pick


def test_pick_follows_the_weights():
    r = np.random.default_rng(1)
    got = [pick(r, {"never": 0, "always": 2}) for _ in range(20)]
    assert set(got) == {"always"}


def test_the_dice_depend_on_team_kit_and_seed():
    def first(seed, team, n):
        return Run(seed).rng(team, n).random()

    a = {"id": 5}
    assert first(0, a, 1) == first(0, a, 1)
    assert len({first(0, a, 1), first(1, a, 1), first(2, a, 1), first(0, a, 2), first(0, {"id": 6}, 1)}) == 5
    assert first(0, {"id": 5, "seed": 9}, 1) == first(0, {"id": 9}, 1)  # a team's own seed


def test_what_was_used_comes_back_seldom():
    run = Run()
    run.count("rc", "stripes")
    assert run.fresh({"stripes": 4, "hoops": 4}, "rc") == {"stripes": 1, "hoops": 4}
    assert run.fresh({"stripes": 4}, "pr") == {"stripes": 4}  # another kind


def test_a_run_is_remembered_whole_through_json():
    import json

    run = Run(3)
    run.count("pr", "maze")
    run.made("thirds").append(np.array([1, 2, 3], np.float32))
    run.plans[7, "p1"] = {"base": np.array([9.0, 8, 7]), "recipe": "clean"}
    run.plans[8, "p1"] = {"base": np.zeros(3)}  # another team's: not in this memory
    back = Run.recall(json.loads(json.dumps(run.memory(7))), 7)
    assert back.seed == 3 and back.used == {("pr", "maze"): 1}
    assert back.colours["thirds"][0].dtype == np.float32 and back.colours["thirds"][0].tolist() == [1, 2, 3]
    assert list(back.plans) == [(7, "p1")] and back.plans[7, "p1"]["recipe"] == "clean"
    assert back.plans[7, "p1"]["base"].tolist() == [9, 8, 7]
