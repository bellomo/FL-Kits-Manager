"""The team list: a tree federation > country > league > team, with a search box (team, league, country or id) and a
filter by the sources of the teams' kits (kit_sources.py), or by those that wear fake kits, or have changes that wait
for Deploy (in orange).

It is also where the teams that get fantasy kits are chosen: with a right click on a team, a league or a country, or
with check boxes (choose), which stay ticked by id while the search changes what is shown."""

from collections.abc import Iterator

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QBrush, QColor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from flkm import kit_sources
from flkm.catalog import Catalog
from flkm.team_page import PENDING_COLOUR

OPEN_UP = 50  # a search that finds at most this many teams shows them all opened up
PURPOSES = {  # what teams are ticked for -> the button that goes on, and its tooltip
    "fantasy": ("Make kits…", "Fantasy kits for the teams ticked: first a page that says what will be made"),
    "posters": ("Make posters…", "Posters of the teams ticked: first a page that says how they will be"),
}
NONE_NAMES = ("Other", "Unknown country", "No league")  # names for a missing federation, country, league
_TEAM_ID = Qt.UserRole
SOURCES_HELP = (
    "Show only the teams with kits from the sources ticked: Game (the game's own kits), FLKitsManager (kits made "
    "from photos in the app) or a kitserver folder (fan, _FL26Megapack for Mod Studio, ...). 'Only these sources': "
    "the team has no "
    "other source. 'Kits in the game now': the sources of the kits the game uses now, not all the ones it has."
)


class TeamTree(QWidget):
    team_selected = Signal(int)
    fantasy_requested = Signal(list)  # ids of the teams to make fantasy kits for
    posters_requested = Signal(list)  # ids of the teams to make posters of
    choosing_ended = Signal()  # the check boxes were taken away
    fake_wanted = Signal()  # the filter needs to know which teams wear fake kits: set_fake answers

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.catalog: Catalog | None = None
        self.search = QLineEdit(placeholderText="Search a team, league, country or id")
        self.search.setClearButtonEnabled(True)
        self.sources: kit_sources.Index | None = None
        self.chosen: set[str] = set()
        self.source_button = QToolButton(text="Sources", popupMode=QToolButton.InstantPopup)
        self.source_button.setToolTip(SOURCES_HELP)
        self.source_menu = QMenu(self.source_button)
        self.source_button.setMenu(self.source_menu)
        self.source_actions: dict[str, QAction] = {}
        self.only_action = QAction("Only these sources", self, checkable=True)
        self.now_action = QAction("Kits in the game now", self, checkable=True)
        self.all_action = QAction("Show all teams", self)
        self.fake: set[int] | None = None  # the teams that wear some fake kit; None: not looked for yet
        self.fake_action = QAction("Only teams with fake kits", self, checkable=True)
        self.fake_action.toggled.connect(self._fake_toggled)
        self.waiting: set[int] = set()  # the teams with changes that wait for Deploy
        self.waiting_action = QAction("Only teams waiting for Deploy", self, checkable=True)
        self.waiting_action.toggled.connect(self._refill)
        self.only_action.toggled.connect(self._refill)
        self.now_action.toggled.connect(self._refill)
        self.all_action.triggered.connect(self.show_all)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.choosing = False  # the teams have check boxes
        self.ticked: set[int] = set()  # also those a search hides
        self.shown: set[int] = set()
        self._filling = False
        self.count_label = QLabel()
        self.purpose = "fantasy"  # what the teams are ticked for: a key of PURPOSES
        text, tip = PURPOSES[self.purpose]
        self.make_button = QPushButton(text)
        self.make_button.setToolTip(tip)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setToolTip("Take the check boxes away: nothing is made")
        self.bar = QWidget()
        bar_layout = QHBoxLayout(self.bar)
        bar_layout.setContentsMargins(0, 0, 0, 0)
        bar_layout.addWidget(self.count_label, 1)
        bar_layout.addWidget(self.make_button)
        bar_layout.addWidget(self.cancel_button)
        self.bar.hide()
        self._count_later = QTimer(self, singleShot=True, interval=0)  # a league ticked changes many teams at once
        self._count_later.timeout.connect(self._count)
        self.make_button.clicked.connect(self._make)
        self.cancel_button.clicked.connect(lambda: self.choose(False))
        self.tree.itemChanged.connect(self._ticked)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(self.search, 1)
        row.addWidget(self.source_button)
        layout.addLayout(row)
        layout.addWidget(self.tree)
        layout.addWidget(self.bar)
        self.search.textChanged.connect(self._fill)
        self.tree.currentItemChanged.connect(self._chosen)

    def set_catalog(self, catalog: Catalog) -> None:
        self.catalog = catalog
        self._fill(self.search.text())

    def set_sources(self, index: kit_sources.Index) -> None:
        """the sources of every team: the filter offers the ones some team has (the ticked ones stay ticked)"""
        self.sources = index
        names = index.all_names()
        self.chosen &= set(names)
        self.source_menu.clear()
        self.source_actions = {}
        for name in names:
            action = self.source_menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(name in self.chosen)
            action.toggled.connect(lambda on, n=name: self._choose(n, on))
            self.source_actions[name] = action
        self.source_menu.addSeparator()
        for action in (self.only_action, self.now_action, self.fake_action, self.waiting_action, self.all_action):
            self.source_menu.addAction(action)
        self._refill()

    def _choose(self, name: str, on: bool) -> None:
        (self.chosen.add if on else self.chosen.discard)(name)
        self._refill()

    def show_all(self) -> None:
        for action in self.source_actions.values():
            action.setChecked(False)
        self.fake_action.setChecked(False)
        self.waiting_action.setChecked(False)

    def show_waiting(self) -> None:
        """only the teams waiting for Deploy, all of them, whatever the list showed"""
        self.show_all()
        self.search.clear()
        self.waiting_action.setChecked(True)

    def set_waiting(self, teams: set[int]) -> None:
        """the teams with changes that wait for Deploy; the team chosen stays so, when it is still shown"""
        if teams == self.waiting:
            return
        self.waiting = teams
        self.waiting_action.setText(f"Only teams waiting for Deploy ({len(teams)})")
        if not self.waiting_action.isChecked():
            for item in self._items():
                self._colour(item)
            return
        item = self.tree.currentItem()
        chosen = item.data(0, _TEAM_ID) if item else None
        self._refill()
        self.tree.blockSignals(True)  # it is open already
        self.select_team(chosen)
        self.tree.blockSignals(False)

    def _colour(self, item: QTreeWidgetItem) -> None:
        team_id = item.data(0, _TEAM_ID)
        if team_id is not None:
            waits = team_id in self.waiting
            item.setForeground(0, QBrush(QColor(PENDING_COLOUR)) if waits else QBrush())
            team = self.catalog.get(team_id)
            item.setToolTip(0, f"id {team_id} · {team.abbr}" + (" · waiting for Deploy" if waits else ""))

    def _fake_toggled(self, on: bool) -> None:
        self._refill()
        if on and self.fake is None:
            self.fake_wanted.emit()

    def set_fake(self, teams: set[int] | None) -> None:
        """the teams that wear some fake kit; None: to be looked for again (the kits may have changed)"""
        self.fake = teams
        self._fake_toggled(self.fake_action.isChecked())

    def _filters(self) -> int:
        return len(self.chosen) + self.fake_action.isChecked() + self.waiting_action.isChecked()

    def _refill(self) -> None:
        self.source_button.setText(f"Sources ({self._filters()})" if self._filters() else "Sources")
        self._fill(self.search.text())

    def _kept(self, team) -> bool:
        if self.fake_action.isChecked() and team.id not in self.fake:
            return False
        if self.waiting_action.isChecked() and team.id not in self.waiting:
            return False
        if self.sources is None:
            return True
        have = self.sources.now(team.id) if self.now_action.isChecked() else self.sources.names(team.id)
        return kit_sources.keep_team(have, self.chosen, self.only_action.isChecked())

    def _fill(self, text: str) -> None:
        self._filling = True
        try:
            self._show(text)
        finally:
            self._filling = False
        self._count()

    def _say(self, text: str) -> None:
        item = QTreeWidgetItem([text])
        item.setFlags(Qt.ItemIsEnabled)
        self.tree.addTopLevelItem(item)

    def _show(self, text: str) -> None:
        self.tree.clear()
        self.shown = set()
        if self.catalog is None:
            return
        if self.fake_action.isChecked() and self.fake is None:
            self._say("Looking at the kits the teams wear…")
            return
        found = [t for t in self.catalog.search(text, groups=True) if self._kept(t)]
        self.shown = {t.id for t in found}
        if not found:
            none = self.waiting_action.isChecked() and not self.waiting
            self._say("No team waits for Deploy" if none else "No team found")
            return
        for fed, countries in self.catalog.by_federation(found).items():
            fed_item = self._group(None, fed, 0, sum(len(ts) for ls in countries.values() for ts in ls.values()))
            for country, leagues in countries.items():
                country_item = self._group(fed_item, country, 1, sum(len(ts) for ts in leagues.values()))
                for league, teams in leagues.items():
                    league_item = self._group(country_item, league, 2, len(teams))
                    for t in teams:
                        item = QTreeWidgetItem(league_item, [t.name])
                        item.setData(0, _TEAM_ID, t.id)
                        self._colour(item)
        if self.choosing:
            self._boxes()
        if (text.strip() or self._filters()) and len(found) <= OPEN_UP:
            self.tree.expandAll()

    def _group(self, parent: QTreeWidgetItem | None, name: str | None, level: int, count: int) -> QTreeWidgetItem:
        item = QTreeWidgetItem([f"{name or NONE_NAMES[level]} ({count})"])
        if parent is None:
            self.tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    # --- the teams that get fantasy kits ---

    def _items(self) -> Iterator[QTreeWidgetItem]:
        it = QTreeWidgetItemIterator(self.tree)
        while it.value():
            yield it.value()
            it += 1

    def _make(self) -> None:
        asked = {"fantasy": self.fantasy_requested, "posters": self.posters_requested}[self.purpose]
        asked.emit(sorted(self.ticked))

    def choose(self, on: bool, purpose: str = "fantasy") -> None:
        """the check boxes, and the bar that says how many teams are ticked; off: the ticks are forgotten. purpose:
        what they are for; the ticks stay when only that changes"""
        if on:
            self.purpose = purpose
            text, tip = PURPOSES[purpose]
            self.make_button.setText(text)
            self.make_button.setToolTip(tip)
        if on == self.choosing:
            return
        self.choosing = on
        self.ticked.clear()
        self.bar.setVisible(on)
        self._filling = True
        self._boxes()
        self._filling = False
        self._count()
        if not on:
            self.choosing_ended.emit()

    def _boxes(self) -> None:
        """every team with its box (a group's follows those of its teams), or none"""
        for item in self._items():
            team_id = item.data(0, _TEAM_ID)
            if not self.choosing:
                item.setData(0, Qt.CheckStateRole, None)
            elif team_id is not None:
                item.setCheckState(0, Qt.Checked if team_id in self.ticked else Qt.Unchecked)
            elif item.childCount():
                item.setFlags(item.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable)

    def _ticked(self, item: QTreeWidgetItem) -> None:
        team_id = item.data(0, _TEAM_ID)
        if self._filling or not self.choosing or team_id is None:
            return
        (self.ticked.add if item.checkState(0) == Qt.Checked else self.ticked.discard)(team_id)
        self._count_later.start()

    def _count(self) -> None:
        teams = [t for i in self.ticked if (t := self.catalog.get(i))]
        self.ticked = {t.id for t in teams}  # after a reload: those the game still has
        leagues = len({(t.country, t.league) for t in teams})
        hidden = len(self.ticked - self.shown)
        self.count_label.setText(
            f"{leagues} league{'s' if leagues != 1 else ''}, {len(teams)} team{'s' if len(teams) != 1 else ''}"
            + (f" ({hidden} not shown)" if hidden else "")
        )
        self.make_button.setEnabled(bool(teams))

    def teams_under(self, item: QTreeWidgetItem) -> list[int]:
        """the teams shown under an item of the tree: itself, when it is one"""
        team_id = item.data(0, _TEAM_ID)
        if team_id is not None:
            return [team_id]
        return [t for n in range(item.childCount()) for t in self.teams_under(item.child(n))]

    def actions_of(self, item: QTreeWidgetItem | None) -> list[QAction]:
        """what a right click there offers; nothing where there is no team"""
        teams = self.teams_under(item) if item else []
        if not teams:
            return []
        name = item.text(0) if item.childCount() == 0 else f"the teams of {item.text(0)}"
        kits, posters = QAction(f"Make fantasy kits for {name}…", self), QAction(f"Make posters of {name}…", self)
        kits.triggered.connect(lambda: self.fantasy_requested.emit(teams))
        posters.triggered.connect(lambda: self.posters_requested.emit(teams))
        return [kits, posters]

    def _menu(self, where: QPoint) -> None:
        if actions := self.actions_of(self.tree.itemAt(where)):
            QMenu.exec(actions, self.tree.viewport().mapToGlobal(where))

    # --- the team open ---

    def select_team(self, team_id: int) -> bool:
        """chooses the team in the tree (opening its groups); False when the tree does not show it"""
        for item in self._items():
            if item.data(0, _TEAM_ID) == team_id:
                parent = item.parent()
                while parent is not None:
                    parent.setExpanded(True)
                    parent = parent.parent()
                self.tree.setCurrentItem(item)
                return True
        return False

    def _chosen(self, item: QTreeWidgetItem | None) -> None:
        team_id = item.data(0, _TEAM_ID) if item is not None else None
        if team_id is not None:
            self.team_selected.emit(team_id)
