"""The fantasy kits the user keeps, among the changes that wait for Deploy: all the team's kits when they are all
new, else only the new ones, beside the real ones it has. Each has a mark in its folder (install.MARK): from it
`status`, the posters and the next generation know that it is an invented one."""

from flkm.fantasy import install
from flkm.fantasy.job import Made
from flkm.game import kits
from flkm.staging import Staging

SOURCE = "Fantasy kits"


def stage(staging: Staging, made: Made) -> int:
    """the team's new kits staged; how many"""
    team = made.look
    source = f"{SOURCE}: {team.name}"
    for slot in made.slots:
        (made.built / slot / install.MARK).write_text(install.NOTICE, encoding="utf-8")
    if made.whole:
        staging.add_team(team.id, team.name, made.built, source)
        return len(made.slots)
    found = {k.slot: k for k in kits.folder_kits(team.id, made.built, "")}
    for slot in made.slots:
        files = {f.name: f.read_bytes() for f in (made.built / slot).iterdir() if f.is_file()}
        staging.add_kit(team.id, team.name, slot, files, found[slot].file.name, source)
    return len(made.slots)
