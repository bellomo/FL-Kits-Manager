"""The windows of the choices made by hand for the fantasy kits: what they start from, and what they give."""

import json

import pytest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QFileDialog, QMessageBox

from conftest import buttons_without_tooltip
from flkm.fantasy import FantasyError, edit, tables
from flkm.fantasy.job import Look, Made
from flkm.fantasy_edit_dialog import CorrectionsDialog, EditDialog

COLOURS = {"primary": "#000000", "secondary": "#ffffff", "accent": "#ff0000"}


@pytest.fixture
def dialog(tmp_path, qtbot):
    data = tmp_path / "data"
    data.mkdir()

    def show(**fixed):
        info = {"sponsor": {"name": "Pivara"}}
        team = {"colours": COLOURS, "motif": {"kind": "castle", "why": "a castle", "town": "Nis"}, "brand_info": info}
        made = Made(Look(7, "Alfa", "L", "Serbia"), data / "fantasy" / "Serbia", team, tmp_path, ("p1",), True)
        edit.save(made, fixed)
        d = EditDialog(made)
        qtbot.addWidget(d)
        d.show()
        return d

    yield show
    tables.use_own(None)


def put(box, value):
    box.setCurrentIndex(box.findData(value))


def test_nothing_changed(dialog):
    d = dialog()
    assert d.entry() == {} and buttons_without_tooltip(d) == []
    assert d.sponsors["sponsor"].said.text() == "Pivara" and d.motif_said.text() == "a castle"


def test_what_was_chosen_before_stays(dialog):
    fixed = {
        "colours": COLOURS | {"primary": "#112233"},
        "sponsor": {"text": "ACME", "font": "bahnschrift.ttf"},
        "back_sponsor": {"logo": "my_x", "mode": "mono"},
        "sleeve_sponsor": None,
        "motif": {"kind": "arches", "why": "chosen by hand", "town": "Nis"},
        "kits": {"p1": {"recipe": "hoops"}, "p2": {"base": "#ffffff"}},
        "tradition": "stripes",
    }
    assert dialog(**fixed).entry() == fixed
    assert dialog(motif=None).entry() == {"motif": None}


def test_the_choices(dialog, monkeypatch):
    d = dialog()
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: QColor("#123456"))
    d.colour_buttons["primary"].click()
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: QColor())  # cancelled
    d.colour_buttons["accent"].click()
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: QColor("#ffd000"))
    d.colour_buttons["secondary"].click()
    assert "color: black" in d.colour_buttons["secondary"].styleSheet()  # it can be read on yellow
    put(d.sponsors["sponsor"].box, "letters")
    assert d.sponsors["sponsor"].text.isVisible()
    d.sponsors["sponsor"].text.setText(" ACME ")
    put(d.sponsors["back_sponsor"].box, "none")
    put(d.motif, "none")
    put(d.designs["p2"], "hoops")
    got = d.entry()
    assert got["colours"] == COLOURS | {"primary": "#123456", "secondary": "#ffd000"}
    assert got["sponsor"]["text"] == "ACME"
    assert got["back_sponsor"] is None and got["motif"] is None and got["kits"] == {"p2": {"recipe": "hoops"}}
    put(d.motif, "arches")
    assert d.entry()["motif"]["kind"] == "arches"


def test_a_logo_from_a_picture(dialog, monkeypatch):
    d = dialog()
    choice, warned = d.sponsors["sponsor"], []
    put(choice.box, "logo")
    assert choice.said.text() == "none chosen yet" and d.entry() == {}  # left half made
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: warned.append(text))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: ("", ""))
    choice.picture.click()

    def refused(made, picture):
        raise FantasyError("not a picture")

    monkeypatch.setattr(edit, "add_logo", refused)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: ("D:/x.png", ""))
    choice.picture.click()
    assert warned == ["not a picture"]
    monkeypatch.setattr(edit, "add_logo", lambda made, picture: {"logo": f"my_{picture.stem}", "mode": "mono"})
    choice.picture.click()
    assert choice.said.text() == "my_x" and d.entry() == {"sponsor": {"logo": "my_x", "mode": "mono"}}
    put(choice.box, "letters")
    assert d.entry() == {}  # no name


def test_back_to_the_apps_choices(dialog):
    d = dialog(sponsor=None)
    d.auto_button.click()
    assert d.result() == d.DialogCode.Accepted and d.entry() == {}


def test_the_users_corrections_can_be_taken_away(tmp_path, qtbot):
    its = {
        "names": {"Radio": "RTS"},
        "no_logo": {"wd_x": "seen by Claude"},
        "no_sponsor": {"RS": ["Office"]},
        "teams": {"7": {"colours": COLOURS}},
        "stars": {"gold": {"7": 1}},  # written by hand
    }
    (tmp_path / "corrections.json").write_text(json.dumps(its), encoding="utf-8")
    d = CorrectionsDialog(tmp_path, lambda i: f"Team {i}")
    qtbot.addWidget(d)
    assert [d.list.item(i).text() for i in range(d.list.count())] == [
        "Name on the shirt: Radio → RTS",
        "Logo not to be used: wd_x",
        "No sponsors in this country: RS: Office",
        "Team: Team 7 (colours)",
        "stars: gold",
    ]
    assert not d.remove_button.isEnabled() and buttons_without_tooltip(d) == []
    d.list.setCurrentRow(1)
    d.remove_button.click()
    assert d.list.count() == 4 and ("no_logo", "wd_x", "seen by Claude") not in edit.own(tmp_path)
    tables.use_own(None)
