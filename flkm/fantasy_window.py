"""The page of the fantasy kits: one window, that stays open beside the app.

At first it says what is about to be made: the teams chosen, by league, with the kits each wears now, and which of them
will be made (only the fake ones, or all). Start turns it into the progress of the work (flkm/fantasy/job.py, in a
thread): a row for each team (waiting, working and at what, done, done with something to look at, failed and why, left
out, cancelled), the step running, the sites that do not answer. A team that fails does not stop the others: Retry
failed makes only those again. Closing the window does not stop the work. The kits made go nowhere by themselves:
Accept puts them among the changes that wait for Deploy."""

import datetime
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from flkm.fantasy.job import Look, Made, Options, Problem, Step, Team, Wait

DONE_COLOUR, NOTE_COLOUR, FAILED_COLOUR, OUT_COLOUR = "#2e7d32", "#e08000", "#c62828", "#808080"
ABOUT = (
    "Invented kits, with real makers and sponsors: for your own game, not to be shared as real ones. Each club keeps "
    "its colours and crest. Sponsors and logos are looked for on the web: the first time in a country it takes a while."
)
MARKS = {"working": "▶", "done": "✓", "accepted": "✓", "failed": "✗", "skipped": "»", "cancelled": "–"}
SITE_TRIES = "asked 6 times, then the work goes on without it"
_TEAM = Qt.UserRole


@dataclass
class Row:
    look: Look
    state: str = "waiting"  # waiting, working, done, accepted, failed, skipped, cancelled
    text: str = ""  # at what it is, or why
    problems: list[str] = field(default_factory=list)
    made: Made | None = None


class _Signals(QObject):
    said = Signal(object)
    ended = Signal(object, str)  # the teams made, why it stopped


def _count(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


def _minutes(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


class FantasyWindow(QDialog):
    """work(chosen, options, tell, stop) -> {team id: Made} makes the kits, in a thread of its own: tell(event) says how
    it goes, stop (an Event) ends it. keep(list of Made) puts them among the changes: {team id: why not}"""

    open_team = Signal(int)
    begun = Signal()  # Start: the choice was carried out
    changed = Signal()  # the app's status bar follows

    def __init__(
        self,
        work: Callable,
        keep: Callable[[list[Made]], dict[int, str]],
        parent: QWidget | None = None,
        clock: Callable[[], float] | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Fantasy kits")
        self.setMinimumSize(760, 560)
        self.setModal(False)
        self.work, self.keep = work, keep
        self.clock = clock or (lambda: datetime.datetime.now().timestamp())
        self.rows: dict[int, Row] = {}
        self.items: dict[int, QTreeWidgetItem] = {}
        self.stage = "empty"  # empty, looking, choice, running, over
        self.stop = threading.Event()
        self.options = Options()
        self.asked: list[int] = []  # the teams of the run going on
        self.started = 0.0
        self.signals = _Signals()
        self.signals.said.connect(self._said)
        self.signals.ended.connect(self._ended)

        self.title = QLabel()
        bold = self.title.font()
        bold.setBold(True)
        self.title.setFont(bold)
        self.about = QLabel(ABOUT, wordWrap=True)
        self.about.setStyleSheet("color: gray")
        self.fake_button = QRadioButton("Only the fake kits: the real ones stay as they are")
        self.fake_button.setToolTip(
            "The kits drawn by a kit maker, not a real club's, are made; the others are not touched"
        )
        self.real_button = QRadioButton("All the kits of all the teams, the real ones too")
        self.real_button.setToolTip("Every team chosen gets five new kits, also in place of its real ones")
        self.again_box = QCheckBox("Also the kits that are fantasy already")
        self.again_box.setToolTip("Made again from the club's own colours: the ones there now are replaced")
        self.fake_button.setChecked(True)
        self.more_button = QToolButton(text="More options", checkable=True, autoRaise=True)
        self.more_button.setToolTip("Banks among the sponsors; another seed")
        self.banks_box = QCheckBox("Banks may be sponsors")
        self.banks_box.setToolTip("Without it no team gets a bank on its shirts")
        self.seed_box = QSpinBox(maximum=999999)
        self.seed_box.setToolTip("The number all the choices come from: with another one the same teams get other kits")
        self.more = QWidget()
        more = QHBoxLayout(self.more)
        more.setContentsMargins(0, 0, 0, 0)
        for w in (self.banks_box, QLabel("Seed:"), self.seed_box):
            more.addWidget(w)
        more.addStretch(1)
        self.more.hide()
        self.choice = QWidget()
        choice = QVBoxLayout(self.choice)
        choice.setContentsMargins(0, 0, 0, 0)
        for w in (self.about, self.fake_button, self.real_button, self.again_box, self.more_button, self.more):
            choice.addWidget(w)

        self.overall = QProgressBar()
        self.step_label = QLabel(wordWrap=True)
        self.wait_label = QLabel(wordWrap=True)
        self.wait_label.setStyleSheet(f"color: {NOTE_COLOUR}")
        self.elapsed = QLabel()
        self.problems_box = QCheckBox("Only problems")
        self.problems_box.setToolTip("Show only the teams that failed, or that have something to look at")
        self.progress = QWidget()
        progress = QVBoxLayout(self.progress)
        progress.setContentsMargins(0, 0, 0, 0)
        progress.addWidget(self.overall)
        step = QHBoxLayout()
        step.addWidget(self.step_label, 1)
        step.addWidget(self.elapsed)
        progress.addLayout(step)
        progress.addWidget(self.wait_label)
        progress.addWidget(self.problems_box)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Team", "Kits now", "What is made"])
        for column in (0, 1):
            self.tree.header().setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.tree.setToolTip("Double-click a team to open its page in the app")

        self.start_button = QPushButton("Start")
        self.start_button.setToolTip("Make the kits: nothing changes in the game until you accept them and deploy")
        self.cancel_button = QPushButton("Cancel")
        self.retry_button = QPushButton("Retry failed")
        self.accept_button = QPushButton("Accept")
        self.accept_button.setToolTip("Put the kits made among the changes: Changes > Deploy to the game installs them")
        self.close_button = QPushButton("Close")
        self.close_button.setToolTip(
            "Close this page: the work goes on, and the button in the status bar opens it again"
        )
        buttons = QHBoxLayout()
        for b in (self.start_button, self.cancel_button, self.retry_button, self.accept_button):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        for w in (self.title, self.choice, self.progress):
            layout.addWidget(w)
        layout.addWidget(self.tree, 1)
        layout.addLayout(buttons)

        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self._tick)
        self.more_button.toggled.connect(self.more.setVisible)
        for box in (self.real_button, self.again_box):
            box.toggled.connect(self._plan)
        self.problems_box.toggled.connect(self._filter)
        self.start_button.clicked.connect(self.start)
        self.cancel_button.clicked.connect(self.cancel)
        self.retry_button.clicked.connect(self.retry)
        self.accept_button.clicked.connect(self.accept_kits)
        self.close_button.clicked.connect(self.reject)
        self.tree.itemDoubleClicked.connect(self._open)
        self._show_state()

    # --- before: what will be made -----------------------------------------------------------------------------------

    def look(self, teams: int) -> None:
        """the kits the teams wear are being looked at: choose follows"""
        self.rows, self.items = {}, {}
        self.tree.clear()
        self.stage = "looking"
        self.title.setText(f"Looking at the kits {_count(teams, 'team')} wear{'s' if teams == 1 else ''} now…")
        self._show_state()

    def choose(self, looks: list[Look]) -> None:
        """the teams chosen, with what they wear: the page asks what to do with them"""
        self.rows = {look.id: Row(look) for look in looks}
        self.items = {}
        self.stage = "choice"
        self.problems_box.setChecked(False)
        self._fill()
        self._plan()

    def _fill(self) -> None:
        self.tree.clear()
        leagues: dict = {}
        for row in sorted(self.rows.values(), key=lambda r: (r.look.country, r.look.league, r.look.name)):
            leagues.setdefault((row.look.country, row.look.league), []).append(row)
        for (country, league), rows in leagues.items():
            group = QTreeWidgetItem([f"{country} · {league} ({len(rows)})"])
            self.tree.addTopLevelItem(group)
            group.setFirstColumnSpanned(True)
            for row in rows:
                item = QTreeWidgetItem(group, [row.look.name, row.look.text(), ""])
                item.setData(0, _TEAM, row.look.id)
                self.items[row.look.id] = item
            group.setExpanded(True)

    def _chosen_options(self) -> Options:
        return Options(
            self.again_box.isChecked(), self.real_button.isChecked(), self.banks_box.isChecked(), self.seed_box.value()
        )

    def _plan(self) -> None:
        """which kits of every team are made, with the options as they are now"""
        if self.stage != "choice":
            return
        self.options = self._chosen_options()
        self.again_box.setEnabled(not self.options.real)
        making = 0
        for team_id, row in self.rows.items():
            todo = self.options.todo(row.look)
            making += bool(todo)
            item = self.items[team_id]
            item.setText(2, ", ".join(todo) if todo else f"not made: {self.options.why_not(row.look)}")
            for column in range(3):
                item.setForeground(column, QBrush() if todo else QBrush(QColor(OUT_COLOUR)))
        leagues = self.tree.topLevelItemCount()
        self.title.setText(f"{_count(leagues, 'league')}, {_count(len(self.rows), 'team')}: {making} to make")
        self._show_state()
        self.start_button.setEnabled(making > 0)

    # --- the work ----------------------------------------------------------------------------------------------------

    def start(self) -> None:
        self.options = self._chosen_options()
        self.begun.emit()
        self._run(list(self.rows))

    def _run(self, teams: list[int]) -> None:
        self.asked, self.stop, self.stage = teams, threading.Event(), "running"
        for i in teams:
            self.rows[i].state, self.rows[i].text, self.rows[i].problems = "waiting", "", []
            self._row(i)
        self.step_label.setText("Starting…")
        self.wait_label.setText("")
        self.started = self.clock()
        self.timer.start()
        self._show_state()
        self.changed.emit()
        looks = [self.rows[i].look for i in teams]
        threading.Thread(target=self._work, args=(looks, self.options, self.stop), daemon=True).start()

    def _work(self, looks: list[Look], options: Options, stop: threading.Event) -> None:
        try:
            made, why = self.work(looks, options, self.signals.said.emit, stop), ""
        except Exception as e:  # noqa: BLE001 (whatever it is, the page says it)
            made, why = {}, str(e) or type(e).__name__
        self.signals.ended.emit(made, why)

    def _said(self, event) -> None:
        if isinstance(event, Wait):
            self.wait_label.setText(f"{event.site} does not answer: again in {event.seconds:.0f} s ({SITE_TRIES}).")
            return
        self.wait_label.setText("")
        if isinstance(event, Step):
            self.step_label.setText(event.text)
            return
        row = self.rows[event.id]
        if isinstance(event, Problem):
            row.problems.append(event.text)
        else:
            row.state, row.text = event.state, event.text
        self._row(event.id)
        self._numbers()
        if isinstance(event, Team) and event.state != "working":
            self.changed.emit()

    def _ended(self, made: dict[int, Made], why: str) -> None:
        self.stage = "over"
        self.timer.stop()
        for team_id, kits in made.items():
            self.rows[team_id].made = kits
        for i in self.asked:
            row = self.rows[i]
            if why and row.state in ("waiting", "working", "cancelled"):
                row.state, row.text = "failed", why
                self._row(i)
        self.wait_label.setText("")
        self.step_label.setText(f"It stopped: {why}" if why else "Finished: nothing is in the game yet")
        self._show_state()
        self.changed.emit()

    def running(self) -> bool:
        return self.stage == "running"

    def cancel(self) -> None:
        """before the start: nothing is made; while it works: the teams finished stay good"""
        if self.running():
            self.stop.set()
            self.cancel_button.setEnabled(False)
            self.step_label.setText("Stopping after the kits being painted now…")
        else:
            self._forget()
            self.hide()

    def _forget(self) -> None:
        self.rows, self.items, self.stage = {}, {}, "empty"
        self.tree.clear()
        self.changed.emit()

    def _left(self) -> list[int]:
        return [i for i, r in self.rows.items() if r.state in ("failed", "cancelled")]

    def retry(self) -> None:
        self._run(self._left())

    # --- after -------------------------------------------------------------------------------------------------------

    def ready(self) -> list[Made]:
        """the kits made and not accepted yet"""
        return [r.made for r in self.rows.values() if r.made and r.state == "done"]

    def accept_kits(self) -> None:
        made = self.ready()
        wrong = self.keep(made)
        for m in made:
            row = self.rows[m.look.id]
            if m.look.id in wrong:
                row.problems.append(f"it cannot be accepted: {wrong[m.look.id]}")
            else:
                row.state = "accepted"
            self._row(m.look.id)
        self._show_state()
        self.changed.emit()

    def reject(self) -> None:
        """closed: the work goes on; a choice not carried out is dropped"""
        if self.stage in ("looking", "choice"):
            self.cancel()
        else:
            self.hide()

    # --- what the page shows -----------------------------------------------------------------------------------------

    def summary(self) -> str:
        """'31 teams: 12 done, 2 to look at, 17 waiting'"""
        n = Counter(r.state for r in self.rows.values())
        look_at = sum(r.state in ("done", "accepted") and bool(r.problems) for r in self.rows.values())
        said = {
            "done": n["done"] + n["accepted"],
            "to look at": look_at,
            "failed": n["failed"],
            "left out": n["skipped"],
            "cancelled": n["cancelled"],
            "waiting": n["waiting"] + n["working"],
        }
        return f"{_count(len(self.rows), 'team')}: {', '.join(f'{v} {k}' for k, v in said.items() if v)}"

    def counts(self) -> tuple[int, int]:
        """(teams that have had their last word, teams)"""
        return sum(r.state not in ("waiting", "working") for r in self.rows.values()), len(self.rows)

    def _numbers(self) -> None:
        ended, teams = self.counts()
        self.overall.setRange(0, max(teams, 1))
        self.overall.setValue(ended)
        self.title.setText(self.summary())

    def _row(self, team_id: int) -> None:
        row, item = self.rows[team_id], self.items[team_id]
        said = {
            "waiting": "waiting",
            "working": row.text,
            "done": f"done: {row.text}",
            "accepted": "accepted: waits for Deploy",
            "failed": f"failed: {row.text}",
            "skipped": f"left out: {row.text}",
            "cancelled": "cancelled",
        }[row.state]
        notes = f" · {_count(len(row.problems), 'thing')} to look at" if row.problems else ""
        item.setText(2, f"{MARKS.get(row.state, '○')} {said}{notes}")
        colours = {"done": DONE_COLOUR, "accepted": DONE_COLOUR, "failed": FAILED_COLOUR, "skipped": OUT_COLOUR}
        colour = NOTE_COLOUR if row.problems and row.state in ("done", "accepted") else colours.get(row.state)
        for column in range(3):
            item.setForeground(column, QBrush(QColor(colour)) if colour and column == 2 else QBrush())
        item.setToolTip(2, "\n".join([said, *row.problems]))
        self._hide(team_id)

    def _hide(self, team_id: int) -> None:
        row = self.rows[team_id]
        self.items[team_id].setHidden(self.problems_box.isChecked() and not (row.problems or row.state == "failed"))

    def _filter(self) -> None:
        for team_id in self.rows:
            self._hide(team_id)
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            group.setHidden(all(group.child(n).isHidden() for n in range(group.childCount())))

    def _show_state(self) -> None:
        before, running, over = self.stage == "choice", self.running(), self.stage == "over"
        self.choice.setVisible(before)
        self.progress.setVisible(running or over)
        self.start_button.setVisible(before)
        self.cancel_button.setVisible(before or running or self.stage == "looking")
        self.cancel_button.setEnabled(True)
        self.cancel_button.setToolTip(
            "Stop: the teams finished stay good, the others are not made" if running else "Nothing is made"
        )
        failed = sum(r.state == "failed" for r in self.rows.values())
        self.retry_button.setText("Retry failed" if failed else "Go on with the others")
        self.retry_button.setToolTip(
            "Make the kits of the teams that failed or were cancelled; the others stay as they are"
        )
        self.retry_button.setVisible(over and bool(self._left()))
        ready = len(self.ready())
        self.accept_button.setVisible(over)
        self.accept_button.setEnabled(ready > 0)
        self.accept_button.setText(f"Accept {_count(ready, 'team')}" if ready else "Accept")
        self.close_button.setVisible(not before and self.stage != "looking")
        if running or over:
            self._numbers()
            self._filter()

    def _open(self, item: QTreeWidgetItem) -> None:
        team_id = item.data(0, _TEAM)
        if team_id is not None:
            self.open_team.emit(team_id)

    def _tick(self) -> None:
        self.elapsed.setText(_minutes(self.clock() - self.started))
