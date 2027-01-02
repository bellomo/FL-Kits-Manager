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
    for slot in chosen.slots:
        _one(staging, team_id, name, chosen.kits, slot, source)


def _one(staging: Staging, team_id: int, name: str, folder: Path, slot: str, source: str, picture=None) -> None:
    """picture: a texture of the user's in place of the kit's own, which is then no invented one"""
    kit = next(k for k in kits.folder_kits(team_id, folder, "") if k.slot == slot)
    files = {f.name: f.read_bytes() for f in (folder / slot).iterdir() if f.is_file()}
    files[install.MARK] = kept.marked(install.NOTICE, source.split(": ")[0]).encode("utf-8")
    if picture:
        files[kit.file.name] = picture
        del files[install.MARK]
    staging.add_kit(team_id, name, slot, files, kit.file.name, source)


def choose_kit(staging: Staging, team_id: int, name: str, chosen: kept.Kept, slot: str) -> None:
    """one kit of a set, whatever the others are"""
    leave_out(staging, team_id, name, slot)
    _one(staging, team_id, name, chosen.kits, slot, f"{chosen.name}: {name}")


def leave_out(staging: Staging, team_id: int, name: str, slot: str) -> None:
    """the team keeps its kit of that slot: nothing staged for it, nor set aside; the others still go in"""
    _split(staging, team_id, name)
    staging.remove(team_id, slot)
    staging.forget_aside(team_id, slot)


def set_aside(staging: Staging, team_id: int, name: str, slot: str) -> None:
    """a kit taken out of Deploy, that can be added again; the others still go in"""
    _split(staging, team_id, name)
    staging.set_aside(team_id, slot)


def _split(staging: Staging, team_id: int, name: str) -> None:
    """the team's kits staged all together become single ones"""
    if change := staging.team_for(team_id):
        alone = staging.for_team(team_id)
        for other in sorted(set(staging.team_kits(team_id)) - staging.removed(team_id)):
            if other not in alone:
                _one(staging, team_id, name, staging.path(change), other, change.source)
            elif alone[other].kind == "texture":  # of the user, over the new kit
                picture = staging.texture_path(alone[other]).read_bytes()
                _one(staging, team_id, name, staging.path(change), other, alone[other].source, picture)
        staging.remove(team_id, change.slot)
