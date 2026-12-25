"""Command line of the exe: opens the main window (on the game folder of `--game`, else the remembered one);
`--smoke-test` quits at once (CI checks the bundle starts); `--check-model` exits with 0 when the U2-Net model of kits
from photos opens, 1 without it (the build checks the exe). Commands without the window: `kits ...` makes a team's kits
from photos into a folder (kits_cli.py), `fm ...` converts whole Football Manager packs (fm_cli.py), `fantasy ...`
invents kits (fantasy_cli.py), `status ...` lists the kits every team has (status.py)."""

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from flkm.icon import app_icon
from flkm.main_window import APP_NAME, MainWindow


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="FLKitsManager")
    p.add_argument("--smoke-test", action="store_true", help="open the main window and quit at once")
    p.add_argument("--game", help="folder of SP Football Life 2027 (else the one chosen last time)")
    return p.parse_args(argv)


def main(argv: list[str] | None = None, app: QApplication | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["kits"]:  # the kits command: no window (kits_cli.py)
        from flkm import kits_cli

        return kits_cli.main(argv[1:])
    if argv[:1] == ["fantasy"]:  # the fantasy command: no window (fantasy_cli.py)
        from flkm import fantasy_cli

        return fantasy_cli.main(argv[1:])
    if argv[:1] == ["fm"]:  # the fm command: no window (fm_cli.py)
        from flkm import fm_cli

        return fm_cli.main(argv[1:])
    if argv[:1] == ["status"]:  # the status command: no window (status.py)
        from flkm import status

        return status.main(argv[1:])
    if argv == ["--check-model"]:  # the build checks the exe opens its U2-Net model (no window)
        from flkm.photokit import cutout

        return 0 if cutout.session() is not None else 1
    args = parse_args(argv)
    app = app or QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(app_icon())  # the title bar and the taskbar of every window
    window = MainWindow(game_dir=Path(args.game) if args.game else None)
    window.show()
    if args.smoke_test:
        QTimer.singleShot(0, app.quit)
    code = app.exec()
    window.close()
    return code
