"""The page of the fantasy kits: what will be made, then how it goes, then the kits to accept. The kits are made by a
fake work function here: the real one is tested in test_fantasy_job."""

import datetime
import threading
from pathlib import Path

import pytest

from PySide6.QtWidgets import QDialog, QFileDialog, QLabel

import conftest
from conftest import build_ftex, buttons_without_tooltip, dxt5_block
from flkm import fantasy_window
from flkm.fantasy import FantasyError, sponsorfolder
from flkm.fantasy.job import Line, Look, Made, Options, Problem, Step, Team, Wait
from flkm.fantasy.check import Checked
from flkm.claude_run import Done, Limits, Window
from flkm.fantasy_window import Claude, FantasyWindow, ReportDialog, Sponsors
from test_fantasy_sponsorfolder import logo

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
        tell(Step("Serbia: colours, makers and sponsors", 0.0))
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
            made[look.id] = kits(look, todo)
            tell(Team(look.id, "done", ", ".join(todo), made[look.id]))
        return made

    def keep(self, made):
        self.kept.append([m.look.id for m in made])
        return {i: "disk full" for i in self.refused}


@pytest.fixture
def page(qtbot):
    def make(work=None, looks=(FAKE, MIXED, REAL, DONE, BARE), **more):
        work = work or Work()
        w = FantasyWindow(work, work.keep, **more)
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


def test_only_the_kits_ticked_are_made(page, qtbot):
    w = page(looks=(FAKE, MIXED))
    assert [b.text() for b in w.kit_boxes.values()] == ["Home", "Away", "Third", "Goalkeeper"]
    for box in list(w.kit_boxes.values())[1:3]:
        box.setChecked(False)
    assert said(w, FAKE) == "p1, g1, g2" and said(w, MIXED) == "not made: none of the kits chosen is fake"
    w.real_button.setChecked(True)
    assert said(w, MIXED) == "p1, g1, g2"
    w.start_button.click()
    finish(qtbot, w)
    assert w.fake_work.asked == [([1, 2], Options(real=True, kits=("p1", "g1", "g2")))]


def test_no_kit_ticked_no_start(page):
    w = page(looks=(FAKE,))
    for box in w.kit_boxes.values():
        box.setChecked(False)
    assert w.title.text().endswith("0 to make") and not w.start_button.isEnabled()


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
    assert w.overall.value() == w.overall.maximum() and w.overall.format() == "%p% · 5 of 5 teams"
    assert w.counts() == (5, 5)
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
    now = [100.0]
    work = Work(hold=True)
    w = page(work, looks=(FAKE,))
    w.clock = lambda: now[0]
    w.start_button.click()
    qtbot.waitUntil(lambda: "commons.wikimedia.org does not answer: again in 40 s" in w.wait_label.text())
    assert w.running() and said(w, FAKE) == "▶ painting p1" and w.title.text() == "1 team: 1 waiting"
    now[0] = 105.0
    w._tick()
    assert w.elapsed.text() == "0:05"
    now[0] = 165.0
    w._tick()
    assert w.elapsed.text() == "1:05 · no news for 65 s"
    w.close_button.click()
    assert not w.isVisible() and w.running()  # the work goes on
    w.show()
    w.cancel_button.click()
    assert not w.cancel_button.isEnabled() and w.step_label.text() == "Stopping…"
    finish(qtbot, w)
    assert w.overall.value() < w.overall.maximum() and w.overall.format() == "%p% · 0 of 1 team"  # not all done
    assert "[1:05] Cancel: stopping" in w.log.toPlainText()
    assert not w.wait_label.isVisible() and said(w, FAKE) == "– cancelled" and w.title.text() == "1 team: 1 cancelled"
    assert w.retry_button.text() == "Go on with the others" and not w.accept_button.isEnabled()


def test_the_log_tells_all_as_it_happens(page, qtbot):
    w = page(Work(hold=True), looks=(REAL, FAKE))
    now = [100.0]
    w.clock = lambda: now[0]
    w.start_button.click()
    qtbot.waitUntil(lambda: w.wait_label.isVisible())
    assert w.log.isVisible() and w.log.isReadOnly()
    now[0] = 190.0
    w._said(Step("Step 2 of 4 · Fiji: colours", 0.05))
    w._said(Line("Wikidata: the companies of Fiji…", 0.08))
    assert w.overall.value() == 80 and w.overall.format() == "%p% · 1 of 2 teams"
    w._said(Problem(1, "letters", "chest: ACME in letters"))
    assert w.step_label.text() == "Step 2 of 4 · Fiji: colours"  # a line changes only the log
    lines = w.log.toPlainText().splitlines()
    assert lines[0] == "[0:00] Serbia: colours, makers and sponsors"
    assert "[0:00] commons.wikimedia.org does not answer: again in 40 s" in lines[2]
    assert lines[-3:] == [
        "[1:30] Step 2 of 4 · Fiji: colours",
        "[1:30] Wikidata: the companies of Fiji…",
        "[1:30] Alfa: chest: ACME in letters",
    ]
    w.log_box.setChecked(False)
    assert not w.log.isVisible()
    w.cancel_button.click()
    finish(qtbot, w)
    assert w.log.toPlainText().endswith("Cancelled: nothing is in the game yet")
    assert "Gamma: left out: real kits" in w.log.toPlainText() and "Alfa: cancelled" in w.log.toPlainText()


def test_the_bar_leaves_room_for_the_check(page, qtbot):
    """the kits made are half of the work when Claude looks at them afterwards"""
    w = page(Work(hold=True), looks=(FAKE, MIXED))
    w.start_button.click()
    qtbot.waitUntil(lambda: w.wait_label.isVisible())
    w.half = True
    w._said(Step("Step 3 of 4", 0.8))
    assert w.overall.value() == 400
    for team in (1, 2):
        w._said(Team(team, "done", "p1", kits(FAKE)))
        w._said(Checked(team, "checking"))
    w._said(Step("Claude looks at the kits: 1-2 of 2 teams"))
    assert w.overall.value() == 500
    w._said(Checked(1, "right"))
    w._said(Step("Step 1 of 4", 0.0))  # one is made again, corrected: the bar does not go back
    assert w.overall.value() == 750
    w.cancel_button.click()
    finish(qtbot, w)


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


# ---------------------------------------------------------------- the check by Claude


class Looks:
    """Claude as the page knows it; what it says of each team, "right" else"""

    def __init__(self, there=True, agrees="opus", runs=(), hold=False, wrong=None, **said):
        self.there, self.agrees, self.logged, self.hold, self.wrong = there, agrees, list(runs), hold, wrong
        self.said_of = {int(k[1:]): v for k, v in said.items()}
        self.asked, self.confirmed, self.began = [], [], threading.Event()

    def confirm(self, task):
        self.confirmed.append(task)
        return self.agrees

    def check(self, made, options, model, tell, stop):
        self.asked.append((sorted(made), options.seed, model))
        for i in made:
            tell(Checked(i, "checking"))
        self.began.set()
        if self.wrong:
            raise self.wrong
        if self.hold:
            stop.wait(10)
            return made
        for i in made:
            state, *more = self.said_of.get(i, ("right",))
            if state == "corrected":
                tell(Team(i, "working", "painting p1"))
                tell(Team(i, "done", "p1", kits(made[i].look, ("p1",))))
            tell(Checked(i, state, *more))
        return made

    def app(self):
        return Claude(lambda: self.there, lambda: self.logged, self.confirm, self.check)


def test_the_check_is_offered_only_with_claude_and_is_off(page):
    assert not page().claude_row.isVisible()
    assert not page(claude=Looks(there=False).app()).claude_row.isVisible()
    w = page(claude=Looks().app())
    assert w.claude_row.isVisible() and not w.claude_box.isChecked() and not w.claude_label.isVisible()
    assert not w.model_box.isEnabled() and buttons_without_tooltip(w) == []


def test_what_the_check_should_use_is_said_before(page):
    now = datetime.datetime.now(datetime.timezone.utc)
    limits = Limits(Window(0.9, now + datetime.timedelta(hours=1), "allowed"), None, now)
    runs = [Done("fantasy check", "", "sonnet", 40000, 0.1, now, limits)] * 3
    w = page(claude=Looks(runs=runs).app())
    w.claude_box.setChecked(True)
    text = w.claude_label.text()
    assert "About 40,000 tokens" in text and "(1 run)" in text
    assert "5-hour: 90% used" in text and "this run could reach it" in text
    w = page(claude=Looks().app(), checks=(True, "opus"))  # as the user left it
    assert w.claude_box.isChecked() and w.model_box.currentData() == "opus"
    assert not page(looks=(REAL,), claude=Looks().app(), checks=(True, "opus")).claude_label.isVisible()  # none to make
    assert "60,000" in w.claude_label.text() and "used" not in w.claude_label.text()


def test_the_kits_made_are_looked_at_by_claude(page, qtbot):
    looks = Looks(t1=("corrected", "", ("still pale",)), t2=("not checked", "limit reached"))
    w = page(claude=looks.app(), work=Work(problems=(1,)))
    chosen = []
    w.check_chosen.connect(lambda *a: chosen.append(a))
    w.claude_box.setChecked(True)
    w.start_button.click()
    finish(qtbot, w)
    assert chosen == [(True, "sonnet")] and looks.asked == [([1, 2], 0, "sonnet")]
    assert (
        said_of(w, 1) == "✓ done: p1 · corrected by Claude · 1 thing to look at"
    )  # the letters went with the old kits
    assert said_of(w, 2) == "✓ done: p3 · not checked" and "limit reached" in w.items[2].toolTip(2)
    assert "1 not checked" in w.title.text() and len(w.ready()) == 2
    assert w.resume_button.isVisible()
    w.tree.setCurrentItem(w.items[1])
    assert w.notes_label.text() == "still pale"


def test_without_the_option_claude_is_not_asked(page, qtbot):
    looks = Looks()
    w = page(claude=looks.app())
    w.start_button.click()
    finish(qtbot, w)
    assert looks.asked == [] and not w.resume_button.isVisible() and "check" not in said_of(w, 1)


def test_the_teams_not_checked_can_be_checked_later(page, qtbot):
    looks = Looks(t1=("not checked", "limit reached"))
    w = page(claude=looks.app())
    w.claude_box.setChecked(True)
    w.start_button.click()
    finish(qtbot, w)
    looks.agrees = None
    w.resume_button.click()
    assert len(looks.asked) == 1 and w.stage == "over"  # the user did not agree
    looks.agrees, looks.said_of = "opus", {}
    w.resume_button.click()
    assert "1 team," in looks.confirmed[-1].what
    finish(qtbot, w)
    assert looks.asked[-1] == ([1], 0, "opus") and not w.resume_button.isVisible()
    assert said_of(w, 1).endswith("· checked") and len(w.ready()) == 2


def test_one_team_can_be_checked(page, qtbot):
    looks = Looks(t1=("noted", "", ("a torn sleeve",)))
    w = page(claude=looks.app())
    w.start_button.click()
    finish(qtbot, w)
    w.tree.setCurrentItem(w.items[1])
    w.again_button.click()
    finish(qtbot, w)
    assert looks.asked == []  # another one is not checked by itself
    w.check_button.click()
    finish(qtbot, w)
    assert looks.asked == [([1], 1, "opus")] and w.notes_label.text() == "a torn sleeve"
    looks.there = False
    w._show_state()
    assert not w.check_button.isVisible()


def test_a_check_cancelled_keeps_the_kits(page, qtbot):
    looks = Looks(hold=True)
    w = page(claude=looks.app(), work=Work(fail=(2,)))
    w.claude_box.setChecked(True)
    w.start_button.click()
    qtbot.waitUntil(lambda: said_of(w, 1).endswith("Claude is looking at it"))
    w.tree.setCurrentItem(w.items[1])
    assert w.counts() == (4, 5) and w.check_button.isVisible() and not w.check_button.isEnabled()
    w.cancel_button.click()
    assert w.stop.claude.cancelled
    finish(qtbot, w)
    assert said_of(w, 1).endswith("not checked") and [m.look.id for m in w.ready()] == [1]
    looks.hold, w.fake_work.fail = False, set()
    w.retry_button.click()  # with the check, as chosen at the start
    finish(qtbot, w)
    assert looks.asked[-1] == ([2], 0, "sonnet")


def test_a_check_that_breaks_keeps_the_kits(page, qtbot):
    w = page(claude=Looks(wrong=ValueError("odd")).app())
    w.claude_box.setChecked(True)
    w.start_button.click()
    finish(qtbot, w)
    assert len(w.ready()) == 2 and "odd" in w.items[1].toolTip(2) and "odd" in w.step_label.text()


def test_no_check_when_the_work_is_cancelled(page, qtbot):
    looks, work = Looks(), Work(hold=True)
    w = page(claude=looks.app(), work=work)
    w.claude_box.setChecked(True)
    w.start_button.click()
    assert work.said.wait(10)
    w.cancel_button.click()
    finish(qtbot, w)
    assert looks.asked == []


# ---------------------------------------------------------------- by hand, and the posters


def test_a_team_changed_by_hand_is_made_again(page, qtbot, monkeypatch):
    saved, answer = [], [QDialog.Rejected]
    monkeypatch.setattr(fantasy_window.EditDialog, "__init__", lambda self, made, parent: None)
    monkeypatch.setattr(fantasy_window.EditDialog, "exec", lambda self: answer[0])
    monkeypatch.setattr(fantasy_window.EditDialog, "entry", lambda self: {"motif": None})
    monkeypatch.setattr(fantasy_window.edit, "save", lambda made, fixed: saved.append((made.look.id, fixed)))
    w = page()
    w.start_button.click()
    finish(qtbot, w)
    w.tree.setCurrentItem(w.items[1])
    w.change_button.click()
    assert saved == [] and w.stage == "over"
    answer[0] = QDialog.Accepted
    w.change_button.click()
    finish(qtbot, w)
    assert saved == [(1, {"motif": None})] and w.fake_work.asked[-1][0] == [1]


def test_the_posters_are_of_the_kits_kept(page, qtbot):
    w = page()
    wanted = []
    w.poster_wanted.connect(lambda made: wanted.append(sorted(made)))
    w.start_button.click()
    assert not w.poster_button.isVisible()
    finish(qtbot, w)
    w.poster_button.click()
    w.tree.setCurrentItem(w.items[1])
    w.discard_button.click()
    w.accept_button.click()
    w.poster_button.click()
    assert wanted == [[1, 2], [2]]


# ---------------------------------------------------------------- the user's own sponsors


@pytest.fixture
def sponsored(page, tmp_path, monkeypatch):
    """the page with a folder of sponsors to choose: the next one chosen is .chosen; .reports: those shown"""
    monkeypatch.setattr(fantasy_window, "run_in_thread", conftest._now)
    reports, chosen = [], [str(tmp_path / "Sponsor")]
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: chosen[0])
    monkeypatch.setattr(ReportDialog, "exec", lambda self: reports.append(self.text.toPlainText()))

    def make(folder="", use="app"):
        w = page(sponsors=Sponsors(lambda: [FAKE, MIXED, REAL, DONE, BARE], tmp_path / "logos", folder, use))
        w.chosen, w.reports, w.saved = chosen, reports, []
        w.sponsors_chosen.connect(lambda *a: w.saved.append(a))
        return w

    (tmp_path / "Sponsor").mkdir()
    return make


def test_a_folder_of_sponsors_is_chosen_and_used(sponsored, qtbot, tmp_path):
    w, folder = sponsored(), tmp_path / "Sponsor"
    assert w.sponsor_row.isVisible() and not w.sponsor_box.isEnabled() and not w.sponsor_label.isVisible()
    assert not w.look_button.isEnabled() and not w.make_button.isEnabled() and w.start_button.isEnabled()
    w.chosen[0] = ""
    w.folder_button.click()
    assert w.saved == []
    w.chosen[0] = str(folder)
    w.folder_button.click()
    assert w.saved == [(str(folder), "first")] and str(folder) in w.sponsor_label.text()
    w.sponsor_box.setCurrentIndex(2)
    assert w.saved[-1] == (str(folder), "only")
    w.folder_button.click()  # another one: used as before
    assert w.saved[-1] == (str(folder), "only") and len(w.saved) == 3
    w.start_button.click()
    finish(qtbot, w)
    assert w.fake_work.asked[0][1] == Options(sponsors=folder, only_mine=True)


def test_back_to_the_sponsors_of_the_app(sponsored, qtbot, tmp_path):
    w = sponsored(str(tmp_path / "Sponsor"), "first")
    w.sponsor_box.setCurrentIndex(0)
    w.start_button.click()
    finish(qtbot, w)
    assert w.fake_work.asked[0][1] == Options()


def test_the_folder_remembered_is_not_there(sponsored, tmp_path):
    w = sponsored(str(tmp_path / "gone"), "first")
    assert "not there now" in w.sponsor_label.text() and not w.start_button.isEnabled()
    assert not w.look_button.isEnabled() and w.sponsor_box.isEnabled()
    w.sponsor_box.setCurrentIndex(0)  # without it
    assert w.start_button.isEnabled()


def test_the_folders_are_made_and_looked_at(sponsored, tmp_path):
    folder = tmp_path / "Sponsor"
    w = sponsored(str(folder), "first")
    w.make_button.click()
    assert (folder / "Serbia" / "First League" / "1 Alfa").is_dir() and "6 new folders in" in w.sponsor_label.text()
    logo(folder / "Serbia" / "Elixir.png")
    logo(folder / "Lost.png")
    w.look_button.click()
    assert "1 for Serbia" in w.reports[0] and "Not used:\n  Lost.png" in w.reports[0]
    assert "look at them" not in w.reports[0] and w.look_button.isEnabled()


def test_a_folder_that_cannot_be_used_is_said(sponsored, tmp_path, monkeypatch):
    w = sponsored(str(tmp_path / "Sponsor"), "first")

    def denied(*_):
        raise FantasyError("denied")

    monkeypatch.setattr(fantasy_window.sponsorfolder, "make_folders", denied)
    w.make_button.click()
    assert w.sponsor_label.text() == "denied"
    monkeypatch.setattr(fantasy_window.sponsorfolder, "SponsorFolder", denied)
    w.look_button.click()
    assert w.sponsor_label.text() == "denied" and w.reports == [] and w.look_button.isEnabled()


def test_the_report_has_a_tooltip_on_its_button(qtbot):
    d = ReportDialog(sponsorfolder.Report(["1 logo"], [], ["small"]))
    qtbot.addWidget(d)
    assert buttons_without_tooltip(d) == [] and "Used, but look at them:\n  small" in d.text.toPlainText()


def test_without_the_app_no_sponsor_folder(page):
    assert not page().sponsor_row.isVisible()
