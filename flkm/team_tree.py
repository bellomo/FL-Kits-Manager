"""The team list: a tree federation > country > league > team, with a search box (name or id) and a filter by the
sources of the teams' kits (kit_sources.py)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from flkm import kit_sources
from flkm.catalog import Catalog

OPEN_UP = 50  # a search that finds at most this many teams shows them all opened up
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

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.catalog: Catalog | None = None
        self.search = QLineEdit(placeholderText="Search a team by name or id")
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
        self.only_action.toggled.connect(self._refill)
        self.now_action.toggled.connect(self._refill)
        self.all_action.triggered.connect(self.show_all)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(self.search, 1)
        row.addWidget(self.source_button)
        layout.addLayout(row)
        layout.addWidget(self.tree)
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
        for action in (self.only_action, self.now_action, self.all_action):
            self.source_menu.addAction(action)
        self._refill()

    def _choose(self, name: str, on: bool) -> None:
        (self.chosen.add if on else self.chosen.discard)(name)
        self._refill()

    def show_all(self) -> None:
        for action in self.source_actions.values():
            action.setChecked(False)

    def _refill(self) -> None:
        self.source_button.setText(f"Sources ({len(self.chosen)})" if self.chosen else "Sources")
        self._fill(self.search.text())

    def _kept(self, team) -> bool:
        if self.sources is None:
            return True
        have = self.sources.now(team.id) if self.now_action.isChecked() else self.sources.names(team.id)
        return kit_sources.keep_team(have, self.chosen, self.only_action.isChecked())

    def _fill(self, text: str) -> None:
        self.tree.clear()
        if self.catalog is None:
            return
        found = [t for t in self.catalog.search(text) if self._kept(t)]
        if not found:
            item = QTreeWidgetItem(["No team found"])
            item.setFlags(Qt.ItemIsEnabled)
            self.tree.addTopLevelItem(item)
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
                        item.setToolTip(0, f"id {t.id} · {t.abbr}")
        if (text.strip() or self.chosen) and len(found) <= OPEN_UP:
            self.tree.expandAll()

    def _group(self, parent: QTreeWidgetItem | None, name: str | None, level: int, count: int) -> QTreeWidgetItem:
        item = QTreeWidgetItem([f"{name or NONE_NAMES[level]} ({count})"])
        if parent is None:
            self.tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    def select_team(self, team_id: int) -> bool:
        """chooses the team in the tree (opening its groups); False when the tree does not show it"""
        it = QTreeWidgetItemIterator(self.tree)
        while it.value():
            item = it.value()
            if item.data(0, _TEAM_ID) == team_id:
                parent = item.parent()
                while parent is not None:
                    parent.setExpanded(True)
                    parent = parent.parent()
                self.tree.setCurrentItem(item)
                return True
            it += 1
        return False

    def _chosen(self, item: QTreeWidgetItem | None) -> None:
        team_id = item.data(0, _TEAM_ID) if item is not None else None
        if team_id is not None:
            self.team_selected.emit(team_id)
