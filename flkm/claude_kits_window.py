"""The progress window of the checks with Claude (a kit, or all the kits of a team made from photos): it stays open
beside the app while the checks run one after the other.

It always shows that something is happening: a bar of the checks done, the check and the step running (step n of m),
what Claude is doing right now (looking at a photo or a kit), a moving bar and the time the step has taken. Each check
has a row: waiting, working (its step), done (click it to see the team while the others run), done with notes, failed
(why), skipped, cancelled. Skip stops the check running and goes on with the next; Cancel stops it and the rest. When a
usage limit is reached the checks left wait, and Resume starts them again.
"""

import datetime
import threading
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from flkm import claude_run
from flkm.catalog import Team
from flkm.claude_kits import CHECK_STEPS, KIT_NAMES
from flkm.claude_run import Cancel, Cancelled, ClaudeError

DONE_COLOUR, NOTE_COLOUR, FAILED_COLOUR = "#2e7d32", "#e08000", "#c62828"


@dataclass
class Job:
    team: Team
    check_model: str  # sonnet or opus
    kit: str | None = None  # the kit checked (home, away, third, gk); None: all the team's kits made from photos
    status: str = "waiting"  # waiting, working, done, failed, skipped, cancelled
    text: str = ""  # the step running, or why it failed
    notes: tuple[str, ...] = ()
    result: object = None

    def steps(self) -> tuple[str, ...]:
        return CHECK_STEPS

    def title(self) -> str:
        what = f"the {KIT_NAMES[self.kit]} kit" if self.kit else "its kits"
        return f"{self.team.name}: check of {what} with {self.check_model.capitalize()}"


# --- the progress window ---------------------------------------------------------------------------------------------


class _Signals(QObject):
    step = Signal(int, int, str)  # job, step number, text
    activity = Signal(int, str)
    done = Signal(int, object)
    failed = Signal(int, str, bool)  # job, why, a usage limit (the teams left wait)
    stopped = Signal(int)  # the job was skipped or cancelled
    idle = Signal()


def _minutes(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


class KitProgressWindow(QDialog):
    """the checks, one after the other: do(job, step, activity, cancel) runs one, in a thread of its own (step(number,
    text) and activity(text) say what it does; Cancelled when stopped); team_done(job) when a check is done, in the
    window's thread"""

    team_done = Signal(object)
    open_team = Signal(int)
    changed = Signal()  # the checks done or running changed (the app's status bar follows)

    def __init__(self, do: Callable, parent: QWidget | None = None, clock: Callable[[], float] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Checks with Claude")
        self.setMinimumSize(620, 520)
        self.setModal(False)
        self.do = do
        self.clock = clock or (lambda: datetime.datetime.now().timestamp())
        self.jobs: list[Job] = []
        self.current: int | None = None
        self.cancel: Cancel | None = None
        self.stopping = False
        self.paused = False  # a usage limit was reached: the checks left wait for Resume
        self.step_started = 0.0
        self.signals = _Signals()
        self.overall = QProgressBar()
        self.overall.setTextVisible(True)
        self.team_label = QLabel()
        bold = self.team_label.font()
        bold.setBold(True)
        self.team_label.setFont(bold)
        self.step_label = QLabel()
        self.activity_label = QLabel(wordWrap=True)
        self.activity_label.setStyleSheet("color: gray")
        self.busy = QProgressBar()
        self.busy.setTextVisible(False)
        self.busy.setMaximumHeight(8)
        self.elapsed = QLabel()
        self.list = QListWidget()
        self.list.setToolTip("Click a check that is done to see the team's kits while the others run")
        self.skip_button = QPushButton("Skip")
        self.skip_button.setToolTip("Stop the check running now and go on with the next one")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setToolTip("Stop now: the check running is dropped, the checks done stay")
        self.resume_button = QPushButton("Resume")
        self.resume_button.setToolTip("Run the checks that are still waiting")
        self.close_button = QPushButton("Close")
        self.close_button.setToolTip("Close this window (the checks go on: the status bar shows them)")
        buttons = QHBoxLayout()
        buttons.addWidget(self.skip_button)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.resume_button)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.overall)
        layout.addWidget(self.team_label)
        layout.addWidget(self.step_label)
        layout.addWidget(self.busy)
        row = QHBoxLayout()
        row.addWidget(self.activity_label, 1)
        row.addWidget(self.elapsed)
        layout.addLayout(row)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self._tick)
        self.signals.step.connect(self._step)
        self.signals.activity.connect(self._activity)
        self.signals.done.connect(self._done)
        self.signals.failed.connect(self._failed)
        self.signals.stopped.connect(self._stopped)
        self.signals.idle.connect(self._idle)
        self.skip_button.clicked.connect(self.skip)
        self.cancel_button.clicked.connect(self.cancel_all)
        self.resume_button.clicked.connect(self.resume)
        self.close_button.clicked.connect(self.hide)
        self.list.itemClicked.connect(self._clicked)
        self._show_state()

    # --- the queue ---

    def add(self, jobs: list[Job]) -> None:
        """adds checks; they start at once unless others are running (they wait their turn)"""
        for job in jobs:
            self.jobs.append(job)
            item = QListWidgetItem()
            self.list.addItem(item)
            self._row(len(self.jobs) - 1)
        if self.current is None and not self.paused:
            self.stopping = False
            self._next()
        self._show_state()

    def running(self) -> bool:
        return self.current is not None

    def _next(self) -> None:
        waiting = [i for i, j in enumerate(self.jobs) if j.status == "waiting"]
        if not waiting or self.stopping or self.paused:
            self.current = None
            self.timer.stop()
            self._show_state()
            self.changed.emit()
            return
        i = waiting[0]
        self.current, self.cancel = i, Cancel()
        self.jobs[i].status, self.jobs[i].text = "working", "starting"
        self.step_started = self.clock()
        self.timer.start()
        self._row(i)
        self._show_state()
        self.changed.emit()
        threading.Thread(target=self._work, args=(i, self.jobs[i], self.cancel), daemon=True).start()

    def _work(self, i: int, job: Job, cancel: Cancel) -> None:
        s = self.signals
        try:
            result = self.do(
                job, lambda n, text: s.step.emit(i, n, text), lambda text: s.activity.emit(i, text), cancel
            )
        except Cancelled:
            s.stopped.emit(i)
        except ClaudeError as e:
            s.failed.emit(i, str(e), claude_run.limit_reached(e.limits))
        except Exception as e:  # noqa: BLE001 (a check that fails is shown in its row; the others go on)
            s.failed.emit(i, str(e) or type(e).__name__, False)
        else:
            s.done.emit(i, result)
        s.idle.emit()

    # --- what the thread says ---

    def _step(self, i: int, n: int, text: str) -> None:
        job = self.jobs[i]
        job.text = f"step {n} of {len(job.steps())}: {text}"
        self.step_started = self.clock()
        self.activity_label.setText("")
        self._row(i)
        self._show_state()

    def _activity(self, i: int, text: str) -> None:
        if i == self.current:
            self.activity_label.setText(text)

    def _done(self, i: int, result) -> None:
        job = self.jobs[i]
        job.status, job.result = "done", result
        job.notes = tuple(result.notes)
        count = len(result.textures)
        job.text = f"{count} kit{'s' if count != 1 else ''} checked" + (", see the notes" if job.notes else "")
        self._row(i)
        self.team_done.emit(job)

    def _failed(self, i: int, why: str, limit: bool) -> None:
        self.jobs[i].status, self.jobs[i].text = "failed", why
        if limit:
            self.paused = True  # the checks left wait: Resume when the limit resets
        self._rows()

    def _stopped(self, i: int) -> None:
        self.jobs[i].status = "cancelled" if self.stopping else "skipped"
        self.jobs[i].text = ""
        self._row(i)

    def _idle(self) -> None:
        if self.stopping:
            for i, job in enumerate(self.jobs):
                if job.status == "waiting":
                    job.status = "cancelled"
                    self._row(i)
        self.current, self.cancel = None, None
        self._next()

    # --- the buttons ---

    def skip(self) -> None:
        if self.cancel:
            self.cancel.cancel()

    def cancel_all(self) -> None:
        self.stopping = True
        self.paused = False
        if self.current is None:
            self._idle()
        else:
            self.cancel.cancel()
        self._show_state()

    def resume(self) -> None:
        self.paused, self.stopping = False, False
        self._rows()
        if self.current is None:
            self._next()

    def _clicked(self, item: QListWidgetItem) -> None:
        job = self.jobs[self.list.row(item)]
        if job.status == "done":
            self.open_team.emit(job.team.id)

    # --- what the window shows ---

    def counts(self) -> tuple[int, int]:
        """(checks finished, checks in all)"""
        return sum(j.status not in ("waiting", "working") for j in self.jobs), len(self.jobs)

    def summary(self) -> str:
        finished, total = self.counts()
        done = sum(j.status == "done" for j in self.jobs)
        return f"{finished} of {total} finished, {done} done"

    def _rows(self) -> None:
        for i in range(len(self.jobs)):
            self._row(i)

    def _row(self, i: int) -> None:
        job, item = self.jobs[i], self.list.item(i)
        mark = {"waiting": "○", "working": "▶", "done": "✓", "failed": "✗", "skipped": "»", "cancelled": "–"}
        words = {"waiting": "waiting", "skipped": "skipped", "cancelled": "cancelled", "failed": "failed"}
        said = job.text if job.status in ("working", "done") else words[job.status]
        if job.status == "failed":
            said += f": {job.text}"
        if job.status == "waiting" and self.paused:
            said += " (usage limit reached: Resume when it resets)"
        item.setText(f"{mark[job.status]}  {job.title()} — {said}")
        colour = {"done": NOTE_COLOUR if job.notes else DONE_COLOUR, "failed": FAILED_COLOUR}.get(job.status)
        item.setForeground(QBrush(QColor(colour)) if colour else QBrush())
        tips = list(job.notes) or ([job.text] if job.status == "failed" else [])
        if job.status == "done":
            tips.append("Click to see the team")
        item.setToolTip("\n".join(tips))

    def _show_state(self) -> None:
        finished, total = self.counts()
        self.overall.setRange(0, max(total, 1))
        self.overall.setValue(finished)
        self.overall.setFormat(f"{self.summary()} (of {total} check{'s' if total != 1 else ''})")
        working = self.current is not None
        self.busy.setRange(0, 0 if working else 1)  # a moving bar while a check runs
        self.busy.setValue(0 if working else 1)
        if working:
            job = self.jobs[self.current]
            self.team_label.setText(job.title())
            self.step_label.setText(job.text[:1].upper() + job.text[1:])
        else:
            left = sum(j.status == "waiting" for j in self.jobs)
            self.team_label.setText("Waiting: a usage limit was reached" if self.paused and left else "Finished")
            self.step_label.setText(
                f"{left} check{'s' if left != 1 else ''} waiting: Resume when the limit resets"
                if self.paused and left
                else ""
            )
            self.activity_label.setText("")
            self.elapsed.setText("")
        self.skip_button.setEnabled(working)
        self.cancel_button.setEnabled(working or (self.paused and any(j.status == "waiting" for j in self.jobs)))
        self.resume_button.setVisible(self.paused)

    def _tick(self) -> None:
        if self.current is not None:
            self.elapsed.setText(_minutes(self.clock() - self.step_started))
