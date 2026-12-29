"""The import dialog: the team folders of a kit pack and the game team each one goes to.

They are listed in the pack's own folders (countries, leagues), each with a box that ticks its sure matches (id and name
agree, or a single team with the name); the others show why they need checking. The user can tick them, or choose the
team by id or name (Choose team… or a double click). The sure ones of a pack with a single league start ticked; of a
pack with more of them the user ticks the leagues wanted.
"""

import os
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from flkm.catalog import Team
from flkm.game.kits import slot_name
from flkm.pack import Match, PackTeam

COLUMNS = ("Folder in the pack", "Kits", "Team in the game", "How it was matched")
CHECK_COLOUR = "#d9822b"  # rows the user should check
NOTE = (
    "Each kit of the pack replaces the team's kit of the same kind (Home, Away, ...); the team's other kits stay. "
    "A team whose kits come from the game files gets a kitserver folder with only the pack's kits. "
    "Nothing is written to the game before Deploy."
)


def _count(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


def size_text(size: int) -> str:
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{max(1, round(size / 1e6))} MB"


class ImportDialog(QDialog):
    """size(PackTeam): the bytes of its kits, that are copied to wait for Deploy"""

    def __init__(
        self,
        source_name: str,
        matches: list[Match],
        search: Callable[[str], list[Team]],
        size: Callable[[PackTeam], int] = lambda team: 0,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f"Import kits from {source_name}")
        self.resize(1000, 640)
        self.matches = list(matches)
        self.search, self.size = search, size
        self.summary = QLabel()
        self.search_edit = QLineEdit(placeholderText="Find a team, a league or a country", clearButtonEnabled=True)
        self.check_box = QCheckBox("Only the ones to check")
        self.check_box.setToolTip("Hide the teams that are sure; nothing is ticked or unticked")
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(COLUMNS)
        self.tree.setUniformRowHeights(True)
        self.groups: dict[tuple[str, ...], QTreeWidgetItem] = {}  # the folders of folders, by their names
        self.rows: list[QTreeWidgetItem] = []  # one for each match
        leagues = {m.pack_team.path.rpartition("/")[0] for m in self.matches}
        folders = [m.pack_team.path.split("/")[:-1] for m in self.matches]
        base = max(0, len(os.path.commonprefix(folders)) - 1)  # the folders all are in: only the last is shown
        self.under: dict[tuple[str, ...], list[int]] = {}  # the rows in each of them and in those in it
        for n, (m, folder) in enumerate(zip(self.matches, folders)):
            self.rows.append(item := QTreeWidgetItem())
            folder = tuple(folder[base:])
            self._add(folder, item)
            for depth in range(len(folder)):
                self.under.setdefault(folder[: depth + 1], []).append(n)
            self._fill(item, m, checked=len(leagues) == 1 and m.sure and m.team is not None)
        for folder, group in self.groups.items():
            group.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            group.setExpanded(len(folder) == 1 or len(leagues) == 1)
        for column, width in enumerate((340, 150, 240)):
            self.tree.setColumnWidth(column, width)
        self.tree.itemChanged.connect(self._ticked)
        self.tree.itemDoubleClicked.connect(lambda item, _column: self._choose_item(item))
        self.search_edit.textChanged.connect(self._filter)
        self.check_box.toggled.connect(self._filter)
        note = QLabel(NOTE)
        note.setWordWrap(True)
        note.setStyleSheet("color: gray")
        self.choose_button = QPushButton("Choose team…")
        self.choose_button.setToolTip("Choose the game team the selected kit folder goes to (or double-click its row)")
        self.choose_button.clicked.connect(self._choose_selected)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText("Add to changes")
        self.buttons.button(QDialogButtonBox.Ok).setToolTip("Add the ticked kits to the changes (installed by Deploy)")
        self.buttons.button(QDialogButtonBox.Cancel).setToolTip("Close without adding any kit")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        top, bottom = QHBoxLayout(), QHBoxLayout()
        top.addWidget(self.search_edit, 1)
        top.addWidget(self.check_box)
        bottom.addWidget(self.choose_button)
        bottom.addStretch()
        bottom.addWidget(self.buttons)
        layout = QVBoxLayout(self)
        layout.addWidget(self.summary)
        layout.addLayout(top)
        layout.addWidget(self.tree, 1)
        layout.addWidget(note)
        layout.addLayout(bottom)
        self._update()

    def _add(self, folder: tuple[str, ...], item: QTreeWidgetItem) -> None:
        """the item in its folder, made with those above it if it is not there"""
        if not folder:
            self.tree.addTopLevelItem(item)
            return
        if folder not in self.groups:
            self.groups[folder] = group = QTreeWidgetItem([folder[-1]])
            self._add(folder[:-1], group)
        self.groups[folder].addChild(item)

    def _fill(self, item: QTreeWidgetItem, m: Match, checked: bool) -> None:
        self.tree.blockSignals(True)
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        item.setFlags(flags | Qt.ItemIsUserCheckable if m.team else flags)
        item.setCheckState(0, Qt.Checked if checked else Qt.Unchecked)
        texts = (
            m.pack_team.name or "(the pack itself)",
            ", ".join(slot_name(s) for s in m.pack_team.slots),
            f"{m.team.name} (id {m.team.id})" if m.team else "—",
            m.how + (f": {m.note}" if m.note else ""),
        )
        for column, text in enumerate(texts):
            item.setText(column, text)
            item.setForeground(column, QBrush() if m.sure else QColor(CHECK_COLOUR))
        item.setToolTip(0, m.pack_team.path)
        self.tree.blockSignals(False)

    def _ticked(self, item: QTreeWidgetItem, _column: int) -> None:
        """a folder ticked: its sure teams, of those shown; unticked: all of those"""
        folder = next((f for f, group in self.groups.items() if group is item), None)
        if folder:
            on = item.checkState(0) == Qt.Checked
            self.tree.blockSignals(True)
            for n in self.under[folder]:
                if not self.rows[n].isHidden() and (self.matches[n].sure or not on):
                    self.rows[n].setCheckState(0, Qt.Checked if on else Qt.Unchecked)
            self.tree.blockSignals(False)
        self._update()

    def _update(self) -> None:
        """what each folder has, and the summary"""
        self.tree.blockSignals(True)
        for folder, group in self.groups.items():
            under = self.under[folder]
            ticked = [n for n in under if self.rows[n].checkState(0) == Qt.Checked]
            whole = ticked and all(self.rows[n].checkState(0) == Qt.Checked for n in under if self.matches[n].team)
            group.setCheckState(0, Qt.Checked if whole else Qt.PartiallyChecked if ticked else Qt.Unchecked)
            group.setText(1, _count(len(under), "team"))
            group.setText(3, ", ".join(self._doubts([self.matches[n] for n in under])))
        self.tree.blockSignals(False)
        chosen = [pack_team for pack_team, _ in self.chosen()]
        said = [f"{sum(m.sure for m in self.matches)} sure", *self._doubts(self.matches)]
        text = f"{_count(len(self.matches), 'team folder')}: {', '.join(said)}. "
        if chosen:
            size = sum(map(self.size, chosen))
            parts = [_count(len(chosen), "team"), _count(sum(len(t.slots) for t in chosen), "kit")]
            text += f"Ticked: {', '.join(parts + ([size_text(size)] if size else []))}."
        else:
            text += "Tick the leagues or the teams to import."
        self.summary.setText(text)
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(bool(chosen))

    @staticmethod
    def _doubts(matches: list[Match]) -> list[str]:
        unsure, lost = sum(not m.sure and m.team is not None for m in matches), sum(m.team is None for m in matches)
        return [f"{n} {what}" for n, what in ((unsure, "to check"), (lost, "not in this game")) if n]

    def _filter(self) -> None:
        """shows the teams with the text in their name, here or in the game, or in one of their folders'"""
        text = self.search_edit.text().strip().casefold()
        for m, item in zip(self.matches, self.rows):
            names = f"{m.pack_team.path}\n{m.team.name if m.team else ''}".casefold()
            item.setHidden(text not in names or (self.check_box.isChecked() and m.sure))
        for _, group in sorted(self.groups.items(), key=lambda g: -len(g[0])):  # those in it first
            group.setHidden(all(group.child(i).isHidden() for i in range(group.childCount())))
            if text and not group.isHidden():
                group.setExpanded(True)

    def chosen(self) -> list[tuple[PackTeam, Team]]:
        """the ticked rows: pack team folder and the game team it goes to"""
        return [
            (m.pack_team, m.team)
            for item, m in zip(self.rows, self.matches)
            if m.team is not None and item.checkState(0) == Qt.Checked
        ]

    def set_team(self, row: int, team: Team) -> None:
        self.matches[row] = Match(self.matches[row].pack_team, team, "chosen", True)
        self._fill(self.rows[row], self.matches[row], checked=True)
        self._update()

    def _choose_selected(self) -> None:
        self._choose_item(self.tree.currentItem())

    def _choose_item(self, item: QTreeWidgetItem | None) -> None:
        row = next((n for n, i in enumerate(self.rows) if i is item), None)
        if row is not None:
            self.choose_team(row)

    def choose_team(self, row: int) -> None:
        name = self.matches[row].pack_team.name
        text, ok = QInputDialog.getText(self, "Choose team", f"Game team for “{name}” (id or name):")
        if not ok or not text.strip():
            return
        found = self.search(text)
        exact = [t for t in found if str(t.id) == text.strip()]
        if exact or len(found) == 1:
            self.set_team(row, (exact or found)[0])
            return
        if not found:
            QMessageBox.warning(self, "Choose team", f"No team in the game matches “{text.strip()}”.")
            return
        labels = [f"{t.name} (id {t.id})" for t in found]
        label, ok = QInputDialog.getItem(self, "Choose team", f"Game team for “{name}”:", labels, 0, False)
        if ok and label in labels:
            self.set_team(row, found[labels.index(label)])
