"""The page of the posters: what it sums up, what it asks the work for, and what it says while the posters are made."""

import threading
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog

from conftest import buttons_without_tooltip
from flkm.catalog import Team
from flkm.make_poster import Poster
from flkm.poster_window import PosterWindow
from flkm.posters.shirts import View

ITALY, OTHER = ("Italy", "Serie A"), ("", "Other teams")
LEAGUES = {
    ITALY: [Team(1, "Alfa ", "", "Serie A", "Italy", None), Team(2, "Beta", "", "Serie A", "Italy", None)],
    OTHER: [Team(9, "Gamma", "", None, None, None)],
}


class Work:
    """makes the posters it is told how"""

    def __init__(self, *said, error=None):
        self.asked, self.said, self.error, self.go = [], said, error, threading.Event()

    def __call__(self, ids, view, folder, kind, tell, stop):
        self.asked.append((ids, view, folder, kind))
        for poster in self.said:
            tell(poster)
        self.go.wait(5)
        if self.error:
            raise self.error
        if stop.is_set():
            tell(Poster(OTHER, "cancelled"))


@pytest.fixture
def page(qtbot, tmp_path):
    def make(work, folder=tmp_path):
        w = PosterWindow(work)
        qtbot.addWidget(w)
        w.choose(LEAGUES)
        w.show()
        w.set_folder(str(folder))
        return w

    return make


def over(qtbot, w):
    w.work.go.set()
    qtbot.waitUntil(lambda: w.stage == "over")
    return {key: item.text(2) for key, item in w.items.items()}


def test_the_choice_is_summed_up(page):
    w = page(Work(), "")
    assert w.title.text() == "2 posters of 3 teams, with the kits they wear now"
    italy = w.items[ITALY]
    assert (italy.text(0), italy.text(1)) == ("Italy - Serie A", "2") and w.items[OTHER].text(0) == "Other teams"
    assert [italy.child(i).text(0) for i in range(2)] == ["Alfa", "Beta"]
    assert w.view() == View() and buttons_without_tooltip(w) == []
    assert not w.open_button.isVisible()  # no folder yet
    w.set_folder("D:/posters")
    assert "posters" in w.start_button.toolTip() and not w.open_button.isVisible()
    assert w.items[ITALY].isExpanded() is False and "No posters" in w.posters.name.text()
    w.cancel_button.click()
    assert not w.isVisible() and w.work.asked == []


def test_the_window_can_be_minimised_and_maximised(page):
    w = page(Work())
    flags = w.windowFlags()
    assert w.windowType() == Qt.Window  # not a dialog of the app: Windows has a place for it in the taskbar
    for button in (Qt.WindowMinimizeButtonHint, Qt.WindowMaximizeButtonHint, Qt.WindowCloseButtonHint):
        assert flags & button


def room(w):
    """what the poster leaves of the window: at its sides, above it and below"""
    picture = w.posters.picture
    above = picture.mapTo(w, picture.rect().topLeft()).y()
    return w.width() - picture.width(), above, w.height() - picture.height() - above


def test_the_poster_has_the_whole_window_but_a_line_below_it(qtbot, page, tmp_path):
    Image.new("P", (2560, 1440)).save(tmp_path / "a.png")
    w = page(Work(Poster(ITALY, "done", "a.png", tmp_path / "a.png"), Poster(OTHER, "done", "a.png")))
    w.resize(1600, 960)
    qtbot.wait(20)
    assert w.tree.isVisible() and room(w)[0] <= 20 and room(w)[1] <= 10  # the options are below it
    w.start_button.click()
    over(qtbot, w)
    qtbot.wait(20)
    assert not w.tree.isVisible()  # all of them are done: nothing to read there
    assert room(w)[0] <= 20 and room(w)[1] <= 10 and room(w)[2] <= 80
    looked = PosterWindow(None, folder=str(tmp_path))  # opened only to look at them
    qtbot.addWidget(looked)
    looked.show()
    assert not looked.title.isVisible()  # nothing was chosen: nothing to say
    qtbot.wait(20)
    assert room(looked)[0] <= 20 and room(looked)[1] <= 10 and room(looked)[2] <= 45


ZONE = ("National teams", "Southern Europe")


def test_with_or_without_the_national_teams(qtbot, page):
    w = page(Work())
    assert not w.teams_buttons["clubs"].isVisible()  # there are none: nothing to choose
    w.choose(LEAGUES | {ZONE: [Team(5, "Italy", "", "National Team", "Italy", None)]})
    assert w.teams_buttons["all"].isVisible() and list(w.items) == [ITALY, OTHER, ZONE]
    w.teams_buttons["clubs"].click()
    assert list(w.items) == [ITALY, OTHER] and w.title.text().startswith("2 posters of 3 teams")
    w.teams_buttons["nationals"].click()
    assert list(w.items) == [ZONE] and w.title.text().startswith("1 poster of 1 team,")
    w.start_button.click()
    over(qtbot, w)
    assert w.work.asked[0][0] == [5]
    w.again_button.click()  # the others are still there to choose
    w.teams_buttons["all"].click()
    assert len(w.items) == 3
    w.teams_buttons["nationals"].click()
    w.choose(LEAGUES)  # other teams, and none is national
    assert list(w.items) == [ITALY, OTHER] and not w.teams_buttons["all"].isVisible()


def test_start_asks_for_the_folder_when_none_was_chosen(qtbot, page, monkeypatch, tmp_path):
    w = page(Work(), "")
    used, answers = [], ["", str(tmp_path)]
    w.folder_used.connect(used.append)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: answers.pop(0))
    w.start_button.click()
    assert w.stage == "choice" and w.folder is None and used == []  # not chosen: nothing begins
    w.start_button.click()
    assert w.stage == "running" and w.folder == tmp_path and used[0] == str(tmp_path)
    over(qtbot, w)
    assert w.work.asked[0][2] == tmp_path and answers == []


def test_the_options_reach_the_work_and_the_page_follows_it(qtbot, page, tmp_path, monkeypatch):
    left_out = "a.png: 1 teams · Italy - Serie A: no kits, left out: Beta"
    Image.new("P", (2560, 1440)).save(tmp_path / "a.png")
    w = page(Work(Poster(ITALY, "done", left_out, tmp_path / "a.png"), Poster(OTHER, "working")))
    begun = []
    w.begun.connect(lambda: begun.append(1))
    w.wear_buttons["socks"].click()
    w.side_buttons["front", "back"].click()
    w.turned_box.click()
    assert w.kind() == "png"
    w.kind_buttons["webp"].click()
    used = []
    w.kind_used.connect(used.append)
    w.start_button.click()
    qtbot.waitUntil(lambda: w.items[OTHER].text(2) == "working")
    assert w.work.asked == [([1, 2, 9], View("socks", ("front", "back"), True), tmp_path, "webp")] and begun == [1]
    assert used == ["webp"]
    assert w.items[ITALY].text(2) == f"done: {left_out}" and w.overall.value() == 2 and not w.choice.isVisible()
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(Path(url.toLocalFile())))
    w.open_button.click()
    assert opened == [tmp_path]
    w.work.said = ()
    assert over(qtbot, w)[OTHER] == "failed"  # never said to be done
    w.again_button.click()  # the options stay as they were
    assert w.stage == "choice" and w.choice.isVisible() and w.view().turned and w.open_button.isVisible()


def test_a_poster_is_shown_when_it_is_done(qtbot, page, tmp_path):
    for name in ("a", "b", "old"):
        Image.new("P", (2560, 1440)).save(tmp_path / f"{name}.png")
    w = page(Work(Poster(ITALY, "done", "b.png", tmp_path / "b.png")))
    assert w.posters.name.text() == "1 of 3: a.png"  # the ones there before can be looked at
    w._clicked(w.items[ITALY])  # not made yet
    assert w.posters.file.stem == "a"
    used = []
    w.folder_used.connect(used.append)
    w.start_button.click()
    qtbot.waitUntil(lambda: w.posters.file.stem == "b")
    assert used == [str(tmp_path)]
    w.posters.play()
    w._said(Poster(OTHER, "done", "old.png", tmp_path / "old.png"))
    assert w.posters.file.stem == "b" and w.posters.playing  # the user is watching
    w._clicked(w.items[ITALY].child(0))
    assert w.posters.file.stem == "b" and not w.posters.playing
    w._clicked(w.items[OTHER])
    assert w.posters.file.stem == "old"
    over(qtbot, w)


def test_the_bar_goes_on_team_by_team(qtbot, page):
    w = page(Work())
    w.start_button.click()
    assert (w.overall.value(), w.overall.maximum(), w.overall.text()) == (0, 3, "0%")
    w._said(Poster(ITALY, "working", teams=1))
    assert w.overall.text() == "33%" and w.items[ITALY].text(2) == "working: 1 of 2 teams"
    w._said(Poster(ITALY, "working", teams=2))
    assert w.overall.text() == "33%"  # its last team counts when the file is there
    w._said(Poster(ITALY, "done", "a.png"))
    assert w.overall.text() == "66%" and w.items[ITALY].text(2) == "done: a.png"
    w._said(Poster(OTHER, "done", "b.png"))
    assert w.overall.text() == "100%"
    over(qtbot, w)


def test_cancel_finishes_only_the_posters_begun(qtbot, page):
    w = page(Work(Poster(ITALY, "done", "a.png")))
    w.start_button.click()
    qtbot.waitUntil(lambda: w.overall.value() == 2)
    w.cancel_button.click()
    assert w.stop.is_set() and not w.cancel_button.isEnabled() and "Finishing" in w.title.text()
    assert over(qtbot, w) == {ITALY: "done: a.png", OTHER: "cancelled"}
    assert w.title.text() == "Posters: 1 done, 1 cancelled"


@pytest.mark.parametrize("error, why", [(ValueError("no game"), "no game"), (ValueError(), "ValueError")])
def test_work_that_stops_says_why(qtbot, page, error, why):
    w = page(Work(error=error))
    w.start_button.click()
    assert over(qtbot, w) == dict.fromkeys(LEAGUES, f"failed: {why}")
    assert w.title.text() == "Posters: 2 failed" and w.tree.isVisible()  # which ones, and why
