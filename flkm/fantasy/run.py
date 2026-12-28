"""One run of the generator: its seed, and what the kits drawn so far used, so that the next ones differ.

The same teams in the same order with the same seed give the same pictures, always. What a team gets depends on the
ones drawn before it (a recipe, a print or a colour already used comes back seldom): so each team's memory is saved
with its kits (`memory`, <out>/<id>/memory.json) and the team can be drawn again by itself, identical (`recall`).
"""

import numpy as np


def pick(r, weights: dict):
    """one of the names, as likely as its weight"""
    names = list(weights)
    p = np.array([weights[n] for n in names], float)
    return names[r.choice(len(names), p=p / p.sum())]


class Run:
    def __init__(self, seed: int = 0):
        self.seed = seed
        self.variants = True  # designs in ten looks each (variants.py); not in the runs of before
        self.used: dict[
            tuple[str, str], int
        ] = {}  # (kind, name) -> times: recipes "rc", prints "pr" and "bo", looks "rv" and "pv"
        self.colours: dict[str, list] = {}  # kind of kit -> the main colours given so far
        self.plans: dict[tuple[int, str], dict] = {}  # (team, slot) -> colours and recipe of its other kits

    def rng(self, team: dict, *more: int) -> np.random.Generator:
        """the team's own dice: by its id (or its "seed"), the kit and, when it is not 0, the run's seed"""
        first = [self.seed] if self.seed else []
        return np.random.default_rng([*first, team.get("seed", team["id"]), *more])

    def count(self, kind: str, name: str) -> None:
        self.used[kind, name] = self.used.get((kind, name), 0) + 1

    def fresh(self, weights: dict, kind: str) -> dict:
        """the weights, less for what this run used already"""
        return {n: w / (1 + 3 * self.used.get((kind, n), 0)) for n, w in weights.items()}

    def made(self, kind: str) -> list:
        return self.colours.setdefault(kind, [])

    def memory(self, team_id: int) -> dict:
        """what this run remembers now, and the plans of one team, for a json file"""
        return {
            "seed": self.seed,
            "variants": self.variants,
            "used": [[k, n, v] for (k, n), v in self.used.items()],
            "colours": {k: [_plain(c) for c in v] for k, v in self.colours.items()},
            "plans": {s: {k: _plain(v) for k, v in p.items()} for (t, s), p in self.plans.items() if t == team_id},
        }

    @classmethod
    def recall(cls, memory: dict, team_id: int) -> "Run":
        """a run that remembers what `memory` says"""
        run = cls(memory["seed"])
        run.variants = memory.get("variants", False)
        run.used = {(k, n): v for k, n, v in memory["used"]}
        run.colours = {k: [_array(c) for c in v] for k, v in memory["colours"].items()}
        run.plans = {(team_id, s): {k: _array(v) for k, v in p.items()} for s, p in memory["plans"].items()}
        return run


def _plain(v):
    return {"array": v.tolist(), "type": v.dtype.str} if isinstance(v, np.ndarray) else v


def _array(v):
    return np.array(v["array"], v["type"]) if isinstance(v, dict) and "array" in v else v
