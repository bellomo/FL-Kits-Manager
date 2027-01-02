"""The work on the teams chosen (fantasy/job.py), on a fake game: what they wear, what is made, what is said."""

import json
import threading
import time
from concurrent.futures import Future

import pytest
from fake_cloth import wear
from fake_fantasy import logos, make
from PIL import Image
from test_fantasy_sponsorfolder import logo

from flkm import catalog
from flkm.fantasy import FantasyError, cloth, install, job, painting, web, workshop
from flkm.fantasy.job import Line, Options, Problem, Step, Team, Wait
from flkm.fantasy.plan import KITS
from flkm.game import kitmap

SHIRTS = ("p1", "p2", "p3")


def small(monkeypatch, painted_teams=None, trouble=()):
    """in place of the painting: small pictures, and a word for the listener as the real one has"""

    def decide_group(work):
        data, out, seed, group, *memory = work
        if painted_teams is not None:
            painted_teams.extend((t["id"], slots, seed, memory[0]) for t, slots in group)
        return [(data, out, t, s, {"seed": seed}) for t, slots in group for s in slots], []

    def paint_kit(work):
        _, out, t, s, _ = work
        if painting._listener["stopped"]():
            return t["id"], s, None, None
        painting._listener["said"]((t["id"], s))
        (out / str(t["id"])).mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (256, 256), "navy").save(out / str(t["id"]) / f"{s}.png")
        if t["id"] in trouble:
            return t["id"], s, None, "Traceback\n  in x\nValueError: no"
        return t["id"], s, {"collar": 20, "lost": {"sponsor": ["mono", 0.5]} if s == "p2" else {}}, None

    monkeypatch.setattr(painting, "decide_group", decide_group)
    monkeypatch.setattr(painting, "paint_kit", paint_kit)


@pytest.fixture
def world(game, tmp_path, monkeypatch):
    wear(monkeypatch, whole=True)
    make(game, monkeypatch)
    monkeypatch.setattr(cloth, "ready", lambda files=None: None)
    data = tmp_path / "data"
    logos(data)

    def looks(**more):
        return job.looks(game, catalog.load(game).teams, **more)

    def run(chosen=None, options=Options(), get=None, **more):
        said = []
        chosen = looks().values() if chosen is None else chosen
        work = job.Job(game, data, chosen, options, said.append, jobs=1, get=get, **more)
        made = work.run()
        return made, said

    run.looks, run.game, run.data, run.map = looks, game, data, install.map_file(game)
    yield run
    painting.listen(lambda what: None, lambda: False)


def last(said) -> dict:
    """team -> its last word"""
    return {e.id: (e.state, e.text) for e in said if isinstance(e, Team)}


# ---------------------------------------------------------------- what the teams wear


def test_what_the_teams_wear_now(world):
    looks = world.looks()
    gen, real, ghost = looks[101], looks[102], looks[103]
    assert (gen.fake, gen.fantasy, gen.real) == (("p1", "p2", "g1"), (), ())
    assert (real.fake, real.real) == (("p3", "g1"), ("p1",))
    assert gen.text() == "fake: p1, p2, g1" and real.text() == "fake: p3, g1 · real: p1"
    assert ghost.folder is None and ghost.text() == "the game's own kits"
    known = world.looks(generic={101: {"p1": "S"}})  # a scan made before: the kits are not looked at again
    assert known[101].fake == ("p1",) and known[101].real == ("g1", "p2")[::-1]


def test_the_kits_already_fantasy_are_known(world):
    folder = world.map.parent / "gen"
    (folder / "p1" / install.MARK).write_text("")
    assert world.looks()[101].fantasy == ("p1",) and world.looks()[101].fake == ("p2", "g1")


def test_which_kits_are_made():
    def todo(look, **options):
        return Options(**options).todo(look)

    def look(folder="there", **kits):
        return job.Look(1, "A", "L", "C", **kits, folder=folder)

    mixed = look(fake=("p3", "g1"), real=("p1", "p2"))
    assert todo(mixed) == ("p3", "g1", "g2")  # the goalkeeper's two are of one design
    assert todo(mixed, real=True) == tuple(KITS)
    assert todo(look(fake=("p3",), real=("p1", "g1"))) == ("p3",)
    assert todo(look(fake=("p1", "p2"), real=("g1",))) == tuple(KITS)  # no shirt of its own stays
    done = look(fantasy=SHIRTS, fake=("g1",))
    assert todo(done) == ("g1", "g2") and todo(done, fantasy=True) == tuple(KITS)
    assert todo(look(real=SHIRTS)) == () == todo(look(folder=None), real=True)
    assert todo(look(fake=("p4",), real=("p1",))) == ()  # a kit that is not among those made
    why = Options().why_not
    assert why(look(folder=None)) == job.NO_FOLDER and "real kits" in why(look(real=SHIRTS))
    assert why(look(fantasy=SHIRTS)) == "fantasy kits already"


def test_only_some_of_the_kits():
    def todo(look, *kits, **options):
        return Options(kits=kits, **options).todo(look)

    def look(**kits):
        return job.Look(1, "A", "L", "C", **kits, folder="there")

    fake = look(fake=("p1", "p2", "g1"))
    assert todo(fake, "p1") == ("p1",) and todo(fake, "g1", "g2") == ("g1", "g2")
    assert todo(fake, "p3") == ("p3",)  # it has none: made, as when all are
    mixed = look(fake=("p3",), real=("p1", "p2", "g1"))
    assert todo(mixed, "p1", "p3") == ("p3",) and todo(mixed, "p1") == ()
    assert todo(mixed, "p1", real=True) == ("p1",)
    keeper = look(fake=SHIRTS, real=("g1", "g2"))
    assert todo(keeper, *SHIRTS, "g1", "g2") == tuple(KITS)
    assert todo(keeper, "p1", "g1", "g2") == ("p1",)  # its shirts are not all made: the real keeper's stays too
    assert todo(look(fake=("g1",), real=("p1", "g2")), "g1", "g2") == ("g1", "g2")  # of one design
    done = look(fantasy=(*SHIRTS, "g1", "g2"))
    assert todo(done, "p2") == () and todo(done, "p2", fantasy=True) == ("p2",)
    assert Options(kits=("p1",)).why_not(mixed) == "none of the kits chosen is fake"
    assert (
        Options(kits=("p3",), fantasy=True).why_not(look(real=SHIRTS)) == "none of the kits chosen is fake or fantasy"
    )


# ---------------------------------------------------------------- the work


def test_one_kit_of_a_team_with_fake_ones(world, monkeypatch):
    """its sponsors and maker are chosen as for a whole set; the kits that stay are as they were"""
    small(monkeypatch)
    look = world.looks()[101]
    made, said = world([look], Options(kits=("p2",)))
    its = made[101]
    assert last(said) == {101: ("done", "p2")} and its.slots == ("p2",) and not its.whole and its.invented
    assert set(its.team["plans"]) == {"p1", "p3"} and its.team["colours"] and "maker" in its.team
    for file in ("p1/u101p1.ftex", "g1/u101g1.ftex"):
        assert (its.built / file).read_bytes() == (look.folder / file).read_bytes()
    assert (its.built / "p2/u101p2.ftex").read_bytes() != (look.folder / "p2/u101p2.ftex").read_bytes()
    world([look])  # all of them, then only the goalkeeper's: the shirts of before are not in the folder
    made, _ = world([look], Options(kits=("g1", "g2")))
    assert made[101].slots == ("g1", "g2")
    assert (made[101].built / "p1/u101p1.ftex").read_bytes() == (look.folder / "p1/u101p1.ftex").read_bytes()
    assert not (made[101].built / "p3").exists()


def test_the_shirts_without_the_goalkeepers(world, monkeypatch):
    small(monkeypatch)
    look = world.looks()[101]
    made, _ = world([look], Options(kits=SHIRTS))
    assert made[101].slots == SHIRTS and made[101].team["plans"] == {} and not made[101].whole
    assert (made[101].built / "g1/u101g1.ftex").read_bytes() == (look.folder / "g1/u101g1.ftex").read_bytes()


def test_one_more_kit_of_a_team_the_app_has_made(world, monkeypatch):
    """its maker and sponsors are the ones known, not cut out of the shirts; of kits made elsewhere they are cut"""
    small(monkeypatch)
    before = world([world.looks()[101]])[0][101]
    app = world.map.parent / kitmap.APP_FOLDER / "101 Rudar"
    app.parent.mkdir()
    before.built.rename(app)
    for s in KITS:
        (app / s / install.MARK).write_text("")
    text = kitmap.with_app_block(world.map.read_text(encoding="utf-8-sig"), [(101, app.name)])
    world.map.write_text(text, encoding="utf-8")
    only = Options(fantasy=True, kits=("p3",))
    asked = []
    choose = workshop.brands.Chooser.choose
    monkeypatch.setattr(
        workshop.brands.Chooser, "choose", lambda self, teams: asked.append(len(teams)) or choose(self, teams)
    )
    for _ in range(2):  # also after a kit made by itself
        its = world([world.looks()[101]], only)[0][101]
        assert its.invented and its.slots == ("p3",) and set(its.team["plans"]) == {"p1", "p2"}
        for key in ("maker", "colours", "brand_info", "motif"):
            assert its.team[key] == before.team[key]
    assert asked == [0, 0]
    for s in ("p1", "p2"):
        Image.new("RGB", (256, 256), "white").save(before.pictures / f"{s}.png")  # those it wears are others
    assert not world([world.looks()[101]], only)[0][101].invented


def test_one_kit_of_a_team_with_real_ones_follows_them(world, monkeypatch):
    small(monkeypatch)
    made, _ = world([world.looks()[102]], Options(real=True, kits=("p3",)))
    assert made[102].slots == ("p3",) and not made[102].invented and "p1" in made[102].team["plans"]


def test_from_the_teams_chosen_to_their_folders(world, monkeypatch):
    small(monkeypatch)
    before = world.map.read_bytes()
    made, said = world()
    assert last(said) == {
        101: ("done", ", ".join(KITS)),
        102: ("done", "p3, g1, g2"),
        103: ("skipped", job.NO_FOLDER),
    }
    assert (made[101].whole, made[102].whole) == (True, False)
    assert (made[101].built / "p3" / "config.txt").is_file() and (made[102].built / "p1").is_dir()
    assert made[101].pictures.name == "101" and made[102].slots == ("p3", "g1", "g2")
    assert world.map.read_bytes() == before and not (world.map.parent / install.TOP).exists()
    steps = [e.text for e in said if isinstance(e, Step)]
    assert "Step 3 of 4 · Serbia: painting First League" in steps
    assert [int(s[5]) for s in steps] == sorted(int(s[5]) for s in steps) and {s[5] for s in steps} == set("1234")
    names = {i: look.name for i, look in world.looks().items()}
    choosing = "Step 2 of 4 · Serbia: colours, makers and sponsors"
    for what in (
        "looking online for companies and their logos",
        f"{names[101]}: its maker and its main sponsor",
        "the other sponsors",
        f"{names[101]}: its colours and its town",
        f"{names[102]}: its real shirts",
    ):
        assert f"{choosing} · {what}" in steps
    kits_made = [s for s in steps if s.startswith("Step 3 of 4 · Painting")]
    assert [s[s.index("(") :] for s in kits_made] == [f"(kit {n} of 8)" for n in range(1, 9)]
    assert any(s.startswith(f"Step 3 of 4 · Painting {names[101]}, Home (") for s in kits_made)
    assert steps[-1] == f"Step 4 of 4 · Building the files of the kits: {names[101]} and 1 more"
    assert Team(101, "working", "painting p1") in said
    problems = [e for e in said if isinstance(e, Problem)]
    assert Problem(101, "unreadable", "p2: hard to read, sponsor") in problems


def test_only_the_teams_chosen_are_touched(world, monkeypatch):
    painted = []
    small(monkeypatch, painted)
    world()
    folder = world.data / "fantasy" / "Serbia"
    rows = json.loads((folder / "teams.json").read_text(encoding="utf-8"))
    mate = rows[0] | {"id": 7, "name": "Mate"}
    workshop.write(folder / "teams.json", [*rows, mate])
    memory = {"seed": 3, "used": [["rc", "sash", 2]], "colours": {}, "plans": {}}
    workshop.write(folder / "out" / "7" / "memory.json", {"p3": memory})
    painted.clear()
    asked = []
    real = workshop.Prepare.beside
    monkeypatch.setattr(workshop.Prepare, "beside", lambda self, *a: asked.append(real(self, *a)))
    world([world.looks()[101]], Options(seed=5))
    assert asked == [1]  # what the mate has counts as given
    assert [t["id"] for t in json.loads((folder / "teams.json").read_text(encoding="utf-8"))] == [7, 101]
    shirts, keepers = painted
    assert shirts == (101, ["p1", "p2", "p3"], 5, memory) and keepers[1] == ["g1", "g2"] and keepers[3] is None


def test_every_kit_of_a_team_with_real_ones(world, monkeypatch):
    small(monkeypatch)
    look = world.looks()[102]
    assert world([look])[0][102].whole is False
    made, _ = world([look], Options(real=True))
    assert made[102].whole and made[102].slots == tuple(KITS)
    rows = (world.data / "coherent" / "Serbia" / "teams.json").read_text(encoding="utf-8")
    assert json.loads(rows) == []  # it is no longer one made like its real shirts


def test_the_colours_come_from_the_kits_under_the_fantasy_ones(world, monkeypatch):
    small(monkeypatch)
    made, _ = world([world.looks()[101]])
    first = json.loads((world.data / "fantasy" / "Serbia" / "teams.json").read_text(encoding="utf-8"))
    app = world.map.parent / kitmap.APP_FOLDER / "101 Rudar"
    app.parent.mkdir()
    made[101].built.rename(app)
    for s in KITS:
        (app / s / install.MARK).write_text("")
    text = kitmap.with_app_block(world.map.read_text(encoding="utf-8-sig"), [(101, app.name)])
    world.map.write_text(text, encoding="utf-8")
    look = world.looks()[101]
    assert look.fantasy == tuple(KITS) and look.folder == app
    assert last(world([look])[1]) == {101: ("skipped", "fantasy kits already")}
    assert install.base_map(world.map).entries[101].folder == "gen"
    again, _ = world([look], Options(fantasy=True))
    assert again[101].slots == tuple(KITS)
    now = json.loads((world.data / "fantasy" / "Serbia" / "teams.json").read_text(encoding="utf-8"))
    assert now[0]["colours"] == first[0]["colours"]


def test_a_real_shirt_among_the_apps_kits_keeps_its_place_in_the_map(world):
    app = world.map.parent / kitmap.APP_FOLDER / "101 Rudar"
    (app / "p1").mkdir(parents=True)
    text = kitmap.with_app_block(world.map.read_text(encoding="utf-8-sig"), [(101, app.name)])
    world.map.write_text(text, encoding="utf-8")
    assert install.base_map(world.map).path_of(101) == app
    (app / "p1" / install.MARK).write_text("")
    assert install.base_map(world.map).path_of(101).name == "gen"


def test_colours_of_a_team_whose_kits_before_are_gone(world):
    work = workshop.Prepare(world.data, world.game, None, sources={103: "there", 101: "other"})
    assert work._under(103) == "there" and work._under(101).name == "gen"
    assert work._under(5) is None


# ---------------------------------------------------------------- what goes wrong


def test_a_team_that_fails_does_not_stop_the_others(world, monkeypatch):
    small(monkeypatch, trouble=(102,))
    made, said = world()
    assert last(said)[102] == ("failed", "ValueError: no") and list(made) == [101]
    for step in ("fill", "lay"):  # one of its kits, then its folder
        monkeypatch.setattr(job.kitfiles, step, lambda *a: 1 / 0)
        assert "ZeroDivisionError" in last(world([world.looks()[101]])[1])[101][1]


def test_a_kit_that_was_not_painted(world, monkeypatch):
    small(monkeypatch)
    monkeypatch.setattr(painting, "paint_kit", lambda work: (work[2]["id"], work[3], None, None))
    assert last(world([world.looks()[101]])[1])[101] == ("failed", f"not painted: {', '.join(KITS)}")


def test_a_team_whose_designs_cannot_be_decided(world, monkeypatch):
    small(monkeypatch)
    fine = painting.decide_group

    def decide_group(work):
        kits, _ = fine(work)
        return [k for k in kits if k[2]["id"] != 102], [(102, "ValueError: no colours")]

    monkeypatch.setattr(painting, "decide_group", decide_group)
    made, said = world()
    assert last(said)[102] == ("failed", "ValueError: no colours") and list(made) == [101]


def test_a_country_that_cannot_be_prepared(world, monkeypatch):
    def country(*a, **k):
        raise FantasyError("trouble")

    monkeypatch.setattr(workshop.Prepare, "country", country)
    assert last(world()[1])[101] == ("failed", "trouble")


def test_a_team_left_out_while_it_is_prepared(world, monkeypatch):
    monkeypatch.setattr(workshop.coherent, "team_of", lambda *a: None)
    small(monkeypatch)
    made, said = world()
    assert last(said)[102] == ("skipped", "its real shirts cannot be read") and list(made) == [101]


def test_nothing_to_make(world):
    made, said = world([world.looks()[103]])
    assert made == {} and said == [Team(103, "skipped", job.NO_FOLDER)]


# ---------------------------------------------------------------- the user stops it; the sites


def test_stopped_while_painting(world, monkeypatch):
    stop = threading.Event()
    kits = []

    def paint(*a):
        kits.append(a[2])
        stop.set()
        return {"collar": 20, "lost": {}}

    monkeypatch.setattr(painting.paint, "paint_picture", paint)
    made, said = world([world.looks()[101]], stop=stop)
    assert kits == ["p1"] and made == {} and last(said) == {101: ("cancelled", "")}


def test_stopped_before_it_begins(world):
    stop = threading.Event()
    stop.set()
    assert last(world(stop=stop)[1])[101] == ("cancelled", "")


def test_a_site_that_does_not_answer_is_said_and_can_be_left(world):
    class Clock(threading.Event):
        def wait(self, seconds=None):
            waited.append(seconds)
            return len(waited) > 2 or super().is_set()

    waited, asked = [], []

    def get(url, params=None, sleep=None, **more):
        asked.append(url)
        sleep(job.PAUSE)
        sleep(40)
        sleep(60)

    said = world([world.looks()[101]], get=get, stop=Clock())[1]
    waits = [e for e in said if isinstance(e, Wait)]
    assert [w.seconds for w in waits] == [40, 60] and waits[0].site in asked[0]  # not the pause after an answer
    assert last(said) == {101: ("cancelled", "")} and len(asked) == 1


def test_a_stop_does_not_wait_for_the_site(world):
    """a site may keep a question for a minute and a half"""
    stop, free = threading.Event(), threading.Event()

    def get(url, params=None, **more):
        stop.set()
        free.wait(30)
        return b"{}"

    begun = time.monotonic()
    try:
        said = world([world.looks()[101]], get=get, stop=stop)[1]
    finally:
        free.set()
    assert time.monotonic() - begun < 10 and last(said) == {101: ("cancelled", "")}


def test_what_is_asked_is_told_and_the_part_done_only_grows(world, monkeypatch):
    small(monkeypatch)

    def get(url, params=None, **more):
        raise web.WebError("no such page")

    said = world(get=get)[1]
    lines = [e.text for e in said if isinstance(e, Line)]
    assert any(t.startswith("Wikidata: the companies of") for t in lines)
    assert any("without" in t and "no such page" in t for t in lines)  # what went wrong too
    parts = [e.part for e in said if isinstance(e, (Step, Line))]
    assert parts == sorted(parts) and parts[0] == 0 and 0.9 <= parts[-1] < 1
    choosing = [e.part for e in said if isinstance(e, (Step, Line)) and 0 < e.part <= job.CHOSEN]
    assert len(set(choosing)) > 5  # it moves while the web is asked


def test_a_logo_no_site_told_of(world):
    said = []
    work = job.Job(world.game, world.data, [], tell=said.append)
    info = {"sponsor": {"name": "Alfa"}}
    work._letters(
        {"id": 1, "sponsor": {"text": "ALFA"}, "back_sponsor": {"logo": "x"}, "brand_info": info}, {"Alfa": 1}
    )
    assert said == [Problem(1, "letters", "chest: Alfa in letters, no site answered about its logo")]


# ---------------------------------------------------------------- several processes


class Halted:
    """a pool whose jobs never end by themselves"""

    def __init__(self):
        self.futures = []

    def submit(self, f, work):
        self.futures.append(Future())
        return self.futures[-1]


def test_the_processes_are_told_to_stop(world, monkeypatch):
    work = job.Job(world.game, world.data, [])
    work.said, work.halt = job.queue.SimpleQueue(), threading.Event()
    pool, group = Halted(), [({"id": 1}, ["p1"])]
    leagues = {n: job._League({}, [[(world.data, None, 0, group, None)], []]) for n in ("A", "B")}
    monkeypatch.setattr(work, "_leagues", lambda places: leagues)
    monkeypatch.setattr(work, "_fonts", lambda folders: ({}, None, {}))

    threading.Timer(0.4, work.stop.set).start()  # and no kit ends: it is not waited for
    with pytest.raises(job.Stopped):
        work._paint(pool, "Serbia", [])
    assert work.halt.is_set() and all(f.cancelled() for f in pool.futures)


def test_a_stop_ends_the_processes_at_work(world, monkeypatch):
    monkeypatch.setattr(job, "_start", _listen)
    work = job.Job(world.game, world.data, [], jobs=2)
    begun = time.monotonic()
    with pytest.raises(job.Stopped), work._working() as pool:
        future = pool.submit(time.sleep, 60)
        while not future.running():
            time.sleep(0.01)
        work.stop.set()
        work._results([future])
    assert time.monotonic() - begun < 30


def test_real_processes_speak_and_work(world, monkeypatch):
    """two processes: what they say comes back"""
    monkeypatch.setattr(job, "_start", _listen)
    work = job.Job(world.game, world.data, [], jobs=2)
    with work._pool() as pool:
        assert pool.submit(_speak, 7).result() is False
        assert work.said.get(timeout=20) == (7, "p1")
        work.halt.set()
        assert pool.submit(_speak, 8).result() is True


def _listen(data, said, stop):
    painting.listen(said.put, stop.is_set)


def test_a_process_is_ready_to_paint_before_it_works(world, monkeypatch):
    ready, said = [], job.queue.SimpleQueue()
    monkeypatch.setattr(workshop, "ready", ready.append)
    job._start(world.data, said, threading.Event())
    assert ready == [world.data] and _speak(3) is False and said.get() == (3, "p1")


def _speak(n):
    painting._listener["said"]((n, "p1"))
    return painting._listener["stopped"]()


def test_nothing_is_built_when_every_team_failed(world, monkeypatch):
    small(monkeypatch, trouble=(101, 102))
    made, said = world()
    assert made == {} and {last(said)[i][0] for i in (101, 102)} == {"failed"}
    assert not any("Building" in e.text for e in said if isinstance(e, Step))


# ---------------------------------------------------------------- the user's own sponsors


def test_the_sponsors_of_a_folder(world, tmp_path, monkeypatch):
    small(monkeypatch)
    folder = tmp_path / "Sponsor"
    its = folder / "Serbia" / "First League"
    logo(its / "101 Rudar Test" / "chest - Elixir.png")
    (its / "101 Rudar Test" / "back - Bad.png").write_bytes(b"no")
    logo(its / "102 Real Test" / "Other.png")
    made, said = world(options=Options(sponsors=folder))
    team = made[101].team
    assert team["brand_info"]["sponsor"]["name"] == "Elixir" and team["sponsor"]["own"]
    assert "sponsor" not in made[102].team or not made[102].team["sponsor"].get("own")
    problems = {(e.id, e.text) for e in said if isinstance(e, Problem) and e.kind == "sponsors"}
    assert problems == {
        (101, "back - Bad.png cannot be used as a logo: it is not a picture that can be read"),
        (102, "the sponsors of its real shirts stay: those of your folder are not used"),
    }


def test_only_the_sponsors_of_a_folder_and_there_are_none(world, tmp_path, monkeypatch):
    small(monkeypatch)
    (tmp_path / "Sponsor").mkdir()
    made, said = world(options=Options(sponsors=tmp_path / "Sponsor", only_mine=True))
    assert set(made) == {101, 102} and not [k for k in made[101].team if k.endswith("sponsor")]
    problems = [(e.id, e.text) for e in said if isinstance(e, Problem) and e.kind in ("sponsors", "letters")]
    assert problems == [(101, "no sponsor on the chest: your folder has none left for it")]


def test_the_folder_of_the_sponsors_is_gone(world, tmp_path):
    made, said = world(options=Options(sponsors=tmp_path / "gone"))
    assert not made and last(said)[101] == last(said)[102] == (
        "failed",
        f"the folder of the sponsors is not there: {tmp_path / 'gone'}",
    )
