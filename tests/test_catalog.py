"""The team catalog of the installed game: every team of the active Team.bin with its id, name, abbreviation, league,
country and federation, grouped by federation, country and league.

All of it comes from the game's own tables, with a Mod Studio world or without: neither the comments of map.txt nor Mod
Studio's own files are read. The league is the team's domestic league in CompetitionEntry.bin, with the name of its
records in CompetitionRegulation.bin; its country is the one of its teams (Team.bin names a team's country in
Country.bin). A team of no league has its own country; one named after it is a national team."""

from conftest import competition_record, country_record, entry_record, regulation_record, team_record, wesys
from flkm import catalog
from flkm.game import files, kitmap

PESDB = "common/etc/pesdb/"


def tables(teams, comps=(), entries=(), countries=(), regulations=()) -> dict[str, bytes]:
    """the tables of the game, those that have a row"""
    rows = {
        "Team.bin": [team_record(*t) for t in teams],
        "Competition.bin": [competition_record(*c) for c in comps],
        "CompetitionEntry.bin": [entry_record(*e) for e in entries],
        "Country.bin": [country_record(*c) for c in countries],
        "CompetitionRegulation.bin": [regulation_record(*r) for r in regulations],
    }
    return {PESDB + name: wesys(b"".join(r)) for name, r in rows.items() if r}


def make_game(game, teams, map_lines="", comps=(), entries=(), countries=(), regulations=()):
    sider = game / "SiderAddons"
    (sider / "sider.ini").write_text('cpk.root = ".\\livecpk\\_World"\n', encoding="utf-8")
    world = sider / "livecpk" / "_World"
    (world / PESDB).mkdir(parents=True)
    for name, data in tables(teams, comps, entries, countries, regulations).items():
        (world / name).write_bytes(data)
    kits_dir = sider / "content" / "kits"
    kits_dir.mkdir(parents=True)
    (kits_dir / "map.txt").write_text(map_lines, encoding="utf-8")
    return game


ITALY, DENMARK, CZECHIA, USA, SAUDI, CANADA, KOREA, NORTH_KOREA, IVORY = 50, 23, 30, 90, 120, 91, 150, 151, 140
COUNTRIES = [
    (ITALY, "ITALY", 2, 2),
    (DENMARK, "DENMARK", 2, 2),
    (CZECHIA, "CZECH REPUBLIC", 2, 2),
    (USA, "USA", 4, 6),
    (SAUDI, "SAUDI ARABIA", 1, 3),
    (CANADA, "CANADA", 4, 6),
    (IVORY, "COTE D'IVOIRE", 3, 5),
    (KOREA, "REPUBLIC OF KOREA", 1, 3),
    (NORTH_KOREA, "KOREA DPR", 1, 3),
]
TEAMS = [
    (186, "Bologna FC", "BOL", ITALY),
    (73947, "Aalborg Boldspilklub", "AAL", DENMARK),
    (73930, "Arsenal Česká Lípa", "ARS", CZECHIA),
]
MAP = '73947, "_World\\Superliga\\Aalborg"   # FL26 Mod Studio: Another name/1 made\n'
COMPS = [
    (10, "ITALY_D1_LEAGUE", 40),
    (16, "ITALY_D1_CUP", 40),
    (251, "FL_363_LEAGUE", 0x143),  # as Mod Studio adds them
    (300, "FL_400_LEAGUE", 70),
    (40, "US_D1_LEAGUE", 104),
    (2, "UEFA_CHAMPIONS_LEAGUE"),
    (33, "EURO", 200),
]
ENTRIES = [(186, 16), (186, 10, 4), (186, 2), (73947, 251), (73930, 300)]
REGULATIONS = [
    ("ITALY_D1_CUP_KNOCKOUT", "Coppa Italia", "", 16),
    ("ITALY_D1_LEAGUE", "Serie A TIM", "", 10),
    ("US_D1_LEAGUE_SPLIT_TOTAL", "Major League Soccer", "", 40),
    ("US_D1_LEAGUE_EAST", "MLS First Round", "", 40),
    ("1. division", "1. division", "", 251),  # Mod Studio writes the name as the code too
    ("1. division Championship Round", "1. division Championship Round", "", 251),
    ("Czech 3. liga", "Czech 3. liga", "", 300),
]


def full_game(game, teams=(), entries=(), comps=(), regulations=()):
    return make_game(
        game,
        TEAMS + list(teams),
        MAP,
        COMPS + list(comps),
        ENTRIES + list(entries),
        COUNTRIES,
        REGULATIONS + list(regulations),
    )


def row(t):
    return (t.id, t.league, t.country, t.federation)


ROWS = [
    (186, "Serie A TIM", "Italy", "UEFA"),
    (73947, "1. division", "Denmark", "UEFA"),  # a league Mod Studio adds: not the name in map.txt
    (73930, "Czech 3. liga", "Czech Republic", "UEFA"),
]


def test_league_country_and_federation_of_every_team(game):
    cat = catalog.load(full_game(game))
    assert [row(t) for t in cat.teams] == ROWS
    assert [(t.name, t.abbr) for t in cat.teams][:2] == [("Bologna FC", "BOL"), ("Aalborg Boldspilklub", "AAL")]


def test_a_game_without_a_mod_studio_world_uses_the_tables_of_its_cpks(game, make_cpk):
    (game / "SiderAddons" / "sider.ini").write_text("", encoding="utf-8")
    (game / "Data").mkdir()
    packed = tables(TEAMS, COMPS, ENTRIES, COUNTRIES, REGULATIONS)
    own = {name: b"\xff\x10\x81" + data[3:] for name, data in packed.items()}  # their mark is not Mod Studio's
    (game / "Data" / "data.cpk").write_bytes(make_cpk("data.cpk", own).read_bytes())
    assert [row(t) for t in catalog.load(game).teams] == ROWS


def test_a_game_with_the_table_of_the_teams_only(game):
    cat = catalog.load(make_game(game, TEAMS, MAP))
    assert [row(t) for t in cat.teams] == [(t[0], None, None, None) for t in TEAMS]  # map.txt names a league: not read


def test_a_team_of_another_country_stays_with_its_league(game):
    teams = [(1, "Austin", "AUS", USA), (2, "Dallas", "DAL", USA), (3, "Montréal", "MON", CANADA)]
    cat = catalog.load(full_game(game, teams, [(i, 40) for i in (3, 1, 2)]))
    assert row(cat.get(3)) == (3, "Major League Soccer", "USA", "CONCACAF")


def test_a_league_without_a_name_in_the_game(game):
    comps = [(139, "KSA_D1_LEAGUE", 60), (301, "FL_401_LEAGUE", 61)]
    teams = [(102, "Al Hilal", "HIL", SAUDI), (103, "Abidjan", "ABI", IVORY)]
    cat = catalog.load(full_game(game, teams, [(102, 139), (103, 301)], comps))
    assert row(cat.get(102)) == (102, "Saudi Arabia D1", "Saudi Arabia", "AFC")
    assert row(cat.get(103)) == (103, "FL_401_LEAGUE", "Cote d'Ivoire", "CAF")


def test_a_club_of_no_league_has_its_country(game):
    cat = catalog.load(full_game(game, [(12, "Inter", "INT", ITALY), (99, "Atlantis", "ATL", 400)], [(12, 2)]))
    assert row(cat.get(12)) == (12, None, "Italy", "UEFA")
    assert row(cat.get(99)) == (99, None, None, None)  # a country the game has not


def test_the_made_up_teams_of_the_game_have_no_country(game):
    """the tables say Italy, as for any other team, but they are of no country"""
    names = {900: "Rainmakers Classics", 910: "Titans Classics", 140: "ML Default Europe", 5129: "World Selection"}
    cat = catalog.load(full_game(game, [(i, name, "", ITALY) for i, name in names.items()]))
    assert [row(cat.get(i)) for i in names] == [(i, None, None, None) for i in names]


def test_national_teams_are_named_after_their_country(game):
    teams = [
        (12, "Italy", "ITA", ITALY),
        (13, "Côte d'Ivoire", "CIV", IVORY),  # accents do not matter
        (39, "United States", "USA", USA),
        (53, "South Korea", "KOR", KOREA),
        (1012, "North Korea", "PRK", NORTH_KOREA),
    ]
    cat = catalog.load(full_game(game, teams, [(12, 33)]))
    assert [row(cat.get(t[0])) for t in teams] == [
        (12, "National team", "Italy", "UEFA"),
        (13, "National team", "Cote d'Ivoire", "CAF"),
        (39, "National team", "USA", "CONCACAF"),
        (53, "National team", "Republic of Korea", "AFC"),
        (1012, "National team", "Korea DPR", "AFC"),
    ]


def test_country_names_read_well():
    assert catalog.pretty_country("TURKS AND CAICOS IS.") == "Turks and Caicos Is."
    assert catalog.pretty_country("GUINEA-BISSAU") == "Guinea-Bissau"
    assert catalog.pretty_country("TIMOR-LESTE") == "Timor-Leste"
    assert catalog.pretty_country("KOREA DPR") == "Korea DPR"
    assert catalog.pretty_country("COTE D'IVOIRE") == "Cote d'Ivoire"


def test_teams_grouped_by_league_sorted_by_name(game):
    cat = catalog.load(full_game(game, [(73900, "Aarhus", "AGF", DENMARK), (99, "Lost", "LOS", 400)], [(73900, 251)]))
    groups = cat.by_league()
    assert list(groups) == ["1. division", "Czech 3. liga", "Serie A TIM", None]
    assert [t.name for t in groups["1. division"]] == ["Aalborg Boldspilklub", "Aarhus"]


def test_teams_grouped_by_federation_country_and_league(game):
    teams = [
        (12, "Italy", "ITA", ITALY),
        (101, "Austin FC", "AUS", USA),
        (99, "Atlantis", "ATL", 400),
        (98, "Inter", "INT", ITALY),
    ]
    cat = catalog.load(full_game(game, teams, [(101, 40), (98, 10)]))
    groups = cat.by_federation()
    assert list(groups) == ["CONCACAF", "UEFA", None]
    assert list(groups["UEFA"]) == ["Czech Republic", "Denmark", "Italy"]
    assert list(groups["UEFA"]["Italy"]) == ["National team", "Serie A TIM"]
    assert [t.name for t in groups["UEFA"]["Italy"]["Serie A TIM"]] == ["Bologna FC", "Inter"]
    assert groups[None] == {None: {None: [cat.get(99)]}}


def test_some_teams_grouped_by_federation(game):
    cat = catalog.load(full_game(game))
    assert cat.by_federation(cat.search("aalborg")) == {"UEFA": {"Denmark": {"1. division": [cat.get(73947)]}}}


def test_search_by_name_or_id(game):
    cat = catalog.load(make_game(game, TEAMS, MAP))
    assert [t.id for t in cat.search("bolog")] == [186]
    assert [t.id for t in cat.search("73947")] == [73947]
    assert [t.id for t in cat.search("ceska")] == [73930]  # accents do not matter
    assert cat.search("") == cat.teams


def test_team_by_id(game):
    cat = catalog.load(make_game(game, TEAMS, MAP))
    assert cat.get(186).name == "Bologna FC" and cat.get(1) is None


def test_kits_drawn_by_mod_studio():
    m = kitmap.parse('186, "Megapack\\Bologna"   # FL26 Mod Studio: Serie A/3 made\n120, "Megapack\\Inter"\n')
    cat = catalog.Catalog(None, m, [])
    assert cat.drawn_kits(186) and not cat.drawn_kits(120) and not cat.drawn_kits(1)
    assert not catalog.Catalog(None, None, []).drawn_kits(186)  # no map.txt


def test_kits_of_a_team(game):
    cat = catalog.load(make_game(game, TEAMS, MAP))
    assert cat.kits(186) == []  # no texture anywhere in this fake game


def test_game_without_team_bin_has_no_teams(game):
    (game / "SiderAddons" / "sider.ini").write_text("", encoding="utf-8")
    cat = catalog.load(game)
    assert cat.teams == [] and isinstance(cat.files, files.GameFiles)


# --- competitions ----------------------------------------------------------------------------------------------------


def comp_row(c):
    return (c.id, c.code, c.name, c.country, c.federation)


def test_every_competition_with_its_name_country_and_federation(game):
    cat = catalog.load(full_game(game, [(1, "Austin", "AUS", USA)], [(1, 40)]))
    assert [comp_row(c) for c in cat.competitions] == [
        (10, "ITALY_D1_LEAGUE", "Serie A TIM", "Italy", "UEFA"),
        (16, "ITALY_D1_CUP", "Coppa Italia", "Italy", "UEFA"),  # a cup: the country of the leagues of its region
        (251, "FL_363_LEAGUE", "1. division", "Denmark", "UEFA"),
        (300, "FL_400_LEAGUE", "Czech 3. liga", "Czech Republic", "UEFA"),
        (40, "US_D1_LEAGUE", "Major League Soccer", "USA", "CONCACAF"),
        (2, "UEFA_CHAMPIONS_LEAGUE", "UEFA_CHAMPIONS_LEAGUE", None, None),  # no name in the game: its code
        (33, "EURO", "EURO", None, None),
    ]
    assert cat.competition(16).name == "Coppa Italia" and cat.competition(999) is None


def test_the_competitions_mod_studio_adds(game):
    """two may share the low byte of their id: the whole of it says whose the name is"""
    comps = [(260, "FL_363_CUP", 0x143), (4, "FL_CAFCL"), (174, "FL_UECL"), (701, "FL_999_APO", 99), (52, "CUSTOM_CUP")]
    regulations = [
        ("Landspokal", "Landspokal", "", 260),
        ("CAF Champions League", "CAF Champions League", "", 4),
        ("Cup", "Cup", "", 52),
        ("CUSTOM_CUP", "Custom Cup", "", 52),  # the record with the code of the competition is its own
    ]
    cat = catalog.load(full_game(game, comps=comps, regulations=regulations))
    assert comp_row(cat.competition(260)) == (260, "FL_363_CUP", "Landspokal", "Denmark", "UEFA")
    assert comp_row(cat.competition(4)) == (4, "FL_CAFCL", "CAF Champions League", None, None)
    assert cat.competition(174).name == "FL_UECL" and cat.competition(52).name == "Custom Cup"
    assert cat.competition(701).country is None  # no league in its region


def test_competitions_by_federation_and_country(game):
    cat = catalog.load(full_game(game))
    groups = cat.competitions_by_federation()
    assert list(groups) == ["UEFA", None]
    assert [c.name for c in groups["UEFA"]["Italy"]] == ["Coppa Italia", "Serie A TIM"]
    assert [c.id for c in groups[None][None]] == [33, 40, 2]  # by name; a league without teams too
    assert [c.id for c in cat.search_competitions("coppa")] == [16]
    assert [c.id for c in cat.search_competitions("33")] == [33]
    assert len(cat.search_competitions(" ")) == len(COMPS)


def test_a_game_without_competition_tables_has_no_competitions(game):
    assert catalog.load(make_game(game, TEAMS)).competitions == []
