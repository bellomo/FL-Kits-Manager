"""export: teams chosen by id, league or country -> one zip with their kitserver folders and the map.txt lines"""

import zipfile

from flkm import export
from flkm.catalog import Catalog, Team
from flkm.game import kitmap
from flkm.game.files import GameFiles

MILAN = Team(1, "Milan", "MIL", "Serie A", "Italy", "UEFA")
INTER = Team(2, "Inter", "INT", "Serie A", "Italy", "UEFA")
BARI = Team(3, "Bari", "BAR", "Serie B", "Italy", "UEFA")
LYON = Team(4, "Lyon", "LYO", "Ligue 1", "France", "UEFA")
ITALY = Team(5, "Italy", "ITA", None, "Italy", "UEFA")  # a national team: no league
TEAMS = [MILAN, INTER, BARI, LYON, ITALY]


def kits_game(game):
    kits = game / "SiderAddons" / "content" / "kits"
    for folder, files in {
        "Serie A/Milan": {"p1/config.txt": "KitFile=u0001p1\n", "p1/u0001p1.ftex": "M", "order.ini": "p1\n"},
        "FLKitsManager/2 Inter": {"p1/u0002p1.ftex": "I", "g1/u0002g1.ftex": "G"},
        "Ligue 1/Lyon": {"p1/u0004p1.ftex": "L"},
    }.items():
        for name, text in files.items():
            (kits / folder / name).parent.mkdir(parents=True, exist_ok=True)
            (kits / folder / name).write_text(text, encoding="utf-8")
    text = (
        '1,"Serie A\\Milan"\n2,"Serie A\\Inter"  # FL26 Mod Studio: Serie A/1\n3,"Serie B\\Bari"\n'
        '4,"Ligue 1\\Lyon"\n2,"FLKitsManager\\2 Inter"\n'
    )
    (kits / "map.txt").write_text(text, encoding="utf-8")
    return Catalog(GameFiles(game), kitmap.parse(text, kits), TEAMS)


def test_teams_chosen_by_id_league_and_country_without_repeats():
    chosen = export.chosen_teams(TEAMS, team_ids=[4, 1], leagues=["Serie A"], countries=["Italy"])
    assert chosen == [BARI, INTER, ITALY, LYON, MILAN]  # by name, each once
    assert export.chosen_teams(TEAMS, leagues=["Serie B"]) == [BARI]
    assert export.chosen_teams(TEAMS) == []


def test_export_zip_has_the_kit_folders_and_the_map_lines(game, tmp_path):
    catalog = kits_game(game)
    target = tmp_path / "out" / "kits.zip"
    done = export.export_kits(catalog, [MILAN, INTER, BARI, LYON, ITALY], target)
    assert done.exported == [MILAN, INTER, LYON] and done.skipped == [BARI, ITALY]
    with zipfile.ZipFile(target) as z:
        names = sorted(z.namelist())
        assert names == [
            "SiderAddons/content/kits/FLKitsManager/2 Inter/g1/u0002g1.ftex",
            "SiderAddons/content/kits/FLKitsManager/2 Inter/p1/u0002p1.ftex",
            "SiderAddons/content/kits/Ligue 1/Lyon/p1/u0004p1.ftex",
            "SiderAddons/content/kits/Serie A/Milan/order.ini",
            "SiderAddons/content/kits/Serie A/Milan/p1/config.txt",
            "SiderAddons/content/kits/Serie A/Milan/p1/u0001p1.ftex",
            "map.txt",
        ]
        assert z.read("SiderAddons/content/kits/Serie A/Milan/p1/u0001p1.ftex") == b"M"
        lines = z.read("map.txt").decode("utf-8").splitlines()
    assert lines[0].startswith("# ") and lines[1].startswith("# ")  # how to use the lines
    assert lines[2:] == [
        '1,"Serie A\\Milan"  # Milan',
        '2,"FLKitsManager\\2 Inter"  # Inter',
        '4,"Ligue 1\\Lyon"  # Lyon',
    ]
    assert kitmap.parse("\n".join(lines)).entries[2].folder == "FLKitsManager\\2 Inter"


def test_export_with_no_kit_folder_writes_no_zip(game, tmp_path):
    catalog = kits_game(game)
    target = tmp_path / "kits.zip"
    done = export.export_kits(catalog, [BARI], target)
    assert done.exported == [] and done.skipped == [BARI] and not target.exists()


def test_export_without_a_kits_folder(game, tmp_path):
    catalog = Catalog(GameFiles(game), kitmap.KitMap(), TEAMS)
    done = export.export_kits(catalog, [MILAN], tmp_path / "kits.zip")
    assert done.skipped == [MILAN]
