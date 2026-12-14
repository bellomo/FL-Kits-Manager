"""kit_sources: where a team's kits can come from (the game's own files, the kitserver folders map.txt names for it,
the kits made from photos), which one the game uses now, and the filter of the team list by source."""

from flkm import kit_sources
from flkm.game.files import GameFiles
from flkm.kit_sources import GAME, PHOTOS, Source

MAP = (
    "# SP Football life\n"
    '1, "_FL26Megapack\\Serie A\\Milan"   # FL26 Mod Studio: Serie A/0\n'
    '2, "fan\\ITA - Serie A\\Inter"   # fan pack (was: "_FL26Megapack\\Serie A\\Inter"   FL26 Mod Studio: Serie A/1)\n'
    '#3, "FotoKits\\Bari"  # disabled 21/11\n'
    '3, "_FL26Megapack\\Serie B\\Bari"\n'
    '4, "fan\\Gone"\n'  # a folder no longer on disk
    '2, "fan\\ITA - Serie A\\Inter"\n'  # listed twice: once
)


def kits_folder(tmp_path):
    kits = tmp_path / "kits"
    for folder in (
        "_FL26Megapack/Serie A/Milan",
        "_FL26Megapack/Serie A/Inter",
        "fan/ITA - Serie A/Inter",
        "FotoKits/Bari",
        "_FL26Megapack/Serie B/Bari",
        "FLKitsManager/2 Inter",
    ):
        (kits / folder).mkdir(parents=True)
    return kits


def test_folders_by_team_from_active_commented_and_was_lines():
    found = kit_sources.folders_by_team(MAP)
    assert found[1] == ["_FL26Megapack\\Serie A\\Milan"]
    assert found[2] == ["fan\\ITA - Serie A\\Inter", "_FL26Megapack\\Serie A\\Inter"]  # the one in use first
    assert found[3] == ["_FL26Megapack\\Serie B\\Bari", "FotoKits\\Bari"]
    assert found[4] == ["fan\\Gone"]


def test_the_apps_own_lines_are_not_sources():
    text = MAP + kit_sources.kitmap.with_app_block("", [(2, "2 Inter")])
    assert kit_sources.folders_by_team(text)[2] == ["fan\\ITA - Serie A\\Inter", "_FL26Megapack\\Serie A\\Inter"]


def test_source_name_is_the_top_folder():
    assert kit_sources.source_name("fan\\ITA - Serie A\\Inter") == "fan"
    assert kit_sources.source_name("FotoKits") == "FotoKits"


def test_team_sources_on_disk_with_the_game_and_photos(tmp_path):
    kits = kits_folder(tmp_path)
    found = kit_sources.folders_by_team(MAP)
    got = kit_sources.team_sources(kits, found.get(2, []), game=True, photos=True)
    assert got == [
        Source("fan", "fan\\ITA - Serie A\\Inter"),
        Source("_FL26Megapack", "_FL26Megapack\\Serie A\\Inter"),
        Source(GAME, None),
        Source(PHOTOS, None),
    ]
    assert kit_sources.team_sources(kits, found[4], game=False, photos=False) == []  # gone from the disk
    two = ["fan\\ITA - Serie A\\Inter", "fan\\ITA - Serie A\\Inter 2"]
    (kits / "fan" / "ITA - Serie A" / "Inter 2").mkdir()
    assert [s.name for s in kit_sources.team_sources(kits, two, game=False, photos=False)] == ["fan", "fan 2"]


def test_in_game_source(tmp_path):
    kits = kits_folder(tmp_path)
    app = kits / "FLKitsManager" / "2 Inter"
    assert kit_sources.in_game(None, "fan\\ITA - Serie A\\Inter") == "fan\\ITA - Serie A\\Inter"
    assert kit_sources.in_game(None, None) is None  # the game's own kits
    assert kit_sources.in_game(app, None) == "FLKitsManager\\2 Inter"  # the app's own kits
    assert kit_sources.in_game(app, "fan\\ITA - Serie A\\Inter") == "fan\\ITA - Serie A\\Inter"  # copied from it
    (app / kit_sources.SOURCE_FILE).write_text("_FL26Megapack\\Serie A\\Inter\n", encoding="utf-8")
    assert kit_sources.in_game(app, "fan\\ITA - Serie A\\Inter") == "_FL26Megapack\\Serie A\\Inter"
    (app / kit_sources.SOURCE_FILE).write_text(GAME, encoding="utf-8")
    assert kit_sources.in_game(app, "fan\\ITA - Serie A\\Inter") is None  # the game's own kits


def test_filter_by_sources():
    sources = {1: {"_FL26Megapack", GAME}, 2: {"fan", "_FL26Megapack", PHOTOS}, 3: {GAME}, 9: set()}
    keep = kit_sources.keep_team
    assert [t for t in sources if keep(sources[t], set())] == [1, 2, 3, 9]  # no source chosen: all
    assert [t for t in sources if keep(sources[t], {"fan"})] == [2]
    assert [t for t in sources if keep(sources[t], {GAME}, only=True)] == [3]
    assert [t for t in sources if keep(sources[t], {"fan", "_FL26Megapack", PHOTOS}, only=True)] == [2]
    assert not keep(set(), {"fan"}, only=True)  # a team without sources


TEX = "Asset/model/character/uniform/texture/#windx11/"


def sources_game(game, make_cpk):
    sider = game / "SiderAddons"
    (sider / "sider.ini").write_text(
        'cpk.root = ".\\livecpk\\_World"\ncpk.root = ".\\livecpk\\FLKitsManager"\n', encoding="utf-8"
    )
    (game / "Data").mkdir()
    make_cpk("game/Data/kits.cpk", {TEX + "u0001p1.ftex": b"x", TEX + "u0012g1.ftex": b"x", "a/u0099p1.ftex": b"x"})
    for root, names in (("_World", ["u0005p2.ftex", "readme.txt"]), ("FLKitsManager", ["u0007p1.ftex"])):
        folder = sider / "livecpk" / root / TEX
        folder.mkdir(parents=True)
        for name in names:
            (folder / name).write_bytes(b"x")
    return game


def test_game_teams_from_the_cpks_and_roots_but_not_the_apps(game, make_cpk):
    assert kit_sources.game_teams(GameFiles(sources_game(game, make_cpk))) == {1, 5, 12}


def test_index_of_every_teams_sources(game, make_cpk, tmp_path):
    sources_game(game, make_cpk)
    kits = game / "SiderAddons" / "content" / "kits"
    kits.mkdir(parents=True)
    for folder in ("_FL26Megapack/Serie A/Milan", "fan/ITA - Serie A/Inter", "_FL26Megapack/Serie A/Inter"):
        (kits / folder).mkdir(parents=True)
    (kits / "map.txt").write_text(MAP + kit_sources.kitmap.with_app_block("", [(2, "2 Inter")]), encoding="utf-8")
    (kits / "FLKitsManager" / "2 Inter").mkdir(parents=True)
    (kits / "FLKitsManager" / "readme.txt").write_text("not a team", encoding="utf-8")
    (kits / "FLKitsManager" / "2 Inter" / kit_sources.SOURCE_FILE).write_text(
        "_FL26Megapack\\Serie A\\Inter", encoding="utf-8"
    )
    home = tmp_path / "home"
    for team, version in ((2, "mapping 1"), (1, "default"), (5, "drawn 1")):
        (home / "versions" / str(team) / "p1" / version).mkdir(parents=True)
    (home / "versions" / "notes.txt").write_text("", encoding="utf-8")
    texture = str(home / "versions" / "2" / "p1" / "mapping 1" / "texture.png")
    index = kit_sources.build(GameFiles(game), home, {2: {"p1": texture}, 1: {"p2": "C:/packs/milan.ftex"}})
    assert index.photos == {2, 5} and index.photos_now == {2} and index.game == {1, 5, 12}
    assert [s.name for s in index.sources(2)] == ["fan", "_FL26Megapack", PHOTOS]
    assert index.names(1) == {"_FL26Megapack", GAME} and index.names(5) == {GAME, PHOTOS}
    assert index.now_folder(2) == "_FL26Megapack\\Serie A\\Inter" and index.now(2) == {"_FL26Megapack", PHOTOS}
    assert index.now(1) == {"_FL26Megapack"} and index.now(5) == {GAME}
    assert index.all_names() == [GAME, PHOTOS, "_FL26Megapack", "fan"]


def test_index_of_a_game_without_kits_folder_or_versions(game, tmp_path):
    index = kit_sources.build(GameFiles(game), tmp_path / "home", {})
    assert index.folders == {} and index.app == {} and index.photos == set() and index.now(7) == {GAME}


def test_source_kits_from_a_folder_or_the_game(game, make_cpk):
    sources_game(game, make_cpk)
    folder = game / "SiderAddons" / "content" / "kits" / "fan" / "Inter"
    (folder / "p1").mkdir(parents=True)
    (folder / "p1" / "u2p1.ftex").write_bytes(b"x")
    files = GameFiles(game)
    assert [k.slot for k in kit_sources.source_kits(files, 2, "fan\\Inter")] == ["p1"]
    assert kit_sources.source_kits(files, 2, "fan\\Gone") == []
    assert [k.slot for k in kit_sources.source_kits(files, 5, None)] == ["p2"]  # the _World root
    assert kit_sources.source_kits(files, 7, None) == []  # only in the app's root
