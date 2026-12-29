"""The `status` command: which kits every team of the game has now, and where they come from, as a list by league.

    python -m flkm status [--game <game folder>] [--country A,B] [--league NAME] [--team 1,2] --out <file.md>

Everything is read in the game (map.txt, the teams' kit folders); nothing is written there. A team counts once, by the
folder its line of map.txt names (KINDS). A team in FantasyKits whose real shirts were kept, and only its generic ones
made anew, counts where the real ones come from, as the comment of its line says, with the kits made anew beside it.
The fantasy kits the app deployed are marked in their folders (fantasy/install.py): a team with all its shirts so counts
as a fantasy one.
"""

import datetime
import re
from collections import Counter, defaultdict
from pathlib import Path

from flkm import catalog, commands, settings
from flkm.catalog import NATIONAL_TEAM
from flkm.fantasy.install import TOP as FANTASY
from flkm.fantasy.install import fantasy_slots
from flkm.game import kitmap

KINDS = {
    "fm3d": "Football Manager 3D",
    "app": "Made with FL Kits Manager",
    "photos": "From photos",
    "fan": "Fan kits",
    "pack": "Real kits of a pack",
    "drawn": "Drawn by Mod Studio",
    "fantasy": "Fantasy kits",
    "game": "The game's own",
    "none": "No kits at all",
}
# others: a pack. In this order they took the place of one another
FOLDERS = {"FotoKits3": "fm3d", kitmap.APP_FOLDER: "app", "fan": "fan", "FotoKits": "photos"}
SHIRTS = {"p1", "p2", "p3"}
_ANEW = re.compile(r"- fantasy: ([^|]*)")
_WAS = re.compile(r'was: "([^"\\]*)')  # the folders of the team's lines before, in no order of time


def source(entry: kitmap.Entry | None) -> tuple[str, tuple[str, ...]]:
    """(kind, the kits made anew among real ones) of a team's line of map.txt"""
    if entry is None:
        return "game", ()
    tops, anew = [entry.folder.split("\\")[0]], ()
    if tops == [FANTASY]:
        slots, tops = _ANEW.search(entry.comment), _WAS.findall(entry.comment)
        anew = tuple(s.strip() for s in slots.group(1).split(",")) if slots else ()
        if not anew or not tops or SHIRTS <= set(anew):
            return "fantasy", ()
    kind = next((kind for top, kind in FOLDERS.items() if top in tops), None)
    return kind or ("drawn" if entry.comment.endswith(" made") else "pack"), anew


def of_team(cat: catalog.Catalog, team: catalog.Team) -> tuple[str, tuple[str, ...]]:
    """source of a team's line; "none" for a team without a line that the game's own files have no kit of either"""
    entry = cat.kit_map.entries.get(team.id)
    kind, anew = source(entry)
    folder = cat.kit_map.path_of(team.id) if kind == "app" else None
    if folder and folder.is_dir() and (anew := tuple(fantasy_slots(entry, folder))):  # marked by the app's deploy
        shirts = {d.name for d in folder.glob("p[0-9]")}
        return ("fantasy", ()) if shirts <= set(anew) else (kind, anew)
    return ("none" if kind == "game" and not cat.kits(team.id) else kind), anew


def _place(team: catalog.Team) -> tuple[int, str]:
    """the league's place in the list, and its name"""
    if team.league == NATIONAL_TEAM:
        return 1, "National teams"
    return (0, f"{team.country or 'No country'} - {team.league}") if team.league else (2, "No league")


def _table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)] + [""]


def _named(team: catalog.Team, kind: str, anew: tuple, cat: catalog.Catalog) -> str:
    text = f"{team.name.strip()} ({team.id})"
    if kind in ("game", "none"):
        return text
    slots = Counter(k.slot[0] for k in cat.kits(team.id) if k.file)
    return f"{text} {slots['p']}+{slots['g']}" + (f" [fantasy: {', '.join(anew)}]" if anew else "")


def counts(cat: catalog.Catalog, teams=None) -> Counter:
    """how many teams (default: all) of each kind, in the order of KINDS"""
    found = Counter(of_team(cat, t)[0] for t in (cat.teams if teams is None else teams))
    return Counter({k: found[k] for k in KINDS if found[k]})


def report(cat: catalog.Catalog, day: datetime.date, some=None) -> str:
    """the list, of some teams or of all"""
    teams = [(t, *of_team(cat, t)) for t in (cat.teams if some is None else some)]
    kinds, total = list(counts(cat, some).items()), len(teams)
    which = "all " if total == len(cat.teams) else ""
    leagues = defaultdict(list)
    for row in teams:
        leagues[_place(row[0])].append(row)
    places = sorted(leagues)
    real = [p for p in places if p[0] == 0]

    def among(kind: str) -> int:
        return sum(any(k == kind for _, k, _ in leagues[p]) for p in real)

    share = [[KINDS[k], n, among(k), f"{100 * n / total:.1f}%"] for k, n in kinds]
    anew = [a for _, _, a in teams if a]
    out = [
        "# Kits in the game",
        "",
        f"{day.isoformat()}, {which}{total} teams, read in map.txt by FL Kits Manager (`python -m flkm status`).",
        "",
        *_table(
            ["Kits", "Teams", "Leagues", "Share"],
            [*share, ["**Total**", f"**{total}**", f"**{len(real)}**", "**100%**"]],
        ),
        f"{len(anew)} teams keep their real kits and have only the generic ones made anew ({sum(map(len, anew))} kits,"
        " in brackets below): they count where the real ones come from.",
        "",
        "## Leagues",
        "",
        *_table(
            ["League", "Teams", *(KINDS[k] for k, _ in kinds)],
            [[p[1], len(leagues[p]), *(Counter(r[1] for r in leagues[p])[k] or "-" for k, _ in kinds)] for p in places],
        ),
        "## Teams",
        "",
        "In round brackets the team's id, then its players' kits + goalkeepers'.",
        "",
    ]
    for p in places:
        out += [f"### {p[1]} ({len(leagues[p])})", ""]
        rows = sorted(leagues[p], key=lambda r: r[0].name.strip().lower())
        for kind, _ in kinds:
            some = [_named(t, k, a, cat) for t, k, a in rows if k == kind]
            if some:
                out.append(f"- **{KINDS[kind]} ({len(some)}):** {', '.join(some)}")
        out.append("")
    return "\n".join(out)


def main(argv: list[str], out=print) -> int:
    p = commands.parser("status", "The kits every team has now, by league. The game is only read.")
    commands.add_game(p)
    commands.add_teams(p)
    p.add_argument("--out", required=True, help="the list, a Markdown file")
    args = p.parse_args(argv)
    try:
        cat = catalog.load(settings.game_folder(args.game))
        teams = commands.chosen(cat.teams, args)
        Path(args.out).write_text(report(cat, datetime.date.today(), teams), encoding="utf-8")
    except (commands.NotThere, OSError) as e:
        out(f"error: {e}")
        return 1
    for kind, n in counts(cat, teams).items():
        out(f"{KINDS[kind]}: {n}")
    out(f"{len(teams)} teams: {args.out}")
    return 0
