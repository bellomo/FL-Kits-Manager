"""The team page: the team's crest, name and details, and its kits worn by the mannequin, as on a poster or
as their texture."""

import os
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QEvent, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QFont, QGuiApplication, QImage, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from flkm import mannequin, render
from flkm.catalog import Team
from flkm.game.kits import slot_name
from flkm.kit_sources import GAME
from flkm.photokit import models
from flkm.posters import whole

KIT_HEIGHT = 320  # height of a kit's picture on the page
TITLE_EXTRA = 6  # the team name is this many points larger than the text
COLUMNS = {"mannequin": 2, "poster": 2, "texture": 3}
PENDING_COLOUR = "#d9822b"  # kits waiting for Deploy
CREST_SIZE = 96  # the crest next to the team name
IN_GAME = " · in the game"  # after the version the game has, in a kit's Version box
ACTIVE_HELP = (
    "The team has this kit in the game. Untick it to leave the team with its others: Deploy does it, the kit stays "
    "here and can be ticked again"
)
KEPT_ON_DISK = (
    "Only a kit the app keeps and the game does not use can be deleted. One in the game: untick Active in game and "
    "Deploy first. Never the game's own kits, other packs' folders, nor the last shirt or goalkeeper's kit of a "
    "whole set"
)
CURRENT = "current kit"  # the one in the game, when it is no version
NOT_A_VERSION = "Another kit (not a version)"
CREST_VARIANTS = {  # background the version is made for, what the tooltip says
    "b": ((240, 240, 240, 255), "Dark version, for light backgrounds"),
    "w": ((32, 32, 32, 255), "White version, for dark backgrounds"),
}


def to_pixmap(img: Image.Image, alpha: bool = False) -> QPixmap:
    if alpha:
        rgba = img.convert("RGBA")
        image = QImage(rgba.tobytes(), rgba.width, rgba.height, 4 * rgba.width, QImage.Format_RGBA8888)
        return QPixmap.fromImage(image.copy())
    rgb = img.convert("RGB")
    data = rgb.tobytes()
    return QPixmap.fromImage(QImage(data, rgb.width, rgb.height, 3 * rgb.width, QImage.Format_RGB888).copy())


def _crest_square(image: Image.Image, background: tuple) -> Image.Image:
    square = image.convert("RGBA")
    square.thumbnail((CREST_SIZE, CREST_SIZE), Image.LANCZOS)
    canvas = Image.new("RGBA", (CREST_SIZE, CREST_SIZE), background)
    canvas.alpha_composite(square, ((CREST_SIZE - square.width) // 2, (CREST_SIZE - square.height) // 2))
    return canvas


def common_folder(folders: list[Path]) -> Path | None:
    """the folder that holds them all; None for none, or on different drives"""
    try:
        return Path(os.path.commonpath(folders)) if folders else None
    except ValueError:  # on different drives
        return None


def folder_row(what: str, whose: str) -> tuple[QWidget, QLabel, QPushButton]:
    """a hidden row "<what> in: <folder> [Open folder]" """
    label = QLabel()
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label.setStyleSheet("color: gray")
    label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)  # a long path does not widen the page
    button = QPushButton("Open folder")
    button.setToolTip(f"Open the folder of the {whose} in Explorer")
    row_widget = QWidget()
    row = QHBoxLayout(row_widget)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(QLabel(f"{what} in:"))
    row.addWidget(label, 1)
    row.addWidget(button)
    row_widget.setVisible(False)
    return row_widget, label, button


def show_folder(row: QWidget, label: QLabel, folder: Path | None) -> None:
    label.setText(str(folder or ""))
    label.setToolTip(str(folder or ""))
    row.setVisible(folder is not None)


def open_folder(folder: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


def kit_picture(kit, view: str) -> Image.Image:
    img = kit.picture(512 if view == "texture" else 1024)
    game = mannequin.game() if view == "poster" else None
    kit_models = whole.models_of(game, kit) if game else models.of_kit(kit)
    return render.picture(img, view, KIT_HEIGHT, kit_models, kit.slot.startswith("g"))


@contextmanager
def waiting():
    """the wait cursor: the first pictures of a view take some seconds"""
    QGuiApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        yield
    finally:
        QGuiApplication.restoreOverrideCursor()


@dataclass(frozen=True)
class VersionChoice:
    """the versions of a kit (kit_versions.py), as its card shows them"""

    names: tuple  # in order: default, mapping 1, ...
    in_game: str | None  # the version the game has (None: a kit that is not a version)
    chosen: str | None  # the version the game will have after Deploy (None: a kit that is not a version)
    tips: dict = field(default_factory=dict)  # name -> what it is (when made, its notes)
    others: tuple = ()  # of names, those not made from photos: fantasy kits, the current kit

    @property
    def deletable(self) -> list[str]:
        """the versions that can be deleted: not the default, not the one in the game or waiting for Deploy"""
        return [n for n in self.names if n not in ("default", self.in_game, self.chosen, *self.others)]

    @property
    def editable(self) -> list[str]:
        """the versions that open again in Kits from photos: the ones made from photos (not the default)"""
        return [n for n in self.names if n not in ("default", *self.others)]


@dataclass(frozen=True)
class SourceChoice:
    """where all the team's kits can come from (kit_sources.py)"""

    options: tuple[tuple[str, str], ...]  # (name, value): value = a kitserver folder as map.txt names it, or "Game"
    in_game: str  # the value of the kits the game uses now
    chosen: str  # the value waiting for Deploy, else in_game
    texts: dict = field(default_factory=dict)  # value -> how the box writes it, when not "name: value"

    @property
    def deletable(self) -> dict:
        """the fantasy kits kept that can be deleted: not those in the game or waiting for Deploy"""
        return {v: text for v, text in self.texts.items() if v not in (self.in_game, self.chosen)}


SOURCE_HELP = (
    "Where all the team's kits come from: the game's own kits, or a kitserver folder (fan, _FL26Megapack for Mod "
    "Studio, ...). Deploy copies the folder chosen into the app's folder of the team; the kits made from photos "
    "stay versions of each kit. All the fantasy kits you accepted for the team are here too, each time a new one."
)


class KitCard(QWidget):
    """one kit; `pending` = a kit waiting for Deploy, `added` = a kit the team does not have yet (from a pack),
    `removed` = a kit Deploy takes away: it can only be kept"""

    def __init__(
        self,
        kit,
        view: str,
        pending: bool = False,
        added: bool = False,
        text: str | None = None,
        parent: QWidget | None = None,
        versions: VersionChoice | None = None,
        removed: bool = False,
        aside: bool = False,
        in_deploy: bool = False,
        inactive: bool = False,
    ):
        """aside: neither in Deploy nor in the game, it can only be added; in_deploy: it waits with all the kits of its
        source; text: where the kit is (default: kit.source); versions: the kit's versions (None: it has none)"""
        super().__init__(parent)
        self.kit, self.pending = kit, pending
        self.name = QLabel(
            slot_name(kit.slot)
            + (
                " · off after Deploy"
                if removed
                else " · new"
                if pending
                else " · not in deploy"
                if aside
                else " · not active"
                if inactive
                else ""
            )
        )
        bold = QFont()
        bold.setBold(True)
        self.name.setFont(bold)
        if pending or removed:
            self.name.setStyleSheet(f"color: {PENDING_COLOUR}")
        self.picture = QLabel(alignment=Qt.AlignCenter)
        self.source = QLabel(kit.source if text is None else text)
        self.source.setStyleSheet(f"color: {PENDING_COLOUR if pending else 'gray'}")
        self.source.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.source.setWordWrap(True)
        # the buttons are the card's from the start: shown without a parent they would be windows for a moment
        self.replace_button = QPushButton("Replace…", self)
        self.replace_button.setToolTip(
            "Choose an .ftex, .png or .dds texture to use for this kit (installed by Deploy)"
        )
        self.replace_button.setVisible(not (added or removed or aside or inactive))  # a texture needs a kit to go into
        # one of these three, by where the kit shown is: in Deploy, nowhere, in the game
        self.discard_button = QPushButton("Remove from deploy", self)
        self.discard_button.setToolTip(
            "Deploy does not install this kit: it stays here, to be added again, and the game stays as it is"
        )
        self.discard_button.setVisible(pending or in_deploy)
        self.add_button = QPushButton("Add to deploy", self)
        self.add_button.setToolTip("This kit waits for Deploy, which installs it in the game")
        self.add_button.setVisible(aside)
        self.active_box = QCheckBox("Active in game", self)
        self.active_box.setToolTip(ACTIVE_HELP)
        self.active_box.setChecked(not (removed or inactive))
        self.active_box.setVisible(not (pending or aside or in_deploy))
        self.remove_button = QPushButton("Remove kit…", self)
        self.remove_button.setToolTip(
            "Delete the kit shown from the disk, for good, after asking; the game and your own files are not touched"
        )
        self.check_button = QPushButton("Check with Claude…", self)
        self.check_button.setToolTip(
            "Claude compares this kit, made from photos, with its photos and corrects it (choose the model)"
        )
        self.check_actions = model_menu(self.check_button)
        self.check_button.setVisible(False)  # only a kit made from photos
        self.lettering_button = QPushButton("Name and numbers…", self)
        self.lettering_button.setToolTip(
            "Change the font, the colour, the place and the size of the player's name and of the numbers of this kit"
        )
        self.lettering_button.setVisible(False)  # only a kit with a config.txt (not the game's own)
        self.version_box = QComboBox(self)
        self.version_box.setToolTip("The version of this kit the game will have: Deploy installs the one chosen")
        self.delete_version_button = QPushButton("Delete a version", self)
        self.delete_version_button.setToolTip(
            "Delete a version of this kit for good: its texture and its photos (not the default, nor the one in the "
            "game or waiting for Deploy)"
        )
        self.delete_actions: dict[str, QAction] = {}
        self.edit_version_button = QPushButton("Edit a version", self)
        self.edit_version_button.setToolTip(
            "Open a version of this kit again in Kits from photos, with its photos and colours: change the shorts "
            "and socks colour, or change or add photos and make the kits again (saved as a new version)"
        )
        self.edit_actions: dict[str, QAction] = {}
        self.version_row = QWidget(self)
        row = QHBoxLayout(self.version_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("Version:"))
        row.addWidget(self.version_box, 1)
        row.addWidget(self.edit_version_button)
        row.addWidget(self.delete_version_button)
        self.show_versions(None if removed else versions)
        buttons = QHBoxLayout()
        buttons.addWidget(self.replace_button)
        for button in (self.discard_button, self.add_button, self.active_box):
            buttons.addWidget(button)
        buttons.addWidget(self.lettering_button)
        buttons.addWidget(self.check_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch()
        layout = QVBoxLayout(self)
        for w in (self.name, self.picture, self.source, self.version_row):
            layout.addWidget(w)
        layout.addLayout(buttons)
        self.draw(view)

    def show_versions(self, versions: VersionChoice | None) -> None:
        self.version_row.setVisible(versions is not None)
        self.version_box.clear()
        self.delete_actions, self.edit_actions = {}, {}
        if versions is None:
            return
        if versions.chosen is None:
            self.version_box.addItem(NOT_A_VERSION, None)
        for name in versions.names:
            self.version_box.addItem(name + (IN_GAME if name == versions.in_game else ""), name)
            self.version_box.setItemData(self.version_box.count() - 1, versions.tips.get(name, ""), Qt.ToolTipRole)
        self.version_box.setCurrentIndex(self.version_box.findData(versions.chosen))
        menu = QMenu(self.delete_version_button)
        self.delete_version_button.setMenu(menu)
        self.delete_actions = {name: menu.addAction(name) for name in versions.deletable}
        self.delete_version_button.setVisible(bool(self.delete_actions))
        menu = QMenu(self.edit_version_button)
        self.edit_version_button.setMenu(menu)
        self.edit_actions = {name: menu.addAction(name) for name in versions.editable}
        self.edit_version_button.setVisible(bool(self.edit_actions))

    def draw(self, view: str) -> None:
        try:
            self.picture.setPixmap(to_pixmap(kit_picture(self.kit, view)))
        except (ValueError, OSError) as e:  # damaged texture or archive
            self.picture.setText(f"Cannot read this kit: {e}")


def model_menu(button: QPushButton) -> dict[str, QAction]:
    """the menu of a Check with Claude… button: the model to check with"""
    menu = QMenu(button)
    button.setMenu(menu)
    return {model: menu.addAction(text) for model, text in (("sonnet", "With Sonnet"), ("opus", "With Opus"))}


class TeamPage(QWidget):
    view_changed = Signal(str)
    replace_requested = Signal(str)  # slot
    discard_requested = Signal(str)  # slot
    add_requested = Signal(str)  # slot: a kit set aside, in Deploy again
    remove_requested = Signal(str)  # slot: the kit shown deleted from the disk
    active_changed = Signal(str, bool)  # slot, whether the game is to have the kit
    lettering_requested = Signal(str)  # slot: Name and numbers…
    crest_replace_requested = Signal()
    crest_discard_requested = Signal()
    photos_requested = Signal()  # Kits from photos…
    fantasy_requested = Signal()  # Fantasy kits…
    check_requested = Signal(str, str)  # slot, model: Check with Claude… of a kit made from photos
    team_check_requested = Signal(str)  # model: Check kits with Claude… (all the team's kits made from photos)
    version_chosen = Signal(str, str)  # slot, version: the version of a kit the game is to have
    version_delete_requested = Signal(str, str)  # slot, version
    version_edit_requested = Signal(str, str)  # slot, version: opened again in Kits from photos
    kept_delete_requested = Signal(str)  # fantasy kits kept, by name
    source_chosen = Signal(str)  # a kitserver folder or "Game": where all the team's kits are to come from

    def __init__(self, view: str = "mannequin", parent: QWidget | None = None):
        super().__init__(parent)
        self.view = view
        self.cards: list[KitCard] = []
        self.team_id: int | None = None  # the team shown
        self.title = QLabel()
        self._title_font()
        self.details = QLabel()
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.poster_button = QPushButton("Poster", checkable=True)
        self.poster_button.setToolTip(
            "Show each kit as on a poster: the shirt, with the shorts and the socks beside it"
        )
        self.mannequin_button = QPushButton("Mannequin", checkable=True)
        self.texture_button = QPushButton("Texture", checkable=True)
        self.mannequin_button.setToolTip("Show each kit worn by the game's own model: front, side and back")
        self.texture_button.setToolTip("Show each kit's texture as it is (the square picture the game uses)")
        group = QButtonGroup(self)
        buttons = {"mannequin": self.mannequin_button, "poster": self.poster_button, "texture": self.texture_button}
        for name, b in buttons.items():
            group.addButton(b)
            b.clicked.connect(lambda _=False, v=name: self.set_view(v))
        buttons[view].setChecked(True)
        self.folder: Path | None = None
        self.folder_row, self.folder_label, self.open_folder_button = folder_row("Kits", "team's kits")
        self.open_folder_button.clicked.connect(lambda: open_folder(self.folder))
        self.crest_folder: Path | None = None
        self.crest_folder_row, self.crest_folder_label, self.open_crest_folder_button = folder_row(
            "Crest", "team's crest"
        )
        self.open_crest_folder_button.clicked.connect(lambda: open_folder(self.crest_folder))
        self.source_box = QComboBox()
        self.source_box.setToolTip(SOURCE_HELP)
        self.source_box.activated.connect(lambda i: self.source_chosen.emit(self.source_box.itemData(i)))
        self.source_row = QWidget()
        source_layout = QHBoxLayout(self.source_row)
        source_layout.setContentsMargins(0, 0, 0, 0)
        source_layout.addWidget(QLabel("Kits from:"))
        source_layout.addWidget(self.source_box, 1)
        self.delete_kept_button = QPushButton("Delete fantasy kits")
        self.delete_kept_button.setToolTip(
            "Deletes for good one of the fantasy kits kept for this team, after asking; not those in the game or "
            "waiting for Deploy"
        )
        self.delete_kept_button.setVisible(False)
        self.delete_kept_actions: dict[str, QAction] = {}
        source_layout.addWidget(self.delete_kept_button)
        self.source_row.setVisible(False)
        self.empty = QLabel("No kits found for this team.")
        self.grid = QGridLayout()
        grid_widget = QWidget()
        grid_widget.setLayout(self.grid)
        self.scroll = QScrollArea(widgetResizable=True)
        self._want: dict = {}  # scroll bar -> where it goes back to once the cards are laid out
        for bar in (self.scroll.verticalScrollBar(), self.scroll.horizontalScrollBar()):
            bar.rangeChanged.connect(lambda _low, _high, b=bar: self._scroll_back(b))
        self.scroll.setWidget(grid_widget)

        self.crest = QLabel(self, alignment=Qt.AlignCenter)
        self.crest.setFixedSize(CREST_SIZE, CREST_SIZE)
        self.crest_variants = {v: QLabel(self) for v in CREST_VARIANTS}
        for v, label in self.crest_variants.items():
            label.setFixedSize(CREST_SIZE, CREST_SIZE)
            label.setToolTip(CREST_VARIANTS[v][1])
        self.crest_source = QLabel()
        self.crest_source.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.replace_crest_button = QPushButton("Replace crest…")
        self.replace_crest_button.setToolTip(
            "Choose a picture (PNG, DDS, JPEG) for the team's crest (installed by Deploy)"
        )
        self.keep_crest_button = QPushButton("Keep the current crest")
        self.keep_crest_button.setToolTip("Drop the new crest waiting for Deploy: the game keeps its crest")
        self.keep_crest_button.setVisible(False)
        self.replace_crest_button.clicked.connect(self.crest_replace_requested)
        self.keep_crest_button.clicked.connect(self.crest_discard_requested)
        crest_row = QHBoxLayout()
        crest_row.addWidget(self.crest_source)
        crest_row.addStretch()
        crest_row.addWidget(self.replace_crest_button)
        crest_row.addWidget(self.keep_crest_button)
        self.show_crest(None, "")

        header = QHBoxLayout()
        names = QVBoxLayout()
        names.addWidget(self.title)
        names.addWidget(self.details)
        header.addWidget(self.crest)
        for label in self.crest_variants.values():
            header.addWidget(label)
        self.photos_button = QPushButton("Kits from photos…")
        self.photos_button.setToolTip("Make the team's kits from photos of the real ones (installed by Deploy)")
        self.photos_button.clicked.connect(self.photos_requested)
        self.fantasy_button = QPushButton("Fantasy kits…")
        self.fantasy_button.setToolTip(
            "Invent believable kits for this team, in its own colours: first a page that says which would be made"
        )
        self.fantasy_button.clicked.connect(self.fantasy_requested)
        self.team_check_button = QPushButton("Check kits with Claude…")
        self.team_check_button.setToolTip(
            "Claude compares each kit of the team made from photos with its photos and corrects it (choose the model; "
            "the kits wait for Deploy)"
        )
        self.team_check_actions = model_menu(self.team_check_button)
        for model, action in self.team_check_actions.items():
            action.triggered.connect(lambda _=False, m=model: self.team_check_requested.emit(m))
        self.team_check_button.setVisible(False)  # only a team with kits made from photos
        top = QHBoxLayout()
        top.addLayout(names, 1)
        for button in (
            self.photos_button,
            self.fantasy_button,
            self.team_check_button,
            self.mannequin_button,
            self.poster_button,
            self.texture_button,
        ):
            top.addWidget(button)
        rows = QVBoxLayout()  # the crest row below takes the whole width: its buttons end at the right edge
        rows.addLayout(top)
        rows.addLayout(crest_row)
        header.addLayout(rows, 1)
        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(self.crest_folder_row)
        layout.addWidget(self.folder_row)
        layout.addWidget(self.source_row)
        layout.addWidget(self.empty)
        layout.addWidget(self.scroll, 1)

    def _title_font(self) -> None:
        big = QFont(self.font())
        big.setPointSize(self.font().pointSize() + TITLE_EXTRA)
        big.setBold(True)
        self.title.setFont(big)

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 (Qt name)
        if event.type() == QEvent.FontChange:  # the user changed the text size
            self._title_font()
        super().changeEvent(event)

    def show_team(
        self,
        team: Team,
        kits: list,
        pending: dict | None = None,
        checkable=frozenset(),
        versions: dict | None = None,
        lettered=frozenset(),
        removable=frozenset(),
        removed=frozenset(),
        aside: dict | None = None,
        in_deploy: bool = False,
        inactive: dict | None = None,
        deletable=frozenset(),
    ) -> None:
        """kits: the team's kits; pending: slot -> kit waiting for Deploy, shown instead of the current one;
        checkable: the slots of the kits made from photos (they have Check with Claude…); versions: slot -> the kit's
        versions (VersionChoice); lettered: the slots whose name and numbers can be changed;
        removable: the slots of the kits that can be taken away; removed: those Deploy takes away;
        aside: slot -> kit taken out of Deploy, shown instead of the current one; in_deploy: kits are those of a source
        that waits for Deploy, not the game's; inactive: slot -> kit turned off, which the game has not got; deletable:
        the slots whose kit shown can be deleted from the disk"""
        pending, versions = pending or {}, versions or {}
        aside = {s: k for s, k in (aside or {}).items() if s not in pending and s not in removed}
        bars = (self.scroll.verticalScrollBar(), self.scroll.horizontalScrollBar())
        keep = [b.value() if team.id == self.team_id else 0 for b in bars]  # the same team: where it was
        self.setFocus()  # not a card's box: deleted, its focus would go to a widget further down
        self.team_id = team.id
        self.title.setText(team.name)
        self.details.setText(
            " · ".join(str(v) for v in (f"id {team.id}", team.abbr, team.league, team.country, team.federation) if v)
        )
        for card in self.cards:
            card.setParent(None)
            card.deleteLater()
        have = {k.slot for k in kits}
        self.folder = common_folder([k.folder for k in kits])
        show_folder(self.folder_row, self.folder_label, self.folder)

        def card(k) -> KitCard:
            if k.slot in removed:
                return KitCard(pending.get(k.slot, k), self.view, text="Deploy takes it away", removed=True)
            if k.slot in pending:
                return KitCard(pending[k.slot], self.view, pending=True, versions=versions.get(k.slot))
            if k.slot in aside:
                return KitCard(aside[k.slot], self.view, versions=versions.get(k.slot), aside=True)
            path = k.folder / k.file_name
            text = str(path.relative_to(self.folder) if self.folder else path)
            c = KitCard(k, self.view, text=text, versions=versions.get(k.slot), in_deploy=in_deploy)
            c.source.setToolTip(str(path))
            return c

        self.cards = [card(k) for k in kits]
        self.cards += [
            card(pending[s])
            if s in removed
            else KitCard(pending[s], self.view, pending=True, added=True, versions=versions.get(s))
            for s in pending
            if s not in have
        ]
        self.cards += [card(k) for s, k in aside.items() if s not in have]
        self.cards += [KitCard(k, self.view, inactive=True) for k in (inactive or {}).values()]
        self.cards.sort(key=lambda c: (c.kit.slot[0] == "g", int(c.kit.slot[1:])))  # players first, then goalkeepers
        for card in self.cards:
            slot = card.kit.slot
            card.replace_button.clicked.connect(lambda _=False, s=slot: self.replace_requested.emit(s))
            card.discard_button.clicked.connect(lambda _=False, s=slot: self.discard_requested.emit(s))
            card.lettering_button.clicked.connect(lambda _=False, s=slot: self.lettering_requested.emit(s))
            card.lettering_button.setVisible(slot in lettered and slot not in removed and slot not in aside)
            card.check_button.setVisible(slot in checkable and slot not in removed and slot not in aside)
            card.add_button.clicked.connect(lambda _=False, s=slot: self.add_requested.emit(s))
            card.remove_button.clicked.connect(lambda _=False, s=slot: self.remove_requested.emit(s))
            card.remove_button.setEnabled(slot in deletable)
            if slot not in deletable:
                card.remove_button.setToolTip(KEPT_ON_DISK)
            card.active_box.clicked.connect(lambda on, s=slot: self.active_changed.emit(s, on))
            if slot not in removable and slot not in removed and slot not in (inactive or {}):
                card.active_box.setEnabled(False)
                card.active_box.setToolTip(
                    "This kit cannot be turned off: it is the game's own, or the team's last shirt or goalkeeper's kit"
                )
            box = card.version_box
            box.activated.connect(lambda i, s=slot, b=box: self._version_chosen(s, b.itemData(i)))
            for name, action in card.delete_actions.items():
                action.triggered.connect(lambda _=False, s=slot, n=name: self.version_delete_requested.emit(s, n))
            for name, action in card.edit_actions.items():
                action.triggered.connect(lambda _=False, s=slot, n=name: self.version_edit_requested.emit(s, n))
            for model, action in card.check_actions.items():
                action.triggered.connect(lambda _=False, s=slot, m=model: self.check_requested.emit(s, m))
        self.team_check_button.setVisible(bool(checkable))
        self._place()
        self.empty.setVisible(not self.cards)
        self._want = dict(zip(bars, keep))
        for bar in bars:
            self._scroll_back(bar)

    def _scroll_back(self, bar) -> None:
        """the scroll bar back where it was, once its range lets it (the new cards are laid out)"""
        if bar in self._want and bar.maximum() >= self._want[bar]:
            bar.setValue(self._want.pop(bar))

    def show_sources(self, choice: SourceChoice | None) -> None:
        """the Kits from box: shown when the team's kits can come from more than one source"""
        self.source_box.clear()
        for name, value in choice.options if choice else ():
            text = "Game: the game's own kits" if value == GAME else f"{name}: {value}" if name != value else name
            text = choice.texts.get(value, text)
            self.source_box.addItem(text + (" (in the game)" if value == choice.in_game else ""), value)
        if choice:
            self.source_box.setCurrentIndex(self.source_box.findData(choice.chosen))
        self.source_row.setVisible(bool(choice) and len(choice.options) > 1)
        menu = QMenu(self.delete_kept_button)
        self.delete_kept_button.setMenu(menu)
        self.delete_kept_actions = {v: menu.addAction(text) for v, text in (choice.deletable if choice else {}).items()}
        for name, action in self.delete_kept_actions.items():
            action.triggered.connect(lambda _=False, n=name: self.kept_delete_requested.emit(n))
        self.delete_kept_button.setVisible(bool(self.delete_kept_actions))

    def _version_chosen(self, slot: str, name: str | None) -> None:
        if name is not None:  # not "another kit": nothing to choose
            self.version_chosen.emit(slot, name)

    def show_crest(
        self,
        image: Image.Image | None,
        text: str,
        pending: bool = False,
        folder: Path | None = None,
        variants: dict[str, Image.Image] | None = None,
    ) -> None:
        """the team's crest (None: the game has no plain one), its file name or a note, and the folder it is in (shown
        above the kits folder); pending = a crest waiting for Deploy; variants: its dark ("b") and white ("w") version,
        shown on the background they are for"""
        variants = variants or {}
        for v, label in self.crest_variants.items():
            if v in variants:
                label.setPixmap(to_pixmap(_crest_square(variants[v], CREST_VARIANTS[v][0]), alpha=True))
            label.setVisible(v in variants)
        self.crest.setVisible(image is not None or not variants)
        self.crest_folder = folder
        show_folder(self.crest_folder_row, self.crest_folder_label, folder)
        if image is None:
            self.crest.setPixmap(QPixmap())
            self.crest.setText("No crest")
        else:
            self.crest.setPixmap(to_pixmap(_crest_square(image, (0, 0, 0, 0)), alpha=True))
        self.crest_source.setText(text)
        self.crest_source.setStyleSheet(f"color: {PENDING_COLOUR if pending else 'gray'}")
        self.keep_crest_button.setVisible(pending)

    def _place(self) -> None:
        columns = COLUMNS[self.view]
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // columns, i % columns, Qt.AlignTop | Qt.AlignLeft)

    def set_view(self, view: str) -> None:
        self.view = view
        with waiting():
            for card in self.cards:
                self.grid.removeWidget(card)
                card.draw(view)
        self._place()
        self.view_changed.emit(view)
