"""Deploy installs the staged kits into the game; Undo puts back what the last deploy changed.

- A team with a kitserver folder: its folder is copied to content/kits/FLKitsManager/<id> <name> (once; later deploys
  change the copy) with the new texture, and the app's block at the end of map.txt points the team there.
- A team whose kits come from the game files: the texture goes to livecpk/FLKitsManager/... and that root is put first
  in sider.ini.
- Nothing is written while the game runs, unless the user wants it anyway; a deploy that fails halfway puts back what
  it had written; map.txt and sider.ini get a .bak-<date> copy before their first change;
  every file the deploy writes is recorded (with a copy of what was there) so that Undo can put it back.
- A Mod Studio Build that rewrites map.txt drops the app's block: the status says so and relink writes it again.
"""

import datetime
import json
import shutil
from pathlib import Path

import pytest

from conftest import build_ftex, dxt5_block
from flkm import deploy
from flkm.game import kitmap, sider_ini
from flkm.staging import Staging

TEX = "Asset/model/character/uniform/texture/#windx11/"
TODAY = datetime.date(2026, 11, 22)
INI = '[sider]\r\ncpk.root = ".\\livecpk\\_World"\r\nlua.module = "kits.lua"\r\n'
MAP = '# teams map\n73947, "_World\\1. division\\Aalborg"   # FL26 Mod Studio: 1. division/1\n'


def ftex(colour):
    return build_ftex(4, 4, 4, [dxt5_block(colour)])


OLD, NEW, NEWER = ftex(0xF800), ftex(0x001F), ftex(0x07E0)


def make_game(game):
    sider = game / "SiderAddons"
    (sider / "sider.ini").write_bytes(INI.encode())
    kits = sider / "content" / "kits"
    aalborg = kits / "_World" / "1. division" / "Aalborg"
    for slot in ("p1", "p2", "g1"):
        (aalborg / slot).mkdir(parents=True)
        (aalborg / slot / "config.txt").write_text(f"KitFile=u73947{slot}\nShirtColor1=#ff0000\n", encoding="utf-8")
        (aalborg / slot / f"u73947{slot}.ftex").write_bytes(OLD)
    (aalborg / "order.ini").write_text("p1\np2\n", encoding="utf-8")
    (aalborg / "gk_order.ini").write_text("g1\n", encoding="utf-8")
    (kits / "map.txt").write_bytes(b"\xef\xbb\xbf" + MAP.encode())
    textures = sider / "livecpk" / "_World" / TEX
    textures.mkdir(parents=True)
    (textures / "u0186p1.ftex").write_bytes(OLD)
    (textures / "u0186g1.ftex").write_bytes(OLD)
    return game


def stage(home, tmp_path, *changes):
    s = Staging(home / "staging")
    for team_id, name, slot, data in changes:
        src = tmp_path / f"in_{team_id}{slot}.ftex"
        src.write_bytes(data)
        s.add(team_id, name, slot, src)
    return s


def run(game, home, staging, running=False, **kw):
    return deploy.deploy(game, staging, home, game_running=lambda: running, today=TODAY, **kw)


def sider(game):
    return game / "SiderAddons"


def app_texture(game, name):
    return sider(game) / "livecpk" / "FLKitsManager" / TEX / name


def app_kit(game, *parts):
    return sider(game) / "content" / "kits" / "FLKitsManager" / "73947 Aalborg Boldspilklub" / "/".join(parts)


def test_kit_from_the_game_files_goes_to_the_app_root_first_in_sider_ini(game, home, tmp_path):
    make_game(game)
    s = stage(home, tmp_path, (186, "Bologna FC", "p1", NEW))
    result = run(game, home, s)
    assert app_texture(game, "u0186p1.ftex").read_bytes() == NEW
    ini = (sider(game) / "sider.ini").read_bytes().decode("utf-8")
    assert sider_ini.parse(ini).cpk_roots == [".\\livecpk\\FLKitsManager", ".\\livecpk\\_World"]
    assert "\r\n" in ini  # line ends kept
    assert (sider(game) / "sider.ini.bak-20261122").read_bytes() == INI.encode()
    assert s.changes == [] and Staging(home / "staging").changes == []
    assert result.changes == 1 and (home / "deploys" / result.id / "manifest.json").is_file()


def test_kit_from_a_kitserver_folder_is_copied_and_the_app_block_points_there(game, home, tmp_path):
    make_game(game)
    s = stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW))
    run(game, home, s)
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEW
    assert app_kit(game, "p1", "u73947p1.ftex").read_bytes() == OLD  # the rest of the folder is copied
    assert app_kit(game, "order.ini").read_text(encoding="utf-8") == "p1\np2\n"
    original = sider(game) / "content" / "kits" / "_World" / "1. division" / "Aalborg" / "p2" / "u73947p2.ftex"
    assert original.read_bytes() == OLD  # Mod Studio's folder is not touched
    raw = (sider(game) / "content" / "kits" / "map.txt").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf" + MAP.encode())  # BOM and Mod Studio's lines kept
    text = raw.decode("utf-8-sig")
    assert kitmap.app_block(text) == [(73947, "73947 Aalborg Boldspilklub")]
    assert kitmap.parse(text).entries[73947].folder == "FLKitsManager\\73947 Aalborg Boldspilklub"
    assert (sider(game) / "content" / "kits" / "map.txt.bak-20261122").read_bytes().startswith(b"\xef\xbb\xbf# teams")
    assert not (sider(game) / "livecpk" / "FLKitsManager").exists()
    assert sider_ini.parse((sider(game) / "sider.ini").read_text(encoding="utf-8")).cpk_roots == [".\\livecpk\\_World"]


def test_a_later_deploy_changes_the_app_copy(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    stray = sider(game) / "content" / "kits" / "FLKitsManager"
    (stray / "notes.txt").write_text("not a team folder", encoding="utf-8")  # ignored, like folders without an id
    (stray / "old stuff").mkdir()
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p1", NEWER)))
    assert app_kit(game, "p1", "u73947p1.ftex").read_bytes() == NEWER
    assert kitmap.app_block((sider(game) / "content" / "kits" / "map.txt").read_text(encoding="utf-8-sig")) == [
        (73947, "73947 Aalborg Boldspilklub")
    ]
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEW  # the first change is kept


def test_nothing_is_written_while_the_game_runs_without_the_users_word(game, home, tmp_path):
    make_game(game)
    s = stage(home, tmp_path, (186, "Bologna FC", "p1", NEW))
    with pytest.raises(deploy.GameRunning):
        run(game, home, s, running=True)
    assert not (sider(game) / "livecpk" / "FLKitsManager").exists() and len(s.changes) == 1
    run(game, home, s, running=True, anyway=True)
    assert app_texture(game, "u0186p1.ftex").read_bytes() == NEW
    deploy.undo(game, home, game_running=lambda: True, anyway=True)
    assert not app_texture(game, "u0186p1.ftex").exists()


def in_use(monkeypatch, name, method="write_bytes"):
    """the game keeps the files of that name open: they cannot be written (or deleted, with method="unlink")"""
    real = getattr(Path, method)

    def refuse(self, *a, **kw):
        if self.name == name:
            raise PermissionError(13, "Permission denied")
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, method, refuse)


def files(game):
    """every file of the game, without the day's copies"""
    return {p: p.read_bytes() for p in game.rglob("*") if p.is_file() and ".bak-" not in p.name}


@pytest.mark.parametrize("locked", ["u73947p2.ftex", "map.txt", "sider.ini"])
def test_a_deploy_that_fails_halfway_puts_everything_back(game, home, tmp_path, monkeypatch, locked):
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p1", NEW)))
    (sider(game) / "content" / "kits" / "map.txt").write_bytes(MAP.encode())  # the deploy has to write it again
    before = files(game)
    s = stage(home, tmp_path, (186, "Bologna FC", "p1", NEW), (73947, "Aalborg Boldspilklub", "p2", NEWER))
    s.add(73947, "Aalborg Boldspilklub", "p1", tmp_path / "in_73947p2.ftex")
    with monkeypatch.context() as m:
        in_use(m, locked)
        with pytest.raises(PermissionError):
            run(game, home, s, running=True, anyway=True)
    assert files(game) == before and len(s.changes) == 3  # still waiting for Deploy
    assert not (sider(game) / "livecpk" / "FLKitsManager").exists()
    assert len(deploy.history(home)) == 1
    run(game, home, s)  # the game closed
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEWER


def test_what_a_failed_deploy_cannot_put_back_is_left_to_undo(game, home, tmp_path, monkeypatch):
    make_game(game)
    before = files(game)
    s = stage(home, tmp_path, (186, "Bologna FC", "p1", NEW))
    with monkeypatch.context() as m:
        in_use(m, "sider.ini")
        in_use(m, "u0186p1.ftex", "unlink")
        with pytest.raises(deploy.DeployError, match="Undo last deploy"):
            run(game, home, s)
    assert app_texture(game, "u0186p1.ftex").is_file() and len(s.changes) == 1
    deploy.undo(game, home, game_running=lambda: False)
    assert files(game) == before


def test_undo_with_a_file_in_use_changes_nothing(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    before = files(game)
    ini = sider(game) / "sider.ini"
    ini.chmod(0o444)
    with pytest.raises(PermissionError):
        deploy.undo(game, home, game_running=lambda: True, anyway=True)
    ini.chmod(0o644)
    assert files(game) == before and not deploy.history(home)[0].undone
    deploy.undo(game, home, game_running=lambda: False)
    assert ini.read_bytes() == INI.encode()


def test_unknown_game_state_needs_the_users_word(game, home, tmp_path):
    make_game(game)
    s = stage(home, tmp_path, (186, "Bologna FC", "p1", NEW))
    with pytest.raises(deploy.GameStateUnknown):
        run(game, home, s, running=None)
    run(game, home, s, running=None, anyway=True)
    assert app_texture(game, "u0186p1.ftex").read_bytes() == NEW


def test_slot_the_kitserver_folder_does_not_have_is_refused(game, home, tmp_path):
    make_game(game)
    s = stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p3", NEW))
    with pytest.raises(deploy.DeployError, match="Aalborg Boldspilklub: the new Third texture needs a kit"):
        run(game, home, s)
    assert not (sider(game) / "content" / "kits" / "FLKitsManager").exists()


def test_team_without_kits_gets_the_texture_in_the_app_root(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (5, "New Club", "p1", NEW)))
    assert app_texture(game, "u0005p1.ftex").read_bytes() == NEW


def test_folder_names_are_safe(game, home, tmp_path):
    make_game(game)
    s = stage(home, tmp_path, (73947, 'Aal/borg: "B"?', "p1", NEW))
    run(game, home, s)
    assert (sider(game) / "content" / "kits" / "FLKitsManager" / "73947 Aal_borg_ _B__").is_dir()


def test_nothing_staged_nothing_to_deploy(game, home):
    make_game(game)
    with pytest.raises(deploy.DeployError, match="Nothing to deploy"):
        run(game, home, Staging(home / "staging"))


def test_undo_puts_back_everything_the_last_deploy_changed(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW), (73947, "Aalborg Boldspilklub", "p2", NEW)))
    deploy.undo(game, home, game_running=lambda: False)
    assert (sider(game) / "sider.ini").read_bytes() == INI.encode()
    assert (sider(game) / "content" / "kits" / "map.txt").read_bytes() == b"\xef\xbb\xbf" + MAP.encode()
    assert not (sider(game) / "livecpk" / "FLKitsManager").exists()
    assert not (sider(game) / "content" / "kits" / "FLKitsManager").exists()
    assert [h.undone for h in deploy.history(home)] == [True]  # kept in the history, to re-apply


def test_undo_goes_back_one_deploy_at_a_time(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEWER)))
    deploy.undo(game, home, game_running=lambda: False)
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEW
    assert [h.undone for h in deploy.history(home)] == [True, False]


def test_undo_with_nothing_deployed(game, home):
    make_game(game)
    with pytest.raises(deploy.NothingToUndo):
        deploy.undo(game, home, game_running=lambda: False)


def test_undo_waits_for_the_game_to_be_closed(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    with pytest.raises(deploy.GameRunning):
        deploy.undo(game, home, game_running=lambda: True)
    assert app_texture(game, "u0186p1.ftex").is_file()


def test_status_finds_the_block_lost_after_a_mod_studio_build_and_relink_writes_it_again(game, home, tmp_path):
    make_game(game)
    assert deploy.status(game).ok
    run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW), (73947, "Aalborg Boldspilklub", "p2", NEW)))
    assert deploy.status(game).ok
    (sider(game) / "content" / "kits" / "map.txt").write_bytes(MAP.encode())  # Mod Studio rewrote it
    (sider(game) / "sider.ini").write_bytes(INI.encode())
    st = deploy.status(game)
    assert (st.block_lost, st.root_lost, st.ok) == (True, True, False)
    deploy.relink(game, home, game_running=lambda: False, today=TODAY)
    assert deploy.status(game).ok
    deploy.undo(game, home, game_running=lambda: False)  # the relink can be undone too
    assert deploy.status(game).block_lost


# --- whole kits from packs -------------------------------------------------------------------------------------------


def pack_kit(kit_file, colour=NEW):
    return {
        "config.txt": f"KitFile={kit_file}\nShirtColor1=#00ff00\n".encode(),
        f"{kit_file}.ftex": colour,
        f"{kit_file}_name.ftex": OLD,
    }


def stage_kits(home, *kits):
    s = Staging(home / "staging")
    for team_id, name, slot, kit_file in kits:
        s.add_kit(team_id, name, slot, pack_kit(kit_file), f"{kit_file}.ftex", "pack.zip: Team")
    return s


def files_in(folder):
    return sorted(p.name for p in folder.iterdir())


def test_a_whole_kit_replaces_the_kit_folder_of_a_kitserver_team(game, home):
    make_game(game)
    run(game, home, stage_kits(home, (73947, "Aalborg Boldspilklub", "p2", "aab_away")))
    assert files_in(app_kit(game, "p2")) == ["aab_away.ftex", "aab_away_name.ftex", "config.txt"]
    assert app_kit(game, "p2", "aab_away.ftex").read_bytes() == NEW
    assert b"#00ff00" in app_kit(game, "p2", "config.txt").read_bytes()
    assert files_in(app_kit(game, "p1")) == ["config.txt", "u73947p1.ftex"]  # the other kits are kept
    text = (sider(game) / "content" / "kits" / "map.txt").read_text(encoding="utf-8-sig")
    assert kitmap.app_block(text) == [(73947, "73947 Aalborg Boldspilklub")]


def test_a_kit_the_team_did_not_have_is_added_to_its_list(game, home):
    make_game(game)
    run(game, home, stage_kits(home, (73947, "Aalborg Boldspilklub", "p3", "aab_third")))
    assert app_kit(game, "order.ini").read_text(encoding="utf-8") == "p1\np2\np3\n"
    assert app_kit(game, "gk_order.ini").read_text(encoding="utf-8") == "g1\n"
    run(game, home, stage_kits(home, (73947, "Aalborg Boldspilklub", "g2", "aab_gk2")))
    assert app_kit(game, "gk_order.ini").read_text(encoding="utf-8") == "g1\ng2\n"


def test_a_kitserver_folder_without_kit_lists_gets_none(game, home):
    make_game(game)
    aalborg = sider(game) / "content" / "kits" / "_World" / "1. division" / "Aalborg"
    (aalborg / "order.ini").unlink()
    (aalborg / "gk_order.ini").unlink()  # the kitserver takes the kit folders
    run(game, home, stage_kits(home, (73947, "Aalborg Boldspilklub", "p3", "aab_third")))
    assert files_in(app_kit(game)) == ["g1", "p1", "p2", "p3"]


def test_kits_for_a_team_without_a_kitserver_folder_make_one(game, home):
    make_game(game)
    run(game, home, stage_kits(home, (186, "Bologna FC", "g1", "bfc_gk"), (186, "Bologna FC", "p1", "bfc_home")))
    folder = sider(game) / "content" / "kits" / "FLKitsManager" / "186 Bologna FC"
    assert files_in(folder) == ["g1", "gk_order.ini", "order.ini", "p1"]
    assert (folder / "order.ini").read_text(encoding="utf-8") == "p1\n"
    assert (folder / "gk_order.ini").read_text(encoding="utf-8") == "g1\n"
    assert (folder / "p1" / "bfc_home.ftex").read_bytes() == NEW
    text = (sider(game) / "content" / "kits" / "map.txt").read_text(encoding="utf-8-sig")
    assert kitmap.app_block(text) == [(186, "186 Bologna FC")]
    assert not (sider(game) / "livecpk" / "FLKitsManager").exists()


def test_a_texture_goes_into_the_kit_folder_made_in_the_same_deploy(game, home, tmp_path):
    make_game(game)
    s = stage_kits(home, (186, "Bologna FC", "p1", "bfc_home"))
    src = tmp_path / "gk.ftex"
    src.write_bytes(NEWER)
    s.add(186, "Bologna FC", "g1", src)  # the team's game goalkeeper kit is not in the new folder
    with pytest.raises(deploy.DeployError, match="Bologna FC: the new Goalkeeper texture needs a kit"):
        run(game, home, s)
    assert not (sider(game) / "content" / "kits" / "FLKitsManager").exists()
    s.remove(186, "g1")
    s.add_kit(186, "Bologna FC", "g1", pack_kit("bfc_gk"), "bfc_gk.ftex", "pack.zip: Team")
    s.add(186, "Bologna FC", "p1", src)  # replaces the staged p1 kit with a texture: needs the kit folder's p1
    with pytest.raises(deploy.DeployError, match="Bologna FC: the new Home texture needs a kit"):
        run(game, home, s)


def test_undo_of_whole_kits_puts_everything_back(game, home):
    make_game(game)
    run(
        game,
        home,
        stage_kits(home, (73947, "Aalborg Boldspilklub", "p2", "aab_away"), (186, "Bologna FC", "p1", "bfc_home")),
    )
    run(game, home, stage_kits(home, (73947, "Aalborg Boldspilklub", "p2", "aab_away2")))
    deploy.undo(game, home, game_running=lambda: False)
    assert files_in(app_kit(game, "p2")) == ["aab_away.ftex", "aab_away_name.ftex", "config.txt"]
    deploy.undo(game, home, game_running=lambda: False)
    assert not (sider(game) / "content" / "kits" / "FLKitsManager").exists()
    assert (sider(game) / "content" / "kits" / "map.txt").read_bytes() == b"\xef\xbb\xbf" + MAP.encode()


def test_history_lists_deploys_newest_first(game, home, tmp_path):
    make_game(game)
    assert deploy.history(home) == []
    first = run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    second = run(game, home, stage(home, tmp_path, (186, "Bologna FC", "g1", NEW), (5, "New Club", "p1", NEW)))
    assert [(h.id, h.changes) for h in deploy.history(home)] == [(second.id, 2), (first.id, 1)]


# --- logos -----------------------------------------------------------------------------------------------------------

CREST = {f"common/render/symbol/flag/e_000186_r{s}.png": bytes([n]) * 10 for n, s in enumerate(("", "_l", "_ll"))}


def test_a_crest_goes_to_the_app_root_and_undo_removes_it(game, home):
    make_game(game)
    s = Staging(home / "staging")
    s.add_logo(186, "Bologna FC", "crest", CREST, "C:\\logos\\bologna.png")
    s.add(73947, "Aalborg Boldspilklub", "p2", _texture(home))  # a kit in the same deploy
    result = run(game, home, s)
    root = sider(game) / "livecpk" / "FLKitsManager"
    assert {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*.png")} == CREST
    assert sider_ini.parse((sider(game) / "sider.ini").read_text()).cpk_roots[0] == ".\\livecpk\\FLKitsManager"
    assert result.changes == 2 and app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEW
    deploy.undo(game, home, game_running=lambda: False)
    assert not root.exists()


def test_a_logo_is_installed_without_a_kit_slot_check(game, home):
    make_game(game)
    s = Staging(home / "staging")
    s.add_logo(73947, "Aalborg Boldspilklub", "crest", CREST, "x.png")  # a kitserver team: no kit needed
    run(game, home, s)
    assert (sider(game) / "livecpk" / "FLKitsManager" / "common/render/symbol/flag/e_000186_r.png").is_file()


def _texture(home):
    p = home / "in.ftex"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(NEW)
    return p


# --- history: go back, re-apply, clear ----------------------------------------------------------------------------


def undo(game, home, **kw):
    return deploy.undo(game, home, game_running=lambda: False, **kw)


def installed(game):
    return {p: p.read_bytes() for p in sider(game).rglob("*") if p.is_file() and ".bak-" not in p.name}


def test_history_says_what_each_deploy_changed(game, home, tmp_path):
    make_game(game)
    s = stage(home, tmp_path, (186, "Bologna FC", "p1", NEW))
    s.add_logo(186, "Bologna FC", "crest", CREST, "x.png")
    run(game, home, s)
    deploy.relink(game, home, game_running=lambda: False, today=TODAY)
    links, kits = deploy.history(home)
    assert kits.items == ("Bologna FC: Home", "Bologna FC: crest") and kits.size > 0
    assert (kits.undone, kits.reapply) == (False, False)  # re-apply: only once undone
    assert links.items == () and links.when == datetime.datetime.strptime(links.id[:15], "%Y%m%d-%H%M%S")


def test_go_back_to_before_a_deploy_undoes_the_newer_ones_first(game, home, tmp_path):
    make_game(game)
    first = run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEWER)))
    run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    done = undo(game, home, to=first.id)
    assert len(done) == 3 and done[-1].id == first.id
    assert all(h.undone for h in deploy.history(home))
    assert (sider(game) / "sider.ini").read_bytes() == INI.encode()
    assert not (sider(game) / "content" / "kits" / "FLKitsManager").exists()
    with pytest.raises(deploy.NothingToUndo):
        undo(game, home)


def test_go_back_skips_the_deploys_already_undone(game, home, tmp_path):
    make_game(game)
    first = run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    undo(game, home)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEWER)))
    assert len(undo(game, home, to=first.id)) == 2
    assert not app_texture(game, "u0186p1.ftex").exists()
    assert (sider(game) / "content" / "kits" / "map.txt").read_bytes() == b"\xef\xbb\xbf" + MAP.encode()


def test_go_back_to_a_deploy_already_undone(game, home, tmp_path):
    make_game(game)
    first = run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    undo(game, home)
    with pytest.raises(deploy.NothingToUndo, match="already undone"):
        undo(game, home, to=first.id)


def test_undo_stops_when_another_tool_changed_a_file_after_the_deploy(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    map_txt = sider(game) / "content" / "kits" / "map.txt"
    map_txt.write_bytes(map_txt.read_bytes() + b"74000, x\n")  # a Mod Studio Build
    app_kit(game, "p2", "u73947p2.ftex").unlink()  # removed by hand
    with pytest.raises(deploy.FilesChanged) as e:
        undo(game, home)
    assert e.value.files == [
        "content/kits/FLKitsManager/73947 Aalborg Boldspilklub/p2/u73947p2.ftex",
        "content/kits/map.txt",
    ]
    assert (sider(game) / "content" / "kits" / "FLKitsManager").exists()  # nothing put back yet
    undo(game, home, force=True)
    assert map_txt.read_bytes() == b"\xef\xbb\xbf" + MAP.encode()


def test_a_file_written_by_two_deploys_is_checked_against_the_newer(game, home, tmp_path):
    make_game(game)
    first = run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEWER)))
    assert len(undo(game, home, to=first.id)) == 2


def test_a_file_a_deploy_removed_and_someone_put_back_is_a_change(game, home):
    make_game(game)
    run(game, home, stage_kits(home, (73947, "Aalborg Boldspilklub", "p2", "aab_away")))
    run(game, home, stage_kits(home, (73947, "Aalborg Boldspilklub", "p2", "aab_away2")))
    app_kit(game, "p2", "aab_away.ftex").write_bytes(NEW)  # the second deploy removed it
    with pytest.raises(deploy.FilesChanged) as e:
        undo(game, home)
    assert e.value.files == ["content/kits/FLKitsManager/73947 Aalborg Boldspilklub/p2/aab_away.ftex"]


def test_reapply_puts_the_changes_back_waiting_for_deploy(game, home, tmp_path):
    make_game(game)
    s = stage_kits(home, (73947, "Aalborg Boldspilklub", "p2", "aab_away"))
    s.add(186, "Bologna FC", "p1", _texture(home))
    s.add_logo(186, "Bologna FC", "crest", CREST, "x.png")
    done = run(game, home, s)
    after = installed(game)
    undo(game, home)
    assert deploy.history(home)[0].reapply
    s = Staging(home / "staging")
    s.add(186, "Bologna FC", "p1", _texture(home))  # staged since: the re-apply replaces it
    back = deploy.reapply(home, done.id, s)
    assert [(c.team_id, c.slot, c.kind) for c in back] == [
        (73947, "p2", "kit"),
        (186, "p1", "texture"),
        (186, "crest", "logo"),
    ]
    assert len(Staging(home / "staging").changes) == 3
    run(game, home, Staging(home / "staging"))
    assert installed(game) == after


def test_reapply_needs_an_undone_deploy_that_staged_changes(game, home, tmp_path):
    make_game(game)
    done = run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    with pytest.raises(deploy.DeployError, match="still installed"):
        deploy.reapply(home, done.id, Staging(home / "staging"))
    undo(game, home)
    links = deploy.relink(game, home, game_running=lambda: False, today=TODAY)
    undo(game, home)
    with pytest.raises(deploy.DeployError, match="nothing to re-apply"):
        deploy.reapply(home, links.id, Staging(home / "staging"))


def test_a_deploy_recorded_by_an_older_version(game, home, tmp_path):
    make_game(game)
    done = run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    folder = home / "deploys" / done.id
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    m = {k: m[k] for k in ("id", "changes", "files")}  # no state, no check, no files to re-apply
    for f in m["files"]:
        f.pop("after")
    (folder / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    shutil.rmtree(folder / "staged")
    (sider(game) / "sider.ini").write_bytes(INI.encode() + b"; edited\r\n")
    (h,) = deploy.history(home)
    assert (h.undone, h.reapply, h.items) == (False, False, ("Bologna FC: Home",))
    undo(game, home)  # no check of the files
    assert not deploy.history(home)[0].reapply


def test_clear_history_deletes_the_deploys_chosen_and_the_older_installed_ones(game, home, tmp_path):
    make_game(game)
    first = run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    second = run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEWER)))
    third = run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    undo(game, home)
    fourth = run(game, home, stage(home, tmp_path, (186, "Bologna FC", "g1", NEW)))
    hist = deploy.history(home)
    assert deploy.to_clear(hist, {second.id}) == {first.id, second.id}  # the first cannot be undone without it
    assert deploy.to_clear(hist, {third.id}) == {third.id}  # undone: on its own
    assert deploy.to_clear(hist, {fourth.id}) == {first.id, second.id, fourth.id}
    deploy.clear_history(home, {second.id, third.id})
    assert [h.id for h in deploy.history(home)] == [fourth.id]
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEWER  # the game files are not touched
    undo(game, home)
    with pytest.raises(deploy.NothingToUndo):
        undo(game, home)


FAN = "fan\\DEN\\Aalborg BK"
ORIGINAL = "_World\\1. division\\Aalborg"


def fan_folder(game):
    """a second kitserver folder for Aalborg: home kit only, no goalkeeper"""
    fan = sider(game) / "content" / "kits" / "fan" / "DEN" / "Aalborg BK"
    (fan / "p1").mkdir(parents=True)
    (fan / "p1" / "config.txt").write_text("KitFile=aab_home\n", encoding="utf-8")
    (fan / "p1" / "aab_home.ftex").write_bytes(NEWER)
    (fan / "order.ini").write_text("p1\n", encoding="utf-8")
    return fan


def stage_source(home, team_id, name, folder):
    s = Staging(home / "staging")
    s.add_source(team_id, name, folder)
    return s


def app_files(game):
    folder = app_kit(game)
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*")) if folder.is_dir() else None


def test_a_new_source_puts_its_folder_in_the_app_and_undo_takes_it_away(game, home, tmp_path):
    make_game(game)
    fan_folder(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))  # the app's copy
    result = run(game, home, stage_source(home, 73947, "Aalborg Boldspilklub", FAN))
    assert app_files(game) == ["order.ini", "p1", "p1/aab_home.ftex", "p1/config.txt", "source.txt"]
    assert app_kit(game, "source.txt").read_text(encoding="utf-8") == FAN
    assert deploy.history(home)[0].items == (f"Aalborg Boldspilklub: kits from {FAN}",)
    assert deploy.installed(home, 73947) == {"p2": str(tmp_path / "in_73947p2.ftex")}  # a source is not a kit
    text = (sider(game) / "content" / "kits" / "map.txt").read_text(encoding="utf-8-sig")
    assert kitmap.app_block(text) == [(73947, "73947 Aalborg Boldspilklub")]
    deploy.undo(game, home, game_running=lambda: False, to=result.id)
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEW and not app_kit(game, "source.txt").exists()
    assert deploy.installed_all(home) == {73947: {"p2": str(tmp_path / "in_73947p2.ftex")}}


def test_the_source_map_txt_names_takes_the_apps_folder_away(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    run(game, home, stage_source(home, 73947, "Aalborg Boldspilklub", ORIGINAL))
    assert app_files(game) is None
    text = (sider(game) / "content" / "kits" / "map.txt").read_text(encoding="utf-8-sig")
    assert kitmap.app_block(text) is None and kitmap.parse(text).entries[73947].folder == ORIGINAL


def test_the_games_own_kits_leave_a_mark_and_textures_go_to_the_app_root(game, home, tmp_path):
    make_game(game)
    run(game, home, stage_source(home, 73947, "Aalborg Boldspilklub", "Game"))
    assert app_files(game) == ["source.txt"] and app_kit(game, "source.txt").read_text(encoding="utf-8") == "Game"
    text = (sider(game) / "content" / "kits" / "map.txt").read_text(encoding="utf-8-sig")
    assert kitmap.app_block(text) == [(73947, "73947 Aalborg Boldspilklub")]  # a folder without kits: the game's
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p1", NEW)))
    assert app_texture(game, "u73947p1.ftex").read_bytes() == NEW and app_files(game) == ["source.txt"]
    run(game, home, stage_kits(home, (73947, "Aalborg Boldspilklub", "p2", "aab_away")))
    assert app_files(game) == ["order.ini", "p2", "p2/aab_away.ftex", "p2/aab_away_name.ftex", "p2/config.txt"]


def test_the_games_own_kits_for_a_team_map_txt_does_not_name(game, home):
    make_game(game)
    run(game, home, stage_kits(home, (186, "Bologna FC", "p1", "bfc_home")))
    folder = sider(game) / "content" / "kits" / "FLKitsManager" / "186 Bologna FC"
    run(game, home, stage_source(home, 186, "Bologna FC", "Game"))
    assert not folder.exists()
    run(game, home, stage_source(home, 186, "Bologna FC", "Game"))  # nothing there: nothing to take away
    assert not folder.exists()


def test_a_source_folder_gone_and_a_texture_it_has_no_kit_for_are_refused(game, home, tmp_path):
    make_game(game)
    with pytest.raises(deploy.DeployError, match="the kit folder fan\\\\Gone is gone"):
        run(game, home, stage_source(home, 73947, "Aalborg Boldspilklub", "fan\\Gone"))
    fan_folder(game)
    s = stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "g1", NEW))
    s.add_source(73947, "Aalborg Boldspilklub", FAN)
    with pytest.raises(deploy.DeployError, match="no g1 kit"):
        run(game, home, s)
    s.remove(73947, "g1")
    s.add(73947, "Aalborg Boldspilklub", "p1", tmp_path / "in_73947g1.ftex")
    run(game, home, s)
    assert app_kit(game, "p1", "aab_home.ftex").read_bytes() == NEW  # the texture goes into the new source's kit


# --- the user's own map.txt instead of the app's lines ----------------------------------------------------------------


def map_file(game):
    return sider(game) / "content" / "kits" / "map.txt"


def rewritten_map(game, home, tmp_path):
    """two teams with kits of the app, then a map.txt written by another tool, without the app's lines"""
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    run(game, home, stage_kits(home, (186, "Bologna FC", "p1", "bfc_home")))
    map_file(game).write_bytes(MAP.encode())


def test_the_users_map_is_kept_and_later_deploys_leave_it_so(game, home, tmp_path):
    rewritten_map(game, home, tmp_path)
    assert deploy.status(game).other_kits == 2
    done = deploy.use_map(game, home)
    assert map_file(game).read_bytes() == MAP.encode()  # nothing written in it
    assert deploy.status(game).ok and app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEW  # nor deleted
    assert deploy.history(home)[0].id == done.id and deploy.history(home)[0].own_map
    assert deploy.installed_all(home) == {}  # the game has none of the app's kits now
    run(game, home, stage_kits(home, (99, "Inter", "p1", "int_home")))
    assert kitmap.app_block(map_file(game).read_text(encoding="utf-8")) == [(99, "99 Inter")]
    assert deploy.status(game).ok and deploy.set_aside(game) == 2


def test_a_deploy_for_a_team_set_aside_starts_from_the_users_kits(game, home, tmp_path):
    rewritten_map(game, home, tmp_path)
    deploy.use_map(game, home)
    done = run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p1", NEWER)))
    assert app_kit(game, "p1", "u73947p1.ftex").read_bytes() == NEWER
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == OLD  # map.txt's, not the one set aside
    assert deploy.set_aside(game) == 1 and deploy.status(game).ok
    assert set(deploy.installed(home, 73947)) == {"p1"}
    deploy.undo(game, home, game_running=lambda: False, to=done.id)
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEW and deploy.set_aside(game) == 2
    run(game, home, stage_source(home, 73947, "Aalborg Boldspilklub", "Game"))
    assert app_files(game) == ["source.txt"] and deploy.set_aside(game) == 1 and deploy.status(game).ok


def test_the_apps_kits_come_back_with_undo_or_when_asked(game, home, tmp_path):
    rewritten_map(game, home, tmp_path)
    deploy.use_map(game, home)
    deploy.undo(game, home, game_running=lambda: False)
    assert deploy.status(game).other_kits == 2 and deploy.set_aside(game) == 0
    deploy.use_map(game, home)
    deploy.relink(game, home, game_running=lambda: False, today=TODAY)
    assert kitmap.app_block(map_file(game).read_text(encoding="utf-8")) is None  # those set aside stay so
    deploy.relink(game, home, game_running=lambda: False, today=TODAY, bring_back=True)
    assert len(kitmap.app_block(map_file(game).read_text(encoding="utf-8"))) == 2
    assert deploy.set_aside(game) == 0 and deploy.status(game).ok
    assert set(deploy.installed_all(home)) == {73947, 186}


def test_nothing_set_aside_nothing_to_bring_back(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    done = deploy.relink(game, home, game_running=lambda: False, today=TODAY, bring_back=True)
    assert done.files == 0 and deploy.status(game).ok


def test_a_folder_of_the_app_that_the_users_map_names_is_in_use(game, home, tmp_path):
    rewritten_map(game, home, tmp_path)
    own = '73947, "FLKitsManager\\73947 Aalborg Boldspilklub"  # by hand\n'
    map_file(game).write_text(own, encoding="utf-8", newline="")
    assert deploy.status(game).other_kits == 1  # Bologna's only
    map_file(game).write_bytes(MAP.encode())
    deploy.use_map(game, home)
    map_file(game).write_text(own, encoding="utf-8", newline="")  # named again after it was set aside
    assert deploy.set_aside(game) == 1 and deploy.status(game).ok
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p1", NEWER)))
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEW  # changed in place


def test_a_line_of_the_app_without_its_folder_is_a_lost_link(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    shutil.rmtree(app_kit(game))
    state = deploy.status(game)
    assert state.block_lost and state.other_kits == 0  # no kits of the app to set aside: only Re-apply helps


# ---------------------------------------------------------------- all the kits of a team (fantasy kits)


def fantasy_team(tmp_path, *slots, mark=True):
    folder = tmp_path / "made"
    for slot in slots:
        (folder / slot).mkdir(parents=True)
        (folder / slot / f"f{slot}.ftex").write_bytes(NEW)
        (folder / slot / "config.txt").write_text(f"KitFile=f{slot}\n", encoding="utf-8")
        if mark:
            (folder / slot / "fantasy.txt").write_text("", encoding="utf-8")
    (folder / "order.ini").write_text("p1\n", encoding="utf-8")
    return folder


def stage_team(home, folder):
    s = Staging(home / "staging")
    s.add_team(73947, "Aalborg Boldspilklub", folder, "Fantasy kits: Aalborg Boldspilklub")
    return s


def test_all_the_kits_of_a_team_take_the_place_of_those_it_has(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEWER)))
    result = run(game, home, stage_team(home, fantasy_team(tmp_path, "p1", "g1")))
    files = "g1 g1/config.txt g1/fantasy.txt g1/fg1.ftex order.ini p1 p1/config.txt p1/fantasy.txt p1/fp1.ftex"
    assert app_files(game) == [*files.split(), "source.txt"]
    assert app_kit(game, "source.txt").read_text(encoding="utf-8") == "Fantasy kits"
    last = deploy.history(home)[0]
    assert last.items == ("Aalborg Boldspilklub: all its kits",) and (last.changes, last.teams) == (1, 1)
    assert deploy.installed(home, 73947) == {}  # the p2 of the deploy before is gone
    deploy.undo(game, home, game_running=lambda: False, to=result.id)
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEWER and not app_kit(game, "p1", "fp1.ftex").exists()
    assert list(deploy.installed(home, 73947)) == ["p2"]


def test_a_texture_over_a_fantasy_kit_takes_its_mark_away(game, home, tmp_path):
    make_game(game)
    s = stage_team(home, fantasy_team(tmp_path, "p1", "g1"))
    src = tmp_path / "x.ftex"
    src.write_bytes(NEWER)
    s.add(73947, "Aalborg Boldspilklub", "p2", src)
    with pytest.raises(deploy.DeployError, match="no p2 kit"):
        run(game, home, s)
    s.remove(73947, "p2")
    s.add(73947, "Aalborg Boldspilklub", "p1", src)
    run(game, home, s)
    assert files_in(app_kit(game, "p1")) == ["config.txt", "fp1.ftex"]
    assert app_kit(game, "p1", "fp1.ftex").read_bytes() == NEWER and app_kit(game, "g1", "fantasy.txt").is_file()
    assert list(deploy.installed(home, 73947)) == ["p1"]


def test_all_the_kits_of_a_team_that_had_the_games_own(game, home, tmp_path):
    make_game(game)
    s = Staging(home / "staging")
    s.add_team(186, "Bologna FC", fantasy_team(tmp_path, "p1"), "Fantasy kits: Bologna FC")
    run(game, home, s)
    text = (sider(game) / "content" / "kits" / "map.txt").read_text(encoding="utf-8-sig")
    assert kitmap.app_block(text) == [(186, "186 Bologna FC")]


# ---------------------------------------------------------------- a kit taken away


def original(game):
    return sider(game) / "content" / "kits" / "_World" / "1. division" / "Aalborg"


def without(home, *slots, team_id=73947):
    s = Staging(home / "staging")
    for slot in slots:
        s.add_removal(team_id, "Aalborg Boldspilklub", slot)
    return s


def test_a_kit_is_taken_away_and_undo_gives_it_back(game, home):
    make_game(game)
    (original(game) / "order.ini").write_bytes(b"\xef\xbb\xbfp1\np2\n\n[UEFA]\np2\np1\n")
    run(game, home, without(home, "p2"))
    assert not app_kit(game, "p2").exists() and app_kit(game, "p1", "u73947p1.ftex").read_bytes() == OLD
    assert app_kit(game, "order.ini").read_bytes() == b"\xef\xbb\xbfp1\n\n[UEFA]\np1\n"
    assert (original(game) / "p2" / "u73947p2.ftex").is_file()  # the folder it comes from is not touched
    assert deploy.history(home)[0].items == ("Aalborg Boldspilklub: Away removed",)
    deploy.undo(game, home, game_running=lambda: False)
    assert not app_kit(game).exists()


def test_a_kit_the_app_had_put_there_is_taken_away(game, home, tmp_path):
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    assert "p2" in deploy.installed(home, 73947)
    run(game, home, without(home, "p2"))
    assert not app_kit(game, "p2").exists() and deploy.installed(home, 73947) == {}
    deploy.undo(game, home, game_running=lambda: False)
    assert app_kit(game, "p2", "u73947p2.ftex").read_bytes() == NEW and "p2" in deploy.installed(home, 73947)


def test_a_kit_of_a_folder_without_lists_is_taken_away(game, home):
    make_game(game)
    for name in ("order.ini", "gk_order.ini"):
        (original(game) / name).unlink()
    run(game, home, without(home, "p2"))
    assert not app_kit(game, "p2").exists() and not app_kit(game, "order.ini").exists()


def test_a_kit_is_taken_out_of_all_the_new_ones(game, home):
    make_game(game)
    s = Staging(home / "staging")
    s.add_team(73947, "Aalborg Boldspilklub", original(game), "Fantasy kits: Aalborg")
    s.add_removal(73947, "Aalborg Boldspilklub", "p2")
    run(game, home, s)
    assert not app_kit(game, "p2").exists() and app_kit(game, "order.ini").read_text(encoding="utf-8") == "p1\n"


def test_a_kit_is_taken_out_of_the_source_chosen(game, home, tmp_path):
    """back to the folder of map.txt, where the app has one of its own"""
    make_game(game)
    run(game, home, stage(home, tmp_path, (73947, "Aalborg Boldspilklub", "p2", NEW)))
    s = Staging(home / "staging")
    s.add_source(73947, "Aalborg Boldspilklub", "_World\\1. division\\Aalborg")
    s.add_removal(73947, "Aalborg Boldspilklub", "p2")
    run(game, home, s)
    assert app_kit(game, "p1", "u73947p1.ftex").read_bytes() == OLD and not app_kit(game, "p2").exists()
    text = (sider(game) / "content" / "kits" / "map.txt").read_text(encoding="utf-8-sig")
    assert kitmap.app_block(text) == [(73947, "73947 Aalborg Boldspilklub")]


@pytest.mark.parametrize(
    "team_id, slots, why",
    [
        (73947, ("g1",), "no goalkeeper's kit would be left"),
        (73947, ("p1", "p2"), "no shirt would be left"),
        (186, ("p1",), "the game's own"),
    ],
)
def test_kits_that_cannot_be_taken_away(game, home, team_id, slots, why):
    make_game(game)
    with pytest.raises(deploy.DeployError, match=why):
        run(game, home, without(home, *slots, team_id=team_id))
    assert not (sider(game) / "content" / "kits" / "FLKitsManager").exists() and deploy.history(home) == []


def test_a_read_only_file_stops_the_deploy_and_leaves_no_trace(game, home, tmp_path):
    make_game(game)
    ini = sider(game) / "sider.ini"
    s = stage(home, tmp_path, (186, "Bologna FC", "p1", NEW))
    ini.chmod(0o444)
    with pytest.raises(PermissionError) as e:
        run(game, home, s)
    assert Path(e.value.filename) == ini  # the file to unlock, not one of the app's
    assert list((home / "deploys").iterdir()) == [] and not app_texture(game, "u0186p1.ftex").exists()
    ini.chmod(0o666)
    run(game, home, s)  # the changes were still waiting
    assert app_texture(game, "u0186p1.ftex").read_bytes() == NEW


def test_a_deploy_cut_short_is_no_part_of_the_history(game, home, tmp_path):
    """a folder without its manifest: the app was closed halfway, or an older version left it"""
    make_game(game)
    (home / "deploys" / "20260101-000000-000000" / "before").mkdir(parents=True)
    assert deploy.history(home) == [] and deploy.installed_all(home) == {}
    run(game, home, stage(home, tmp_path, (186, "Bologna FC", "p1", NEW)))
    assert len(deploy.history(home)) == 1 and deploy.installed(home, 186)
