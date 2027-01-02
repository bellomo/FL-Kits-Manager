"""The team page: name and details of the team, the folder of its kits (once, with Open folder), then one card per kit
(slot name, picture, file name in that folder), worn by the mannequin or as its texture; a kit that cannot be read
says so instead of a picture."""

from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from PySide6.QtGui import QDesktopServices, QFont

from conftest import buttons_without_tooltip
from flkm import mannequin
from flkm.catalog import Team
from flkm.game.ftex import FtexError
from flkm.posters import whole
from flkm.team_page import CREST_SIZE, TITLE_EXTRA, TeamPage, slot_name
from test_mannequin import meshes

BOLOGNA = Team(186, "Bologna FC", "BOL", "Italy D1", "Italy", "UEFA")


TEAM = Path("C:/FL/SiderAddons/content/kits/Serie A/Bologna")


@dataclass
class FakeKit:
    slot: str
    source: str = "kitserver: Serie A\\Bologna"
    broken: bool = False
    folder: Path | None = None
    file_name: str = ""

    def __post_init__(self):
        self.folder = self.folder or TEAM / self.slot
        self.file_name = self.file_name or f"u186{self.slot}.ftex"

    def picture(self, size):
        self.asked = size
        if self.broken:
            raise FtexError("damaged texture")
        return Image.new("RGB", (size, size), (200, 0, 0))


def make_page(qtbot, view="mannequin"):
    p = TeamPage(view=view)
    qtbot.addWidget(p)
    return p


def test_slot_names():
    assert [slot_name(s) for s in ("p1", "p2", "p3", "p4", "g1", "g2")] == [
        "Home",
        "Away",
        "Third",
        "Kit 4",
        "Goalkeeper",
        "Goalkeeper 2",
    ]


def test_team_name_and_details(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [])
    assert p.title.text() == "Bologna FC"
    assert p.details.text() == "id 186 · BOL · Italy D1 · Italy · UEFA"
    assert p.empty.isVisibleTo(p) and p.empty.text() == "No kits found for this team."


def test_missing_details_are_left_out(qtbot):
    p = make_page(qtbot)
    p.show_team(Team(900, "Titans Classics", "TIT", None, None, None), [])
    assert p.details.text() == "id 900 · TIT"


def worn(monkeypatch):
    """the mannequin of a game: its models wear the kits"""
    monkeypatch.setattr(mannequin, "_current", (None, mannequin.Mannequin(meshes(), size=120)))


def test_one_card_per_kit_worn_by_the_mannequin(qtbot, monkeypatch):
    worn(monkeypatch)
    p = make_page(qtbot)
    kits = [FakeKit("p1"), FakeKit("p2")]
    p.show_team(BOLOGNA, kits)
    assert not p.empty.isVisibleTo(p)
    assert [(c.name.text(), c.source.text()) for c in p.cards] == [
        ("Home", "p1\\u186p1.ftex"),
        ("Away", "p2\\u186p2.ftex"),
    ]
    pix = p.cards[0].picture.pixmap()
    assert pix.height() == 320 and pix.width() > 320  # front, side and back
    assert kits[0].asked == 1024


def test_the_folder_of_the_kits_is_shown_once_above_them(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1"), FakeKit("g1")])
    assert p.folder_row.isVisibleTo(p) and p.folder_label.text() == str(TEAM)
    assert p.cards[1].source.toolTip() == str(TEAM / "g1" / "u186g1.ftex")


def test_kits_in_one_folder_show_only_their_file_names(qtbot):
    p = make_page(qtbot)
    data = Path("C:/FL/Data")
    cpk = [FakeKit(s, "Data\\dt34_g4.cpk", folder=data, file_name=f"dt34_g4.cpk › u0186{s}.ftex") for s in ("p1", "p2")]
    p.show_team(BOLOGNA, cpk)
    assert p.folder_label.text() == str(data)
    assert [c.source.text() for c in p.cards] == ["dt34_g4.cpk › u0186p1.ftex", "dt34_g4.cpk › u0186p2.ftex"]


def test_kits_on_different_drives_show_their_whole_path(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1"), FakeKit("p2", folder=Path("D:/kits"))])
    assert not p.folder_row.isVisibleTo(p)
    assert [c.source.text() for c in p.cards] == [str(TEAM / "p1" / "u186p1.ftex"), str(Path("D:/kits/u186p2.ftex"))]


def test_open_folder_opens_the_kits_folder(qtbot, monkeypatch):
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()))
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1")])
    p.open_folder_button.click()
    assert [Path(u) for u in opened] == [TEAM / "p1"]


def test_no_folder_row_without_kits_of_the_game(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [])
    assert not p.folder_row.isVisibleTo(p)
    p.show_team(BOLOGNA, [], pending={"p1": FakeKit("p1", "New kit from a pack")})  # only kits waiting for Deploy
    assert not p.folder_row.isVisibleTo(p) and p.cards[0].source.text() == "New kit from a pack"


def test_mannequin_view_without_the_models_of_the_game_shows_the_texture(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1")])
    pix = p.cards[0].picture.pixmap()
    assert (pix.width(), pix.height()) == (320, 320)


def test_texture_view(qtbot):
    p = make_page(qtbot, view="texture")
    kit = FakeKit("p1")
    p.show_team(BOLOGNA, [kit])
    pix = p.cards[0].picture.pixmap()
    assert (pix.width(), pix.height()) == (320, 320) and kit.asked == 512
    assert p.texture_button.isChecked() and not p.mannequin_button.isChecked()


def test_poster_view(qtbot, monkeypatch):
    worn(monkeypatch)
    game, asked = object(), []
    monkeypatch.setattr(mannequin, "_game", game)
    monkeypatch.setattr(whole, "models_of", lambda g, kit: (g, kit.slot))  # with the collar the game gives it
    monkeypatch.setattr(whole, "picture", lambda *a: asked.append(a) or Image.new("RGB", (500, 320)))
    p = make_page(qtbot)
    kit = FakeKit("p1")
    p.show_team(BOLOGNA, [kit])
    with qtbot.waitSignal(p.view_changed) as sig:
        p.poster_button.click()
    assert sig.args == ["poster"] and p.poster_button.isChecked() and not p.mannequin_button.isChecked()
    assert p.cards[0].picture.pixmap().width() == 500 and kit.asked == 1024
    assert asked[0][0] is game and asked[0][2:] == (320, (game, "p1"))
    assert make_page(qtbot, view="poster").poster_button.isChecked()


def test_switching_view_redraws_and_tells_the_window(qtbot, monkeypatch):
    worn(monkeypatch)
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1")])
    with qtbot.waitSignal(p.view_changed) as sig:
        p.texture_button.click()
    assert sig.args == ["texture"] and p.view == "texture"
    assert p.cards[0].picture.pixmap().width() == 320
    p.mannequin_button.click()
    assert p.cards[0].picture.pixmap().width() > 320


def test_a_kit_that_cannot_be_read_says_so(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1", broken=True)])
    assert p.cards[0].picture.text() == "Cannot read this kit: damaged texture"


def test_team_name_stays_larger_than_the_text_when_the_text_size_changes(qtbot):
    p = make_page(qtbot)
    font = QFont(p.font())
    font.setPointSize(20)
    p.setFont(font)
    assert p.title.font().pointSize() == 20 + TITLE_EXTRA and p.title.font().bold()


def test_each_card_offers_to_replace_its_kit(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1"), FakeKit("g1")])
    card = p.cards[1]
    assert card.replace_button.text() == "Replace…" and not card.discard_button.isVisibleTo(card)
    with qtbot.waitSignal(p.replace_requested) as sig:
        card.replace_button.click()
    assert sig.args == ["g1"]


def test_a_kit_waiting_for_deploy_is_shown_instead_of_the_current_one(qtbot):
    p = make_page(qtbot)
    new = FakeKit("p1", "New kit, not deployed yet: C:\\kits\\home.ftex")
    p.show_team(BOLOGNA, [FakeKit("p1"), FakeKit("p2")], pending={"p1": new})
    card = p.cards[0]
    assert card.pending and card.kit is new and new.asked == 1024
    assert card.name.text() == "Home · new" and card.source.text() == new.source
    assert card.discard_button.isVisibleTo(card) and card.discard_button.text() == "Remove from deploy"
    assert not card.active_box.isVisibleTo(card) and not card.add_button.isVisibleTo(card)
    assert not p.cards[1].pending and p.cards[1].name.text() == "Away"
    with qtbot.waitSignal(p.discard_requested) as sig:
        card.discard_button.click()
    assert sig.args == ["p1"]


def test_a_new_kit_the_team_did_not_have_gets_its_own_card(qtbot):
    p = make_page(qtbot)
    third, gk = FakeKit("p3", "New kit from a pack"), FakeKit("g1", "New kit from a pack")
    p.show_team(BOLOGNA, [FakeKit("p1")], pending={"g1": gk, "p3": third})
    assert [(c.name.text(), c.pending) for c in p.cards] == [
        ("Home", False),
        ("Third · new", True),
        ("Goalkeeper · new", True),
    ]
    assert p.cards[1].discard_button.text() == "Remove from deploy"
    assert not p.empty.isVisibleTo(p)
    with qtbot.waitSignal(p.discard_requested) as sig:
        p.cards[2].discard_button.click()
    assert sig.args == ["g1"]


def test_showing_another_team_replaces_the_cards(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1"), FakeKit("p2")])
    p.show_team(BOLOGNA, [FakeKit("g1")])
    assert [c.name.text() for c in p.cards] == ["Goalkeeper"]


# --- crest -----------------------------------------------------------------------------------------------------------


def test_the_crest_next_to_the_team_name(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [])
    p.show_crest(Image.new("RGBA", (512, 512), (200, 0, 0, 255)), "e_000186_r_ll.png · livecpk\\_World")
    pix = p.crest.pixmap()
    assert (pix.width(), pix.height()) == (CREST_SIZE, CREST_SIZE)
    assert p.crest_source.text() == "e_000186_r_ll.png · livecpk\\_World"
    assert p.replace_crest_button.text() == "Replace crest…" and not p.keep_crest_button.isVisibleTo(p)
    with qtbot.waitSignal(p.crest_replace_requested):
        p.replace_crest_button.click()


def test_a_team_without_a_crest(qtbot):
    p = make_page(qtbot)
    p.show_crest(None, "")
    assert p.crest.text() == "No crest" and p.crest_source.text() == ""


def test_the_dark_and_the_white_version_of_a_crest(qtbot):
    p = make_page(qtbot)
    dark, white = Image.new("RGBA", (64, 64), (0, 0, 0, 255)), Image.new("RGBA", (64, 64), (255, 255, 255, 255))
    p.show_crest(None, "two files", variants={"b": dark, "w": white})
    assert not p.crest.isVisibleTo(p)  # no plain crest
    for v, background in (("b", 240), ("w", 32)):
        label = p.crest_variants[v]
        assert label.isVisibleTo(p) and label.toolTip()
        image = label.pixmap().toImage()
        assert image.pixelColor(2, 2).red() == background
    p.show_crest(dark, "one file", variants={"b": dark})
    assert p.crest.isVisibleTo(p) and p.crest_variants["b"].isVisibleTo(p) and not p.crest_variants["w"].isVisibleTo(p)
    p.show_crest(None, "")
    assert p.crest.isVisibleTo(p) and p.crest.text() == "No crest"
    assert not any(label.isVisibleTo(p) for label in p.crest_variants.values())


def test_a_crest_waiting_for_deploy(qtbot):
    p = make_page(qtbot)
    p.show_crest(Image.new("RGBA", (100, 50)), "New crest, not deployed yet: bologna.png", pending=True)
    assert p.keep_crest_button.isVisibleTo(p) and p.keep_crest_button.text() == "Keep the current crest"
    assert "d9822b" in p.crest_source.styleSheet()
    with qtbot.waitSignal(p.crest_discard_requested):
        p.keep_crest_button.click()
    p.show_crest(None, "")
    assert not p.keep_crest_button.isVisibleTo(p) and "gray" in p.crest_source.styleSheet()


def test_the_folder_of_the_crest_is_shown_above_the_kits_folder_with_its_own_open_folder(qtbot, monkeypatch):
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()))
    p = make_page(qtbot)
    flags = Path("C:/FL/livecpk/_World/common/render/symbol/flag")
    p.show_crest(Image.new("RGBA", (256, 256)), "e_000186_r_l.png", folder=flags)
    assert p.crest_source.text() == "e_000186_r_l.png"
    assert p.crest_folder_row.isVisibleTo(p) and p.crest_folder_label.text() == str(flags)
    assert p.crest_folder_label.toolTip() == str(flags)
    p.open_crest_folder_button.click()
    assert [Path(u) for u in opened] == [flags]
    layout = p.layout()
    assert layout.indexOf(p.crest_folder_row) == layout.indexOf(p.folder_row) - 1
    p.show_crest(None, "No crest in the game files")  # no file: no folder
    assert not p.crest_folder_row.isVisibleTo(p)


def test_kits_from_photos_button_asks_the_window(qtbot):
    p = make_page(qtbot)
    asked = []
    p.photos_requested.connect(lambda: asked.append(True))
    assert p.photos_button.text() == "Kits from photos…"
    p.photos_button.click()
    assert asked == [True]


def test_every_button_has_a_tooltip(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1")], {"p2": FakeKit("p2")})
    assert len(p.cards) == 2 and buttons_without_tooltip(p) == []


def test_fantasy_kits_are_asked_from_the_page(qtbot):
    page = make_page(qtbot)
    with qtbot.waitSignal(page.fantasy_requested):
        page.fantasy_button.click()


def test_kits_from_lists_the_sources_and_tells_the_one_chosen(qtbot):
    from flkm.team_page import SourceChoice

    page = TeamPage()
    qtbot.addWidget(page)
    choice = SourceChoice((("fan", "fan\\Inter"), ("Game", "Game")), "Game", "fan\\Inter")
    page.show_sources(choice)
    assert page.source_box.currentText() == "fan: fan\\Inter" and page.source_row.isVisibleTo(page)
    assert page.source_box.itemText(1) == "Game: the game's own kits (in the game)"
    with qtbot.waitSignal(page.source_chosen) as signal:
        page.source_box.activated.emit(1)
    assert signal.args == ["Game"]
    page.show_sources(None)
    assert page.source_box.count() == 0 and not page.source_row.isVisibleTo(page)


def test_showing_the_same_team_again_keeps_the_scroll_and_another_team_starts_at_the_top(qtbot):
    p = make_page(qtbot, view="texture")
    p.resize(500, 300)
    p.show()
    kits = [FakeKit(s) for s in ("p1", "p2", "p3", "p4", "p5", "g1", "g2")]
    p.show_team(BOLOGNA, kits)
    bar = p.scroll.verticalScrollBar()
    qtbot.waitUntil(lambda: bar.maximum() > 0)
    bar.setValue(bar.maximum())
    kept = bar.value()
    p.show_team(BOLOGNA, kits)  # e.g. after choosing a kit's version
    qtbot.waitUntil(lambda: bar.value() == kept)
    assert kept > 0 and p._want == {}
    bar.setRange(0, 10)  # not laid out yet: it waits for the range
    p._want = {bar: 500}
    bar.setRange(0, 100)
    assert p._want == {bar: 500}
    bar.setRange(0, 600)
    assert bar.value() == 500 and p._want == {}
    p.show_team(Team(98, "Inter", "INT", "Italy D1", "Italy", "UEFA"), kits)
    qtbot.wait(20)
    assert bar.value() == 0


def test_a_kit_out_of_deploy_and_not_in_the_game_can_be_added(qtbot):
    p = make_page(qtbot)
    asked = []
    p.add_requested.connect(asked.append)
    aside = {"p1": FakeKit("p1", "a set, not in deploy"), "p3": FakeKit("p3", "a set, not in deploy")}
    p.show_team(BOLOGNA, [FakeKit("p1"), FakeKit("g1")], aside=aside, lettered={"p1"}, checkable={"p1"})
    assert [c.name.text() for c in p.cards] == ["Home · not in deploy", "Third · not in deploy", "Goalkeeper"]
    for card in p.cards[:2]:
        shown = [b.text() for b in card.findChildren(type(card.add_button)) if b.isVisibleTo(p)]
        assert shown == ["Add to deploy", "Remove kit…"] and card.kit.source == "a set, not in deploy"
    assert not buttons_without_tooltip(p)
    p.cards[1].add_button.click()
    assert asked == ["p3"]


def test_kits_of_a_source_that_waits_are_in_deploy(qtbot):
    p = make_page(qtbot)
    p.show_team(BOLOGNA, [FakeKit("p1")], removable={"p1"}, in_deploy=True)
    card = p.cards[0]
    assert card.discard_button.isVisibleTo(p) and not card.active_box.isVisibleTo(p)


def test_a_kit_is_turned_off_and_on(qtbot):
    p = make_page(qtbot)
    asked = []
    p.active_changed.connect(lambda slot, on: asked.append((slot, on)))
    kits = [FakeKit("p1"), FakeKit("p3"), FakeKit("g1")]
    p.show_team(BOLOGNA, kits, removable={"p1", "p3"})
    assert all(c.active_box.isVisibleTo(p) and c.active_box.isChecked() for c in p.cards)
    assert [c.active_box.isEnabled() for c in p.cards] == [True, True, False]  # the last goalkeeper's stays
    assert "cannot be turned off" in p.cards[2].active_box.toolTip()
    p.cards[1].active_box.click()
    p.show_team(BOLOGNA, kits, removed={"p3"}, lettered={"p3"}, checkable={"p3"})
    card = p.cards[1]
    assert card.name.text() == "Third · off after Deploy" and not card.active_box.isChecked()
    assert not card.lettering_button.isVisibleTo(p) and not card.discard_button.isVisibleTo(p)
    card.active_box.click()
    p.show_team(BOLOGNA, [kits[0], kits[2]], inactive={"p3": FakeKit("p3", "off")})  # after the Deploy
    card = p.cards[1]
    assert card.name.text() == "Third · not active" and card.active_box.isEnabled() and not card.active_box.isChecked()
    card.active_box.click()
    assert asked == [("p3", False), ("p3", True), ("p3", True)] and not buttons_without_tooltip(p)


def test_a_kit_is_deleted_from_the_disk(qtbot):
    p = make_page(qtbot)
    asked = []
    p.remove_requested.connect(asked.append)
    p.show_team(BOLOGNA, [FakeKit("p1")], pending={"p3": FakeKit("p3")}, deletable={"p3"})
    assert [(c.remove_button.isVisibleTo(p), c.remove_button.isEnabled()) for c in p.cards] == [
        (True, False),
        (True, True),
    ]
    assert p.cards[0].remove_button.toolTip() != p.cards[1].remove_button.toolTip()
    p.cards[1].remove_button.click()
    assert asked == ["p3"]
