"""The windows of the choices made by hand for the fantasy kits (flkm/fantasy/edit.py): those of one team, and the list
of all the user's own corrections, Claude's among them, to take some away."""

from pathlib import Path

from PySide6.QtGui import QColor, qGray
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from flkm.fantasy import FantasyError, edit
from flkm.fantasy.job import PLACES, Made
from flkm.game import kits

PICTURES = "Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"
AUTO, LETTERS, LOGO, NONE = "auto", "letters", "logo", "none"


class SponsorChoice(QWidget):
    """one sponsor: the generator's, a name in letters, a logo from a picture, or none"""

    def __init__(self, made: Made, mark: str, fixed: dict):
        super().__init__()
        self.made, self.mark = made, mark
        self.logo = None
        self.box = QComboBox()
        for text, kind in (("Chosen by the app", AUTO), ("In letters:", LETTERS), ("A logo…", LOGO), ("None", NONE)):
            self.box.addItem(text, kind)
        self.box.setToolTip(f"The sponsor on the {PLACES[mark]}")
        self.text = QLineEdit(maxLength=40, placeholderText="Name on the shirt")
        self.picture = QPushButton("Choose a picture…")
        self.picture.setToolTip("A picture of the logo, better a PNG without a background; it is copied, not changed")
        self.said = QLabel()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for w in (self.box, self.text, self.picture, self.said):
            layout.addWidget(w)
        layout.addStretch(1)
        self.box.currentIndexChanged.connect(self._show)
        self.picture.clicked.connect(self._choose)
        if mark in fixed:
            its = fixed[mark]
            kind = NONE if its is None else LETTERS if "text" in its else LOGO
            self.box.setCurrentIndex(self.box.findData(kind))
            self.text.setText(its["text"] if kind == LETTERS else "")
            self.logo = its if kind == LOGO else None
        self._show()

    def _show(self) -> None:
        kind = self.box.currentData()
        self.text.setVisible(kind == LETTERS)
        self.picture.setVisible(kind == LOGO)
        info = self.made.team.get("brand_info", {}).get(self.mark, {}).get("name", "")
        said = {AUTO: info, LOGO: self.logo["logo"] if self.logo else "none chosen yet"}
        self.said.setText(said.get(kind, ""))

    def _choose(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "Picture of the logo", "", PICTURES)
        if not file:
            return
        try:
            self.logo = edit.add_logo(self.made, Path(file))
        except FantasyError as e:
            QMessageBox.warning(self, "Fantasy kits", str(e))
        self._show()

    def put(self, fixed: dict) -> None:
        """the choice into the team's entry; a choice left half made is the generator's"""
        kind, name = self.box.currentData(), self.text.text().strip()
        fixed.pop(self.mark, None)
        if kind == NONE:
            fixed[self.mark] = None
        elif kind == LETTERS and name:
            fixed[self.mark] = edit.letters(name)
        elif kind == LOGO and self.logo:
            fixed[self.mark] = self.logo


class EditDialog(QDialog):
    """the choices of one team; entry() is what they are after OK"""

    def __init__(self, made: Made, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"Change the kits of {made.look.name}")
        self.made = made
        self.fixed = edit.entry(made)
        self.colours = dict(made.team["colours"])
        form = QFormLayout()
        self.colour_buttons = {}
        row = QHBoxLayout()
        for name in edit.COLOURS:
            button = QPushButton(name.capitalize())
            button.setToolTip(f"The club's {name} colour, that all its kits come from")
            button.clicked.connect(lambda _=False, n=name: self._colour(n))
            self.colour_buttons[name] = button
            self._paint(name)
            row.addWidget(button)
        row.addStretch(1)
        form.addRow("Colours:", row)
        self.sponsors = {m: SponsorChoice(made, m, self.fixed) for m in edit.MARKS}
        for mark, choice in self.sponsors.items():
            form.addRow(f"Sponsor, {PLACES[mark]}:", choice)
        self.motif = QComboBox()
        why = (made.team.get("motif") or {}).get("why", "")
        self.motif.addItem("Chosen by the app", AUTO)
        self.motif.addItem("None", NONE)
        for kind in edit.MOTIFS:
            self.motif.addItem(kind.replace("_", " "), kind)
        self.motif.setToolTip("What the town is known for, drawn on one of the shirts")
        self.motif_said = QLabel(why)
        if "motif" in self.fixed:
            its = self.fixed["motif"]
            self.motif.setCurrentIndex(max(self.motif.findData(its["kind"] if its else NONE), 0))
        motif = QHBoxLayout()
        motif.addWidget(self.motif)
        motif.addWidget(self.motif_said, 1)
        form.addRow("Motif of the town:", motif)
        self.designs = {}
        for slot in edit.SHIRTS:
            box = QComboBox()
            box.addItem("Chosen by the app", AUTO)
            for name in edit.DESIGNS:
                box.addItem(name.replace("_", " "), name)
            box.setToolTip("The design of this shirt")
            recipe = self.fixed.get("kits", {}).get(slot, {}).get("recipe", AUTO)
            box.setCurrentIndex(max(box.findData(recipe), 0))
            self.designs[slot] = box
            form.addRow(f"{kits.slot_name(slot)} design:", box)

        self.make_button = QPushButton("Make again")
        self.make_button.setToolTip(
            "Make this team's kits again with these choices; they are kept for the next times too"
        )
        self.auto_button = QPushButton("Back to the app's choices")
        self.auto_button.setToolTip("Forget what was chosen by hand for this team, and make its kits again")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setToolTip("Change nothing")
        self.make_button.clicked.connect(self.accept)
        self.auto_button.clicked.connect(self._automatic)
        self.cancel_button.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addWidget(self.make_button)
        buttons.addWidget(self.auto_button)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(buttons)
        self.automatic = False

    def _paint(self, name: str) -> None:
        colour = QColor(self.colours[name])
        ink = "black" if qGray(colour.rgb()) > 140 else "white"
        self.colour_buttons[name].setStyleSheet(f"background: {colour.name()}; color: {ink}; padding: 6px 14px")

    def _colour(self, name: str) -> None:
        chosen = QColorDialog.getColor(QColor(self.colours[name]), self, f"{name.capitalize()} colour")
        if chosen.isValid():
            self.colours[name] = chosen.name()
            self._paint(name)

    def _automatic(self) -> None:
        self.automatic = True
        self.accept()

    def entry(self) -> dict:
        if self.automatic:
            return {}
        fixed = dict(self.fixed)
        if self.colours != self.made.team["colours"]:
            fixed["colours"] = self.colours
        for choice in self.sponsors.values():
            choice.put(fixed)
        fixed.pop("motif", None)
        kind = self.motif.currentData()
        if kind != AUTO:
            fixed["motif"] = None if kind == NONE else edit.motif(self.made, kind)
        its = {s: dict(v) for s, v in self.fixed.get("kits", {}).items()}
        for slot, box in self.designs.items():
            its.setdefault(slot, {}).pop("recipe", None)
            if box.currentData() != AUTO:
                its[slot]["recipe"] = box.currentData()
        fixed.pop("kits", None)
        if its := {s: v for s, v in its.items() if v}:
            fixed["kits"] = its
        return fixed


SAID = {
    "no_logo": "Logo not to be used",
    "in_colour": "Logo that keeps its colours",
    "no_sponsor": "No sponsors in this country",
    "names": "Name on the shirt",
    "teams": "Team",
}


class CorrectionsDialog(QDialog):
    """the user's own corrections; name(team id) for those of a team"""

    def __init__(self, data: Path, name, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("My corrections of the fantasy kits")
        self.setMinimumSize(620, 380)
        self.data, self.name = data, name
        self.about = QLabel(
            "What you, or Claude for you, corrected: the fantasy kits made from now on follow it. The kits made "
            "already do not change.",
            wordWrap=True,
        )
        self.list = QListWidget()
        self.remove_button = QPushButton("Remove")
        self.remove_button.setToolTip("Take this correction away: the kits made from now on do not follow it")
        self.close_button = QPushButton("Close")
        self.close_button.setToolTip("Close this window")
        self.remove_button.clicked.connect(self._remove)
        self.close_button.clicked.connect(self.accept)
        self.list.currentRowChanged.connect(lambda row: self.remove_button.setEnabled(row >= 0))
        buttons = QHBoxLayout()
        buttons.addWidget(self.remove_button)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.about)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)
        self._fill()

    def _fill(self) -> None:
        self.list.clear()
        for table, key, value in edit.own(self.data):
            if table == "teams":
                said = f"{self.name(int(key))} ({', '.join(value)})"
            elif table == "no_sponsor":
                said = f"{key}: {', '.join(value)}"
            else:
                said = f"{key} → {value}" if table == "names" else key
            item = QListWidgetItem(f"{SAID.get(table, table)}: {said}")
            item.setData(256, (table, key))
            self.list.addItem(item)
        self.remove_button.setEnabled(self.list.currentRow() >= 0)

    def _remove(self) -> None:
        edit.remove(self.data, *self.list.currentItem().data(256))
        self._fill()
