"""The main window: the team list on the left, the team page on the right. The game folder comes from the command
line or the settings, else the user chooses it; the chosen folder and the kit view are remembered."""

import contextlib
import datetime
import json
import shutil
import re
import threading
import zipfile
from pathlib import Path, PurePath
from types import SimpleNamespace

import pytest
from PIL import Image
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox, QWidget

import flkm
from conftest import build_ftex, buttons_without_tooltip, competition_record, dxt5_block, team_record, wesys
from flkm import claude, claude_kits, claude_run, deploy, export, main_window, pack, settings
from flkm.claude_dialog import ClaudeRunDialog, limits_text
from flkm.claude_kits_window import Job
from flkm.lettering_dialog import LetteringDialog
from flkm.main_window import CHECK_TASK
from fake_claude import RESET_5H, RESET_7D, FakeClaude, use_fake_claude
from flkm.game import ftex, ftex_write, process
from flkm.export_dialog import ExportDialog
from flkm.history_dialog import DeployHistoryDialog
from flkm.import_dialog import ImportDialog
from flkm.logo_import_dialog import LogoImportDialog
from flkm.main_window import MainWindow
from flkm.photo_kit_dialog import SAVED, PhotoKitDialog
from flkm.photokit import models
from flkm.photokit import team as photo_team
from flkm.photokit.maker import makers_folder
from flkm.photokit.team import MadeTeam
from flkm.posters.shirts import View


def fake_game(game):
    sider = game / "SiderAddons"
    (sider / "sider.ini").write_text('cpk.root = ".\\livecpk\\_World"\n', encoding="utf-8")
    pesdb = sider / "livecpk" / "_World" / "common" / "etc" / "pesdb"
    pesdb.mkdir(parents=True)
    teams = [(186, "Bologna FC", "BOL"), (98, "Inter", "INT")]
    (pesdb / "Team.bin").write_bytes(wesys(b"".join(team_record(*t) for t in teams)))
    return game


def make_window(qtbot, **kw):
    w = MainWindow(**kw)
    # closed at the end of the test, when nobody answers the question about the fantasy kits
    qtbot.addWidget(w, before_close_func=lambda w: setattr(w, "fantasy_window", None))
    return w


def test_title_has_name_and_version(qtbot):
    assert make_window(qtbot).windowTitle() == f"FL Kits Manager {flkm.__version__}"


def test_window_is_large_enough_for_the_team_list_and_kits(qtbot):
    w = make_window(qtbot)
    assert w.minimumWidth() >= 1000 and w.minimumHeight() >= 650


def test_without_a_game_folder_the_user_is_asked_to_choose_it(qtbot):
    w = make_window(qtbot)
    assert w.pages.currentWidget() is w.start
    assert w.choose_button.text() == "Choose the game folder…"
    assert w.catalog is None


def test_game_folder_from_the_command_line_is_opened_and_remembered(qtbot, game):
    w = make_window(qtbot, game_dir=fake_game(game))
    assert w.catalog is not None and len(w.catalog.teams) == 2
    assert w.tree.tree.topLevelItemCount() == 1
    assert w.statusBar().currentMessage() == f"2 teams · {game}"
    assert settings.load().game_dir == str(game)


def test_game_folder_from_the_settings(qtbot, game):
    settings.save(settings.Settings(game_dir=str(fake_game(game))))
    assert make_window(qtbot).catalog is not None


def test_a_folder_that_is_not_the_game_is_refused(qtbot, tmp_path, monkeypatch):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: warnings.append(text))
    w = make_window(qtbot, game_dir=tmp_path)
    assert w.catalog is None and w.pages.currentWidget() is w.start
    assert warnings == [f"{tmp_path} is not the SP Football Life 2027 folder: SiderAddons\\sider.ini is missing."]


def test_a_remembered_folder_that_is_gone_is_ignored(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: (_ for _ in ()).throw(AssertionError("no warning")))
    settings.save(settings.Settings(game_dir=str(tmp_path / "gone")))
    assert make_window(qtbot).catalog is None


def test_choosing_the_game_folder(qtbot, game, monkeypatch):
    w = make_window(qtbot)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: "")
    w.choose_button.click()  # cancelled
    assert w.catalog is None
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(fake_game(game)))
    w.game_action.trigger()
    assert w.catalog is not None and w.pages.currentWidget() is w.start  # no team chosen yet


def test_choosing_a_team_shows_its_page(qtbot, game):
    w = make_window(qtbot, game_dir=fake_game(game))
    league = w.tree.tree.topLevelItem(0).child(0).child(0)
    w.tree.tree.setCurrentItem(league.child(0))
    assert w.pages.currentWidget() is w.page
    assert w.page.title.text() == "Bologna FC"
    assert w.page.empty.isVisibleTo(w.page)  # no textures in the fake game


def test_kit_view_is_remembered(qtbot, game):
    w = make_window(qtbot, game_dir=fake_game(game))
    w.page.texture_button.click()
    assert settings.load().view == "texture"
    assert make_window(qtbot).page.view == "texture"


def add_team(game, team):
    """the game changed on disk: one more team in Team.bin"""
    team_bin = game / "SiderAddons" / "livecpk" / "_World" / "common" / "etc" / "pesdb" / "Team.bin"
    teams = [(186, "Bologna FC", "BOL"), (98, "Inter", "INT"), team]
    team_bin.write_bytes(wesys(b"".join(team_record(*t) for t in teams)))


def test_reload_is_possible_only_with_a_game_open(qtbot, game):
    w = make_window(qtbot)
    assert not w.reload_action.isEnabled()
    assert w.reload_action.shortcut().toString() == "F5"
    w.open_game(fake_game(game))
    assert w.reload_action.isEnabled()


def test_reload_reads_the_game_again(qtbot, game):
    w = make_window(qtbot, game_dir=fake_game(game))
    add_team(game, (73947, "Aalborg Boldspilklub", "AAL"))
    w.reload_action.trigger()
    assert len(w.catalog.teams) == 3 and w.statusBar().currentMessage() == f"3 teams · {game}"
    assert w.pages.currentWidget() is w.start  # no team was open


def test_reload_keeps_the_open_team_and_the_search(qtbot, game):
    w = make_window(qtbot, game_dir=fake_game(game))
    w.tree.search.setText("inter")
    w.tree.select_team(98)
    add_team(game, (73947, "Aalborg Boldspilklub", "AAL"))
    w.reload_action.trigger()
    assert w.tree.search.text() == "inter"
    assert w.pages.currentWidget() is w.page and w.page.title.text() == "Inter"
    assert w.tree.tree.currentItem().text(0) == "Inter"


def test_reload_shows_the_open_team_even_when_the_search_hides_it(qtbot, game):
    w = make_window(qtbot, game_dir=fake_game(game))
    w.tree.select_team(98)
    w.tree.search.setText("bologna")
    w.reload_action.trigger()
    assert w.pages.currentWidget() is w.page and w.page.title.text() == "Inter"


def test_reload_when_the_open_team_is_gone(qtbot, game):
    w = make_window(qtbot, game_dir=fake_game(game))
    add_team(game, (73947, "Aalborg Boldspilklub", "AAL"))
    w.reload_action.trigger()
    w.tree.select_team(73947)
    fake_game_teams_only_two(game)
    w.reload_action.trigger()
    assert w.pages.currentWidget() is w.start


def fake_game_teams_only_two(game):
    team_bin = game / "SiderAddons" / "livecpk" / "_World" / "common" / "etc" / "pesdb" / "Team.bin"
    team_bin.write_bytes(wesys(b"".join(team_record(*t) for t in [(186, "Bologna FC", "BOL"), (98, "Inter", "INT")])))


@pytest.fixture
def app_font(qapp):
    """the application font as it was: changing the text size must not leak into other tests"""
    original = QApplication.font()
    yield original
    QApplication.setFont(original)


def test_larger_and_smaller_text(qtbot, app_font):
    w = make_window(qtbot)
    start = QApplication.font().pointSize()
    w.larger_text_action.trigger()
    w.larger_text_action.trigger()
    assert QApplication.font().pointSize() == start + 2
    assert settings.load().font_size == start + 2
    w.smaller_text_action.trigger()
    assert QApplication.font().pointSize() == start + 1
    assert settings.load().font_size == start + 1


def test_default_text_size(qtbot, app_font):
    w = make_window(qtbot)
    start = QApplication.font().pointSize()
    w.larger_text_action.trigger()
    w.default_text_action.trigger()
    assert QApplication.font().pointSize() == start
    assert settings.load().font_size is None


def test_text_size_has_limits(qtbot, app_font):
    settings.save(settings.Settings(font_size=settings.FONT_SIZES[-1]))
    w = make_window(qtbot)
    w.larger_text_action.trigger()
    assert QApplication.font().pointSize() == settings.FONT_SIZES[-1]
    settings.save(settings.Settings(font_size=settings.FONT_SIZES[0]))
    w = make_window(qtbot)
    w.smaller_text_action.trigger()
    assert QApplication.font().pointSize() == settings.FONT_SIZES[0]


def test_remembered_text_size_is_used_at_start(qtbot, app_font):
    settings.save(settings.Settings(font_size=17))
    make_window(qtbot)
    assert QApplication.font().pointSize() == 17


def test_text_size_shortcuts(qtbot, app_font):
    w = make_window(qtbot)
    assert w.larger_text_action.shortcut().toString() == "Ctrl++"
    assert w.smaller_text_action.shortcut().toString() == "Ctrl+-"
    assert w.default_text_action.shortcut().toString() == "Ctrl+0"


# --- Replace, Deploy, Undo -------------------------------------------------------------------------------------------

TEX = "Asset/model/character/uniform/texture/#windx11/"
OLD, NEW = build_ftex(4, 4, 4, [dxt5_block(0xF800)]), build_ftex(4, 4, 4, [dxt5_block(0x001F)])
NEWER = build_ftex(4, 4, 4, [dxt5_block(0x07E0)])


def kit_game(game):
    """the fake game with Bologna's home kit in the livecpk root"""
    fake_game(game)
    textures = game / "SiderAddons" / "livecpk" / "_World" / TEX
    textures.mkdir(parents=True)
    (textures / "u0186p1.ftex").write_bytes(OLD)
    return game


def new_texture(tmp_path, data=NEW):
    p = tmp_path / "home.ftex"
    p.write_bytes(data)
    return p


class Dialogs:
    """answers the window's questions and records its messages"""

    def __init__(self, monkeypatch):
        self.answers, self.asked, self.warnings, self.infos = [], [], [], []
        self.file = ""
        monkeypatch.setattr(QMessageBox, "question", self._question)
        monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: self.warnings.append(text))
        monkeypatch.setattr(QMessageBox, "information", lambda parent, title, text: self.infos.append(text))
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (self.file, ""))

    def _question(self, parent, title, text, *a, **k):
        self.asked.append(text)
        return QMessageBox.Yes if (self.answers.pop(0) if self.answers else True) else QMessageBox.No


@pytest.fixture
def dialogs(monkeypatch):
    return Dialogs(monkeypatch)


@pytest.fixture
def closed_game(monkeypatch):
    state = {"running": False}
    monkeypatch.setattr(process, "game_running", lambda: state["running"])
    return state


def bologna(qtbot, game):
    w = make_window(qtbot, game_dir=kit_game(game))
    w.tree.select_team(186)
    return w


def app_texture(game):
    return game / "SiderAddons" / "livecpk" / "FLKitsManager" / TEX / "u0186p1.ftex"


def test_changes_menu_without_a_game(qtbot):
    w = make_window(qtbot)
    actions = (w.deploy_action, w.discard_action, w.undo_action, w.relink_action)
    assert [a.isEnabled() for a in actions] == [False] * 4
    assert w.deploy_action.shortcut().toString() == "Ctrl+D"


def test_replace_a_kit_waits_for_deploy(qtbot, game, tmp_path, dialogs):
    w = bologna(qtbot, game)
    assert not w.deploy_action.isEnabled() and not w.pending_label.isVisibleTo(w)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    card = w.page.cards[0]
    assert card.pending and card.source.text() == "New kit, not deployed yet: home.ftex"
    assert card.source.toolTip() == str(tmp_path / "home.ftex")
    assert w.deploy_action.isEnabled() and w.discard_action.isEnabled()
    assert w.pending_label.isVisibleTo(w) and w.pending_label.text() == "1 kit waiting for Deploy"
    assert not app_texture(game).exists()  # nothing written to the game yet
    assert len(make_window(qtbot).staging.changes) == 1  # kept when the app is closed


def test_replace_with_a_png_keeps_the_header_of_the_kit_it_replaces(qtbot, game, tmp_path, dialogs):
    w = bologna(qtbot, game)
    old = w.catalog.kits(186)[0].texture().data[:0x40]
    src = tmp_path / "home.png"
    Image.new("RGBA", (256, 256), (0, 0, 255, 255)).save(src)
    dialogs.file = str(src)
    w.page.cards[0].replace_button.click()
    data = w.staging.path(w.staging.changes[0]).read_bytes()
    assert data[0x10 + 1 : 0x40] == old[0x10 + 1 :] and ftex.parse(data).width == 256
    assert w.page.cards[0].source.text() == "New kit, not deployed yet: home.png"


def test_replace_with_an_image_that_is_not_a_kit(qtbot, game, tmp_path, dialogs):
    w = bologna(qtbot, game)
    src = tmp_path / "small.png"
    Image.new("RGBA", (64, 64)).save(src)
    dialogs.file = str(src)
    w.page.cards[0].replace_button.click()
    assert w.staging.changes == [] and "256, 512, 1024, 2048 or 4096" in dialogs.warnings[0]


def test_replace_cancelled(qtbot, game, dialogs):
    w = bologna(qtbot, game)
    w.page.cards[0].replace_button.click()
    assert not w.page.cards[0].pending and w.staging.changes == []


def test_replace_with_a_file_that_is_not_a_texture(qtbot, game, tmp_path, dialogs):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path, b"nope"))
    w.page.cards[0].replace_button.click()
    assert w.staging.changes == [] and dialogs.warnings[0].startswith(
        f"{tmp_path / 'home.ftex'} cannot be used for this kit"
    )


def buttons(w):
    """slot -> the button of each card about Deploy and the game"""
    out = {}
    for c in w.page.cards:
        shown = [b for b in (c.discard_button, c.add_button, c.active_box) if b.isVisibleTo(w)]
        text = ", ".join(b.text() + ("" if b.isEnabled() else " (fixed)") for b in shown)
        out[c.kit.slot] = ("" if c.active_box.isChecked() or not c.active_box.isVisibleTo(w) else "not ") + text
    return out


def test_a_kit_removed_from_deploy_stays_to_be_added_again(qtbot, game, tmp_path, dialogs):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    assert buttons(w) == {"p1": "Remove from deploy"}
    w.page.cards[0].discard_button.click()
    assert not w.page.cards[0].pending and w.staging.changes == [] and not w.deploy_action.isEnabled()
    assert buttons(w) == {"p1": "Add to deploy"}
    assert w.page.cards[0].source.text() == "New kit, not in deploy: home.ftex"
    w = make_window(qtbot, game_dir=game)  # also after the app was closed
    w.tree.select_team(186)
    w.page.cards[0].add_button.click()
    assert buttons(w) == {"p1": "Remove from deploy"} and w.deploy_action.isEnabled()
    assert w.staging.texture_path(w.staging.changes[0]).read_bytes() == NEW
    w.page.cards[0].discard_button.click()
    box = w.page.cards[0].version_box
    box.activated.emit(box.findData("current kit"))  # the game's again on the page
    assert buttons(w) == {"p1": "Active in game (fixed)"}
    assert not w.page.cards[0].version_row.isVisibleTo(w)


def test_discard_all_changes_asks_first(qtbot, game, tmp_path, dialogs):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    dialogs.answers = [False]
    w.discard_action.trigger()
    assert len(w.staging.changes) == 1
    w.discard_action.trigger()
    assert w.staging.changes == [] and not w.page.cards[0].pending
    assert dialogs.asked[0] == "Discard 1 kit waiting for Deploy?"


def test_deploy_installs_the_kits_and_reads_the_game_again(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    w.deploy_action.trigger()
    assert dialogs.asked[0].startswith("Install 1 kit in the game?\n\nBologna FC: Home\n")
    assert app_texture(game).read_bytes() == NEW
    assert w.staging.changes == [] and not w.deploy_action.isEnabled() and w.undo_action.isEnabled()
    card = w.page.cards[0]
    assert not card.pending and "FLKitsManager" in w.page.folder_label.text()  # the page shows the installed kit
    assert w.statusBar().currentMessage() == "Deployed 1 kit. Restart the game to see it."


def test_deploy_of_several_kits(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    w.staging.add(186, "Bologna FC", "p1", new_texture(tmp_path))
    w.staging.add(5, "New Club", "p1", new_texture(tmp_path))
    w._update_changes()
    w.deploy_action.trigger()
    assert w.statusBar().currentMessage() == "Deployed 2 kits. Restart the game to see them."


def test_deploy_cancelled(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    dialogs.answers = [False]
    w.deploy_action.trigger()
    assert not app_texture(game).exists() and len(w.staging.changes) == 1


def test_deploy_while_the_game_runs_asks_the_user(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    closed_game["running"] = True
    dialogs.answers = [True, False]  # install: yes; with the game running: no
    w.deploy_action.trigger()
    assert dialogs.asked[1].startswith("SP Football Life 2027 is running.") and "Go on anyway?" in dialogs.asked[1]
    assert not app_texture(game).exists() and len(w.staging.changes) == 1 and dialogs.warnings == []
    w.deploy_action.trigger()  # yes and yes
    assert app_texture(game).read_bytes() == NEW and w.staging.changes == []


def test_a_file_the_running_game_keeps_open_says_to_close_it(qtbot, game, tmp_path, dialogs, closed_game, monkeypatch):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    closed_game["running"] = True

    def in_use(*a, **k):
        if not k["anyway"]:
            raise deploy.GameRunning("SP Football Life 2027 is running.")
        raise OSError(22, "Invalid argument")

    monkeypatch.setattr(deploy, "deploy", in_use)
    w.deploy_action.trigger()
    assert dialogs.warnings == [
        "Deploy failed: Invalid argument\n\nThe game may be using the file: close it and try again."
    ]


def test_deploy_when_the_game_state_is_unknown_asks_the_user(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    closed_game["running"] = None
    dialogs.answers = [True, False]  # install: yes; is the game closed: no
    w.deploy_action.trigger()
    assert dialogs.asked[1].startswith("Cannot tell whether SP Football Life 2027 is running.")
    assert not app_texture(game).exists()
    w.deploy_action.trigger()  # yes and yes
    assert app_texture(game).read_bytes() == NEW


def test_undo_last_deploy(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    w.deploy_action.trigger()
    dialogs.answers = [False]
    w.undo_action.trigger()
    assert app_texture(game).exists()
    w.undo_action.trigger()
    assert dialogs.asked[-1] == "Undo the last deploy (1 kit)? The files it changed are put back as they were."
    assert not app_texture(game).exists() and not w.undo_action.isEnabled()
    assert "_World" in w.page.folder_label.text()
    assert w.statusBar().currentMessage() == "Last deploy undone. Restart the game to see the change."


def deploy_textures(w, tmp_path, *datas):
    """one deploy of Bologna's home kit per texture given; returns the deploys, oldest first"""
    for data in datas:
        w.staging.add(186, "Bologna FC", "p1", new_texture(tmp_path, data))
        w._update_changes()
        w.deploy_action.trigger()
    return list(reversed(deploy.history(settings.home())))


def test_undo_asks_before_putting_back_a_file_another_tool_changed(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    deploy_textures(w, tmp_path, NEW)
    app_texture(game).write_bytes(b"edited")
    dialogs.answers = [True, False]  # undo: yes; put back the changed file: no
    w.undo_action.trigger()
    assert dialogs.asked[-1].startswith("These files changed after the deploy")
    assert "livecpk/FLKitsManager/" in dialogs.asked[-1] and app_texture(game).read_bytes() == b"edited"
    w.undo_action.trigger()  # yes and yes
    assert not app_texture(game).exists()


def test_deploy_history_opens_with_every_deploy(qtbot, game, tmp_path, dialogs, closed_game, monkeypatch):
    w = bologna(qtbot, game)
    assert not w.history_action.isEnabled()
    deploy_textures(w, tmp_path, NEW)
    shown = []
    monkeypatch.setattr(DeployHistoryDialog, "exec", lambda d: shown.append(d.tree.topLevelItemCount()))
    w.history_action.trigger()
    assert shown == [1] and w.history_action.isEnabled()


def test_go_back_to_before_a_deploy(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    first, second = deploy_textures(w, tmp_path, NEW, NEWER)
    dialogs.answers = [False]
    assert not w.go_back(first.id)
    assert dialogs.asked[-1].startswith("Undo these 2 deploys, newest first?\n\n")
    assert "Bologna FC: Home" in dialogs.asked[-1] and app_texture(game).read_bytes() == NEWER
    assert w.go_back(first.id)
    assert not app_texture(game).exists() and not w.undo_action.isEnabled()
    assert w.statusBar().currentMessage() == "2 deploys undone. Restart the game to see the change."


def test_go_back_one_deploy(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    first, second = deploy_textures(w, tmp_path, NEW, NEWER)
    assert w.go_back(second.id) and app_texture(game).read_bytes() == NEW
    assert dialogs.asked[-1].startswith("Undo this deploy?")
    assert w.statusBar().currentMessage() == "Deploy undone. Restart the game to see the change."


def test_go_back_while_the_game_runs(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    (first,) = deploy_textures(w, tmp_path, NEW)
    closed_game["running"] = True
    dialogs.answers = [True, False]  # undo: yes; with the game running: no
    assert not w.go_back(first.id) and app_texture(game).read_bytes() == NEW
    assert w.go_back(first.id) and not app_texture(game).exists()


def test_go_back_without_a_game(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    (first,) = deploy_textures(w, tmp_path, NEW)
    w.game_dir = None
    w._update_changes()
    assert w.history_action.isEnabled() and not w.go_back(first.id)
    assert dialogs.warnings == ["Choose the game folder first."]


def test_reapply_an_undone_deploy(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    (first,) = deploy_textures(w, tmp_path, NEW)
    assert not w.reapply_deploy(first.id)  # still installed
    assert dialogs.warnings == ["Re-apply failed: That deploy is still installed: undo it first."]
    w.undo_action.trigger()
    assert w.reapply_deploy(first.id)
    assert w.page.cards[0].pending and w.deploy_action.isEnabled()
    assert w.statusBar().currentMessage() == "1 kit waiting for Deploy again."


def test_clear_history(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    first, second = deploy_textures(w, tmp_path, NEW, NEWER)
    dialogs.answers = [False]
    assert not w.clear_deploys({second.id})
    assert dialogs.asked[-1].startswith("Delete these 2 deploys from the history?")
    assert w.clear_deploys({second.id})
    assert deploy.history(settings.home()) == [] and not w.undo_action.isEnabled()
    assert not w.history_action.isEnabled() and app_texture(game).read_bytes() == NEWER
    assert w.statusBar().currentMessage() == "2 deploys deleted from the history."


def test_clear_one_undone_deploy(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    first, second = deploy_textures(w, tmp_path, NEW, NEWER)
    w.undo_action.trigger()
    assert w.clear_deploys({second.id}) and dialogs.asked[-1].startswith("Delete this deploy")
    assert w.statusBar().currentMessage() == "1 deploy deleted from the history."


def test_links_lost_after_a_mod_studio_build_are_shown_and_reapplied(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    assert not w.links_banner.isVisibleTo(w)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    w.deploy_action.trigger()
    ini = game / "SiderAddons" / "sider.ini"
    ini.write_text('cpk.root = ".\\livecpk\\_World"\n', encoding="utf-8")  # rewritten by another tool
    w.reload_action.trigger()
    assert w.links_banner.isVisibleTo(w) and "sider.ini" in w.links_text.text()
    w.relink_button.click()
    assert not w.links_banner.isVisibleTo(w) and "FLKitsManager" in ini.read_text(encoding="utf-8")


def test_the_users_own_map_is_read_again_and_used(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    folder = game / "SiderAddons" / "content" / "kits" / "FLKitsManager" / "186 Bologna FC"
    (folder / "p1").mkdir(parents=True)
    (folder / "source.txt").write_text("fan\\Bologna", encoding="utf-8")
    w.reload_action.trigger()
    assert w.links_banner.isVisibleTo(w) and "1 team " in w.links_text.text()
    assert w.sources.now_folder(186) == "fan\\Bologna"
    w.use_map_button.click()
    assert not w.links_banner.isVisibleTo(w) and w.team_id == 186
    assert w.sources.now_folder(186) is None  # what map.txt says, not the app's folder
    assert w.statusBar().currentMessage().startswith("map.txt read again")
    w.reload_action.trigger()
    assert not w.links_banner.isVisibleTo(w)  # remembered
    dialogs.answers = [False]
    w.relink_action.trigger()
    assert "1 team" in dialogs.asked[-1] and deploy.set_aside(game) == 1
    w.relink_action.trigger()
    assert deploy.set_aside(game) == 0 and w.sources.now_folder(186) == "fan\\Bologna"


def test_a_map_that_cannot_be_taken_leaves_the_bar(qtbot, game, dialogs, closed_game, monkeypatch):
    w = bologna(qtbot, game)
    (game / "SiderAddons" / "content" / "kits" / "FLKitsManager" / "186 Bologna FC").mkdir(parents=True)
    w.reload_action.trigger()

    def broken(*a, **k):
        raise PermissionError("access denied")

    monkeypatch.setattr(deploy, "use_map", broken)
    w.use_map_button.click()
    assert dialogs.warnings[0].startswith("Reload map.txt failed: Windows does not let") and w.links_banner.isVisibleTo(
        w
    )


def test_only_sider_ini_lost_leaves_no_map_to_read_again(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    deploy_textures(w, tmp_path, NEW)
    (game / "SiderAddons" / "sider.ini").write_text('cpk.root = ".\\livecpk\\_World"\n', encoding="utf-8")
    w.reload_action.trigger()
    assert w.relink_button.isVisibleTo(w) and not w.use_map_button.isVisibleTo(w)


def test_undo_and_reapply_while_the_game_runs_ask_the_user(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    w.deploy_action.trigger()
    closed_game["running"] = True
    dialogs.answers = [True, False, False]  # undo: yes, with the game running: no; the links with it running: no
    w.undo_action.trigger()
    w.relink_action.trigger()
    assert app_texture(game).read_bytes() == NEW and len(deploy.history(settings.home())) == 1
    assert sum("Go on anyway?" in q for q in dialogs.asked) == 2
    w.undo_action.trigger()  # yes and yes
    assert not app_texture(game).exists() and dialogs.warnings == []


@pytest.mark.parametrize(
    "error, said",
    [
        (OSError("disk full"), "Deploy failed: disk full"),
        (deploy.DeployError("Bologna FC: the kit folder is gone."), "Bologna FC: the kit folder is gone."),
    ],
)
def test_an_error_while_deploying_is_shown(qtbot, game, tmp_path, dialogs, closed_game, monkeypatch, error, said):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()

    def broken(*a, **k):
        raise error

    monkeypatch.setattr(deploy, "deploy", broken)
    w.deploy_action.trigger()
    assert dialogs.warnings == [said]


def test_a_file_that_cannot_be_written_is_named_with_what_to_do(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    ini = game / "SiderAddons" / "sider.ini"
    ini.chmod(0o444)
    try:
        w.deploy_action.trigger()
    finally:
        ini.chmod(0o666)
    said = dialogs.warnings[0]
    assert said.startswith(f"Deploy failed: Windows does not let the app write {ini}.")
    assert "Run as administrator" in said and "read-only" in said
    assert not app_texture(game).exists() and len(w.staging.changes) == 1  # as before, and it still waits


def test_a_write_refused_without_a_name_is_told_too(qtbot, game, dialogs, closed_game):
    w = bologna(qtbot, game)

    def refused(anyway):
        raise PermissionError("access denied")

    assert w._game_op("Undo", refused) is None
    assert dialogs.warnings[0].startswith("Undo failed: Windows does not let the app write in the game folder.")


# --- importing kit packs ---------------------------------------------------------------------------------------------


def make_pack(root, colour=NEW):
    """a pack with Bologna's home and third kits and a club the game does not have"""
    base = root / "Serie A Kitpack"
    for team, slots in (("Bologna", ("p1", "p3")), ("Zalgiris", ("p1",))):
        for slot in slots:
            folder = base / team / slot
            folder.mkdir(parents=True)
            (folder / "config.txt").write_text(f"KitFile=k{slot}\n", encoding="utf-8")
            (folder / f"k{slot}.ftex").write_bytes(colour)
    (base / "map.txt").write_text('186, "Bologna"\n', encoding="utf-8")
    return base


@pytest.fixture
def accept_import(monkeypatch):
    """the import dialog is accepted as it opens (with its ticked rows)"""
    seen = []

    def exec_(dialog):
        seen.append(dialog)
        return QDialog.Accepted

    monkeypatch.setattr(ImportDialog, "exec", exec_)
    return seen


def test_import_actions_need_a_game(qtbot, game):
    w = make_window(qtbot)
    assert not w.import_folder_action.isEnabled() and not w.import_zip_action.isEnabled()
    w.open_game(kit_game(game))
    assert w.import_folder_action.isEnabled() and w.import_zip_action.isEnabled()


def test_import_a_pack_folder(qtbot, game, tmp_path, dialogs, accept_import, monkeypatch):
    w = bologna(qtbot, game)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(make_pack(tmp_path)))
    w.import_folder_action.trigger()
    [dialog] = accept_import
    assert dialog.windowTitle() == "Import kits from Serie A Kitpack"
    assert [(m.pack_team.name, m.team.id if m.team else None) for m in dialog.matches] == [
        ("Bologna", 186),
        ("Zalgiris", None),
    ]
    assert [(c.team_id, c.slot, c.kind) for c in w.staging.changes] == [(186, "p1", "kit"), (186, "p3", "kit")]
    assert [(c.name.text(), c.pending) for c in w.page.cards] == [("Home · new", True), ("Third · new", True)]
    assert w.page.cards[0].source.text() == "New kit from Serie A Kitpack, not deployed yet"
    assert w.page.cards[0].source.toolTip() == "Serie A Kitpack: Serie A Kitpack/Bologna"
    assert w.statusBar().currentMessage() == "2 kits from Serie A Kitpack waiting for Deploy."


def test_imported_kits_are_deployed_as_a_kitserver_folder(qtbot, game, tmp_path, dialogs, accept_import, closed_game):
    w = bologna(qtbot, game)
    w.import_pack(make_pack(tmp_path))
    w.deploy_action.trigger()
    assert dialogs.asked[-1].startswith("Install 2 kits in the game?\n\nBologna FC: Home (whole kit)\n")
    folder = game / "SiderAddons" / "content" / "kits" / "FLKitsManager" / "186 Bologna FC"
    assert (folder / "p3" / "kp3.ftex").read_bytes() == NEW
    assert [c.kit.source for c in w.page.cards] == ["kitserver: FLKitsManager\\186 Bologna FC"] * 2


def test_import_with_no_team_open(qtbot, game, tmp_path, dialogs, accept_import):
    w = make_window(qtbot, game_dir=kit_game(game))
    w.import_pack(make_pack(tmp_path))
    assert len(w.staging.changes) == 2 and w.pages.currentWidget() is w.start


def test_import_a_zip(qtbot, game, tmp_path, dialogs, accept_import):
    w = bologna(qtbot, game)
    base = make_pack(tmp_path / "src")
    z = tmp_path / "pack.zip"
    with zipfile.ZipFile(z, "w") as f:
        for p in base.rglob("*"):
            f.write(p, p.relative_to(base.parent).as_posix())
    dialogs.file = str(z)
    w.import_zip_action.trigger()
    assert len(w.staging.changes) == 2 and w.staging.changes[0].source == "pack.zip: Serie A Kitpack/Bologna"


def test_import_cancelled(qtbot, game, tmp_path, dialogs, accept_import, monkeypatch):
    w = bologna(qtbot, game)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: "")
    w.import_folder_action.trigger()
    w.import_zip_action.trigger()  # dialogs.file is ""
    assert accept_import == []
    monkeypatch.setattr(ImportDialog, "exec", lambda d: QDialog.Rejected)
    w.import_pack(make_pack(tmp_path))
    assert w.staging.changes == []


def test_import_of_something_that_is_not_a_pack(qtbot, game, tmp_path, dialogs, accept_import):
    w = bologna(qtbot, game)
    (tmp_path / "empty").mkdir()
    w.import_pack(tmp_path / "empty")
    assert dialogs.infos == ["No kitserver team folders (with kit folders like p1, g1) or logos found in empty."]
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"nope")
    w.import_pack(bad)
    assert dialogs.warnings[0].startswith(f"{bad} cannot be read as a zip")
    assert accept_import == []


def test_kits_that_cannot_be_added_are_listed(qtbot, game, tmp_path, dialogs, accept_import):
    w = bologna(qtbot, game)
    base = make_pack(tmp_path)
    (base / "Bologna" / "p3" / "kp3.ftex").write_bytes(b"not a texture")
    w.import_pack(base)
    assert [c.slot for c in w.staging.changes] == ["p1"]
    assert dialogs.warnings[0].startswith("Some kits were not added:\nSerie A Kitpack/Bologna p3: ")


def test_only_the_leagues_ticked_are_imported(qtbot, game, tmp_path, dialogs, monkeypatch):
    base = tmp_path / "World"
    for league, name in (("Serie A", "Bologna"), ("Serie D", "Zalgiris")):
        make_pack(tmp_path / league)
        shutil.move(tmp_path / league / "Serie A Kitpack" / name, base / "Italy" / league / name)
    seen = []

    def choose(dialog):
        seen.append(dialog.chosen())
        dialog.groups["Italy", "Serie A"].setCheckState(0, Qt.Checked)
        return QDialog.Accepted

    monkeypatch.setattr(ImportDialog, "exec", choose)
    w = bologna(qtbot, game)
    w.import_pack(base)
    assert seen == [[]] and [(c.team_id, c.slot) for c in w.staging.changes] == [(186, "p1"), (186, "p3")]


def test_an_import_can_be_cancelled_while_it_goes(qtbot, game, tmp_path, dialogs, accept_import, monkeypatch):
    w = bologna(qtbot, game)
    add = w.staging.add_kit

    def one(*args):
        w.busy.cancel()
        return add(*args)

    monkeypatch.setattr(w.staging, "add_kit", one)
    w.import_pack(make_pack(tmp_path))
    assert [c.slot for c in w.staging.changes] == ["p1"]  # the one begun stays
    assert "1 kit from" in w.statusBar().currentMessage()


def test_a_pack_no_longer_wanted_while_it_is_read(qtbot, game, tmp_path, dialogs, accept_import, monkeypatch):
    w = bologna(qtbot, game)
    read = pack.open_pack
    monkeypatch.setattr(main_window.pack, "open_pack", lambda source: (w.busy.cancel(), read(source))[1])
    w.import_pack(make_pack(tmp_path))
    assert accept_import == [] and w.staging.changes == []


def test_kits_that_do_not_fit_on_the_disk(qtbot, game, tmp_path, dialogs, accept_import, monkeypatch):
    w = bologna(qtbot, game)
    monkeypatch.setattr(shutil, "disk_usage", lambda folder: SimpleNamespace(free=100))
    w.import_pack(make_pack(tmp_path))
    assert w.staging.changes == [] and "not enough room" in dialogs.warnings[0]


def test_quit_action_closes_the_window(qtbot):
    w = make_window(qtbot)
    w.show()
    w.quit_action.trigger()
    assert not w.isVisible()


def test_window_module_names_the_app():
    assert main_window.APP_NAME == "FL Kits Manager"


# --- crests ----------------------------------------------------------------------------------------------------------

FLAG = "common/render/symbol/flag/"


def crest_game(game):
    """the kit game with Bologna's crest (256 px) in the livecpk root"""
    kit_game(game)
    flag = game / "SiderAddons" / "livecpk" / "_World" / FLAG
    flag.mkdir(parents=True)
    Image.new("RGBA", (256, 256), (200, 0, 0, 255)).save(flag / "e_000186_r_l.png")
    return game


def test_the_team_page_shows_the_crest_the_game_uses(qtbot, game):
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    assert not w.page.crest.pixmap().isNull()
    assert w.page.crest_source.text() == "e_000186_r_l.png"
    w.tree.select_team(98)
    assert w.page.crest.text() == "No crest" and w.page.crest_source.text() == "No crest in the game files"


def test_replace_the_crest_waits_for_deploy_then_deploy_installs_it(qtbot, game, tmp_path, dialogs, closed_game):
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    src = tmp_path / "bologna.png"
    Image.new("RGBA", (300, 300), (0, 0, 200, 255)).save(src)
    dialogs.file = str(src)
    w.page.replace_crest_button.click()
    assert w.page.crest_source.text() == "New crest, not deployed yet: bologna.png"
    assert w.page.crest_source.toolTip() == str(src) and w.page.keep_crest_button.isVisibleTo(w.page)
    assert w.pending_label.text() == "1 logo waiting for Deploy" and w.page.cards[0].kit.slot == "p1"
    w.deploy_action.trigger()
    assert "Bologna FC: Crest" in dialogs.asked[-1] and "Install 1 logo in the game?" in dialogs.asked[-1]
    app = game / "SiderAddons" / "livecpk" / "FLKitsManager" / FLAG
    assert sorted(p.name for p in app.iterdir()) == ["e_000186_r.png", "e_000186_r_l.png", "e_000186_r_ll.png"]
    assert w.statusBar().currentMessage() == "Deployed 1 logo. Restart the game to see it."
    assert w.page.crest_source.text() == "e_000186_r_ll.png"
    dialogs.answers = [False]
    w.undo_action.trigger()
    assert dialogs.asked[-1] == "Undo the last deploy (1 logo)? The files it changed are put back as they were."


def test_kits_and_logos_waiting_are_counted_apart(qtbot, game, tmp_path, dialogs):
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    src = tmp_path / "bologna.png"
    Image.new("RGBA", (64, 64)).save(src)
    dialogs.file = str(src)
    w.page.replace_crest_button.click()
    assert w.pending_label.text() == "1 kit and 1 logo waiting for Deploy"
    dialogs.answers = [False]
    w.discard_action.trigger()
    assert dialogs.asked[-1] == "Discard 1 kit and 1 logo waiting for Deploy?"


def two_crests_game(game):
    """the kit game where Bologna has no plain crest, only a dark and a white one"""
    flag = crest_game(game) / "SiderAddons" / "livecpk" / "_World" / FLAG
    (flag / "e_000186_r_l.png").unlink()
    Image.new("RGBA", (256, 256), (0, 0, 0, 255)).save(flag / "e_000186_r_b_l.png")
    Image.new("RGBA", (256, 256), (255, 255, 255, 255)).save(flag / "e_000186_r_w_l.png")
    return game


def test_a_crest_with_a_dark_and_a_white_version_is_shown_and_replaced(qtbot, game, tmp_path, dialogs, closed_game):
    w = make_window(qtbot, game_dir=two_crests_game(game))
    w.tree.select_team(186)
    assert w.page.crest_source.text() == "e_000186_r_b_l.png, e_000186_r_w_l.png"
    assert all(label.isVisibleTo(w.page) for label in w.page.crest_variants.values())
    src = tmp_path / "bologna.png"
    Image.new("RGBA", (300, 300), (0, 0, 200, 255)).save(src)
    dialogs.file = str(src)
    w.page.replace_crest_button.click()
    assert not any(label.isVisibleTo(w.page) for label in w.page.crest_variants.values())  # one picture for all
    w.deploy_action.trigger()
    app = game / "SiderAddons" / "livecpk" / "FLKitsManager" / FLAG
    assert sorted(p.name for p in app.iterdir()) == sorted(
        f"e_000186_r{v}{size}.png" for v in ("", "_b", "_w") for size in ("", "_l", "_ll")
    )


def test_a_crest_imported_from_a_pack_replaces_both_versions(
    qtbot, game, tmp_path, dialogs, accept_import, accept_logos
):
    w = make_window(qtbot, game_dir=two_crests_game(game))
    w.import_pack(put_logos(make_pack(tmp_path)))
    crest = w.staging.logo("crest", 186)
    assert len(w.staging.logo_files(crest)) == 9


def test_keep_the_current_crest(qtbot, game, tmp_path, dialogs):
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    src = tmp_path / "bologna.png"
    Image.new("RGBA", (64, 64)).save(src)
    dialogs.file = str(src)
    w.page.replace_crest_button.click()
    w.page.keep_crest_button.click()
    assert w.staging.changes == [] and w.page.crest_source.text() == "e_000186_r_l.png"


def test_replace_crest_cancelled_or_with_a_file_that_is_not_a_picture(qtbot, game, tmp_path, dialogs):
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    w.page.replace_crest_button.click()
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"nope")
    dialogs.file = str(bad)
    w.page.replace_crest_button.click()
    assert w.staging.changes == [] and "bad.png cannot be read as a picture" in dialogs.warnings[0]


# --- competition logos -----------------------------------------------------------------------------------------------

EMB = "common/render/symbol/emblemLc/"


def comp_game(game):
    """the crest game with the Coppa Italia (16) and its normal logo (256 px) in the livecpk root"""
    crest_game(game)
    root = game / "SiderAddons" / "livecpk" / "_World"
    (root / "common/etc/pesdb/Competition.bin").write_bytes(wesys(competition_record(16, "ITALY_D1_CUP")))
    (root / EMB).mkdir(parents=True)
    Image.new("RGBA", (256, 256), (0, 160, 0, 255)).save(root / EMB / "emb_0016_l.png")
    return game


def coppa(qtbot, game):
    w = make_window(qtbot, game_dir=comp_game(game))
    w.sides.setCurrentWidget(w.comp_tree)
    assert w.comp_tree.select(16)
    return w


def test_teams_and_competitions_tabs(qtbot, game):
    w = make_window(qtbot, game_dir=comp_game(game))
    assert [w.sides.tabText(i) for i in range(w.sides.count())] == ["Teams", "Competitions"]
    assert w.comp_tree.tree.topLevelItem(0).text(0) == "International (1)"


def test_the_competition_page_shows_its_logos(qtbot, game):
    w = coppa(qtbot, game)
    assert w.pages.currentWidget() is w.comp_page and w.comp_page.title.text() == "ITALY_D1_CUP"
    normal, dark, _ = w.comp_page.cards
    assert normal.source.text() == "emb_0016_l.png" and not normal.light.pixmap().isNull()
    assert w.comp_page.folder_label.text() == str(game / "SiderAddons" / "livecpk" / "_World" / EMB)
    assert dark.source.text() == "Not in the game files"


def test_replace_the_whole_logo_then_one_variant_then_deploy(qtbot, game, tmp_path, dialogs, closed_game):
    w = coppa(qtbot, game)
    src = tmp_path / "coppa.png"
    Image.new("RGBA", (400, 400), (0, 0, 200, 255)).save(src)
    dialogs.file = str(src)
    w.comp_page.replace_all_button.click()
    assert [c.source.text() for c in w.comp_page.cards] == ["New logo, not deployed yet: coppa.png"] * 3
    assert w.comp_page.keep_button.isVisibleTo(w.comp_page) and w.comp_page.cards[0].source.toolTip() == str(src)
    white = tmp_path / "white.png"
    Image.new("RGBA", (100, 100), (255, 255, 255, 255)).save(white)
    dialogs.file = str(white)
    w.comp_page.cards[2].replace_button.click()
    assert w.comp_page.cards[2].source.text() == "New logo, not deployed yet: white.png"
    assert w.comp_page.cards[0].source.text() == "New logo, not deployed yet: coppa.png"
    assert w.pending_label.text() == "1 logo waiting for Deploy"
    w.deploy_action.trigger()
    assert "ITALY_D1_CUP: Logo" in dialogs.asked[-1]
    app = game / "SiderAddons" / "livecpk" / "FLKitsManager" / EMB
    assert len(list(app.iterdir())) == 6
    assert w.pages.currentWidget() is w.comp_page  # the page stays after the game is read again
    assert w.comp_page.cards[1].source.text() == "emb_0016_b_ll.png"


def test_keep_the_current_logo_and_errors(qtbot, game, tmp_path, dialogs):
    w = coppa(qtbot, game)
    w.comp_page.replace_all_button.click()  # cancelled
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"nope")
    dialogs.file = str(bad)
    w.comp_page.cards[0].replace_button.click()
    assert w.staging.changes == [] and "cannot be read as a picture" in dialogs.warnings[0]
    src = tmp_path / "coppa.png"
    Image.new("RGBA", (40, 40)).save(src)
    dialogs.file = str(src)
    w.comp_page.cards[1].replace_button.click()
    assert [c.source.text() for c in w.comp_page.cards][:2] == [
        "emb_0016_l.png",
        "New logo, not deployed yet: coppa.png",
    ]
    w.comp_page.keep_button.click()
    assert w.staging.changes == [] and not w.comp_page.keep_button.isVisibleTo(w.comp_page)


def test_reload_keeps_the_open_competition(qtbot, game):
    w = coppa(qtbot, game)
    w.reload_action.trigger()
    assert w.pages.currentWidget() is w.comp_page and w.comp_page.title.text() == "ITALY_D1_CUP"
    w.comp_tree.search.setText("zzz")  # the search hides it
    w.reload_action.trigger()
    assert w.pages.currentWidget() is w.comp_page and w.comp_page.title.text() == "ITALY_D1_CUP"


def test_the_crest_folder_is_shown_once_and_the_crest_only_by_its_file_name(qtbot, game):
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    assert w.page.crest_source.text() == "e_000186_r_l.png"
    assert w.page.crest_folder_label.text() == str(game / "SiderAddons" / "livecpk" / "_World" / FLAG)


def test_logo_variants_in_different_folders_show_their_path_from_the_common_folder(qtbot, game):
    comp_game(game)
    other = game / "SiderAddons" / "livecpk" / "FLKitsManager" / EMB
    other.mkdir(parents=True)
    Image.new("RGBA", (256, 256)).save(other / "emb_0016_w_l.png")
    with (game / "SiderAddons" / "sider.ini").open("a", encoding="utf-8") as ini:
        ini.write('cpk.root = ".\\livecpk\\FLKitsManager"\n')
    w = make_window(qtbot, game_dir=game)
    w.sides.setCurrentWidget(w.comp_tree)
    assert w.comp_tree.select(16)
    assert w.comp_page.folder_label.text() == str(game / "SiderAddons" / "livecpk")
    normal, _, white = w.comp_page.cards
    assert normal.source.text() == str(PurePath("_World", EMB, "emb_0016_l.png"))
    assert white.source.text() == str(PurePath("FLKitsManager", EMB, "emb_0016_w_l.png"))
    assert white.source.toolTip() == str(other / "emb_0016_w_l.png")


# --- importing logos -------------------------------------------------------------------------------------------------


@pytest.fixture
def accept_logos(monkeypatch):
    """the logo import dialog is accepted as it opens (with its ticked rows)"""
    seen = []

    def exec_(dialog):
        seen.append(dialog)
        return QDialog.Accepted

    monkeypatch.setattr(LogoImportDialog, "exec", exec_)
    return seen


def put_logos(base, broken=False):
    (base / "Logos" / "flag").mkdir(parents=True)
    Image.new("RGBA", (256, 256), (0, 0, 200, 255)).save(base / "Logos" / "flag" / "e_000186_r_l.png")
    Image.new("RGBA", (256, 256), (255, 255, 255, 255)).save(base / "Logos" / "emb_0016_w_l.png")
    if broken:
        (base / "Logos" / "emb_0016_b_l.png").write_bytes(b"not a picture")
    return base


def test_import_a_pack_with_kits_and_logos(qtbot, game, tmp_path, dialogs, accept_import, accept_logos):
    w = make_window(qtbot, game_dir=comp_game(game))
    w.tree.select_team(186)
    w.import_pack(put_logos(make_pack(tmp_path)))
    assert len(accept_import) == 1
    [found] = accept_logos
    assert found.windowTitle() == "Import logos from Serie A Kitpack" and len(found.chosen()) == 2
    assert [(c.team_id, c.slot) for c in w.staging.changes] == [
        (186, "p1"),
        (186, "p3"),
        (186, "crest"),
        (16, "emblem"),
    ]
    assert w.statusBar().currentMessage() == "2 kits and 2 logos from Serie A Kitpack waiting for Deploy."
    assert w.page.crest_source.text() == "New crest, not deployed yet: e_000186_r_l.png"
    assert w.page.crest_source.toolTip() == "Serie A Kitpack: Serie A Kitpack/Logos/flag/e_000186_r_l.png"
    w.sides.setCurrentWidget(w.comp_tree)
    w.comp_tree.select(16)
    assert [c.source.text() for c in w.comp_page.cards] == [
        "emb_0016_l.png",
        "Not in the game files",
        "New logo, not deployed yet: emb_0016_w_l.png",
    ]


def test_import_only_logos_while_a_competition_is_open(qtbot, game, tmp_path, dialogs, accept_import, accept_logos):
    w = coppa(qtbot, game)
    w.import_pack(put_logos(tmp_path / "logos", broken=True))
    assert accept_import == []  # no kits in the pack
    assert [(c.team_id, c.slot) for c in w.staging.changes] == [(186, "crest"), (16, "emblem")]
    assert w.comp_page.cards[2].source.text() == "New logo, not deployed yet: emb_0016_w_l.png"
    assert dialogs.warnings[0].startswith("Some logos were not added:\nlogos/Logos/emb_0016_b_l.png cannot be read")
    assert w.statusBar().currentMessage() == "2 logos from logos waiting for Deploy."


def test_logo_import_cancelled(qtbot, game, tmp_path, dialogs, accept_import, monkeypatch):
    w = make_window(qtbot, game_dir=comp_game(game))
    monkeypatch.setattr(LogoImportDialog, "exec", lambda d: QDialog.Rejected)
    w.import_pack(put_logos(tmp_path / "logos"))
    assert w.staging.changes == [] and w.pages.currentWidget() is w.start
    monkeypatch.setattr(ImportDialog, "exec", lambda d: QDialog.Rejected)
    w.import_pack(put_logos(make_pack(tmp_path)))  # both dialogs cancelled
    assert w.staging.changes == []


# --- kits from photos -----------------------------------------------------------------------------------------------


class PhotoDialogs:
    """stands in for the Kits from photos dialog: records how it was opened, makes the kits with the window's make
    function (unless `made` is given), and answers Add to changes (accept) or Cancel"""

    def __init__(self, monkeypatch):
        self.opened, self.accept, self.made, self.chosen = [], True, None, None
        self.result = QDialog.Accepted  # Add to changes; photo_kit_dialog.SAVED: Save
        monkeypatch.setattr(PhotoKitDialog, "exec", lambda dialog: self._exec(dialog))

    def _exec(self, dialog):
        self.opened.append(dialog)
        if not self.accept:
            return QDialog.Rejected
        chosen = self.chosen if self.chosen is not None else dialog.chosen
        dialog.made = self.made or dialog.make(chosen, dialog.tones(), dialog.method())
        return self.result


@pytest.fixture
def photo_dialogs(monkeypatch):
    return PhotoDialogs(monkeypatch)


def work_folder():
    return settings.home() / "photokits" / "186"


def kit_png(path, size=256, colour=(0, 0, 255)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (size, size), colour).save(path)
    return path


def large_kit_game(game):
    """the kit game with a home kit large enough to be drawn folded (a 4 px one cannot)"""
    textures = kit_game(game) / "SiderAddons" / "livecpk" / "_World" / TEX
    (textures / "u0186p1.ftex").write_bytes(build_ftex(4, 256, 256, [dxt5_block(0xF800) * (64 * 64)]))
    return game


def test_kits_from_photos_opens_with_the_photos_chosen_last_time(qtbot, game, photo_dialogs, dialogs):
    w = make_window(qtbot, game_dir=large_kit_game(game))
    w.tree.select_team(186)
    shirt = kit_png(work_folder() / "ref" / "home_1.png", 60)
    (work_folder() / "ref" / "notes.txt").write_text("not a photo")
    photo_dialogs.accept = False
    w.page.photos_button.click()
    d = photo_dialogs.opened[0]
    assert d.windowTitle() == "Kits from photos: Bologna FC" and d.folder == work_folder()
    assert d.chosen[("home", "shirt")] == shirt
    assert list(d.current) == ["p1"]  # the picture of the kit the team wears now
    assert w.staging.changes == [] and d.made is None and d.view == w.page.view


def test_kits_from_photos_for_a_team_never_done_before(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    photo_dialogs.accept = False
    w.page.photos_button.click()
    assert photo_dialogs.opened[0].chosen == {} and work_folder().is_dir()


def test_the_kits_made_wait_for_deploy_with_the_header_of_the_kits_they_replace(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    old = w.catalog.kits(186)[0].texture().data[:0x40]
    textures = {"p1": kit_png(work_folder() / "home.png"), "p2": kit_png(work_folder() / "away.png")}
    photo_dialogs.made = MadeTeam(work_folder(), textures, None)
    w.page.photos_button.click()
    assert sorted(c.slot for c in w.staging.changes) == ["p1", "p2"]
    p1 = next(c for c in w.staging.changes if c.slot == "p1")
    assert w.staging.path(p1).read_bytes()[0x10 + 1 : 0x40] == old[0x10 + 1 :]
    assert w.pending_label.text() == "2 kits waiting for Deploy" and w.page.cards[0].pending


def test_kits_made_that_cannot_be_used(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    photo_dialogs.made = MadeTeam(work_folder(), {"p1": kit_png(work_folder() / "home.png", 64)}, None)
    w.page.photos_button.click()
    assert w.staging.changes == []
    assert dialogs.warnings[0].startswith("The kits from the photos cannot be used:")


def test_the_kits_are_made_from_the_photos_chosen_with_the_crest_waiting_for_deploy(
    qtbot, game, tmp_path, photo_dialogs, dialogs, monkeypatch
):
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    calls = []

    def make_team(
        files,
        team_id,
        folder,
        makers_dir,
        crest=None,
        tones=None,
        method=None,
        kit_models=None,
        progress=None,
        only=None,
    ):
        calls.append((files, team_id, folder, makers_dir, crest, tones, method, kit_models))
        return MadeTeam(folder, {}, None)

    monkeypatch.setattr(photo_team, "make_team", make_team)
    shot = kit_png(tmp_path / "IMG_1.jpg", 60)
    photo_dialogs.chosen = {("away", "shorts"): shot}
    w.page.photos_button.click()
    assert sorted(p.name for p in (work_folder() / "ref").iterdir()) == ["away_shorts_1.jpg"]
    usual = {"p1": models.KitModels()}  # the kit game's home kit, without config.txt
    assert calls[0] == (w.catalog.files, 186, work_folder(), makers_folder(), None, {}, "mapping", usual)
    dialogs.file = str(kit_png(tmp_path / "bologna.png", 256, (0, 200, 0)))
    w.page.replace_crest_button.click()
    w.page.photos_button.click()
    assert calls[1][4].getpixel((100, 100))[:3] == (0, 200, 0)  # the new crest, not the game's


def test_a_kit_that_cannot_be_read_has_no_picture_in_the_dialog(qtbot, game, photo_dialogs, dialogs):
    textures = large_kit_game(game) / "SiderAddons" / "livecpk" / "_World" / TEX
    (textures / "u0186p2.ftex").write_bytes(b"damaged")
    w = make_window(qtbot, game_dir=game)
    w.tree.select_team(186)
    photo_dialogs.accept = False
    w.page.photos_button.click()
    current = photo_dialogs.opened[0].current
    assert current["p1"]("texture").size == (320, 320)  # the kit now, in the view asked
    with pytest.raises(ValueError):
        current["p2"]("mannequin")  # the dialog says it cannot be read


def test_every_button_has_a_tooltip(qtbot, game):
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    assert w.page.cards and buttons_without_tooltip(w) == []


def test_the_dialog_opens_with_the_colours_chosen_last_time(qtbot, game, photo_dialogs, dialogs, monkeypatch):
    w = bologna(qtbot, game)
    kits = {"home": {"_draft": {"tone": "back"}}}
    work_folder().mkdir(parents=True)
    (work_folder() / "team.json").write_text(json.dumps({"kits": kits}), encoding="utf-8")
    calls = []
    monkeypatch.setattr(
        photo_team, "make_team", lambda *a, tones=None, **k: calls.append(tones) or MadeTeam(a[2], {}, None)
    )
    w.page.photos_button.click()
    assert photo_dialogs.opened[0].tones() == {"home": "back"} and calls == [{"home": "back"}]


def test_the_kits_made_last_time_are_there_to_view(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    kit_png(work_folder() / "home.png")
    photo_dialogs.accept = False
    w.page.photos_button.click()
    assert photo_dialogs.opened[0].made.textures == {"p1": work_folder() / "home.png"}


# --- no window of its own for a part of the page ----------------------------------------------------------------------


class Opened(QObject):
    """the widgets shown as a window of their own (a part of a page made visible before it is in the page flashes)"""

    def __init__(self):
        super().__init__()
        self.seen = []

    def eventFilter(self, o, e):
        if e.type() == QEvent.Show and isinstance(o, QWidget) and o.isWindow() and not isinstance(o, MainWindow):
            self.seen.append((type(o).__name__, o.text() if hasattr(o, "text") else ""))
        return False


def test_changing_team_or_competition_opens_no_other_window(qtbot, game, tmp_path, dialogs):
    opened = Opened()
    QApplication.instance().installEventFilter(opened)
    try:
        w = make_window(qtbot, game_dir=comp_game(game))
        w.show()
        w.tree.select_team(186)
        dialogs.file = str(new_texture(tmp_path))
        w.page.cards[0].replace_button.click()  # a kit waiting for Deploy: its other button is shown
        w.show_team(186)
        src = tmp_path / "logo.png"
        Image.new("RGBA", (64, 64)).save(src)
        dialogs.file = str(src)
        w.show_competition(16)
        w.comp_page.replace_all_button.click()
        w.show_competition(16)
        w.show_team(186)
    finally:
        QApplication.instance().removeEventFilter(opened)
    assert opened.seen == []


# --- Claude Code -----------------------------------------------------------------------------------------------------

CLI = claude.Cli(Path("C:/tools/claude.exe"), "2.1.330", "desktop app")


def test_without_claude_code_the_status_bar_says_so(qtbot):
    w = make_window(qtbot)
    assert w.claude is None and w.claude_label.text() == "Claude Code not found"
    assert w.claude_label.toolTip().startswith("Claude is optional")


def test_claude_code_found(qtbot, monkeypatch):
    looked = []
    monkeypatch.setattr(claude, "find", lambda saved: looked.append(saved) or CLI)
    settings.save(settings.Settings(claude_path="C:/mine/claude.exe"))
    w = make_window(qtbot)
    assert looked == ["C:/mine/claude.exe"] and w.claude == CLI
    assert w.claude_label.text() == "Claude Code 2.1.330" and "Found: desktop app" in w.claude_label.toolTip()


def test_a_failure_while_looking_is_not_found(qtbot, monkeypatch):
    def broken(saved):
        raise RuntimeError("boom")

    monkeypatch.setattr(claude, "find", broken)
    assert make_window(qtbot).claude_label.text() == "Claude Code not found"


def test_look_again_forgets_the_program_chosen(qtbot, monkeypatch):
    settings.save(settings.Settings(claude_path="C:/mine/claude.exe"))
    looked = []
    monkeypatch.setattr(claude, "find", lambda saved: looked.append(saved))
    w = make_window(qtbot)
    w.find_claude_action.trigger()
    assert looked == ["C:/mine/claude.exe", None] and settings.load().claude_path is None


def test_choose_claude_code(qtbot, dialogs, monkeypatch):
    w = make_window(qtbot)
    monkeypatch.setattr(claude, "check", lambda path: claude.Cli(Path(path), "2.0.1", "chosen"))
    dialogs.file = ""
    w.choose_claude_action.trigger()  # cancelled
    assert w.claude is None
    dialogs.file = "C:/tools/claude.exe"
    w.choose_claude_action.trigger()
    assert w.claude.version == "2.0.1" and settings.load().claude_path == str(Path("C:/tools/claude.exe"))
    assert w.claude_label.text() == "Claude Code 2.0.1"
    assert w.statusBar().currentMessage().startswith("Using Claude Code 2.0.1: ")


def test_choose_a_program_that_is_not_claude_code(qtbot, dialogs, monkeypatch):
    monkeypatch.setattr(claude, "find", lambda saved: CLI)
    w = make_window(qtbot)
    monkeypatch.setattr(claude, "check", lambda path: None)
    dialogs.file = "C:/tools/notepad.exe"
    w.choose_claude_action.trigger()
    assert dialogs.warnings == ["notepad.exe is not Claude Code: it did not answer `claude --version`."]
    assert w.claude == CLI and w.claude_label.text() == "Claude Code 2.1.330" and settings.load().claude_path is None


def test_a_failure_while_checking_the_program_chosen(qtbot, dialogs, monkeypatch):
    w = make_window(qtbot)

    def broken(path):
        raise RuntimeError("boom")

    monkeypatch.setattr(claude, "check", broken)
    dialogs.file = "C:/tools/claude.exe"
    w.choose_claude_action.trigger()
    assert len(dialogs.warnings) == 1 and w.claude is None


# --- Claude runs (on the fake Claude Code: tests/fake_claude.py) ------------------------------------------------------

NOW = datetime.datetime(2026, 11, 23, 15, 0, tzinfo=datetime.timezone.utc)


def ready_window(qtbot, monkeypatch, fake=None):
    fake = fake or FakeClaude()
    use_fake_claude(monkeypatch, fake, now=lambda: NOW)
    monkeypatch.setattr(main_window, "_utc_now", lambda: NOW)  # the run window's clock too: not today's date
    return make_window(qtbot), fake


def answer_runs(monkeypatch, run=True):
    """the window before every run: answered Run (or Cancel); the windows shown"""
    shown = []
    monkeypatch.setattr(
        ClaudeRunDialog, "exec", lambda d: shown.append(d) or (QDialog.Accepted if run else QDialog.Rejected)
    )
    return shown


def test_the_status_bar_says_the_plan(qtbot, monkeypatch):
    w, fake = ready_window(qtbot, monkeypatch)
    assert w.claude_label.text() == "Claude Code 2.1.330 · Pro" and w.check_limits_action.isEnabled()
    assert [args[1:] for args, _ in fake.calls] == [["--version"], ["auth", "status", "--json"]]
    assert "someone@example.com" not in repr(w.claude_account)  # nothing personal is kept


def test_signed_out_claude_is_not_ready(qtbot, monkeypatch, dialogs):
    w, fake = ready_window(qtbot, monkeypatch, FakeClaude(logged_in=False))
    assert w.claude_label.text() == "Claude Code 2.1.330 · not signed in"
    assert "Not signed in" in w.claude_label.toolTip() and not w.check_limits_action.isEnabled()
    w.check_limits()
    assert dialogs.warnings == ["Claude Code is not ready: see the Claude menu."] and fake.runs == []


def test_choose_claude_code_reads_its_account(qtbot, dialogs, monkeypatch):
    w = make_window(qtbot)  # none found
    use_fake_claude(monkeypatch, FakeClaude(plan="max"))
    dialogs.file = "C:/tools/claude.exe"
    w.choose_claude_action.trigger()
    assert w.claude_account == claude_run.Account(True, "Max") and w.claude_label.text().endswith("· Max")


def test_check_usage_limits(qtbot, monkeypatch, dialogs):
    w, fake = ready_window(qtbot, monkeypatch)
    shown = answer_runs(monkeypatch)
    w.check_limits_action.trigger()
    assert shown[0].what.text().startswith("Check how much of your Claude usage limits")
    assert fake.runs == [
        {
            "model": "claude-haiku-5-5",
            "tools": [],
            "allowed": [],
            "prompt": CHECK_TASK.prompt,
            "cwd": settings.home() / "claude_work",
        }
    ]
    assert fake.calls[-1][1]["cwd"] == settings.home() / "claude_work"
    limits = claude_run.Limits(
        claude_run.Window(0.24, datetime.datetime.fromtimestamp(RESET_5H, datetime.timezone.utc), "allowed"),
        claude_run.Window(0.25, datetime.datetime.fromtimestamp(RESET_7D, datetime.timezone.utc), "allowed"),
        NOW,
    )
    assert dialogs.infos == [f"Your Claude usage limits:\n\n{limits_text(limits)}"]
    assert w.statusBar().currentMessage() == "Claude finished: 4,696 tokens (claude-haiku-5-5)."
    assert [r.tokens for r in claude_run.runs(settings.home())] == [4696]  # logged


def test_the_run_window_shows_the_limits_of_the_last_run(qtbot, monkeypatch, dialogs):
    w, fake = ready_window(qtbot, monkeypatch, FakeClaude(five=0.86))
    shown = answer_runs(monkeypatch)
    w.check_limits()
    w.check_limits()
    assert "86%" in shown[1].limits.text() and shown[1].warning.text().startswith("The 5-hour limit was 86% used")


def test_check_usage_limits_without_limits_said(qtbot, monkeypatch, dialogs):
    w, _ = ready_window(qtbot, monkeypatch)
    answer_runs(monkeypatch)
    monkeypatch.setattr(
        claude_run,
        "run_task",
        lambda cli, task, workdir, model=None: claude_run.Done("check", "ok", "m", 10, 0.0, NOW, None),
    )
    w.check_limits()
    assert dialogs.infos == ["Your Claude usage limits:\n\nClaude Code did not say them this time."]


def test_a_run_cancelled_does_not_start(qtbot, monkeypatch, dialogs):
    w, fake = ready_window(qtbot, monkeypatch)
    shown = answer_runs(monkeypatch, run=False)
    w.check_limits()
    assert shown and fake.runs == [] and dialogs.infos == []


def test_a_run_that_reaches_the_limit(qtbot, monkeypatch, dialogs):
    w, fake = ready_window(qtbot, monkeypatch, FakeClaude(limit_reached=True))
    answer_runs(monkeypatch)
    w.check_limits()
    reset = datetime.datetime.fromtimestamp(RESET_5H).strftime("%d/%m %H:%M")
    assert dialogs.warnings == [f"Your Claude usage limit (5 hours) is reached: it resets on {reset}."]
    assert w.statusBar().currentMessage() == "Claude did not finish." and claude_run.runs(settings.home()) == []


def test_a_run_that_cannot_start(qtbot, monkeypatch, dialogs):
    w, fake = ready_window(qtbot, monkeypatch)
    answer_runs(monkeypatch)
    fake.fail = OSError("the file is gone")
    w.check_limits()
    assert dialogs.warnings == ["Claude Code could not be started: the file is gone"]


def test_claude_with_an_account_it_cannot_tell(qtbot, monkeypatch):
    w, _ = ready_window(qtbot, monkeypatch, FakeClaude(knows_auth=False))  # the run may go on: it will say
    assert w.claude_label.text() == "Claude Code 2.1.330" and w.check_limits_action.isEnabled()


# --- checks with Claude ----------------------------------------------------------------------------------------------


def made_from_photos():
    """Bologna's home and away kits made from photos before (in its work folder): they can be checked"""
    work = work_folder()
    work.mkdir(parents=True, exist_ok=True)
    (work / "team.json").write_text(json.dumps({"kits": {"home": {}, "away": {}}}), encoding="utf-8")
    kit_png(work / "home.png")
    kit_png(work / "away.png")


def claude_game_window(qtbot, monkeypatch, game, fake=None):
    """Claude Code found (the fake one), the crest game open, Bologna's page shown with kits made from photos"""
    fake = fake or FakeClaude(answer="{}")
    use_fake_claude(monkeypatch, fake, now=lambda: NOW)
    monkeypatch.setattr(main_window, "_utc_now", lambda: NOW)
    made_from_photos()
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    return w, fake


class Checks:
    """stands in for the check (tested in test_claude_kits): one real run on the fake Claude Code, then the kits it
    says it checked"""

    def __init__(self, monkeypatch, size=2048):
        self.calls, self.size = [], size
        monkeypatch.setattr(claude_kits, "check_made", self.check_made)

    def check_made(self, team, work, ctx, kit=None):
        self.calls.append((team.id, kit, ctx.check_model))
        ctx.step(1, claude_kits.CHECK_STEPS[0])
        ctx.run(claude_kits.check_task(team, {}, ctx.check_model), work)
        texture = kit_png(work / "home.png", self.size, colour=(255, 0, 0))
        return MadeTeam(work, {"p1": texture}, None, notes=["home: corrected by Claude (body #ff0000)"])


def test_checks_need_claude_code(qtbot, game, dialogs):
    made_from_photos()
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    assert not w.page.team_check_button.isHidden()
    w.page.team_check_actions["sonnet"].trigger()
    assert dialogs.warnings == ["Claude Code is not ready: see the Claude menu."] and w.kits_window is None


def test_a_team_without_kits_made_from_photos_has_no_check(qtbot, game, dialogs):
    w = make_window(qtbot, game_dir=crest_game(game))
    w.tree.select_team(186)
    assert w.page.team_check_button.isHidden() and all(c.check_button.isHidden() for c in w.page.cards)


def test_check_a_team_with_claude(qtbot, monkeypatch, game, dialogs):
    w, fake = claude_game_window(qtbot, monkeypatch, game)
    checks = Checks(monkeypatch)
    shown = {c.kit.slot: not c.check_button.isHidden() for c in w.page.cards}
    assert shown["p1"] and not w.page.team_check_button.isHidden()
    w.page.team_check_actions["opus"].trigger()
    kw = w.kits_window
    assert kw.isVisible()
    qtbot.waitUntil(lambda: not kw.running(), timeout=10000)
    assert checks.calls == [(186, None, "opus")]
    assert fake.runs[0]["model"] == "claude-opus-5-5" and fake.runs[0]["cwd"] == work_folder()
    assert [r.kind for r in claude_run.runs(settings.home())] == ["kit check"]  # every run is logged
    assert kw.list.item(0).text() == "✓  Bologna FC: check of its kits with Opus — 1 kit checked, see the notes"
    assert [c.slot for c in w.staging.changes] == ["p1"] and w.page.cards[0].pending  # the page shows it
    assert w.kits_progress_button.text() == "Checks with Claude: 1 of 1 (finished)"
    assert buttons_without_tooltip(w) == []
    kw.hide()
    w.kits_progress_button.click()  # the status bar opens the window again
    assert kw.isVisible()


def test_check_one_kit_with_claude(qtbot, monkeypatch, game, dialogs):
    w, _ = claude_game_window(qtbot, monkeypatch, game)
    checks = Checks(monkeypatch)
    card = next(c for c in w.page.cards if c.kit.slot == "p1")
    card.check_actions["sonnet"].trigger()
    qtbot.waitUntil(lambda: not w.kits_window.running(), timeout=10000)
    assert checks.calls == [(186, "home", "sonnet")]
    text = w.kits_window.list.item(0).text()
    assert text == "✓  Bologna FC: check of the home kit with Sonnet — 1 kit checked, see the notes"


def test_a_check_done_while_another_team_is_open(qtbot, monkeypatch, game, dialogs):
    w, _ = claude_game_window(qtbot, monkeypatch, game)
    Checks(monkeypatch)
    w._add_kit_jobs([Job(w.catalog.get(98), "sonnet")])
    qtbot.waitUntil(lambda: not w.kits_window.running(), timeout=10000)
    assert w.team_id == 186 and [c.team_id for c in w.staging.changes] == [98]
    assert not any(c.pending for c in w.page.cards)  # Bologna's page is not Inter's
    w.kits_window.list.itemClicked.emit(w.kits_window.list.item(0))  # a check done: its team's page
    assert w.team_id == 98
    w.tree.search.setText("zzz")  # the search hides it: the page is shown all the same
    w._open_team(186)
    assert w.team_id == 186


def test_kits_checked_that_cannot_be_staged(qtbot, monkeypatch, game, dialogs):
    w, _ = claude_game_window(qtbot, monkeypatch, game)
    Checks(monkeypatch, size=64)
    w.page.team_check_actions["sonnet"].trigger()
    qtbot.waitUntil(lambda: not w.kits_window.running(), timeout=10000)
    assert dialogs.warnings[0].startswith("The kits checked for Bologna FC cannot be used:")


def test_the_kits_made_from_photos(qtbot, game, dialogs):
    w = make_window(qtbot, game_dir=crest_game(game))
    assert w._made_from_photos(186) == set()  # never made
    work_folder().mkdir(parents=True)
    (work_folder() / "team.json").write_text(json.dumps({"kits": {"home": {}, "gk": {}, "x": {}}}), encoding="utf-8")
    kit_png(work_folder() / "home.png")
    assert w._made_from_photos(186) == {"p1"}  # the goalkeeper's texture is not there


def test_the_status_bar_while_waiting_for_a_limit(qtbot, monkeypatch, game, dialogs):
    w, _ = claude_game_window(qtbot, monkeypatch, game)
    reached = claude_run.Limits(claude_run.Window(1.0, NOW, "rejected"), None, NOW)

    def limit(team, work, ctx, kit=None):
        raise claude_run.ClaudeError("Your Claude usage limit (5 hours) is reached", reached)

    monkeypatch.setattr(claude_kits, "check_made", limit)
    w._add_kit_jobs([Job(w.catalog.get(186), "sonnet"), Job(w.catalog.get(98), "sonnet")])
    qtbot.waitUntil(lambda: not w.kits_window.running(), timeout=10000)
    assert w.kits_progress_button.text() == "Checks with Claude: 1 of 2 (waiting for a usage limit)"


def test_a_check_running_says_so_in_the_status_bar(qtbot, monkeypatch, game, dialogs):
    w, _ = claude_game_window(qtbot, monkeypatch, game)
    kw = w._kits_window()
    kw.current = 0
    kw.jobs.append(Job(w.catalog.get(186), "sonnet", status="working"))
    w._kits_progress()
    assert w.kits_progress_button.text() == "Checks with Claude: 0 of 1 (working)"
    kw.current = None


def test_the_clock_is_utc():
    assert abs(main_window._utc_now() - datetime.datetime.now(datetime.timezone.utc)).total_seconds() < 5


def test_kits_from_photos_remembers_the_method(qtbot, game, photo_dialogs, dialogs):
    w = make_window(qtbot, game_dir=large_kit_game(game))
    w.tree.select_team(186)
    kit_png(work_folder() / "home.png", 64)  # a kit made before
    photo_dialogs.accept = False
    w.page.photos_button.click()
    d = photo_dialogs.opened[0]
    assert d.method() == "mapping" and d.made.models == {"p1": models.KitModels()}
    d.method_box.setCurrentIndex(d.method_box.findData("drawn"))
    assert settings.load().kit_method == "drawn"
    w.page.photos_button.click()
    assert photo_dialogs.opened[1].method() == "drawn"


# ---- kit versions: the game's kit kept as "default", each kit from photos a new version, chosen on the team page


def make_versions(w, photo_dialogs, *colours, method="mapping"):
    """accepts kits made from photos once per colour: a home kit (and an away one the game does not have)"""
    for colour in colours:
        textures = {
            "p1": kit_png(work_folder() / "home.png", colour=colour),
            "p2": kit_png(work_folder() / "away.png", colour=colour),
        }
        kit_png(work_folder() / "ref" / "home_1.png", 60)
        photo_dialogs.made = MadeTeam(
            work_folder(), textures, None, notes=["home: no photo of the socks"], method=method
        )
        w.page.photos_button.click()


def version_texts(card):
    return [card.version_box.itemText(i) for i in range(card.version_box.count())]


def staged_source(w, slot):
    return next(c.source for c in w.staging.changes if c.slot == slot)


def test_kits_from_photos_are_kept_as_versions_and_staged(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    make_versions(w, photo_dialogs, (0, 0, 255))
    versions = w._versions(186)
    assert [v.name for v in versions.list("p1")] == ["default", "mapping 1"]
    assert [v.name for v in versions.list("p2")] == ["mapping 1"]  # the game has no away kit
    assert versions.get("p1", "default").texture.read_bytes() == OLD  # the game's own kit
    first = versions.get("p1", "mapping 1")
    assert [p.name for p in first.photos] == ["home_1.png"] and staged_source(w, "p1") == str(first.texture)
    home, away = w.page.cards
    assert home.version_row.isVisibleTo(home) and version_texts(home) == ["default · in the game", "mapping 1"]
    assert home.version_box.currentData() == "mapping 1" and home.source.text() == "Version mapping 1, not deployed yet"
    assert "home: no photo of the socks" in home.version_box.itemData(1, Qt.ToolTipRole)
    assert not home.delete_version_button.isVisibleTo(home)  # nothing to delete: default, and the one chosen
    assert version_texts(away) == ["mapping 1"] and away.version_box.currentData() == "mapping 1"
    make_versions(w, photo_dialogs, (0, 0, 255))  # the same kits accepted again: no new version
    assert [v.name for v in versions.list("p1")] == ["default", "mapping 1"]


def test_a_kit_without_versions_has_no_version_box(qtbot, game, dialogs):
    w = bologna(qtbot, game)
    assert not w.page.cards[0].version_row.isVisibleTo(w.page.cards[0])


def test_choose_a_version(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    make_versions(w, photo_dialogs, (0, 0, 255), (0, 255, 0), method="drawn")
    home = w.page.cards[0]
    assert version_texts(home) == ["default · in the game", "drawn 1", "drawn 2"]
    assert list(home.delete_actions) == ["drawn 1"]
    home.version_box.activated.emit(0)  # default: the game has it, nothing waits for Deploy
    assert "p1" not in w.staging.for_team(186) and not w.page.cards[0].pending
    w.page.cards[0].version_box.activated.emit(1)
    assert staged_source(w, "p1") == str(w._versions(186).get("p1", "drawn 1").texture)
    w.choose_version("p1", "drawn 9")  # gone meanwhile: nothing happens
    assert staged_source(w, "p1").endswith("texture.png")


def test_a_version_deployed_is_in_the_game_and_the_default_goes_back(qtbot, game, photo_dialogs, dialogs, closed_game):
    w = bologna(qtbot, game)
    make_versions(w, photo_dialogs, (0, 0, 255))
    w.deploy_action.trigger()
    home = w.page.cards[0]
    assert version_texts(home) == ["default", "mapping 1 · in the game"] and not home.pending
    home.version_box.activated.emit(0)
    change = w.staging.for_team(186)["p1"]
    assert change.source == str(w._versions(186).get("p1", "default").texture)
    assert w.staging.path(change).read_bytes() == OLD and w.page.cards[0].source.text() == (
        "Version default, not deployed yet"
    )
    w.deploy_action.trigger()
    assert app_texture(game).read_bytes() == OLD
    assert w.page.cards[0].version_box.currentText() == "default · in the game"


def test_a_kit_that_is_not_a_version(qtbot, game, photo_dialogs, dialogs, tmp_path):
    w = bologna(qtbot, game)
    make_versions(w, photo_dialogs, (0, 0, 255))
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    home = w.page.cards[0]
    assert version_texts(home)[0] == "Another kit (not a version)" and home.version_box.currentData() is None
    assert list(home.delete_actions) == ["mapping 1"]
    home.version_box.activated.emit(0)  # choosing it again changes nothing
    assert w.staging.for_team(186)["p1"].source == dialogs.file


def test_a_version_that_cannot_be_used(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    make_versions(w, photo_dialogs, (0, 0, 255), (0, 255, 0))
    w._versions(186).get("p1", "mapping 1").texture.write_bytes(b"not a picture")
    w.choose_version("p1", "mapping 1")
    assert dialogs.warnings[0].startswith("The mapping 1 version cannot be used for this kit:")
    assert staged_source(w, "p1") == str(w._versions(186).get("p1", "mapping 2").texture)


def test_delete_a_version_asks_first(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    make_versions(w, photo_dialogs, (0, 0, 255), (0, 255, 0))
    dialogs.answers = [False]
    w.page.cards[0].delete_actions["mapping 1"].trigger()
    assert dialogs.asked[0] == (
        "Delete the mapping 1 version of the Home kit of Bologna FC? Its texture and its photos are deleted for good."
    )
    assert w._versions(186).get("p1", "mapping 1") is not None
    w.page.cards[0].delete_actions["mapping 1"].trigger()
    assert [v.name for v in w._versions(186).list("p1")] == ["default", "mapping 2"]
    assert not w.page.cards[0].delete_version_button.isVisibleTo(w.page.cards[0])
    w.delete_version("p1", "default")
    assert dialogs.warnings == ["The default version cannot be deleted: it is the game's own kit, or it is gone."]


def test_the_dialog_changes_the_colours_in_the_teams_work_folder(qtbot, game, photo_dialogs, dialogs, monkeypatch):
    w = bologna(qtbot, game)
    asked = []
    monkeypatch.setattr(photo_team, "kit_palette", lambda files, work, slot, own: asked.append(own) or ["#000000"])

    def recolour(files, work, makers, slot, own, shorts, socks, tones):
        asked.append((work, makers, slot, own, shorts, socks, tones))
        return work / "home.png"

    monkeypatch.setattr(photo_team, "recolour_kit", recolour)
    photo_dialogs.accept = False
    w.page.photos_button.click()
    d = photo_dialogs.opened[0]
    assert d.palette("p2") == ["#000000"] and d.colours == {}
    monkeypatch.setattr(photo_team, "kit_tones", lambda files, work, slot, own: [("#000001", "#000002")])
    assert d.tone_pairs("p1") == [("#000001", "#000002")]
    assert d.recolour("p1", "#000000", None) == work_folder() / "home.png"
    assert asked == [
        models.KitModels(),
        (work_folder(), makers_folder(), "p1", models.KitModels(), "#000000", None, ()),
    ]


# --- exporting kits: File > Export kits (zip)… -----------------------------------------------------------------


@pytest.fixture
def exporting(monkeypatch, tmp_path):
    """the Export kits dialog accepted with Bologna and Inter checked (or cancelled), the zip saved where asked"""
    state = {"accept": True, "file": str(tmp_path / "out" / "kits.zip"), "infos": [], "warnings": [], "seen": []}

    def exec_(dialog):
        state["seen"].append(dialog)
        return QDialog.Accepted if state["accept"] else QDialog.Rejected

    monkeypatch.setattr(ExportDialog, "exec", exec_)
    monkeypatch.setattr(ExportDialog, "team_ids", lambda self: [186, 98])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (state["file"], ""))
    monkeypatch.setattr(QMessageBox, "information", lambda parent, title, text: state["infos"].append(text))
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: state["warnings"].append(text))
    return state


def export_game(game):
    """the fake game, Bologna with a kitserver folder (map.txt), Inter with its kits in the game's own files"""
    fake_game(game)
    kits = game / "SiderAddons" / "content" / "kits"
    (kits / "Serie A" / "Bologna" / "p1").mkdir(parents=True)
    (kits / "Serie A" / "Bologna" / "p1" / "u0186p1.ftex").write_bytes(b"B")
    (kits / "map.txt").write_text('186,"Serie A\\Bologna"\n', encoding="utf-8")
    return game


def test_export_needs_a_game(qtbot):
    assert not make_window(qtbot).export_action.isEnabled()


def test_export_the_teams_checked(qtbot, game, exporting, tmp_path):
    w = make_window(qtbot, game_dir=export_game(game))
    assert w.export_action.isEnabled()
    w.export_action.trigger()
    assert exporting["seen"][0].catalog is w.catalog
    with zipfile.ZipFile(exporting["file"]) as z:
        assert z.read("SiderAddons/content/kits/Serie A/Bologna/p1/u0186p1.ftex") == b"B"
        assert '186,"Serie A\\Bologna"  # Bologna FC' in z.read("map.txt").decode("utf-8")
    assert exporting["infos"] == [
        f"The kits of 1 team are in {exporting['file']}.\n\nLeft out (their kits are in the game's own files): Inter."
    ]


def test_export_cancelled_or_no_file_chosen(qtbot, game, exporting):
    w = make_window(qtbot, game_dir=export_game(game))
    exporting["accept"] = False
    w.export_kits()
    exporting["accept"], exporting["file"] = True, ""
    w.export_kits()
    assert exporting["infos"] == [] and exporting["warnings"] == []


def test_export_of_teams_all_with_kits(qtbot, game, exporting, monkeypatch):
    w = make_window(qtbot, game_dir=export_game(game))
    monkeypatch.setattr(ExportDialog, "team_ids", lambda self: [186])
    w.export_kits()
    assert exporting["infos"] == [f"The kits of 1 team are in {exporting['file']}."]


def test_export_error(qtbot, game, exporting, monkeypatch):
    w = make_window(qtbot, game_dir=export_game(game))

    def broken(*a):
        raise OSError("disk full")

    monkeypatch.setattr(export, "export_kits", broken)
    w.export_kits()
    assert exporting["warnings"] == ["The kits could not be exported: disk full"]


# --- exporting kits for Football Manager -------------------------------------------------------------------------


@pytest.fixture
def for_fm(monkeypatch, tmp_path, exporting):
    """the dialog accepted with Bologna and Inter checked; the export is a fake, `during` is called while it works"""
    state = exporting | {"folder": str(tmp_path / "fm"), "during": lambda: None, "made": None, "asked": []}

    def fake(cat, teams, out, kinds, ids, tell, stop, jobs):
        state["asked"].append(([t.name for t in teams], out, kinds, stop))
        tell(1, 2)
        state["during"]()
        if state["made"] is None:
            raise OSError("disk full")
        return state["made"]

    monkeypatch.setattr(main_window.fm_export, "export", fake)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: state["folder"])
    return state


def test_export_for_football_manager(qtbot, game, for_fm):
    w, seen = make_window(qtbot, game_dir=export_game(game)), []
    for_fm["made"] = main_window.fm_export.Exported(1, 4, ["Inter"], ["186 Bologna FC, away: not whole"])
    for_fm["during"] = lambda: seen.append((w.statusBar().currentMessage(), w.export_fm_action.isEnabled()))
    w.export_fm_action.trigger()
    assert seen == [("Kits for Football Manager: 1 of 2 teams", False)]  # one at a time
    assert for_fm["infos"] == [
        f"4 pictures of 1 team are in {for_fm['folder']}.\n\nLeft out (no kits in the game): Inter."
        "\n\nNot made:\n186 Bologna FC, away: not whole"
    ]
    assert for_fm["asked"][0][:3] == (["Bologna FC", "Inter"], for_fm["folder"], ("2d", "3d"))
    assert w.export_fm_action.isEnabled()


def test_export_for_football_manager_without_trouble_says_only_where_it_is(qtbot, game, for_fm):
    w = make_window(qtbot, game_dir=export_game(game))
    for_fm["made"] = main_window.fm_export.Exported(2, 8)
    w.export_for_fm()
    assert for_fm["infos"] == [f"8 pictures of 2 teams are in {for_fm['folder']}."]


def test_export_for_football_manager_failed(qtbot, game, for_fm):
    w = make_window(qtbot, game_dir=export_game(game))
    w.export_for_fm()
    assert for_fm["warnings"] == ["The kits could not be exported: disk full"] and w.export_fm_action.isEnabled()


def test_export_for_football_manager_cancelled(qtbot, game, for_fm, monkeypatch):
    w = make_window(qtbot, game_dir=export_game(game))
    for_fm["folder"] = ""
    w.export_for_fm()
    monkeypatch.setattr(ExportDialog, "exec", lambda dialog: QDialog.Rejected)
    w.export_for_fm()
    assert for_fm["asked"] == []


def test_closing_the_app_while_exporting_for_football_manager_asks(qtbot, game, for_fm, dialogs):
    w, seen = make_window(qtbot, game_dir=export_game(game)), []
    dialogs.answers = [False, True]
    for_fm["during"] = lambda: seen.extend((w.close(), for_fm["asked"][0][3].is_set()) for _ in range(2))
    w.export_for_fm()
    assert seen == [(False, False), (True, True)] and "being exported" in dialogs.asked[0]


# --- saving kits without Deploy, editing a version again -------------------------------------------------------------


def test_save_keeps_the_kits_as_versions_without_staging_them(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    photo_dialogs.result = SAVED
    make_versions(w, photo_dialogs, (0, 0, 255))
    assert w.staging.changes == []
    assert [v.name for v in w._versions(186).list("p1")] == ["default", "mapping 1"]
    assert version_texts(w.page.cards[0]) == ["default \u00b7 in the game", "mapping 1"]


def test_save_error_is_shown(qtbot, game, photo_dialogs, dialogs, monkeypatch):
    w = bologna(qtbot, game)
    photo_dialogs.result = SAVED

    def broken(*a):
        raise OSError("disk full")

    monkeypatch.setattr(photo_team, "keep_versions", broken)
    make_versions(w, photo_dialogs, (0, 0, 255))
    assert dialogs.warnings == ["The kits from the photos cannot be saved: disk full"]


def test_edit_a_version_opens_it_again_in_kits_from_photos(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    photo_dialogs.result = SAVED
    make_versions(w, photo_dialogs, (0, 0, 255), (0, 255, 0))
    home = w.page.cards[0]
    assert list(home.edit_actions) == ["mapping 1", "mapping 2"]
    photo_dialogs.accept = False
    home.edit_actions["mapping 1"].trigger()
    assert len(photo_dialogs.opened) == 3
    first = w._versions(186).get("p1", "mapping 1")
    assert (work_folder() / "home.png").read_bytes() == first.texture.read_bytes()
    assert photo_dialogs.opened[-1].made.textures["p1"] == work_folder() / "home.png"


def test_edit_neither_the_default_nor_a_version_gone(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    photo_dialogs.result = SAVED
    make_versions(w, photo_dialogs, (0, 0, 255))
    w.edit_version("p1", "default")
    w.edit_version("p1", "mapping 9")
    assert len(photo_dialogs.opened) == 1


def test_edit_a_version_that_cannot_be_opened(qtbot, game, photo_dialogs, dialogs, monkeypatch):
    w = bologna(qtbot, game)
    photo_dialogs.result = SAVED
    make_versions(w, photo_dialogs, (0, 0, 255))

    def broken(*a):
        raise OSError("locked")

    monkeypatch.setattr(photo_team, "open_version", broken)
    w.edit_version("p1", "mapping 1")
    assert dialogs.warnings == ["The mapping 1 version cannot be opened: locked"] and len(photo_dialogs.opened) == 1


def sources_game(game):
    """the fake game: Bologna's home kit in the game files, a Mod Studio folder (in map.txt) and a fan folder with
    its name, with an away kit each"""
    kit_game(game)
    kits = game / "SiderAddons" / "content" / "kits"
    for folder, colour in (("_World/Serie A/Bologna", OLD), ("fan/ITA/Bologna FC", NEW)):
        (kits / folder / "p2").mkdir(parents=True)
        (kits / folder / "p2" / "u186p2.ftex").write_bytes(colour)
        (kits / folder / "order.ini").write_text("p2\n", encoding="utf-8")
    (kits / "map.txt").write_text(
        '186, "_World\\Serie A\\Bologna"  # FL26 Mod Studio: Serie A/0\n',
        encoding="utf-8",
    )
    return game


def test_kits_from_another_source_wait_for_deploy(qtbot, game, dialogs, closed_game):
    w = make_window(qtbot, game_dir=sources_game(game))
    assert w.tree.source_actions.keys() == {"Game", "FLKitsManager", "_World", "fan"}
    w.tree.source_actions["fan"].setChecked(True)
    assert w.tree.select_team(186) and not w.tree.select_team(98)
    box = w.page.source_box
    assert [box.itemText(i) for i in range(box.count())] == [
        "_World: _World\\Serie A\\Bologna (in the game)",
        "fan: fan\\ITA\\Bologna FC",
        "Game: the game's own kits",
    ]
    assert w.page.source_row.isVisibleTo(w) and [c.kit.slot for c in w.page.cards] == ["p2"]
    box.activated.emit(1)
    assert w.staging.source_for(186).source == "fan\\ITA\\Bologna FC" and w.deploy_action.isEnabled()
    assert box.currentIndex() == 1 and w.page.cards[0].kit.texture().data == ftex.parse(NEW).data
    box.activated.emit(2)
    assert [c.kit.slot for c in w.page.cards] == ["p1"]  # the game's own kits
    w.deploy_changes()
    assert "Bologna FC: kits from Game" in dialogs.asked[-1]
    folder = game / "SiderAddons" / "content" / "kits" / "FLKitsManager" / "186 Bologna FC"
    assert (folder / "source.txt").read_text(encoding="utf-8") == "Game"
    assert w.tree.select_team(186)
    assert w.page.source_box.currentText() == "Game: the game's own kits (in the game)"
    assert [c.kit.slot for c in w.page.cards] == ["p1"]
    w.page.source_box.activated.emit(0)
    assert w.staging.source_for(186).source == "_World\\Serie A\\Bologna"
    w.page.source_box.activated.emit(2)  # back to the one in the game: nothing waits
    assert w.staging.source_for(186) is None and not w.deploy_action.isEnabled()


def test_a_team_with_one_source_has_no_kits_from_box(qtbot, game):
    w = bologna(qtbot, game)
    assert not w.page.source_row.isVisibleTo(w) and w.page.source_box.count() == 1


def fantasy_kits(tmp_path, *slots):
    folder = tmp_path / "made"
    for slot in slots:
        (folder / slot).mkdir(parents=True)
        (folder / slot / f"f{slot}.ftex").write_bytes(NEW)
        (folder / slot / "config.txt").write_text(f"KitFile=f{slot}\n", encoding="utf-8")
        (folder / slot / "fantasy.txt").write_text("", encoding="utf-8")
    (folder / "order.ini").write_text("p1\n", encoding="utf-8")
    (folder / "gk_order.ini").write_text("g1\n", encoding="utf-8")
    return folder


def test_all_the_kits_of_a_team_wait_for_deploy_together(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    w.staging.add_team(186, "Bologna FC", fantasy_kits(tmp_path, "p1", "g1"), "Fantasy kits: Bologna FC")
    w._changes_made()
    assert [(c.kit.slot, c.pending, c.discard_button.text()) for c in w.page.cards] == [
        ("p1", True, "Remove all from deploy"),
        ("g1", True, "Remove all from deploy"),
    ]
    card = w.page.cards[0]
    assert card.source.text() == "Fantasy kits, not deployed yet"
    assert card.source.toolTip() == "Fantasy kits: Bologna FC"
    assert w.pending_label.text() == "all the kits of 1 team waiting for Deploy"
    card.discard_button.click()
    assert w.staging.changes == [] and dialogs.asked == []  # nothing is lost
    assert buttons(w) == {"p1": "Add all to deploy", "g1": "Add all to deploy"}
    assert w.page.cards[0].source.text() == "Fantasy kits, not in deploy"
    assert w.page.source_box.currentData() == "Fantasy kits"
    w.page.cards[1].add_button.click()
    card = w.page.cards[0]
    assert w.staging.team_for(186) and buttons(w)["p1"] == "Remove all from deploy"
    dialogs.file = str(new_texture(tmp_path, NEWER))
    card.replace_button.click()  # another picture over one of them
    assert w.pending_label.text() == "all the kits of 1 team and 1 kit waiting for Deploy"
    w.page.cards[0].discard_button.click()
    assert w.page.cards[0].source.text() == "Fantasy kits, not deployed yet"
    w.deploy_action.trigger()
    assert "\n\nBologna FC: all its kits (Fantasy kits)\n" in dialogs.asked[-1]
    assert w.page.source_box.currentText() == "Fantasy kits (in the game)"
    w.undo_action.trigger()
    assert dialogs.asked[-1].startswith("Undo the last deploy (all the kits of 1 team)?")


def test_the_kits_of_a_team_dropped_together(qtbot, game, tmp_path, dialogs):
    w = bologna(qtbot, game)
    made = fantasy_kits(tmp_path, "p1", "g1")
    w.staging.add_team(186, "Bologna FC", made, "Fantasy kits: Bologna FC")
    w._changes_made()
    assert len(w.page.cards) == 2
    w.page.cards[1].discard_button.click()
    w.page.source_box.activated.emit(0)  # the game's own
    assert w.staging.changes == [] and buttons(w) == {"p1": "Active in game (fixed)"}


def test_a_kit_is_taken_away_from_a_team(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    assert buttons(w) == {"p1": "Active in game (fixed)"}  # the game's own kits
    made = fantasy_kits(tmp_path, "p1", "p3", "g1")
    (made / "order.ini").write_text("p1\np3\n", encoding="utf-8")
    w.staging.add_team(186, "Bologna FC", made, "Fantasy kits: Bologna FC")
    w._changes_made()

    w.deploy_action.trigger()  # the three of them in the game
    there = {"p1": "Active in game", "p3": "Active in game", "g1": "Active in game (fixed)"}  # the only one stays
    assert buttons(w) == there
    w.page.cards[1].active_box.click()
    assert buttons(w) == there | {"p1": "Active in game (fixed)", "p3": "not Active in game"}
    assert w.page.cards[1].name.text() == "Third · off after Deploy"
    w.page.cards[1].active_box.click()
    assert w.staging.changes == [] and buttons(w) == there
    w.page.cards[1].active_box.click()
    assert w.pending_label.text() == "1 kit waiting for Deploy"
    w.deploy_action.trigger()
    assert "\n\nBologna FC: Third removed\n" in dialogs.asked[-1]
    off = {"p1": "Active in game (fixed)", "p3": "not Active in game", "g1": "Active in game (fixed)"}
    assert buttons(w) == off and w.page.cards[1].name.text() == "Third · not active"
    w.page.cards[1].active_box.click()  # on again
    assert buttons(w)["p3"] == "Remove from deploy"
    w.deploy_action.trigger()
    assert buttons(w) == there
    w.undo_action.trigger()
    assert buttons(w) == off
    w.undo_action.trigger()
    assert [c.kit.slot for c in w.page.cards] == ["p1", "p3", "g1"]
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[1].replace_button.click()
    assert buttons(w)["p3"] == "Remove from deploy"


def test_a_long_deploy_is_told_in_short():
    lines = [f"Team {i}: all its kits" for i in range(30)]
    assert main_window._listing(lines).splitlines()[-1] == "… and 5 more"
    assert main_window._listing(lines[:25]).count("\n") == 24
    assert main_window._count(2, 1, 3) == "all the kits of 3 teams, 2 kits and 1 logo"


def test_the_list_on_the_left_can_be_hidden_and_shown(qtbot):
    w = make_window(qtbot)
    w.show()
    assert w.side_button.toolTip() and not w.side_button.isCheckable() and w.sides.isVisible()  # black, not highlighted
    w.side_button.click()
    assert not w.sides.isVisible() and w.side_button.arrowType() == Qt.RightArrow
    w.side_button.click()
    assert w.sides.isVisible() and w.side_button.arrowType() == Qt.LeftArrow


def test_help_about_tells_the_version_and_links_to_the_releases_and_the_readme(qtbot, monkeypatch):
    w = make_window(qtbot)
    shown = []
    monkeypatch.setattr(QMessageBox, "about", lambda parent, title, text: shown.append((title, text)))
    help_menu = next(a.menu() for a in w.menuBar().actions() if a.text() == "&Help")
    assert help_menu.actions() == [w.update_action, w.about_action] and all(a.statusTip() for a in help_menu.actions())
    w.about_action.trigger()
    [(title, text)] = shown
    assert title == "About FL Kits Manager" and f"FL Kits Manager {flkm.__version__}" in text
    assert 'href="https://github.com/bellomo/FL-Kits-Manager/releases"' in text
    assert 'href="https://github.com/bellomo/FL-Kits-Manager#readme"' in text
    assert 'href="https://github.com/bellomo/FL-Kits-Manager/blob/main/KITS_TERMS.md"' in text
    assert "property of their respective owners" in text and "never for sale" in text


# --- fantasy kits ----------------------------------------------------------------------------------------------------


class FantasyWork:
    """in place of fantasy/job.py: Bologna wears a fake home kit; the kits made are small"""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp_path, self.pools, self.jobs, self.wrong = tmp_path, [], [], None
        self.hold, self.stopped = threading.Event(), threading.Event()
        self.hold.set()
        monkeypatch.setattr(main_window.fantasy_job, "looks", self.looks)
        monkeypatch.setattr(main_window.fantasy_job, "Job", self.job)

    def looks(self, game_dir, teams, pool=None):
        self.pools.append(pool)
        if self.wrong:
            raise self.wrong
        look = main_window.fantasy_job.Look
        return {
            t.id: look(t.id, t.name, "Serie A", "Italy", fake=("p1", "p2") if t.id == 186 else (), folder=self.tmp_path)
            for t in teams
        }

    def job(self, game, data, chosen, options, tell, stop, jobs):
        self.jobs.append((game, data, [look.id for look in chosen], jobs))
        work = self

        class Job:
            def run(self):
                work.hold.wait(10)
                work.stopped = stop
                made = {}
                for look in chosen:
                    todo = options.todo(look)
                    tell(main_window.fantasy_job.Team(look.id, "done" if todo else "skipped", ""))
                    if todo:
                        built = fantasy_kits(work.tmp_path / str(len(work.jobs)), "p1", "g1")
                        made[look.id] = main_window.fantasy_job.Made(look, data, {}, built, ("p1", "g1"), True)
                return made

        return Job()


@pytest.fixture
def fantasy(tmp_path, monkeypatch):
    return FantasyWork(tmp_path, monkeypatch)


def until(qtbot, w, stage):
    qtbot.waitUntil(lambda: w.fantasy_window.stage == stage, timeout=5000)


def test_fantasy_kits_from_the_team_page_to_deploy(qtbot, game, dialogs, closed_game, fantasy, home):
    w = bologna(qtbot, game)
    assert not w.fantasy_progress_action.isEnabled() and w.fantasy_button.isHidden()
    w.page.fantasy_button.click()
    assert w.fantasy_window.isVisible()
    until(qtbot, w, "choice")
    assert w.fantasy_window.title.text() == "1 league, 1 team: 1 to make" and fantasy.pools == [None]
    fantasy.hold.clear()
    w.fantasy_window.start_button.click()
    assert w.fantasy_button.text() == "Fantasy kits: 0 of 1" and not w.fantasy_button.isHidden()
    w.fantasy_window.close_button.click()
    w.make_fantasy_kits([98])  # one work at a time
    assert "being made" in w.statusBar().currentMessage() and w.fantasy_window.isVisible() and len(fantasy.pools) == 1
    fantasy.hold.set()
    until(qtbot, w, "over")
    assert fantasy.jobs == [(game, home / "fantasy", [186], main_window._workers())]
    assert w.fantasy_button.text() == "Fantasy kits: 1 team to accept" and w.staging.changes == []
    w.fantasy_window.hide()
    w.fantasy_button.click()
    assert w.fantasy_window.isVisible()
    w.fantasy_window.accept_button.click()
    assert w.fantasy_button.isHidden() and w.fantasy_progress_action.isEnabled()
    assert w.statusBar().currentMessage() == "The new kits of 1 team wait for Deploy."
    assert [(c.kit.slot, c.pending) for c in w.page.cards] == [("p1", True), ("g1", True)]
    w.deploy_action.trigger()
    folder = game / "SiderAddons" / "content" / "kits" / "FLKitsManager" / "186 Bologna FC"
    assert (folder / "p1" / "fantasy.txt").is_file()


def accept_new(w, tmp_path, name, *slots, whole=True):
    """as Accept of the fantasy kits' page"""
    built = fantasy_kits(tmp_path / name, *slots)
    (built / slots[0] / "which.txt").write_text(name, encoding="utf-8")
    (built / "order.ini").write_text("\n".join(s for s in slots if s[0] == "p"), encoding="utf-8")
    look = main_window.fantasy_job.Look(186, "Bologna FC", "Serie A", "Italy")
    assert w._keep_fantasy([main_window.fantasy_job.Made(look, tmp_path, {}, built, slots, whole)]) == {}


def sources_shown(w):
    """the Kits from box, without the times"""
    box = w.page.source_box
    return [re.sub(r" · [\d/]+ [\d:]+", "", box.itemText(i)) for i in range(box.count())], box.currentIndex()


def choose_source(w, value):
    w.page.source_box.activated.emit(w.page.source_box.findData(value))


def which(folder):
    return (folder / "p1" / "which.txt").read_text(encoding="utf-8")


def test_every_fantasy_set_accepted_can_be_chosen_again(qtbot, game, tmp_path, dialogs, closed_game):
    """they were lost as soon as the kits in the game were looked at again"""
    w = bologna(qtbot, game)
    own = "Game: the game's own kits (in the game)"
    accept_new(w, tmp_path, "a", "p1", "g1")
    assert sources_shown(w) == ([own, "Fantasy kits #1"], 1)
    choose_source(w, "Game")
    assert sources_shown(w) == ([own, "Fantasy kits #1"], 0) and w.staging.changes == []
    accept_new(w, tmp_path, "b", "p1", "g1")
    assert sources_shown(w) == ([own, "Fantasy kits #1", "Fantasy kits #2"], 2)
    choose_source(w, "Fantasy kits #1")
    assert [(c.kit.slot, c.pending) for c in w.page.cards] == [("p1", True), ("g1", True)]
    assert w.page.cards[0].source.text() == "Fantasy kits #1, not deployed yet"
    w.deploy_action.trigger()
    folder = game / "SiderAddons" / "content" / "kits" / "FLKitsManager" / "186 Bologna FC"
    assert which(folder) == "a"
    assert sources_shown(w) == (["Game: the game's own kits", "Fantasy kits #1 (in the game)", "Fantasy kits #2"], 1)
    choose_source(w, "Fantasy kits #2")
    w.deploy_action.trigger()
    assert which(folder) == "b" and sources_shown(w)[1] == 2
    w.undo_action.trigger()
    assert which(folder) == "a" and sources_shown(w)[1] == 1


def test_only_some_fantasy_kits_are_a_set_too(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    accept_new(w, tmp_path, "a", "p1", "g1")
    w.deploy_action.trigger()
    accept_new(w, tmp_path, "b", "p1", whole=False)
    assert sources_shown(w)[0][1:] == ["Fantasy kits #1 (in the game)", "Fantasy kits #2 (Home)"]
    assert sources_shown(w)[1] == 2
    w.deploy_action.trigger()
    assert sources_shown(w)[0][1:] == ["Fantasy kits #1", "Fantasy kits #2 (Home) (in the game)"]
    choose_source(w, "Fantasy kits #1")
    assert sources_shown(w)[1] == 1
    choose_source(w, "Fantasy kits #2")
    assert w.staging.changes == []


def with_folder(qtbot, game, tmp_path):
    """Bologna with the fantasy kits of a set in the game, so in a kitserver folder, and another set waiting"""
    w = bologna(qtbot, game)
    accept_new(w, tmp_path, "a", "p1", "p3", "g1")
    w.deploy_action.trigger()
    accept_new(w, tmp_path, "b", "p1", "p3", "g1")
    return w


def staged_kits(w):
    return sorted((c.slot, c.source.split(": ")[0]) for c in w.staging.changes)


def test_only_one_of_the_new_fantasy_kits_kept_out(qtbot, game, tmp_path, dialogs, closed_game):
    """the button is under one kit: it is about that one"""
    w = with_folder(qtbot, game, tmp_path)
    asked = len(dialogs.asked)
    card = w.page.cards[1]
    assert (card.kit.slot, card.discard_button.text()) == ("p3", "Remove from deploy")
    card.discard_button.click()
    assert len(dialogs.asked) == asked
    assert staged_kits(w) == [("g1", "Fantasy kits #2"), ("p1", "Fantasy kits #2")]
    assert [(c.kit.slot, c.pending) for c in w.page.cards] == [("p1", True), ("p3", False), ("g1", True)]
    assert w.page.cards[0].source.text() == "Fantasy kits #2, not deployed yet"
    assert buttons(w) == {"p1": "Remove from deploy", "p3": "Add to deploy", "g1": "Remove from deploy"}
    card = w.page.cards[1]
    assert (card.source.text(), card.version_box.currentText()) == ("Fantasy kits #2, not in deploy", "Fantasy kits #2")
    card.add_button.click()
    assert [s for s, _ in staged_kits(w)] == ["g1", "p1", "p3"]
    w.page.cards[1].discard_button.click()
    w.deploy_action.trigger()
    assert set(buttons(w).values()) == {"Active in game", "Active in game (fixed)"}  # the page shows the game again
    folder = game / "SiderAddons" / "content" / "kits" / "FLKitsManager" / "186 Bologna FC"
    marks = {s: (folder / s / "fantasy.txt").read_text(encoding="utf-8").split("Kept as: ")[1] for s in ("p1", "p3")}
    assert marks == {"p1": "Fantasy kits #2\n", "p3": "Fantasy kits #1\n"}
    assert [c.version_box.currentText() for c in w.page.cards] == [
        "Fantasy kits #2 · in the game",
        "Fantasy kits #1 · in the game",
        "Fantasy kits #2 · in the game",
    ]


def test_a_source_removed_from_deploy(qtbot, game, tmp_path, dialogs, closed_game):
    w = with_folder(qtbot, game, tmp_path)
    w.staging.clear()
    choose_source(w, "Game")
    assert buttons(w) == {"p1": "Remove all from deploy"}
    dialogs.file = str(new_texture(tmp_path, NEWER))
    w.page.cards[0].replace_button.click()
    assert buttons(w) == {"p1": "Remove from deploy"}
    w.page.cards[0].discard_button.click()  # what is under it goes in
    assert buttons(w) == {"p1": "Remove all from deploy"}
    w.page.cards[0].discard_button.click()
    assert w.staging.changes == [] and buttons(w)["p1"] == "Add all to deploy"
    assert w.page.source_box.currentData() == "Game"
    assert w.page.cards[0].source.text().endswith(", not in deploy")
    w.page.cards[0].add_button.click()
    assert w.staging.source_for(186).source == "Game"
    w.page.cards[0].discard_button.click()
    assert w.page.cards[0].version_box.currentText() == "Another kit (not a version)"
    choose_kit(w, 0, "Fantasy kits #1")  # the one in the game
    assert buttons(w) == {"p1": "Active in game", "p3": "Active in game", "g1": "Active in game (fixed)"}


def choose_kit(w, n, name):
    box = w.page.cards[n].version_box
    box.activated.emit(box.findData(name))


def test_one_kit_of_a_fantasy_set_chosen_alone(qtbot, game, tmp_path, dialogs, closed_game):
    w = with_folder(qtbot, game, tmp_path)
    choose_source(w, "Fantasy kits #1")  # the one in the game: nothing waits
    assert staged_kits(w) == []
    choose_kit(w, 0, "Fantasy kits #2")
    assert staged_kits(w) == [("p1", "Fantasy kits #2")]
    assert not w.page.cards[0].delete_actions and not w.page.cards[0].edit_actions  # not made from photos
    choose_kit(w, 0, "Fantasy kits #1")
    assert staged_kits(w) == []
    choose_source(w, "Fantasy kits #2")
    choose_kit(w, 2, "Fantasy kits #1")  # all but the goalkeeper's
    assert staged_kits(w) == [("p1", "Fantasy kits #2"), ("p3", "Fantasy kits #2")]


def test_a_kit_that_is_no_version_beside_the_fantasy_ones(qtbot, game, tmp_path, dialogs, closed_game):
    w = with_folder(qtbot, game, tmp_path)
    w.staging.clear()
    dialogs.file = str(new_texture(tmp_path, NEWER))
    w.page.cards[0].replace_button.click()
    assert w.page.cards[0].version_box.currentText() == "Another kit (not a version)"
    w.deploy_action.trigger()
    assert w.page.cards[0].version_box.currentText() == "current kit · in the game"
    choose_kit(w, 0, "Fantasy kits #2")
    assert staged_kits(w) == [("p1", "Fantasy kits #2")]
    choose_kit(w, 0, "current kit")
    assert staged_kits(w) == []


def delete_shown(w, dialogs, n):
    """Remove kit… on a card, with what was asked"""
    w.page.cards[n].remove_button.click()
    return dialogs.asked[-1]


def deletable(w):
    return [c.kit.slot for c in w.page.cards if c.remove_button.isEnabled()]


def test_a_kit_of_a_fantasy_set_is_deleted_from_the_disk(qtbot, game, tmp_path, dialogs, closed_game):
    w = with_folder(qtbot, game, tmp_path)
    assert deletable(w) == ["p1", "p3"]  # a set keeps its last goalkeeper's kit
    dialogs.answers = [False]
    assert "Third kit of Bologna FC, of Fantasy kits #2, from the disk?" in delete_shown(w, dialogs, 1)
    assert deletable(w) == ["p1", "p3"]
    delete_shown(w, dialogs, 1)
    assert staged_kits(w) == [("g1", "Fantasy kits #2"), ("p1", "Fantasy kits #2")]
    assert [k.slots for k in main_window.kept.sets(main_window.settings.home(), 186)] == [
        ("p1", "p3", "g1"),
        ("p1", "g1"),
    ]
    assert buttons(w)["p3"] == "Active in game" and deletable(w) == []  # the game's; the last shirt of the set
    choose_source(w, "Fantasy kits #1")
    assert deletable(w) == []  # in the game


def test_a_kit_of_a_set_for_a_team_with_the_games_own_kits_is_deleted(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    accept_new(w, tmp_path, "a", "p1", "p3", "g1")
    delete_shown(w, dialogs, 1)
    assert w.staging.team_for(186) and [c.kit.slot for c in w.page.cards] == ["p1", "g1"] and deletable(w) == []
    w.deploy_action.trigger()
    assert [c.kit.slot for c in w.page.cards] == ["p1", "g1"]


def test_other_kits_are_deleted_from_the_disk(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    assert deletable(w) == []  # the game's own
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    assert "waiting for Deploy" in delete_shown(w, dialogs, 0)
    assert w.staging.changes == [] and buttons(w) == {"p1": "Active in game (fixed)"}
    assert new_texture(tmp_path).is_file()
    w.page.cards[0].replace_button.click()
    w.page.cards[0].discard_button.click()
    assert "not in deploy" in delete_shown(w, dialogs, 0) and w.staging.aside.changes == []


def test_a_version_made_from_photos_is_deleted_from_the_disk(qtbot, game, photo_dialogs, dialogs):
    w = bologna(qtbot, game)
    make_versions(w, photo_dialogs, (0, 0, 255), (0, 255, 0))
    assert "version mapping 2 (its photos too)" in delete_shown(w, dialogs, 0)
    assert [v.name for v in w._versions(186).list("p1")] == ["default", "mapping 1"]
    assert [c.slot for c in w.staging.changes] == ["p2"]  # the other kit still waits


def test_a_kit_turned_off_is_deleted_from_the_disk(qtbot, game, tmp_path, dialogs, closed_game):
    w = with_folder(qtbot, game, tmp_path)
    w.staging.clear()
    w.show_team(186)
    w.page.cards[1].active_box.click()
    assert deletable(w) == []  # still in the game
    w.deploy_action.trigger()
    assert deletable(w) == ["p3"]
    assert "turned off" in delete_shown(w, dialogs, 1) and [c.kit.slot for c in w.page.cards] == ["p1", "g1"]
    w.undo_action.trigger()
    assert [c.kit.slot for c in w.page.cards] == ["p1", "p3", "g1"]


def test_a_kit_that_cannot_be_deleted_from_the_disk(qtbot, game, tmp_path, dialogs, closed_game, monkeypatch):
    w = with_folder(qtbot, game, tmp_path)

    def locked(*_):
        raise PermissionError("in use")

    monkeypatch.setattr(main_window.kept, "delete_kit", locked)
    delete_shown(w, dialogs, 1)
    assert dialogs.warnings[-1] == "The kit cannot be deleted: in use"


def test_the_teams_waiting_for_deploy_are_found_again_when_the_app_opens(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    assert not w.waiting_action.isEnabled()
    accept_new(w, tmp_path, "a", "p1", "g1")
    again = make_window(qtbot, game_dir=game)
    again.show_side(False)
    assert again.waiting_action.isEnabled()
    again.waiting_action.trigger()
    assert not again.sides.isHidden() and again.sides.currentWidget() is again.tree
    assert again.tree.waiting == again.tree.shown == {186}
    again.deploy_action.trigger()
    assert again.tree.shown == set() and not again.waiting_action.isEnabled()


def test_fantasy_sets_are_deleted_by_hand(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    assert not w.page.delete_kept_button.isVisibleTo(w)
    for name in "abc":
        accept_new(w, tmp_path, name, "p1", "g1")
    assert list(w.page.delete_kept_actions) == ["Fantasy kits #1", "Fantasy kits #2"]  # not the one waiting
    dialogs.answers = [False]
    w.page.delete_kept_actions["Fantasy kits #2"].trigger()
    assert "for good" in dialogs.asked[-1] and w.page.source_box.count() == 4
    w.page.delete_kept_actions["Fantasy kits #2"].trigger()
    assert sources_shown(w)[0][1:] == ["Fantasy kits #1", "Fantasy kits #3"]


def test_the_fantasy_kits_of_before_the_sets_are_kept_when_others_come(qtbot, game, tmp_path, dialogs, closed_game):
    w = bologna(qtbot, game)
    w.staging.add_team(186, "Bologna FC", fantasy_kits(tmp_path, "p1", "g1"), "Fantasy kits: Bologna FC")
    w._changes_made()
    assert sources_shown(w)[0][-1] == "Fantasy kits"
    w.deploy_action.trigger()
    accept_new(w, tmp_path, "b", "p1", "g1")
    w.deploy_action.trigger()
    assert sources_shown(w)[0] == ["Game: the game's own kits", "Fantasy kits", "Fantasy kits #1 (in the game)"]
    choose_source(w, "Fantasy kits")
    assert w.page.cards[0].source.text() == "Fantasy kits, not deployed yet"


def test_teams_ticked_in_the_list_get_fantasy_kits(qtbot, game, dialogs, fantasy):
    w = make_window(qtbot)
    assert not w.choose_teams_action.isEnabled()
    w.open_game(kit_game(game))
    w.show_side(False)
    w.choose_teams_action.trigger()
    assert w.tree.choosing and not w.sides.isHidden()
    w.tree.ticked = {186, 98}
    w.tree._count()
    w.tree.make_button.click()
    until(qtbot, w, "choice")
    assert len(w.fantasy_window.rows) == 2 and w.tree.choosing  # still there, for a change of mind
    w.fantasy_window.start_button.click()
    assert not w.tree.choosing and not w.choose_teams_action.isChecked()
    until(qtbot, w, "over")
    dialogs.answers = [False]
    w.make_fantasy_kits([98])
    assert "made for 1 team are not accepted yet" in dialogs.asked[-1] and w.fantasy_window.stage == "over"
    w.make_fantasy_kits([98])
    until(qtbot, w, "choice")
    assert list(w.fantasy_window.rows) == [98]
    w.fantasy_window.cancel_button.click()
    assert not w.fantasy_progress_action.isEnabled()


def test_posters_of_the_teams_ticked(qtbot, game, dialogs, tmp_path, monkeypatch):
    asked, go = [], threading.Event()

    def make_chosen(folder, teams, view, out, kind, tell, stop, jobs):
        asked.append((folder, sorted(teams), view, out, kind))
        go.wait(5)

    monkeypatch.setattr(main_window.make_poster, "make_chosen", make_chosen)
    w = make_window(qtbot)
    assert not w.choose_posters_action.isEnabled()
    w.open_game(kit_game(game))
    w.choose_teams_action.trigger()
    w.choose_posters_action.trigger()  # one or the other
    assert w.tree.purpose == "posters" and not w.choose_teams_action.isChecked() and w.tree.choosing
    w.tree.ticked = {186, 98}
    w.tree._count()
    w.tree.make_button.click()
    page = w.poster_window
    assert page.isVisible() and page.stage == "choice" and w.tree.choosing
    page.set_folder(str(tmp_path))
    page.start_button.click()
    assert not w.tree.choosing and not w.choose_posters_action.isChecked()
    qtbot.waitUntil(lambda: asked != [])
    assert asked[0] == (game, [98, 186], View(), tmp_path, "png")
    w.make_posters([186])
    assert "wait" in w.statusBar().currentMessage() and page.stage == "running"
    dialogs.answers = [False]
    assert not w.close() and "Posters are being made" in dialogs.asked[-1]
    go.set()
    qtbot.waitUntil(lambda: page.stage == "over")
    page.close_button.click()
    w.posters_action.trigger()
    assert page.isVisible()
    w.make_posters([186])
    assert page.stage == "choice"
    w.choose_teams_action.trigger()
    w.choose_teams_action.trigger()
    assert not w.tree.choosing


def test_the_posters_made_before_can_be_looked_at(qtbot, dialogs, tmp_path, monkeypatch):
    """also those of the command line: the first time their folder is asked, then it is remembered"""
    Image.new("P", (2560, 1440)).save(tmp_path / "Laos.png")
    answers = ["", str(tmp_path)]
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: answers.pop(0))
    w = make_window(qtbot)
    w.posters_action.trigger()  # also without a game
    assert not w.poster_window.isVisible()  # no folder: nothing to look at
    w.posters_action.trigger()
    assert w.poster_window.isVisible() and w.poster_window.posters.name.text() == "1 of 1: Laos.png"
    w.poster_window.kind_used.emit("jpg")
    w = make_window(qtbot)
    w.posters_action.trigger()
    assert (
        answers == [] and w.poster_window.posters.name.text() == "1 of 1: Laos.png" and w.poster_window.stage == "empty"
    )
    assert w.poster_window.kind() == "jpg"


def test_the_folder_of_the_posters_is_chosen_from_the_menu(qtbot, dialogs, tmp_path, monkeypatch):
    Image.new("P", (2560, 1440)).save(tmp_path / "Laos.png")
    asked, answers = [], ["", str(tmp_path)]
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: asked.append(a[2]) or answers.pop(0))
    w = make_window(qtbot)
    w.posters_folder_action.trigger()
    assert settings.load().poster_folder is None  # not chosen: as before
    w.posters_folder_action.trigger()
    assert settings.load().poster_folder == str(tmp_path) and not w.poster_window.isVisible()
    w.posters_action.trigger()
    assert w.poster_window.posters.name.text() == "1 of 1: Laos.png"
    w.poster_window.stage = "running"
    w.posters_folder_action.trigger()  # they are going there
    assert "being made" in w.statusBar().currentMessage() and len(asked) == 2
    w.poster_window.stage = "empty"


def test_the_posters_have_a_window_of_their_own(qtbot, dialogs, tmp_path):
    settings.save(settings.Settings(poster_folder=str(tmp_path)))
    w = make_window(qtbot)
    w.posters_action.trigger()
    page = w.poster_window
    assert page.parent() is None
    page.showMaximized()
    page.setWindowState(page.windowState() | Qt.WindowMinimized)
    w.posters_action.trigger()  # as large as it was
    assert page.isVisible() and not page.isMinimized() and page.isMaximized()
    assert w.close() and not page.isVisible()  # it goes with the app


def test_closing_the_app_stops_the_posters(qtbot, game, dialogs, tmp_path, monkeypatch):
    stopped = []
    monkeypatch.setattr(main_window.make_poster, "make_chosen", lambda *a: stopped.append(a[6].wait(5)))
    w = make_window(qtbot)
    w.open_game(kit_game(game))
    w.make_posters([186])
    w.poster_window.set_folder(str(tmp_path))
    w.poster_window.start_button.click()
    assert w.close()
    qtbot.waitUntil(lambda: stopped == [True])


def test_claude_looks_at_the_fantasy_kits(qtbot, game, dialogs, fantasy, home, monkeypatch):
    """asked for on the page: it is shown the kits, those it corrects are made again; the choice is remembered"""
    first = {"186": {"problems": ["a torn sleeve"], "fixes": [{"fix": "no_logo", "mark": "sponsor"}]}}
    answers = [json.dumps(first), '{"186": {"problems": []}}', "{}"]
    fake = FakeClaude(answer=lambda prompt, folder: answers.pop(0))
    use_fake_claude(monkeypatch, fake)
    (home / "fantasy" / "check").mkdir(parents=True)
    monkeypatch.setattr(main_window.check, "picture", lambda made, data, file: file)
    correction = ("no_logo", "wd_acme", "seen by Claude")
    monkeypatch.setattr(main_window.check, "correction", lambda made, fix: correction)
    w = bologna(qtbot, game)
    qtbot.waitUntil(lambda: w.claude is not None)
    w.make_fantasy_kits([186])
    until(qtbot, w, "choice")
    page = w.fantasy_window
    page.claude_box.setChecked(True)
    page.model_box.setCurrentIndex(page.model_box.findData("opus"))
    page.start_button.click()
    until(qtbot, w, "over")
    assert [r["model"] for r in fake.runs] == ["claude-opus-5-5"] * 2 and len(fantasy.jobs) == 2
    assert "wd_acme" in (home / "fantasy" / "corrections.json").read_text(encoding="utf-8")
    assert "corrected by Claude" in page.items[186].text(2)
    assert [r.kind for r in claude_run.runs(home)] == ["fantasy check"] * 2
    assert settings.load().fantasy_check and settings.load().fantasy_check_model == "opus"

    page.tree.setCurrentItem(page.items[186])
    monkeypatch.setattr(ClaudeRunDialog, "exec", lambda self: QDialog.Rejected)
    page.check_button.click()
    assert len(fake.runs) == 2
    monkeypatch.setattr(ClaudeRunDialog, "exec", lambda self: QDialog.Accepted)
    page.check_button.click()
    until(qtbot, w, "over")
    assert len(fake.runs) == 3 and "not checked" in page.items[186].text(2)


def test_posters_of_the_new_fantasy_kits(qtbot, game, dialogs, fantasy, tmp_path, monkeypatch):
    asked, answers = [], [0, 1, ValueError("no room")]

    def make_new(folder, made, out, kind, say, jobs):
        asked.append((folder, list(made), out, kind))
        say("error: a poster was not made: disk")
        if isinstance(what := answers.pop(0), Exception):
            raise what
        return what

    monkeypatch.setattr(main_window.make_poster, "make_new", make_new)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: "")
    w = bologna(qtbot, game)
    w.make_fantasy_kits([186])
    until(qtbot, w, "choice")
    button = w.fantasy_window.poster_button
    w.fantasy_window.start_button.click()
    until(qtbot, w, "over")
    button.click()
    assert asked == []  # no folder chosen
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(tmp_path / "posters"))
    w._save(poster_format="webp")  # chosen the last time in the page of the posters
    button.click()
    assert button.isEnabled() and asked == [(game, [186], tmp_path / "posters", "webp")] and dialogs.warnings == []
    assert "posters" in w.statusBar().currentMessage()
    for text in ("error: a poster was not made: disk", "no room"):
        button.click()
        assert button.isEnabled() and dialogs.warnings[-1] == text


def test_the_corrections_of_the_fantasy_kits(qtbot, game, home, monkeypatch):
    shown = []
    monkeypatch.setattr(main_window.CorrectionsDialog, "exec", lambda self: shown.append(self))
    w = make_window(qtbot)
    w.fantasy_corrections_action.trigger()
    assert shown[0].data == home / "fantasy" and shown[0].name(186) == "186"
    w.open_game(kit_game(game))
    w.fantasy_corrections_action.trigger()
    assert shown[1].name(186) == "Bologna FC" and shown[1].name(1) == "1"


def test_a_choice_cancelled_while_the_kits_are_looked_at(qtbot, game, fantasy, monkeypatch):
    later = []
    w = bologna(qtbot, game)
    monkeypatch.setattr(main_window, "run_in_thread", lambda work, done, failed: later.append(lambda: done(work())))
    w.make_fantasy_kits([186])
    w.fantasy_window.cancel_button.click()
    w.make_fantasy_kits([98])
    later[0]()  # the first answer comes late
    assert w.fantasy_window.stage == "looking"
    later[1]()
    assert list(w.fantasy_window.rows) == [98]


def test_kits_that_cannot_be_read(qtbot, game, dialogs, fantasy):
    w = bologna(qtbot, game)
    fantasy.wrong = OSError("locked")
    w.make_fantasy_kits([186])
    qtbot.waitUntil(lambda: dialogs.warnings == ["The kits of the teams cannot be read: locked"])
    assert w.fantasy_window.stage == "empty"
    w.tree.fake_action.setChecked(True)
    qtbot.waitUntil(lambda: len(dialogs.warnings) == 2)
    assert not w.tree.fake_action.isChecked()


def test_the_teams_with_fake_kits_are_looked_for_when_asked(qtbot, game, fantasy, monkeypatch):
    w = bologna(qtbot, game)
    w.tree.fake_action.setChecked(True)
    qtbot.waitUntil(lambda: w.tree.fake == {186})
    assert w.tree.shown == {186}
    later = []
    monkeypatch.setattr(main_window, "run_in_thread", lambda work, done, failed: later.append(lambda: done(work())))
    w.reload()
    w.reload()
    later[0]()  # of the catalog before
    assert w.tree.fake is None
    later[1]()
    assert w.tree.fake == {186}


def test_many_teams_are_looked_at_by_more_processes(fantasy, monkeypatch, tmp_path):
    monkeypatch.setattr(main_window, "ProcessPoolExecutor", lambda n: contextlib.nullcontext(f"{n} processes"))
    team = main_window.catalog.Team
    main_window._looks(tmp_path, [team(i, "T", "T", None, None, None) for i in range(31)])
    assert fantasy.pools == [f"{main_window._workers()} processes"]


def test_kits_accepted_that_cannot_be_staged(qtbot, game, fantasy, monkeypatch):
    w = make_window(qtbot, game_dir=kit_game(game))
    w.make_fantasy_kits([186])
    until(qtbot, w, "choice")
    w.fantasy_window.start_button.click()
    until(qtbot, w, "over")

    def broken(*a):
        raise OSError("disk full")

    monkeypatch.setattr(main_window.accept, "stage", broken)
    w.fantasy_window.accept_button.click()
    assert "disk full" in w.fantasy_window.items[186].toolTip(2) and len(w.fantasy_window.ready()) == 1


def test_closing_the_app_with_fantasy_kits_not_finished_asks(qtbot, game, dialogs, fantasy):
    w = bologna(qtbot, game)
    w.show()
    w.make_fantasy_kits([186])
    until(qtbot, w, "choice")
    fantasy.hold.clear()
    w.fantasy_window.start_button.click()
    dialogs.answers = [False]
    assert not w.close() and dialogs.asked[-1].startswith("Fantasy kits are being made.")
    fantasy.hold.set()
    until(qtbot, w, "over")
    assert not fantasy.stopped.is_set()
    dialogs.answers = [False, True]
    assert not w.close() and "made for 1 team are not accepted yet" in dialogs.asked[-1]
    assert w.close() and w.fantasy_window.stop.is_set()
    assert make_window(qtbot).close()  # nothing to ask


# --- name and numbers of a kit ---------------------------------------------------------------------------------------


@pytest.fixture
def lettered(monkeypatch):
    """the window of the name and numbers, not shown: `change` is what the user does in it"""
    state = {"change": lambda writings: writings.put("NameY", 34), "accept": True, "seen": []}

    def exec_(dialog):
        state["seen"].append(dialog)
        state["change"](dialog.lettering)
        return QDialog.Accepted if state["accept"] else QDialog.Rejected

    monkeypatch.setattr(LetteringDialog, "exec", exec_)
    return state


def with_config(game, slots=("p1", "p2")):
    """the fake game, Bologna with whole kits in a kitserver folder"""
    fake_game(game)
    folder = game / "SiderAddons" / "content" / "kits" / "Serie A" / "Bologna"
    for i, s in enumerate(slots):
        (folder / s).mkdir(parents=True)
        (folder / s / "config.txt").write_text(f"KitFile=u0186{s}\nNameY=31\n", encoding="utf-8")
        kit = Image.new("RGBA", (64, 64), (0, 60 + 60 * i, 0, 255))
        (folder / s / f"u0186{s}.ftex").write_bytes(ftex_write.encode(kit))
    (folder.parent.parent / "map.txt").write_text('186,"Serie A\\Bologna"\n', encoding="utf-8")
    return folder


def staged_config(w, slot="p1"):
    return (w.staging.path(w.staging.for_team(186)[slot]) / "config.txt").read_text(encoding="utf-8")


def test_the_games_own_kits_have_no_name_and_numbers_to_change(qtbot, game):
    w = bologna(qtbot, game)
    assert all(c.lettering_button.isHidden() for c in w.page.cards)


def test_the_name_and_numbers_changed_wait_for_deploy(qtbot, game, lettered, tmp_path, dialogs):
    folder = with_config(game)
    w = make_window(qtbot, game_dir=game)
    w.show_team(186)
    card = w.page.cards[0]
    assert not card.lettering_button.isHidden()
    lettered["accept"] = False
    card.lettering_button.click()
    assert w.staging.changes == []
    lettered["accept"] = True
    card.lettering_button.click()
    assert lettered["seen"][-1].windowTitle() == "Name and numbers · Bologna FC, Home"
    change = w.staging.for_team(186)["p1"]
    assert (change.kind, change.source) == ("kit", "Name and numbers") and "NameY=34" in staged_config(w)
    assert w.page.cards[0].source.text() == "New kit from Name and numbers, not deployed yet"
    assert "NameY=31" in (folder / "p1" / "config.txt").read_text(encoding="utf-8")  # the game's: untouched
    lettered["change"] = lambda writings: writings.put("BackNumberY", 5)
    w.page.cards[0].lettering_button.click()  # changed again: from the kit that waits
    assert "NameY=34" in staged_config(w) and "BackNumberY=5" in staged_config(w)


def test_the_name_and_numbers_of_a_new_texture_that_waits(qtbot, game, lettered, tmp_path, dialogs):
    with_config(game)
    w = make_window(qtbot, game_dir=game)
    w.show_team(186)
    dialogs.file = str(new_texture(tmp_path))
    w.page.cards[0].replace_button.click()
    new = w.staging.path(w.staging.for_team(186)["p1"]).read_bytes()
    w.page.cards[0].lettering_button.click()
    change = w.staging.for_team(186)["p1"]
    assert change.kind == "kit" and change.source == dialogs.file and "NameY=34" in staged_config(w)
    assert w.staging.texture_path(change).read_bytes() == new


def test_the_name_and_numbers_of_kits_that_are_all_new(qtbot, game, lettered, tmp_path):
    folder = with_config(game)
    w = make_window(qtbot, game_dir=game)
    w.staging.add_team(186, "Bologna FC", folder, "Fantasy: x")
    w.show_team(186)
    w.page.cards[1].lettering_button.click()
    assert "NameY=34" in staged_config(w, "p2") and w.staging.team_for(186) is not None


def test_a_kit_whose_name_and_numbers_cannot_be_read(qtbot, game, lettered, dialogs):
    folder = with_config(game)
    w = make_window(qtbot, game_dir=game)
    w.show_team(186)
    (folder / "p1" / "u0186p1.ftex").write_bytes(b"broken")
    w.page.cards[0].lettering_button.click()
    assert "cannot be changed" in dialogs.warnings[0] and w.staging.changes == []


def test_the_folder_of_the_sponsors_is_remembered(
    qtbot, game, dialogs, closed_game, fantasy, home, tmp_path, monkeypatch
):
    w = bologna(qtbot, game)
    w.page.fantasy_button.click()
    until(qtbot, w, "choice")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(tmp_path))
    w.fantasy_window.folder_button.click()
    assert (settings.load().sponsor_folder, settings.load().sponsors) == (str(tmp_path), "first")
    assert w.fantasy_window.sponsors.teams() == w.catalog.teams


def test_help_checks_for_updates(qtbot, monkeypatch):
    w = make_window(qtbot)
    did = []
    monkeypatch.setattr(w.updates, "check", lambda asked: did.append(asked))
    w.update_action.trigger()
    assert did == [True]
