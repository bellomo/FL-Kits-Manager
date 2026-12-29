"""The import dialog: the team folders of a kit pack and the game team each one goes to. Sure matches are ticked;
the others wait for the user to check them or choose the team (by id or name)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialogButtonBox, QInputDialog, QMessageBox

from conftest import buttons_without_tooltip
from flkm.catalog import Team
from flkm.import_dialog import ImportDialog
from flkm.pack import Match, PackTeam

BOLOGNA = Team(186, "Bologna FC", "BOL", "Serie A TIM", "Italy", "UEFA")
INTER = Team(119, "Inter Milan", "INT", "Serie A TIM", "Italy", "UEFA")
COMO = Team(4300, "Como 1907", "COM", "Serie A TIM", "Italy", "UEFA")
GAME = [BOLOGNA, INTER, COMO, Team(500, "Real Madrid CF", "RMA", None, None, None)]


def pt(name, slots=("p1", "p2")):
    return PackTeam(f"Serie A/{name}", name, slots, None)


MATCHES = [
    Match(pt("Bologna", ("p1", "p2", "g1")), BOLOGNA, "id and name", True),
    Match(pt("Internazionale", ("p1",)), INTER, "id", False, "named Inter Milan in this game"),
    Match(pt("Zalgiris"), None, "none", False, "no team with this id or name"),
]


def search(text):
    q = text.casefold()
    return [t for t in GAME if q in t.name.casefold() or q == str(t.id)]


def make(qtbot, matches=MATCHES, size=lambda team: 0):
    d = ImportDialog("Serie A Kitpack.zip", matches, search, size)
    qtbot.addWidget(d)
    return d


def cell(d, row, col):
    return d.rows[row].text(col)


def test_rows_show_the_pack_folders_and_their_teams(qtbot):
    d = make(qtbot)
    assert d.windowTitle() == "Import kits from Serie A Kitpack.zip"
    assert [[cell(d, r, c) for c in range(4)] for r in range(3)] == [
        ["Bologna", "Home, Away, Goalkeeper", "Bologna FC (id 186)", "id and name"],
        ["Internazionale", "Home", "Inter Milan (id 119)", "id: named Inter Milan in this game"],
        ["Zalgiris", "Home, Away", "—", "none: no team with this id or name"],
    ]
    assert d.summary.text() == "3 team folders: 1 sure, 1 to check, 1 not in this game. Ticked: 1 team, 3 kits."


def test_only_sure_matches_are_ticked(qtbot):
    d = make(qtbot)
    assert [d.rows[r].checkState(0) == Qt.Checked for r in range(3)] == [True, False, False]
    assert not d.rows[2].flags() & Qt.ItemIsUserCheckable  # no team: nothing to tick
    assert d.chosen() == [(MATCHES[0].pack_team, BOLOGNA)]


def test_ticking_a_row_that_needs_checking(qtbot):
    d = make(qtbot)
    d.rows[1].setCheckState(0, Qt.Checked)
    assert d.chosen() == [(MATCHES[0].pack_team, BOLOGNA), (MATCHES[1].pack_team, INTER)]


def test_the_add_button_needs_a_ticked_row(qtbot):
    d = make(qtbot)
    add = d.buttons.button(QDialogButtonBox.Ok)
    assert add.text() == "Add to changes" and add.isEnabled()
    d.rows[0].setCheckState(0, Qt.Unchecked)
    assert not add.isEnabled()


def test_choose_the_team_by_id(qtbot, monkeypatch):
    d = make(qtbot)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("4300", True))
    d.tree.setCurrentItem(d.rows[2])
    d.choose_button.click()
    assert cell(d, 2, 2) == "Como 1907 (id 4300)" and cell(d, 2, 3) == "chosen"
    assert d.rows[2].checkState(0) == Qt.Checked
    assert d.summary.text() == "3 team folders: 2 sure, 1 to check. Ticked: 2 teams, 5 kits."


def test_choose_the_team_by_name_among_several(qtbot, monkeypatch):
    d = make(qtbot)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("i", True))  # Inter Milan, Real Madrid CF
    asked = []
    monkeypatch.setattr(
        QInputDialog, "getItem", lambda parent, title, label, items, *a, **k: (asked.append(items), items[1], True)[1:]
    )
    d.choose_team(1)
    assert asked == [["Inter Milan (id 119)", "Real Madrid CF (id 500)"]]
    assert cell(d, 1, 2) == "Real Madrid CF (id 500)"


def test_choose_a_team_cancelled_or_not_found(qtbot, monkeypatch):
    d = make(qtbot)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("", False))
    d.choose_team(2)
    assert cell(d, 2, 2) == "—"
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: warnings.append(text))
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Zalgiris", True))
    d.choose_team(2)
    assert warnings == ["No team in the game matches “Zalgiris”."] and cell(d, 2, 2) == "—"
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("i", True))
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **k: ("", False))
    d.choose_team(2)
    assert cell(d, 2, 2) == "—"


def test_double_click_chooses_the_team(qtbot, monkeypatch):
    d = make(qtbot)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("bologna", True))
    d.tree.itemDoubleClicked.emit(d.rows[2], 0)
    assert cell(d, 2, 2) == "Bologna FC (id 186)"


def test_choose_without_a_selected_row_does_nothing(qtbot, monkeypatch):
    d = make(qtbot)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: (_ for _ in ()).throw(AssertionError("not asked")))
    d.tree.setCurrentItem(d.groups["Serie A",])  # a league, not a team
    d.choose_button.click()


def test_folder_at_the_root_of_the_pack(qtbot):
    d = make(qtbot, [Match(PackTeam("", "", ("p1",), None), None, "none", False, "no team with this id or name")])
    assert cell(d, 0, 0) == "(the pack itself)"


def world(qtbot, size=lambda team: 0):
    """two countries, three leagues, in folders of folders"""

    def one(where, name, team, sure=True):
        return Match(PackTeam(f"Pack/kits/{where}/{name}", name, ("p1", "g1"), None), team, "name", sure)

    return make(
        qtbot,
        [
            one("Italy/Serie A", "Bologna", BOLOGNA),
            one("Italy/Serie A", "Inter", INTER, sure=False),
            one("Italy/Serie B", "Como", COMO),
            one("Spain/LaLiga", "Real Madrid", GAME[3]),
            one("Spain/LaLiga", "Zalgiris", None, sure=False),
        ],
        size,
    )


def names(d):
    return [pack_team.name for pack_team, _ in d.chosen()]


def test_of_many_leagues_the_user_ticks_the_ones_wanted(qtbot):
    d = world(qtbot, size=lambda team: 40_000_000)
    assert names(d) == [] and "Tick the leagues" in d.summary.text()
    italy, serie_a, laliga = (d.groups["kits", *k] for k in (("Italy",), ("Italy", "Serie A"), ("Spain", "LaLiga")))
    assert serie_a.parent() is italy and italy.parent() is d.groups["kits",] and d.rows[0].parent() is serie_a
    assert (italy.text(1), serie_a.text(3), laliga.text(3)) == ("3 teams", "1 to check", "1 not in this game")
    italy.setCheckState(0, Qt.Checked)  # the sure ones: the others are for the user to look at
    assert names(d) == ["Bologna", "Como"] and d.rows[1].checkState(0) == Qt.Unchecked
    assert serie_a.checkState(0) == Qt.PartiallyChecked == d.groups["kits",].checkState(0)
    assert d.groups["kits", "Italy", "Serie B"].checkState(0) == Qt.Checked
    assert d.summary.text().endswith("Ticked: 2 teams, 4 kits, 80 MB.")
    d.rows[1].setCheckState(0, Qt.Checked)
    assert serie_a.checkState(0) == Qt.Checked == italy.checkState(0)
    serie_a.setCheckState(0, Qt.Unchecked)
    assert names(d) == ["Como"] and italy.checkState(0) == Qt.PartiallyChecked
    d.groups["kits",].setCheckState(0, Qt.Checked)
    assert names(d) == ["Bologna", "Como", "Real Madrid"]


def test_a_league_with_no_team_sure_is_not_ticked_at_once(qtbot):
    d = make(qtbot, MATCHES[1:])
    group = d.groups["Serie A",]
    group.setCheckState(0, Qt.Checked)
    assert d.chosen() == [] and group.checkState(0) == Qt.Unchecked


def test_looking_for_a_team_a_league_or_a_country(qtbot):
    d = world(qtbot)

    def shown():
        return [r.text(0) for r in d.rows if not r.isHidden()]

    d.search_edit.setText("laLIGA")
    assert shown() == ["Real Madrid", "Zalgiris"] and d.groups["kits", "Italy"].isHidden()
    d.search_edit.setText("inter")  # also by its name in the game
    assert shown() == ["Inter"]
    d.search_edit.setText("italy")
    d.check_box.setChecked(True)
    assert shown() == ["Inter"] and d.groups["kits", "Italy", "Serie B"].isHidden()
    d.check_box.setChecked(False)
    d.search_edit.setText("como")
    d.groups["kits",].setCheckState(0, Qt.Checked)  # only what is shown
    d.search_edit.setText("")
    assert names(d) == ["Como"] and len(shown()) == 5


def test_every_button_has_a_tooltip(qtbot):
    assert buttons_without_tooltip(make(qtbot)) == []
