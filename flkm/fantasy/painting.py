"""Which kits are painted together, and in what order: a league stays in one run, so that its shirts do not repeat.

The colours and designs of a run are decided first, one kit after the other (decide_group); then its pictures are
painted, many at once (paint_kit). paint_group does both in turn, and gives the same kits.

Always the same groups, whatever the number of processes, so the same teams and seed give the same pictures:
- invented kits: the leagues of a country, the largest first, shared among three runs; the goalkeepers after all the
  shirts, by league, in groups of 30;
- coherent kits: league by league, by id, at most 12 teams a run.
One team asked by itself is painted from what its run remembered (memory.json): the others' kits stay as they are and
its own change only by what was changed in teams.json. Without a memory, or with `alone`, it has a run of its own."""

import json
import traceback
from pathlib import Path

from flkm.fantasy import FantasyError, cloth, paint
from flkm.fantasy.plan import SHIRTS
from flkm.fantasy.run import Run
from flkm.fantasy.workshop import in_league, logos_of, teams_of

SHARES, KEEPERS, COHERENT = 3, 30, 12


_listener: dict = {"said": lambda what: None, "stopped": lambda: False}


def listen(said, stopped) -> None:
    """in this process: said((team id, slot)) hears of every kit as it begins, stopped() ends a run between two kits"""
    _listener.update(said=said, stopped=stopped)


def remembered(folder: Path, league: str, ids, kind: str) -> dict | None:
    """what a run for some teams of a league must know of the others, painted before: their last run's memory (kind: p
    the shirts, g the keepers), all but its very last kit; None without others"""
    found = []
    for t in teams_of(folder):
        file = folder / "out" / str(t["id"]) / "memory.json"
        if t["league"] == league and t["id"] not in ids and file.is_file():
            known = json.loads(file.read_text(encoding="utf-8"))
            found += [m for s, m in known.items() if s[0] == kind]
    return max(found, key=lambda m: sum(n for *_, n in m["used"]), default=None)


def _by_league(teams) -> list[list[dict]]:
    leagues: dict = {}
    for t in teams:
        leagues.setdefault(t["league"], []).append(t)
    return list(leagues.values())


def _parts(teams, n) -> list[list[dict]]:
    return [teams[i : i + n] for i in range(0, len(teams), n)]


def groups(folder: Path, what="all", alone=False, leagues=None, ids=None) -> tuple[list, list]:
    """(shirts, keepers): each a list of runs, a run [(team, slots)]; keepers come after the shirts. what: all, shirts
    or keepers; leagues: only theirs (None: all); ids: only these teams (None: all)"""
    teams = [t for t in teams_of(folder) if in_league(t, leagues) and (ids is None or t["id"] in ids)]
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


def _begun(job) -> tuple[Run, list]:
    """(the run, its teams) of a job"""
    _, _, seed, group, *memory = job
    if memory and memory[0]:
        return Run.recall(memory[0] | {"seed": seed, "plans": {}}, 0), group
    return Run(seed), group


def decide_group(job) -> tuple[list[tuple], list[tuple[int, str]]]:
    """one run without its pictures: the colours and designs of all its kits, one after the other so that they do not
    repeat. ([a job of paint_kit for each kit], [(team id, what went wrong)]): the kits can then be painted in any
    order, many at once, and are the same as paint_group's"""
    data, out, *_ = job
    (run, group), kits, wrong = _begun(job), [], []
    small = cloth.sketch()
    for team, slots in group:
        try:
            _known(run, team, slots, out)
            for s in slots:
                with cloth.reshaped(small):
                    memory = paint.decide(run, team, s)
                kits.append((data, out, team, s, memory))
        except Exception:  # noqa: BLE001 one team's trouble must not stop the others
            wrong.append((team["id"], traceback.format_exc()[-400:]))
    return kits, wrong


def paint_kit(job) -> tuple[int, str, dict | None, str | None]:
    """(team id, slot, what paint.note must write, what went wrong or None): the picture of a kit decided before. The
    note is for the one process that gives out the work: more may be at the same team. Stopped: neither"""
    data, out, team, slot, memory = job
    if _listener["stopped"]():
        return team["id"], slot, None, None
    _listener["said"]((team["id"], slot))
    try:
        info = paint.paint_picture(Run.recall(memory, team["id"]), team, slot, out, logos_of(data))
        return team["id"], slot, info, None
    except Exception:  # noqa: BLE001 as above
        return team["id"], slot, None, traceback.format_exc()[-400:]


def paint_group(job) -> list[tuple[int, str | None]]:
    """one run: [(team id, what went wrong or None)]; a stopped one leaves out the teams it did not finish. A fifth
    part of the job: what it remembers from the start (remembered)"""
    data, out, *_ = job
    (run, group), logos, done = _begun(job), logos_of(data), []
    for team, slots in group:
        try:
            _known(run, team, slots, out)
            for s in slots:
                if _listener["stopped"]():
                    return done
                _listener["said"]((team["id"], s))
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
