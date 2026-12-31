from PySide6.QtCore import Qt
from conftest import buttons_without_tooltip
from test_export import kits_game

from flkm.export_dialog import NO_FOLDER, ExportDialog


def find(d, *path):
    item = next(
        d.tree.topLevelItem(i) for i in range(d.tree.topLevelItemCount()) if d.tree.topLevelItem(i).text(0) == path[0]
    )
    for name in path[1:]:
        item = next(item.child(i) for i in range(item.childCount()) if item.child(i).text(0) == name)
    return item


def test_checking_a_league_checks_its_teams(qtbot, game):
    d = ExportDialog(kits_game(game))
    qtbot.addWidget(d)
    assert d.count.text() == "0 teams checked, 0 with kits to export" and not d.export_button.isEnabled()
    find(d, "UEFA", "Italy", "Serie A").setCheckState(0, Qt.Checked)
    assert d.team_ids() == [2, 1]  # Inter, Milan
    assert d.count.text() == "2 teams checked, 2 with kits to export" and d.export_button.isEnabled()
    d.export_button.click()
    assert d.result() == ExportDialog.Accepted


def test_teams_without_a_kit_folder_are_grey_and_not_enough(qtbot, game):
    d = ExportDialog(kits_game(game))
    qtbot.addWidget(d)
    bari = find(d, "UEFA", "Italy", "Serie B", "Bari")
    assert bari.toolTip(0) == NO_FOLDER and find(d, "UEFA", "Italy", "Serie A", "Milan").toolTip(0) == ""
    bari.setCheckState(0, Qt.Checked)
    find(d, "UEFA", "Italy", "No league", "Italy").setCheckState(0, Qt.Checked)
    assert d.count.text() == "2 teams checked, 0 with kits to export" and not d.export_button.isEnabled()


def test_a_whole_nation(qtbot, game):
    d = ExportDialog(kits_game(game))
    qtbot.addWidget(d)
    find(d, "UEFA", "France").setCheckState(0, Qt.Checked)
    assert d.team_ids() == [4]


def test_for_football_manager_every_team_will_do_and_the_images_are_chosen(qtbot, game):
    d = ExportDialog(kits_game(game), fm=True)
    qtbot.addWidget(d)
    assert buttons_without_tooltip(d) == [] and d.formats() == ("2d", "3d")
    bari = find(d, "UEFA", "Italy", "Serie B", "Bari")
    assert bari.toolTip(0) == "" and not d.export_button.isEnabled()
    bari.setCheckState(0, Qt.Checked)
    assert d.count.text() == "1 teams checked" and d.export_button.isEnabled()
    d.format_boxes["2d"].setChecked(False)
    assert d.formats() == ("3d",) and d.export_button.isEnabled()
    d.format_boxes["3d"].setChecked(False)
    assert not d.export_button.isEnabled()
