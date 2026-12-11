"""The progress window of the checks with Claude (the bar, the step, what Claude does, the rows of the checks, Skip,
Cancel, Resume after a usage limit). The checks are run by fake work functions here: the real check is tested in
test_claude_kits."""

import datetime
import threading

import pytest

from conftest import buttons_without_tooltip
from flkm import claude_run
from flkm.catalog import Team
from flkm.claude_kits_window import Job, KitProgressWindow, _minutes
from flkm.claude_run import Cancelled, ClaudeError, Limits, Window

T0 = datetime.datetime(2026, 11, 30, 15, 0, tzinfo=datetime.timezone.utc)
BOLOGNA = Team(186, "Bologna", "BOL", "Serie A", "Italy", "UEFA")
INTER = Team(120, "Inter", "INT", "Serie A", "Italy", "UEFA")
LASK = Team(2078, "LASK", "LAS", "Bundesliga", "Austria", "UEFA")
FREE = Team(9, "Free FC", "FRE", None, None, None)


# --- the progress window ---------------------------------------------------------------------------------------------


class Made:
    def __init__(self, n, notes=()):
        self.textures = {f"p{i}": None for i in range(1, n + 1)}
        self.notes = list(notes)


class Work:
    """runs the checks: by default each says its steps and is done; a check can wait until it is cancelled, or fail"""

    def __init__(self, results=None, hold=(), fail=None):
        self.results, self.hold, self.fail = results or {}, set(hold), fail or {}
        self.started = []
        self.waiting = threading.Event()

    def __call__(self, job, step, activity, cancel):
        self.started.append(job.team.name)
        step(1, "Checking the kits with Claude")
        activity("Looking at home_mannequin.png")
        if job.team.id in self.hold:
            self.waiting.set()
            for _ in range(500):
                if cancel.cancelled:
                    raise Cancelled()
                threading.Event().wait(0.01)
        if job.team.id in self.fail:
            raise self.fail[job.team.id]
        step(2, "Checking the corrections")
        return self.results.get(job.team.id, Made(2))


def window(qtbot, work, clock=None):
    w = KitProgressWindow(work, clock=clock)
    qtbot.addWidget(w)
    return w


def rows(w):
    return [w.list.item(i).text() for i in range(w.list.count())]


def test_teams_are_made_one_after_the_other(qtbot):
    made = []
    w = window(qtbot, Work({120: Made(1, ["home: the socks are white"])}))
    w.team_done.connect(made.append)
    assert buttons_without_tooltip(w) == []
    w.add([Job(BOLOGNA, "sonnet"), Job(INTER, "sonnet")])
    qtbot.waitUntil(lambda: not w.running(), timeout=5000)
    assert [j.team for j in made] == [BOLOGNA, INTER]
    assert rows(w) == [
        "✓  Bologna: check of its kits with Sonnet — 2 kits checked",
        "✓  Inter: check of its kits with Sonnet — 1 kit checked, see the notes",
    ]
    assert w.list.item(1).toolTip() == "home: the socks are white\nClick to see the team"
    assert w.overall.value() == 2 and w.overall.maximum() == 2 and w.summary() == "2 of 2 finished, 2 done"
    assert w.team_label.text() == "Finished" and not w.skip_button.isEnabled() and w.resume_button.isHidden()


def test_the_window_says_what_happens_while_a_team_is_made(qtbot):
    now = [100.0]
    work = Work(hold={186})
    w = window(qtbot, work, clock=lambda: now[0])
    w.add([Job(BOLOGNA, "opus"), Job(INTER, "sonnet")])
    assert work.waiting.wait(5)
    qtbot.waitUntil(lambda: "Looking at" in w.activity_label.text(), timeout=5000)
    assert w.team_label.text() == "Bologna: check of its kits with Opus"
    assert w.step_label.text() == "Step 1 of 2: Checking the kits with Claude"
    assert w.busy.maximum() == 0  # a moving bar
    assert rows(w) == [
        "▶  Bologna: check of its kits with Opus — step 1 of 2: Checking the kits with Claude",
        "○  Inter: check of its kits with Sonnet — waiting",
    ]
    now[0] = 175.0
    w._tick()
    assert w.elapsed.text() == "1:15" and w.skip_button.isEnabled() and w.running()
    w.skip()  # Skip: Bologna stops, Inter goes on
    qtbot.waitUntil(lambda: not w.running(), timeout=5000)
    assert rows(w) == [
        "»  Bologna: check of its kits with Opus — skipped",
        "✓  Inter: check of its kits with Sonnet — 2 kits checked",
    ]
    assert w.busy.maximum() == 1 and w.elapsed.text() == ""
    w._tick()  # nothing running: no time shown
    assert w.elapsed.text() == ""


def test_cancel_stops_the_team_and_the_rest(qtbot):
    work = Work(hold={186})
    w = window(qtbot, work)
    w.add([Job(BOLOGNA, "sonnet"), Job(INTER, "sonnet"), Job(LASK, "sonnet")])
    assert work.waiting.wait(5)
    w.cancel_all()
    qtbot.waitUntil(lambda: not w.running(), timeout=5000)
    assert rows(w) == [
        "–  Bologna: check of its kits with Sonnet — cancelled",
        "–  Inter: check of its kits with Sonnet — cancelled",
        "–  LASK: check of its kits with Sonnet — cancelled",
    ]
    assert work.started == ["Bologna"] and w.summary() == "3 of 3 finished, 0 done"
    w.add([Job(FREE, "sonnet")])  # a new team after a cancel starts
    qtbot.waitUntil(lambda: not w.running(), timeout=5000)
    assert rows(w)[-1] == "✓  Free FC: check of its kits with Sonnet — 2 kits checked"


def test_a_team_that_fails_does_not_stop_the_others(qtbot):
    w = window(qtbot, Work(fail={186: ValueError("broken photo"), 120: RuntimeError()}))
    w.add([Job(BOLOGNA, "sonnet"), Job(INTER, "sonnet"), Job(LASK, "sonnet")])
    qtbot.waitUntil(lambda: not w.running(), timeout=5000)
    assert rows(w) == [
        "✗  Bologna: check of its kits with Sonnet — failed: broken photo",
        "✗  Inter: check of its kits with Sonnet — failed: RuntimeError",
        "✓  LASK: check of its kits with Sonnet — 2 kits checked",
    ]
    assert w.list.item(0).toolTip() == "broken photo"


def test_a_usage_limit_makes_the_teams_left_wait(qtbot):
    reached = Limits(Window(1.0, T0, "rejected"), None, T0)
    work = Work(fail={186: ClaudeError("Your Claude usage limit (5 hours) is reached", reached)})
    w = window(qtbot, work)
    w.add([Job(BOLOGNA, "sonnet"), Job(INTER, "sonnet"), Job(LASK, "sonnet")])
    qtbot.waitUntil(lambda: not w.running(), timeout=5000)
    assert rows(w) == [
        "✗  Bologna: check of its kits with Sonnet — failed: Your Claude usage limit (5 hours) is reached",
        "○  Inter: check of its kits with Sonnet — waiting (usage limit reached: Resume when it resets)",
        "○  LASK: check of its kits with Sonnet — waiting (usage limit reached: Resume when it resets)",
    ]
    assert not w.resume_button.isHidden() and w.cancel_button.isEnabled()
    assert w.team_label.text() == "Waiting: a usage limit was reached"
    assert w.step_label.text() == "2 checks waiting: Resume when the limit resets"
    w.add([Job(FREE, "sonnet")])  # waits too
    assert not w.running()
    work.fail = {}
    w.resume()
    qtbot.waitUntil(lambda: not w.running() and w.counts()[0] == 4, timeout=5000)
    assert rows(w)[1:] == [
        "✓  Inter: check of its kits with Sonnet — 2 kits checked",
        "✓  LASK: check of its kits with Sonnet — 2 kits checked",
        "✓  Free FC: check of its kits with Sonnet — 2 kits checked",
    ]


def test_cancel_while_waiting_for_a_limit(qtbot):
    reached = Limits(Window(1.0, T0, "rejected"), None, T0)
    w = window(qtbot, Work(fail={186: ClaudeError("limit", reached)}))
    w.add([Job(BOLOGNA, "sonnet"), Job(INTER, "sonnet")])
    qtbot.waitUntil(lambda: not w.running(), timeout=5000)
    w.cancel_all()
    assert (
        rows(w)[1] == "–  Inter: check of its kits with Sonnet — cancelled"
        and w.resume_button.isHidden()
        and not w.cancel_button.isEnabled()
    )
    w.skip()  # nothing running: nothing happens
    w.resume()
    assert not w.running()


def test_resume_while_running_and_a_click_on_a_team(qtbot):
    work = Work(hold={186})
    opened = []
    w = window(qtbot, work)
    w.open_team.connect(opened.append)
    w.add([Job(BOLOGNA, "sonnet"), Job(INTER, "sonnet")])
    assert work.waiting.wait(5)
    w.resume()  # running already: nothing else starts
    w.add([Job(LASK, "opus")])  # added while a check runs: it waits its turn
    w._clicked(w.list.item(0))  # not done yet: nothing
    assert work.started == ["Bologna"] and opened == []
    w.skip()
    qtbot.waitUntil(lambda: not w.running(), timeout=5000)
    w._clicked(w.list.item(1))
    assert opened == [120]
    w._activity(0, "late")  # what a team said after it stopped is not shown
    assert w.activity_label.text() == ""


def test_a_kit_check_job(qtbot):
    w = window(qtbot, Work({186: Made(1, ["away: corrected by Claude (body #000000)"])}))
    job = Job(BOLOGNA, "sonnet", kit="away")
    assert job.title() == "Bologna: check of the away kit with Sonnet" and len(job.steps()) == 2
    w.add([job])
    qtbot.waitUntil(lambda: not w.running(), timeout=5000)
    assert rows(w) == ["✓  Bologna: check of the away kit with Sonnet — 1 kit checked, see the notes"]


def test_the_close_button_hides_the_window(qtbot):
    w = window(qtbot, Work())
    w.show()
    w.close_button.click()
    assert not w.isVisible()


def test_minutes():
    assert _minutes(0) == "0:00" and _minutes(75.9) == "1:15" and _minutes(3600) == "60:00"


def test_the_real_clock():
    w = KitProgressWindow(Work())
    assert abs(w.clock() - datetime.datetime.now().timestamp()) < 5


@pytest.fixture(autouse=True)
def _no_real_claude():
    assert claude_run.run_task.__name__ == "never"  # conftest: these tests never run Claude Code
