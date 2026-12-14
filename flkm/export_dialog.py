"""The Export kits dialog: the teams by federation, country and league, each with a check box; checking a federation,
a country or a league checks all its teams. Teams whose kits are in the game's own files (no kitserver folder) are
grey: they are left out of the zip."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from flkm import export
from flkm.team_tree import NONE_NAMES

_TEAM_ID = Qt.UserRole
NO_FOLDER = "Its kits are in the game's own files: it is left out of the zip"
HELP = (
    "Check the teams to export, or a whole nation or league. The zip has their kit folders (to copy into the game "
    "folder) and map.txt with their lines (to add to SiderAddons\\content\\kits\\map.txt)."
)


class ExportDialog(QDialog):
    def __init__(self, catalog, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Export kits")
        self.resize(520, 640)
        self.catalog = catalog
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.teams: list[QTreeWidgetItem] = []
        for federation, countries in catalog.by_federation().items():
            fed = self._group(self.tree, federation or NONE_NAMES[0])
            for country, leagues in countries.items():
                nation = self._group(fed, country or NONE_NAMES[1])
                for league, teams in leagues.items():
                    group = self._group(nation, league or NONE_NAMES[2])
                    for team in teams:
                        self.teams.append(self._team(group, team))
        self.tree.itemChanged.connect(self.update_count)
        help_text = QLabel(HELP)
        help_text.setWordWrap(True)
        self.count = QLabel()
        self.export_button = QPushButton("Export…")
        self.export_button.setToolTip("Choose where to save the zip")
        self.export_button.setDefault(True)
        self.export_button.clicked.connect(self.accept)
        cancel = QPushButton("Cancel")
        cancel.setToolTip("Close without exporting")
        cancel.clicked.connect(self.reject)
        bottom = QHBoxLayout()
        bottom.addWidget(self.count, 1)
        bottom.addWidget(self.export_button)
        bottom.addWidget(cancel)
        layout = QVBoxLayout(self)
        layout.addWidget(help_text)
        layout.addWidget(self.tree)
        layout.addLayout(bottom)
        self.update_count()

    def _group(self, parent, name: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent, [name])
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
        item.setCheckState(0, Qt.Unchecked)
        return item

    def _team(self, parent: QTreeWidgetItem, team) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent, [team.name])
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
        item.setCheckState(0, Qt.Unchecked)
        item.setData(0, _TEAM_ID, team.id)
        if export.kit_folder(self.catalog, team.id) is None:
            item.setForeground(0, QBrush(QColor("gray")))
            item.setToolTip(0, NO_FOLDER)
        return item

    def team_ids(self) -> list[int]:
        """the teams checked"""
        return [i.data(0, _TEAM_ID) for i in self.teams if i.checkState(0) == Qt.Checked]

    def update_count(self) -> None:
        ids = self.team_ids()
        with_kits = sum(1 for i in ids if export.kit_folder(self.catalog, i) is not None)
        self.count.setText(f"{len(ids)} teams checked, {with_kits} with kits to export")
        self.export_button.setEnabled(with_kits > 0)
