"""The team list: a tree federation > country > league > team with the number of teams of each group, and a search box
(name or id) that shows only the teams found, opened up when they are few. Choosing a team tells the window which.
The Sources filter shows only the teams with kits from the sources ticked (all of them with 'Only these sources', the
ones in the game with 'Kits in the game now')."""

from PySide6.QtCore import Qt

from conftest import buttons_without_tooltip
from flkm import kit_sources
from flkm.catalog import Catalog, Team
from flkm.team_page import PENDING_COLOUR
from flkm.team_tree import TeamTree

TEAMS = [
    Team(186, "Bologna FC", "BOL", "Italy D1", "Italy", "UEFA"),
    Team(98, "Inter", "INT", "Italy D1", "Italy", "UEFA"),
    Team(12, "Italy", "ITA", None, "Italy", "UEFA"),
    Team(73947, "Aalborg Boldspilklub", "AAL", "1. division", "Denmark", "UEFA"),
    Team(101, "Austin FC", "AUS", "USA D1", "USA", "CONCACAF"),
    Team(900, "Titans Classics", "TIT", None, None, None),
]


def make_tree(qtbot):
    t = TeamTree()
    qtbot.addWidget(t)
    t.set_catalog(Catalog(None, None, TEAMS))
    return t


def texts(item):
    return [item.child(i).text(0) for i in range(item.childCount())]


def top(tree):
    return [tree.tree.topLevelItem(i) for i in range(tree.tree.topLevelItemCount())]


def test_groups_with_their_number_of_teams(qtbot):
    t = make_tree(qtbot)
    assert [i.text(0) for i in top(t)] == ["CONCACAF (1)", "UEFA (4)", "Other (1)"]
    uefa = top(t)[1]
    assert texts(uefa) == ["Denmark (1)", "Italy (3)"]
    assert texts(uefa.child(1)) == ["Italy D1 (2)", "No league (1)"]
    assert texts(uefa.child(1).child(0)) == ["Bologna FC", "Inter"]
    assert texts(top(t)[2]) == ["Unknown country (1)"]
    assert not uefa.isExpanded()


def test_choosing_a_team_tells_its_id(qtbot):
    t = make_tree(qtbot)
    bologna = top(t)[1].child(1).child(0).child(0)
    assert bologna.toolTip(0) == "id 186 · BOL"
    with qtbot.waitSignal(t.team_selected) as sig:
        t.tree.setCurrentItem(bologna)
    assert sig.args == [186]


def test_choosing_a_group_tells_nothing(qtbot):
    t = make_tree(qtbot)
    chosen = []
    t.team_selected.connect(chosen.append)
    t.tree.setCurrentItem(top(t)[1])
    assert chosen == []


def test_search_shows_only_the_teams_found_opened_up(qtbot):
    t = make_tree(qtbot)
    qtbot.keyClicks(t.search, "bolog")
    assert [i.text(0) for i in top(t)] == ["UEFA (1)"]
    assert top(t)[0].isExpanded() and top(t)[0].child(0).child(0).isExpanded()
    t.search.setText("73947")
    assert texts(top(t)[0].child(0).child(0)) == ["Aalborg Boldspilklub"]
    t.search.clear()
    assert len(top(t)) == 3 and not top(t)[1].isExpanded()


def test_search_without_results_says_so(qtbot):
    t = make_tree(qtbot)
    t.search.setText("zzz")
    assert [i.text(0) for i in top(t)] == ["No team found"]
    assert top(t)[0].flags() & Qt.ItemIsSelectable == Qt.NoItemFlags


def test_select_a_team_by_id(qtbot):
    t = make_tree(qtbot)
    with qtbot.waitSignal(t.team_selected) as sig:
        assert t.select_team(73947) is True
    assert sig.args == [73947] and t.tree.currentItem().text(0) == "Aalborg Boldspilklub"
    assert t.tree.currentItem().parent().isExpanded()  # shown, not hidden in a closed group


def test_select_a_team_that_is_not_in_the_tree(qtbot):
    t = make_tree(qtbot)
    t.search.setText("bologna")
    assert t.select_team(73947) is False and t.select_team(5) is False


def test_without_a_catalog_the_tree_is_empty(qtbot):
    t = TeamTree()
    qtbot.addWidget(t)
    t.search.setText("x")
    assert t.tree.topLevelItemCount() == 0


class FakeIndex:
    """kit_sources.Index: what each team has and what the game uses now"""

    HAVE = {186: {"Game", "fan"}, 98: {"fan", "FLKitsManager"}, 73947: {"_FL26Megapack"}}
    NOW = {186: {"fan"}, 98: {"fan", "FLKitsManager"}, 73947: {"_FL26Megapack"}}

    def all_names(self):
        return ["Game", "FLKitsManager", "_FL26Megapack", "fan"]

    def names(self, team_id):
        return self.HAVE.get(team_id, set())

    def now(self, team_id):
        return self.NOW.get(team_id, {"Game"})


def shown(tree):
    out = []
    for item in top(tree):
        stack = [item]
        while stack:
            i = stack.pop()
            if i.data(0, Qt.UserRole) is not None:
                out.append(i.data(0, Qt.UserRole))
            stack += [i.child(n) for n in range(i.childCount())]
    return sorted(out)


def test_filter_by_sources(qtbot):
    t = make_tree(qtbot)
    t.set_sources(FakeIndex())
    assert (
        list(t.source_actions) == ["Game", "FLKitsManager", "_FL26Megapack", "fan"]
        and t.source_button.text() == "Sources"
    )
    assert shown(t) == [12, 98, 101, 186, 900, 73947]  # nothing ticked: every team
    t.source_actions["fan"].setChecked(True)
    assert shown(t) == [98, 186] and t.source_button.text() == "Sources (1)"
    assert top(t)[0].isExpanded()  # few teams: opened up
    t.only_action.setChecked(True)
    assert shown(t) == []  # both have another source
    t.source_actions["FLKitsManager"].setChecked(True)
    assert shown(t) == [98]
    t.only_action.setChecked(False)
    t.source_actions["FLKitsManager"].setChecked(False)
    t.source_actions["Game"].setChecked(True)
    t.now_action.setChecked(True)
    assert shown(t) == [12, 98, 101, 186, 900]  # Aalborg uses Mod Studio's kits
    t.set_sources(FakeIndex())  # read again: the ticks stay
    assert t.chosen == {"fan", "Game"} and t.source_actions["fan"].isChecked()
    t.show_all()
    assert t.chosen == set() and shown(t) == [12, 98, 101, 186, 900, 73947]


def test_a_tree_without_sources_keeps_every_team(qtbot):
    t = make_tree(qtbot)
    assert t._kept(TEAMS[0]) and kit_sources.GAME == "Game"


# --- the teams that get fantasy kits ---------------------------------------------------------------------------------


def find(tree, text):
    return next(i for i in tree._items() if i.text(0).startswith(text))


def counted(qtbot, tree, text):
    qtbot.waitUntil(lambda: tree.count_label.text() == text, timeout=2000)


def test_the_search_finds_leagues_and_countries_too(qtbot):
    t = make_tree(qtbot)
    t.search.setText("1. div")
    assert shown(t) == [73947]
    t.search.setText("ital")
    assert shown(t) == [12, 98, 186]


def test_a_right_click_offers_fantasy_kits_for_what_is_under_it(qtbot, monkeypatch):
    t = make_tree(qtbot)
    asked, menus, pictured = [], [], []
    t.posters_requested.connect(pictured.append)
    t.fantasy_requested.connect(asked.append)
    for name, text, teams in (
        ("UEFA", "Make fantasy kits for the teams of UEFA (4)…", [73947, 186, 98, 12]),
        ("Italy D1", "Make fantasy kits for the teams of Italy D1 (2)…", [186, 98]),
        ("Inter", "Make fantasy kits for Inter…", [98]),
    ):
        action, posters = t.actions_of(find(t, name))
        assert action.text() == text
        action.trigger()
        assert asked.pop() == teams
        posters.trigger()
        assert pictured.pop() == teams and posters.text() == action.text().replace("fantasy kits for", "posters of")
    monkeypatch.setattr("flkm.team_tree.QMenu.exec", lambda actions, where: menus.append(actions[0].text()))
    t.show()
    t.tree.customContextMenuRequested.emit(t.tree.visualItemRect(find(t, "UEFA")).center())
    assert menus == ["Make fantasy kits for the teams of UEFA (4)…"]
    t.search.setText("zzz")
    t.tree.customContextMenuRequested.emit(t.tree.visualItemRect(top(t)[0]).center())
    assert len(menus) == 1 and t.actions_of(None) == []  # nothing there


def test_teams_ticked_stay_so_while_the_search_changes(qtbot):
    t = make_tree(qtbot)
    asked, ended = [], []
    t.fantasy_requested.connect(asked.append)
    t.choosing_ended.connect(lambda: ended.append(1))
    assert not t.bar.isVisibleTo(t)
    t.choose(True)
    t.choose(True)  # already
    assert t.bar.isVisibleTo(t) and not t.make_button.isEnabled() and t.count_label.text() == "0 leagues, 0 teams"
    find(t, "Aalborg").setCheckState(0, Qt.Checked)
    counted(qtbot, t, "1 league, 1 team")
    t.search.setText("inter")
    counted(qtbot, t, "1 league, 1 team (1 not shown)")
    find(t, "Italy D1").setCheckState(0, Qt.Checked)  # only the teams shown
    counted(qtbot, t, "2 leagues, 2 teams (1 not shown)")
    assert t.ticked == {98, 73947}
    t.search.setText("zzz")
    assert t.count_label.text() == "2 leagues, 2 teams (2 not shown)"
    t.search.clear()
    assert find(t, "Italy D1").checkState(0) == Qt.PartiallyChecked
    assert find(t, "Denmark").checkState(0) == Qt.Checked
    find(t, "Denmark").setCheckState(0, Qt.Unchecked)
    counted(qtbot, t, "1 league, 1 team")
    find(t, "Inter").setExpanded(True)  # nothing to do with the ticks
    t.make_button.click()
    assert asked == [[98]] and t.ticked == {98}  # the ticks stay, for a change of mind
    t.set_catalog(Catalog(None, None, TEAMS[:1]))  # read again: Inter is gone
    assert t.ticked == set()
    find(t, "Bologna").setCheckState(0, Qt.Checked)
    t.cancel_button.click()
    assert ended == [1] and t.ticked == set() and not t.bar.isVisibleTo(t)
    assert find(t, "Bologna").data(0, Qt.CheckStateRole) is None


def test_teams_ticked_for_posters(qtbot):
    t = make_tree(qtbot)
    kits, posters = [], []
    t.fantasy_requested.connect(kits.append)
    t.posters_requested.connect(posters.append)
    t.choose(True, "posters")
    find(t, "Inter").setCheckState(0, Qt.Checked)
    counted(qtbot, t, "1 league, 1 team")
    assert t.make_button.text() == "Make posters…" and "Posters" in t.make_button.toolTip()
    t.make_button.click()
    assert posters == [[98]] and kits == []
    t.choose(True)  # for kits, after all: the ticks stay
    assert t.make_button.text() == "Make kits…" and t.ticked == {98}
    t.make_button.click()
    assert kits == [[98]] and len(posters) == 1


def test_check_boxes_while_no_team_is_found(qtbot):
    t = make_tree(qtbot)
    t.search.setText("zzz")
    t.choose(True)
    assert top(t)[0].data(0, Qt.CheckStateRole) is None  # nothing to tick
    t.search.clear()
    assert find(t, "Inter").checkState(0) == Qt.Unchecked


def test_only_the_teams_with_fake_kits(qtbot):
    t = make_tree(qtbot)
    t.set_sources(FakeIndex())
    wanted = []
    t.fake_wanted.connect(lambda: wanted.append(1))
    t.fake_action.setChecked(True)
    assert wanted == [1] and [i.text(0) for i in top(t)] == ["Looking at the kits the teams wear…"]
    t.set_fake({98, 101})
    assert shown(t) == [98, 101] and t.source_button.text() == "Sources (1)" and wanted == [1]
    t.source_actions["fan"].setChecked(True)
    assert shown(t) == [98]
    t.set_fake(None)  # the game was read again
    assert wanted == [1, 1] and shown(t) == []
    t.show_all()
    assert not t.fake_action.isChecked() and len(shown(t)) == 6


def test_only_the_teams_waiting_for_deploy(qtbot):
    t = make_tree(qtbot)
    t.set_sources(FakeIndex())
    opened = []
    t.team_selected.connect(opened.append)
    t.set_waiting({98, 101})
    assert len(shown(t)) == 6 and t.waiting_action.text() == "Only teams waiting for Deploy (2)"
    orange = [i.data(0, Qt.UserRole) for i in t._items() if i.foreground(0).color().name() == PENDING_COLOUR]
    assert sorted(orange) == [98, 101] and find(t, "Inter").toolTip(0).endswith("waiting for Deploy")
    t.source_actions["fan"].setChecked(True)
    t.search.setText("zzz")
    t.show_waiting()  # whatever was searched or ticked before
    assert shown(t) == [98, 101] and t.source_button.text() == "Sources (1)"
    t.select_team(98)
    t.set_waiting({98})
    assert shown(t) == [98] and t.tree.currentItem().data(0, Qt.UserRole) == 98
    assert opened == [98]  # not opened again
    t.set_waiting(set())
    assert [i.text(0) for i in top(t)] == ["No team waits for Deploy"]
    t.set_waiting({101})
    assert shown(t) == [101]
    t.show_all()
    assert not t.waiting_action.isChecked() and len(shown(t)) == 6


def test_every_button_says_what_it_does(qtbot):
    assert buttons_without_tooltip(make_tree(qtbot)) == []
