r"""Posters of the kits, league by league: of the ones in the game, or of a kit pack in a folder.

    python -m flkm poster [leagues|origins|nations|summary|all ...] --out <folder>                      the game's
    python -m flkm poster [leagues|origins|nations|summary|all ...] --out <folder> --folder <kit pack>  a pack's

--country, --league, --team: only those teams, as in the other commands; with --whole, the whole leagues (and zones) of
the teams of --team.
--turned: the shirts a little towards the left sleeve, to show its sponsor too. --wear shorts (or socks): the kits worn
with the shorts (and the socks); --side back (or both): from behind (or from both sides).
--format webp (or jpg): files about six (or three) times smaller than the usual png.

  leagues  a poster for each league: the home, away and third shirt of every team (the default)
  origins  for each league, the shirts inspired by the towns and where their motifs come from (posters/origins.py):
           needs --texts and --drawings
  nations  the national teams, a poster for each zone of the world (posters/nations.py), in National teams
  summary  one large poster of all the leagues, a shirt each: of the game, only the leagues where every kit is invented
  all      all of them (origins: only with --texts and --drawings)

The folders a pack may have are in posters/sources.py. The game is needed for a pack too: the shape of the shirts, the
collars and the logos are its own; it is only read. `python flkm\make_poster.py ...` is
the same command. Exit code 0, or 1 on an error or when a poster was not made.
"""

import argparse
import functools
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image

from flkm import catalog, commands, settings
from flkm.fantasy import FantasyError
from flkm.posters import PosterError, league, nations, origins, sources, summary
from flkm.posters.shirts import Shirts, View

KINDS = ("leagues", "origins", "nations", "summary")
JOBS = 12
AT_ONCE = 3  # posters put together at the same time, on shirts drawn JOBS at a time
# the format of the files -> how they are written: png loses nothing, in the others the eye sees no difference
FORMATS = {"png": {}, "webp": {"quality": 90}, "jpg": {"quality": 92, "subsampling": 0}}
SIDES = {"front": ("front",), "back": ("back",), "both": ("front", "back")}
TAG = " [100% Fantasy]"  # in the name of the file, when every kit of the league is an invented one
NATIONS = sources.NATIONS


# the view at the end of a file's name (View.name), or nothing
_VIEW = re.compile(r"( - (with shorts( and socks)?(, (front and )?back)?|(front and )?back|turned)(, turned)?)?$")


def lines(value: str) -> tuple[str, str]:
    first, bar, second = value.partition("|")
    if not bar:
        raise argparse.ArgumentTypeError(f"two lines with a | between them; not: {value}")
    return first.strip(), second.strip()


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = commands.parser("poster", "Posters of the kits, by league. The game is only read.")
    p.add_argument("kinds", nargs="*", metavar="kind", help=f"{', '.join(KINDS)} or all (default: leagues)")
    p.add_argument("--out", required=True, help="folder the posters are written into")
    p.add_argument("--folder", help="a kit pack's folder: its kits in place of the ones in the game")
    commands.add_game(p)
    commands.add_teams(p)
    p.add_argument("--whole", action="store_true", help="--team: the whole leagues of those teams")
    p.add_argument("--zone", action="append", help="nations: only this zone (more than once for more)")
    p.add_argument("--missing", action="store_true", help="only the posters that are not there yet")
    p.add_argument("--since", type=datetime.fromisoformat, help='not the ones made after then ("2026-12-27 18:00")')
    p.add_argument("--texts", help="origins: the file of the texts")
    p.add_argument("--drawings", action="append", help="origins: folder with the countries' data (later ones win)")
    p.add_argument("--fantasy", action="store_true", help="the kits of --folder are all invented: the posters say so")
    p.add_argument("--teams", help="--folder: a list (JSON) of leagues with teams of several folders")
    p.add_argument("--logos", help='folder with logos the game does not have, "<country> - <league>.png"')
    p.add_argument("--badge", type=lines, help='what the banner says of the kits, "FIRST LINE|SECOND LINE"')
    p.add_argument("--title", help="the title: of the summary, or of the only league")
    p.add_argument("--subtitle", default="Around the world", help="summary: the line below the title")
    p.add_argument(
        "--turned", action="store_true", help="the shirts a little towards the left sleeve, with its sponsor"
    )
    p.add_argument(
        "--wear", choices=("shirt", "shorts", "socks"), default="shirt", help="shorts, or shorts and socks too"
    )
    p.add_argument("--side", choices=tuple(SIDES), default="front", help="the front of the kits, the back or both")
    p.add_argument("--format", choices=tuple(FORMATS), default="png", help="of the files (default: png, the largest)")
    p.add_argument("--jobs", type=int, default=JOBS, help=f"kits drawn at the same time (default: {JOBS})")
    a = p.parse_args(argv)
    if wrong := [k for k in a.kinds if k not in (*KINDS, "all")]:
        p.error(f"not a kind of poster: {', '.join(wrong)} ({', '.join(KINDS)}, all)")
    a.asked = a.kinds or ["leagues"]
    a.kinds = [k for k in KINDS if k in a.asked or "all" in a.asked]
    if not (a.texts and a.drawings):
        if "origins" in a.asked:
            p.error("origins needs --texts and --drawings")
        a.kinds = [k for k in a.kinds if k != "origins"]
    if not a.folder and (a.fantasy or a.teams):
        p.error("--fantasy and --teams are of a kit pack: they need --folder")
    a.view = View(a.wear, SIDES[a.side], a.turned)
    if (a.wear, a.side) != ("shirt", "front") and set(a.kinds) - {"leagues", "nations"}:
        p.error("--wear and --side are for leagues and nations")
    if wrong := [z for z in a.zone or [] if z not in (*nations.ZONES, nations.OTHERS)]:
        p.error(f"not a zone: {', '.join(wrong)} ({'; '.join(nations.ZONES)})")
    return a


def file_name(text: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "-", text)


class Maker:
    """the posters asked for, each a function to run; a poster is put together in a thread"""

    def __init__(self, args, source, shirts, say):
        self.args, self.source, self.shirts, self.say = args, source, shirts, say
        self.out = Path(args.out)
        self.seen = args.view.name  # in the name of the file: beside the ones of the other views
        self.end = f".{args.format}"
        self.badge = args.badge or self._badge()
        self.whole = {k: len(v) for k, v in source.leagues.items()}
        self.chosen, self.zones = self._chosen()
        self._motifs = functools.cache(lambda country: origins.motifs(args.drawings, country))
        self.known = origins.texts(args.texts) if args.texts and args.drawings else {}

    def _badge(self) -> tuple[str, str]:
        if not self.args.folder:
            return "KITS AS WORN", "IN THE GAME"
        return ("ALL-FANTASY", "VERSION") if self.args.fantasy else ("KIT PACK", self.source.name.upper())

    def _chosen(self) -> tuple[dict, dict]:
        """the leagues, and the zones of the national teams, with the teams asked"""
        a, src = self.args, self.source
        chosen, nationals = src.leagues, src.nationals
        if a.team:
            every = [*(t for v in chosen.values() for t in v), *nationals, *src.others]
            teams = commands.teams_there(a.team, (t.id for t in every))
            if others := [t for t in src.others if t.id in teams]:
                chosen = src.leagues = chosen | {("", sources.OTHER): others}
        if a.country:
            wanted = commands.named(
                a.country, [*(c for c, _ in chosen), *(t.country or "" for t in nationals)], "country"
            )
            chosen = {k: v for k, v in chosen.items() if sources.same(k[0]) in wanted}
            nationals = [t for t in nationals if sources.same(t.country or "") in wanted]
        if a.league:
            wanted = commands.named(a.league, [league for _, league in chosen], "league")
            chosen = {k: v for k, v in chosen.items() if sources.same(k[1]) in wanted}
        zones = nations.by_zone(nationals)
        if a.team:
            chosen, zones = ({k: self._of(v, teams) for k, v in x.items()} for x in (chosen, zones))
            chosen, zones = ({k: v for k, v in x.items() if v} for x in (chosen, zones))
        return chosen, zones

    def _of(self, league: list, teams: set) -> list:
        mine = [t for t in league if t.id in teams]
        return league if mine and self.args.whole else mine

    def emblem(self, country: str, name: str):
        own = Path(self.args.logos) / f"{file_name(self.label(country, name))}.png" if self.args.logos else None
        if own and own.is_file():
            with Image.open(own) as im:
                return im.convert("RGBA")
        return self.source.emblem(country, name)

    @staticmethod
    def label(country: str, name: str) -> str:
        return f"{country} - {name}" if country else name

    def file(self, country: str, name: str, more: str = "") -> Path:
        tag = TAG if self.source.fantasy(country, name) else ""
        return self.out / f"{file_name(self.label(country, name) + more)}{self.seen}{tag}{self.end}"

    def done(self, file: Path) -> bool:
        """there already, and not to be made again"""
        a = self.args
        if not file.is_file() or not (a.missing or a.since):
            return False
        return a.since is None or file.stat().st_mtime >= a.since.timestamp()

    def save(self, picture, file: Path, what: str) -> Path:
        file.parent.mkdir(parents=True, exist_ok=True)
        picture.convert("RGB").save(file, **FORMATS[self.args.format])
        stem = file.stem
        other = stem.removesuffix(TAG) if stem.endswith(TAG) else stem + TAG  # as it was before the league changed
        file.with_name(f"{other}{self.end}").unlink(missing_ok=True)
        self.say(f"{file.name}: {what}")
        return file

    def _worn(self, teams, where: str) -> list[tuple]:
        worn = [(t.name.strip(), sources.players(self.source.kits(t))) for t in teams]
        if bare := [n for n, kits in worn if not kits]:
            self.say(f"{where}: no kits, left out: {', '.join(bare)}")
        return [(n, kits) for n, kits in worn if kits]

    def leagues(self) -> list:
        return [lambda k=k, v=v: self._league(k, v, self._part(k, v)) for k, v in self.chosen.items()]

    def _part(self, key, teams) -> str:
        return sources.part(len(teams), self.whole.get(key, 0))

    def _league(self, key, teams, more: str = "") -> Path | None:
        """the poster made, if there was one to make"""
        file = self.file(*key, more)
        if self.done(file):
            return None
        if worn := self._worn(teams, self.label(*key)):
            title = self.args.title if self.args.title and len(self.chosen) == 1 else key[1]
            who = {"who": league.NATIONS} if key[0] == NATIONS else {}
            picture = league.poster(worn, self.shirts, self.emblem(*key), title, key[0], self.badge, **who)
            return self.save(picture, file, f"{len(worn)} teams")
        return None

    def nations(self) -> list:
        asked = self.args.zone or list(self.zones)
        if lost := [z for z in asked if z not in self.zones]:
            raise PosterError(f"no national teams of {', '.join(lost)}")
        whole = {z: len(v) for z, v in nations.by_zone(self.source.nationals).items()}
        return [lambda z=z, v=self.zones[z]: self._zone(z, v, sources.part(len(v), whole[z])) for z in asked]

    def _zone(self, zone: str, teams, more: str) -> None:
        file = self.out / NATIONS / f"{NATIONS} - {zone}{more}{self.seen}{self.end}"
        if self.done(file):
            return
        if worn := self._worn(teams, zone):
            picture = league.poster(worn, self.shirts, None, zone, NATIONS, self.badge, league.NATIONS)
            self.save(picture, file, f"{len(worn)} teams")

    def origins(self) -> list:
        return [lambda k=k, teams=teams: self._origins(k, teams) for k, teams in self.chosen.items()]

    def _shown(self, team) -> list:
        return [k for k in self.source.kits(team) if self.source.invented(team, k)]

    def _origins(self, key, teams) -> None:
        """one for each eight teams; of a pack only one, with as many motifs as there are"""
        found, notes = origins.entries(teams, self._shown, self._motifs(key[0]), self.known)
        if len(found) % origins.MOST:  # a poster with room for more
            for note in notes:
                self.say(f"{self.label(*key)}: {note}")
        if self.args.folder and len(found) > origins.MOST:
            found = origins.varied(found)[: origins.MOST]
        for n in range(0, len(found), origins.MOST):
            some, page = found[n : n + origins.MOST], n // origins.MOST + 1
            file = self.file(*key, self._part(key, teams) + " - origins" + (f" {page}" if page > 1 else ""))
            if not self.done(file):
                picture = origins.poster(some, self.shirts, self.emblem(*key), key[1], key[0], self.badge)
                self.save(picture, file, f"{len(some)} teams")

    def summary(self) -> list:
        return [self._summary]

    def _tries(self, country: str, teams) -> list:
        """the kits the summary may show: the ones with a town's motif first, then the home kits"""
        found = self._motifs(country) if self.known else {}
        order = {t: n for n, t in enumerate(self.known)}
        out = []
        for t in sorted(teams, key=lambda t: order.get(t.id, len(order)) if t.id in found else len(order) + 1):
            kits = {k.slot: k for k in self.source.kits(t)}
            kit = (kits.get(found[t.id].slot) if t.id in found else None) or kits.get("p1")
            out += [kit] if kit else []
            if len(out) == summary.TRIES:
                break
        return out

    def _summary(self) -> None:
        a, pack = self.args, self.args.folder
        chosen = {k: v for k, v in self.chosen.items() if pack or self.source.fantasy(*k)}
        rows = [
            summary.League(k[1], k[0], kits, self.emblem(*k))
            for k, v in chosen.items()
            if (kits := self._tries(k[0], v))
        ]
        if not rows:
            return self.say("summary: no league to show")
        title = a.title or (self.source.name if pack else "All-fantasy leagues")
        whole = not pack and not a.title and not a.team and len(self.chosen) == len(self.source.leagues)
        file = self.out / (
            f"All fantasy leagues{self.seen}{TAG}{self.end}"
            if whole
            else f"{file_name(title)} - {len(rows)} leagues{self.seen}{self.end}"
        )
        if self.done(file):
            return None
        clubs = {t.id: t for v in chosen.values() for t in v}.values()
        count = sum(len(self.source.kits(t)) for t in clubs)
        items = [
            (f"{len(rows)} LEAGUES", f"{len({r.country for r in rows})} COUNTRIES"),
            (f"{len(clubs):,} CLUBS", f"{count:,} KITS"),
            ("100% FANTASY", "EVERY KIT") if a.fantasy or not pack else self.badge,
            ("FOOTBALL LIFE", "2027"),
        ]
        picture = summary.poster(rows, self.shirts, title.upper(), a.subtitle, items)
        return self.save(picture, file, f"{len(rows)} leagues")


def make_new(game, made: dict, out: Path, kind: str, say, jobs: int = JOBS) -> int:
    """a poster for each league of some new fantasy kits (fantasy/job.py: team id -> Made), with the kits the other
    teams wear in the game, as files of that kind (FORMATS); how many were not made"""
    cat = catalog.load(game)
    ids = ",".join(str(i) for i in made)
    args = parse_args(
        [
            "leagues",
            "--out",
            str(out),
            "--team",
            ids,
            "--whole",
            "--badge",
            "WITH NEW|FANTASY KITS",
            "--format",
            kind,
            "--jobs",
            str(jobs),
        ]
    )
    with Shirts(cat.files, jobs) as shirts:
        return run(Maker(args, sources.New(cat, made), shirts, say).leagues(), say)


@dataclass(frozen=True)
class Poster:
    """how a poster of the teams chosen is going, for the page that shows it"""

    key: tuple[str, str]  # country, league
    state: str  # working, done, failed, cancelled
    text: str = ""  # its file, and the teams left out; or why
    file: Path | None = None  # done: the picture
    teams: int = 0  # working: how many have their kits drawn


class _Counting:
    """Shirts that tells how many teams are drawn; a team's kits are one after the other"""

    def __init__(self, shirts: Shirts, tell):
        self.shirts, self.view, self.tell = shirts, shirts.view, tell

    def make(self, kits, height: int):
        def drawn(n: int) -> None:
            if n == len(kits) or kits[n].team_id != kits[n - 1].team_id:
                self.tell(len({k.team_id for k in kits[:n]}))

        return self.shirts.make(kits, height, drawn)


def make_chosen(game, teams, view: View, out: Path, kind: str, tell, stop, jobs: int = JOBS) -> None:
    """a poster for each league (sources.Chosen) of the teams chosen, by id, as the game dresses them, as files of that
    kind (FORMATS): tell(Poster) says how each goes; stop (an Event): no other is begun"""
    cat = catalog.load(game)
    source = sources.Chosen(cat, teams)
    args = parse_args(["leagues", "--out", str(out), "--format", kind])
    args.view = view

    def one(shirts, key) -> None:
        if stop.is_set():
            return tell(Poster(key, "cancelled"))
        tell(Poster(key, "working"))
        said = []
        try:
            counting = _Counting(shirts, lambda n: tell(Poster(key, "working", teams=n)))
            file = Maker(args, source, counting, said.append)._league(key, source.leagues[key], source.part(key))
        except Exception as e:  # noqa: BLE001 (one's trouble does not stop the others)
            return tell(Poster(key, "failed", str(e) or type(e).__name__))
        return tell(Poster(key, "done" if file else "failed", " · ".join(said), file))

    with Shirts(cat.files, jobs, view) as shirts, ThreadPoolExecutor(AT_ONCE) as pool:
        list(pool.map(lambda key: one(shirts, key), source.leagues))


def run(works: list, say) -> int:
    """how many posters were not made; one's trouble does not stop the others"""
    wrong = 0
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for made in [pool.submit(w) for w in works]:
            if e := made.exception():
                wrong += 1
                say(f"error: a poster was not made: {e!r}")
    return wrong


def main(argv: list[str], out=print) -> int:
    args, start = parse_args(argv), datetime.now().replace(microsecond=0)
    try:
        cat = catalog.load(settings.game_folder(args.game))
        source = sources.Folder(args.folder, cat, args.fantasy, args.teams) if args.folder else sources.Game(cat)
        with Shirts(cat.files, args.jobs, args.view) as shirts:
            maker = Maker(args, source, shirts, out)
            works = [w for kind in args.kinds for w in getattr(maker, kind)()]
            if not works:
                raise PosterError("nothing to make: no such teams, leagues or zones")
            out(f'to go on if it stops: --since "{args.since or start}"')
            wrong = run(works, out)
    except (PosterError, FantasyError, OSError, ValueError) as e:
        out(f"error: {e}")
        return 1
    if "all" in args.asked and not (args.country or args.league or args.team or args.missing):
        old = [
            f for f in sorted(maker.out.rglob(f"*{maker.end}")) if f.stat().st_mtime < (args.since or start).timestamp()
        ]
        for f in [
            f for f in old if _VIEW.search(f.stem.removesuffix(TAG)).group() == maker.seen
        ]:  # of leagues that are no longer there: not deleted
            out(f"older than this run: {f.relative_to(maker.out)}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
