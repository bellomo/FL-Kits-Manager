"""The page of the fantasy kits: what will be made, then how it goes, then the kits to accept. The kits are made by a
fake work function here: the real one is tested in test_fantasy_job."""

import threading
from pathlib import Path

import pytest

from PySide6.QtWidgets import QLabel

from conftest import build_ftex, buttons_without_tooltip, dxt5_block
from flkm.fantasy.job import Look, Made, Options, Problem, Step, Team, Wait
from flkm.fantasy_window import FantasyWindow

HERE = Path("kits")
FAKE = Look(1, "Alfa", "First League", "Serbia", fake=("p1", "p2", "p3", "g1"), folder=HERE)
MIXED = Look(2, "Beta", "First League", "Serbia", fake=("p3",), real=("p1", "p2", "g1"), folder=HERE)
REAL = Look(3, "Gamma", "Second League", "Serbia", real=("p1", "p2", "p3", "g1"), folder=HERE)
DONE = Look(4, "Delta", "Second League", "Serbia", fantasy=("p1", "p2", "p3", "g1"), folder=HERE)
BARE = Look(5, "Zeta", "Cup", "Malta")


def kits(look, slots=("p1",)):
    return Made(look, HERE, {}, HERE / str(look.id), slots, True)


class Work:
    """makes the kits: every team is done, but those that fail or have problems; hold: waits to be stopped"""

    refused = ()  # teams that cannot be accepted

    def __init__(self, fail=(), problems=(), hold=False, wrong=None):
        self.fail, self.problems, self.hold, self.wrong = set(fail), set(problems), hold, wrong
        self.asked, self.kept, self.said = [], [], threading.Event()

    def __call__(self, chosen, options, tell, stop):
        self.asked.append(([look.id for look in chosen], options))
        tell(Step("Serbia: colours, makers and sponsors"))
        made = {}
        for look in chosen:
            todo = options.todo(look)
            if not todo:
                tell(Team(look.id, "skipped", options.why_not(look)))
                continue
            tell(Team(look.id, "working", "painting p1"))
            if self.hold:
                tell(Wait("commons.wikimedia.org", 40.0))
                self.said.set()
                stop.wait(10)
                tell(Team(look.id, "cancelled"))
                continue
            if self.wrong:
                raise self.wrong
            if look.id in self.fail:
                tell(Team(look.id, "failed", "ValueError: no"))
                continue
            if look.id in self.problems:
                tell(Problem(look.id, "letters", "chest: ACME in letters, no logo found"))
            tell(Team(look.id, "done", ", ".join(todo)))
            made[look.id] = kits(look, todo)
        return made

    def keep(self, made):
        self.kept.append([m.look.id for m in made])
        return {i: "disk full" for i in self.refused}


@pytest.fixture
def page(qtbot):
    def make(work=None, looks=(FAKE, MIXED, REAL, DONE, BARE)):
        work = work or Work()
        w = FantasyWindow(work, work.keep)
        qtbot.addWidget(w)
        w.show()
        w.choose(list(looks))
        w.fake_work = work
        return w

    return make


def said(w, look, column=2):
    return w.items[look.id].text(column)


def finish(qtbot, w):
    qtbot.waitUntil(lambda: w.stage == "over", timeout=5000)


def groups(w):
    return [w.tree.topLevelItem(i) for i in range(w.tree.topLevelItemCount())]


# ---------------------------------------------------------------- before


def test_what_is_chosen_and_what_will_be_made(page):
    w = page()
    assert w.title.text() == "3 leagues, 5 teams: 2 to make"
    assert [g.text(0) for g in groups(w)] == [
        "Malta · Cup (1)",
        "Serbia · First League (2)",
        "Serbia · Second League (2)",
    ]
    assert said(w, MIXED, 1) == "fake: p3 · real: p1, p2, g1"
    assert said(w, FAKE) == "p1, p2, p3, g1, g2" and said(w, MIXED) == "p3"
    assert said(w, REAL) == "not made: real kits: left as they are"
    assert said(w, DONE) == "not made: fantasy kits already"
    assert w.start_button.isEnabled() and not w.progress.isVisible() and not w.accept_button.isVisible()
    w.again_box.setChecked(True)
    assert w.title.text().endswith("3 to make") and said(w, DONE) == "p1, p2, p3, g1, g2"
    w.real_button.setChecked(True)
    assert w.title.text().endswith("4 to make") and not w.again_box.isEnabled()  # every kit: also those


def test_nothing_to_make_no_start(page):
    w = page(looks=(REAL,))
    assert w.title.text() == "1 league, 1 team: 0 to make" and not w.start_button.isEnabled()


def test_the_other_options_go_with_the_start(page, qtbot):
    w = page(looks=(FAKE,))
    assert not w.more.isVisible()
    w.more_button.click()
    assert w.more.isVisible()
    w.banks_box.setChecked(True)
    w.seed_box.setValue(7)
    begun = []
    w.begun.connect(lambda: begun.append(1))
    w.start_button.click()
    finish(qtbot, w)
    assert w.fake_work.asked == [([1], Options(banks=True, seed=7))] and begun == [1]
    w.real_button.setChecked(True)  # hidden by now: nothing changes
    assert said(w, FAKE).startswith("✓ done")


def test_cancel_before_the_start_makes_nothing(page):
    w = page()
    w.cancel_button.click()
    assert not w.isVisible() and w.rows == {} and w.fake_work.asked == [] and w.stage == "empty"


def test_while_the_kits_are_looked_at(page):
    w = page()
    w.look(1)
    assert w.title.text() == "Looking at the kits 1 team wears now…" and w.tree.topLevelItemCount() == 0
    assert w.cancel_button.isVisible() and not w.start_button.isVisible() and not w.close_button.isVisible()
    w.look(3)
    assert w.title.text() == "Looking at the kits 3 teams wear now…"
    w.reject()  # Esc: the same as Cancel
    assert not w.isVisible() and w.stage == "empty"


# ---------------------------------------------------------------- the work


def test_every_team_says_how_it_went(page, qtbot):
    w = page(Work(fail={2}, problems={1}))
    w.start_button.click()
    assert w.progress.isVisible() and not w.choice.isVisible()
    finish(qtbot, w)
    assert w.title.text() == "5 teams: 1 done, 1 to look at, 1 failed, 3 left out"
    assert said(w, FAKE) == "✓ done: p1, p2, p3, g1, g2 · 1 thing to look at"
    assert "ACME in letters" in w.items[1].toolTip(2)
    assert said(w, MIXED) == "✗ failed: ValueError: no" and said(w, BARE).startswith("» left out: the game's own kits")
    assert w.overall.value() == 5 and w.counts() == (5, 5)
    assert w.step_label.text() == "Finished: nothing is in the game yet"
    w.problems_box.setChecked(True)
    assert [w.items[i].isHidden() for i in (1, 2, 3)] == [False, False, True]
    assert [g.isHidden() for g in groups(w)] == [True, False, True]
    w.problems_box.setChecked(False)
    assert not any(g.isHidden() for g in groups(w))


def test_the_teams_that_failed_are_made_again(page, qtbot):
    work = Work(fail={2})
    w = page(work)
    w.start_button.click()
    finish(qtbot, w)
    assert w.retry_button.isVisible() and w.retry_button.text() == "Retry failed"
    work.fail = set()
    w.retry_button.click()
    finish(qtbot, w)
    assert [ids for ids, _ in work.asked] == [[1, 2, 3, 4, 5], [2]]
    assert not w.retry_button.isVisible() and [m.look.id for m in w.ready()] == [1, 2]


def test_a_site_that_does_not_answer_and_the_stop(page, qtbot):
    ticks = iter([100.0, 165.0])
    work = Work(hold=True)
    w = page(work, looks=(FAKE,))
    w.clock = lambda: next(ticks)
    w.start_button.click()
    qtbot.waitUntil(lambda: "commons.wikimedia.org does not answer: again in 40 s" in w.wait_label.text())
    assert w.running() and said(w, FAKE) == "▶ painting p1" and w.title.text() == "1 team: 1 waiting"
    w._tick()
    assert w.elapsed.text() == "1:05"
    w.close_button.click()
    assert not w.isVisible() and w.running()  # the work goes on
    w.show()
    w.cancel_button.click()
    assert not w.cancel_button.isEnabled()
    finish(qtbot, w)
    assert not w.wait_label.isVisible() and said(w, FAKE) == "– cancelled" and w.title.text() == "1 team: 1 cancelled"
    assert w.retry_button.text() == "Go on with the others" and not w.accept_button.isEnabled()


@pytest.mark.parametrize("wrong, text", [(OSError("disk full"), "disk full"), (KeyError(), "KeyError")])
def test_work_that_breaks_is_told(page, qtbot, wrong, text):
    w = page(Work(wrong=wrong), looks=(FAKE, REAL))
    w.start_button.click()
    finish(qtbot, w)
    assert w.step_label.text() == f"It stopped: {text}" and said(w, FAKE) == f"✗ failed: {text}"


# ---------------------------------------------------------------- after


def test_accept_puts_the_kits_among_the_changes(page, qtbot):
    work = Work(problems={1})
    w = page(work)
    w.start_button.click()
    finish(qtbot, w)
    work.refused = (2,)
    assert w.accept_button.text() == "Accept 2 teams"
    w.accept_button.click()
    assert work.kept == [[1, 2]] and said(w, FAKE).startswith("✓ accepted: waits for Deploy")
    assert "cannot be accepted: disk full" in w.items[2].toolTip(2) and w.accept_button.text() == "Accept 1 team"
    work.refused = ()
    w.accept_button.click()
    assert work.kept[-1] == [2] and w.ready() == [] and not w.accept_button.isEnabled()
    assert w.title.text() == "5 teams: 2 done, 2 to look at, 3 left out"


def test_a_double_click_opens_the_team(page):
    w = page()
    opened = []
    w.open_team.connect(opened.append)
    w.tree.itemDoubleClicked.emit(w.items[2], 0)
    w.tree.itemDoubleClicked.emit(groups(w)[0], 0)  # a league
    assert opened == [2]


def test_every_button_says_what_it_does(page):
    assert buttons_without_tooltip(page()) == []


def test_the_time_of_the_window_is_the_clocks(qtbot):
    w = FantasyWindow(None, None)
    qtbot.addWidget(w)
    assert w.clock() > 1e9


# ---------------------------------------------------------------- the new kits beside those the team has


def folder_of(folder, colour, *slots):
    for s in slots:
        (folder / s).mkdir(parents=True)
        (folder / s / f"u1{s}.ftex").write_bytes(build_ftex(4, 4, 4, [dxt5_block(colour)]))
    return folder


@pytest.fixture
def compared(page, qtbot, tmp_path):
    """Alfa's kits made: p1 there before, p2 not; the row is chosen"""
    look = Look(1, "Alfa", "First League", "Serbia", ("p1",), folder=folder_of(tmp_path / "now", 0xF800, "p1"))
    built = folder_of(tmp_path / "new", 0x001F, "p1", "p2")

    class Paints(Work):
        def __call__(self, chosen, options, tell, stop):
            super().__call__(chosen, options, lambda e: None, stop)
            made = Made(look, tmp_path, {}, built, ("p1", "p2", "g1"), True)
            tell(Team(1, "done", "p1, p2, g1", made))
            tell(Team(3, "skipped", "real kits"))
            return {1: made}

    w = page(Paints(), looks=(look, REAL))
    w.start_button.click()
    finish(qtbot, w)
    w.tree.setCurrentItem(w.items[1])
    return w


def texts(w):
    return [x.text() for x in w.preview_scroll.widget().findChildren(QLabel) if x.text()]


def test_the_new_kits_beside_the_ones_there_now(compared):
    w = compared
    assert w.preview.isVisible() and w.preview_title.text() == "Alfa"
    assert texts(w) == ["Now", "New", "Home", "Away", "no such kit"]  # no picture of the keeper's: nothing to show
    pictures = [x for x in w.preview_scroll.widget().findChildren(QLabel) if not x.pixmap().isNull()]
    assert len(pictures) == 3
    now, new = (p.pixmap().toImage().pixelColor(5, 5) for p in pictures[:2])
    assert now.red() > 200 and new.blue() > 200
    w.tree.setCurrentItem(w.items[3])  # none made
    assert not w.preview.isVisible()


def test_a_kit_that_cannot_be_read_says_so(compared):
    w = compared
    next(w.rows[1].made.built.glob("p2/*.ftex")).write_bytes(b"nope")
    w._compare()
    assert any(t.startswith("Cannot read this kit") for t in texts(w))


def test_kits_discarded_are_not_accepted(compared):
    w = compared
    assert w.discard_button.text() == "Discard"
    w.discard_button.click()
    assert w.ready() == [] and not w.accept_button.isEnabled() and w.preview_title.text() == "Alfa (discarded)"
    assert said_of(w, 1) == "– discarded: the kits it has stay" and "1 discarded" in w.title.text()
    w.discard_button.click()
    assert len(w.ready()) == 1 and w.discard_button.text() == "Discard"
    w.accept_button.click()
    assert not w.discard_button.isVisible() and w.again_button.isEnabled()  # another one can still be asked


def said_of(w, team_id):
    return w.items[team_id].text(2)


def test_another_one_for_a_team_only(compared, qtbot):
    w = compared
    w.again_button.click()
    assert not w.preview.isVisible() or not w.again_button.isEnabled()
    finish(qtbot, w)
    assert [(ids, o.seed) for ids, o in w.fake_work.asked] == [([1, 3], 0), ([1], 1)]
    assert w.preview.isVisible() and said_of(w, 3).startswith("» left out")
    w.again_button.click()
    finish(qtbot, w)
    assert w.fake_work.asked[-1][1].seed == 2


def test_the_kits_of_a_team_show_as_soon_as_they_are_done(compared):
    w = compared
    made, w.rows[1].made = w.rows[1].made, None
    w._compare()
    assert not w.preview.isVisible()
    w._said(Team(3, "done", "p1", made))  # another team
    assert not w.preview.isVisible()
    w._said(Team(1, "done", "p1", made))
    assert w.preview.isVisible()
