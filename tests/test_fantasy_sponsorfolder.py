"""The user's folder of sponsors: whose each logo is, what goes nowhere, and what would not look well."""

from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from flkm.fantasy import FantasyError, marks, sponsorfolder
from flkm.fantasy.sponsorfolder import SponsorFolder, make_folders


def team(team_id, name, league="SuperLiga Srbije", country="Serbia"):
    return SimpleNamespace(id=team_id, name=name, league=league, country=country)


TEAMS = [
    team(1, "Arsenal", "Premier League", "England"),
    team(794, "FK Mačva "),
    team(795, "FK Radnik"),
    team(800, "Séwé", "Ligue 1", "Côte d'Ivoire"),
    team(900, "Nobody", None, None),
]


def logo(file, size=(900, 300), ink=(200, 20, 30, 255), ground=(0, 0, 0, 0)):
    file.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGBA", size, ground)
    w, h = size
    ImageDraw.Draw(im).polygon([(0, h - 1), (w * 0.57, 0), (w - 1, h - 1)], fill=ink)
    (im.convert("RGB") if file.suffix == ".jpg" else im).save(file)
    return file


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "Sponsor"


def names(logos):
    return [x.name for x in logos]


def test_the_place_of_a_logo_says_whose_it_is(folder):
    logo(folder / "_world" / "Everywhere.png")
    logo(folder / "SERBIA" / "Elixir [color].png")
    logo(folder / "serbia" / "superliga srbije" / "Dairy One.webp")
    logo(folder / "Serbia" / "SuperLiga Srbije" / "794 whatever" / "Bakery.jpg")
    logo(folder / "Cote d Ivoire" / "Ligue 1" / "800" / "Cocoa.png")
    logo(folder / "No country" / "No league" / "900 Nobody" / "Shop [mono].png")
    (folder / "_World" / "notes.txt").write_text("mine")
    found = SponsorFolder(folder, TEAMS)
    assert found.problems == []
    assert names(found.world) == ["Everywhere"] and len(found.all()) == 6
    assert [names(x) for x in found.for_league("Serbia", "SuperLiga Srbije")] == [
        ["Dairy One"],
        ["Elixir"],
        ["Everywhere"],
    ]
    assert [names(x) for x in found.for_league("England", "Premier League")] == [["Everywhere"]]
    assert found.for_league("Serbia", "")[0][0].mode == "color"
    assert {i: names(x) for i, x in found.teams.items()} == {794: ["Bakery"], 800: ["Cocoa"], 900: ["Shop"]}
    assert found.teams[900][0].mode == "mono" and found.teams[794][0].mode is None


def test_where_a_teams_own_logos_go(folder):
    its = folder / "Serbia" / "SuperLiga Srbije" / "794 FK Macva"
    for name in ("Alfa", "Beta", "Gamma", "Shorts back - Delta", "sleeve", "Topaz"):
        logo(its / f"{name}.png")
    found = SponsorFolder(folder, TEAMS)
    got = {k: x.name for k, x in found.of_team(794, ["shoulder_sponsor"]).items()}
    assert got == {
        "shorts_back_sponsor": "Delta",
        "sleeve_sponsor": "sleeve",
        "sponsor": "Alfa",
        "shoulder_sponsor": "Beta",
        "back_sponsor": "Gamma",
        "shorts_sponsor": "Topaz",
    }
    assert found.of_team(795) == {}


def test_what_goes_nowhere_is_said_with_the_nearest_name(folder):
    logo(folder / "Lost.png")
    logo(folder / "Serbja" / "A.png")
    logo(folder / "Xyzzy" / "A.png")
    logo(folder / "_World" / "More" / "A.png")
    here = folder / "Serbia" / "SuperLiga Srbije"
    logo(folder / "Serbia" / "Super Liga Serbije" / "A.png")
    logo(here / "1. FC Koeln" / "A.png")  # not the team with id 1
    logo(here / "FK Macva" / "A.png")
    logo(here / "12345 FK Radnik" / "A.png")
    logo(here / "794 FK Macva" / "more" / "A.png")
    logo(here / "794 FK Macva" / "chest - A.png")
    logo(here / "794 FK Macva" / "chest - B.png")
    logo(here / "1 Arsenal" / "A.png")  # in another league now: its name says it is that one
    (folder / "_World" / "A.svg").write_text("<svg/>")
    found = SponsorFolder(folder, TEAMS)
    said = sorted(p.replace("\\", "/") for p in found.problems)
    assert said == [
        "Lost.png: it is nobody's here: put it in _World, or in a country's folder",
        "Serbia/Super Liga Serbije: no league of Serbia of that name (is it SuperLiga Srbije?)",
        "Serbia/SuperLiga Srbije/1. FC Koeln: no team of the league has that id",
        "Serbia/SuperLiga Srbije/12345 FK Radnik: no team of the league has that id (is it 795 FK Radnik?)",
        "Serbia/SuperLiga Srbije/794 FK Macva/chest - B.png: another logo has that place already",
        "Serbia/SuperLiga Srbije/794 FK Macva/more: a folder in the folder of a team",
        "Serbia/SuperLiga Srbije/FK Macva: its name must begin with the team's id (is it 794 FK Mačva?)",
        "Serbja: no country of that name (is it Serbia?)",
        "Xyzzy: no country of that name",
        "_World/A.svg: not a PNG, JPG or WEBP: convert it first",
        "_World/More: a folder in it: the logos for any team are all together",
    ]
    assert set(found.teams) == {794, 1}


def test_a_team_has_no_more_places_than_nine(folder):
    for i in range(10):
        logo(folder / "Serbia" / "SuperLiga Srbije" / "795" / f"Logo {i}.png", (30, 20))
    found = SponsorFolder(folder, TEAMS)
    assert len(found.of_team(795)) == 9 and "a logo in every place already" in found.problems[0]


def test_a_folder_that_is_not_there(folder, monkeypatch):
    with pytest.raises(FantasyError, match="is not there"):
        SponsorFolder(folder, TEAMS)
    folder.mkdir()
    assert SponsorFolder(folder, TEAMS).all() == []

    def denied(path):
        raise PermissionError("denied")

    monkeypatch.setattr(sponsorfolder, "_folders", denied)
    with pytest.raises(FantasyError, match="cannot be read: denied"):
        SponsorFolder(folder, TEAMS)
    with pytest.raises(FantasyError, match="cannot be made: denied"):
        make_folders(folder, TEAMS)


def test_the_check_says_what_is_there_and_what_will_not_look_well(folder, tmp_path):
    logo(folder / "_World" / "Good.png")
    logo(folder / "_World" / "Small.png", (60, 30))
    logo(folder / "Serbia" / "Long.png", (1200, 60))
    logo(folder / "Serbia" / "SuperLiga Srbije" / "Box.jpg", ground=(10, 20, 90, 255))
    logo(folder / "Serbia" / "SuperLiga Srbije" / "794 FK Macva" / "Its own.png")
    (folder / "_World" / "Broken.png").write_bytes(b"no")
    said = SponsorFolder(folder, TEAMS).check(tmp_path / "logos")
    assert said.found == [
        f"6 logos in {folder}",
        "3 for any team",
        "1 for Serbia",
        "1 for SuperLiga Srbije (Serbia)",
        "1 for FK Mačva",
    ]
    assert said.problems == ["_World: Broken.png cannot be used as a logo: it is not a picture that can be read"]
    small, long, box = said.warnings
    assert "Small.png: small (60 x 30): it will look blurred on the chest, better" in small
    assert "Long.png: very long and low" in long and "Box.jpg: it has a background of its own" in box


def test_a_logo_as_a_mark_of_a_kit(folder, tmp_path):
    logo(folder / "_World" / "A.png")
    logo(folder / "_World" / "B [Colour].png")
    a, b = (sponsorfolder.mark(tmp_path, x) for x in SponsorFolder(folder, TEAMS).world)
    assert a["mode"] == "mono" and a["own"] and "keep" not in a
    assert b["mode"] == "color" and b["keep"]
    assert marks.Logos(tmp_path).open(a["logo"]).size == (900, 300)


def test_the_empty_folders_with_the_right_names(folder):
    assert make_folders(folder, [TEAMS[1], TEAMS[4]]) == 3
    assert (folder / "Serbia" / "SuperLiga Srbije" / "794 FK Mačva").is_dir()
    assert (folder / "No country" / "No league" / "900 Nobody").is_dir() and (folder / "_World").is_dir()
    (folder / "Serbia" / "SuperLiga Srbije" / "794 FK Mačva").rename(folder / "Serbia/SuperLiga Srbije/794 Macva")
    assert make_folders(folder, TEAMS[1:3]) == 1  # the one renamed is still the team's
    found = SponsorFolder(folder, TEAMS)
    assert found.problems == [] and found.all() == []
