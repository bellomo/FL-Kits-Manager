"""Entry point: `--smoke-test` opens the main window and quits with exit code 0 (CI runs the built exe with it to
prove the bundle starts)."""

import io
import sys

import pytest
from PySide6.QtCore import QEventLoop, QTimer

from flkm import cli, error_window
from flkm.main_window import MainWindow
from flkm.update_window import Updates


class LoopApp:
    """the test application with exec and quit on an event loop of its own: once QApplication.exec has ended, Qt
    delivers no more timers or signals between threads, and the tests after these need them"""

    def __init__(self, qapp):
        self.qapp, self.loop = qapp, QEventLoop()

    def setApplicationName(self, name):  # noqa: N802 (Qt name)
        self.qapp.setApplicationName(name)

    def setWindowIcon(self, icon):  # noqa: N802
        self.qapp.setWindowIcon(icon)

    def exec(self):
        return self.loop.exec()

    def quit(self):
        self.loop.quit()


@pytest.fixture
def app(qapp):
    return LoopApp(qapp)


def test_no_arguments_opens_the_window_without_quitting():
    assert cli.parse_args([]).smoke_test is False


def test_smoke_test_flag():
    assert cli.parse_args(["--smoke-test"]).smoke_test is True


def test_game_folder_option():
    assert cli.parse_args([]).game is None
    assert cli.parse_args(["--game", "D:\\FL27"]).game == "D:\\FL27"


def test_game_folder_is_opened_in_the_window(app, game, monkeypatch):
    opened = []
    monkeypatch.setattr(cli, "MainWindow", lambda game_dir: opened.append(game_dir) or MainWindow())
    assert cli.main(["--smoke-test", "--game", str(game)], app=app) == 0
    assert opened == [game]
    assert not app.qapp.windowIcon().isNull()  # the app icon on every window


def test_smoke_test_opens_the_window_and_exits_with_0(app):
    assert cli.main(["--smoke-test"], app=app) == 0


def test_an_unexpected_error_is_shown_while_the_window_is_open(app, monkeypatch):
    shown, before = [], sys.excepthook
    monkeypatch.setattr(error_window.Errors, "show", lambda self, text: shown.append(text))

    def wrong():
        sys.excepthook(ValueError, ValueError("odd"), None)
        app.quit()

    QTimer.singleShot(0, wrong)
    assert cli.main([], app=app) == 0
    assert len(shown) == 1 and "ValueError: odd" in shown[0]
    assert sys.excepthook is before


def test_a_window_that_cannot_open_says_why(app, monkeypatch):
    shown = []
    monkeypatch.setattr(error_window.Errors, "show", lambda self, text: shown.append(text))

    def broken(game_dir):
        raise ValueError("odd map.txt")

    monkeypatch.setattr(cli, "MainWindow", broken)
    assert cli.main([], app=app) == 1 and "ValueError: odd map.txt" in shown[0]
    with pytest.raises(ValueError):  # the build's check: no window waits for an answer
        cli.main(["--smoke-test"], app=app)
    assert len(shown) == 1


def test_main_reads_sys_argv_by_default(app, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["FLKitsManager.exe", "--smoke-test"])
    assert cli.main(app=app) == 0


def test_without_the_flag_the_window_stays_open_until_the_user_quits(app):
    QTimer.singleShot(0, app.quit)  # the user closing the app
    assert cli.main([], app=app) == 0


def test_main_creates_the_application_when_there_is_none(app, monkeypatch):
    created = []

    class NoApp:
        @staticmethod
        def instance():
            return None

        def __new__(cls, argv):
            created.append(argv)
            return app

    monkeypatch.setattr(cli, "QApplication", NoApp)
    assert cli.main(["--smoke-test"]) == 0
    assert created == [sys.argv[:1]]


@pytest.mark.parametrize(
    "name, module",
    [
        ("kits", "kits_cli"),
        ("fantasy", "fantasy_cli"),
        ("fm", "fm_cli"),
        ("poster", "make_poster"),
        ("status", "status"),
    ],
)
def test_a_command_runs_without_the_window(name, module, monkeypatch):
    asked = []
    monkeypatch.setattr(getattr(cli, module), "main", lambda argv: asked.append(argv) or 3)
    monkeypatch.setattr(cli, "MainWindow", None)
    assert cli.main([name, "--out", "x"]) == 3 and asked == [["--out", "x"]]


def test_what_a_command_prints_is_utf8(monkeypatch):
    """names of every country, also into a file or a pipe"""
    told = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", told)
    monkeypatch.setattr(cli.status, "main", lambda argv: print("Beşiktaş") or 0)
    assert cli.main(["status"]) == 0
    told.flush()
    assert told.buffer.getvalue().decode("utf-8").strip() == "Beşiktaş"
    monkeypatch.setattr(sys, "stdout", None)  # the exe without a pipe
    assert cli.main(["status"]) == 0


def test_help_lists_the_commands(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    said = capsys.readouterr().out
    assert e.value.code == 0 and all(f"  {name} " in said for name in ("kits", "fantasy", "fm", "poster", "status"))


@pytest.mark.parametrize(
    "argv, why",
    [
        (["posters"], "no command posters: they are kits, fantasy, fm, poster, status"),
        (["--game", "D:\\FL", "poster"], "the command goes first: poster"),
    ],
)
def test_a_wrong_command_opens_no_window(argv, why, capsys, monkeypatch):
    monkeypatch.setattr(cli, "MainWindow", None)
    with pytest.raises(SystemExit) as e:
        cli.main(argv)
    assert e.value.code == 2 and why in capsys.readouterr().err


def test_check_model_says_whether_the_model_opens(monkeypatch):
    from flkm.photokit import cutout

    monkeypatch.setattr(cutout, "session", lambda: "session")
    assert cli.main(["--check-model"]) == 0
    monkeypatch.setattr(cutout, "session", lambda: None)
    assert cli.main(["--check-model"]) == 1


def test_the_new_exe_finishes_an_update_without_a_window(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(cli.update, "finish", lambda app: asked.append(app) or len(asked) == 1)
    monkeypatch.setattr(cli, "QApplication", None)
    assert cli.main(["--finish-update", str(tmp_path)]) == 0
    assert cli.main(["--finish-update", str(tmp_path)]) == 1
    assert asked == [tmp_path] * 2


@pytest.mark.parametrize(
    "arguments, frozen, want",
    [
        ([], True, ["check False"]),
        ([], False, []),
        (["--smoke-test"], True, []),
        (["--updated"], True, ["after True"]),
        (["--update-failed"], True, ["after False"]),
    ],
)
def test_the_exe_looks_for_a_newer_version_as_it_opens(app, monkeypatch, tmp_path, arguments, frozen, want):
    did = []
    monkeypatch.setattr(cli.update, "app_folder", lambda: tmp_path if frozen else None)
    monkeypatch.setattr(Updates, "check", lambda self, asked: did.append(f"check {asked}"))
    monkeypatch.setattr(Updates, "after", lambda self, done: did.append(f"after {done}"))
    QTimer.singleShot(0, app.quit)
    assert cli.main(arguments, app=app) == 0
    assert did == want
