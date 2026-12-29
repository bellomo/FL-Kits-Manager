"""What the user changes by hand in a team's fantasy kits (fantasy/edit.py)."""

import json

import pytest
from PIL import Image

from flkm.fantasy import FantasyError, edit, tables
from flkm.fantasy.job import Look, Made


@pytest.fixture
def made(tmp_path):
    team = {"colours": {"primary": "#000000"}, "motif": {"kind": "castle", "town": "Nis", "why": "a castle"}}
    yield Made(Look(7, "Alfa", "L", "Serbia"), tmp_path / "data" / "fantasy" / "Serbia", team, tmp_path, ("p1",), True)
    tables.use_own(None)


@pytest.fixture
def file(tmp_path):
    (tmp_path / "data").mkdir()
    return tmp_path / "data" / "corrections.json"


def test_a_choice_is_kept_and_given_back(made, file):
    file.write_text(json.dumps({"names": {"A": "B"}}), encoding="utf-8")
    assert edit.entry(made) == {}
    fixed = {"sponsor": edit.letters("  ACME   Ltd "), "back_sponsor": None}
    edit.save(made, fixed)
    assert edit.entry(made) == fixed and fixed["sponsor"]["text"] == "ACME Ltd"
    assert json.loads(file.read_text(encoding="utf-8"))["names"] == {"A": "B"}
    edit.save(made, {})
    assert edit.entry(made) == {} and edit.own(edit.data_of(made)) == [("names", "A", "B")]


def test_the_first_choice_makes_the_file(made, file):
    edit.save(made, {})  # nothing to forget
    assert not file.exists() and edit.own(file.parent) == []
    edit.save(made, {"motif": edit.motif(made, "arches")})
    assert edit.entry(made)["motif"] == {"kind": "arches", "why": "chosen by hand", "town": "Nis"}
    edit.remove(file.parent, "teams", "7")
    edit.remove(file.parent, "names", "not there")
    assert edit.own(file.parent) == []


def test_a_logo_from_a_picture(made, tmp_path):
    im = Image.new("RGBA", (300, 100), (0, 0, 0, 0))
    im.paste((200, 0, 0, 255), (20, 40, 280, 60))
    im.save(tmp_path / "My Logo.png")
    logo = edit.add_logo(made, tmp_path / "My Logo.png")
    assert logo["logo"].startswith("my_my_logo_") and logo["mode"] in ("mono", "color")
    assert (tmp_path / "data" / "logos" / "color" / f"{logo['logo']}.png").is_file()
    (tmp_path / "bad.png").write_bytes(b"no")
    with pytest.raises(FantasyError, match="bad.png cannot be used"):
        edit.add_logo(made, tmp_path / "bad.png")
