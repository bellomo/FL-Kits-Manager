"""The window of a kit's name and numbers: what each control changes, and the preview."""

import pytest
from PIL import Image
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QDialog, QFileDialog, QMessageBox

from conftest import buttons_without_tooltip
from flkm import lettering_dialog, mannequin
from flkm.fantasy import fontstore
from flkm.lettering_dialog import LetteringDialog, app_fonts
from test_mannequin import meshes
from test_photokit_lettering import RED, WHITE, folder  # noqa: F401 (a fixture)


@pytest.fixture
def dialog(folder, qtbot):  # noqa: F811
    def show(**config):
        d = LetteringDialog("Bologna FC, Home", folder(**config))
        qtbot.addWidget(d)
        d.show()
        return d

    return show


def test_as_the_kit_is(dialog):
    d = dialog(NameY=31, ShortsNumberSide=1, ShortsNumberY=22)
    assert d.windowTitle() == "Name and numbers · Bologna FC, Home" and buttons_without_tooltip(d) == []
    assert d.boxes["name"].rows["NameY"].number.value() == 31
    assert d.boxes["shorts"].rows["ShortsNumberSide"].box.currentText() == "Right"
    assert d.boxes["shorts"].rows["ShortsNumberY"].number.maximum() == 22  # more than it should: kept
    assert [b.isChecked() for b in d.boxes.values()] == [True, True, False, True]
    assert not d.add_button.isEnabled() and not d.preview.pixmap().isNull()
    assert len(app_fonts()) == len(fontstore.load(fontstore.APP))


def test_a_value_moves_the_preview(dialog, qtbot):
    d = dialog()
    before = d.picture()
    d.boxes["back"].rows["BackNumberY"].slider.setValue(5)
    assert d.lettering.values["BackNumberY"] == 5 and d.boxes["back"].rows["BackNumberY"].number.value() == 5
    qtbot.waitUntil(d.add_button.isEnabled)
    assert d.picture() != before
    d.boxes["name"].rows["NameShape"].box.setCurrentIndex(2)
    assert d.lettering.values["NameShape"] == 2
    d.reset_button.click()
    assert d.picture() == before and d.boxes["back"].rows["BackNumberY"].number.value() == 19
    qtbot.waitUntil(lambda: not d.add_button.isEnabled())


def test_a_font_and_back(dialog):
    d = dialog()
    box = d.boxes["back"]
    own = d.lettering.fonts["back"]
    box.font_box.setCurrentIndex(3)
    box.font_box.activated.emit(3)
    assert d.lettering.fonts["back"] != own and d.lettering.colour("back") == WHITE
    box.font_box.setCurrentIndex(0)
    box.font_box.activated.emit(0)
    assert d.lettering.fonts["back"] == own


def test_a_writing_the_kit_has_not(dialog):
    d = dialog()
    box = d.boxes["chest"]
    assert box.colour_button.styleSheet() == ""
    box.setChecked(True)
    assert d.lettering.shown["chest"] and box.font_box.currentIndex() == 1
    box.setChecked(False)
    box.setChecked(True)  # it has a font by now
    assert d.lettering.shown["chest"]
    box.font_box.activated.emit(box.font_box.currentIndex())
    box.font_box.setCurrentIndex(0)
    box.font_box.activated.emit(0)  # the font of the kit: none
    assert not box.isChecked() and not d.lettering.shown["chest"]


def test_a_colour(dialog, monkeypatch):
    d = dialog()
    chosen = {"colour": QColor()}
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: chosen["colour"])
    d.boxes["name"].colour_button.click()
    assert not d.lettering.changed
    chosen["colour"] = QColor(*RED)
    d.boxes["name"].colour_button.click()
    assert d.lettering.colour("name") == pytest.approx(RED, abs=8)
    assert "white" in d.boxes["name"].colour_button.styleSheet()


def test_a_colour_for_a_writing_without_a_font(dialog, monkeypatch):
    d = dialog()
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: QColor(*RED))
    d.boxes["chest"]._colour()
    assert d.lettering.fonts["chest"] is None and not d.lettering.changed


def test_the_font_of_another_kit(dialog, monkeypatch, tmp_path):
    d = dialog()
    said, chosen = [], {"file": ""}
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (chosen["file"], ""))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: said.append(a[2]))
    button = d.boxes["back"].file_button
    button.click()
    chosen["file"] = str(tmp_path / "p1" / "config.txt")
    button.click()
    assert len(said) == 1 and "cannot be read" in said[0] and not d.lettering.changed
    d.lettering.recolour("shorts", RED)
    (tmp_path / "red.ftex").write_bytes(d.lettering.fonts["shorts"])
    chosen["file"] = str(tmp_path / "red.ftex")
    button.click()
    assert d.lettering.colour("back") == pytest.approx(RED, abs=8)
    assert d.boxes["back"].font_box.currentIndex() == -1


def test_what_to_try_and_the_buttons(dialog):
    d = dialog()
    before = d.picture()
    d.name.setText("VERDI")
    d.number.setValue(7)
    d.larger.setChecked(False)
    assert d.picture() != before
    d.add_button.setEnabled(True)
    d.add_button.click()
    assert d.result() == QDialog.Accepted
    d.show()
    d.cancel_button.click()
    assert d.result() == QDialog.Rejected


def test_worn_by_the_mannequin(dialog, monkeypatch):
    asked = []
    monkeypatch.setattr(mannequin, "game", lambda: "game")
    monkeypatch.setattr(mannequin, "load", lambda game, m, long: asked.append((m.collar, long)) or meshes())
    monkeypatch.setattr(lettering_dialog, "SHARP", 100)
    d = dialog(Collar=40)
    assert asked == [(40, False)] and d.picture().height == 65
    d.larger.setChecked(False)
    assert d.picture().height == 100
    monkeypatch.setattr(mannequin, "load", lambda *a: None)
    assert lettering_dialog._mannequin(None, True) is None


def test_the_picture_fills_the_room(dialog):
    d = dialog()
    d.resize(1600, 1000)
    assert isinstance(d.picture(), Image.Image)
    assert max(d.preview.pixmap().deviceIndependentSize().toTuple()) >= lettering_dialog.VIEW * 3 / 4
