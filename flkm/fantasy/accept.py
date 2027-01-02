"""The fantasy kits the user accepts: kept as one more set of the team (kept.py) and put among the changes that wait for
Deploy; a set kept is chosen again the same way. All the team's kits when they are all new, else only the new ones,
beside the ones it has. Each has a mark in its folder (install.MARK): from it `status`, the posters and the next
generation know that it is an invented one, and the team's page which set it is of."""

from pathlib import Path

from flkm.fantasy import install, kept
from flkm.fantasy.job import Made
from flkm.game import kits
from flkm.staging import Staging


def stage(staging: Staging, made: Made, home: Path, base: str) -> int:
    """the team's new kits kept and staged; how many. base: where the team's kits come from now, or will (Kits from)"""
    team = made.look
    _stage(staging, team.id, team.name, kept.keep(home, team.id, made.built, made.slots, made.whole, base))
    return len(made.slots)


def choose(staging: Staging, team_id: int, name: str, chosen: kept.Kept, home: Path, now: str) -> None:
    """a set kept in place of what is staged for the team, on the kits it was made for (now: what the game has)"""
    drop(staging, team_id)
    if not chosen.whole and chosen.base != now:
        below = next((k for k in kept.sets(home, team_id) if k.name == chosen.base), None)
        if below:
            choose(staging, team_id, name, below, home, now)
        elif not chosen.base.startswith(kept.SOURCE):  # a set since deleted: on what the game has
            staging.add_source(team_id, name, chosen.base)
    _stage(staging, team_id, name, chosen)


def drop(staging: Staging, team_id: int) -> None:
    """nothing staged any more of where the team's kits come from, nor fantasy kits; other kits of the user stay"""
    for slot in ["source", "team", *staged_sets(staging, team_id)]:
        staging.remove(team_id, slot)


def staged_set(staging: Staging, team_id: int) -> str | None:
    """the set of the single fantasy kits staged; the newest, when they are of more"""
    return max(staged_sets(staging, team_id).values(), key=kept.number, default=None)


def staged_sets(staging: Staging, team_id: int) -> dict[str, str]:
    """slot -> the set of the single fantasy kits staged"""
    its = {slot: c.source.split(": ")[0] for slot, c in staging.for_team(team_id).items() if c.kind == "kit"}
    return {slot: name for slot, name in its.items() if name.startswith(kept.SOURCE)}


def _stage(staging: Staging, team_id: int, name: str, chosen: kept.Kept) -> None:
    source, mark = f"{chosen.name}: {name}", kept.marked(install.NOTICE, chosen.name)
    if chosen.whole:
        change = staging.add_team(team_id, name, chosen.kits, source)
        for slot in chosen.slots:
            (staging.path(change) / slot / install.MARK).write_text(mark, encoding="utf-8")
        return
    found = {k.slot: k for k in kits.folder_kits(team_id, chosen.kits, "")}
    for slot in chosen.slots:
        files = {f.name: f.read_bytes() for f in (chosen.kits / slot).iterdir() if f.is_file()}
        files[install.MARK] = mark.encode("utf-8")
        staging.add_kit(team_id, name, slot, files, found[slot].file.name, source)
