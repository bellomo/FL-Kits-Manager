"""Which kits are painted together, and in what order: a league stays in one run, so that its shirts do not repeat.

Always the same groups, whatever the number of processes, so the same teams and seed give the same pictures:
- invented kits: the leagues of a country, the largest first, shared among three runs; the goalkeepers after all the
  shirts, by league, in groups of 30;
- coherent kits: league by league, by id, at most 12 teams a run.
One team asked by itself is painted from what its run remembered (memory.json): the others' kits stay as they are and
its own change only by what was changed in teams.json. Without a memory, or with `alone`, it has a run of its own."""

import json
import traceback
from pathlib import Path

from flkm.fantasy import FantasyError, paint
from flkm.fantasy.plan import SHIRTS
from flkm.fantasy.run import Run
from flkm.fantasy.workshop import in_league, logos_of, teams_of

SHARES, KEEPERS, COHERENT = 3, 30, 12


def _by_league(teams) -> list[list[dict]]:
    leagues: dict = {}
    for t in teams:
        leagues.setdefault(t["league"], []).append(t)
    return list(leagues.values())


def _parts(teams, n) -> list[list[dict]]:
    return [teams[i : i + n] for i in range(0, len(teams), n)]


def groups(folder: Path, what="all", alone=False, leagues=None) -> tuple[list, list]:
    """(shirts, keepers): each a list of runs, a run [(team, slots)]; keepers come after the shirts. what: all, shirts
    or keepers; leagues: only theirs (None: all)"""
    teams = [t for t in teams_of(folder) if in_league(t, leagues)]
    if any("plans" not in t and not set(SHIRTS) <= set(t["todo"]) for t in teams):
        raise FantasyError(f"{folder}: prepared without the plans of the real shirts: run the prepare step again")
    invented = [t for t in teams if "plans" not in t]
    real = sorted((t for t in teams if "plans" in t), key=lambda t: (t["league"], t["id"]))
    if alone:
        first, last = [[t] for t in invented], [[t] for t in invented]
        runs = [[t] for t in real]
    else:
        shares: list[list] = [[] for _ in range(SHARES)]
        for league in sorted(_by_league(invented), key=len, reverse=True):
            min(shares, key=len).extend(league)
        first = [s for s in shares if s]
        last = _parts(sorted(invented, key=lambda t: t["league"]), KEEPERS)
        runs = [p for league in _by_league(real) for p in _parts(league, COHERENT)]
    wanted = {"all": "pg", "shirts": "p", "keepers": "g"}[what]
    shirts = [[(t, [s for s in t["todo"] if s[0] == "p" and "p" in wanted]) for t in g] for g in first]
    shirts += [[(t, [s for s in t["todo"] if s[0] in wanted]) for t in g] for g in runs]
    keepers = [[(t, [s for s in t["todo"] if s[0] == "g" and "g" in wanted]) for t in g] for g in last]
    return tuple([k for g in gs if (k := [(t, slots) for t, slots in g if slots])] for gs in (shirts, keepers))


def _known(run: Run, team: dict, slots, out: Path) -> None:
    """what the run must know of the team's other shirts"""
    if "plans" in team:
        run.plans |= {(team["id"], s): p for s, p in team["plans"].items()}
    elif slots[0][0] == "g":
        paint.drawn(run, team, out)


def paint_group(job) -> list[tuple[int, str | None]]:
    """one run: [(team id, what went wrong or None)]"""
    data, out, seed, group = job
    run, logos, done = Run(seed), logos_of(data), []
    for team, slots in group:
        try:
            _known(run, team, slots, out)
            for s in slots:
                paint.paint(run, team, s, out, logos)
            done.append((team["id"], None))
        except Exception:  # noqa: BLE001 one team's trouble must not stop the others
            done.append((team["id"], traceback.format_exc()[-400:]))
    return done


def paint_again(job) -> list[tuple[int, str | None]]:
    """teams by themselves, each from its own memory; seed None: the one they were painted with"""
    data, made, out, team, slots = job
    file = made / str(team["id"]) / "memory.json"
    memory = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if slots[0] not in memory:
        return paint_group((data, out, 0, [(team, slots)]))
    try:
        for part in ([s for s in slots if s in SHIRTS], [s for s in slots if s not in SHIRTS]):
            if part:
                run = Run.recall(memory[part[0]], team["id"]) if part[0] in memory else Run()
                _known(run, team, part, out)
                for s in part:
                    paint.paint(run, team, s, out, logos_of(data))
        return [(team["id"], None)]
    except Exception:  # noqa: BLE001 as above
        return [(team["id"], traceback.format_exc()[-400:])]


def replay(job) -> list[tuple[int, str | None]]:
    """every kit from its memory, into another folder: are they the same pictures?"""
    data, made, out, team, slots = job
    bad = []
    for s in slots:
        try:
            paint.replay(team, s, made, out, logos_of(data))
            name = Path(str(team["id"])) / f"{s}.png"
            if (made / name).read_bytes() != (out / name).read_bytes():
                bad.append(f"{s} is another picture")
        except (OSError, KeyError) as e:
            bad.append(f"{s}: cannot be painted again ({e!r})")
    return [(team["id"], ", ".join(bad) or None)]
