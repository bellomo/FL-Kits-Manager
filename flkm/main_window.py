"""Main window: the team list on the left, the page of the chosen team on the right.

Kits chosen with Replace… (a texture), made with Kits from photos… or Kits with Claude… or brought by Changes > Import
kit pack (whole kits), and crests chosen with Replace crest…, wait in the staging area (shown on the team page) until
Changes > Deploy installs them; Changes > Undo last deploy puts back what the last deploy changed. Kits with Claude
makes the teams one after the other in the background; its window and the status bar show how far it is.
"""

import dataclasses
import datetime
import functools
import io
import os
import shutil
import threading
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QCloseEvent, QFont, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import flkm
from flkm import (
    catalog,
    claude,
    claude_kits,
    claude_run,
    deploy,
    export,
    fm_export,
    kit_sources,
    kit_versions,
    logo_pack,
    make_poster,
    mannequin,
    pack,
    settings,
)
from flkm.claude_dialog import ClaudeRunDialog, limits_text
from flkm.claude_kits_window import Job, KitProgressWindow
from flkm.competition_page import CompetitionPage
from flkm.competition_tree import CompetitionTree
from flkm.game import ftex, kits, logos, process
from flkm.history_dialog import DeployHistoryDialog, describe
from flkm.export_dialog import ExportDialog
from flkm.fantasy import accept, check, kept
from flkm.fantasy import job as fantasy_job
from flkm.fantasy.install import TERMS_URL
from flkm.fantasy_edit_dialog import CorrectionsDialog
from flkm.fantasy_window import Claude, FantasyWindow, Sponsors
from flkm.import_dialog import ImportDialog, size_text
from flkm.lettering_dialog import LetteringDialog
from flkm.logo_import_dialog import LogoImportDialog
from flkm.photo_kit_dialog import SAVED, PhotoKitDialog, run_in_thread
from flkm.poster_window import PosterWindow
from flkm.update_window import Updates
from flkm.posters import sources
from flkm.photokit.maker import makers_folder
from flkm.photokit import lettering, models
from flkm.photokit import team as photo_team
from flkm.staging import Staging
from flkm.team_page import (
    PENDING_COLOUR,
    SourceChoice,
    TeamPage,
    CURRENT,
    VersionChoice,
    common_folder,
    kit_picture,
    slot_name,
)
from flkm.team_tree import TeamTree

APP_NAME = "FL Kits Manager"
REPO_URL = "https://github.com/bellomo/FL-Kits-Manager"
RELEASES_URL = f"{REPO_URL}/releases"
README_URL = f"{REPO_URL}#readme"
GAME_NAME = "SP Football Life 2027"
LETTERING = "Name and numbers"  # where a kit changed in that window comes from
PICTURES = "Pictures (*.png *.dds *.jpg *.jpeg *.webp)"
_SYSTEM_FONT: list[QFont] = []  # the application font before the user changed the text size


class _Steps(QObject):
    done = Signal(int)  # from a thread: how many


def _system_font() -> QFont:
    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(QFont(QApplication.font()))
    return _SYSTEM_FONT[0]


def _apply_text_size(size: int | None) -> None:
    font = QFont(_system_font())
    if size is not None:
        font.setPointSize(size)
    QApplication.setFont(font)


FEW_TEAMS = 30  # looked at without other processes
LISTED = 25  # lines of what a deploy changes, in the question before it


def _kits(n: int) -> str:
    return f"{n} kit" if n == 1 else f"{n} kits"


def _teams(n: int) -> str:
    return f"{n} team" if n == 1 else f"{n} teams"


CHECK_TASK = claude_run.Task(
    "check",
    "Check how much of your Claude usage limits is used: a tiny run (Claude answers one word)",
    "Reply with the single word ok.",
    "haiku",
    (),
    5000,
)


def _with_account(cli: claude.Cli | None) -> tuple:
    return cli, claude_run.account(cli.path) if cli else None


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _installed() -> list:
    """the deploys still installed, newest first"""
    return [d for d in deploy.history(settings.home()) if not d.undone]


def _waiting(changes: list) -> str:
    logo_count, team_count = (sum(c.kind == kind for c in changes) for kind in ("logo", "team"))
    return _count(len(changes) - logo_count - team_count, logo_count, team_count)


def _count(kit_count: int, logo_count: int, team_count: int = 0) -> str:
    """'2 kits', '1 logo', '1 kit and 2 logos', 'all the kits of 3 teams'"""
    parts = [f"all the kits of {_teams(team_count)}"] if team_count else []
    parts += [_kits(kit_count)] if kit_count or not (logo_count or team_count) else []
    if logo_count:
        parts.append(f"{logo_count} logo" + ("" if logo_count == 1 else "s"))
    return " and ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts)


def _workers() -> int:
    """how many processes paint the fantasy kits, and how many kits of a poster are drawn at once: a core stays free for
    the app"""
    return max(2, min(fantasy_job.JOBS, (os.cpu_count() or 2) - 1))


def _looks(game_dir: Path, teams: list) -> dict:
    """what the teams wear (fantasy/job.py): many teams are looked at by more processes"""
    if len(teams) <= FEW_TEAMS:
        return fantasy_job.looks(game_dir, teams)
    with ProcessPoolExecutor(_workers()) as pool:
        return fantasy_job.looks(game_dir, teams, pool)


def _listing(lines: list[str]) -> str:
    """the lines of a question: the first ones, when they would not fit on the screen"""
    more = [f"… and {len(lines) - LISTED} more"] if len(lines) > LISTED else []
    return "\n".join(lines[:LISTED] + more)


# after the file that could not be written
_DENIED = (
    "\n\nThe game files are as they were. What to try:\n"
    "- close the game, Sider and Mod Studio, which may be using the file;\n"
    "- in the file's Properties, take away the read-only tick;\n"
    "- close FL Kits Manager, right-click it and choose Run as administrator: a game in Program Files often needs it."
)

# asked before a change to the game files while the game runs: what it shows at once, and what it does not
_RUNNING = (
    "The kits already loaded change only when the game loads them again: leave the match or Edit Mode and go back in. "
    "For a team that gets its first kit folder of the app, also press 0 in the kitserver's overlay (reload map). The "
    "first kit, crest or logo that goes to livecpk needs a restart of the game.\n\nDo not do it during a match or "
    "while the game is loading."
)


class MainWindow(QMainWindow):
    fm_said = Signal(int, int)  # from a thread: teams exported for Football Manager, of how many

    def __init__(self, game_dir: Path | None = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {flkm.__version__}")
        self.setMinimumSize(1000, 650)
        self.settings = settings.load()
        self.staging = Staging(settings.home() / "staging")
        self.inactive = Staging(settings.home() / "inactive")  # copies of the kits turned off, to turn on again
        self.catalog: catalog.Catalog | None = None
        self.sources: kit_sources.Index | None = None  # where every team's kits can come from
        self.game_dir: Path | None = None
        self.team_id: int | None = None  # the team whose page is open
        self.comp_id: int | None = None  # the competition whose page is open

        self.tree = TeamTree()
        self.comp_tree = CompetitionTree()
        self.sides = QTabWidget()
        self.sides.addTab(self.tree, "Teams")
        self.sides.addTab(self.comp_tree, "Competitions")
        self.page = TeamPage(view=self.settings.view)
        self.comp_page = CompetitionPage()
        self.start = QWidget()
        self.start_text = QLabel(f"Choose the folder of {GAME_NAME} to see its teams and kits.")
        self.start_text.setAlignment(Qt.AlignCenter)
        self.choose_button = QPushButton("Choose the game folder…")
        self.choose_button.setToolTip("Choose the folder where SP Football Life 2027 is installed")
        start_layout = QVBoxLayout(self.start)
        start_layout.addStretch()
        start_layout.addWidget(self.start_text)
        start_layout.addWidget(self.choose_button, 0, Qt.AlignCenter)
        start_layout.addStretch()
        self.pages = QStackedWidget()
        self.pages.addWidget(self.start)
        self.pages.addWidget(self.page)
        self.pages.addWidget(self.comp_page)

        self.links_banner = QWidget()  # shown when another tool removed the app's links to its kits
        self.links_banner.setStyleSheet(f"background: {PENDING_COLOUR}; color: white")
        self.links_text = QLabel()
        self.links_text.setWordWrap(True)
        self.relink_button = QPushButton("Re-apply")
        self.relink_button.setToolTip("Write again the links to the deployed kits that another tool removed")
        banner_layout = QHBoxLayout(self.links_banner)
        banner_layout.addWidget(self.links_text, 1)
        self.use_map_button = QPushButton("Reload map.txt")
        self.use_map_button.setToolTip(
            "Read your map.txt again and use the kits it gives, now and after the next deploys. The app's kits it does "
            "not name are set aside, not deleted; map.txt is not changed"
        )
        banner_layout.addWidget(self.use_map_button)
        banner_layout.addWidget(self.relink_button)
        self.links_banner.hide()
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.links_banner)
        right_layout.addWidget(self.pages, 1)

        self.side_button = QToolButton(autoRaise=True)
        self.side_button.setArrowType(Qt.LeftArrow)
        self.side_button.setToolTip("Hide or show the list of teams and competitions on the left (Ctrl+L)")
        self.side_button.setShortcut(QKeySequence("Ctrl+L"))
        self.side_button.clicked.connect(lambda: self.show_side(self.sides.isHidden()))
        self.menuBar().setCornerWidget(self.side_button, Qt.TopLeftCorner)
        splitter = QSplitter()
        splitter.addWidget(self.sides)
        splitter.addWidget(right)
        splitter.setSizes([320, 880])
        self.setCentralWidget(splitter)
        self.pending_label = QLabel()
        self.pending_label.setStyleSheet(f"color: {PENDING_COLOUR}; font-weight: bold")
        self.statusBar().addPermanentWidget(self.pending_label)
        self.claude: claude.Cli | None = None
        self.claude_account: claude_run.Account | None = None
        self.claude_label = QLabel()
        self.statusBar().addPermanentWidget(self.claude_label)
        self.kits_window: KitProgressWindow | None = None
        self.kits_progress_button = QPushButton()  # how far the checks with Claude are: opens their window
        self.kits_progress_button.setFlat(True)
        self.kits_progress_button.setToolTip("The checks with Claude: click to see each check and step")
        self.kits_progress_button.hide()
        self.statusBar().addPermanentWidget(self.kits_progress_button)
        self.fantasy_window: FantasyWindow | None = None
        self.poster_window: PosterWindow | None = None
        self.fm_stop: threading.Event | None = None  # while kits are exported for Football Manager: ends it
        self.fantasy_button = QPushButton()  # how far the fantasy kits are: opens their page
        self.fantasy_button.setFlat(True)
        self.fantasy_button.setToolTip("The fantasy kits: click to see each team, and to accept the kits made")
        self.fantasy_button.hide()
        self.statusBar().addPermanentWidget(self.fantasy_button)

        menu = self.menuBar().addMenu("&File")
        self.game_action = QAction("&Game folder…", self)
        self.quit_action = QAction("&Quit", self)
        self.reload_action = QAction("&Reload", self, shortcut=QKeySequence("F5"), enabled=False)
        self.reload_action.setStatusTip("Read the game again (after changing kits, map.txt or the Mod Studio world)")
        self.export_action = QAction("&Export kits (zip)…", self, enabled=False)
        self.export_action.setStatusTip(
            "The kits of the teams, leagues or nations chosen in one zip, with their map.txt lines, for another game"
        )
        menu.addAction(self.game_action)
        menu.addAction(self.reload_action)
        menu.addAction(self.export_action)
        self.export_fm_action = QAction("Export kits for &Football Manager…", self, enabled=False)
        self.export_fm_action.setStatusTip(
            "The kits of the teams, leagues or nations chosen as pictures for Football Manager, 2D and 3D, in a folder"
        )
        menu.addAction(self.export_fm_action)
        menu.addSeparator()
        menu.addAction(self.quit_action)
        fantasy_menu = self.menuBar().addMenu("Fa&ntasy")
        self.choose_teams_action = QAction("&Choose teams", self, checkable=True, enabled=False)
        self.choose_teams_action.setStatusTip(
            "Check boxes in the list on the left, to make fantasy kits for more teams, leagues or countries at once"
        )
        self.fantasy_progress_action = QAction("&Progress and results…", self, enabled=False)
        self.fantasy_progress_action.setStatusTip(
            "The page of the fantasy kits being made, or made and not accepted yet"
        )
        fantasy_menu.addAction(self.choose_teams_action)
        fantasy_menu.addAction(self.fantasy_progress_action)
        self.fantasy_corrections_action = QAction("&My corrections…", self)
        self.fantasy_corrections_action.setStatusTip(
            "What you or Claude corrected for the fantasy kits, to take some of it away"
        )
        self.fantasy_corrections_action.triggered.connect(self._show_corrections)
        fantasy_menu.addAction(self.fantasy_corrections_action)
        poster_menu = self.menuBar().addMenu("&Poster")
        self.choose_posters_action = QAction("&Choose teams", self, checkable=True, enabled=False)
        self.choose_posters_action.setStatusTip(
            "Check boxes in the list on the left, to make posters of more teams, leagues or countries at once"
        )
        self.posters_action = QAction("&Posters…", self)
        self.posters_action.setStatusTip("Look at the posters made, and follow the ones being made")
        poster_menu.addAction(self.choose_posters_action)
        poster_menu.addAction(self.posters_action)
        self.posters_folder_action = QAction("&Folder of the posters…", self)
        self.posters_folder_action.setStatusTip("Choose the folder the posters are saved in, and looked at")
        poster_menu.addAction(self.posters_folder_action)
        view = self.menuBar().addMenu("&View")
        self.larger_text_action = QAction("&Larger text", self, shortcuts=[QKeySequence("Ctrl++"), "Ctrl+="])
        self.smaller_text_action = QAction("&Smaller text", self, shortcut=QKeySequence("Ctrl+-"))
        self.default_text_action = QAction("&Default text size", self, shortcut=QKeySequence("Ctrl+0"))
        for action in (self.larger_text_action, self.smaller_text_action, self.default_text_action):
            view.addAction(action)
        changes = self.menuBar().addMenu("&Changes")
        self.import_folder_action = QAction("Import kits and logos (&folder)…", self, enabled=False)
        self.import_zip_action = QAction("Import kits and logos (&zip)…", self, enabled=False)
        for action in (self.import_folder_action, self.import_zip_action):
            action.setStatusTip("Take whole kits from a kit pack (kitserver team folders); they wait for Deploy")
            changes.addAction(action)
        changes.addSeparator()
        self.deploy_action = QAction("&Deploy to the game", self, shortcut=QKeySequence("Ctrl+D"))
        self.deploy_action.setStatusTip("Install the kits waiting for Deploy (the game must be closed)")
        self.discard_action = QAction("Dis&card all changes", self)
        self.undo_action = QAction("&Undo last deploy", self)
        self.undo_action.setStatusTip("Put back the files the last deploy changed")
        self.history_action = QAction("Deploy &history…", self)
        self.history_action.setStatusTip(
            "Every deploy: go back to before one, re-apply an undone one, clear the history"
        )
        self.relink_action = QAction("&Re-apply links to the app's kits", self)
        self.relink_action.setStatusTip("Write again the app's lines in map.txt and its root in sider.ini")
        self.waiting_action = QAction("&Show the teams waiting for Deploy", self)
        self.waiting_action.setStatusTip("The list shows only the teams with changes that wait for Deploy")
        changes.addAction(self.waiting_action)
        for action in (self.deploy_action, self.discard_action, self.undo_action, self.history_action):
            changes.addAction(action)
        changes.addSeparator()
        changes.addAction(self.relink_action)
        claude_menu = self.menuBar().addMenu("C&laude")
        self.choose_claude_action = QAction("&Choose Claude Code…", self)
        self.choose_claude_action.setStatusTip(
            "Choose the claude program (claude.exe) the app uses for its Claude features"
        )
        self.find_claude_action = QAction("&Look for Claude Code again", self)
        self.find_claude_action.setStatusTip("Forget the program chosen and look for Claude Code where it is installed")
        self.check_limits_action = QAction("Check &usage limits…", self, enabled=False)
        self.check_limits_action.setStatusTip(
            "A tiny Claude run (a one-word answer) to read how much of your usage limits is used"
        )
        claude_menu.addAction(self.check_limits_action)
        claude_menu.addSeparator()
        claude_menu.addAction(self.choose_claude_action)
        claude_menu.addAction(self.find_claude_action)
        help_menu = self.menuBar().addMenu("&Help")
        self.about_action = QAction(f"&About {APP_NAME}…", self)
        self.about_action.setStatusTip("The app's version, and links to its releases and its guide on GitHub")
        self.update_action = QAction("Check for &updates…", self)
        self.update_action.setStatusTip("Asks GitHub for a newer version of the app and, if you say so, installs it")
        help_menu.addAction(self.update_action)
        help_menu.addAction(self.about_action)
        self.updates = Updates(self, lambda *work: run_in_thread(*work))
        self.update_action.triggered.connect(lambda: self.updates.check(asked=True))
        self.larger_text_action.triggered.connect(lambda: self._step_text(+1))
        self.smaller_text_action.triggered.connect(lambda: self._step_text(-1))
        self.default_text_action.triggered.connect(lambda: self.set_text_size(None))
        _apply_text_size(self.settings.font_size)

        self.choose_button.clicked.connect(self.choose_game)
        self.game_action.triggered.connect(self.choose_game)
        self.quit_action.triggered.connect(self.close)
        self.reload_action.triggered.connect(self.reload)
        self.import_folder_action.triggered.connect(self.import_folder)
        self.import_zip_action.triggered.connect(self.import_zip)
        self.export_action.triggered.connect(self.export_kits)
        self.export_fm_action.triggered.connect(self.export_for_fm)
        self.fm_said.connect(self._fm_progress)
        self.deploy_action.triggered.connect(self.deploy_changes)
        self.discard_action.triggered.connect(self.discard_changes)
        self.waiting_action.triggered.connect(self.show_waiting)
        self.undo_action.triggered.connect(self.undo_deploy)
        self.history_action.triggered.connect(self.show_history)
        self.relink_action.triggered.connect(self.relink_all)
        self.choose_claude_action.triggered.connect(self.choose_claude)
        self.find_claude_action.triggered.connect(lambda: self.find_claude(forget=True))
        self.check_limits_action.triggered.connect(self.check_limits)
        self.about_action.triggered.connect(self.show_about)
        self.kits_progress_button.clicked.connect(self._show_kits_window)
        self.choose_teams_action.toggled.connect(lambda on: self._choose_teams(on, "fantasy"))
        self.choose_posters_action.toggled.connect(lambda on: self._choose_teams(on, "posters"))
        self.posters_action.triggered.connect(self._look_at_posters)
        self.posters_folder_action.triggered.connect(self._choose_posters_folder)
        self.tree.posters_requested.connect(self.make_posters)
        self.tree.choosing_ended.connect(lambda: self.choose_posters_action.setChecked(False))
        self.fantasy_progress_action.triggered.connect(self._show_fantasy_window)
        self.fantasy_button.clicked.connect(self._show_fantasy_window)
        self.tree.fantasy_requested.connect(self.make_fantasy_kits)
        self.tree.choosing_ended.connect(lambda: self.choose_teams_action.setChecked(False))
        self.tree.fake_wanted.connect(self._find_fake)
        self.page.fantasy_requested.connect(lambda: self.make_fantasy_kits([self.team_id]))
        self.page.team_check_requested.connect(self.check_team_with_claude)
        self.page.check_requested.connect(self.check_kit_with_claude)
        self.relink_button.clicked.connect(lambda: self.relink())
        self.use_map_button.clicked.connect(self.use_map)
        self.tree.team_selected.connect(self.show_team)
        self.page.view_changed.connect(self._view_changed)
        self.page.replace_requested.connect(self.replace_kit)
        self.page.lettering_requested.connect(self.edit_lettering)
        self.page.discard_requested.connect(self.keep_kit)
        self.page.add_requested.connect(self.add_to_deploy)
        self.page.remove_requested.connect(self.delete_kit)
        self.page.active_changed.connect(self.set_active)
        self.page.crest_replace_requested.connect(self.replace_crest)
        self.page.crest_discard_requested.connect(self.keep_crest)
        self.page.photos_requested.connect(self.kits_from_photos)
        self.page.version_chosen.connect(self.choose_version)
        self.page.version_delete_requested.connect(self.delete_version)
        self.page.version_edit_requested.connect(self.edit_version)
        self.page.source_chosen.connect(self.choose_source)
        self.page.kept_delete_requested.connect(self.delete_kept)
        self.comp_tree.competition_selected.connect(self.show_competition)
        self.comp_page.replace_requested.connect(self.replace_logo)
        self.comp_page.discard_requested.connect(self.keep_logo)

        self.find_claude()
        if game_dir is not None:
            self.open_game(Path(game_dir))
        elif self.settings.game_dir and settings.is_game_dir(Path(self.settings.game_dir)):
            self.open_game(Path(self.settings.game_dir))
        self._update_changes()

    # --- game and teams ----------------------------------------------------------------------------------------------

    def choose_game(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, f"Folder of {GAME_NAME}", self.settings.game_dir or "")
        if folder:
            self.open_game(Path(folder))

    def about_text(self) -> str:
        return (
            f"<h3>{APP_NAME} {flkm.__version__}</h3>"
            f"<p>Kits and logos of {GAME_NAME}: see them, replace them, make them from photos.</p>"
            f'<p><a href="{RELEASES_URL}">Releases</a> (the latest version to download)<br>'
            f'<a href="{README_URL}">README</a> (how to use the app)</p>'
            "<p>The app and the kits made with it are free: for noncommercial use only, never for sale "
            f'(<a href="{TERMS_URL}">terms of the kits</a>). Names, crests and logos are the property of their '
            "respective owners; the app is not affiliated with any of them.</p>"
        )

    def show_about(self) -> None:
        QMessageBox.about(self, f"About {APP_NAME}", self.about_text())

    def show_side(self, shown: bool) -> None:
        """the list of teams and competitions on the left shown or hidden (the pages take the whole width)"""
        self.sides.setVisible(shown)
        self.side_button.setArrowType(Qt.LeftArrow if shown else Qt.RightArrow)

    def open_game(self, game_dir: Path) -> None:
        if not settings.is_game_dir(game_dir):
            QMessageBox.warning(
                self,
                APP_NAME,
                f"{game_dir} is not the {GAME_NAME} folder: SiderAddons\\sider.ini is missing.",
            )
            return
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.catalog = catalog.load(game_dir)
            mannequin.use(self.catalog.files)  # the game's models wear the kits (the texture without them)
            home = settings.home()
            self.sources = kit_sources.build(self.catalog.files, self.catalog.teams, home, deploy.installed_all(home))
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.game_dir, self.team_id, self.comp_id = game_dir, None, None
        self.tree.set_sources(self.sources)
        self.tree.set_catalog(self.catalog)
        self.tree.set_fake(None)
        self.choose_teams_action.setEnabled(True)
        self.choose_posters_action.setEnabled(True)
        self.comp_tree.set_catalog(self.catalog)
        self.start_text.setText("Choose a team on the left.")
        self.choose_button.hide()
        self.pages.setCurrentWidget(self.start)
        self.reload_action.setEnabled(True)
        self.statusBar().showMessage(f"{len(self.catalog.teams)} teams · {game_dir}")
        self._save(game_dir=str(game_dir))
        self._update_changes()

    def reload(self) -> None:
        """reads the game again, keeping the search and the open team"""
        team_id, comp_id = self.team_id, self.comp_id
        on_comp = self.pages.currentWidget() is self.comp_page
        self.open_game(self.game_dir)
        if on_comp:
            if self.catalog.competition(comp_id) and not self.comp_tree.select(comp_id):
                self.show_competition(comp_id)  # the search hides it
        elif team_id is not None and self.catalog.get(team_id) and not self.tree.select_team(team_id):
            self.show_team(team_id)  # the search hides it

    def _single(self, team_id: int) -> dict:
        """slot -> the change of each kit shown in place of the game's: in Deploy, or taken out of it"""
        return self.staging.aside.for_team(team_id) | self.staging.for_team(team_id)

    def _versions(self, team_id: int) -> kit_versions.TeamVersions:
        return kit_versions.TeamVersions(settings.home(), team_id)

    def _version_choices(self, team_id: int, staged: dict) -> dict[str, VersionChoice]:
        """slot -> the versions of each kit that has some, the one in the game and the one chosen (staged: the kits
        shown in place of the game's, _single)"""
        versions = self._versions(team_id)
        installed = deploy.installed(settings.home(), team_id)
        out = {}
        for slot in versions.slots():
            listed = versions.list(slot)
            in_game = versions.in_game(slot, installed)
            chosen = versions.of_source(slot, staged[slot].source) if slot in staged else in_game
            tips = {v.name: "\n".join([v.made.replace("T", " "), *v.notes]).strip() for v in listed}
            out[slot] = VersionChoice(tuple(v.name for v in listed), in_game, chosen, tips)
        worn = {k.slot for k in self.catalog.kits(team_id)}
        for slot in set(self.staging.aside.for_team(team_id)) & worn - set(out):  # to go back to the one in the game
            out[slot] = VersionChoice((CURRENT,), CURRENT, None, {}, (CURRENT,))
        return out | self._fantasy_choices(team_id, staged, out)

    def _fantasy_choices(self, team_id: int, staged: dict, out: dict) -> dict[str, VersionChoice]:
        """of the kits that fantasy sets have: their versions (out) and those of the sets"""
        sets = kept.sets(settings.home(), team_id) if self._one_by_one(team_id) else []
        folder, change = self.sources.app.get(team_id), self.staging.team_for(team_id)
        more = {}
        for slot in {s for k in sets for s in k.slots}:
            its = {k.name: k.label for k in sets if slot in k.slots}
            old = out.get(slot, VersionChoice((), None, None))
            of_set = kept.of_kit(folder, slot)
            in_game = of_set if of_set in its else old.in_game or CURRENT
            if slot in staged:
                name = staged[slot].source.split(": ")[0]
                chosen = name if name in its else old.chosen
            elif change and slot in self.staging.team_kits(team_id):
                chosen = change.source.split(": ")[0]
            else:
                chosen = in_game
            first = (CURRENT,) if in_game == CURRENT else ()
            more[slot] = VersionChoice((*first, *old.names, *its), in_game, chosen, old.tips | its, (*first, *its))
        return more

    def _one_by_one(self, team_id: int) -> bool:
        """can a new kit go in beside the team's others? Not when those are the game's own: with a kitserver folder the
        team wears only what is in it"""
        staged = self.staging.source_for(team_id)
        where = staged.source if staged else self.sources.now_folder(team_id)
        return bool(where) and where != kit_sources.GAME

    def _source_choice(self, team_id: int) -> SourceChoice:
        """the sources all the team's kits can come from (not the photos: their kits are versions of each kit)"""
        options = [(s.name, s.folder or s.name) for s in self.sources.sources(team_id) if s.name != kit_sources.PHOTOS]
        below = self.sources.now_folder(team_id) or kit_sources.GAME
        sets = kept.sets(settings.home(), team_id)
        options += [(k.name, k.name) for k in sets]
        in_game = kept.in_folder(sets, self.sources.app.get(team_id)) or below
        if in_game not in [value for _, value in options]:  # e.g. the app's own folder of whole kits imported
            options.insert(0, (kit_sources.source_name(in_game), in_game))
        aside = self.staging.aside
        staged = next(
            filter(None, (f(team_id) for s in (self.staging, aside) for f in (s.source_for, s.team_for))), None
        )
        chosen = staged.source.split(": ")[0] if staged else in_game
        chosen = accept.staged_set(self.staging, team_id) or chosen
        if chosen not in [value for _, value in options]:  # fantasy kits staged before there were sets
            options.append((chosen, chosen))
        return SourceChoice(tuple(options), in_game, chosen, {k.name: k.label for k in sets})

    def _team_kits(self, team_id: int) -> list:
        """the team's kits: the game's now (when all of them change, those that stay in their place), or the ones of
        the source waiting for Deploy"""
        if new := self.staging.team_kits(team_id):
            return [k for k in self.catalog.kits(team_id) if k.slot in new]
        staged = self.staging.source_for(team_id)
        return self.catalog.kits(team_id) if staged is None else self._source_kits(staged)

    def _source_kits(self, change) -> list:
        folder = None if change.source == kit_sources.GAME else change.source
        return kit_sources.source_kits(self.catalog.files, change.team_id, folder)

    def choose_source(self, value: str) -> None:
        """where all the team's kits are to come from: staged, or nothing staged when the game has it"""
        team, home = self.catalog.get(self.team_id), settings.home()
        in_game = self._source_choice(team.id).in_game
        self.staging.forget_aside(team.id)
        its = next((k for k in kept.sets(home, team.id) if k.name == value), None)
        if value == in_game:
            accept.drop(self.staging, team.id)
        elif its:
            accept.choose(self.staging, team.id, team.name, its, home, in_game)
        else:
            accept.drop(self.staging, team.id)
            self.staging.add_source(team.id, team.name, value)
        self._changes_made()

    def delete_kept(self, name: str) -> None:
        team = self.catalog.get(self.team_id)
        if self._ask(f"Delete {name} of {team.name}? They are deleted for good; the kits in the game stay."):
            kept.delete(settings.home(), team.id, name)
            self.show_team(team.id)

    def show_team(self, team_id: int) -> None:
        staged, area = self.staging.for_team(team_id), self.staging.aside
        versions = self._version_choices(team_id, self._single(team_id))

        def label(c, where: str = "not deployed yet") -> str:
            version = versions[c.slot].chosen if c.slot in versions else None
            if version:
                what = version if version.startswith(kept.SOURCE) else f"Version {version}"
                return f"{what}, {where}"
            if c.kind == "kit":
                return f"New kit from {c.source.split(': ')[0]}, {where}"  # the pack; its folder: tooltip
            return f"New kit, {where}: {Path(c.source).name}"

        change = self.staging.team_for(team_id)
        all_new = self.staging.team_kits(team_id)
        pending = {
            s: kits.Kit(team_id, s, f"{change.source.split(': ')[0]}, not deployed yet", file=k.file)
            for s, k in all_new.items()
        }
        pending |= {
            slot: kits.Kit(team_id, slot, label(c), file=self.staging.texture_path(c)) for slot, c in staged.items()
        }
        whole = area.team_for(team_id) or area.source_for(team_id)  # taken out of Deploy
        aside = {
            k.slot: dataclasses.replace(k, source=f"{whole.source.split(': ')[0]}, not in deploy")
            for k in (area.team_kits(team_id).values() or self._source_kits(whole) if whole else ())
        }
        aside |= {
            s: kits.Kit(team_id, s, label(c, "not in deploy"), file=area.texture_path(c))
            for s, c in area.for_team(team_id).items()
        }
        now = self._team_kits(team_id)
        removed = self.staging.removed(team_id)
        source = self.staging.source_for(team_id) is not None
        for slot in {k.slot for k in now} if source else set(aside) - set(pending):
            if slot in versions and slot not in self._single(team_id):  # not the game's: one of all its source's
                v = versions[slot]
                chosen = whole.source.split(": ")[0] if whole and not source else None
                names = tuple(n for n in v.names if n != CURRENT or not source)
                versions[slot] = dataclasses.replace(v, names=names, chosen=chosen if chosen in names else None)
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.page.show_team(
                self.catalog.get(team_id),
                now,
                pending,
                self._made_from_photos(team_id),
                versions,
                {s for s in {**all_new, **staged, **{k.slot: k for k in now}} if self._kit_place(team_id, s, now)},
                self._removable(team_id, now),
                removed,
                aside,
                source,
                self._inactive_kits(team_id, {*pending, *aside, *removed, *(k.slot for k in now)}),
                {s for s in {**pending, **aside, **self.inactive.for_team(team_id)} if self._deletion(team_id, s)},
            )
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.page.show_sources(self._source_choice(team_id))
        for card in self.page.cards:
            if card.pending:
                # the whole path of the chosen file or pack
                card.source.setToolTip(staged.get(card.kit.slot, change).source)
            why = (
                "All the team's kits together: they come from one place, or the team has only the game's own kits, "
                "which cannot stay beside new ones"
            )
            if card.kit.slot not in {**staged, **area.for_team(team_id)}:
                if card.kit.slot not in removed and (source or not self._one_by_one(team_id)):
                    card.discard_button.setText("Remove all from deploy")
                    card.discard_button.setToolTip(f"{why}. They stay here, to be added again")
                card.add_button.setText("Add all to deploy")
                card.add_button.setToolTip(why)
        self._show_crest(team_id)
        self.team_id = team_id
        self.pages.setCurrentWidget(self.page)

    def _staged_crest(self, team_id: int) -> Image.Image | None:
        """the team's new crest waiting for Deploy, or None"""
        staged = self.staging.logo("crest", team_id)
        if not staged:
            return None
        return Image.open(io.BytesIO(self.staging.logo_files(staged)[logos.crest_files(team_id)[512]]))

    def _show_crest(self, team_id: int) -> None:
        staged = self.staging.logo("crest", team_id)
        if staged:
            image = self._staged_crest(team_id)
            self.page.show_crest(image, f"New crest, not deployed yet: {Path(staged.source).name}", pending=True)
            self.page.crest_source.setToolTip(staged.source)
            return
        found = logos.find_crests(self.catalog.files, team_id)
        if not found:
            self.page.show_crest(None, "No crest in the game files")
        else:
            pictures = {v: logos.picture(f) for v, f in found.items()}
            first, *others = found.values()
            text = ", ".join([first.file_name, *(f.path.rsplit("/", 1)[-1] for f in others)])
            self.page.show_crest(pictures.pop("", None), text, folder=first.folder, variants=pictures)
        self.page.crest_source.setToolTip("")

    def replace_crest(self) -> None:
        team = self.catalog.get(self.team_id)
        path, _ = QFileDialog.getOpenFileName(self, f"New crest for {team.name}", "", PICTURES)
        if not path:
            return
        try:
            files = logos.make_crest(logos.load(Path(path)), team.id)
        except logos.LogoError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        files = logos.with_crest_variants(self.catalog.files, team.id, files)
        self.staging.add_logo(team.id, team.name, "crest", files, path)
        self._changes_made()

    def keep_crest(self) -> None:
        self.staging.remove(self.team_id, "crest")
        self._changes_made()

    # --- competitions ------------------------------------------------------------------------------------------------

    def show_competition(self, comp_id: int) -> None:
        staged = self.staging.logo("emblem", comp_id)
        files = self.staging.logo_files(staged) if staged else {}
        names = logos.emblem_files(comp_id)
        variants, tips, found = {}, {}, {}
        for v in logos.VARIANTS:
            new = files.get(names[(v, 512)])
            if new is not None:
                source = self._logo_sources(staged).get(v, staged.source)
                variants[v] = (Image.open(io.BytesIO(new)), f"New logo, not deployed yet: {Path(source).name}", True)
                tips[v] = source
            elif (f := logos.find_emblem(self.catalog.files, comp_id, v)) is None:
                variants[v] = (None, "Not in the game files", False)
            else:
                found[v] = f
        folder = common_folder([f.folder for f in found.values()])
        for v, f in found.items():
            path = f.folder / f.file_name
            variants[v] = (logos.picture(f), str(path.relative_to(folder) if folder else path), False)
            tips[v] = str(path)
        self.comp_page.show_competition(
            self.catalog.competition(comp_id), variants, pending=staged is not None, folder=folder
        )
        for card in self.comp_page.cards:
            card.source.setToolTip(tips.get(card.variant, ""))
        self.comp_id = comp_id
        self.pages.setCurrentWidget(self.comp_page)

    def _logo_sources(self, change) -> dict[str, str]:
        """variant -> the picture it was made from (kept in the change's source as variant=path lines)"""
        return dict(line.split("=", 1) for line in change.source.splitlines() if "=" in line)

    def replace_logo(self, which: str) -> None:
        comp = self.catalog.competition(self.comp_id)
        what = "logo" if which == "all" else f"{logos.VARIANTS[which].lower()} logo"
        path, _ = QFileDialog.getOpenFileName(self, f"New {what} for {comp.name}", "", PICTURES)
        if not path:
            return
        try:
            image = logos.load(Path(path))
        except logos.LogoError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        chosen = list(logos.VARIANTS) if which == "all" else [which]
        old = self.staging.logo("emblem", comp.id)
        sources = self._logo_sources(old) if old else {}
        sources.update({v: path for v in chosen})
        files = logos.make_emblem({v: image for v in chosen}, comp.id)
        source = "\n".join(f"{v}={p}" for v, p in sorted(sources.items()))
        self.staging.add_logo(comp.id, comp.name, "emblem", files, source)
        self._changes_made()

    def keep_logo(self) -> None:
        self.staging.remove(self.comp_id, "emblem")
        self._changes_made()

    # --- changes -----------------------------------------------------------------------------------------------------

    def export_kits(self) -> None:
        """the kits of the teams checked in the Export kits dialog, with their map.txt lines, in a zip (export.py)"""
        dialog = ExportDialog(self.catalog, self)
        if dialog.exec() != QDialog.Accepted:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export kits", "FL27 kits.zip", "Zip files (*.zip)")
        if not path:
            return
        teams = export.chosen_teams(self.catalog.teams, team_ids=dialog.team_ids())
        try:
            done = export.export_kits(self.catalog, teams, Path(path))
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"The kits could not be exported: {e}")
            return
        n = len(done.exported)
        text = f"The kits of {n} team{'s' if n != 1 else ''} are in {path}."
        if done.skipped:
            names = ", ".join(t.name for t in done.skipped)
            text += f"\n\nLeft out (their kits are in the game's own files): {names}."
        QMessageBox.information(self, APP_NAME, text)

    def export_for_fm(self) -> None:
        """the kits of the teams checked as pictures for Football Manager, in a folder chosen (fm_export.py)"""
        dialog = ExportDialog(self.catalog, self, fm=True)
        if dialog.exec() != QDialog.Accepted:
            return
        folder = QFileDialog.getExistingDirectory(self, "Folder for the Football Manager kits", "")
        if not folder:
            return
        cat, kinds, stop = self.catalog, dialog.formats(), threading.Event()
        teams = export.chosen_teams(cat.teams, team_ids=dialog.team_ids())
        self.fm_stop = stop
        self.export_fm_action.setEnabled(False)
        self._fm_progress(0, len(teams))

        def over(message: str) -> None:
            self.fm_stop = None
            self.export_fm_action.setEnabled(self.catalog is not None)
            self.statusBar().showMessage(message)

        def done(made: fm_export.Exported) -> None:
            text = f"{made.images} pictures of {_teams(made.teams)} are in {folder}."
            over(text)
            if made.skipped:
                text += f"\n\nLeft out (no kits in the game): {', '.join(made.skipped)}."
            if made.notes:
                text += "\n\nNot made:\n" + "\n".join(made.notes)
            QMessageBox.information(self, APP_NAME, text)

        def failed(message: str) -> None:
            over("The kits were not exported.")
            QMessageBox.warning(self, APP_NAME, f"The kits could not be exported: {message}")

        run_in_thread(
            lambda: fm_export.export(cat, teams, folder, kinds, None, self.fm_said.emit, stop, _workers()), done, failed
        )

    def _fm_progress(self, done: int, total: int) -> None:
        self.statusBar().showMessage(f"Kits for Football Manager: {done} of {_teams(total)}")

    def import_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Folder of a kit or logo pack", "")
        if folder:
            self.import_pack(Path(folder))

    def import_zip(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Kit or logo pack", "", "Zip files (*.zip)")
        if path:
            self.import_pack(Path(path))

    def import_pack(self, source: Path) -> None:
        """matches the pack's team folders with the game's teams, and its logos with the teams and competitions; the
        kits and logos the user confirms wait for Deploy. A pack can be very large: it is read, and its kits are copied,
        in a thread, behind a small window with Cancel"""
        teams, competitions = self.catalog.teams, self.catalog.competitions

        def read() -> tuple:
            kit_pack = pack.open_pack(source)
            return kit_pack, pack.match(kit_pack.teams, teams), logo_pack.find(kit_pack, teams, competitions)

        def done(result: tuple) -> None:
            wanted = not busy.wasCanceled()
            self._not_busy()
            if wanted:
                self._import(source, *result)

        busy = self._start_busy(f"Reading {source.name}…", 0)
        run_in_thread(read, done, self._import_failed)

    def _start_busy(self, text: str, steps: int) -> QProgressDialog:
        """the window shown in front while a pack is read or copied; steps 0: how many is not known"""
        self.busy = QProgressDialog(text, "Cancel", 0, steps, self)
        self.busy.setWindowTitle(APP_NAME)
        self.busy.findChild(QPushButton).setToolTip("Stop here: nothing is written to the game")
        self.busy.setWindowModality(Qt.WindowModal)
        self.busy.setAutoReset(False)
        self.busy.show()
        return self.busy

    def _not_busy(self) -> None:
        self.busy.reset()
        self.busy.deleteLater()

    def _import_failed(self, message: str) -> None:
        self._not_busy()
        QMessageBox.warning(self, APP_NAME, message)

    def _import(self, source: Path, kit_pack: pack.Pack, matches: list[pack.Match], found: list) -> None:
        """what the user chooses of a pack that was read"""
        if not matches and not found:
            QMessageBox.information(
                self,
                APP_NAME,
                f"No kitserver team folders (with kit folders like p1, g1) or logos found in {source.name}.",
            )
            return
        kits = self._choose_kits(source, kit_pack, matches) if matches else None
        chosen_logos = self._choose_logos(source, kit_pack, found) if found else None
        if kits is None and chosen_logos is None:  # every dialog cancelled
            return
        jobs = [(pack_team, team, slot) for pack_team, team in kits or [] for slot in pack_team.slots]
        busy = self._start_busy(f"Copying the kits from {source.name}…", len(jobs))
        steps = _Steps()
        steps.done.connect(busy.setValue)

        def add() -> tuple[int, list[str]]:
            added, failed = 0, []
            with self.staging.together():
                for n, (pack_team, team, slot) in enumerate(jobs, 1):
                    if busy.wasCanceled():
                        break
                    where = pack_team.path or "(the pack itself)"
                    try:
                        files = kit_pack.kit_files(pack_team, slot)
                        texture = kit_pack.texture_name(pack_team, slot)
                        self.staging.add_kit(team.id, team.name, slot, files, texture, f"{source.name}: {where}")
                        added += 1
                    except (pack.PackError, ftex.FtexError, ValueError, OSError) as e:
                        failed.append(f"{where} {slot}: {e}")
                    steps.done.emit(n)
            return added, failed

        def done(result: tuple[int, list[str]]) -> None:
            added, failed = result
            self._not_busy()
            if failed:
                QMessageBox.warning(self, APP_NAME, "Some kits were not added:\n" + "\n".join(failed[:20]))
            self._imported(source, added, self._add_logos(source, kit_pack, chosen_logos or []))

        run_in_thread(add, done, self._import_failed)

    def _imported(self, source: Path, kits_added: int, logos_added: int) -> None:
        self._update_changes()
        if self.pages.currentWidget() is self.comp_page:
            self.show_competition(self.comp_id)
        elif self.team_id is not None:
            self.show_team(self.team_id)
        self.statusBar().showMessage(f"{_count(kits_added, logos_added)} from {source.name} waiting for Deploy.")

    def _choose_logos(self, source: Path, kit_pack: pack.Pack, found: list) -> list | None:
        """the logos the user confirms; None if the dialog is cancelled"""
        dialog = LogoImportDialog(
            source.name, found, self.catalog.search, self.catalog.search_competitions, kit_pack.read, self
        )
        return dialog.chosen() if dialog.exec() == QDialog.Accepted else None

    def _add_logos(self, source: Path, kit_pack: pack.Pack, chosen: list) -> int:
        """stages the logos; how many"""
        made, failed = logo_pack.logos_of(kit_pack, chosen, source.name)
        for logo in made:
            files = logo.files
            if logo.slot == "crest":
                files = logos.with_crest_variants(self.catalog.files, logo.owner, files)
            self.staging.add_logo(logo.owner, logo.name, logo.slot, files, logo.source)
        if failed:
            QMessageBox.warning(self, APP_NAME, "Some logos were not added:\n" + "\n".join(failed[:20]))
        return len(made)

    def _choose_kits(self, source: Path, kit_pack: pack.Pack, matches: list[pack.Match]) -> list[tuple] | None:
        """the team folders the user confirms and the teams they go to; None if the dialog is cancelled, or there is no
        room to keep their kits until Deploy"""
        dialog = ImportDialog(source.name, matches, self.catalog.search, kit_pack.size, self)
        if dialog.exec() != QDialog.Accepted:
            return None
        chosen = dialog.chosen()
        needed, home = sum(kit_pack.size(pack_team) for pack_team, _ in chosen), settings.home()
        if needed > shutil.disk_usage(home).free:
            QMessageBox.warning(
                self,
                APP_NAME,
                f"There is not enough room for these kits: until Deploy they are kept in {home}, and need "
                f"{size_text(needed)}. Import fewer leagues at a time.",
            )
            return None
        return chosen

    def replace_kit(self, slot: str) -> None:
        team = self.catalog.get(self.team_id)
        path, _ = QFileDialog.getOpenFileName(
            self, f"New {slot_name(slot)} kit for {team.name}", "", "Kit textures (*.ftex *.png *.dds)"
        )
        if not path:
            return
        try:
            kit = next((k for k in self.catalog.kits(team.id) if k.slot == slot), None)
            header = kit.texture().data[:0x40] if kit else None  # an image takes the header of the kit it replaces
            self.staging.add(team.id, team.name, slot, Path(path), header)
        except (ftex.FtexError, ValueError, OSError) as e:
            QMessageBox.warning(self, APP_NAME, f"{path} cannot be used for this kit: {e}")
            return
        self._changes_made()

    def _kit_place(self, team_id: int, slot: str, now: list) -> tuple[Path, str, Path | None] | None:
        """where the kit the game is to have is (now: _team_kits): its folder with config.txt, its texture's name there,
        and the texture that waits for Deploy in its place; None for a kit without config.txt (the game's own)"""
        change = self.staging.for_team(team_id).get(slot)
        if change is not None and change.kind == "kit":
            return self.staging.path(change), change.texture, None
        kit = self.staging.team_kits(team_id).get(slot) or next((k for k in now if k.slot == slot), None)
        if kit is None or kit.file is None or not (kit.file.parent / "config.txt").is_file():
            return None
        return kit.file.parent, kit.file.name, self.staging.path(change) if change is not None else None

    def edit_lettering(self, slot: str) -> None:
        """the window of the kit's name and numbers; what it gives waits for Deploy as a whole kit"""
        team = self.catalog.get(self.team_id)
        folder, texture, new = self._kit_place(team.id, slot, self._team_kits(team.id))
        try:
            writings = lettering.load(folder, texture, new.read_bytes() if new else None)
            dialog = LetteringDialog(f"{team.name}, {slot_name(slot)}", writings, slot[0] == "g", self)
            if dialog.exec() != QDialog.Accepted:
                return
            staged = self.staging.for_team(team.id).get(slot)
            # the kit stays the version it is (or came from where it came), with other writings
            source = staged.source if staged else deploy.installed(settings.home(), team.id).get(slot, LETTERING)
            self.staging.add_kit(team.id, team.name, slot, writings.result(), texture, source)
        except (ftex.FtexError, ValueError, OSError) as e:
            QMessageBox.warning(self, APP_NAME, f"The name and numbers of this kit cannot be changed: {e}")
            return
        self._changes_made()

    def kits_from_photos(self) -> None:
        """The Kits from photos dialog; its kits are staged like Replace… does. Each team has its work folder (the
        photos chosen, the logos cut from them, the textures): the dialog opens with the photos chosen last time."""
        team = self.catalog.get(self.team_id)
        work = settings.home() / "photokits" / str(team.id)
        work.mkdir(parents=True, exist_ok=True)
        ref = work / "ref"
        chosen, _ = photo_team.place_photos(photo_team.photos_in_folder(ref) if ref.is_dir() else [], {})
        game_kits = {k.slot: k for k in self.catalog.kits(team.id) if k.slot in photo_team.SLOTS.values()}
        current = {slot: functools.partial(kit_picture, kit) for slot, kit in game_kits.items()}  # view -> picture
        files, crest = self.catalog.files, self._staged_crest(team.id)
        kit_models = {slot: models.of_kit(kit) for slot, kit in game_kits.items()}  # the models of the kit replaced

        def make(photos: dict, tones: dict, method: str, progress=None, only=None):
            photo_team.copy_photos(photo_team.chosen_to_photos(photos), work)
            return photo_team.make_team(
                files,
                team.id,
                work,
                makers_folder(),
                crest=crest,
                tones=tones,
                method=method,
                kit_models=kit_models,
                progress=progress,
                only=only,
            )

        def own(slot: str) -> models.KitModels:
            return kit_models.get(slot, models.KitModels())

        def palette(slot: str) -> list[str]:
            return photo_team.kit_palette(files, work, slot, own(slot))

        def recolour(slot: str, shorts: str | None, socks: str | None, tones=()) -> Path:
            return photo_team.recolour_kit(files, work, makers_folder(), slot, own(slot), shorts, socks, tones)

        def tone_pairs(slot: str) -> list[tuple[str, str]]:
            return photo_team.kit_tones(files, work, slot, own(slot))

        tones = photo_team.saved_tones(work)
        made = photo_team.made_before(work)
        if made is not None:
            made.models = {slot: kit_models.get(slot, models.KitModels()) for slot in made.textures}
        dialog = PhotoKitDialog(
            team.name,
            work,
            make,
            current,
            chosen,
            tones,
            parent=self,
            view=self.page.view,
            made=made,
            method=self.settings.kit_method,
            palette=palette,
            recolour=recolour,
            colours=photo_team.chosen_colours(work),
            tone_pairs=tone_pairs,
        )
        dialog.method_box.currentIndexChanged.connect(lambda: self._save(kit_method=dialog.method()))
        result = dialog.exec()
        if result == SAVED:
            try:
                originals = {k.slot: k for k in kit_versions.original_kits(files, team.id)}
                photo_team.keep_versions(self._versions(team.id), dialog.made, originals)  # not staged
            except (ftex.FtexError, ValueError, OSError) as e:
                QMessageBox.warning(self, APP_NAME, f"The kits from the photos cannot be saved: {e}")
            self.show_team(team.id)
            return
        if result != QDialog.Accepted:
            return
        try:
            photo_team.stage_textures(self.staging, team.id, team.name, dialog.made, game_kits)  # usable kits only
            originals = {k.slot: k for k in kit_versions.original_kits(files, team.id)}  # kept as "default"
            made = photo_team.keep_versions(self._versions(team.id), dialog.made, originals)
            photo_team.stage_textures(self.staging, team.id, team.name, made, game_kits)  # staged as the versions
        except (ftex.FtexError, ValueError, OSError) as e:
            QMessageBox.warning(self, APP_NAME, f"The kits from the photos cannot be used: {e}")
        self._changes_made()

    def choose_version(self, slot: str, name: str) -> None:
        """the version of a kit the game is to have: staged like Replace…, or nothing staged when the game has it"""
        team, versions = self.catalog.get(self.team_id), self._versions(self.team_id)
        choice = self._version_choices(team.id, self._single(team.id)).get(slot)
        if choice and name in choice.others:
            if name == choice.in_game:
                accept.leave_out(self.staging, team.id, team.name, slot)
                self._forget_whole(team.id)
            else:
                its = next(k for k in kept.sets(settings.home(), team.id) if k.name == name)
                accept.choose_kit(self.staging, team.id, team.name, its, slot)
            self._changes_made()
            return
        version = versions.get(slot, name)
        if version is None:
            return
        if name == versions.in_game(slot, deploy.installed(settings.home(), team.id)):
            self.staging.remove(team.id, slot)
            self.staging.forget_aside(team.id, slot)
            self._forget_whole(team.id)
        else:
            try:
                team_kits = {k.slot: k for k in self.catalog.kits(team.id)}
                photo_team.stage_texture(
                    self.staging, team.id, team.name, slot, version.texture, team_kits.get(slot), team_kits
                )
            except (ftex.FtexError, ValueError, OSError) as e:
                QMessageBox.warning(self, APP_NAME, f"The {name} version cannot be used for this kit: {e}")
                return
        self._changes_made()

    def _forget_whole(self, team_id: int) -> None:
        """the kits taken out of Deploy all together: the page shows the game's again"""
        for slot in ("source", "team"):
            self.staging.forget_aside(team_id, slot)

    def edit_version(self, slot: str, name: str) -> None:
        """a version made from photos back in Kits from photos, with its photos and colours (photo_team.open_version):
        made again or with other colours, it is saved as a new version"""
        team = self.catalog.get(self.team_id)
        version = self._versions(team.id).get(slot, name)
        if version is None or version.method == kit_versions.DEFAULT:
            return
        try:
            photo_team.open_version(settings.home() / "photokits" / str(team.id), slot, version)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"The {name} version cannot be opened: {e}")
            return
        self.kits_from_photos()

    def delete_version(self, slot: str, name: str) -> None:
        team = self.catalog.get(self.team_id)
        question = (
            f"Delete the {name} version of the {slot_name(slot)} kit of {team.name}? Its texture and its photos are "
            "deleted for good."
        )
        if not self._ask(question):
            return
        try:
            self._versions(team.id).delete(slot, name)
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, APP_NAME, f"The {name} version cannot be deleted: {e}")
        self.show_team(team.id)

    def _removable(self, team_id: int, now: list) -> set[str]:
        """the kits that can be taken away (now: _team_kits): of a kitserver folder, none waiting in their place, and
        not the last shirt nor the last goalkeeper's kit"""
        staged = self.staging.for_team(team_id)
        left = {*self.staging.team_kits(team_id), *staged, *(k.slot for k in now)} - self.staging.removed(team_id)
        return {
            s
            for s in left - set(staged)
            if self._kit_place(team_id, s, now) and sum(other[0] == s[0] for other in left) > 1
        }

    def _inactive_kits(self, team_id: int, others: set[str]) -> dict:
        """slot -> kit turned off; not where there is another (others), nor when all the kits are to change"""
        if self.staging.source_for(team_id) or self.staging.team_for(team_id):
            return {}
        off = self.inactive
        return {
            s: kits.Kit(team_id, s, "Not in the game: tick Active in game to have it again", file=off.texture_path(c))
            for s, c in off.for_team(team_id).items()
            if s not in others
        }

    def set_active(self, slot: str, on: bool) -> None:
        """whether the game is to have a kit of the team: the next Deploy takes it away, or puts it back from the copy
        kept when it was turned off (which stays: a Deploy can be undone)"""
        team = self.catalog.get(self.team_id)
        if not on:
            folder, texture, _ = self._kit_place(team.id, slot, self._team_kits(team.id))
            files = {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file()}
            where = kit_sources.source_name(self.sources.now_folder(team.id) or kit_sources.PHOTOS)
            source = deploy.installed(settings.home(), team.id).get(slot, f"{where}: {team.name}")
            self.inactive.add_kit(team.id, team.name, slot, files, texture, source)
            self.staging.add_removal(team.id, team.name, slot)
        elif slot in self.staging.removed(team.id):
            self.staging.remove(team.id, slot)
        else:
            self.staging.copy_from(self.inactive, team.id, slot)
        self._changes_made()

    def _deletion(self, team_id: int, slot: str) -> tuple[str, list] | None:
        """how the kit shown there is deleted from the disk: what it is, and what to do; None when it cannot be"""
        area, home = self.staging.aside, settings.home()
        single, whole = self._single(team_id).get(slot), self.staging.team_for(team_id) or area.team_for(team_id)
        together = {**area.team_kits(team_id), **self.staging.team_kits(team_id)}
        if single is None and slot not in together:
            if area.source_for(team_id) or slot not in self._inactive_kits(
                team_id, {k.slot for k in self._team_kits(team_id)}
            ):
                return None
            return "turned off", [lambda: self.inactive.remove(team_id, slot)]
        if single is None and sum(s[0] == slot[0] for s in together) == 1:
            return None
        name = (single or whole).source.split(": ")[0]
        todo = [lambda: self._drop_shown(team_id, slot)]
        if its := next((k for k in kept.sets(home, team_id) if k.name == name and slot in k.slots), None):
            if not kept.can_delete_kit(its, slot):
                return None
            return f"of {name}", [*todo, lambda: kept.delete_kit(home, team_id, its, slot)]
        versions = self._versions(team_id)
        if single and (version := versions.of_source(slot, single.source)):
            if version == "default":
                return None
            return f"version {version} (its photos too)", [*todo, lambda: versions.delete(slot, version)]
        return ("waiting for Deploy" if slot in self.staging.for_team(team_id) or not single else "not in deploy"), todo

    def _drop_shown(self, team_id: int, slot: str) -> None:
        """the kit shown, out of Deploy and of what was taken out of it"""
        for area in (self.staging, self.staging.aside):
            if slot in area.for_team(team_id):
                area.remove(team_id, slot)
            elif slot in area.team_kits(team_id):
                if self._one_by_one(team_id):
                    accept.leave_out(area, team_id, self.catalog.get(team_id).name, slot)
                else:
                    kept.take_out(area.path(area.team_for(team_id)), slot)

    def delete_kit(self, slot: str) -> None:
        """the kit shown deleted from the disk, for good; the game keeps what it has"""
        team = self.catalog.get(self.team_id)
        what, todo = self._deletion(team.id, slot)
        question = f"Delete the {slot_name(slot)} kit of {team.name}, {what}, from the disk? It is deleted for good."
        if not self._ask(question):
            return
        try:
            for step in todo:
                step()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"The kit cannot be deleted: {e}")
        self._changes_made()

    def keep_kit(self, slot: str) -> None:
        """the kit out of Deploy: set aside, or dropped when it is over another one that waits (shown then)"""
        team_id, source = self.team_id, self.staging.source_for(self.team_id)
        under = {k.slot for k in self._team_kits(team_id)} if source else set(self.staging.team_kits(team_id))
        single = slot in self.staging.for_team(team_id)
        if single and slot in under:
            self.staging.remove(team_id, slot)
        elif single:
            self.staging.set_aside(team_id, slot)
        elif source or not self._one_by_one(team_id):
            self.staging.set_aside(team_id, "source" if source else "team")
        else:
            accept.set_aside(self.staging, team_id, self.catalog.get(team_id).name, slot)
        self._changes_made()

    def add_to_deploy(self, slot: str) -> None:
        """a kit set aside waits for Deploy again: alone, or with the others it was taken out with"""
        single = slot in self.staging.aside.for_team(self.team_id)
        for which in [slot] if single else ["source", "team"]:
            self.staging.bring_back(self.team_id, which)
        self._changes_made()

    def discard_changes(self) -> None:
        if self._ask(f"Discard {_waiting(self.staging.changes)} waiting for Deploy?"):
            self.staging.clear()
            self._changes_made()

    def deploy_changes(self) -> None:
        changes = self.staging.changes

        def line(c) -> str:
            if c.kind == "source":
                return f"{c.team_name}: kits from {c.source}"
            if c.kind == "team":
                return f"{c.team_name}: all its kits ({c.source.split(': ')[0]})"
            if c.kind == "remove":
                return f"{c.team_name}: {slot_name(c.slot)} removed"
            return f"{c.team_name}: {slot_name(c.slot)}{' (whole kit)' if c.kind == 'kit' else ''}"

        listing = _listing([line(c) for c in changes])
        what = _waiting(changes)
        question = (
            f"Install {what} in the game?\n\n{listing}\n\n"
            "Better with the game closed: if it is running, you are asked first. "
            "Changes > Undo last deploy puts back the files as they were."
        )
        if not self._ask(question):
            return
        done = self._game_op(
            "Deploy",
            lambda anyway: deploy.deploy(
                self.game_dir,
                self.staging,
                settings.home(),
                game_running=process.game_running,
                anyway=anyway,
            ),
        )
        if done:
            them = "it" if done.changes == 1 else "them"
            self._after_game_change(f"Deployed {what}. Restart the game to see {them}.")

    def undo_deploy(self) -> None:
        last = _installed()[0]
        what = (
            _count(last.changes - last.logos - last.teams, last.logos, last.teams)
            if last.changes
            else "re-applied links"
        )
        if not self._ask(f"Undo the last deploy ({what})? The files it changed are put back as they were."):
            return
        if self._undo(None):
            self._after_game_change("Last deploy undone. Restart the game to see the change.")

    def _undo(self, to: str | None) -> list | None:
        """undoes the deploys down to `to`; asks before putting back files another tool changed since"""

        def op(anyway: bool):
            run = functools.partial(deploy.undo, self.game_dir, settings.home(), process.game_running, anyway, to)
            try:
                return run()
            except deploy.FilesChanged as e:
                listing = "\n".join(e.files)
                question = (
                    f"These files changed after the deploy (another tool, like a Mod Studio Build, or by hand):"
                    f"\n\n{listing}\n\nPut them back as they were before the deploy anyway? Those changes would be "
                    "lost."
                )
                return run(force=True) if self._ask(question) else None

        return self._game_op("Undo", op)

    def show_history(self) -> None:
        DeployHistoryDialog(
            lambda: deploy.history(settings.home()), self.go_back, self.reapply_deploy, self.clear_deploys, self
        ).exec()

    def go_back(self, deploy_id: str) -> bool:
        """undoes the deploy and the newer ones still installed (asks first)"""
        if self.game_dir is None:
            QMessageBox.warning(self, APP_NAME, "Choose the game folder first.")
            return False
        installed = _installed()
        chosen = installed[: [d.id for d in installed].index(deploy_id) + 1]
        listing = "\n".join(f"{d.when:%d/%m/%Y %H:%M}  {describe(d)}" for d in chosen)
        n = len(chosen)
        question = (
            f"Undo {'this deploy' if n == 1 else f'these {n} deploys, newest first'}?\n\n{listing}\n\n"
            "The files they changed are put back as they were. Re-apply brings their changes back."
        )
        if not self._ask(question) or not self._undo(deploy_id):
            return False
        self._after_game_change(f"{'Deploy' if n == 1 else f'{n} deploys'} undone. Restart the game to see the change.")
        return True

    def reapply_deploy(self, deploy_id: str) -> bool:
        """the changes of an undone deploy wait for Deploy again"""
        try:
            back = deploy.reapply(settings.home(), deploy_id, self.staging)
        except (deploy.DeployError, OSError) as e:
            QMessageBox.warning(self, APP_NAME, f"Re-apply failed: {e}")
            return False
        self._changes_made()
        self.statusBar().showMessage(f"{_waiting(back)} waiting for Deploy again.")
        return True

    def clear_deploys(self, chosen: set[str]) -> bool:
        """deletes the records of the chosen deploys (and of the older installed ones), after asking"""
        gone = deploy.to_clear(deploy.history(settings.home()), chosen)
        n = len(gone)
        question = (
            f"Delete {'this deploy' if n == 1 else f'these {n} deploys'} from the history? They can no longer be "
            "undone or re-applied; the game files are not touched. This cannot be undone."
        )
        if not self._ask(question):
            return False
        deploy.clear_history(settings.home(), gone)
        self._update_changes()
        self.statusBar().showMessage(f"{'1 deploy' if n == 1 else f'{n} deploys'} deleted from the history.")
        return True

    def relink_all(self) -> None:
        """from the menu: also the kits set aside when map.txt was read again, after asking"""
        n = deploy.set_aside(self.game_dir)
        question = (
            f"map.txt now gives {_teams(n)} other kits than the ones installed by {APP_NAME}, as you chose with Reload "
            f"map.txt. Use the ones installed by {APP_NAME} again?"
        )
        if not n or self._ask(question):
            self.relink(bring_back=True)

    def use_map(self) -> None:
        """the user's map.txt is what counts, not the kits the app installed"""
        done = self._game_op("Reload map.txt", lambda anyway: deploy.use_map(self.game_dir, settings.home()))
        if done:
            self._after_game_change(
                "map.txt read again: the kits it gives are the ones used. Undo last deploy goes back."
            )

    def relink(self, bring_back: bool = False) -> None:
        done = self._game_op(
            "Re-apply",
            lambda anyway: deploy.relink(
                self.game_dir,
                settings.home(),
                game_running=process.game_running,
                anyway=anyway,
                bring_back=bring_back,
            ),
        )
        if done:
            self._after_game_change("Links to the app's kits written again. Restart the game to see them.")

    def _game_op(self, name: str, op: Callable[[bool], deploy.Deployment]) -> deploy.Deployment | None:
        """runs a change to the game files; asks the user when the game is running, or may be"""
        running = False
        try:
            try:
                return op(False)
            except deploy.GameStateUnknown as e:
                if not self._ask(f"{e}\n\nIs the game closed? Go on only if it is."):
                    return None
                return op(True)
            except deploy.GameRunning as e:
                running = True
                if not self._ask(f"{e}\n\n{_RUNNING}\n\nGo on anyway?"):
                    return None
                return op(True)
        except deploy.DeployError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
        except PermissionError as e:
            what = e.filename2 or e.filename  # the file copied to, or the one written
            QMessageBox.warning(
                self,
                APP_NAME,
                f"{name} failed: Windows does not let the app write {what or 'in the game folder'}.{_DENIED}",
            )
        except OSError as e:
            hint = "\n\nThe game may be using the file: close it and try again." if running else ""
            QMessageBox.warning(self, APP_NAME, f"{name} failed: {e.strerror or e}{hint}")
        return None

    def _after_game_change(self, message: str) -> None:
        self.reload()
        self.statusBar().showMessage(message)

    def _changes_made(self) -> None:
        self._update_changes()
        if self.pages.currentWidget() is self.comp_page:
            self.show_competition(self.comp_id)
        else:
            self.show_team(self.team_id)

    def show_waiting(self) -> None:
        self.show_side(True)
        self.sides.setCurrentWidget(self.tree)
        self.tree.show_waiting()

    def _update_changes(self) -> None:
        """menu, status bar and banner follow the staging area and the game"""
        open_game = self.game_dir is not None
        waiting = len(self.staging.changes)
        self.deploy_action.setEnabled(open_game and waiting > 0)
        self.discard_action.setEnabled(waiting > 0)
        ids = {c.team_id for c in self.staging.changes if c.slot != "emblem"}  # a competition's logo: not a team
        teams = {i for i in ids if self.catalog and self.catalog.get(i)}
        self.tree.set_waiting(teams)
        self.waiting_action.setEnabled(bool(teams))
        self.undo_action.setEnabled(open_game and bool(_installed()))
        self.history_action.setEnabled(bool(deploy.history(settings.home())))
        self.relink_action.setEnabled(open_game)
        self.import_folder_action.setEnabled(open_game)
        self.import_zip_action.setEnabled(open_game)
        self.export_action.setEnabled(open_game)
        self.export_fm_action.setEnabled(open_game and self.fm_stop is None)
        self.pending_label.setText(f"{_waiting(self.staging.changes)} waiting for Deploy")
        self.pending_label.setVisible(waiting > 0)
        state = deploy.status(self.game_dir) if open_game else deploy.Status(False, False)
        lost = [name for name, gone in (("map.txt", state.block_lost), ("sider.ini", state.root_lost)) if gone]
        self.links_text.setText(
            f"{' and '.join(lost)} no longer point{'s' if len(lost) == 1 else ''} to the kits installed by "
            f"{APP_NAME} (another tool, like a Mod Studio Build, rewrote {'it' if len(lost) == 1 else 'them'})."
            + (
                f" Re-apply gives {_teams(state.other_kits)} the app's kits again; Reload map.txt keeps the ones "
                "map.txt gives now."
                if state.other_kits
                else ""
            )
        )
        self.use_map_button.setVisible(state.other_kits > 0)
        self.links_banner.setVisible(bool(lost))

    def _ask(self, question: str) -> bool:
        return QMessageBox.question(self, APP_NAME, question) == QMessageBox.Yes

    # --- settings ----------------------------------------------------------------------------------------------------

    def set_text_size(self, size: int | None) -> None:
        """text size in points for the whole app; None = the system's"""
        _apply_text_size(size)
        self._save(font_size=size)

    def _step_text(self, step: int) -> None:
        current = self.settings.font_size or _system_font().pointSize()
        sizes = settings.FONT_SIZES
        self.set_text_size(max(sizes[0], min(sizes[-1], current + step)))

    def _view_changed(self, view: str) -> None:
        self._save(view=view)

    # --- Claude Code --------------------------------------------------------------------------------------------------

    def find_claude(self, forget: bool = False) -> None:
        """looks for Claude Code in the background (forget: the program chosen before is not tried first)"""
        if forget:
            self._save(claude_path=None)
        self.claude_label.setText("Looking for Claude Code…")
        saved = self.settings.claude_path
        run_in_thread(lambda: _with_account(claude.find(saved)), lambda r: self._claude_found(*r), self._claude_lost)

    def _claude_lost(self, message: str) -> None:
        self._claude_found(None, None)

    def _claude_found(self, cli: claude.Cli | None, account: claude_run.Account | None = None) -> None:
        self.claude, self.claude_account = cli, account
        self.claude_label.setText(claude.describe(cli) + (f" · {account.text()}" if cli and account else ""))
        self.check_limits_action.setEnabled(self._claude_ready())
        if cli:
            signed_out = account is not None and not account.logged_in
            self.claude_label.setStyleSheet("color: #e08000" if signed_out else "")
            self.claude_label.setToolTip(
                f"{cli.path}\nFound: {cli.source}. Used for the Claude features; Claude > Choose Claude Code… to use "
                "another one."
                + (
                    "\nNot signed in: sign in to Claude (the desktop app, or `claude auth login`)."
                    if signed_out
                    else ""
                )
            )
        else:
            self.claude_label.setStyleSheet("color: gray")
            self.claude_label.setToolTip(
                "Claude is optional: without it everything else works. To use the Claude features, install Claude "
                "Code (or the Claude desktop app) and sign in, or choose claude.exe with Claude > Choose Claude Code…"
            )

    def choose_claude(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose Claude Code", "", "Claude Code (claude.exe claude.cmd claude);;All files (*)"
        )
        if not path:
            return
        self.claude_label.setText("Checking Claude Code…")
        run_in_thread(
            lambda: _with_account(claude.check(path)),
            lambda r: self._claude_chosen(path, *r),
            lambda m: self._claude_chosen(path, None, None),
        )

    def _claude_chosen(self, path: str, cli: claude.Cli | None, account: claude_run.Account | None) -> None:
        if cli is None:
            self._claude_found(self.claude, self.claude_account)  # the one used before stays
            QMessageBox.warning(
                self, APP_NAME, f"{Path(path).name} is not Claude Code: it did not answer `claude --version`."
            )
            return
        self._save(claude_path=str(cli.path))
        self._claude_found(cli, account)
        self.statusBar().showMessage(f"Using {claude.describe(cli)}: {cli.path}")

    def _claude_ready(self) -> bool:
        """Claude Code found, and signed in (or the app cannot tell: the run will say)"""
        return self.claude is not None and (self.claude_account is None or self.claude_account.logged_in)

    def _confirm_claude(self, task: claude_run.Task) -> str | None:
        """shows what the task will use: the model to run it with, or None"""
        dialog = ClaudeRunDialog(task, self.claude_account, claude_run.runs(settings.home()), _utc_now(), self)
        return dialog.model() if dialog.exec() == QDialog.Accepted else None

    def run_claude(self, task: claude_run.Task, on_done) -> None:
        """shows what the run will use and, after Run, runs the task in the background; on_done(Done) at the end"""
        if not self._claude_ready():
            QMessageBox.warning(self, APP_NAME, "Claude Code is not ready: see the Claude menu.")
            return
        home = settings.home()
        model = self._confirm_claude(task)
        if not model:
            return
        work = home / "claude_work"
        work.mkdir(parents=True, exist_ok=True)
        cli = self.claude.path
        self.statusBar().showMessage("Claude is working…")

        def finished(done: claude_run.Done) -> None:
            claude_run.log_run(home, done)
            self.statusBar().showMessage(f"Claude finished: {done.tokens:,} tokens ({done.model}).")
            on_done(done)

        def failed(message: str) -> None:
            self.statusBar().showMessage("Claude did not finish.")
            QMessageBox.warning(self, APP_NAME, message)

        run_in_thread(lambda: claude_run.run_task(cli, task, work, model), finished, failed)

    # --- checks with Claude ---

    def _made_from_photos(self, team_id: int) -> set[str]:
        """the slots of the team's kits made from photos (their texture and team.json are in its work folder)"""
        return {photo_team.SLOTS[k] for k in claude_kits.made_kits(settings.home() / "photokits" / str(team_id))}

    def _kits_window(self) -> KitProgressWindow:
        if self.kits_window is None:
            self.kits_window = KitProgressWindow(self._do_kit_job, self)
            self.kits_window.team_done.connect(self._kit_team_done)
            self.kits_window.open_team.connect(self._open_team)
            self.kits_window.changed.connect(self._kits_progress)
        return self.kits_window

    def _show_kits_window(self) -> None:
        w = self._kits_window()
        w.show()
        w.raise_()

    def _add_kit_jobs(self, jobs: list[Job]) -> None:
        if not self._claude_ready():
            QMessageBox.warning(self, APP_NAME, "Claude Code is not ready: see the Claude menu.")
            return
        self._kits_window().add(jobs)
        self._show_kits_window()
        self._kits_progress()

    def check_kit_with_claude(self, slot: str, model: str) -> None:
        kit = next(k for k, s in photo_team.SLOTS.items() if s == slot)
        self._add_kit_jobs([Job(self.catalog.get(self.team_id), model, kit=kit)])

    def check_team_with_claude(self, model: str) -> None:
        """Check kits with Claude…: all the open team's kits made from photos"""
        self._add_kit_jobs([Job(self.catalog.get(self.team_id), model)])

    def _do_kit_job(self, job: Job, step, activity, cancel):
        """checks a kit, or a team's kits, in the progress window's thread"""
        home, cli = settings.home(), self.claude.path

        def run(task, folder):
            Path(folder).mkdir(parents=True, exist_ok=True)
            done = claude_run.run_task(cli, task, folder, on_event=activity, cancel=cancel)
            claude_run.log_run(home, done)
            return done

        ctx = claude_kits.Context(
            makers=makers_folder(), run=run, step=step, cancel=cancel, check_model=job.check_model
        )
        return claude_kits.check_made(job.team, home / "photokits" / str(job.team.id), ctx, job.kit)

    def _kit_team_done(self, job: Job) -> None:
        """a check done: the kits corrected wait for Deploy (the page shows them if it is open)"""
        made = job.result
        game_kits = {k.slot: k for k in self.catalog.kits(job.team.id) if k.slot in photo_team.SLOTS.values()}
        try:
            photo_team.stage_textures(self.staging, job.team.id, job.team.name, made, game_kits)
        except (ftex.FtexError, ValueError, OSError) as e:
            QMessageBox.warning(self, APP_NAME, f"The kits checked for {job.team.name} cannot be used: {e}")
        self._update_changes()
        if self.pages.currentWidget() is self.page and self.team_id == job.team.id:
            self.show_team(job.team.id)

    def _open_team(self, team_id: int) -> None:
        if not self.tree.select_team(team_id):
            self.show_team(team_id)  # the search hides it

    def _kits_progress(self) -> None:
        w = self.kits_window
        finished, total = w.counts()
        working = "working" if w.running() else ("waiting for a usage limit" if w.paused else "finished")
        self.kits_progress_button.setText(f"Checks with Claude: {finished} of {total} ({working})")
        self.kits_progress_button.show()

    # --- fantasy kits ------------------------------------------------------------------------------------------------

    def _choose_teams(self, on: bool, purpose: str) -> None:
        """the check boxes of the list, for the fantasy kits or for the posters: one or the other"""
        if not on and self.tree.purpose != purpose:
            return  # the other one was chosen meanwhile
        if on:
            self.tree.choose(True, purpose)
            other = self.choose_posters_action if purpose == "fantasy" else self.choose_teams_action
            other.setChecked(False)
            self.show_side(True)
            self.sides.setCurrentWidget(self.tree)
        else:
            self.tree.choose(False)

    def _find_fake(self) -> None:
        """the filter of the teams that wear fake kits: they are looked for in the background"""
        asked = self.catalog

        def found(looks: dict) -> None:
            if self.catalog is asked:  # else the game was read again: it is being asked again
                self.tree.set_fake({i for i, look in looks.items() if look.fake})

        def failed(message: str) -> None:
            self.tree.fake_action.setChecked(False)
            QMessageBox.warning(self, APP_NAME, f"The kits of the teams cannot be read: {message}")

        run_in_thread(lambda: _looks(self.game_dir, asked.teams), found, failed)

    def _fantasy_page(self) -> FantasyWindow:
        if self.fantasy_window is None:
            its = Claude(
                self._claude_ready,
                lambda: claude_run.runs(settings.home()),
                self._confirm_claude,
                self._check_fantasy,
            )
            checks = self.settings.fantasy_check, self.settings.fantasy_check_model
            sponsors = Sponsors(
                lambda: self.catalog.teams,
                settings.home() / "fantasy" / "logos",
                self.settings.sponsor_folder or "",
                self.settings.sponsors,
            )
            self.fantasy_window = FantasyWindow(
                self._do_fantasy, self._keep_fantasy, self, claude=its, checks=checks, sponsors=sponsors
            )
            self.fantasy_window.sponsors_chosen.connect(
                lambda folder, use: self._save(sponsor_folder=folder or None, sponsors=use)
            )
            self.fantasy_window.check_chosen.connect(
                lambda on, model: self._save(fantasy_check=on, fantasy_check_model=model)
            )
            self.fantasy_window.open_team.connect(self._open_team)
            self.fantasy_window.begun.connect(lambda: self.tree.choose(False))
            self.fantasy_window.changed.connect(self._fantasy_progress)
            self.fantasy_window.poster_wanted.connect(self._make_posters)
        return self.fantasy_window

    def _show_fantasy_window(self) -> None:
        w = self._fantasy_page()
        w.show()
        w.raise_()

    def make_fantasy_kits(self, team_ids: list[int]) -> None:
        """the page of the fantasy kits, with what these teams wear and what would be made"""
        w = self._fantasy_page()
        if w.running():
            self.statusBar().showMessage("Other fantasy kits are being made: wait for them, or cancel them.")
            self._show_fantasy_window()
            return
        waiting = len(w.ready())
        if waiting and not self._ask(
            f"The fantasy kits made for {_teams(waiting)} are not accepted yet. Drop them and go on with the teams "
            "chosen now?"
        ):
            self._show_fantasy_window()
            return
        teams = [t for i in team_ids if (t := self.catalog.get(i))]
        self._fantasy_asked = asked = object()
        w.look(len(teams))
        self._show_fantasy_window()

        def found(looks: dict) -> None:
            if self._fantasy_asked is asked and w.stage == "looking":  # not cancelled meanwhile
                w.choose(list(looks.values()))

        def failed(message: str) -> None:
            w.reject()
            QMessageBox.warning(self, APP_NAME, f"The kits of the teams cannot be read: {message}")

        run_in_thread(lambda: _looks(self.game_dir, teams), found, failed)

    def _do_fantasy(self, chosen, options, tell, stop):
        """in the thread of the page"""
        return fantasy_job.Job(
            self.game_dir, settings.home() / "fantasy", chosen, options, tell, stop, _workers()
        ).run()

    def _check_fantasy(self, made, options, model, tell, stop):
        """in the thread of the page: Claude looks at the kits made; those it corrects are made again"""
        home, cli = settings.home(), self.claude.path

        def ask(task, folder):
            done = claude_run.run_task(cli, task, folder, cancel=stop.claude)
            claude_run.log_run(home, done)
            return done

        def again(looks):
            return self._do_fantasy(looks, options, tell, stop)

        return check.Check(home / "fantasy", ask, again, tell, stop, model).run(made)

    def _keep_fantasy(self, made: list) -> dict[int, str]:
        """the kits accepted wait for Deploy; the teams whose kits could not be staged, and why"""
        wrong = {}
        for m in made:
            try:
                self.staging.forget_aside(m.look.id)
                choice, home = self._source_choice(m.look.id), settings.home()
                if choice.in_game == kept.SOURCE:  # from before the sets: the next Deploy would lose them
                    kept.adopt(home, m.look.id, self.sources.app[m.look.id])
                accept.stage(self.staging, m, home, choice.chosen)
            except (ftex.FtexError, ValueError, OSError) as e:
                wrong[m.look.id] = str(e)
        self._update_changes()
        if self.pages.currentWidget() is self.page and self.team_id in {m.look.id for m in made}:
            self.show_team(self.team_id)
        self.statusBar().showMessage(f"The new kits of {_teams(len(made) - len(wrong))} wait for Deploy.")
        return wrong

    def _show_corrections(self) -> None:
        def name(team_id: int) -> str:
            team = self.catalog.get(team_id) if self.catalog else None
            return team.name if team else str(team_id)

        CorrectionsDialog(settings.home() / "fantasy", name, self).exec()

    def _make_posters(self, made: dict) -> None:
        """a poster of each league of the new kits, in a folder the user chooses"""
        folder = QFileDialog.getExistingDirectory(self, "Folder for the posters", self.settings.poster_folder or "")
        if not folder:
            return
        button, said, game = self.fantasy_window.poster_button, [], self.game_dir
        kind = self.settings.poster_format
        button.setEnabled(False)
        self.statusBar().showMessage("Making the posters…")

        def done(wrong: int) -> None:
            button.setEnabled(True)
            self.statusBar().showMessage(f"Posters in {folder}")
            if wrong:
                QMessageBox.warning(self, APP_NAME, "\n".join(s for s in said if s.startswith("error")))

        def failed(message: str) -> None:
            button.setEnabled(True)
            self.statusBar().showMessage("The posters were not made.")
            QMessageBox.warning(self, APP_NAME, message)

        run_in_thread(
            lambda: make_poster.make_new(game, made, Path(folder), kind, said.append, _workers()), done, failed
        )

    # --- posters -----------------------------------------------------------------------------------------------------

    def _poster_page(self) -> PosterWindow:
        if self.poster_window is None:
            self.poster_window = PosterWindow(  # no parent: a window as this one, not kept in front of it
                self._do_posters, None, self.settings.poster_folder or "", self.settings.poster_format
            )
            self.poster_window.folder_used.connect(lambda folder: self._save(poster_folder=folder))
            self.poster_window.kind_used.connect(lambda kind: self._save(poster_format=kind))
            self.poster_window.begun.connect(lambda: self.tree.choose(False))
        return self.poster_window

    def _show_poster_window(self) -> None:
        w = self._poster_page()
        w.setWindowState(w.windowState() & ~Qt.WindowMinimized)
        w.show()
        w.raise_()
        w.activateWindow()

    def _look_at_posters(self) -> None:
        """the first time their folder is asked: there may be some made by the command"""
        w = self._poster_page()
        if w.stage == "empty" and w.folder is None:
            w.choose_folder(self)
        if w.stage != "empty" or w.folder:
            self._show_poster_window()

    def _choose_posters_folder(self) -> None:
        w = self._poster_page()
        if w.stage == "running":
            self.statusBar().showMessage(f"Posters are being made in {w.folder}: wait for them, or cancel them.")
        else:
            w.choose_folder(self)

    def make_posters(self, team_ids: list[int]) -> None:
        """the page of the posters, with the teams chosen and how the posters are to be"""
        w = self._poster_page()
        if w.stage == "running":
            self.statusBar().showMessage("Other posters are being made: wait for them, or cancel them.")
        else:
            w.choose(sources.Chosen(self.catalog, team_ids).leagues)
        self._show_poster_window()

    def _do_posters(self, teams, view, out, kind, tell, stop):
        """in the thread of the page"""
        make_poster.make_chosen(self.game_dir, teams, view, out, kind, tell, stop, _workers())

    def _fantasy_progress(self) -> None:
        w = self.fantasy_window
        shown = w.running() or bool(w.ready())
        self.fantasy_progress_action.setEnabled(bool(w.rows))
        self.fantasy_button.setVisible(shown)
        if shown:
            ended, total = w.counts()
            state = f"{ended} of {total}" if w.running() else f"{_teams(len(w.ready()))} to accept"
            self.fantasy_button.setText(f"Fantasy kits: {state}")

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt name)
        w = self.fantasy_window
        if w and w.running():
            question = "Fantasy kits are being made. Close the app and stop them?"
        elif w and w.ready():
            question = f"The fantasy kits made for {_teams(len(w.ready()))} are not accepted yet. Close and drop them?"
        else:
            question = ""
        if question and not self._ask(question):
            event.ignore()
            return
        if question:
            w.stop.set()
        if self.fm_stop:
            if not self._ask("Kits are being exported for Football Manager. Close the app and stop them?"):
                event.ignore()
                return
            self.fm_stop.set()
        posters = self.poster_window
        if posters and posters.stage == "running":
            if not self._ask("Posters are being made. Close the app and stop them?"):
                event.ignore()
                return
            posters.stop.set()
        if posters:
            posters.close()
        super().closeEvent(event)

    def check_limits(self) -> None:
        def show(done: claude_run.Done) -> None:
            text = limits_text(done.limits) if done.limits else "Claude Code did not say them this time."
            QMessageBox.information(self, APP_NAME, f"Your Claude usage limits:\n\n{text}")

        self.run_claude(CHECK_TASK, show)

    def _save(self, **changes) -> None:
        self.settings = dataclasses.replace(self.settings, **changes)
        settings.save(self.settings)
