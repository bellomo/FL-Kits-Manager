"""The posters of a folder, one at a time: back, forward, and play, that shows the next one every few seconds."""

import threading
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from flkm.posters import art, summary
from flkm.posters.sources import NATIONS
from flkm.settings import POSTER_FORMATS

SIZES = ((art.W, art.H), (summary.W, summary.H))  # of the posters: other pictures of the folder are not shown
PAUSE = 3000  # ms each one is shown while they play


def _size(file: Path) -> tuple:
    try:
        with Image.open(file) as im:  # only its first bytes are read
            return im.size
    except (OSError, ValueError, Image.DecompressionBombError):
        return ()


def posters_in(folder: Path | None) -> list[Path]:
    """by name; the national teams, in a folder of their own, last"""
    if folder is None:
        return []
    return [
        f
        for d in (folder, folder / NATIONS)
        for f in sorted(d.glob("*.*"), key=lambda f: f.name.lower())
        if f.suffix.lower()[1:] in POSTER_FORMATS and _size(f) in SIZES
    ]


class _Signals(QObject):
    read = Signal(object, QImage)  # a poster and its picture


class PosterView(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.files: list[Path] = []
        self.file: Path | None = None  # the one shown
        self.whole = QPixmap()
        self.ahead: tuple[Path, QImage] | None = None  # while they play: the next one, read already
        self.late = False  # its turn came before it was read
        self.signals = _Signals()
        self.signals.read.connect(self._read)
        self.picture = QLabel(alignment=Qt.AlignCenter)
        self.picture.setMinimumSize(480, 270)
        self.picture.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)  # as large as there is room
        self.name = QLabel(alignment=Qt.AlignCenter, wordWrap=True)
        self.back_button = QPushButton("◀ Back")
        self.back_button.setToolTip("The poster before; from the first, the last")
        self.play_button = QPushButton("Play")
        self.play_button.setToolTip(f"Show the posters of the folder one after the other, {PAUSE // 1000} seconds each")
        self.pause_button = QPushButton("Pause")
        self.pause_button.setToolTip("Stop at this poster")
        self.next_button = QPushButton("Forward ▶")
        self.next_button.setToolTip("The next poster; from the last, the first")
        self.bar = QHBoxLayout()  # one line under the poster: the page puts its own buttons at the end
        for b in (self.back_button, self.play_button, self.pause_button, self.next_button):
            self.bar.addWidget(b)
        self.bar.addWidget(self.name, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.picture, 1)
        layout.addLayout(self.bar)
        self.playing = False
        # from when a poster is seen: the time to read the next one, in a thread meanwhile, is taken from neither
        self.timer = QTimer(self, interval=PAUSE, singleShot=True, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self._turn)
        self.back_button.clicked.connect(lambda: self.step(-1))
        self.next_button.clicked.connect(lambda: self.step(1))
        self.play_button.clicked.connect(self.play)
        self.pause_button.clicked.connect(self.pause)
        self._show()

    def show_folder(self, folder: Path | None, file: Path | None = None) -> None:
        """the posters there; the one shown is file, else the same as before, else the first"""
        self.files = posters_in(folder)
        wanted = file or self.file
        self.file = wanted if wanted in self.files else next(iter(self.files), None)
        if len(self.files) < 2:
            self._stop()
        self._show()

    def step(self, by: int) -> None:
        self.file, self.late = self._beside(by), False
        self._show()
        if self.playing:
            self.timer.start()  # the whole time for this one too, when the user went on by hand

    def _beside(self, by: int) -> Path:
        return self.files[(self.files.index(self.file) + by) % len(self.files)]

    def play(self) -> None:
        self.playing = True
        self._show()
        self.timer.start()

    def pause(self) -> None:
        self._stop()
        self._show()

    def _stop(self) -> None:
        self.playing = self.late = False
        self.ahead = None
        self.timer.stop()

    def _read_ahead(self) -> None:
        """the next poster, in a thread"""
        self.ahead = None
        file, signals = self._beside(1), self.signals
        threading.Thread(target=lambda: signals.read.emit(file, QImage(str(file))), daemon=True).start()

    def _read(self, file: Path, picture: QImage) -> None:
        if self.playing and file == self._beside(1):
            self.ahead = (file, picture)
            if self.late:
                self.step(1)

    def _turn(self) -> None:
        """the time of a poster is over: the next one, as soon as it is read"""
        self.late = self.ahead is None
        if self.ahead:
            self.step(1)

    def _show(self) -> None:
        more = len(self.files) > 1
        self.back_button.setEnabled(more)
        self.next_button.setEnabled(more)
        self.play_button.setEnabled(more and not self.playing)
        self.pause_button.setEnabled(self.playing)
        if self.ahead and self.ahead[0] == self.file:
            self.whole = QPixmap.fromImage(self.ahead[1])
        else:
            self.whole = QPixmap(str(self.file)) if self.file else QPixmap()
        if self.file is None:
            self.name.setText("No posters in this folder yet")
        else:
            wrong = " (cannot be read)" if self.whole.isNull() else ""
            self.name.setText(f"{self.files.index(self.file) + 1} of {len(self.files)}: {self.file.name}{wrong}")
        self._fit()
        if self.playing:
            self._read_ahead()

    def _fit(self) -> None:
        if self.whole.isNull():
            self.picture.clear()
            return
        k = self.devicePixelRatioF()
        shown = self.whole.scaled(self.picture.size() * k, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        shown.setDevicePixelRatio(k)
        self.picture.setPixmap(shown)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self.layout().activate()  # the picture has its new size
        self._fit()

    def hideEvent(self, event) -> None:  # noqa: N802
        self.pause()  # nobody is looking
        super().hideEvent(event)
