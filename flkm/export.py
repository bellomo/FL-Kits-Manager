"""Export kits: the kits of the teams chosen (by team, league or country, any mix) into one zip, ready to install in
FL27 on another computer:

    SiderAddons/content/kits/<the team's kit folder, as map.txt names it>/...   (p1, g1, config.txt, order.ini...)
    map.txt                                                                     (the lines of the exported teams)

Only teams with a kitserver folder (the ones map.txt lists, the app's own included) are exported; a team whose kits
are in the game's own files is left out (the other computer's game has them). The game is only read.
"""

import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

from flkm.catalog import Team, _fold

KITS_IN_ZIP = "SiderAddons/content/kits/"
MAP_HEADER = (
    "# Kits exported by FL Kits Manager: copy SiderAddons into the game folder, then add these lines to\n"
    "# SiderAddons\\content\\kits\\map.txt (a team listed twice takes the last line).\n"
)


@dataclass
class Exported:
    exported: list[Team] = field(default_factory=list)  # their kits are in the zip
    skipped: list[Team] = field(default_factory=list)  # no kitserver folder: kits in the game's own files


def chosen_teams(teams: list[Team], team_ids=(), leagues=(), countries=()) -> list[Team]:
    """the teams with one of these ids, in one of these leagues or of one of these countries, by name, each once"""
    ids, leagues, countries = set(team_ids), set(leagues), set(countries)
    found = [t for t in teams if t.id in ids or t.league in leagues or t.country in countries]
    return sorted(found, key=lambda t: _fold(t.name))


def kit_folder(catalog, team_id: int) -> tuple[str, Path] | None:
    """(the folder as map.txt names it, its path) of the team's kitserver folder, None without one"""
    entry = catalog.kit_map.entries.get(team_id) if catalog.kit_map else None
    path = catalog.kit_map.path_of(team_id) if entry else None
    return (entry.folder, path) if path is not None and path.is_dir() else None


def export_kits(catalog, teams: list[Team], target: Path) -> Exported:
    """the zip of the kits of the teams (see above) written to target (no zip when no team has a kit folder)"""
    done = Exported()
    folders = {}
    for team in teams:
        found = kit_folder(catalog, team.id)
        if found:
            folders[team.id] = found
            done.exported.append(team)
        else:
            done.skipped.append(team)
    if not done.exported:
        return done
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for team in done.exported:
            name, path = folders[team.id]
            inside = KITS_IN_ZIP + PureWindowsPath(name).as_posix() + "/"
            for f in sorted(p for p in path.rglob("*") if p.is_file()):
                z.write(f, inside + f.relative_to(path).as_posix())
            lines.append(f'{team.id},"{name}"  # {team.name}')
        z.writestr("map.txt", MAP_HEADER + "\n".join(lines) + "\n")
    return done
