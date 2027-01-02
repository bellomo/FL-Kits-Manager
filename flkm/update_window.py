"""Updating the app from its window: at the start, and from Help > Check for updates, it asks before it takes a newer
version (update.py), shows how much has come, then closes the app, which opens again by itself as the new one."""

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QProgressDialog, QPushButton

import flkm
from flkm import update

NAME = "FL Kits Manager"
MB = 1_000_000
BY_HAND = f'<p>It can always be downloaded by hand: <a href="{update.PAGE}">{update.PAGE}</a></p>'


class Updates(QObject):
    came = Signal(int)  # bytes, from the thread that fetches

    def __init__(self, window: QMainWindow, run: Callable):
        """run: work, on_done, on_error, as photo_kit_dialog.run_in_thread"""
        super().__init__(window)
        self.window, self.run = window, run
        self.busy = False  # one check or download at a time
        self.asked = False  # by the user: also "nothing new" and the errors are said
        self.stop = threading.Event()
        self.bar: QProgressDialog | None = None
        self.came.connect(self._came)

    def check(self, asked: bool) -> None:
        self.asked = self.asked or asked  # the user may ask while the check of the start goes on
        if not self.busy:
            self.busy = True
            self.run(update.newer, self._found, self._not_known)

    def _end(self) -> None:
        self.busy = self.asked = False

    def _not_known(self, why: str) -> None:
        if self.asked:
            QMessageBox.warning(self.window, NAME, f"<p>{why}</p>{BY_HAND}")
        self._end()

    def _found(self, release: update.Release | None) -> None:
        if release and update.app_folder():
            if self.wanted(release):
                self._fetch(release)
            else:
                self._end()
            return
        if self.asked and release:
            text = (
                f"<p>Version {release.version} is out. This one runs from its source: git pull takes the new one.</p>"
            )
            QMessageBox.information(self.window, NAME, text + BY_HAND)
        elif self.asked:
            QMessageBox.information(self.window, NAME, f"Version {flkm.__version__} is the latest.")
        self._end()

    def wanted(self, release: update.Release) -> bool:
        box = QMessageBox(
            QMessageBox.Question, NAME, f"Version {release.version} is out. Update now?", parent=self.window
        )
        box.setInformativeText(
            f"You have {flkm.__version__}. It downloads {release.size / MB:.0f} MB, then the app closes and opens "
            "again by itself. Your settings, the kits in the game and the changes waiting for Deploy stay."
        )
        box.setDetailedText(release.notes)
        yes = box.addButton("Update", QMessageBox.AcceptRole)
        yes.setToolTip("Downloads the new version and puts it in place of this one")
        no = box.addButton("Not now", QMessageBox.RejectRole)
        no.setToolTip("Nothing changes; Help > Check for updates asks again")
        for button in box.buttons():
            if button not in (yes, no):
                button.setToolTip("What is new in it")
        box.setDefaultButton(yes)
        box.exec()
        return box.clickedButton() is yes

    def _fetch(self, release: update.Release) -> None:
        app = update.app_folder()
        self.stop.clear()
        self.bar = QProgressDialog(
            f"Downloading version {release.version}…", "Cancel", 0, release.size // MB, self.window
        )
        self.bar.setWindowTitle(NAME)
        self.bar.setWindowModality(Qt.NonModal)  # the work in the window goes on
        self.bar.setAutoClose(False)
        self.bar.setAutoReset(False)
        self.bar.setMinimumDuration(0)
        self.bar.findChild(QPushButton).setToolTip("Stops the download: the app stays as it is")
        self.bar.canceled.connect(self.stop.set)
        self.bar.show()
        self.run(lambda: update.fetch(release, app, self.came.emit, self.stop), self._ready, self._failed)

    def _came(self, size: int) -> None:
        if self.bar and not self.stop.is_set():
            self.bar.setValue(size // MB)
            if size // MB >= self.bar.maximum():
                self.bar.setLabelText("Checking and unpacking it…")

    def _close_bar(self) -> None:
        self.bar.canceled.disconnect()
        self.bar.close()
        self.bar = None

    def _failed(self, why: str) -> None:
        self._close_bar()
        if not self.stop.is_set():
            QMessageBox.warning(self.window, NAME, f"<p>{why}</p>{BY_HAND}")
        self._end()

    def _ready(self, _) -> None:
        self._close_bar()
        app = update.app_folder()
        if self.stop.is_set() or not self.window.close():  # work that goes on, and the user lets it
            update.clean(app)
            self._end()
            return
        try:
            update.hand_over(app)
        except OSError as e:
            QMessageBox.warning(None, NAME, f"<p>The new version could not be started ({e}).</p>{BY_HAND}")
        QApplication.quit()

    def after(self, done: bool) -> None:
        """the app opened by an update: what it left goes, and the user hears how it went"""
        app = update.app_folder()
        if app:
            self.run(lambda: update.clean(app, tries=60), lambda _: None, lambda _: None)
        if done:
            self.window.statusBar().showMessage(f"Updated to version {flkm.__version__}", 15000)
        else:
            why = "The new version could not take the place of this one: nothing was changed. Is the app open twice?"
            QMessageBox.warning(self.window, NAME, f"<p>{why}</p>{BY_HAND}")
