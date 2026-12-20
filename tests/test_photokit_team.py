"""A team's kits from photos, end to end, on a fake game made here: crest from the game, maker from the photo and the
makers' cache, one texture per kit, staged like Replace…"""

import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from conftest import build_ftex, dxt5_block, shirt_photo
from flkm.game import ftex, ftex_write, kits
from flkm.game.files import GameFiles
from flkm.photokit import PhotoKitError, models, team
from flkm.photokit.draft import write_team_json
from flkm.photokit.maker import save_maker
from flkm.staging import Staging

RED, BLACK, YELLOW, WHITE, BLUE = (200, 30, 40), (20, 20, 20), (240, 200, 0), (255, 255, 255), (30, 70, 160)
CREAM = (240, 230, 190)
MAKER = (BLACK, (0.36, 0.29, 0.42, 0.33))
CREST = (YELLOW, (0.58, 0.28, 0.64, 0.35))
SPONSOR = (WHITE, (0.40, 0.42, 0.60, 0.50))
CREST_COLOUR = (0, 160, 80, 255)
REAL_PREPARE = team.cutout.prepare


@pytest.fixture
def fake_game(game):
    """a fake game whose livecpk has the 512 px crest of team 186"""
    (game / "SiderAddons" / "sider.ini").write_text('cpk.root = ".\\livecpk\\_World"\n', encoding="utf-8")
    flag = game / "SiderAddons" / "livecpk" / "_World" / "common" / "render" / "symbol" / "flag"
    flag.mkdir(parents=True)
    Image.new("RGBA", (512, 512), CREST_COLOUR).save(flag / "e_000186_r_ll.png")
    (game / "Data").mkdir()
    return GameFiles(game)


def photos(tmp_path):
    src = tmp_path / "photos"
    src.mkdir()
    shirt_photo(size=800, collar=RED, logos=[MAKER, CREST, SPONSOR]).save(src / "home front.png")
    Image.new("RGB", (60, 60), BLACK).save(src / "home shorts.jpg")
    shirt_photo(size=800, body=CREAM, collar=CREAM, sleeve=BLUE).save(src / "away.png")
    return src


def test_copy_photos_names_them_for_the_draft(tmp_path):
    src = photos(tmp_path)
    ref = team.copy_photos(
        {
            "home": {"shirt": [src / "home front.png"], "shorts": [src / "home shorts.jpg"]},
            "away": {"shirt": [src / "away.png"], "back": [src / "away.png"], "socks": [src / "away.png"]},
        },
        tmp_path / "work",
    )
    names = sorted(p.name for p in ref.iterdir())
    assert names == ["away_1.png", "away_socks_1.png", "back_away_1.png", "home_1.png", "home_shorts_1.jpg"]
    team.copy_photos({"gk": {"shirt": [src / "away.png", src / "away.png"]}}, tmp_path / "work")  # replaces them
    assert sorted(p.name for p in ref.iterdir()) == ["gk_1.png", "gk_2.png"]


def test_copy_photos_refuses_what_is_not_a_kit_photo(tmp_path):
    (tmp_path / "notes.txt").write_text("x")
    for choice, message in (
        ({"training": {"shirt": [tmp_path / "a.png"]}}, "not a kit photo"),
        ({"home": {"hat": [tmp_path / "a.png"]}}, "not a kit photo"),
        ({"home": {"shirt": [tmp_path / "notes.txt"]}}, "notes.txt"),
    ):
        with pytest.raises(PhotoKitError, match=message):
            team.copy_photos(choice, tmp_path / "work")
    assert not (tmp_path / "work").exists()


def test_make_team_end_to_end(fake_game, tmp_path):
    src, work, makers = photos(tmp_path), tmp_path / "work", tmp_path / "makers"
    team.copy_photos(
        {
            "home": {"shirt": [src / "home front.png"], "shorts": [src / "home shorts.jpg"]},
            "away": {"shirt": [src / "away.png"]},
        },
        work,
    )
    made = team.make_team(fake_game, 186, work, makers, method="drawn")
    assert set(made.textures) == {"p1", "p2"} and made.missing == ["third", "gk"]
    assert (made.maker, made.new_maker) == ("maker_1", True) and (makers / "maker_1.png").is_file()
    assert "maker: maker_1 (new in the cache)" in made.notes
    back = "the back (the front mirrored, no back sponsor)"
    assert f"home: no photo of {back}, the socks (the shorts colour)" in made.notes
    assert f"away: no photo of {back}, the shorts (the shirt colour), the socks (the shorts colour)" in made.notes
    t = json.loads((work / "team.json").read_text(encoding="utf-8"))
    assert (t["crest"], t["maker"]) == ("crest.png", "maker_1")
    home = Image.open(made.textures["p1"])
    assert home.size == (2048, 2048) and home.getpixel((1024, 1500))[:3] == RED
    crest = t["kits"]["home"]["crest_pos"]
    x, y = round(1024 + (crest["tx"] - 0.5) * 520), round(897 + 1133 * crest["cy"])
    assert home.getpixel((x, y))[:3] == CREST_COLOUR[:3]  # the game's crest where the photo has its crest
    # away: no maker on its photo -> the cached mask, in the away kit's maker colour, where home has its maker
    away, pos = Image.open(made.textures["p2"]), t["kits"]["away"]["maker_pos"]
    x, y = round(1024 + (pos["tx"] - 0.5) * 520), round(897 + 1133 * pos["cy"])
    assert "#%02x%02x%02x" % away.getpixel((x, y))[:3] == t["kits"]["away"]["maker_color"]

    # the same team again with the home photos only: the maker comes from the cache, the old away texture goes
    team.copy_photos({"home": {"shirt": [src / "home front.png"]}}, work)
    again = team.make_team(fake_game, 186, work, makers, method="drawn")
    assert (again.maker, again.new_maker, set(again.textures)) == ("maker_1", False, {"p1"})
    assert not (work / "away.png").exists() and "maker: maker_1 (from the cache)" in again.notes


def test_make_team_drawn_says_its_steps(fake_game, tmp_path):
    src, work = photos(tmp_path), tmp_path / "work"
    team.copy_photos({"home": {"shirt": [src / "home front.png"]}, "away": {"shirt": [src / "away.png"]}}, work)
    said = []
    team.make_team(fake_game, 186, work, tmp_path / "makers", method="drawn", progress=lambda *s: said.append(s))
    assert said == [
        (0, 5, "draft from the photos"),
        (1, 5, "home, away: logos on the photos"),
        (2, 5, "maker's logo"),
        (3, 5, "home: drawing"),
        (4, 5, "away: drawing"),
        (5, 5, "done"),
    ]
    said.clear()  # only the kits to make are named
    team.make_team(
        fake_game, 186, work, tmp_path / "makers", method="drawn", progress=lambda *s: said.append(s), only={"away"}
    )
    assert said == [
        (0, 4, "draft from the photos"),
        (1, 4, "away: logos on the photos"),
        (2, 4, "maker's logo"),
        (3, 4, "away: drawing"),
        (4, 4, "done"),
    ]


def test_deduced_notes():
    kits = {
        "home": {"_draft": {"deduced": []}},
        "away": {"_draft": {"deduced": ["shorts", "socks", "back"]}},
        "gk": {"_draft": {"deduced": ["socks"]}},
        "third": {},  # a team.json written by hand
    }
    assert team.deduced_notes({"kits": kits}) == [
        "away: no photo of the back (the front mirrored, no back sponsor), the shorts (the shirt colour), "
        "the socks (the shorts colour)",
        "gk: no photo of the socks (the shorts colour)",
    ]


def test_make_team_without_a_crest_in_the_game(fake_game, tmp_path):
    with pytest.raises(PhotoKitError, match="no crest for team 7"):
        team.make_team(fake_game, 7, tmp_path, tmp_path / "makers", method="drawn")


def fake_steps(monkeypatch, kits_json):
    """draft and build replaced by fakes: the draft writes kits_json, the build writes nothing"""

    def draft(folder, crest=None, force=False, tones=None):
        drafted.append(tones)
        path = f"{folder}/team.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"crest": crest, "kits": kits_json}, f)
        return path, [], []

    drafted = []
    monkeypatch.setattr(team, "draft_team", draft)
    monkeypatch.setattr(team, "build_team", lambda folder, makers, on_kit=None, only=None: {})
    return drafted


def test_make_team_keeps_the_logos_when_asked_and_has_no_maker(fake_game, tmp_path, monkeypatch):
    fake_steps(monkeypatch, {"home": {"body": "#000000"}})
    (tmp_path / "logos").mkdir()
    (tmp_path / "home.png").write_bytes(b"old")
    (tmp_path / "crest.png").write_bytes(b"")
    made = team.make_team(fake_game, 186, tmp_path, tmp_path / "makers", keep_logos=True, method="drawn")
    assert (tmp_path / "logos").is_dir() and made.maker is None and made.textures == {}
    assert "maker" not in json.loads((tmp_path / "team.json").read_text(encoding="utf-8"))
    assert not (tmp_path / "home.png").exists() and (tmp_path / "crest.png").stat().st_size > 0
    team.make_team(fake_game, 186, tmp_path, tmp_path / "makers", method="drawn")
    assert not (tmp_path / "logos").exists()


def maker_logo(path, shape):
    a = np.zeros((40, 80, 4), np.uint8)
    if shape == "bar":
        a[10:30, :] = (0, 0, 0, 255)
    else:
        a[:, 30:50] = (0, 0, 0, 255)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(a).save(path)
    return Image.fromarray(a)


def test_cached_maker(tmp_path):
    makers = tmp_path / "makers"
    shown = {"kits": {"away": {}, "home": {"maker_logo": {"file": "logos/home_1_c01.png"}}}}
    hidden = {"kits": {"home": {}}}
    bar = maker_logo(tmp_path / "logos" / "home_1_c01.png", "bar")
    assert team._cached_maker(tmp_path, hidden, makers, None) == (None, False)
    assert team._cached_maker(tmp_path, hidden, makers, "errea") == (None, False)  # not in the cache
    assert team._cached_maker(tmp_path, shown, makers, "errea") == ("errea", True)  # saved under the name given
    assert team._cached_maker(tmp_path, shown, makers, "errea") == ("errea", False)
    assert team._cached_maker(tmp_path, hidden, makers, "errea") == ("errea", False)  # hidden, but cached
    assert team._cached_maker(tmp_path, shown, makers, None) == ("errea", False)  # recognised
    save_maker(bar, makers, "errea")
    maker_logo(tmp_path / "logos" / "home_1_c01.png", "post")
    assert team._cached_maker(tmp_path, shown, makers, None) == ("maker_1", True)  # another shape: a new maker


def test_stage_textures_like_replace(tmp_path):
    png = tmp_path / "home.png"
    Image.new("RGBA", (256, 256), (200, 30, 40, 255)).save(png)
    old = tmp_path / "u186p1.ftex"
    header = bytearray(build_ftex(4, 4, 4, [dxt5_block(0)])[:0x40])
    old.write_bytes(build_ftex(4, 4, 4, [dxt5_block(0)]))
    current = {"p1": kits.Kit(186, "p1", "kitserver", file=old)}
    made = team.MadeTeam(tmp_path, {"p1": png, "p2": png}, None)
    staging = Staging(tmp_path / "staging")
    changes = team.stage_textures(staging, 186, "Test FC", made, current)
    assert [(c.slot, c.source) for c in changes] == [("p1", str(png)), ("p2", str(png))]
    tex = ftex.parse(staging.path(changes[0]).read_bytes())
    assert tex.width == 256 and staging.path(changes[0]).read_bytes()[:4] == bytes(header[:4])
    assert set(staging.for_team(186)) == {"p1", "p2"}


def test_a_texture_whose_numbers_would_not_read_stages_the_kit_with_its_fonts(tmp_path):
    folder = tmp_path / "Test FC" / "p1"
    folder.mkdir(parents=True)
    (folder / "config.txt").write_text("KitFile=u186p1\nBackNumbersFile=u186p1_back\n", encoding="utf-8")
    strip = Image.new("RGBA", (64, 16), (240, 240, 240, 0))
    strip.paste((240, 240, 240, 255), (8, 2, 24, 14))
    (folder / "u186p1_back.ftex").write_bytes(ftex_write.encode_strip(strip))
    (folder / "u186p1.ftex").write_bytes(build_ftex(4, 4, 4, [dxt5_block(0)]))
    white, navy = tmp_path / "white.png", tmp_path / "navy.png"
    Image.new("RGB", (256, 256), (245, 245, 245)).save(white)
    Image.new("RGB", (256, 256), (20, 30, 90)).save(navy)
    current = kits.Kit(186, "p1", "kitserver", file=folder / "u186p1.ftex")
    staging = Staging(tmp_path / "staging")
    change = team.stage_texture(staging, 186, "Test FC", "p1", white, current)
    assert (change.kind, change.texture, change.source) == ("kit", "u186p1.ftex", str(white))
    staged = staging.path(change)
    assert sorted(p.name for p in staged.iterdir()) == ["config.txt", "u186p1.ftex", "u186p1_back.ftex"]
    assert ftex.parse((staged / "u186p1.ftex").read_bytes()).width == 256
    glyph = ftex.to_image(ftex.parse((staged / "u186p1_back.ftex").read_bytes())).getpixel((16, 8))
    assert max(glyph[:3]) < 60  # dark numbers on the white kit
    assert "ShirtColor1=#f5f5f5" in (staged / "config.txt").read_text(encoding="utf-8")  # the kit's colours
    navy_kit = team.stage_texture(staging, 186, "Test FC", "p1", navy, current)
    assert navy_kit.kind == "kit"  # every method: a kitserver kit is staged whole, with its colours
    assert (staging.path(navy_kit) / "u186p1_back.ftex").read_bytes() == (folder / "u186p1_back.ftex").read_bytes()
    assert team.stage_texture(staging, 186, "Test FC", "p2", navy, None).kind == "texture"  # no kit to make it from
    new = team.stage_texture(staging, 186, "Test FC", "g2", navy, None, {"p1": current})
    assert (new.kind, new.texture) == ("kit", "u186g2.ftex")  # a slot the team has not got, from the nearest


def test_place_photos_by_name_then_in_the_first_empty_cells(tmp_path):
    named = [tmp_path / "away_shorts_1.png", tmp_path / "h1.jpg", tmp_path / "back_home.png"]
    other = [tmp_path / "IMG_0001.jpg", tmp_path / "IMG_0002.webp"]
    chosen, left = team.place_photos(named + other, {("home", "shirt"): tmp_path / "old.png"})
    assert chosen[("away", "shorts")] == named[0] and chosen[("home", "back")] == named[2]
    assert chosen[("home", "shirt")] == named[1]  # the name says so: it replaces the old one
    assert chosen[("home", "shorts")] == other[0] and chosen[("home", "socks")] == other[1]  # next empty cells
    assert left == []
    full = {cell: tmp_path / "x.png" for cell in team.CELLS}
    chosen, left = team.place_photos(other, full)
    assert chosen == full and left == other


def test_photos_in_folder(tmp_path):
    for name in ("b.png", "a.JPG", "c.webp", "notes.txt", "_grid.png"):
        (tmp_path / name).write_bytes(b"")
    (tmp_path / "sub").mkdir()
    assert [p.name for p in team.photos_in_folder(tmp_path)] == ["_grid.png", "a.JPG", "b.png", "c.webp"]


def test_save_pasted_numbers_the_pictures(tmp_path):
    first = team.save_pasted(Image.new("RGBA", (10, 10), (255, 0, 0, 255)), tmp_path)
    second = team.save_pasted(Image.new("RGB", (10, 10)), tmp_path)
    assert (first.name, second.name) == ("pasted_1.png", "pasted_2.png") and first.parent == tmp_path / "pasted"
    assert Image.open(first).getpixel((0, 0))[:3] == (255, 0, 0)


def test_chosen_to_photos():
    chosen = {("home", "shirt"): "h.png", ("home", "back"): "b.png", ("away", "socks"): "s.png"}
    assert team.chosen_to_photos(chosen) == {
        "home": {"shirt": ["h.png"], "back": ["b.png"]},
        "away": {"socks": ["s.png"]},
    }


def test_make_team_with_a_crest_given(fake_game, tmp_path, monkeypatch):
    fake_steps(monkeypatch, {"home": {"body": "#000000"}})
    team.make_team(fake_game, 7, tmp_path, tmp_path / "makers", crest=Image.new("RGBA", (64, 64), (1, 2, 3, 255)))
    assert Image.open(tmp_path / "crest.png").getpixel((5, 5)) == (1, 2, 3, 255)  # the team has none in the game


def test_make_team_with_the_colours_of_one_photo(fake_game, tmp_path, monkeypatch):
    drafted = fake_steps(monkeypatch, {"home": {"body": "#000000"}})
    team.make_team(fake_game, 186, tmp_path, tmp_path / "makers", tones={"home": "back"}, method="drawn")
    team.make_team(fake_game, 186, tmp_path, tmp_path / "makers", method="drawn")
    assert drafted == [{"home": "back"}, None]


def test_saved_tones(tmp_path):
    assert team.saved_tones(tmp_path) == {}  # never made
    kits = {"home": {"_draft": {"tone": "back"}}, "away": {"_draft": {}}, "gk": {}}
    (tmp_path / "team.json").write_text(json.dumps({"kits": kits}), encoding="utf-8")
    assert team.saved_tones(tmp_path) == {"home": "back"}


def test_copy_photos_from_the_photos_copied_before(tmp_path):
    src = photos(tmp_path)
    ref = team.copy_photos({"home": {"shirt": [src / "away.png"]}}, tmp_path / "work")
    again = team.copy_photos({"away": {"shirt": [ref / "home_1.png"]}}, tmp_path / "work")
    assert [p.name for p in again.iterdir()] == ["away_1.png"]
    assert (again / "away_1.png").read_bytes() == (src / "away.png").read_bytes()


def test_made_before(tmp_path):
    assert team.made_before(tmp_path) is None
    (tmp_path / "away.png").write_bytes(b"png")
    (tmp_path / "crest.png").write_bytes(b"png")
    made = team.made_before(tmp_path)
    assert (made.folder, made.textures, made.maker, made.notes) == (tmp_path, {"p2": tmp_path / "away.png"}, None, [])
    assert made.method == "drawn"  # no team.json, or one made before the methods: drawn
    (tmp_path / "team.json").write_text(json.dumps({"method": "mapping", "kits": {}}), encoding="utf-8")
    assert team.made_before(tmp_path).method == "mapping"
    (tmp_path / "team.json").write_text(json.dumps({"kits": {}}), encoding="utf-8")
    assert team.made_before(tmp_path).method == "drawn"


def test_slot_photos_and_notes(tmp_path):
    ref = tmp_path / "ref"
    ref.mkdir()
    for name in ("home_1.png", "back_home_1.jpg", "away_socks_1.png", "pasted.png"):
        (ref / name).write_bytes(b"")
    assert {s: [p.name for p in ps] for s, ps in team.slot_photos(tmp_path).items()} == {
        "p1": ["back_home_1.jpg", "home_1.png"],
        "p2": ["away_socks_1.png"],
    }
    assert team.slot_photos(tmp_path / "none") == {}
    notes = ["maker: x (from the cache)", "home: no photo of the socks", "gk: no shirt front", "away: own models"]
    assert team.slot_notes(notes, ["p1", "p2"]) == {
        "p1": ["maker: x (from the cache)", "home: no photo of the socks"],
        "p2": ["maker: x (from the cache)", "away: own models"],
    }


def test_keep_versions(tmp_path, home):
    from flkm.kit_versions import TeamVersions

    png = tmp_path / "home.png"
    Image.new("RGB", (256, 256), RED).save(png)
    (tmp_path / "ref").mkdir()
    (tmp_path / "ref" / "home_1.png").write_bytes(b"photo")
    old = tmp_path / "u186p1.ftex"
    old.write_bytes(build_ftex(4, 4, 4, [dxt5_block(0)]))
    versions = TeamVersions(home, 186)
    made = team.MadeTeam(tmp_path, {"p1": png, "p2": png}, None, notes=["home: no photo of the socks"])
    kept = team.keep_versions(versions, made, {"p1": kits.Kit(186, "p1", "kitserver", file=old)})
    assert kept.textures == {s: versions.get(s, "mapping 1").texture for s in ("p1", "p2")}
    assert [v.name for v in versions.list("p1")] == ["default", "mapping 1"]
    assert [v.name for v in versions.list("p2")] == ["mapping 1"]  # the game has no away kit: no default
    assert versions.get("p1", "default").texture.read_bytes() == old.read_bytes()
    first = versions.get("p1", "mapping 1")
    assert [p.name for p in first.photos] == ["home_1.png"] and first.notes == ("home: no photo of the socks",)
    assert versions.get("p2", "mapping 1").photos == () and made.textures["p1"] == png  # made itself unchanged


# ---- the mapping method (the fake shirt model of fake_shirt.py, small textures)


@pytest.fixture
def mapped(monkeypatch, tmp_path):
    """the mapping on the fake models: textures 256 px, the photos cut out by their backdrop, a draft that finds a
    maker's logo on the home photo; returns the work folder"""
    import fake_shirt
    from flkm.photokit import lower, mapping, uvraster

    monkeypatch.setattr(uvraster, "TEX", 256)
    monkeypatch.setattr(mapping, "VIEW", 256)
    asked = []

    def load_shirt(game, kit_models):
        asked.append(kit_models)
        return fake_shirt.meshes()

    monkeypatch.setattr(team.mapping, "load", load_shirt)
    monkeypatch.setattr(team.lower, "load", lambda game, kit_models: lower.Lower(*fake_shirt.lower_meshes()))
    monkeypatch.setattr(team.cutout, "session", lambda: None)

    def prepare(img, sess):
        rgb = np.asarray(img.convert("RGB"))
        return img.convert("RGB"), (np.abs(rgb.astype(int) - fake_shirt.BACKDROP).max(-1) > 3), {"mask": "test"}

    monkeypatch.setattr(team.cutout, "prepare", prepare)

    def draft(folder, crest=None, force=False, tones=None):
        maker_logo(Path(folder) / "logos" / "home_1_c01.png", "bar")
        path = f"{folder}/team.json"
        kits = {"home": {"body": "#c81e28", "maker_logo": {"file": "logos/home_1_c01.png"}}}
        Path(path).write_text(json.dumps({"crest": crest, "kits": kits}), encoding="utf-8")
        return path, ["third", "gk"], ["home: maker found"]

    monkeypatch.setattr(team, "draft_team", draft)
    tex = np.zeros((256, 256, 3), np.uint8)
    tex[:] = RED
    tex[150:170] = WHITE  # a white band across the shirt
    work = tmp_path / "work"
    (work / "ref").mkdir(parents=True)
    fake_shirt.photo(tex)[0].save(work / "ref" / "home_1.png")
    fake_shirt.photo(tex, "back")[0].save(work / "ref" / "back_away_1.png")  # away: no shirt front
    return work, asked


def test_make_team_by_mapping(fake_game, mapped, tmp_path):
    work, asked = mapped
    (work / "away.png").write_bytes(b"old")
    own = models.KitModels(collar=40)
    made = team.make_team(fake_game, 186, work, tmp_path / "makers", kit_models={"p1": own})
    assert made.method == "mapping" and set(made.textures) == {"p1"} and made.models == {"p1": own}
    assert asked == [own] and not (work / "away.png").exists()
    t = json.loads((work / "team.json").read_text(encoding="utf-8"))
    assert (t["method"], t["maker"]) == ("mapping", "maker_1")
    assert made.notes[0].startswith("maker: maker_1") and "no U2-Net model" in made.notes[1]  # no draft notes
    assert made.notes[2] == (
        "home: no photo of the back (plain), the shorts (the kit's darker colour, with the crest and the maker's "
        "logo), the socks (the kit's lighter colour)"
    )
    assert made.notes[3] == "home: made on the kit's own models (collar 40, shorts 1)"
    home = np.asarray(Image.open(made.textures["p1"]).convert("RGB"))
    assert home.shape == (256, 256, 3)
    crest = home[199:210, 11:22].reshape(-1, 3)
    assert (np.abs(crest.astype(int) - CREST_COLOUR[:3]).max(-1) < 10).any()  # the game's crest on the shorts


def test_make_team_by_mapping_with_the_usual_models_and_a_session(fake_game, mapped, tmp_path, monkeypatch):
    work, asked = mapped
    monkeypatch.setattr(team.cutout, "session", lambda: "session")
    real = team.mapping.shirt
    monkeypatch.setattr(team.mapping, "shirt", lambda *a: real(*a)._replace(main=None))
    (work / "ref" / "home_shorts_1.png").write_bytes((work / "ref" / "home_1.png").read_bytes())
    (work / "ref" / "home_socks_1.png").write_bytes((work / "ref" / "home_1.png").read_bytes())
    (work / "ref" / "back_home_1.png").write_bytes((work / "ref" / "home_1.png").read_bytes())
    (work / "ref" / "notes.png").write_bytes(b"x")  # no kit in its name: left out
    made = team.make_team(fake_game, 186, work, tmp_path / "makers")
    assert asked == [models.KitModels()] and made.models == {"p1": models.KitModels()}
    assert made.notes[1:] == ["home: no shirt front found on the photo: the kit's colours could not be read"]


def test_make_team_by_mapping_without_the_models_or_photos(fake_game, mapped, tmp_path, monkeypatch):
    work, _ = mapped
    monkeypatch.setattr(team.lower, "load", lambda game, kit_models: None)
    with pytest.raises(PhotoKitError, match="kit models were not found"):
        team.make_team(fake_game, 186, work, tmp_path / "makers")
    shutil.rmtree(work / "ref")
    assert team.make_team(fake_game, 186, work, tmp_path / "makers").textures == {}


def test_make_team_by_mapping_says_its_steps(fake_game, mapped, tmp_path):
    work, _ = mapped
    said = []
    team.make_team(fake_game, 186, work, tmp_path / "makers", progress=lambda *s: said.append(s))
    assert said == [
        (0, 5, "draft from the photos"),
        (1, 5, "home: logos on the photos"),
        (2, 5, "maker's logo"),
        (3, 5, "home: cut-out and mapping of the shirt"),
        (4, 5, "home: shorts and socks"),
        (5, 5, "done"),
    ]


def test_make_team_by_fm_mapping(fake_game, mapped, tmp_path, monkeypatch):
    """the Football Manager image of the shirt laid by the fixed map (fm.py), the rest like the mapping"""
    import fake_fm

    work, asked = mapped
    fake_fm.image(RED, sleeves=WHITE).save(work / "ref" / "home_1.png")
    laid = []
    real = team.fm_templates.fm.shirt
    monkeypatch.setattr(team.fm_templates.fm, "shirt", lambda *a: laid.append(1) or real(*a))
    monkeypatch.setattr(team.cutout, "prepare", REAL_PREPARE)
    made = team.make_team(fake_game, 186, work, tmp_path / "makers", method="fm")
    assert made.method == "fm" and set(made.textures) == {"p1"} and laid == [1]
    assert "home: no photo of the back (plain)" in made.notes[-1]
    assert json.loads((work / "team.json").read_text(encoding="utf-8"))["method"] == "fm"
    home = np.asarray(Image.open(made.textures["p1"]).convert("RGB")).astype(int)
    assert np.abs(home[160:200, 110:146] - RED[:3]).max() < 30  # the chest


def test_fm_mapping_takes_images_of_other_templates_laid_on_fc12(fake_game, mapped, tmp_path, monkeypatch):
    """an image of another FM template (fm_templates.py) is accepted and laid on FC'12 before the fixed map"""
    import fake_fm

    work, asked = mapped
    fake_fm.wide(RED, sleeves=WHITE).save(work / "ref" / "home_1.png")
    fronts = []
    real = team.fm_templates.fm.shirt
    monkeypatch.setattr(team.fm_templates.fm, "shirt", lambda m, p, *a: fronts.append(p["front"]) or real(m, p, *a))
    monkeypatch.setattr(team.cutout, "prepare", REAL_PREPARE)
    made = team.make_team(fake_game, 186, work, tmp_path / "makers", method="fm")
    assert set(made.textures) == {"p1"} and len(fronts) == 1
    team.fm_templates.fm.check(fronts[0])
    home = np.asarray(Image.open(made.textures["p1"]).convert("RGB")).astype(int)
    assert np.abs(home[160:200, 110:146] - RED[:3]).max() < 30  # the chest


def test_fm_mapping_refuses_a_photo_before_making_anything(fake_game, mapped, tmp_path):
    work, asked = mapped
    (work / "home.png").write_bytes(b"made before")
    with pytest.raises(PhotoKitError, match="home: not a Football Manager kit image"):
        team.make_team(fake_game, 186, work, tmp_path / "makers", method="fm")
    assert asked == [] and (work / "home.png").read_bytes() == b"made before"


def test_steps_never_go_past_the_total():
    said = []
    step = team._Steps(lambda *s: said.append(s), 1)
    step("one")
    step("two")  # more steps than counted (a kit drawn without a photo of its own)
    step.end()
    assert said == [(0, 1, "one"), (1, 1, "two"), (1, 1, "done")]


def test_make_team_unknown_method(fake_game, tmp_path):
    with pytest.raises(PhotoKitError, match="no method painted: mapping or fm or drawn"):
        team.make_team(fake_game, 186, tmp_path, tmp_path / "makers", method="painted")


# ---- the shorts and socks colour, changed after the kits are made


def colour_masks():
    import fake_shirt
    from flkm.photokit import lower

    low = lower.Lower(*fake_shirt.lower_meshes())
    return low.shorts_mask(), low.socks_mask()


def test_change_the_shorts_and_socks_colour(fake_game, mapped, tmp_path):
    work, _ = mapped
    makers = tmp_path / "makers"
    made = team.make_team(fake_game, 186, work, makers)
    as_made = np.asarray(Image.open(made.textures["p1"]).convert("RGB"))
    hexes = team.kit_palette(fake_game, work, "p1")
    assert np.abs(team._rgb(hexes[0]) - RED).max() <= 3 and "#ffffff" in hexes  # red with a white band
    assert team.chosen_colours(work) == {}
    png = team.recolour_kit(fake_game, work, makers, "p1", shorts="#ffffff", socks="#000000")
    shorts, socks = colour_masks()
    tex = np.asarray(Image.open(png).convert("RGB"))
    assert png == work / "home.png" and (np.asarray(Image.open(work / "home_made.png").convert("RGB")) == as_made).all()
    assert (tex[socks] == 0).all() and (tex[shorts] == 255).mean() > 0.9
    crest = tex[199:210, 11:22].reshape(-1, 3)
    assert (np.abs(crest.astype(int) - CREST_COLOUR[:3]).max(-1) < 10).any()  # the crest stays on the shorts
    maker = tex[199:210, 237:247].reshape(-1, 3)
    assert (maker.max(-1) < 60).any()  # the maker's logo: the kit's light colour is white too, so black
    assert team.chosen_colours(work) == {"p1": {"shorts": "#ffffff", "socks": "#000000"}}
    assert team.kit_palette(fake_game, work, "p1") == hexes  # read from the kit as made

    png = team.recolour_kit(fake_game, work, makers, "p1", socks="#00ff00")  # the shorts as made again
    tex = np.asarray(Image.open(png).convert("RGB"))
    assert (tex[shorts] == as_made[shorts]).all() and (tex[socks] == (0, 255, 0)).all()
    assert team.chosen_colours(work) == {"p1": {"socks": "#00ff00"}}
    team.recolour_kit(fake_game, work, makers, "p1")
    assert team.chosen_colours(work) == {} and (np.asarray(Image.open(png).convert("RGB")) == as_made).all()

    team.recolour_kit(fake_game, work, makers, "p1", socks="#00ff00")
    team.make_team(fake_game, 186, work, makers)  # made again: as made, no colours chosen
    assert not (work / "home_made.png").exists() and team.chosen_colours(work) == {}


def test_change_the_colours_without_crest_maker_or_team_json(fake_game, mapped, tmp_path):
    work, _ = mapped
    team.make_team(fake_game, 186, work, tmp_path / "makers")
    other = tmp_path / "other"
    other.mkdir()
    shutil.copyfile(work / "home.png", other / "home.png")
    team.recolour_kit(fake_game, other, tmp_path / "makers", "p1", shorts="#0000ff")
    t = json.loads((other / "team.json").read_text(encoding="utf-8"))
    assert t == {"colours": {"home": {"shorts": "#0000ff"}}, "kits": {}}
    t["maker"] = "gone"  # a maker no longer in the cache
    (other / "team.json").write_text(json.dumps(t), encoding="utf-8")
    png = team.recolour_kit(fake_game, other, tmp_path / "makers", "p1", shorts="#0000ff")
    shorts, _ = colour_masks()
    assert (np.asarray(Image.open(png).convert("RGB"))[shorts] == (0, 0, 255)).all()  # no crest, no logo


def test_chosen_colours_read_from_team_json(tmp_path):
    assert team.chosen_colours(tmp_path) == {}
    colours = {"away": {"socks": "#111111"}, "fourth": {"socks": "#222222"}}
    (tmp_path / "team.json").write_text(json.dumps({"colours": colours, "kits": {}}), encoding="utf-8")
    assert team.chosen_colours(tmp_path) == {"p2": {"socks": "#111111"}}


def test_colours_without_the_games_models(fake_game, mapped, tmp_path, monkeypatch):
    work, _ = mapped
    team.make_team(fake_game, 186, work, tmp_path / "makers")
    monkeypatch.setattr(team.lower, "load", lambda game, kit_models: None)
    with pytest.raises(PhotoKitError, match="the colours cannot be changed"):
        team.kit_palette(fake_game, work, "p1")


def test_masks_fitted_to_the_texture_size():
    mask = np.zeros((4, 4), bool)
    mask[:2, :2] = True
    assert team._fit(mask, 4) is mask
    big = team._fit(mask, 8)
    assert big.shape == (8, 8) and big[:4, :4].all() and not big[4:].any()


# ---- saved versions: kept with their colours, opened again in the work folder


def colours_work(work, colours):
    (work / "ref").mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 8), (200, 0, 0)).save(work / "ref" / "home_1.png")
    Image.new("RGB", (8, 8), (1, 2, 3)).save(work / "home.png")
    Image.new("RGB", (8, 8), (4, 5, 6)).save(work / "home_made.png")
    write_team_json(str(work / "team.json"), {"kits": {}, "method": "mapping", "colours": colours})


def test_keep_and_open_again_a_version_with_its_colours(tmp_path):
    from flkm import kit_versions

    work = tmp_path / "work"
    colours_work(work, {"home": {"socks": "#000000"}})
    versions = kit_versions.TeamVersions(tmp_path / "home", 186)
    team.keep_versions(versions, team.MadeTeam(work, {"p1": work / "home.png"}, None, method="mapping"), {})
    v = versions.get("p1", "mapping 1")
    assert v.colours == {"socks": "#000000"} and v.as_made.read_bytes() == (work / "home_made.png").read_bytes()
    # the kits are made again with other photos, then the version is opened again
    (work / "home_made.png").unlink()
    (work / "ref" / "home_1.png").unlink()
    Image.new("RGB", (8, 8), (0, 0, 200)).save(work / "ref" / "home_2.png")
    Image.new("RGB", (8, 8), (0, 200, 0)).save(work / "ref" / "away_1.png")
    Image.new("RGB", (8, 8), (7, 8, 9)).save(work / "home.png")
    write_team_json(
        str(work / "team.json"), {"kits": {}, "method": "drawn", "colours": {"away": {"shorts": "#ffffff"}}}
    )
    team.open_version(work, "p1", v)
    assert sorted(p.name for p in (work / "ref").iterdir()) == ["away_1.png", "home_1.png"]
    assert (work / "home.png").read_bytes() == v.texture.read_bytes()
    assert (work / "home_made.png").read_bytes() == v.as_made.read_bytes()
    t = json.loads((work / "team.json").read_text(encoding="utf-8"))
    assert t["method"] == "mapping"
    assert t["colours"] == {"away": {"shorts": "#ffffff"}, "home": {"socks": "#000000"}}


def test_open_again_a_version_as_made_into_an_empty_work_folder(tmp_path):
    from flkm import kit_versions

    work = tmp_path / "work"
    colours_work(work, {})
    versions = kit_versions.TeamVersions(tmp_path / "home", 186)
    team.keep_versions(versions, team.MadeTeam(work, {"p1": work / "home.png"}, None, method="drawn"), {})
    v = versions.get("p1", "drawn 1")
    assert v.as_made is None and v.colours == {}  # its colours were not changed: no kit as made kept
    other = tmp_path / "other"
    other.mkdir()
    Image.new("RGB", (8, 8), (4, 5, 6)).save(other / "home_made.png")  # from colours changed before
    team.open_version(other, "p1", v)
    assert not (other / "home_made.png").exists() and (other / "ref" / "home_1.png").is_file()
    t = json.loads((other / "team.json").read_text(encoding="utf-8"))
    assert (t["method"], t["colours"]) == ("drawn", {})


def test_align_the_tones_of_the_front_and_back_photos(fake_game, mapped, tmp_path):
    work, _ = mapped
    makers = tmp_path / "makers"
    made = team.make_team(fake_game, 186, work, makers)
    shirt = team.mapping.load(fake_game, models.KitModels())
    tex = np.asarray(Image.open(made.textures["p1"]).convert("RGB")).astype(int)
    front, back, rest = team._sides(shirt, tex.shape[0])
    assert front.any() and back.any() and not (back & rest).any() and (front & ~rest).sum() == 0
    red_back = back & (np.abs(tex - RED).max(-1) < 10)
    red_front = front & (np.abs(tex - RED).max(-1) < 10)
    tex[red_back] -= (20, 0, 0)  # the back photo darker
    Image.fromarray(tex.astype(np.uint8)).save(made.textures["p1"])
    pairs = team.kit_tones(fake_game, work, "p1")
    assert len(pairs) == 1  # red, darker on the back; the white band is one tone
    f, b = pairs[0]
    assert np.abs(team._rgb(f) - RED).max() <= 2 and np.abs(team._rgb(b) - (np.array(RED) - (20, 0, 0))).max() <= 2

    png = team.recolour_kit(fake_game, work, makers, "p1", tones=[(f, b, "front")])
    out = np.asarray(Image.open(png).convert("RGB")).astype(int)
    assert np.abs(out[red_back] - RED).max() <= 2 and np.abs(out[red_front] - RED).max() <= 2
    assert team.chosen_colours(work) == {"p1": {"tones": [[f, b, "front"]]}}

    png = team.recolour_kit(fake_game, work, makers, "p1", socks="#000000", tones=[(f, b, "back")])
    out = np.asarray(Image.open(png).convert("RGB")).astype(int)
    darker = np.array(RED) - (20, 0, 0)
    assert np.abs(out[red_back] - darker).max() <= 2 and np.abs(out[red_front] - darker).max() <= 2
    assert team.chosen_colours(work) == {"p1": {"socks": "#000000", "tones": [[f, b, "back"]]}}


def test_make_team_by_mapping_only_the_kits_chosen_keeps_the_others(fake_game, mapped, tmp_path):
    work, _ = mapped
    team.make_team(fake_game, 186, work, tmp_path / "makers")
    home = (work / "home.png").read_bytes()
    said = []
    made = team.make_team(fake_game, 186, work, tmp_path / "makers", progress=lambda *s: said.append(s), only={"away"})
    assert made.textures == {} and said[-1] == (3, 3, "done")  # no away photo: nothing to make
    assert (work / "home.png").read_bytes() == home  # the home kit made before stays


def test_make_team_drawn_only_the_kits_chosen(fake_game, tmp_path, monkeypatch):
    fake_steps(monkeypatch, {"home": {"body": "#000000"}, "away": {"body": "#ffffff"}})
    asked = []
    monkeypatch.setattr(team, "build_team", lambda folder, makers, on_kit=None, only=None: asked.append(only) or {})
    for kit in ("home", "away"):
        (tmp_path / f"{kit}.png").write_bytes(b"old")
    team.make_team(fake_game, 186, tmp_path, tmp_path / "makers", method="drawn", only={"away"})
    assert asked == [{"away"}] and (tmp_path / "home.png").exists() and not (tmp_path / "away.png").exists()


def test_make_team_only_cuts_again_the_logos_of_the_kits_it_makes(fake_game, tmp_path):
    src, work, makers = photos(tmp_path), tmp_path / "work", tmp_path / "makers"
    team.copy_photos({"home": {"shirt": [src / "home front.png"]}, "away": {"shirt": [src / "away.png"]}}, work)
    team.make_team(fake_game, 186, work, makers, method="drawn")
    cut = work / "logos"
    home, away = cut / "_candidates_home_1.json", cut / "_candidates_away_1.json"
    (cut / "gk_1_c01.png").write_bytes(b"of a photo no longer there")
    (cut / "_candidates_gk_1.json").write_text("[]", encoding="utf-8")
    home.write_text("[]", encoding="utf-8")  # changed: cut again
    away.write_text(away.read_text(encoding="utf-8").replace("]", " ]"), encoding="utf-8")  # kept as it is
    kept = away.read_text(encoding="utf-8")
    made = team.make_team(fake_game, 186, work, makers, method="drawn", only={"home"})
    assert set(made.textures) == {"p1"} and away.read_text(encoding="utf-8") == kept
    assert home.read_text(encoding="utf-8") != "[]" and not list(cut.glob("*gk_1*"))
    assert json.loads((work / "team.json").read_text(encoding="utf-8"))["kits"]["away"]  # still drafted


def test_make_team_only_cuts_again_the_logos_of_a_photo_newer_than_its_cut(fake_game, tmp_path):
    src, work, makers = photos(tmp_path), tmp_path / "work", tmp_path / "makers"
    team.copy_photos({"home": {"shirt": [src / "home front.png"]}, "away": {"shirt": [src / "away.png"]}}, work)
    team.make_team(fake_game, 186, work, makers, method="drawn")
    away = work / "logos" / "_candidates_away_1.json"
    away.write_text("[ ]", encoding="utf-8")  # an old cut
    photo = work / "ref" / "away_1.png"
    os.utime(photo, (away.stat().st_mtime + 10, away.stat().st_mtime + 10))  # a new away photo
    team.make_team(fake_game, 186, work, makers, method="drawn", only={"home"})
    assert away.read_text(encoding="utf-8") != "[ ]"


def test_make_team_only_without_logos_or_photos_cut_before(fake_game, tmp_path):
    src, work, makers = photos(tmp_path), tmp_path / "work", tmp_path / "makers"
    team.copy_photos({"home": {"shirt": [src / "home front.png"]}, "away": {"shirt": [src / "away.png"]}}, work)
    made = team.make_team(fake_game, 186, work, makers, method="drawn", only={"away"})  # no logos folder yet
    assert set(made.textures) == {"p2"} and (work / "logos" / "_candidates_home_1.json").is_file()
    team._clear_logos(tmp_path / "empty", {"home"})  # no ref, no logos: nothing to do


def test_make_team_by_mapping_makes_the_kits_at_once_and_reads_their_models_once(fake_game, mapped, tmp_path):
    work, asked = mapped
    for kit in ("gk", "third"):
        (work / "ref" / f"{kit}_1.png").write_bytes((work / "ref" / "home_1.png").read_bytes())
    own, said = models.KitModels(collar=40), []
    made = team.make_team(
        fake_game, 186, work, tmp_path / "makers", kit_models={"p3": own}, progress=lambda *s: said.append(s[2])
    )
    assert set(made.textures) == {"p1", "p3", "g1"} and asked == [models.KitModels(), own]  # home and gk: read once
    assert said[3:-1] == [f"{kit}: {step}" for kit in ("home", "third", "gk") for step in team_steps()]
    assert [n.split(":")[0] for n in made.notes[2:]] == ["home", "third", "third", "gk"]  # in kit order


def team_steps():
    return ("cut-out and mapping of the shirt", "shorts and socks")


def test_make_team_by_mapping_tells_a_kit_that_fails(fake_game, mapped, tmp_path, monkeypatch):
    work, _ = mapped

    def broken(*a):
        raise PhotoKitError("no shirt")

    monkeypatch.setattr(team.mapping, "shirt", broken)
    with pytest.raises(PhotoKitError, match="no shirt"):
        team.make_team(fake_game, 186, work, tmp_path / "makers")


def test_make_team_only_keeps_the_colours_chosen_for_the_other_kits(fake_game, tmp_path):
    src, work, makers = photos(tmp_path), tmp_path / "work", tmp_path / "makers"
    team.copy_photos({"home": {"shirt": [src / "home front.png"]}, "away": {"shirt": [src / "away.png"]}}, work)
    team.make_team(fake_game, 186, work, makers, method="drawn")
    t = json.loads((work / "team.json").read_text(encoding="utf-8"))
    t["colours"] = {"home": {"socks": "#ffffff"}, "away": {"shorts": "#000000"}}
    write_team_json(str(work / "team.json"), t)
    team.make_team(fake_game, 186, work, makers, method="drawn", only={"away"})
    assert team.chosen_colours(work) == {"p1": {"socks": "#ffffff"}}  # away: made again, as made
    team.make_team(fake_game, 186, work, makers, method="drawn")
    assert team.chosen_colours(work) == {}


@pytest.mark.parametrize("method", ["fm27-3d", "fm24-3d"])
def test_make_team_from_fm_3d_kits(game, tmp_path, method):
    """an FM 3D kit is already a kit texture: converted by its version's map (fm3d.py), without the crest, the draft
    or the maker's logo; a kit without its 3D image is missing"""
    work = tmp_path / "work"
    (work / "ref").mkdir(parents=True)
    Image.new("RGB", (1024, 1024), RED).save(work / "ref" / "home_1.png")
    Image.new("RGB", (1024, 1024), BLUE).save(work / "ref" / "away_1.png")
    said = []
    made = team.make_team(
        GameFiles(game), 186, work, tmp_path / "makers", method=method, progress=lambda *s: said.append(s)
    )
    assert made.method == method and set(made.textures) == {"p1", "p2"} and made.maker is None
    assert made.missing == ["third", "gk"]
    for slot, colour in (("p1", RED), ("p2", BLUE)):
        with Image.open(made.textures[slot]) as t:
            assert t.size == (2048, 2048)
            assert np.abs(np.asarray(t.convert("RGB")).astype(int) - colour).max() <= 1
    assert made.textures["p1"] == work / "home.png"
    assert set(made.models) == {"p1", "p2"}
    assert said == [(0, 2, "home: 3D kit converted"), (1, 2, "away: 3D kit converted"), (2, 2, "done")]
    assert not (work / "crest.png").exists() and not (work / "team.json").exists()


def test_make_team_from_fm_3d_kits_only_the_kits_asked(game, tmp_path):
    work = tmp_path / "work"
    (work / "ref").mkdir(parents=True)
    for kit in ("home", "away"):
        Image.new("RGB", (1024, 1024), RED).save(work / "ref" / f"{kit}_1.png")
    made = team.make_team(GameFiles(game), 186, work, tmp_path / "makers", method="fm27-3d", only={"away"})
    assert set(made.textures) == {"p2"}


def test_make_team_refuses_an_image_that_is_not_an_fm_3d_kit(game, tmp_path):
    work = tmp_path / "work"
    (work / "ref").mkdir(parents=True)
    Image.new("RGB", (600, 800), RED).save(work / "ref" / "home_1.png")
    with pytest.raises(PhotoKitError, match="home: not a Football Manager 3D kit: 600x800"):
        team.make_team(GameFiles(game), 186, work, tmp_path / "makers", method="fm24-3d")
    assert not (work / "home.png").exists()


def test_the_3d_methods_are_for_the_command_line_only():
    assert team.METHODS == ("mapping", "fm", "drawn", "fm27-3d", "fm24-3d")
    assert team.METHODS_3D == ("fm27-3d", "fm24-3d")
