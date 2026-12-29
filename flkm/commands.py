"""What the commands without the window share (cli.py lists them): the options --game, --country, --league and --team,
that mean the same in each, options from a file, and which teams of the game they choose."""

import argparse
import difflib

from flkm.catalog import Team, _fold

MANY = 40  # names: more than these are not all said


class NotThere(ValueError):
    """a country, a league or a team that is not there"""


def names(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def numbers(value: str) -> list[int]:
    try:
        return [int(v) for v in names(value)]
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"whole numbers, with commas between them; not: {value}") from e


def parser(name: str, description: str) -> argparse.ArgumentParser:
    """of a command: @<file> stands for the options in a file, one on each line; # begins a note"""
    p = argparse.ArgumentParser(
        prog=f"FLKitsManager {name}",
        description=description,
        fromfile_prefix_chars="@",
        epilog="@<file>: options from a file, one on each line. The exit code is 0, or 1 on an error.",
    )
    p.convert_arg_line_to_args = lambda line: [line] if line.strip() and line[0] != "#" else []
    return p


def add_game(p: argparse.ArgumentParser) -> None:
    p.add_argument("--game", help="folder of SP Football Life 2027 (default: the one the window uses)")


def add_teams(p: argparse.ArgumentParser, of: str = "") -> None:
    """of: the step they are for, when not for all"""
    p.add_argument("--country", type=names, help=f"{of}only these countries, with commas")
    p.add_argument("--league", action="append", help=f"{of}only this league, as the game calls it (again for more)")
    p.add_argument("--team", type=numbers, help=f"{of}only these teams, by id, with commas")


def named(asked, there, what: str) -> set[str]:
    """the names asked, folded (no capitals, no accents); raises NotThere for one that is not among those there"""
    wanted, known = {_fold(n): n for n in asked}, {_fold(n): n for n in there}
    if lost := [f for f in wanted if f not in known]:
        said = f"no {what} {', '.join(wanted[f] for f in lost)}"
        if len(known) <= MANY:
            said += f". There are: {', '.join(sorted(known.values()))}"
        elif near := difflib.get_close_matches(lost[0], known, 5):
            said += f". The nearest: {', '.join(known[f] for f in near)}"
        raise NotThere(said)
    return set(wanted)


def teams_there(asked, there) -> set[int]:
    """the ids asked; raises NotThere for one that is not among those there"""
    there = set(there)
    if lost := [str(i) for i in asked if i not in there]:
        raise NotThere(f"no team {', '.join(lost)}")
    return set(asked)


def chosen(teams: list[Team], args) -> list[Team]:
    """the teams --country, --league and --team ask for, all when none is given"""
    if args.team:
        ids = teams_there(args.team, (t.id for t in teams))
    for asked, what in ((args.country, "country"), (args.league, "league")):
        if asked:
            of = {t.id: getattr(t, what) or f"No {what}" for t in teams}
            wanted = named(asked, of.values(), what)
            teams = [t for t in teams if _fold(of[t.id]) in wanted]
    if args.team:
        teams = [t for t in teams if t.id in ids]
    if not teams:
        raise NotThere("none of those teams is in the countries and leagues asked")
    return teams
