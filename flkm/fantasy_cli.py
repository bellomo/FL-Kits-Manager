r"""The `fantasy` command: invented kits, for the user alone, in place of the generic ones; no window.

    python -m flkm fantasy <step> [--game <game folder>] [--data <folder>] [--country A,B] [--league NAME]
                               [--team 1,2] [--jobs N]

The short way: `make`, from the fake kits the teams wear now to the folders ready for the game, and the control sheets;
nothing goes into the game. --country, --league (more than once for more leagues), --team: only those; the other teams
of a league stay as they are, and what they have is not given again. --redo: also the kits that are fantasy already;
--real: every kit, the real ones too; --kits home,away,third,goalkeeper: only those, the team's others stay.

The steps, in order (each can be run again; what a step makes is in the data folder, workshop.py says where):
  scan      which teams have generic shirts, and which shirts (reads the game)             -> scan.json
  fonts     not needed: the app has its number and name fonts; cuts them again from the game's kits, and those are used
            from then on                                                                   -> fonts\
  prepare   colours, crest, town's motif, maker and sponsors of each team; the marks of the real shirts, for the teams
            that have some; the corrections made by hand (asks Wikidata and Wikimedia Commons, slowly; --offline: only
            what was asked before)                                                    -> <kind>\<country>\teams.json
            --beside <data folder>: the kits made there, in the game already, count too: a league does not get the
            same sponsors and motifs again; more folders with commas, the newest first
            --again: only the logos, of the teams prepared already: those the site refused, busy, are asked for again,
            those refused by eye since then go; says which teams to paint again
  logo      adds a logo found by hand: --name <name> --file <picture> or --commons "File:....svg"; --on-white takes the
            white between its letters away too, --box x0,y0,x1,y1 (hundredths) keeps only a part
  sponsors  looks at a folder of your own sponsors' logos (--sponsors <folder>): whom each is for, what goes nowhere and
            which would not look well. make and prepare take the same --sponsors: those come first, and with
            --only-sponsors there are no others. README, "Your own sponsors", says how the folder is made
  paint     the textures                                                                   -> out\<id>\<slot>.png
            --only shirts|keepers; --seed N (default 0: other numbers give other kits); --alone: each team by itself, so
            that it does not depend on the others; --team: only those teams, from what their run remembered
            (with --seed or --alone: anew, each by itself);
            --out <folder>: elsewhere, in the same folders; --replay: paints every kit again from its memory and says
            whether the pictures are the same (into --out, which it needs)
  sheet     control sheets: the kits worn; with --close, the chests beside the real one     -> sheets\
  build     the teams' kitserver folders (reads the game)                                  -> install\
  install   into the game, content\kits\FantasyKits and two marked blocks of map.txt, which is backed up; --dry: says
            what it would do. The game must be closed
  check     the game's files against the pictures
  undo      takes the teams' lines out of map.txt: they go back to the kits they had

The same data, teams and seed give the same pictures, pixel by pixel. Exit code 0, or 1 on an error or when check,
paint or build found something wrong (said on the last lines).
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

from flkm import catalog, commands, mannequin, settings
from flkm.fantasy import (
    answers,
    FantasyError,
    fontstore,
    install,
    job,
    kitfiles,
    logofiles,
    paint,
    painting,
    scan,
    sheets,
    workshop,
)
from flkm.fantasy.plan import KITS
from flkm.fantasy.sponsorfolder import SponsorFolder
from flkm.fantasy.web import Web, fetch
from flkm.game import kitmap
from flkm.game.files import GameFiles

STEPS = ("make", "scan", "fonts", "prepare", "logo", "sponsors", "paint", "sheet", "build", "install", "check", "undo")
JOBS = job.JOBS


def _kits(value: str) -> tuple[str, ...]:
    """the kits named, as slots"""
    asked = [n.lower() for n in commands.names(value)]
    if not asked or set(asked) - set(job.CHOICE):
        raise argparse.ArgumentTypeError(f"{', '.join(job.CHOICE)}, with commas between them; not: {value}")
    return tuple(s for name, slots in job.CHOICE.items() if name in asked for s in slots)


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = commands.parser("fantasy", "Invented kits in place of the generic ones.")
    p.add_argument("step", choices=STEPS)
    commands.add_game(p)
    commands.add_teams(p)
    p.add_argument("--data", help="folder of the work (default: fantasy, in the app's data folder)")
    p.add_argument("--jobs", type=int, default=JOBS, help=f"processes at the same time (default: {JOBS})")
    p.add_argument("--offline", action="store_true", help="prepare, logo: nothing is asked on the web")
    p.add_argument("--banks", action="store_true", help="prepare: banks may be sponsors too (default: none)")
    p.add_argument("--sponsors", help="make, prepare: a folder of your own sponsors' logos: they come first")
    p.add_argument("--only-sponsors", action="store_true", help="make, prepare: no sponsors but those of --sponsors")
    p.add_argument("--redo", action="store_true", help="make: also the kits that are fantasy already")
    p.add_argument("--real", action="store_true", help="make: every kit of the teams, the real ones too")
    p.add_argument("--kits", type=_kits, help=f"make: only these kits: {', '.join(job.CHOICE)} (default: all)")
    p.add_argument("--again", action="store_true", help="prepare: only the logos, of the teams prepared already")
    p.add_argument(
        "--beside", type=commands.names, default=[], help="prepare: other data folders, of kits in the game already"
    )
    p.add_argument("--name", help="logo: its name")
    p.add_argument("--file", help="logo: the picture")
    p.add_argument("--commons", help="logo: its title on Wikimedia Commons")
    p.add_argument("--on-white", action="store_true", help="logo: the white between its letters goes too")
    p.add_argument("--box", type=commands.numbers, help="logo: only this part, in hundredths: x0,y0,x1,y1")
    p.add_argument("--only", choices=("all", "shirts", "keepers"), default="all", help="paint: only these kits")
    p.add_argument("--seed", type=int, default=0, help="paint: other kits for the same teams (default 0)")
    p.add_argument("--alone", action="store_true", help="paint: each team by itself")
    p.add_argument("--replay", action="store_true", help="paint: every kit again from its memory, and compare")
    p.add_argument("--out", help="paint: elsewhere than in the country's folder")
    p.add_argument("--close", action="store_true", help="sheet: the chests, beside the real one")
    p.add_argument("--dry", action="store_true", help="install: only say what it would do")
    args = p.parse_args(argv)
    if args.step == "logo" and not (args.name and bool(args.file) != bool(args.commons)):
        p.error("logo needs --name and one of --file and --commons")
    if args.box and len(args.box) != 4:
        p.error("--box is x0,y0,x1,y1")
    if args.replay and not args.out:
        p.error("--replay needs --out: the pictures made again go there")
    if args.step == "make" and (args.out or args.replay or args.again or args.only != "all"):
        p.error("make goes with none of --out, --replay, --again, --only")
    if args.kits and args.step != "make":
        p.error("--kits goes with make")
    if args.league and args.again:
        p.error("--again works on whole countries, not with --league")
    if args.only_sponsors and not args.sponsors:
        p.error("--only-sponsors needs --sponsors")
    if args.sponsors and (args.again or args.step not in ("make", "prepare", "sponsors")):
        p.error("--sponsors goes with make, prepare (not with --again) and sponsors")
    if args.step == "sponsors" and not args.sponsors:
        p.error("sponsors needs --sponsors: the folder to look at")
    if args.seed < 0 or args.jobs < 1:
        p.error("--seed is 0 or more, --jobs 1 or more")
    return args


class Command:
    def __init__(self, args, out):
        self.args, self.say = args, out
        self.data = Path(args.data) if args.data else settings.home() / "fantasy"
        self.wrong = 0

    # ---------------------------------------------------------------- what the steps share

    @property
    def game(self) -> Path:
        return settings.game_folder(self.args.game)

    def pool(self):
        if self.args.jobs == 1:
            workshop.use_own(self.data)
            return workshop.Inline()
        return ProcessPoolExecutor(self.args.jobs, initializer=workshop.use_own, initargs=(self.data,))

    def painters(self):
        job.measured(self.game)
        if self.args.jobs == 1:
            workshop.ready(self.data)
            return workshop.Inline()
        return ProcessPoolExecutor(self.args.jobs, initializer=workshop.ready, initargs=(self.data,))

    def folders(self) -> list[Path]:
        found = workshop.folders(self.data, self.args.country)
        if not found:
            raise FantasyError(f"nothing prepared in {self.data}")
        return found

    def _wanted(self, team: dict) -> bool:
        return workshop.in_league(team, self.args.league)

    def places(self) -> list[tuple]:
        """(folder, team, place) of the teams asked"""
        asked = self.args.team
        found = [
            x for x in workshop.places(self.folders()) if self._wanted(x[1]) and (not asked or x[1]["id"] in asked)
        ]
        if not found:
            raise FantasyError("none of those teams is prepared")
        return found

    def told(self, results) -> int:
        """says what went wrong, team by team; how many teams there were"""
        n = 0
        for n, (team, error) in enumerate(results, 1):
            if error:
                self.wrong += 1
                self.say(f"{team}: {error}")
            if n % 200 == 0:
                self.say(f"{n} teams")
        return n

    # ---------------------------------------------------------------- the steps

    def make(self) -> str:
        """from the kits the teams wear to the folders ready for the game (job.py), and the control sheets"""
        a = self.args
        teams = commands.chosen(catalog.load(self.game).teams, a)
        with self.pool() as pool:
            chosen = job.looks(self.game, teams, pool).values()
        names_ = {look.id: look.name for look in chosen}
        options = job.Options(a.redo, a.real, a.banks, a.seed, self._sponsors(), a.only_sponsors, a.kits or KITS)
        get = None if a.offline else fetch
        made = job.Job(
            self.game, self.data, chosen, options, lambda e: self._heard(e, names_), None, a.jobs, get, a.beside
        ).run()
        if not made:
            return "nothing to make: no fake kits there (--redo: also those that are fantasy already; --real: all)"
        a.team = list(made)
        self.sheet()
        return f"{len(made)} teams done, in {self.data}; nothing is in the game: look at the sheets, then run install"

    def _heard(self, event, names_: dict) -> None:
        if isinstance(event, job.Step):
            self.say(f"== {event.text}")
        elif isinstance(event, job.Line):
            self.say(f"  {event.text}")
        elif isinstance(event, job.Wait):
            self.say(f"  {event.site} does not answer: asked again in {event.seconds:.0f} s")
        elif isinstance(event, job.Problem) or event.state != "working":
            what = event.kind if isinstance(event, job.Problem) else event.state
            self.say(f"  {event.id} {names_[event.id]}: {what}: {event.text}")
            self.wrong += what == "failed"

    def _sponsors(self) -> Path | None:
        return Path(self.args.sponsors) if self.args.sponsors else None

    def sponsors(self) -> str:
        """what is in the user's folder of sponsors, before any kit is made"""
        found = SponsorFolder(self._sponsors(), catalog.load(self.game).teams).check(self.data / "logos")
        for line in found.found:
            self.say(line)
        for line in found.warnings:
            self.say(f"  look at: {line}")
        for line in found.problems:
            self.say(f"  not used: {line}")
        self.wrong += len(found.problems)
        return f"{len(found.problems)} not used, {len(found.warnings)} to look at"

    def scan(self) -> str:
        base = install.base_map(install.map_file(self.game))
        with self.pool() as pool:
            found = scan.scan(base, pool)
        workshop.write(self.data / "scan.json", found)
        return f"{len(found)} teams with generic shirts, {sum(map(len, found.values()))} shirts"

    def fonts(self) -> str:
        missing = fontstore.build(install.map_file(self.game).parent, self.data / "fonts")
        for team in missing:
            self.say(f"not in this game: the font of {team}")
        return f"{len(fontstore.load(self.data / 'fonts'))} fonts"

    def _web(self) -> Web:
        return Web(self.data / "brands_cache", None if self.args.offline else fetch, self.say, ready=answers.ready())

    def prepare(self) -> str:
        job.measured(self.game)
        workshop.use_own(self.data)
        generic = workshop.generic_shirts(self.data)
        if self.args.team:
            raise FantasyError("prepare works on whole countries: a league's teams share out the sponsors")
        work = workshop.Prepare(
            self.data,
            self.game,
            self._web(),
            self.say,
            banks=self.args.banks,
            sponsors=self._sponsors(),
            only=self.args.only_sponsors,
        )
        if self.args.again:
            return self._logos_again(work)
        found = work.teams(generic, self.args.country, self.args.league)
        if self.args.league:
            if not found:
                raise FantasyError(
                    f"no team with generic shirts in {', '.join(self.args.league)}: is it the game's name?"
                )
            work.beside(self.data, {t["id"] for rows in found.values() for t in rows})  # its other leagues
        now = {int(t) for t in generic}
        for folder in self.args.beside:
            n = work.beside(Path(folder), now)
            self.say(f"{n} teams beside them")
        teams = 0
        for (kind, country), rows in found.items():
            folder = work.country(kind, country, rows, self.args.league)
            made = [t for t in workshop.teams_of(folder) if self._wanted(t)]
            teams += len(made)
            self.say(f"{country}: {len(made)} teams ({kind})")
            letters = workshop.in_letters(folder)
            if letters:
                self.say(f"  written in letters, no logo: {', '.join(letters)}")
        for team_id, name, why in work.skipped:
            self.say(f"left out: {team_id} {name}: {why}")
        for why in [*work.web.missed.values(), *work.unanswered()]:
            self.say(f"  no answer: {why}")
        return f"{teams} teams prepared"

    def _logos_again(self, work) -> str:
        n = 0
        for folder in self.folders():
            if changed := work.again(folder):
                n += len(changed)
                self.say(f"{folder.name}, to paint again: --team {','.join(map(str, changed))}")
        return f"{n} teams with other logos"

    def logo(self) -> str:
        a = self.args
        if a.file and not Path(a.file).is_file():
            raise FantasyError(f"no picture {a.file}")
        picture = Path(a.file) if a.file else self._web().picture(a.commons)
        try:
            logofiles.prepare(picture, self.data / "logos", a.name, a.on_white, a.box)
        except (OSError, ValueError) as e:
            raise FantasyError(f"the picture cannot be read: {e}") from e
        return f"{self.data / 'logos'}: {a.name}, better as {logofiles.mode(self.data / 'logos', a.name)}"

    def _out(self, folder: Path) -> Path:
        return Path(self.args.out) / folder.relative_to(self.data) if self.args.out else folder / "out"

    def paint(self) -> str:
        a = self.args
        with self.painters() as pool:
            if a.replay or a.team:
                n = self._some(pool)
            else:
                rounds = ([], [])
                for d in self.folders():
                    for jobs, runs in zip(rounds, painting.groups(d, a.only, a.alone, a.league)):
                        jobs += [(self.data, self._out(d), a.seed, g) for g in runs]
                for jobs in rounds:  # the keepers after all the shirts: they must differ from them
                    self.told(r for done in pool.map(painting.paint_group, jobs) for r in done)
                n = len({team["id"] for jobs in rounds for *_, group in jobs for team, _ in group})
        self._hard_to_read()
        return f"{n} teams painted" if not a.replay else f"{n} teams painted again, {self.wrong} not the same"

    def _hard_to_read(self) -> None:
        for d, team, _ in self.places():
            file = self._out(d) / str(team["id"]) / "kit.json"
            for slot, info in (json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}).items():
                if marks := paint.hard_to_read(info):
                    self.say(f"hard to read: {team['id']} {team['name']} {slot}: {', '.join(marks)}")

    def _some(self, pool) -> int:
        """teams by themselves: each needs only its own memory"""
        jobs, other = [], (self.args.alone or self.args.seed) and not self.args.replay
        for d, team, _ in self.places():
            made = d / "out"
            wanted = {"all": "pg", "shirts": "p", "keepers": "g"}[self.args.only]
            slots = [s for s in team["todo"] if s[0] in wanted]
            if slots and other:  # other kits than those it has: not from its memory
                jobs.append((self.data, self._out(d), self.args.seed, [(team, slots)]))
            elif slots:
                jobs.append((self.data, made, self._out(d), team, slots))
        work = painting.replay if self.args.replay else painting.paint_group if other else painting.paint_again
        return self.told(r for done in pool.map(work, jobs) for r in done)

    def sheet(self) -> str:
        close, base = self.args.close, None
        if close:
            base = install.base_map(install.map_file(self.game))
        elif mannequin.use(GameFiles(self.game)) is None:
            raise FantasyError("the game's models cannot be read")
        rows: dict[Path, list[Image.Image]] = {}
        for d, team, _ in self.places():
            made = d / "out" / str(team["id"])
            if not kitfiles.slots_of(made):
                continue
            if close:
                real = base.path_of(team["id"])
                row = sheets.close(made, team, real, workshop.logos_of(self.data), team["todo"])
            else:
                row = sheets.worn(made, f"{team['id']} {team['name']}", team["todo"])
            rows.setdefault(d, []).append(row)
        for d, r in rows.items():
            for f in sheets.save(r, d / "sheets", "close" if close else "kits"):
                self.say(str(f))
        return f"{sum(map(len, rows.values()))} teams"

    def build(self) -> str:
        store = fontstore.store(self.data)
        info = fontstore.load(store)
        base = install.base_map(install.map_file(self.game))
        given = {}
        for d in self.folders():  # a league's teams share out the fonts: all of them, also when few are asked
            given |= fontstore.give(workshop.teams_of(d), info)
        jobs = [(d, t, rel, base.path_of(t["id"]), given[t["id"]], store, info) for d, t, rel in self.places()]
        with self.pool() as pool:
            n = self.told(pool.map(job.build_team, jobs))
        return f"{n} teams built"

    def install(self) -> str:
        file = install.map_file(self.game)
        teams, base = [], install.base_map(file)
        for d, t, rel in self.places():
            built = d / "install" / rel
            if not all((built / s / "config.txt").is_file() for s in t["todo"]):
                raise FantasyError(f"{t['id']} {t['name']} is not built: run the build step first")
            note = f"{t['name']} - fantasy: {', '.join(t['todo'])}"
            if "plans" in t:  # real shirts kept: where they come from, for the status command
                note += f' | was: "{base.entries[t["id"]].folder}"'
            teams.append((t["id"], built, rel, note))
        backup = install.install(file, teams, self.args.dry)
        if self.args.dry:
            return f"{len(teams)} teams would be installed; nothing written"
        if backup:
            self.say(f"map.txt as it was: {backup}")
        return f"{len(teams)} teams installed in {install.TOP}"

    def check(self) -> str:
        file = install.map_file(self.game)
        now = kitmap.load(file)
        jobs = [(d, t, file.parent / install.TOP / rel, now.path_of(t["id"])) for d, t, rel in self.places()]
        with self.pool() as pool:
            n = self.told(pool.map(check_team, jobs))
        return f"{n} teams, {self.wrong} wrong"

    def undo(self) -> str:
        asked = (
            {t["id"] for _, t, _ in self.places()} if self.args.country or self.args.league or self.args.team else None
        )
        backup = install.undo(install.map_file(self.game), asked)
        if backup is None:
            return "no fantasy kits in map.txt"
        self.say(f"map.txt as it was: {backup}")
        return "the teams are back to the kits they had"


def check_team(job) -> tuple[int, str | None]:
    folder, team, meant, now = job
    if now != meant:
        return team["id"], f"map.txt gives it {now}"
    return team["id"], ", ".join(kitfiles.wrong(folder / "out" / str(team["id"]), now, team["todo"])) or None


def main(argv: list[str], out=print) -> int:
    args = parse_args(argv)
    command = Command(args, out)
    try:
        last = getattr(command, args.step)()
    except (FantasyError, commands.NotThere, OSError) as e:
        out(f"error: {e}")
        return 1
    out(last if not command.wrong else f"{last}; {command.wrong} with something wrong")
    return 1 if command.wrong else 0
