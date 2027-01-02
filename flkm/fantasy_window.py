"""The page of the fantasy kits: one window, that stays open beside the app.

At first it says what is about to be made: the teams chosen, by league, with the kits each wears now, and which of them
will be made (only the fake ones, or all; every kit, or only the home, the away, the third, the goalkeeper's). Start
turns it into the progress of the work (flkm/fantasy/job.py, in a thread): a row for each team (waiting, working and at
what, done, done with something to look at, failed and why, left out, cancelled), the step running, the sites that do
not answer, and a log of all that is done and asked, as it happens. A team that fails does not stop the others: Retry
failed makes only those again. Closing the window does not stop the work. The kits made go nowhere by themselves: Accept
puts them among the changes that wait for Deploy.

A team that is done, chosen in the list, shows its new kits beside the ones it has now: they can be discarded, or made
again (Another one: other designs, from another seed).

With Claude Code there, the page can also have Claude look at the kits once they are made (flkm/fantasy/check.py): an
option before Start, off until the user turns it on, that says what it should use; or Check with Claude… on one team
afterwards. Without an answer the kits are good all the same: the rows say not checked, and Check the others… asks."""

import datetime
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from flkm import claude_run, render
from flkm.claude_dialog import MODELS, limits_text
from flkm.fantasy import FantasyError, check, edit, sponsorfolder
from flkm.fantasy.check import Checked
from flkm.fantasy.install import TERMS_URL
from flkm.fantasy.job import CHOICE, Line, Look, Made, Options, Problem, Step, Team, Wait
from flkm.fantasy_edit_dialog import EditDialog
from flkm.game import kits
from flkm.photo_kit_dialog import run_in_thread
from flkm.photokit import models
from flkm.team_page import to_pixmap

DONE_COLOUR, NOTE_COLOUR, FAILED_COLOUR, OUT_COLOUR = "#2e7d32", "#e08000", "#c62828", "#808080"
ABOUT = (
    "Invented kits, with real makers and sponsors. Each club keeps its colours and crest. Sponsors and logos are "
    "looked for on the web: the first time in a country it takes a while.<br><br>The pairings of clubs and sponsors "
    "are invented and imply no agreement; names, crests and logos are the property of their respective owners. "
    "The kits may be shared for free only, never for sale nor as real ones: "
    f'<a href="{TERMS_URL}">terms of the kits</a>.'
)
DISCARD_HELP = "Accept leaves these kits out: the team keeps the ones it has"
KIT_HEIGHT = 180  # of a kit in the comparison
COMPARING = (1220, [430, 760])  # width of the window with the comparison, and of its two parts
MARKS = {
    "working": "▶",
    "done": "✓",
    "accepted": "✓",
    "discarded": "–",
    "failed": "✗",
    "skipped": "»",
    "cancelled": "–",
}
SITE_TRIES = "asked 6 times, then the work goes on without it"
CHECKS = {
    "waiting": "Claude will look at it",
    "checking": "Claude is looking at it",
    "right": "checked",
    "noted": "checked",
    "corrected": "corrected by Claude",
    "not checked": "not checked",
}
QUIET = 10  # seconds without a word, before the page says so
_TEAM = Qt.UserRole


@dataclass
class Row:
    look: Look
    state: str = "waiting"  # waiting, working, done, accepted, discarded, failed, skipped, cancelled
    text: str = ""  # at what it is, or why
    problems: list[str] = field(default_factory=list)
    made: Made | None = None
    seed: int = 0  # the one its kits come from
    check: str = ""  # by Claude: none, waiting, or the state of a Checked
    check_text: str = ""  # why it is not checked
    notes: list[str] = field(default_factory=list)  # what it saw

    def look_at(self) -> list[str]:
        return self.problems + self.notes


@dataclass(frozen=True)
class Claude:
    """what the page asks of the app's Claude: ready() is it there; runs() the runs logged; confirm(task) shows what
    they will use, and gives the model or None; check(made, options, model, tell, stop) -> {team id: Made}"""

    ready: Callable[[], bool]
    runs: Callable[[], list]
    confirm: Callable[[claude_run.Task], str | None]
    check: Callable


@dataclass(frozen=True)
class Sponsors:
    """the user's own sponsors (flkm/fantasy/sponsorfolder.py): teams() all those of the game, logos: where they are
    prepared; the folder and its use (settings.SPONSORS) chosen the last time"""

    teams: Callable[[], list]
    logos: Path
    folder: str = ""
    use: str = "app"


class ReportDialog(QDialog):
    """what is in the folder of the sponsors"""

    def __init__(self, report: sponsorfolder.Report, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Sponsor folder")
        self.resize(720, 420)
        parts = [("Found", report.found), ("Not used", report.problems), ("Used, but look at them", report.warnings)]
        said = [f"{title}:\n" + "\n".join(f"  {line}" for line in lines) for title, lines in parts if lines]
        self.text = QPlainTextEdit("\n\n".join(said), readOnly=True)
        close = QPushButton("Close")
        close.setToolTip("Back to the page of the fantasy kits")
        close.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.addWidget(self.text)
        layout.addWidget(close, alignment=Qt.AlignRight)


class _Signals(QObject):
    said = Signal(object)
    ended = Signal(object, str)  # the teams made, why it stopped


def picture(kit: kits.Kit) -> QLabel:
    """a kit worn by the mannequin"""
    label = QLabel()
    try:
        worn = render.picture(kit.picture(1024), "mannequin", KIT_HEIGHT, models.of_kit(kit), kit.slot[0] == "g")
        label.setPixmap(to_pixmap(worn))
    except (ValueError, OSError) as e:  # damaged, or gone
        label.setText(f"Cannot read this kit: {e}")
    return label


def _kits_in(team_id: int, folder: Path) -> dict[str, kits.Kit]:
    """slot -> kit of a kitserver folder; none when it is gone (an undo, another program)"""
    return {k.slot: k for k in kits.folder_kits(team_id, folder, "")} if folder.is_dir() else {}


def _put(made: dict, checked: dict) -> None:
    """the kits after a check take the place of those before"""
    made.clear()
    made.update(checked)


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
    poster_wanted = Signal(object)  # the kits made: team id -> Made (a dict signal would lose the ids)
    sponsors_chosen = Signal(str, str)  # the folder of the user's own, and how it is used
    check_chosen = Signal(bool, str)  # Start: whether Claude checks the kits, and which one

    def __init__(
        self,
        work: Callable,
        keep: Callable[[list[Made]], dict[int, str]],
        parent: QWidget | None = None,
        clock: Callable[[], float] | None = None,
        claude: Claude | None = None,
        checks: tuple[bool, str] = (False, check.MODEL),
        sponsors: Sponsors | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Fantasy kits")
        self.setMinimumSize(760, 560)
        self.setModal(False)
        self.work, self.keep, self.claude = work, keep, claude
        self.sponsors = sponsors
        self.sponsor_folder = sponsors.folder if sponsors else ""
        self.model = ""  # the Claude chosen at Start to look at the kits; none
        self.checking = False  # does it look at the kits of the run going on?
        self.clock = clock or (lambda: datetime.datetime.now().timestamp())
        self.rows: dict[int, Row] = {}
        self.items: dict[int, QTreeWidgetItem] = {}
        self.stage = "empty"  # empty, looking, choice, running, over
        self.stop = threading.Event()
        self.options = Options()
        self.asked: list[int] = []  # the teams of the run going on
        self.started = self.heard = 0.0  # when the work began, and when it last said something
        self.part: float | None = 0.0  # of the kits being made; None: Claude looks at them, the teams are counted
        self.half = False  # are the kits made only half of the work? Claude looks at them afterwards
        self.signals = _Signals()
        self.signals.said.connect(self._said)
        self.signals.ended.connect(self._ended)

        self.title = QLabel()
        bold = self.title.font()
        bold.setBold(True)
        self.title.setFont(bold)
        self.about = QLabel(ABOUT, wordWrap=True, openExternalLinks=True)
        self.about.setStyleSheet("color: gray")
        self.fake_button = QRadioButton("Only the fake kits: the real ones stay as they are")
        self.fake_button.setToolTip(
            "The kits drawn by a kit maker, not a real club's, are made; the others are not touched"
        )
        self.real_button = QRadioButton("The real kits too, of all the teams")
        self.real_button.setToolTip("Every team chosen gets new kits, also in place of its real ones")
        self.again_box = QCheckBox("Also the kits that are fantasy already")
        self.again_box.setToolTip("Made again from the club's own colours: the ones there now are replaced")
        self.fake_button.setChecked(True)
        self.kit_boxes: dict[str, QCheckBox] = {}
        self.kit_row = QWidget()
        row = QHBoxLayout(self.kit_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("Kits:"))
        for name, slots in CHOICE.items():
            box = self.kit_boxes[name] = QCheckBox(name.capitalize())
            box.setChecked(True)
            box.setToolTip(
                f"Make the {name} kit{'s (the two go together)' if len(slots) > 1 else ''}; "
                "without the tick the one each team has stays as it is"
            )
            row.addWidget(box)
        row.addStretch(1)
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
        self.sponsor_box = QComboBox()
        for text, use in (
            ("chosen by the app", "app"),
            ("my folder first, then chosen by the app", "first"),
            ("only my folder", "only"),
        ):
            self.sponsor_box.addItem(text, use)
        self.sponsor_box.setCurrentIndex(self.sponsor_box.findData(sponsors.use if sponsors else "app"))
        self.sponsor_box.setToolTip(
            "Where the sponsors come from. Only my folder: where its logos are not enough, there is no sponsor"
        )
        self.folder_button = QPushButton("Sponsor folder…")
        self.folder_button.setToolTip(
            "The folder with your own logos: in _World for any team, in a folder for each country, league and team"
        )
        self.look_button = QPushButton("Check")
        self.look_button.setToolTip("What is in the folder: whom each logo is for, and what cannot be used")
        self.make_button = QPushButton("Make the folders")
        self.make_button.setToolTip(
            "Make in it the empty folders of the teams below, with the right names: put the logos there"
        )
        self.sponsor_label = QLabel(wordWrap=True)
        self.sponsor_label.setStyleSheet("color: gray")
        self.sponsor_row = QWidget()
        row = QHBoxLayout(self.sponsor_row)
        row.setContentsMargins(0, 0, 0, 0)
        for w in (QLabel("Sponsors:"), self.sponsor_box, self.folder_button, self.look_button, self.make_button):
            row.addWidget(w)
        row.addStretch(1)
        self.sponsor_row.setVisible(sponsors is not None)
        self.claude_box = QCheckBox("Check the kits with Claude")
        self.claude_box.setToolTip(
            "Claude looks at the kits once they are made, and corrects what it can: it uses your Claude usage limits"
        )
        self.claude_box.setChecked(checks[0])
        self.model_box = QComboBox()
        for alias, text in MODELS.items():
            self.model_box.addItem(text, alias)
        self.model_box.setCurrentIndex(self.model_box.findData(checks[1]))
        self.model_box.setToolTip("The Claude model that looks at the kits")
        self.claude_label = QLabel(wordWrap=True)
        self.claude_label.setStyleSheet("color: gray")
        self.claude_row = QWidget()
        row = QHBoxLayout(self.claude_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.claude_box)
        row.addWidget(self.model_box)
        row.addStretch(1)
        self.choice = QWidget()
        choice = QVBoxLayout(self.choice)
        choice.setContentsMargins(0, 0, 0, 0)
        kits_ = (self.fake_button, self.real_button, self.again_box, self.kit_row)
        options = (self.sponsor_row, self.sponsor_label, self.claude_row, self.claude_label)
        for w in (self.about, *kits_, *options, self.more_button, self.more):
            choice.addWidget(w)

        self.overall = QProgressBar(maximum=1000)
        self.step_label = QLabel(wordWrap=True)
        self.wait_label = QLabel(wordWrap=True)
        self.wait_label.setStyleSheet(f"color: {NOTE_COLOUR}")
        self.elapsed = QLabel()
        self.problems_box = QCheckBox("Only problems")
        self.problems_box.setToolTip("Show only the teams that failed, or that have something to look at")
        self.log_box = QCheckBox("Log")
        self.log_box.setToolTip("Show all that is done and asked online, as it happens; the text can be copied")
        self.log_box.setChecked(True)
        self.log = QPlainTextEdit(readOnly=True, maximumBlockCount=10000)
        self.log.setFixedHeight(130)
        self.progress = QWidget()
        progress = QVBoxLayout(self.progress)
        progress.setContentsMargins(0, 0, 0, 0)
        progress.addWidget(self.overall)
        step = QHBoxLayout()
        step.addWidget(self.step_label, 1)
        step.addWidget(self.elapsed)
        progress.addLayout(step)
        progress.addWidget(self.wait_label)
        progress.addWidget(self.log)
        boxes = QHBoxLayout()
        boxes.addWidget(self.problems_box)
        boxes.addWidget(self.log_box)
        boxes.addStretch(1)
        progress.addLayout(boxes)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Team", "Kits now", "What is made"])
        for column in (0, 1):
            self.tree.header().setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.tree.setToolTip("Double-click a team to open its page in the app")

        self.preview = QWidget()  # the kits of the team chosen in the list: now, and the new ones
        self.preview_title = QLabel()
        self.preview_title.setFont(bold)
        self.preview_scroll = QScrollArea(widgetResizable=True)
        self.again_button = QPushButton("Another one")
        self.again_button.setToolTip("Make this team's kits again with other designs: they take the place of these")
        self.discard_button = QPushButton("Discard")
        self.discard_button.setToolTip(DISCARD_HELP)
        self.change_button = QPushButton("Change…")
        self.change_button.setToolTip(
            "Choose this team's colours, sponsors, motif and designs, and make its kits again"
        )
        self.check_button = QPushButton("Check with Claude…")
        self.check_button.setToolTip("Claude looks at this team's new kits; first the app shows what it should use")
        self.notes_label = QLabel(wordWrap=True)  # what there is to look at
        self.notes_label.setStyleSheet(f"color: {NOTE_COLOUR}")
        preview = QVBoxLayout(self.preview)
        preview.setContentsMargins(0, 0, 0, 0)
        preview.addWidget(self.preview_title)
        preview.addWidget(self.notes_label)
        preview.addWidget(self.preview_scroll, 1)
        row = QHBoxLayout()
        row.addWidget(self.again_button)
        row.addWidget(self.discard_button)
        row.addWidget(self.change_button)
        row.addWidget(self.check_button)
        row.addStretch(1)
        preview.addLayout(row)
        self.preview.hide()
        self.splitter = QSplitter()
        self.splitter.addWidget(self.tree)
        self.splitter.addWidget(self.preview)

        self.start_button = QPushButton("Start")
        self.start_button.setToolTip("Make the kits: nothing changes in the game until you accept them and deploy")
        self.cancel_button = QPushButton("Cancel")
        self.retry_button = QPushButton("Retry failed")
        self.resume_button = QPushButton("Check the others…")
        self.resume_button.setToolTip(
            "Claude looks at the kits it has not checked; first the app shows what it should use"
        )
        self.accept_button = QPushButton("Accept")
        self.accept_button.setToolTip("Put the kits made among the changes: Changes > Deploy to the game installs them")
        self.poster_button = QPushButton("Make poster…")
        self.poster_button.setToolTip(
            "A picture for each league, its teams with the new kits; it asks where to save them"
        )
        self.close_button = QPushButton("Close")
        self.close_button.setToolTip(
            "Close this page: the work goes on, and the button in the status bar opens it again"
        )
        buttons = QHBoxLayout()
        for b in (self.start_button, self.cancel_button, self.retry_button, self.resume_button, self.accept_button):
            buttons.addWidget(b)
        buttons.addWidget(self.poster_button)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        for w in (self.title, self.choice, self.progress):
            layout.addWidget(w)
        layout.addWidget(self.splitter, 1)
        layout.addLayout(buttons)

        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self._tick)
        self.more_button.toggled.connect(self.more.setVisible)
        for box in (self.real_button, self.again_box, self.claude_box, *self.kit_boxes.values()):
            box.toggled.connect(self._plan)
        self.model_box.currentIndexChanged.connect(self._plan)
        self.sponsor_box.currentIndexChanged.connect(self._sponsors_changed)
        self.folder_button.clicked.connect(self.choose_sponsors)
        self.look_button.clicked.connect(self.look_at_sponsors)
        self.make_button.clicked.connect(self.make_sponsor_folders)
        self.problems_box.toggled.connect(self._filter)
        self.log_box.toggled.connect(self.log.setVisible)
        self.start_button.clicked.connect(self.start)
        self.cancel_button.clicked.connect(self.cancel)
        self.retry_button.clicked.connect(self.retry)
        self.accept_button.clicked.connect(self.accept_kits)
        self.close_button.clicked.connect(self.reject)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)  # Enter in the list presses none of them
        self.tree.itemDoubleClicked.connect(self._open)
        self.tree.currentItemChanged.connect(lambda: self._compare())
        self.again_button.clicked.connect(self.another)
        self.discard_button.clicked.connect(self.discard)
        self.change_button.clicked.connect(self.change)
        self.poster_button.clicked.connect(lambda: self.poster_wanted.emit(self._kept()))
        self.check_button.clicked.connect(lambda: self._check([self._current().look.id]))
        self.resume_button.clicked.connect(lambda: self._check(self._unchecked()))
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
        use = self.sponsor_box.currentData()
        return Options(
            self.again_box.isChecked(),
            self.real_button.isChecked(),
            self.banks_box.isChecked(),
            self.seed_box.value(),
            None if use == "app" else Path(self.sponsor_folder),
            use == "only",
            tuple(s for name, slots in CHOICE.items() if self.kit_boxes[name].isChecked() for s in slots),
        )

    # --- the user's own sponsors -------------------------------------------------------------------------------------

    def _sponsors_state(self, said: str = "") -> bool:
        """what there is to say of the folder; can the kits be made with it?"""
        folder = Path(self.sponsor_folder) if self.sponsor_folder else None
        there = folder is not None and folder.is_dir()
        self.sponsor_box.setEnabled(folder is not None)
        self.look_button.setEnabled(there)
        self.make_button.setEnabled(there)
        if folder:
            said = said or f"Your sponsors: {folder}" + ("" if there else ": this folder is not there now")
        self.sponsor_label.setText(said)
        self.sponsor_label.setVisible(bool(said) and self.sponsors is not None)
        return there or self.sponsor_box.currentData() == "app"

    def _sponsors_changed(self) -> None:
        self.sponsors_chosen.emit(self.sponsor_folder, self.sponsor_box.currentData())
        self._plan()

    def choose_sponsors(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Folder of your sponsors", self.sponsor_folder)
        if not folder:
            return
        self.sponsor_folder = folder
        if self.sponsor_box.currentData() == "app":  # chosen to be used
            self.sponsor_box.setCurrentIndex(self.sponsor_box.findData("first"))
        else:
            self._sponsors_changed()

    def look_at_sponsors(self) -> None:
        """what is in the folder, in a window of its own: many logos take a while"""
        folder = Path(self.sponsor_folder)
        self._sponsors_state("Looking at the logos…")
        self.look_button.setEnabled(False)

        def done(report: sponsorfolder.Report) -> None:
            self._sponsors_state()
            ReportDialog(report, self).exec()

        teams, logos = self.sponsors.teams(), self.sponsors.logos
        run_in_thread(
            lambda: sponsorfolder.SponsorFolder(folder, teams).check(logos), done, lambda why: self._sponsors_state(why)
        )

    def make_sponsor_folders(self) -> None:
        try:
            new = sponsorfolder.make_folders(Path(self.sponsor_folder), [r.look for r in self.rows.values()])
        except FantasyError as e:
            self._sponsors_state(str(e))
            return
        self._sponsors_state(f"{_count(new, 'new folder')} in {self.sponsor_folder}")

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
        self._claude_plan(making)
        self._show_state()
        self.start_button.setEnabled(self._sponsors_state() and making > 0)

    def _claude_there(self) -> bool:
        return self.claude is not None and self.claude.ready()

    def _claude_plan(self, teams: int) -> None:
        """the option of the check, and what it should use for so many teams"""
        there = self._claude_there()
        on = there and self.claude_box.isChecked()
        self.claude_row.setVisible(there)
        self.model_box.setEnabled(on)
        self.claude_label.setVisible(on and teams > 0)
        if not on:
            return
        done, runs = self.claude.runs(), check.runs(teams)
        tokens = runs * claude_run.estimate(done, check.about(teams))
        said = [f"About {tokens:,} tokens to look at them ({_count(runs, 'run')}), and more for those it corrects."]
        limits = claude_run.last_limits(done)
        if limits:
            said.append(limits_text(limits) + ".")
        if warning := claude_run.limit_warning(limits, datetime.datetime.now(datetime.timezone.utc)):
            said.append(warning)
        self.claude_label.setText(" ".join(said))

    # --- the work ----------------------------------------------------------------------------------------------------

    def start(self) -> None:
        self.options = self._chosen_options()
        self.model = self.model_box.currentData() if self._claude_there() and self.claude_box.isChecked() else ""
        self.check_chosen.emit(self.claude_box.isChecked(), self.model_box.currentData())
        self.begun.emit()
        self._run(list(self.rows), self.options.seed, self.model)

    def _run(self, teams: list[int], seed: int, model: str = "") -> None:
        """makes the kits of these teams; model: the Claude that looks at them afterwards"""
        self.checking = self.half = bool(model)
        self.part = 0.0
        for i in teams:
            self.rows[i] = Row(self.rows[i].look, seed=seed)
        looks, options = [self.rows[i].look for i in teams], replace(self.options, seed=seed)

        def work(tell, stop, made):
            made |= self.work(looks, options, tell, stop)
            if model and made and not stop.is_set():
                _put(made, self.claude.check(dict(made), options, model, tell, stop))

        self._begin(teams, work)

    def _check(self, teams: list[int]) -> None:
        """Claude looks at kits made already, when the user agrees to what it should use"""
        model = self.claude.confirm(check.about(len(teams), self.model_box.currentData()))
        if not model:
            return
        for i in teams:
            self.rows[i].check, self.rows[i].notes = "waiting", []
        self.part, self.half = None, False
        before = {i: self.rows[i].made for i in teams}
        options = replace(self.options, seed=self.rows[teams[0]].seed)
        self._begin(teams, lambda tell, stop, made: made.update(self.claude.check(before, options, model, tell, stop)))

    def _unchecked(self) -> list[int]:
        return [i for i, r in self.rows.items() if r.state == "done" and r.check == "not checked"]

    def _begin(self, teams: list[int], work: Callable) -> None:
        self.asked, self.stop, self.stage = teams, check.Stop(), "running"
        for i in teams:
            self._row(i)
        self._compare()
        self.step_label.setText("Starting…")
        self.wait_label.hide()
        self.log.clear()
        self.started = self.heard = self.clock()
        self.elapsed.clear()
        self.timer.start()
        self._show_state()
        self.changed.emit()
        threading.Thread(target=self._work, args=(work, self.stop), daemon=True).start()

    def _work(self, work: Callable, stop: threading.Event) -> None:
        made, why = {}, ""  # what was made before an error stays
        try:
            work(self.signals.said.emit, stop, made)
        except Exception as e:  # noqa: BLE001 (whatever it is, the page says it)
            why = str(e) or type(e).__name__
        self.signals.ended.emit(made, why)

    def _note(self, text: str) -> None:
        """a line of the log, with the time since the start"""
        self.heard = self.clock()
        self.log.appendPlainText(f"[{_minutes(self.heard - self.started)}] {text}")

    def _said(self, event) -> None:
        if isinstance(event, Wait):
            said = f"{event.site} does not answer: again in {event.seconds:.0f} s ({SITE_TRIES})."
            self.wait_label.setText(said)
            self.wait_label.show()
            self._note(said)
            return
        self.wait_label.hide()
        if isinstance(event, (Step, Line)):
            self._note(event.text)
            if isinstance(event, Step) and not self.stop.is_set():
                self.step_label.setText(event.text)
            if self.part is not None:  # once Claude looks at them, those made again do not take the bar back
                self.part = event.part
            self._numbers()
            return
        row = self.rows[event.id]
        if isinstance(event, Problem):
            row.problems.append(event.text)
        elif isinstance(event, Checked):
            row.check, row.check_text, row.notes = event.state, event.text, list(event.notes)
        else:
            if row.made and event.state == "working":  # made again, corrected
                row.problems = []
            row.state, row.text = event.state, event.text
            if row.made is not event.made:
                row.made = event.made
                self._compare(only=event.id)
            if event.state == "done" and self.checking and not row.check:
                row.check = "waiting"
        self._row(event.id)
        self._numbers()
        if said := self._for_log(event):
            self._note(f"{row.look.name}: {said}")
        if isinstance(event, Team) and event.state != "working":
            self.changed.emit()

    def _for_log(self, event) -> str:
        """a team's news; not what it is working at: the steps say it"""
        if isinstance(event, Problem):
            return event.text
        if isinstance(event, Checked):
            return CHECKS[event.state] + (f": {event.text}" if event.text else "")
        what = "left out" if event.state == "skipped" else event.state
        return "" if event.state == "working" else what + (f": {event.text}" if event.text else "")

    def _ended(self, made: dict[int, Made], why: str) -> None:
        self.stage = "over"
        self.timer.stop()
        for team_id, its in made.items():
            self.rows[team_id].made = its
        for i in self.asked:
            row = self.rows[i]
            if why and row.state in ("waiting", "working", "cancelled"):
                row.state, row.text = "failed", why
            if row.check in ("waiting", "checking"):
                row.check, row.check_text = "not checked", why or "cancelled"
            self._row(i)
        self.wait_label.hide()
        how = "Cancelled" if self.stop.is_set() else "Finished"
        self.step_label.setText(f"It stopped: {why}" if why else f"{how}: nothing is in the game yet")
        self._note(self.step_label.text())
        self._show_state()
        self.changed.emit()

    def running(self) -> bool:
        return self.stage == "running"

    def cancel(self) -> None:
        """before the start: nothing is made; while it works: the teams finished stay good"""
        if self.running():
            self.stop.set()
            self.cancel_button.setEnabled(False)
            self.step_label.setText("Stopping…")
            self._note("Cancel: stopping")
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
        self._run(self._left(), self.options.seed, self.model)

    # --- after -------------------------------------------------------------------------------------------------------

    def ready(self) -> list[Made]:
        """the kits made and not accepted yet"""
        return [r.made for r in self.rows.values() if r.made and r.state == "done"]

    def _current(self) -> Row | None:
        """the team chosen in the list, when its kits are made"""
        item = self.tree.currentItem()
        row = self.rows.get(item.data(0, _TEAM)) if item else None
        return row if row and row.made else None

    def _compare(self, only: int | None = None) -> None:
        """the new kits of the team chosen in the list beside those it has now; only: not unless it is that team"""
        row = self._current()
        if only is not None and (row is None or row.look.id != only):
            return
        if row is None:
            self.preview.hide()
            return
        if self.preview.isHidden():
            self.preview.show()
            self.resize(max(self.width(), COMPARING[0]), self.height())
            self.splitter.setSizes(COMPARING[1])
        now, new = (_kits_in(row.look.id, folder) for folder in (row.look.folder, row.made.built))
        page = QWidget()
        grid = QGridLayout(page)
        for column, text in enumerate(("Now", "New")):
            grid.addWidget(QLabel(text), 0, 2 * column)
        for n, slot in enumerate(s for s in row.made.slots if s in new):
            grid.addWidget(QLabel(kits.slot_name(slot)), 2 * n + 1, 0, 1, 2)
            grid.addWidget(picture(now[slot]) if slot in now else QLabel("no such kit"), 2 * n + 2, 0)
            grid.addWidget(picture(new[slot]), 2 * n + 2, 2)
        grid.setRowStretch(grid.rowCount(), 1)
        self.preview_scroll.setWidget(page)
        self._preview_state()

    def _preview_state(self) -> None:
        row = self._current()
        if row is None:
            return
        self.preview_title.setText(row.look.name + (" (discarded)" if row.state == "discarded" else ""))
        self.notes_label.setText("\n".join(row.look_at()))
        self.notes_label.setVisible(bool(row.look_at()))
        self.check_button.setVisible(self._claude_there() and row.state == "done")
        self.check_button.setEnabled(self.stage == "over")
        self.again_button.setEnabled(self.stage == "over")
        self.change_button.setVisible(row.made.invented)
        self.change_button.setEnabled(self.stage == "over")
        self.discard_button.setVisible(row.state in ("done", "discarded"))
        self.discard_button.setText("Keep them" if row.state == "discarded" else "Discard")
        self.discard_button.setToolTip(
            "These kits are accepted with the others" if row.state == "discarded" else DISCARD_HELP
        )

    def another(self) -> None:
        row = self._current()
        self._run([row.look.id], row.seed + 1)

    def change(self) -> None:
        """the team's own choices, by hand; its kits are made again with them"""
        row = self._current()
        dialog = EditDialog(row.made, self)
        if dialog.exec() == QDialog.Accepted:
            edit.save(row.made, dialog.entry())
            self._run([row.look.id], row.seed)

    def _kept(self) -> dict[int, Made]:
        """the kits made and not discarded, accepted ones too"""
        return {i: r.made for i, r in self.rows.items() if r.made and r.state in ("done", "accepted")}

    def discard(self) -> None:
        """the team's new kits left out by Accept, or taken back"""
        row = self._current()
        row.state = "done" if row.state == "discarded" else "discarded"
        self._row(row.look.id)
        self._show_state()
        self.changed.emit()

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
        look_at = sum(r.state in ("done", "accepted") and bool(r.look_at()) for r in self.rows.values())
        said = {
            "done": n["done"] + n["accepted"],
            "to look at": look_at,
            "failed": n["failed"],
            "left out": n["skipped"],
            "discarded": n["discarded"],
            "cancelled": n["cancelled"],
            "waiting": n["waiting"] + n["working"],
            "not checked": sum(r.state == "done" and r.check == "not checked" for r in self.rows.values()),
        }
        return f"{_count(len(self.rows), 'team')}: {', '.join(f'{v} {k}' for k, v in said.items() if v)}"

    def counts(self) -> tuple[int, int]:
        """(teams that have had their last word, teams)"""
        return self._over(self.rows), len(self.rows)

    def _over(self, teams) -> int:
        going = ("waiting", "working", "checking")
        return sum(self.rows[i].state not in going and self.rows[i].check not in going for i in teams)

    def _numbers(self) -> None:
        ended, teams = self.counts()
        cancelled = sum(r.state == "cancelled" for r in self.rows.values())
        if self.running():
            self.overall.setValue(round(1000 * self._done()))
        elif not cancelled:  # else it stays where it was
            self.overall.setValue(1000)
        self.overall.setFormat(f"%p% · {ended - cancelled} of {_count(teams, 'team')}")
        self.title.setText(self.summary())

    def _done(self) -> float:
        """how much of the run going on is done, from 0 to 1"""
        if self.part is not None:
            return self.part / 2 if self.half else self.part
        looked = self._over(self.asked) / len(self.asked)
        return (1 + looked) / 2 if self.half else looked

    def _row(self, team_id: int) -> None:
        row, item = self.rows[team_id], self.items[team_id]
        said = {
            "waiting": "waiting",
            "working": row.text,
            "done": f"done: {row.text}",
            "accepted": "accepted: waits for Deploy",
            "discarded": "discarded: the kits it has stay",
            "failed": f"failed: {row.text}",
            "skipped": f"left out: {row.text}",
            "cancelled": "cancelled",
        }[row.state]
        checked = f" · {CHECKS[row.check]}" if row.check and row.state in ("done", "accepted") else ""
        look_at = row.look_at()
        notes = f" · {_count(len(look_at), 'thing')} to look at" if look_at else ""
        item.setText(2, f"{MARKS.get(row.state, '○')} {said}{checked}{notes}")
        colours = {"done": DONE_COLOUR, "accepted": DONE_COLOUR, "failed": FAILED_COLOUR, "skipped": OUT_COLOUR}
        colours["discarded"] = OUT_COLOUR
        colour = NOTE_COLOUR if look_at and row.state in ("done", "accepted") else colours.get(row.state)
        for column in range(3):
            item.setForeground(column, QBrush(QColor(colour)) if colour and column == 2 else QBrush())
        why = [f"{CHECKS[row.check]}: {row.check_text}"] if row.check_text else []
        item.setToolTip(2, "\n".join([said, *why, *look_at]))
        self._hide(team_id)

    def _hide(self, team_id: int) -> None:
        row = self.rows[team_id]
        self.items[team_id].setHidden(self.problems_box.isChecked() and not (row.look_at() or row.state == "failed"))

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
        self.resume_button.setVisible(over and self._claude_there() and bool(self._unchecked()))
        ready = len(self.ready())
        self.poster_button.setVisible(over)
        self.poster_button.setEnabled(bool(self._kept()))
        self.accept_button.setVisible(over)
        self.accept_button.setEnabled(ready > 0)
        self.accept_button.setText(f"Accept {_count(ready, 'team')}" if ready else "Accept")
        self.close_button.setVisible(not before and self.stage != "looking")
        if running or over:
            self._numbers()
            self._filter()
        self._preview_state()

    def _open(self, item: QTreeWidgetItem) -> None:
        team_id = item.data(0, _TEAM)
        if team_id is not None:
            self.open_team.emit(team_id)

    def _tick(self) -> None:
        now = self.clock()
        quiet = f" · no news for {int(now - self.heard)} s" if now - self.heard >= QUIET else ""
        self.elapsed.setText(_minutes(now - self.started) + quiet)
