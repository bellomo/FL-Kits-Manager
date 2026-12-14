"""Kit versions: the game's kit kept as "default", each kit made from photos a new numbered version with its photos;
the version the game has is read from the deploys, and the game's own kits are read without the app's installs."""

import datetime
import json

import pytest
from PIL import Image

from conftest import build_ftex, dxt5_block
from flkm import deploy, kit_versions
from flkm.game.files import GameFiles
from flkm.kit_versions import DEFAULT, TeamVersions
from flkm.staging import Staging

TEX = "Asset/model/character/uniform/texture/#windx11/"
NOW = datetime.datetime(2026, 12, 14, 18, 30)


def ftex(colour):
    return build_ftex(4, 4, 4, [dxt5_block(colour)])


@pytest.fixture
def png(tmp_path):
    p = tmp_path / "home_kit.png"
    Image.new("RGB", (256, 256), (200, 0, 0)).save(p)
    return p


@pytest.fixture
def photos(tmp_path):
    out = []
    for name in ("home_shirt_front_1.jpg", "home_shorts_1.jpg"):
        p = tmp_path / name
        Image.new("RGB", (4, 4), (0, 0, 200)).save(p)
        out.append(p)
    return out


@pytest.fixture
def versions(home):
    return TeamVersions(home, 186)


def test_no_versions_at_first(versions):
    assert versions.slots() == [] and versions.list("p1") == [] and versions.get("p1", DEFAULT) is None


def test_default_kept_once(versions):
    v = versions.keep_default("p1", ftex(0xF800))
    assert v.name == DEFAULT and v.method == DEFAULT and v.number == 0 and v.texture.name == "texture.ftex"
    versions.keep_default("p1", ftex(0x001F))  # the first copy stays: it is the game's own kit
    assert v.texture.read_bytes() == ftex(0xF800)


def test_versions_made_from_photos_are_numbered_by_method(versions, png, photos, tmp_path):
    versions.keep_default("p1", ftex(0xF800))
    m1 = versions.add("p1", "mapping", png, photos, ["home: unseen parts"], now=NOW)
    m2 = versions.add("p1", "mapping", other_png(tmp_path, 1), now=NOW)
    d1 = versions.add("p1", "drawn", png, now=NOW)
    assert [v.name for v in versions.list("p1")] == [DEFAULT, "mapping 1", "mapping 2", "drawn 1"]
    assert m1.texture.read_bytes() == png.read_bytes() and m1.texture.name == "texture.png"
    assert [p.name for p in m1.photos] == ["home_shirt_front_1.jpg", "home_shorts_1.jpg"]
    assert m1.made == "2026-12-14T18:30:00" and m1.notes == ("home: unseen parts",)
    assert m2.photos == () and d1.method == "drawn" and d1.number == 1
    info = json.loads((m1.folder / "version.json").read_text(encoding="utf-8"))
    assert info == {"method": "mapping", "made": "2026-12-14T18:30:00", "notes": ["home: unseen parts"]}
    assert versions.add("p1", "mapping", other_png(tmp_path, 2)).name == "mapping 3"  # now: the clock


def other_png(tmp_path, n):
    p = tmp_path / f"kit_{n}.png"
    Image.new("RGB", (256, 256), (n, 0, 0)).save(p)
    return p


def test_a_version_keeps_the_kit_as_made_and_its_colours(versions, png, tmp_path):
    made = other_png(tmp_path, 1)
    v = versions.add("p1", "mapping", png, as_made=made, colours={"shorts": "#000000"})
    assert v.as_made == v.folder / "made.png" and v.as_made.read_bytes() == made.read_bytes()
    assert v.colours == {"shorts": "#000000"}
    plain = versions.add("p1", "mapping", other_png(tmp_path, 2))
    assert plain.as_made is None and plain.colours == {}


def test_the_same_texture_again_is_the_version_it_already_is(versions, png, tmp_path):
    first = versions.add("p1", "mapping", png)
    assert versions.add("p1", "mapping", png) == first
    assert versions.add("p1", "drawn", png).name == "drawn 1"  # another method: a version of its own
    assert versions.add("p1", "mapping", other_png(tmp_path, 1)).name == "mapping 2"


def test_numbers_go_on_after_a_deleted_version(versions, tmp_path):
    for n in range(3):
        versions.add("p2", "mapping", other_png(tmp_path, n))
    png = other_png(tmp_path, 9)
    versions.delete("p2", "mapping 2")
    assert [v.name for v in versions.list("p2")] == ["mapping 1", "mapping 3"]
    assert versions.add("p2", "mapping", png).name == "mapping 4"


@pytest.mark.parametrize("method", [DEFAULT, "", "two words"])
def test_add_refuses_a_bad_method(versions, png, method):
    with pytest.raises(ValueError, match="Not a method"):
        versions.add("p1", method, png)


def test_the_default_and_unknown_versions_cannot_be_deleted(versions, png):
    versions.keep_default("p1", ftex(0xF800))
    for name in (DEFAULT, "mapping 9"):
        with pytest.raises(ValueError, match="the game's own kit, or it is gone"):
            versions.delete("p1", name)


def test_slots_in_kit_order_and_folders_without_a_texture_ignored(versions, png):
    for slot in ("g1", "p2", "p1"):
        versions.add(slot, "mapping", png)
    (versions.folder / "p3" / "mapping 1").mkdir(parents=True)  # left half made: no texture
    (versions.folder / "p1" / "notes.txt").write_text("x", encoding="utf-8")
    assert versions.slots() == ["p1", "p2", "g1"]


def test_an_unknown_method_is_listed_last_and_a_damaged_version_json_is_ignored(versions, png):
    versions.add("p1", "drawn", png)
    versions.add("p1", "other", png)
    (versions.folder / "p1" / "drawn 1" / "version.json").write_text("{", encoding="utf-8")
    listed = versions.list("p1")
    assert [v.name for v in listed] == ["drawn 1", "other 1"] and listed[0].made == ""


def test_of_source_names_the_version_of_a_staged_texture(versions, png, tmp_path):
    m1 = versions.add("p1", "mapping", png)
    default = versions.keep_default("p1", ftex(0xF800))
    assert versions.of_source("p1", str(m1.texture)) == "mapping 1"
    assert versions.of_source("p1", str(default.texture)) == DEFAULT
    assert versions.of_source("p2", str(m1.texture)) is None  # another kit's
    assert versions.of_source("p1", str(m1.folder / "photos" / "x.jpg")) is None
    assert versions.of_source("p1", str(tmp_path / "mapping 1" / "texture.png")) is None
    assert versions.of_source("p1", None) is None and versions.of_source("p1", "") is None


def test_in_game_from_the_deploys(versions, png, home, tmp_path):
    m1 = versions.add("p1", "mapping", png)
    assert versions.in_game("p1", {}) == DEFAULT  # never installed by the app
    assert versions.in_game("p1", {"p1": str(m1.texture)}) == "mapping 1"
    assert versions.in_game("p1", {"p1": str(tmp_path / "chosen.ftex")}) is None  # Replace...: not a version


def _manifest(home, deploy_id, changes, undone=False):
    d = home / "deploys" / deploy_id
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(
        json.dumps({"id": deploy_id, "changes": changes, "files": [], "undone": undone}), encoding="utf-8"
    )


def change(slot, source, team_id=186, kind="texture"):
    return {"team_id": team_id, "team_name": "Team", "slot": slot, "kind": kind, "source": source}


def test_installed_takes_the_newest_deploy_not_undone(home):
    assert deploy.installed(home, 186) == {}
    _manifest(home, "20261201-1", [change("p1", "a"), change("p2", "b"), change("p1", "x", team_id=7)])
    _manifest(home, "20261202-1", [change("p1", "c"), change("crest", "logo", kind="logo")])
    _manifest(home, "20261203-1", [change("p1", "d"), change("p2", "e")], undone=True)
    assert deploy.installed(home, 186) == {"p1": "c", "p2": "b"}


def test_the_version_installed_by_a_real_deploy(game, home, versions, png):
    sider = game / "SiderAddons"
    (sider / "livecpk" / "_World" / TEX).mkdir(parents=True)
    (sider / "livecpk" / "_World" / TEX / "u0186p1.ftex").write_bytes(ftex(0xF800))
    (sider / "sider.ini").write_text('[sider]\ncpk.root = ".\\livecpk\\_World"\n', encoding="utf-8")
    m1 = versions.add("p1", "mapping", png)
    staging = Staging(home / "staging")
    staging.add(186, "Team", "p1", m1.texture, ftex(0xF800)[:0x40])
    deploy.deploy(game, staging, home, game_running=lambda: False, today=datetime.date(2026, 12, 14))
    assert versions.in_game("p1", deploy.installed(home, 186)) == "mapping 1"
    # the game's own kit, without the app's install (now first in sider.ini)
    original = kit_versions.original_kits(GameFiles(game), 186)
    assert [k.slot for k in original] == ["p1"] and original[0].texture().data == ftex(0xF800)
    deploy.undo(game, home, lambda: False)
    assert versions.in_game("p1", deploy.installed(home, 186)) == DEFAULT


def test_original_kits_skip_the_apps_kitserver_copy(game):
    kits_dir = game / "SiderAddons" / "content" / "kits"
    for folder, colour in (("Mine", 0xF800), ("FLKitsManager/186 Team", 0x001F)):
        (kits_dir / folder / "p1").mkdir(parents=True)
        (kits_dir / folder / "p1" / "u186p1.ftex").write_bytes(ftex(colour))
    (kits_dir / "map.txt").write_text(
        '186, "Mine"\n'
        "# >>> FL Kits Manager: the lines below are written by the app, do not edit them >>>\n"
        '186, "FLKitsManager\\186 Team"\n'
        "# <<< FL Kits Manager <<<\n",
        encoding="utf-8",
    )
    files = GameFiles(game)
    [kit] = kit_versions.original_kits(files, 186)
    assert kit.texture().data == ftex(0xF800) and files.roots == GameFiles(game).roots  # files left as they were


def test_original_kits_without_a_map(game):
    assert kit_versions.original_kits(GameFiles(game), 186) == []
