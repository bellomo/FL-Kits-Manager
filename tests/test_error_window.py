"""An error nobody expected is shown, never silent (the exe has no console): what happened, and a text to copy and send,
without the user's name in the folders."""

import sys
import threading
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

import flkm
from conftest import buttons_without_tooltip
from flkm import error_window
from flkm.error_window import ErrorDialog, Errors


@pytest.fixture
def shown(monkeypatch):
    """the texts of the dialogs opened"""
    texts = []
    monkeypatch.setattr(ErrorDialog, "exec", lambda self: texts.append(self.details.toPlainText()))
    return texts


def caught(error):
    try:
        raise error
    except type(error):
        return sys.exc_info()


def test_the_text_says_the_version_the_error_and_where_without_the_user(qtbot):
    text = error_window.report(*caught(ValueError(f"cannot read {Path.home() / 'kits' / 'a.ftex'}")))
    assert f"FL Kits Manager {flkm.__version__}" in text and "Windows" in text
    assert "ValueError: cannot read ~" in text and "test_error_window.py" in text
    assert str(Path.home()).lower() not in text.lower()


def test_the_dialog_gives_the_text_to_copy(qtbot):
    d = ErrorDialog("FL Kits Manager 1\nValueError: odd")
    qtbot.addWidget(d)
    assert d.details.toPlainText() == "FL Kits Manager 1\nValueError: odd" and d.details.isReadOnly()
    assert not buttons_without_tooltip(d)
    d.copy_button.click()
    assert QApplication.clipboard().text() == "FL Kits Manager 1\nValueError: odd"


def test_errors_of_the_window_and_of_threads_are_shown_while_watched(qtbot, shown, monkeypatch):
    told = []
    monkeypatch.setattr(sys, "__excepthook__", lambda *a: told.append(a[0]))
    before = sys.excepthook, threading.excepthook
    with Errors().watched():
        sys.excepthook(*caught(ValueError("odd")))

        def work():
            raise RuntimeError("in a thread")

        threading.Thread(target=work).start()
        qtbot.waitUntil(lambda: len(shown) == 2)
    assert "ValueError: odd" in shown[0] and "RuntimeError: in a thread" in shown[1]
    assert told == [ValueError, RuntimeError]  # on the console too, when there is one
    assert (sys.excepthook, threading.excepthook) == before


def test_closing_with_ctrl_c_is_no_error(qtbot, shown, monkeypatch):
    monkeypatch.setattr(sys, "__excepthook__", lambda *a: None)
    with Errors().watched():
        sys.excepthook(*caught(KeyboardInterrupt()))
        sys.excepthook(*caught(SystemExit()))
    assert shown == []


def test_an_error_that_keeps_coming_does_not_lock_the_user_in(qtbot, shown, monkeypatch):
    """one that comes while its window is open, or as soon as it closes (a failed drawing), opens no other"""
    now = [100.0]
    monkeypatch.setattr(error_window.time, "monotonic", lambda: now[0])
    errors = Errors()
    opened = []

    def while_open(dialog):
        opened.append(dialog)
        errors.show("another")

    monkeypatch.setattr(ErrorDialog, "exec", while_open)
    errors.show("one")
    errors.show("one")
    assert len(opened) == 1
    errors.show("two")  # not the same one
    now[0] += 5
    errors.show("two")  # the user tried again: said again
    assert len(opened) == 3
