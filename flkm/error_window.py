"""Errors nobody expected, shown to the user: the exe has no console, so without this a click that fails looks like one
that does nothing. Errors.watched() shows those of the window and of its threads; the text can be copied and sent, and
has no user name in its folders."""

import contextlib
import platform
import re
import sys
import threading
import time
import traceback
from collections.abc import Iterator
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

import flkm

ISSUES = "https://github.com/bellomo/FL-Kits-Manager/issues"
_AGAIN = 1.0  # seconds: the same error sooner than this after its window closed comes by itself, not from the user


def report(kind: type[BaseException], error: BaseException, where) -> str:
    """the text to send: version, system, and the error with the lines of code it came from"""
    text = "".join(traceback.format_exception(kind, error, where))
    home = re.escape(str(Path.home())).replace(r"\\", r"[\\/]+")  # also as Python writes it in quotes: \\
    text = re.sub(home, "~", text, flags=re.IGNORECASE)
    return f"FL Kits Manager {flkm.__version__}, {platform.platform()}\n\n{text.rstrip()}"


class ErrorDialog(QDialog):
    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("FL Kits Manager: unexpected error")
        self.resize(720, 420)
        said = QLabel(
            "Something went wrong, and what you asked for may not have been done. Changes waiting for Deploy are kept. "
            f'To have it fixed, copy the text below and send it: <a href="{ISSUES}">{ISSUES}</a>'
        )
        said.setWordWrap(True)
        said.setOpenExternalLinks(True)
        self.details = QPlainTextEdit(text)
        self.details.setReadOnly(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setToolTip("Close this message and go on with the app")
        self.copy_button = buttons.addButton("Copy text", QDialogButtonBox.ActionRole)
        self.copy_button.setToolTip("Copy the whole text, to paste it in a message; nothing is sent by the app")
        self.copy_button.clicked.connect(lambda: QApplication.clipboard().setText(self.details.toPlainText()))
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        for widget in (said, self.details, buttons):
            layout.addWidget(widget)


class Errors(QObject):
    """shows the errors one at a time, in the window's thread"""

    _happened = Signal(str)

    def __init__(self):
        super().__init__()
        self._open = False
        self._last = ("", 0.0)  # the text shown last, and when its window closed
        self._happened.connect(self.show)  # from another thread: waits for the window's

    def show(self, text: str) -> None:
        last, closed = self._last
        if self._open or (text == last and time.monotonic() - closed < _AGAIN):
            return
        self._open = True
        try:
            ErrorDialog(text, QApplication.activeWindow()).exec()
        finally:
            self._open = False
            self._last = (text, time.monotonic())

    def caught(self, kind: type[BaseException], error: BaseException, where) -> None:
        sys.__excepthook__(kind, error, where)  # on the console, when there is one
        if issubclass(kind, Exception):  # not Ctrl+C
            self._happened.emit(report(kind, error, where))

    @contextlib.contextmanager
    def watched(self) -> Iterator[None]:
        before = sys.excepthook, threading.excepthook
        sys.excepthook = self.caught
        threading.excepthook = lambda a: self.caught(a.exc_type, a.exc_value, a.exc_traceback)
        try:
            yield
        finally:
            sys.excepthook, threading.excepthook = before
