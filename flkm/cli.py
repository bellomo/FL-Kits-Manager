"""Command line of the exe: opens the main window (on the game folder of `--game`, else the remembered one);
`--smoke-test` quits at once (CI checks the bundle starts); `--check-model` exits with 0 when the U2-Net model of kits
from photos opens, 1 without it (the build checks the exe). The commands without the window are in COMMANDS; what they
share is in commands.py."""

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from flkm import fantasy_cli, fm_cli, kits_cli, make_poster, status, update
from flkm.error_window import Errors
from flkm.icon import app_icon
from flkm.main_window import APP_NAME, MainWindow

COMMANDS = {  # name -> its module, whose main(arguments) gives the exit code; what it does
    "kits": (kits_cli, "a team's kits from photos, into a folder"),
    "fantasy": (fantasy_cli, "invented kits in place of the generic ones, step by step"),
    "fm": (fm_cli, "whole Football Manager packs, converted"),
    "poster": (make_poster, "posters of the kits, league by league"),
    "status": (status, "the list of the kits every team has now"),
}


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="FLKitsManager",
        usage="FLKitsManager [--game GAME] | FLKitsManager <command> ...",
        description="Without a command the window opens. The commands work without it:\n\n"
        + "\n".join(f"  {name:<9}{what}" for name, (_, what) in COMMANDS.items()),
        epilog="The options of a command: FLKitsManager <command> --help",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("command", nargs="?", help=argparse.SUPPRESS)
    p.add_argument("--smoke-test", action="store_true", help="open the main window and quit at once")
    p.add_argument("--game", help="folder of SP Football Life 2027 (else the one chosen last time)")
    p.add_argument(update.UPDATED, dest="updated", action="store_true", default=None, help=argparse.SUPPRESS)
    p.add_argument(update.FAILED, dest="updated", action="store_false", help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if args.command in COMMANDS:
        p.error(f"the command goes first: {args.command}, then its options")
    if args.command:
        p.error(f"no command {args.command}: they are {', '.join(COMMANDS)}")
    return args


def main(argv: list[str] | None = None, app: QApplication | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in COMMANDS:
        if sys.stdout:  # none in the exe, without a pipe
            sys.stdout.reconfigure(encoding="utf-8")  # the names of every country
        return COMMANDS[argv[0]][0].main(argv[1:])
    if argv == ["--check-model"]:  # the build checks the exe opens its U2-Net model (no window)
        from flkm.photokit import cutout

        return 0 if cutout.session() is not None else 1
    if len(argv) == 2 and argv[0] == update.FINISH:  # the new exe puts itself in place of the old one (no window)
        return 0 if update.finish(Path(argv[1])) else 1
    args = parse_args(argv)
    app = app or QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(app_icon())  # the title bar and the taskbar of every window
    game = Path(args.game) if args.game else None
    if args.smoke_test:  # an error ends it: nobody is there to close a message
        QTimer.singleShot(0, app.quit)
        return _run(app, game, look=False)
    errors = Errors()
    with errors.watched():
        try:
            return _run(app, game, args.updated)
        except Exception:  # noqa: BLE001 (the window did not open: the user is told why)
            errors.caught(*sys.exc_info())
            return 1


def _run(app: QApplication, game: Path | None, updated: bool | None = None, look=True) -> int:
    """updated: an update opened the app, and how it went; look: for a newer version (the exe alone, not the source)"""
    window = MainWindow(game_dir=game)
    window.show()
    if updated is not None:
        window.updates.after(updated)
    elif look and update.app_folder():
        window.updates.check(asked=False)
    code = app.exec()
    window.close()
    return code
