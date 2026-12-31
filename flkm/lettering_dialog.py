"""The window of a kit's name and numbers (photokit/lettering.py): font, colour, place and size of each writing, seen
on the kit as they change."""

from pathlib import Path

from PIL import Image
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, qGray
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from flkm import mannequin
from flkm.fantasy import fontstore
from flkm.game import ftex
from flkm.photokit import PhotoKitError, models
from flkm.photokit.lettering import WRITINGS, Lettering, Setting
from flkm.team_page import to_pixmap

VIEW = 640  # width of the preview, at least
SHARP = 1000  # of the mannequin it is taken from: a name is small
OWN = ""  # the font the kit has
SAMPLE = {"name": (0, 0, 1, 0.5), "num": (0, 0, 1, 1)}  # the part of a font its picture in the list shows


def app_fonts() -> list[tuple[str, str]]:
    """(name, key) of the app's fonts, by name: the team or the maker they come from"""
    info = fontstore.load(fontstore.APP)
    named = [(f"{v['from']}{' · ' + v['maker'].capitalize() if v['maker'] else ''}", k) for k, v in info.items()]
    return sorted(named, key=lambda n: n[0].casefold())


def _shape(key: str, writing: str) -> Image.Image:
    with Image.open(fontstore.APP / f"{key}_{'name' if writing == 'name' else 'num'}.png") as im:
        return im.convert("L")


def _icon(key: str, writing: str) -> QIcon:
    shape = _shape(key, writing)
    a, b, c, d = SAMPLE["name" if writing == "name" else "num"]
    shape = shape.crop((int(a * shape.width), int(b * shape.height), int(c * shape.width), int(d * shape.height)))
    small = shape.resize((160, 20), Image.Resampling.LANCZOS)
    return QIcon(to_pixmap(Image.composite(Image.new("L", small.size, 255), Image.new("L", small.size, 40), small)))


class Preview(QLabel):
    """a picture as large as the room it has"""

    def __init__(self):
        super().__init__(alignment=Qt.AlignCenter)
        self.setMinimumSize(VIEW, VIEW * 3 // 4)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.whole = None

    def put(self, picture: Image.Image) -> None:
        self.whole = to_pixmap(picture)
        self._fit()

    def _fit(self) -> None:
        k = self.devicePixelRatio()
        fitted = self.whole.scaled(self.size() * k, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        fitted.setDevicePixelRatio(k)
        self.setPixmap(fitted)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self._fit()


class SettingRow(QWidget):
    """one value of config.txt: a slider and its number, or a list of names"""

    def __init__(self, setting: Setting, value: int, changed):
        super().__init__()
        self.setting = setting
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        if setting.choices:
            self.box = QComboBox()
            self.box.addItems(setting.choices)
            self.box.setToolTip(setting.tip)
            self.box.currentIndexChanged.connect(lambda v: changed(setting.key, v))
            row.addWidget(self.box, 1)
        else:
            self.slider, self.number = QSlider(Qt.Horizontal), QSpinBox()
            for w in (self.slider, self.number):
                w.setRange(min(setting.low, value), max(setting.high, value))  # a kit can have more than it should
                w.setToolTip(setting.tip)
            self.slider.valueChanged.connect(self.number.setValue)
            self.number.valueChanged.connect(self.slider.setValue)
            self.number.valueChanged.connect(lambda v: changed(setting.key, v))
            row.addWidget(self.slider, 1)
            row.addWidget(self.number)
        self.show_value(value)

    def show_value(self, value: int) -> None:
        if self.setting.choices:
            self.box.setCurrentIndex(value)
        else:
            self.number.setValue(value)


class WritingBox(QGroupBox):
    """one writing: shown or not, its font, its colour and its values"""

    def __init__(self, key: str, lettering: Lettering, changed, icons: dict):
        super().__init__(WRITINGS[key].title)
        self.key, self.lettering, self.changed = key, lettering, changed
        self.setCheckable(True)
        self.setToolTip("Off: the kit does not have this writing")
        self.font_box = QComboBox()
        self.font_box.setIconSize(QSize(160, 20))
        self.font_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.font_box.setMinimumContentsLength(12)
        self.font_box.setToolTip("The font: the one the kit has, or one of the app's (the kits they come from)")
        self.font_box.addItem("The font of the kit", OWN)
        for name, font in app_fonts():
            self.font_box.addItem(icons.setdefault((font, key == "name"), _icon(font, key)), name, font)
        self.file_button = QPushButton("From a kit…")
        self.file_button.setToolTip("Use the font of another kit: choose its .ftex file, in the kit's folder")
        self.colour_button = QPushButton("Colour…")
        self.colour_button.setToolTip("The colour of this writing")
        fonts = QHBoxLayout()
        fonts.addWidget(self.font_box, 1)
        fonts.addWidget(self.file_button)
        fonts.addWidget(self.colour_button)
        form = QFormLayout(self)
        form.addRow("Font:", fonts)
        self.rows = {s.key: SettingRow(s, lettering.values[s.key], self._put) for s in WRITINGS[key].settings}
        for s in WRITINGS[key].settings:
            form.addRow(f"{s.title}:", self.rows[s.key])
        self.show_now()
        self.toggled.connect(self._show)
        self.font_box.activated.connect(lambda: self._font(self.font_box.currentData()))
        self.file_button.clicked.connect(self._file)
        self.colour_button.clicked.connect(self._colour)

    def show_now(self) -> None:
        """as the writing is in lettering"""
        self.blockSignals(True)
        self.setChecked(self.lettering.shown[self.key])
        self.blockSignals(False)
        for key, row in self.rows.items():
            row.show_value(self.lettering.values[key])
        self._paint()

    def _paint(self) -> None:
        colour = self.lettering.colour(self.key)
        if colour is None:
            self.colour_button.setStyleSheet("")
            return
        c = QColor(*colour)
        ink = "black" if qGray(c.rgb()) > 128 else "white"
        self.colour_button.setStyleSheet(f"background-color: {c.name()}; color: {ink}")

    def _put(self, key: str, value: int) -> None:
        self.lettering.put(key, value)
        self.changed()

    def _show(self, on: bool) -> None:
        if on and self.lettering.fonts[self.key] is None:  # the kit has no such font: the first of the list
            self.font_box.setCurrentIndex(1)
            self._font(self.font_box.currentData())
        self.lettering.shown[self.key] = on
        self.changed()

    def _font(self, font: str) -> None:
        if font == OWN:
            own = self.lettering.own_font(self.key)
            if own is None:
                self.setChecked(False)  # it has none
            self.lettering.fonts[self.key] = own
        else:
            self.lettering.use_shape(self.key, _shape(font, self.key))
        self._paint()
        self.changed()

    def _file(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "Font of another kit", "", "Kit fonts (*.ftex)")
        if not file:
            return
        try:
            self.lettering.use_file(self.key, Path(file))
        except PhotoKitError as e:
            QMessageBox.warning(self, "Name and numbers", str(e))
            return
        self.font_box.setCurrentIndex(-1)
        self._paint()
        self.changed()

    def _colour(self) -> None:
        now = self.lettering.colour(self.key)
        if now is None:  # no font to colour
            return
        chosen = QColorDialog.getColor(QColor(*now), self, WRITINGS[self.key].title)
        if chosen.isValid():
            self.lettering.recolour(self.key, (chosen.red(), chosen.green(), chosen.blue()))
            self._paint()
            self.changed()


def _mannequin(kit_models: models.KitModels, long_sleeves: bool):
    """the mannequin of the kit's models, sharper than the one of the pages; None without the game's models"""
    game = mannequin.game()
    meshes = mannequin.load(game, kit_models, long_sleeves) if game else None
    return mannequin.Mannequin(meshes, SHARP) if meshes else None


class LetteringDialog(QDialog):
    """accepted: lettering.result() are the kit's files"""

    def __init__(self, title: str, lettering: Lettering, keeper: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"Name and numbers · {title}")
        self.lettering = lettering
        self.texture = ftex.to_image(ftex.parse(lettering.files[lettering.texture]), opaque=True)
        self.mannequin = _mannequin(models.from_config(lettering.text), keeper)
        self.preview = Preview()
        self.name = QLineEdit("ROSSI", maxLength=20)
        self.name.setToolTip("The name to try in the preview (the game writes each player's own)")
        self.number = QSpinBox(minimum=1, maximum=99, value=10)
        self.number.setToolTip("The number to try in the preview")
        self.larger = QCheckBox("Larger")
        self.larger.setToolTip("Show the shirt and the shorts larger, without the socks")
        self.larger.setChecked(True)
        tries = QHBoxLayout()
        for w in (QLabel("Try with:"), self.name, self.number, self.larger):
            tries.addWidget(w)
        note = QLabel("The preview is close to the game, not exact: look at the kit once in the game.")
        note.setStyleSheet("color: gray")
        note.setWordWrap(True)
        left = QVBoxLayout()
        left.addWidget(self.preview, 1)
        left.addLayout(tries)
        left.addWidget(note)

        # drawn once when many values change together
        self.later = QTimer(self, singleShot=True, interval=0)
        self.later.timeout.connect(self.draw)
        icons: dict = {}
        self.boxes = {key: WritingBox(key, lettering, self.later.start, icons) for key in WRITINGS}
        inside = QWidget()
        column = QVBoxLayout(inside)
        for box in self.boxes.values():
            column.addWidget(box)
        column.addStretch(1)
        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(inside)
        scroll.setMinimumWidth(inside.sizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 4)

        self.add_button = QPushButton("Add to changes")
        self.add_button.setToolTip("Keep these writings for this kit: they wait for Deploy")
        self.reset_button = QPushButton("Back to how they were")
        self.reset_button.setToolTip("The writings as they were when this window opened")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setToolTip("Change nothing")
        self.add_button.clicked.connect(self.accept)
        self.reset_button.clicked.connect(self._reset)
        self.cancel_button.clicked.connect(self.reject)
        self.name.textChanged.connect(lambda: self.later.start())
        self.number.valueChanged.connect(lambda: self.later.start())
        self.larger.toggled.connect(lambda: self.later.start())
        buttons = QHBoxLayout()
        buttons.addWidget(self.reset_button)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.add_button)
        right = QVBoxLayout()
        right.addWidget(scroll, 1)
        right.addLayout(buttons)
        layout = QHBoxLayout(self)
        layout.addLayout(left, 1)
        layout.addLayout(right)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)  # Return in the name's box presses none
        self.resize(1250, 800)
        self.draw()

    def _reset(self) -> None:
        self.lettering.reset()
        for box in self.boxes.values():
            box.font_box.setCurrentIndex(0)
            box.show_now()
        self.later.start()

    def picture(self) -> Image.Image:
        """the kit with its writings: its back and its front, or its texture without the game's models"""
        drawn = self.lettering.drawn(self.texture, self.name.text(), self.number.value())
        if self.mannequin is None:
            return drawn
        views = [self.mannequin.view(i, drawn) for i in (2, 0)]
        out = Image.new("RGB", (sum(v.width for v in views), SHARP), mannequin.BACKGROUND)
        x = 0
        for v in views:
            out.paste(v, (x, 0), v)
            x += v.width
        if self.larger.isChecked():
            out = out.crop((0, 0, out.width, round(SHARP * 0.65)))
        return out

    def draw(self) -> None:
        self.preview.put(self.picture())
        self.add_button.setEnabled(self.lettering.changed)
