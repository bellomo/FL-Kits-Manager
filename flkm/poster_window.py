"""The page of the posters: one window, that stays open beside the app.

At first it sums up what was chosen, a poster for each league with its teams, and asks how the kits are to be shown: the
shirt alone or with the shorts and the socks, from the front, from behind or both, straight or turned a little; the
format of the files and the folder. Start turns it into the progress of the work (make_poster.make_chosen, in a
thread): each poster waiting, working, done, failed and why, or cancelled. Beside it the posters of the folder can be
looked at (poster_view.py): each new one is shown as soon as it is done. Closing the window does not stop the work."""

import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from flkm.make_poster import Poster
from flkm.poster_view import PosterView
from flkm.posters.shirts import View
from flkm.posters.sources import NATIONS
from flkm.team_page import open_folder

TEAMS = {  # which of the teams chosen -> what the choice says, and its tooltip
    "all": ("All", "A poster for each league, and one for each zone of the world of the national teams"),
    "clubs": ("Without national teams", "Only the posters of the leagues"),
    "nationals": ("Only national teams", "Only the posters of the national teams, by zone of the world"),
}
WEAR = {  # View.wear -> the same
    "shirt": ("Shirt only", "The shirts of each team, one over the other"),
    "shorts": ("Shirt and shorts", "The kits as they are worn, without the socks"),
    "socks": ("Shirt, shorts and socks", "The whole kits as they are worn"),
}
SIDES = {  # View.sides -> the same
    ("front",): ("Front", "The kits seen from the front"),
    ("back",): ("Back", "The kits seen from behind, with the sponsors of the back"),
    ("front", "back"): ("Front and back", "Each kit twice, from the front and from behind: smaller"),
}
KINDS = {  # the format of the files (settings.POSTER_FORMATS) -> the same
    "png": ("PNG", "Nothing is lost: about 4 MB for the poster of a league"),
    "webp": ("WebP", "About six times smaller than PNG, and the eye sees no difference"),
    "jpg": ("JPEG", "About three times smaller than PNG: every program opens it"),
}
COLOURS = {"done": "#2e7d32", "failed": "#c62828", "cancelled": "#808080"}


def _count(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


class _Signals(QObject):
    said = Signal(object)  # a Poster
    ended = Signal(str)  # why it stopped, or nothing


class PosterWindow(QDialog):
    """work(ids of the teams, view, folder, format, tell, stop) makes the posters, in a thread of its own: tell(Poster)
    says how each goes, stop (an Event) ends it"""

    begun = Signal()  # Start: the choice was carried out
    folder_used = Signal(str)  # Start, or a folder chosen: the one to begin with the next time
    kind_used = Signal(str)  # Start: the same, of the format of the files

    def __init__(self, work: Callable, parent: QWidget | None = None, folder: str = "", kind: str = "png"):
        super().__init__(parent)
        self.setWindowTitle("Posters")
        self.setMinimumSize(1100, 560)
        self.resize(1360, 700)
        self.setModal(False)
        self.setWindowFlags(Qt.Window)  # as the app's: minimised, maximised (the poster takes the room), in the taskbar
        self.work = work
        self.stage = "empty"  # empty, choice, running, over
        self.asked: dict = {}  # (country, league) -> its teams: all those chosen
        self.leagues: dict = {}  # the same, of the posters to make
        self.states: dict = {}  # the same -> how its poster is going
        self.items: dict = {}
        self.stop = threading.Event()
        self.signals = _Signals()
        self.signals.said.connect(self._said)
        self.signals.ended.connect(self._ended)

        self.title = QLabel("Choose teams in the list of the app to make their posters")
        bold = self.title.font()
        bold.setBold(True)
        self.title.setFont(bold)
        self.choice = QWidget()
        grid = QGridLayout(self.choice)
        grid.setContentsMargins(0, 0, 0, 0)
        self.wear_buttons = self._radios(grid, 0, "What", WEAR)
        self.side_buttons = self._radios(grid, 1, "Seen from", SIDES)
        self.turned_box = QCheckBox("Turned a little")
        self.turned_box.setToolTip("Towards the left sleeve, to show its sponsor too; else straight")
        grid.addWidget(self.turned_box, 2, 1, 1, 3)
        self.kind_buttons = self._radios(grid, 3, "Files", KINDS)
        self.kind_buttons[kind].setChecked(True)
        self.folder_row = QWidget()
        row = QHBoxLayout(self.folder_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.folder_edit = QLineEdit(folder, placeholderText="The folder the posters are saved in")
        self.folder_button = QPushButton("Choose…")
        self.folder_button.setToolTip("Choose the folder: posters of the same teams made there before are replaced")
        row.addWidget(QLabel("Folder:"))
        row.addWidget(self.folder_edit, 1)
        row.addWidget(self.folder_button)
        self.posters = PosterView()
        self.teams_buttons = self._radios(grid, 4, "Teams", TEAMS)
        self.teams_row = [grid.itemAtPosition(4, column).widget() for column in range(len(TEAMS) + 1)]
        for button in self.teams_buttons.values():
            button.clicked.connect(lambda: self.choose(self.asked))

        self.overall = QProgressBar()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Poster", "Teams", "How it goes"])
        for column in (0, 1):
            self.tree.header().setSectionResizeMode(column, QHeaderView.ResizeToContents)

        self.start_button = QPushButton("Start")
        self.start_button.setToolTip("Make the posters: the game and its kits are only read")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setToolTip(
            "Before Start: close the page. After: the posters begun are finished, no other is"
        )
        self.open_button = QPushButton("Open folder")
        self.open_button.setToolTip("Open the folder of the posters in Explorer")
        self.again_button = QPushButton("Other options")
        self.again_button.setToolTip("Back to the options, for other posters of the same teams")
        self.close_button = QPushButton("Close")
        self.close_button.setToolTip("Close this page: the work goes on, and Poster > Posters… opens it again")
        buttons = QHBoxLayout()
        for b in (self.start_button, self.cancel_button, self.open_button, self.again_button):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        left, sides = QWidget(), QSplitter()
        layout = QVBoxLayout(left)
        layout.setContentsMargins(0, 0, 0, 0)
        for w in (self.title, self.choice, self.folder_row, self.overall):
            layout.addWidget(w)
        layout.addWidget(self.tree, 1)
        layout.addLayout(buttons)
        sides.addWidget(left)
        sides.addWidget(self.posters)
        sides.setChildrenCollapsible(False)
        sides.setStretchFactor(1, 1)
        QVBoxLayout(self).addWidget(sides)

        self.folder_edit.textChanged.connect(self._folder_changed)
        self.tree.itemClicked.connect(self._clicked)
        self.folder_button.clicked.connect(self._choose_folder)
        self.start_button.clicked.connect(self.start)
        self.cancel_button.clicked.connect(self._cancel)
        self.open_button.clicked.connect(lambda: open_folder(self.folder()))
        self.again_button.clicked.connect(lambda: self.choose(self.asked))
        self.close_button.clicked.connect(self.close)
        self._folder_changed()

    def _radios(self, grid: QGridLayout, row: int, title: str, choices: dict) -> dict:
        """value -> its button; the first is chosen"""
        grid.addWidget(QLabel(f"{title}:"), row, 0)
        group, out = QButtonGroup(self), {}
        for column, (value, (text, tip)) in enumerate(choices.items(), 1):
            out[value] = button = QRadioButton(text)
            button.setToolTip(tip)
            button.setChecked(column == 1)
            group.addButton(button)
            grid.addWidget(button, row, column)
        return out

    def choose(self, leagues: dict) -> None:
        """what was chosen: (country, league) -> its teams, a poster each"""
        nationals = {key: teams for key, teams in leagues.items() if key[0] == NATIONS}
        clubs = {key: teams for key, teams in leagues.items() if key not in nationals}
        both = bool(nationals and clubs)
        for w in self.teams_row:
            w.setVisible(both)
        which = next(k for k, b in self.teams_buttons.items() if b.isChecked()) if both else "all"
        self.asked, self.stage = leagues, "choice"
        self.leagues = leagues = {"all": leagues, "clubs": clubs, "nationals": nationals}[which]
        self.states = {key: Poster(key, "waiting") for key in leagues}
        self.tree.clear()
        self.items = {}
        for key, teams in leagues.items():
            self.items[key] = item = QTreeWidgetItem([" - ".join(filter(None, key)), str(len(teams)), ""])
            item.addChildren([QTreeWidgetItem([t.name.strip()]) for t in teams])
            self.tree.addTopLevelItem(item)
        teams = sum(map(len, leagues.values()))
        self.title.setText(f"{_count(len(leagues), 'poster')} of {_count(teams, 'team')}, with the kits they wear now")
        self._show_state()

    def view(self) -> View:
        wear, sides = (
            next(v for v, b in buttons.items() if b.isChecked()) for buttons in (self.wear_buttons, self.side_buttons)
        )
        return View(wear, sides, self.turned_box.isChecked())

    def kind(self) -> str:
        return next(k for k, b in self.kind_buttons.items() if b.isChecked())

    def folder(self) -> Path | None:
        text = self.folder_edit.text().strip()
        return Path(text) if text else None

    def _folder_changed(self) -> None:
        self.posters.show_folder(self.folder())
        self._show_state()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self.posters.show_folder(self.folder())  # what there is now
        super().showEvent(event)

    def _clicked(self, item: QTreeWidgetItem) -> None:
        """the poster of that row, or of the team's row above, if it is made"""
        row = item.parent() or item
        file = next(self.states[key].file for key, i in self.items.items() if i is row)
        if file:
            self.posters.pause()
            self.posters.show_folder(self.folder(), file)

    def _choose_folder(self) -> None:
        if folder := QFileDialog.getExistingDirectory(self, "Folder for the posters", self.folder_edit.text()):
            self.folder_edit.setText(folder)
            self.folder_used.emit(folder)

    def _show_state(self) -> None:
        choice, running, over = (self.stage == s for s in ("choice", "running", "over"))
        self.choice.setVisible(choice)
        self.folder_row.setEnabled(not running)  # the posters are going there
        self.overall.setVisible(running or over)
        self.tree.setVisible(self.stage != "empty")
        self.start_button.setVisible(choice)
        self.start_button.setEnabled(bool(self.folder() and self.leagues))
        self.cancel_button.setVisible(choice or running)
        self.cancel_button.setEnabled(not (running and self.stop.is_set()))
        self.open_button.setVisible(bool(self.posters.files))
        self.again_button.setVisible(over)

    def start(self) -> None:
        self.stage, self.stop = "running", threading.Event()
        self.overall.setRange(0, sum(map(len, self.leagues.values())))  # the teams
        self.overall.setValue(0)
        for key in self.leagues:
            self._row(Poster(key, "waiting"))
        self.title.setText(f"Making {_count(len(self.leagues), 'poster')}…")
        self._show_state()
        self.begun.emit()
        self.folder_used.emit(str(self.folder()))
        self.kind_used.emit(self.kind())
        ids = [t.id for teams in self.leagues.values() for t in teams]
        args = ids, self.view(), self.folder(), self.kind(), self.signals.said.emit, self.stop
        threading.Thread(target=self._work, args=args, daemon=True).start()

    def _work(self, *args) -> None:
        why = ""
        try:
            self.work(*args)
        except Exception as e:  # noqa: BLE001 (whatever it is, the page says it)
            why = str(e) or type(e).__name__
        self.signals.ended.emit(why)

    def _cancel(self) -> None:
        if self.stage == "choice":
            self.close()
            return
        self.stop.set()
        self.title.setText("Finishing the posters begun…")
        self._show_state()

    def _row(self, poster: Poster) -> None:
        self.states[poster.key] = poster
        item = self.items[poster.key]
        text = f"{poster.teams} of {_count(len(self.leagues[poster.key]), 'team')}" if poster.teams else poster.text
        item.setText(2, ": ".join(filter(None, (poster.state, text))))
        item.setToolTip(2, poster.text)
        item.setForeground(2, QBrush(QColor(COLOURS[poster.state])) if poster.state in COLOURS else QBrush())

    def _said(self, poster: Poster) -> None:
        self._row(poster)
        if poster.file:  # it is shown, unless the user is watching the others go by
            self.posters.show_folder(self.folder(), None if self.posters.playing else poster.file)
        self.overall.setValue(sum(map(self._teams_done, self.states.values())))
        self._show_state()

    def _teams_done(self, poster: Poster) -> int:
        """all of them only when the poster is over: after the last one is drawn it is still to be saved"""
        teams = len(self.leagues[poster.key])
        return min(poster.teams, teams - 1) if poster.state in ("waiting", "working") else teams

    def _ended(self, why: str) -> None:
        for key, p in list(self.states.items()):
            if p.state in ("waiting", "working"):  # the work stopped before them
                self._row(Poster(key, "failed", why))
        self.stage = "over"
        states = [p.state for p in self.states.values()]
        counts = [f"{n} {s}" for s in ("done", "failed", "cancelled") if (n := states.count(s))]
        self.title.setText(f"Posters: {', '.join(counts)}")
        self.overall.setValue(self.overall.maximum())
        self._show_state()
