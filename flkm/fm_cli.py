r"""The `fm` command: whole Football Manager packs, without the window (one team at a time: the `kits` command).

    python -m flkm fm ids     --clubs <tsv,tsv...> --out <ids.tsv> [--review <tsv>] [--manual <tsv>] [--game <folder>]
    python -m flkm fm scan    --pack <folder> --ids <ids.tsv> --out <list.tsv> [--check]
    python -m flkm fm build   --list <list.tsv> --out <folder> [--layout fm27-3d|fm24-3d] [--country A,B]
                              [--league NAME] [--team 1,2] [--model N] [--jobs N]
    python -m flkm fm export  --out <folder> [--format 2d|3d|both] [--ids <ids.tsv>] [--country A,B] [--league NAME]
                              [--team 1,2] [--jobs N]
    python -m flkm fm measure --pack <folder> --out <template.npz>

  ids      which FM club each team of the game is, by name and league (fm_ids.py), from tables of FM clubs; the pairs
           to look at are said; --review and --manual: what the user decided
  scan     the 3D kits a pack has for the game's teams (fm_packs.py), as a list to look at and correct; --check: also of
           the pairs still to check
  build    the teams of the list converted, each a copy of its kit folder in the game with the new kits put in, and the
           lines for map.txt; teams built there before stay. --model: the team the ones without any kit in
           the game are made like (number fonts, collar). Layouts: fm27-3d (FM26, FM27), fm24-3d (FM18 to FM24)
  export   the other way round: the kits the game's teams wear as FM kit images (2d: FC'12 template, 420 px,
           transparent) and FM27 3D kits (fm_export.py); --ids: named by FM id, with the config.xml FM reads
  measure  the shape of a template of 2D kit images the app does not know (photokit/fm_measure.py), to add it

The game is only read and nothing is installed. Exit code 0, or 1 on an error or when a team of the list was not made.
"""

import argparse
from pathlib import Path

from flkm import catalog, commands, fm_export, fm_ids, fm_packs, settings
from flkm.fantasy_cli import JOBS
from flkm.photokit import PhotoKitError, fm3d, fm_measure

NEEDS = {"ids": ("clubs",), "scan": ("pack", "ids"), "build": ("list",), "export": (), "measure": ("pack",)}
EVERY = 50  # teams between two lines that say how far it is


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = commands.parser("fm", "Whole Football Manager packs. The game is only read.")
    p.add_argument("step", choices=tuple(NEEDS))
    p.add_argument("--out", required=True, help="what the step writes: a table, a folder (build, export), the measures")
    commands.add_game(p)
    p.add_argument("--clubs", type=commands.names, help="ids: tables of FM clubs (country, comp, league, fm_id, name)")
    p.add_argument("--review", help="ids: decisions on the pairs to check (fl_id, fm_id, decision: ok or no)")
    p.add_argument("--manual", help="ids: pairs made by hand, a table like the one written")
    p.add_argument("--pack", help="scan, measure: folder of the pack, unpacked")
    p.add_argument("--ids", help="scan, export: the table of the step ids")
    p.add_argument("--format", choices=(*fm_export.FORMATS, "both"), default="both", help="export: the images to make")
    p.add_argument("--check", action="store_true", help="scan: also the pairs still to check")
    p.add_argument("--list", help="build: the list of the step scan, or one by hand (fl_id, slot, image)")
    p.add_argument("--layout", choices=tuple(fm3d.LAYOUTS), default="fm27-3d", help="build: the FM version's layout")
    commands.add_teams(p, "build, export: ")
    p.add_argument("--model", type=int, help="build: the team whose home kit the teams without kits are made like")
    p.add_argument("--jobs", type=int, default=JOBS, help=f"build, export: how many at the same time (default: {JOBS})")
    args = p.parse_args(argv)
    lost = [f"--{n}" for n in NEEDS[args.step] if not getattr(args, n)]
    if lost:
        p.error(f"{args.step} needs {' and '.join(lost)}")
    return args


def ids(args, say) -> int:
    teams = catalog.load(settings.game_folder(args.game)).teams
    pairs = fm_ids.decided(
        fm_ids.pair(teams, fm_ids.read_clubs(args.clubs)),
        fm_ids.read_review(args.review) if args.review else {},
        fm_ids.read_table(args.manual) if args.manual else [],
    )
    fm_ids.write_table(args.out, pairs)
    check = [p for p in pairs if p.status != "sure"]
    for p in check:
        say(f"check: {p.team_id} {p.name} = {p.fm_id} {p.fm_name}?")
    lone = len({t.id for t in teams if fm_ids.in_a_league(t)} - {p.team_id for p in pairs})
    say(f"{len(pairs)} teams paired, {len(check)} to check, {lone} without a club: {args.out}")
    return 0


def scan(args, say) -> int:
    pack, table = fm_packs.read(args.pack), fm_ids.read_table(args.ids)
    found, unknown = fm_packs.teams(pack, table, args.check)
    fm_packs.write_list(args.out, found, table)
    if unknown:
        say(f"FM clubs of no team: {', '.join(unknown)}")
    say(f"{len(pack)} clubs in the pack, {len(found)} teams, {sum(map(len, found.values()))} kits: {args.out}")
    return 0


def told(say):
    def progress(done: int, total: int, team: str) -> None:
        if done % EVERY == 0 or done == total:
            say(f"{done} of {total} teams")

    return progress


def build(args, say) -> int:
    found = fm_packs.read_list(args.list)
    cat = catalog.load(settings.game_folder(args.game))
    if args.country or args.league or args.team:
        asked = {t.id for t in commands.chosen(cat.teams, args)}
        found = {t: kits for t, kits in found.items() if t in asked}
        if not found:
            raise PhotoKitError(f"none of those teams is in {Path(args.list).name}")
    made = fm_packs.build(cat, found, args.out, args.layout, say, args.jobs, told(say), args.model)
    say(f"{len(made)} teams of {len(found)}, {sum(map(len, made.values()))} kits: {args.out}")
    return 0 if len(made) == len(found) else 1


def export(args, say) -> int:
    cat = catalog.load(settings.game_folder(args.game))
    teams = commands.chosen(cat.teams, args)
    ids = {p.team_id: p.fm_id for p in fm_ids.read_table(args.ids) if p.status == "sure"} if args.ids else {}
    kinds = tuple(fm_export.FORMATS) if args.format == "both" else (args.format,)
    tell = told(say)
    done = fm_export.export(cat, teams, args.out, kinds, ids, lambda n, of: tell(n, of, ""), jobs=args.jobs)
    for note in done.notes:
        say(f"not made: {note}")
    if done.skipped:
        say(f"no kits in the game: {', '.join(done.skipped)}")
    say(f"{done.images} images of {done.teams} teams: {args.out}")
    return 1 if done.notes else 0


def measure(args, say) -> int:
    m = fm_measure.measure(args.pack)
    for name, place in m.landmarks.items():
        say(f"{name}: {', '.join(f'{v:.1f}' for v in place) if name != 'axis' else place}")
    say(f"{m.images} images: {', '.join(map(str, fm_measure.save(m, args.out)))}")
    return 0


def main(argv: list[str], out=print) -> int:
    args = parse_args(argv)
    try:
        return {"ids": ids, "scan": scan, "build": build, "export": export, "measure": measure}[args.step](args, out)
    except (PhotoKitError, commands.NotThere, OSError) as e:
        out(f"error: {e}")
        return 1
