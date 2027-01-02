"""Fantasy kits for the teams chosen, from the kits they wear to the folders ready for the game: what the window and
`fantasy make` run. No Qt here, and nothing is written in the game.

`looks` says what each team wears now (fake, fantasy already, real); Options.todo which of its kits are made: all of
them, or only some (Options.kits). A Job
prepares a country at a time (makers and sponsors are shared out among its teams), then paints and builds its leagues,
several teams at once. It says what it does as it goes, to `tell`:

  Step(text, part)              what is being done now; how much of all the work is done by then, from 0 to 1
  Line(text, part)              a detail of it, for the log: what a site is asked, what it gave, what went wrong
  Wait(site, seconds)           a site did not answer: asked again after that time (fetch tries 6 times, then goes on)
  Team(id, state, text)         working, done, failed, skipped or cancelled; text: at what, or why
  Problem(id, kind, text)       something to look at in a team that goes on: letters, unreadable

`stop` (an Event) ends it at once: a site's answer is not waited for, and the processes that paint are closed. The
teams finished stay good, the others are cancelled. The other teams of a league are not touched: their makers, sponsors,
motifs and designs count as given."""

import contextlib
import multiprocessing
import queue
import threading
from collections.abc import Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from flkm.fantasy import (
    FantasyError,
    answers,
    cloth,
    corrections,
    fontstore,
    install,
    kitfiles,
    paint,
    painting,
    scan,
    workshop,
)
from flkm.fantasy.plan import KEEPERS, KITS, SHIRTS
from flkm.fantasy.web import PAUSE, Web, fetch
from flkm.game import kitmap, kits
from flkm.game.files import GameFiles

JOBS = 8
STEPS = 4  # getting ready; then, for each country, makers and sponsors, painting, building the files
CHOSEN, PAINTED = 0.4, 0.9  # of a country's work: done when its sponsors are chosen, when its kits are painted
NO_FOLDER = "the game's own kits: no kit folder to start from"
CHOICE = {"home": ("p1",), "away": ("p2",), "third": ("p3",), "goalkeeper": KEEPERS}  # the kits to choose among
PLACES = {  # where a mark is, for the user
    "sponsor": "chest",
    "back_sponsor": "back, under the number",
    "top_sponsor": "back, over the number",
    "sleeve_sponsor": "sleeve",
    "second_sponsor": "chest, second",
    "third_sponsor": "chest, third",
    "shoulder_sponsor": "shoulders",
    "shorts_sponsor": "shorts",
    "shorts_back_sponsor": "shorts, behind",
}


class Stopped(Exception):
    """the user stopped the work"""


@dataclass(frozen=True)
class Step:
    text: str
    part: float | None = None  # None: not known


@dataclass(frozen=True)
class Line:
    text: str
    part: float | None = None


@dataclass(frozen=True)
class Wait:
    site: str
    seconds: float


@dataclass(frozen=True)
class Team:
    id: int
    state: str
    text: str = ""
    made: "Made | None" = None  # done: its kits


@dataclass(frozen=True)
class Problem:
    id: int
    kind: str
    text: str


# ---------------------------------------------------------------- what the teams wear, and what is to be made


@dataclass(frozen=True)
class Look:
    """a team and the kits it wears now, by what they are"""

    id: int
    name: str
    league: str
    country: str
    fake: tuple[str, ...] = ()  # generic ones
    fantasy: tuple[str, ...] = ()  # invented ones, made before
    real: tuple[str, ...] = ()
    folder: Path | None = None  # where they are

    def text(self) -> str:
        said = [f"{what}: {', '.join(some)}" for what in ("fake", "fantasy", "real") if (some := getattr(self, what))]
        return " · ".join(said) or "the game's own kits"


@dataclass(frozen=True)
class Options:
    fantasy: bool = False  # also the kits that are fantasy already
    real: bool = False  # every kit, the real ones too
    banks: bool = False
    seed: int = 0
    sponsors: Path | None = None  # a folder of the user's own (sponsorfolder.py): they come first
    only_mine: bool = False  # and no others: where they are not enough, no sponsor
    kits: tuple[str, ...] = KITS  # only these, of those that would be made; the goalkeeper's two go together

    def todo(self, look: Look) -> tuple[str, ...]:
        """the team's kits to make; all of them when no shirt of its own stays and none is left out"""
        every = self._every(look)
        if set(KITS) <= set(self.kits):
            return every
        stay = set() if self.real else {*look.real, *(() if self.fantasy else look.fantasy)}
        wanted = (set(every) & set(self.kits)) - stay
        if "g1" in wanted:
            wanted.add("g2")
        return tuple(s for s in KITS if s in wanted)

    def _every(self, look: Look) -> tuple[str, ...]:
        """those made when no kit is left out"""
        if look.folder is None:
            return ()
        if self.real:
            return tuple(KITS)
        wanted = {*look.fake, *(look.fantasy if self.fantasy else ())} & set(KITS)
        if not wanted:
            return ()
        if not set(SHIRTS) & ({*look.fake, *look.fantasy, *look.real} - wanted):
            return tuple(KITS)
        if "g1" in wanted:  # the goalkeeper's two are of one design
            wanted.add("g2")
        return tuple(s for s in KITS if s in wanted)

    def why_not(self, look: Look) -> str:
        """why no kit of the team is made"""
        if look.folder is None:
            return NO_FOLDER
        if not set(KITS) <= set(self.kits):
            return f"none of the kits chosen is fake{' or fantasy' if self.fantasy else ''}"
        return "fantasy kits already" if look.fantasy else "real kits: left as they are"


def looks(game: Path, teams, pool=None, generic: dict | None = None) -> dict[int, Look]:
    """what each of the catalog's teams wears now; generic: what a scan of the game found, else they are looked at
    here, in `pool` (something with map)"""
    now = kitmap.load(install.map_file(game))
    where = {t.id: f for t in teams if (f := now.path_of(t.id)) is not None and f.is_dir()}
    if generic is None:
        generic = scan.scan(now, pool or workshop.Inline(), set(where))
    out = {}
    for t in teams:
        folder = where.get(t.id)
        name, league, country = t.name.strip(), t.league or "No league", t.country or "No country"
        if folder is None:
            out[t.id] = Look(t.id, name, league, country)
            continue
        have = [d.name for d in sorted(folder.iterdir()) if scan.SHIRT.fullmatch(d.name)]
        made = install.fantasy_slots(now.entries[t.id], folder)
        fake = [s for s in generic.get(t.id, {}) if s not in made]
        real = [s for s in have if s not in made and s not in fake]
        order = {s: i for i, s in enumerate(KITS)}
        parts = (tuple(sorted(p, key=lambda s: order.get(s, 99))) for p in (fake, made, real))
        out[t.id] = Look(t.id, name, league, country, *parts, folder)
    return out


# ---------------------------------------------------------------- the work


@dataclass(frozen=True)
class Made:
    """a team's kits, ready"""

    look: Look
    country: Path  # its folder of the work
    team: dict  # its row of teams.json
    built: Path  # its kitserver folder
    slots: tuple[str, ...]  # the kits made
    whole: bool  # all its kits are new: the folder takes the place of the one it has

    @property
    def pictures(self) -> Path:
        return self.country / "out" / str(self.look.id)

    @property
    def invented(self) -> bool:
        """are its colours and sponsors the app's choice, not those of real shirts it keeps?"""
        return self.whole or _invented(self.country)


def _invented(country: Path) -> bool:
    """is it a folder of invented teams (workshop.py)?"""
    return country.parent.name == "fantasy"


@dataclass
class _League:
    """the runs of a league still to do, in order: the shirts, then the keepers"""

    teams: dict[int, tuple]  # id -> (folder, team, rel)
    rounds: list[list]
    running: set = field(default_factory=set)
    failed: dict[int, str] = field(default_factory=dict)


def measured(game: Path) -> None:
    """the shirt's geometry, measured once from the game's models and then kept"""
    cloth.ready(None if cloth.cache_file().is_file() else GameFiles(game))


def build_team(job) -> tuple[int, str | None]:
    """the whole folder of a team: (its id, what went wrong or None)"""
    team_id, slots, error = build_folder(job)
    return team_id, error or next((e for s in slots if (e := build_kit((job, s)))), None)


def build_folder(job) -> tuple[int, list[str], str | None]:
    """the team's folder with the files of its kits: (its id, the kits for build_kit, what went wrong or None)"""
    folder, team, rel, source, *_ = job
    made = folder / "out" / str(team["id"])
    if lost := [s for s in team["todo"] if not (made / f"{s}.png").is_file()]:
        return team["id"], [], f"not painted: {', '.join(lost)}"
    try:
        target = folder / "install" / rel
        return team["id"], kitfiles.lay(made, source, target, team["id"], team["todo"], _invented(folder)), None
    except Exception as e:  # noqa: BLE001 one team's trouble must not stop the others
        return team["id"], [], _said(e)


def build_kit(job) -> str | None:
    """one kit of a team's folder; what went wrong. More processes may be at the same team"""
    (folder, team, rel, source, font, store, info), slot = job
    made, target = folder / "out" / str(team["id"]), folder / "install" / rel
    try:
        kitfiles.fill(made, source, target, team["id"], team["todo"], slot, font, store, info, _invented(folder))
    except Exception as e:  # noqa: BLE001 as above
        return _said(e)
    return None


def _said(e: Exception) -> str:
    return str(e) if isinstance(e, FantasyError) else repr(e)


def _start(data: Path, said, stop) -> None:
    """in every process that works"""
    workshop.ready(data)
    painting.listen(said.put, stop.is_set)


class Job:
    def __init__(self, game, data, chosen, options=Options(), tell=print, stop=None, jobs=JOBS, get=fetch, beside=()):
        """chosen: the Looks of the teams; get: fetches a page (None: only what was asked before); beside: other
        folders of work whose kits are in the game"""
        self.game, self.data, self.options, self.tell = Path(game), Path(data), options, tell
        self.chosen = list(chosen)
        self.stop = stop or threading.Event()
        self.jobs, self.get, self.beside = jobs, get, beside
        self.made: dict[int, Made] = {}
        self.ended: set[int] = set()  # the teams that have their last word
        self.part = 0.0  # of all the work, done
        self.teams, self.before, self.now = 1, 0, 0  # to make; of the countries done; of the country being made
        self.inside = 0.0  # of the country being made, done

    # ------------------------------------------------ what it says

    def _step(self, n: int, text: str) -> None:
        self.tell(Step(f"Step {n} of {STEPS} · {text}", self.part))

    def _line(self, text: str) -> None:
        """also a question to a site: nobody knows how many there will be, so each takes a little of what is left"""
        self._check()
        self._at(self.inside + (CHOSEN - self.inside) * 0.06)
        self.tell(Line(text.strip(), self.part))

    def _at(self, inside: float) -> None:
        """how much of the country being made is done; it never goes back"""
        self.inside = max(self.inside, inside)
        self.part = (self.before + self.now * self.inside) / self.teams

    def _next(self, teams: int) -> None:
        """a country begins"""
        self.before, self.now, self.inside = self.before + self.now, teams, 0.0
        self._at(0.05)

    def _team(self, team_id: int, state: str, text: str = "") -> None:
        if state != "working":
            self.ended.add(team_id)
        self.tell(Team(team_id, state, text))

    def _check(self) -> None:
        if self.stop.is_set():
            raise Stopped

    def _wait(self, site: str, seconds: float) -> None:
        self._check()
        if seconds > PAUSE:
            self.tell(Wait(site, seconds))
        if self.stop.wait(seconds):
            raise Stopped

    def _fetch(self, url, params=None, **more) -> bytes:
        self._check()
        site = urlsplit(url).netloc
        answer: Future = Future()

        def ask() -> None:
            try:
                answer.set_result(self.get(url, params, sleep=lambda s: self._wait(site, s), **more))
            except BaseException as e:  # noqa: BLE001 (raised below, where it is waited for)
                answer.set_exception(e)

        threading.Thread(target=ask, daemon=True).start()  # left alone by a stop: it may be a minute and a half
        return self._results([answer])[0]

    def _results(self, futures: list) -> list:
        """what they give, when all have ended; not waited for after a stop"""
        left = set(futures)
        while True:
            _, left = wait(left, 0.1)
            if not left:
                return [f.result() for f in futures]
            self._check()

    # ------------------------------------------------ the run

    def run(self) -> dict[int, Made]:
        """the teams made; every team chosen has had its Team event when it returns"""
        rows: dict = {}
        self.sources, self.known = {}, {}  # of some teams: the folder they start from, what is known of their marks
        base = install.base_map(install.map_file(self.game))
        for look in self.chosen:
            todo = self.options.todo(look)
            if not todo:
                self._team(look.id, "skipped", self.options.why_not(look))
                continue
            whole = set(todo) == set(KITS)
            follows = set(SHIRTS) & {*look.real, *look.fantasy} - set(todo)  # shirts with marks of their own, that stay
            before = base.path_of(look.id)  # under the fantasy kits, if it wears them
            self.sources[look.id] = before if whole and before and before.is_dir() else look.folder
            row = {"id": look.id, "name": look.name, "league": look.league, "country": look.country}
            if follows and not follows & set(look.real):
                if row_ := workshop.known(self.data, look.country, look.id, look.folder, sorted(follows)):
                    self.known[look.id], follows = row_, set()
            kind = "coherent" if follows else "fantasy"
            rows.setdefault(look.country, {}).setdefault(kind, []).append(row | {"todo": list(todo)})
        try:
            if rows:
                self._countries(rows)
        except Stopped:
            pass
        finally:
            for look in self.chosen:
                if look.id not in self.ended:
                    self._team(look.id, "cancelled")
        return self.made

    def _countries(self, rows: dict) -> None:
        self.teams = sum(len(some) for kinds in rows.values() for some in kinds.values())
        self._step(1, "Getting ready: the shirt's measures and the game's teams")
        measured(self.game)
        workshop.use_own(self.data)
        get = self._fetch if self.get else None
        web = Web(self.data / "brands_cache", get, self._line, lambda s: self._wait("Wikimedia", s), answers.ready())
        web.told = self._line
        o = self.options
        try:
            work = workshop.Prepare(
                self.data, self.game, web, self._line, o.banks, self.sources, o.sponsors, o.only_mine
            )
        except FantasyError as e:  # the folder of the sponsors is not there
            for t in [t for kinds in rows.values() for some in kinds.values() for t in some]:
                self._team(t["id"], "failed", str(e))
            return
        work.known = self.known
        ids = {look.id for look in self.chosen}
        for folder in (self.data, *self.beside):
            work.beside(Path(folder), ids)
        with self._working() as pool:
            for country, kinds in sorted(rows.items()):
                self._check()
                self._next(sum(map(len, kinds.values())))
                try:
                    places = self._prepare(work, country, kinds)
                except FantasyError as e:
                    for t in [t for some in kinds.values() for t in some]:
                        self._team(t["id"], "failed", str(e))
                    continue
                self._paint(pool, country, places)

    @contextlib.contextmanager
    def _working(self) -> Iterator:
        """the processes; after a stop they are closed as they are, a kit half painted is painted again the next time"""
        with self._pool() as pool:
            try:
                yield pool
            except BaseException:
                for process in list((getattr(pool, "_processes", None) or {}).values()):
                    process.terminate()
                raise

    def _pool(self):
        if self.jobs == 1:
            workshop.ready(self.data)
            self.said, self.halt = queue.SimpleQueue(), self.stop
            painting.listen(self.said.put, self.stop.is_set)
            return workshop.Inline()
        spawn = multiprocessing.get_context("spawn")
        self.said, self.halt = spawn.Queue(), spawn.Event()
        return ProcessPoolExecutor(self.jobs, spawn, _start, (self.data, self.said, self.halt))

    def _prepare(self, work, country: str, kinds: dict) -> list[tuple]:
        """(folder, team, rel) of the country's teams, with their makers, sponsors and colours"""
        choosing = f"{country}: colours, makers and sponsors"
        self._step(2, choosing)

        def doing(what: str) -> None:
            self._check()
            self._step(2, f"{choosing} · {what}")

        work.doing = work.chooser.doing = doing
        out = []
        for kind, teams in kinds.items():
            for t in teams:
                self._team(t["id"], "working", "colours, maker and sponsors")
            teams = sorted(teams, key=lambda t: (t["league"], t["id"]))
            folder = work.country(kind, country, teams, among=True)
            mine = {t["id"] for t in teams}
            out += [p for p in workshop.places([folder]) if p[1]["id"] in mine]
        for team_id, _, why in work.skipped:
            self._team(team_id, "skipped", why)
        work.skipped.clear()
        for _, t, _ in out:
            self._letters(t, work.web.unknown)
            if work.sponsors:
                self._sponsors(t, work)
        return out

    def _sponsors(self, team: dict, work) -> None:
        """what the user's folder of sponsors could not give the team"""
        its, wrong = work.sponsors.teams.get(team["id"], []), work.chooser.unusable
        said = [wrong[x.file] for x in its if x.file in wrong]
        if "motif" not in team:
            if its:
                said.append("the sponsors of its real shirts stay: those of your folder are not used")
        elif self.options.only_mine and "sponsor" not in team:
            said.append("no sponsor on the chest: your folder has none left for it")
        for why in said:
            self.tell(Problem(team["id"], "sponsors", why))

    def _letters(self, team: dict, unknown: dict) -> None:
        for mark in corrections.MARKS:
            if "text" in team.get(mark, {}) and mark in team["brand_info"]:  # not the ones written by hand
                name = team["brand_info"][mark]["name"]
                why = "no site answered about its logo" if name in unknown else "no logo found"
                self.tell(Problem(team["id"], "letters", f"{PLACES[mark]}: {name} in letters, {why}"))

    # ------------------------------------------------ paint and build

    def _leagues(self, places: list[tuple]) -> dict[str, _League]:
        out: dict[str, _League] = {}
        for p in places:
            out.setdefault(p[1]["league"], _League({}, [[], []])).teams[p[1]["id"]] = p
        for name, league in out.items():
            for folder in sorted({p[0] for p in league.teams.values()}):
                for n, runs in enumerate(painting.groups(folder, leagues=[name], ids=set(league.teams))):
                    kind = "pg"[n]
                    memory = painting.remembered(folder, name, set(league.teams), kind)
                    league.rounds[n] += [(self.data, folder / "out", self.options.seed, g, memory) for g in runs]
        return out

    def _paint(self, pool, country: str, places: list[tuple]) -> None:
        leagues = self._leagues(places)
        self.fonts = self._fonts({p[0] for p in places})
        self.names = {i: p[1]["name"] for league in leagues.values() for i, p in league.teams.items()}
        self.kits = sum(len(slots) for x in leagues.values() for r in x.rounds for run in r for _, slots in run[3])
        self.begun = self.built = 0
        self._at(CHOSEN)
        self._step(3, f"{country}: painting {', '.join(leagues)}")
        running: dict = {}

        def give(name: str, work, job, take) -> None:
            """work for a process; take: what is done with what it gives back"""
            future = pool.submit(work, job)
            running[future] = name, job, take
            leagues[name].running.add(future)

        def decided(name: str, job, got: tuple) -> None:
            kits_, wrong = got
            for team_id, why in wrong:
                leagues[name].failed.setdefault(team_id, why)
            for kit in kits_:
                give(name, painting.paint_kit, kit, painted)

        def painted(name: str, job, got: tuple) -> None:
            team_id, slot, info, why = got
            if why:
                leagues[name].failed.setdefault(team_id, why)
            elif info:
                paint.note(job[1], team_id, slot, info, job[4])

        def go_on(name: str) -> None:
            """the league's next runs, when those before are over; then its teams are built"""
            league = leagues[name]
            while league.rounds and not league.running:
                for job in league.rounds.pop(0):  # what each kit will be, all together; then the pictures
                    give(name, painting.decide_group, job, decided)
            if not league.running:
                self._build(pool, league)

        try:
            for name in leagues:
                go_on(name)
            while running:
                done, _ = wait(running, 0.2, FIRST_COMPLETED)
                self._heard()
                self._check()
                for future in done:
                    name, job, take = running.pop(future)
                    leagues[name].running.discard(future)
                    take(name, job, future.result())
                    self._check()
                    go_on(name)
        except BaseException:
            self.halt.set()
            for future in running:
                future.cancel()
            raise

    def _heard(self) -> None:
        while True:
            try:
                team_id, slot = self.said.get_nowait()
            except queue.Empty:
                return
            self.begun += 1
            self._at(CHOSEN + (PAINTED - CHOSEN) * (self.begun - 1) / self.kits)  # this one is only begun
            self._team(team_id, "working", f"painting {slot}")
            kit = f"kit {self.begun} of {self.kits}"
            self._step(3, f"Painting {self.names[team_id]}, {kits.slot_name(slot)} ({kit})")

    def _fonts(self, folders) -> tuple:
        store = fontstore.store(self.data)
        info = fontstore.load(store)
        given: dict = {}
        for folder in sorted(folders):  # a league's teams share out the fonts: all of them, also when few are asked
            given |= fontstore.give(workshop.teams_of(folder), info)
        return given, store, info

    def _build(self, pool, league: _League) -> None:
        given, store, info = self.fonts
        self._heard()
        self._at(CHOSEN + (PAINTED - CHOSEN) * self.begun / self.kits)
        jobs = []
        for team_id, (folder, team, rel) in league.teams.items():
            if why := league.failed.get(team_id):
                self._team(team_id, "failed", why.strip().splitlines()[-1])
                continue
            self._team(team_id, "working", "building")
            jobs.append((folder, team, rel, self.sources[team_id], given[team_id], store, info))
        if jobs:
            more = f" and {len(jobs) - 1} more" if len(jobs) > 1 else ""
            self._step(4, f"Building the files of the kits: {jobs[0][1]['name']}{more}")
        looks = {look.id: look for look in self.chosen}
        begun = self._results([pool.submit(build_folder, j) for j in jobs])
        parts = [[pool.submit(build_kit, (j, s)) for s in slots] for j, (_, slots, _) in zip(jobs, begun)]
        for (folder, team, rel, *_), (team_id, _, error), kits_ in zip(jobs, begun, parts):
            if error := error or next(filter(None, self._results(kits_)), None):
                self._team(team_id, "failed", error)
                continue
            whole = set(team["todo"]) == set(KITS)
            made = Made(looks[team_id], folder, team, folder / "install" / rel, tuple(team["todo"]), whole)
            self.made[team_id] = made
            for slot, marks in unreadable(made.pictures, team["todo"]).items():
                self.tell(Problem(team_id, "unreadable", f"{slot}: hard to read, {', '.join(marks)}"))
            self.ended.add(team_id)
            self.tell(Team(team_id, "done", ", ".join(team["todo"]), made))
            self.built += 1
            self._at(PAINTED + (1 - PAINTED) * self.built / self.now)


def unreadable(pictures: Path, slots) -> dict[str, list[str]]:
    """slot -> the marks the cloth would hide, of the kits painted there"""
    known = {s: kitfiles.of_kit(pictures, s) for s in slots}
    return {s: marks for s, info in known.items() if (marks := paint.hard_to_read(info))}
