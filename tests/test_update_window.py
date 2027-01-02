"""Updating from the window: it asks first, says nothing at the start when there is nothing to say, and closes the app
only once the new version is ready"""

import pytest
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox

from conftest import buttons_without_tooltip
from flkm import update, update_window
from flkm.update import Release, UpdateError
from flkm.update_window import Updates

NEW = Release("9.0.0", "https://x", 300_000_000, "a" * 64, "## 9.0.0\n\n- all new")


def now(work, done, failed):
    try:
        result = work()
    except Exception as e:  # noqa: BLE001
        failed(str(e) or type(e).__name__)
    else:
        done(result)


class Window(QMainWindow):
    closes = True

    def closeEvent(self, event):  # noqa: N802 (Qt name)
        event.setAccepted(self.closes)


@pytest.fixture
def said(monkeypatch):
    heard = []
    for kind in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, kind, lambda parent, title, text, kind=kind: heard.append((kind, text)))
    return heard


@pytest.fixture
def world(qtbot, monkeypatch, tmp_path, said):
    """an exe's window, a newer version, a user who wants it"""
    w = Window()
    qtbot.addWidget(w)
    w.show()
    u = Updates(w, now)
    u.did = []
    monkeypatch.setattr(update, "newer", lambda: NEW)
    monkeypatch.setattr(update, "app_folder", lambda: tmp_path)
    monkeypatch.setattr(update, "fetch", lambda release, app, tell, stop: u.did.append(("fetch", release.version)))
    monkeypatch.setattr(update, "hand_over", lambda app: u.did.append("hand over"))
    monkeypatch.setattr(update, "clean", lambda app, **k: u.did.append("clean"))
    monkeypatch.setattr(QApplication, "quit", lambda *a: u.did.append("quit"))
    monkeypatch.setattr(Updates, "wanted", lambda self, release: True)
    return u


def fails(why):
    def work(*a):
        raise UpdateError(why)

    return work


def test_a_new_version_the_user_wants(world, said):
    world.check(asked=False)
    assert world.did == [("fetch", "9.0.0"), "hand over", "quit"]
    assert not world.window.isVisible() and not said


def test_a_new_version_the_user_does_not_want(world, monkeypatch):
    monkeypatch.setattr(Updates, "wanted", lambda self, release: False)
    world.check(asked=False)
    assert not world.did and world.window.isVisible() and not world.busy


@pytest.mark.parametrize("asked", [False, True])
def test_nothing_new_or_no_answer_is_said_only_to_who_asked(world, said, monkeypatch, asked):
    monkeypatch.setattr(update, "newer", lambda: None)
    world.check(asked)
    monkeypatch.setattr(update, "newer", fails("GitHub did not say"))
    world.check(asked)
    assert [k for k, _ in said] == (["information", "warning"] if asked else [])
    assert not asked or "latest" in said[0][1] and "GitHub did not say" in said[1][1] and update.PAGE in said[1][1]


def test_from_the_source_only_the_page_is_given(world, said, monkeypatch):
    monkeypatch.setattr(update, "app_folder", lambda: None)
    world.check(asked=True)
    assert not world.did and "9.0.0" in said[0][1] and update.PAGE in said[0][1]


def test_one_check_at_a_time(world, said):
    waiting = []
    world.run = lambda *work: waiting.append(work)
    world.check(asked=False)
    world.check(asked=True)  # while that one goes on: its answer is said
    assert len(waiting) == 1
    waiting[0][1](None)
    assert said and not world.busy


def test_a_download_that_fails_is_said(world, said, monkeypatch):
    monkeypatch.setattr(update, "fetch", fails("no room"))
    world.check(asked=False)
    assert "no room" in said[0][1] and world.window.isVisible() and not world.busy


def test_how_much_has_come_and_cancel(world, said):
    jobs = []
    world.run = lambda *work: jobs.append(work)
    world.check(asked=False)
    jobs[0][1](NEW)
    assert world.bar.maximum() == 300 and not buttons_without_tooltip(world.bar)
    world.came.emit(150_000_000)
    assert world.bar.value() == 150
    world.came.emit(300_000_000)
    assert "unpacking" in world.bar.labelText()
    world.bar.canceled.emit()
    assert world.stop.is_set()
    world.came.emit(1)  # one that was on its way
    jobs[1][2]("Stopped")
    assert not said and not world.busy and world.window.isVisible()


def test_a_cancel_at_the_last_moment_or_a_window_that_stays_open_drops_the_new_version(world):
    world.window.closes = False  # kits are being made, and the user lets them
    world.check(asked=False)
    assert world.did == [("fetch", "9.0.0"), "clean"] and not world.busy


def test_a_new_exe_that_does_not_start(world, said, monkeypatch):
    def no(app):
        raise OSError("blocked")

    monkeypatch.setattr(update, "hand_over", no)
    world.check(asked=False)
    assert "blocked" in said[0][1] and world.did[-1] == "quit"


def test_after_an_update(world, said, monkeypatch):
    world.after(True)
    assert "Updated" in world.window.statusBar().currentMessage() and world.did == ["clean"] and not said
    world.after(False)
    assert "nothing was changed" in said[0][1]
    monkeypatch.setattr(update, "app_folder", lambda: None)
    world.after(True)
    assert world.did == ["clean", "clean"]


@pytest.mark.parametrize("button, want", [("Update", True), ("Not now", False)])
def test_the_question(qtbot, monkeypatch, button, want):
    seen = []

    def exec_(box):
        seen.append(box)
        next(b for b in box.buttons() if b.text() == button).click()

    monkeypatch.setattr(QMessageBox, "exec", exec_)
    w = Window()
    qtbot.addWidget(w)
    assert Updates(w, now).wanted(NEW) is want
    (box,) = seen
    assert "9.0.0" in box.text() and "300 MB" in box.informativeText() and "all new" in box.detailedText()
    assert not buttons_without_tooltip(box) and update_window.NAME
