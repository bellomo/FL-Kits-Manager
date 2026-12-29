"""The posters of a folder in the app: which ones, back and forward, play and pause."""

import pytest
from PIL import Image

from conftest import buttons_without_tooltip
from flkm import poster_view
from flkm.poster_view import PosterView, posters_in


def poster(folder, name, size=(2560, 1440), kind="png"):
    folder.mkdir(parents=True, exist_ok=True)
    Image.new("P" if kind == "png" else "RGB", size).save(folder / f"{name}.{kind}")
    return folder / f"{name}.{kind}"


@pytest.fixture
def folder(tmp_path):
    out = tmp_path / "posters"
    for name in ("b", "A", "c"):
        poster(out, name)
    return out


@pytest.fixture
def view(qtbot, folder):
    v = PosterView()
    qtbot.addWidget(v)
    v.resize(640, 480)
    v.show()
    v.show_folder(folder)
    return v


def test_only_the_posters_of_a_folder(folder):
    poster(folder, "a photo", size=(640, 480))
    (folder / "broken.png").write_bytes(b"x")
    poster(folder, "the summary", size=(5120, 2880))
    zone = poster(folder / "National teams", "A zone")
    poster(folder / "Other folder", "not looked into")
    assert [f.stem for f in posters_in(folder)] == ["A", "b", "c", "the summary", "A zone"]
    assert posters_in(folder)[-1] == zone
    assert posters_in(None) == [] == posters_in(folder / "nothing")
    (folder / "a folder.png").mkdir()  # no file
    assert len(posters_in(folder)) == 5


@pytest.mark.parametrize("kind", ["webp", "jpg"])
def test_posters_of_every_format_are_shown(view, folder, kind):
    new = poster(folder, "aa", kind=kind)
    (folder / f"wrong.{kind}").write_bytes(b"x")
    view.show_folder(folder, new)
    assert view.name.text() == f"2 of 4: aa.{kind}" and not view.whole.isNull()


def test_back_and_forward_go_round(view):
    assert view.name.text() == "1 of 3: A.png" and buttons_without_tooltip(view) == []
    assert view.picture.pixmap().width() == view.picture.width()  # the whole of it, as large as there is room
    view.next_button.click()
    assert view.name.text() == "2 of 3: b.png"
    view.back_button.click()
    view.back_button.click()
    assert view.name.text() == "3 of 3: c.png"
    view.next_button.click()
    assert view.name.text() == "1 of 3: A.png"


def test_play_shows_one_after_the_other_until_pause(view, qtbot):
    assert poster_view.PAUSE == 3000 == view.timer.interval()
    view.timer.setInterval(30)
    assert not view.pause_button.isEnabled()
    view.play_button.click()
    assert view.playing and view.pause_button.isEnabled() and not view.play_button.isEnabled()
    qtbot.waitUntil(lambda: view.name.text() == "3 of 3: c.png")
    qtbot.waitUntil(lambda: view.name.text() == "1 of 3: A.png")
    view.next_button.click()
    assert view.playing
    view.pause_button.click()
    now = view.file
    qtbot.wait(80)
    assert view.file == now and view.play_button.isEnabled() and not view.pause_button.isEnabled()
    view.play_button.click()
    view.hide()  # nobody is looking
    assert not view.playing


def test_a_new_poster_and_the_ones_that_go(view, folder):
    new = poster(folder, "aa")
    view.show_folder(folder, new)
    assert view.name.text() == "2 of 4: aa.png"
    view.show_folder(folder)  # the same as before
    assert view.file == new
    view.play()
    for name in ("aa", "b", "c"):
        (folder / f"{name}.png").unlink()
    view.show_folder(folder)
    assert view.name.text() == "1 of 1: A.png" and not view.playing
    assert not any(b.isEnabled() for b in (view.back_button, view.next_button, view.play_button, view.pause_button))
    view.show_folder(None)
    assert view.name.text() == "No posters in this folder yet" and view.picture.pixmap().isNull()


def test_a_poster_that_cannot_be_read_is_said(view, folder):
    whole = (folder / "b.png").read_bytes()
    (folder / "b.png").write_bytes(whole[:40])
    view.next_button.click()
    assert view.name.text() == "2 of 3: b.png (cannot be read)" and view.picture.pixmap().isNull()
