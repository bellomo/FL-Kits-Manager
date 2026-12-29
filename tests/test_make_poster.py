"""The script of the posters: what it makes from the game and from a kit pack, and what it leaves alone."""

import json
import os
import re
import threading
from types import SimpleNamespace

import pytest
from PIL import Image

from fake_posters import FakeShirts, kit, write_kits
from flkm import make_poster
from flkm.posters import league, sources
from flkm.posters.shirts import View
from test_posters_sources import small_game

TAG = make_poster.TAG


@pytest.fixture
def shirts(monkeypatch):
    s = FakeShirts()

    def made(files, jobs, view=View()):
        s.view = view
        return s

    monkeypatch.setattr(make_poster, "Shirts", made)
    return s


@pytest.fixture
def run(game, tmp_path, shirts):
    small_game(game)

    def run(*args, code=0):
        said = []
        assert make_poster.main([*args, "--game", str(game), "--out", str(tmp_path / "out")], said.append) == code, said
        return said

    return run


@pytest.fixture
def made(tmp_path):
    out = tmp_path / "out"
    return lambda: sorted(p.relative_to(out).as_posix() for p in out.rglob("*.png"))


@pytest.fixture
def pack(tmp_path):
    folder = tmp_path / "Pack"
    write_kits(folder / "Italy" / "Italy D1" / "Zeta", 1)
    write_kits(folder / "Kenya" / "NSL" / "BB FC", 90001)
    write_kits(folder / "Kenya" / "NSL" / "Equity", 90002, ("g1",))
    (folder / "map.txt").write_text('90001, "Pack\\Kenya\\NSL\\BB FC"\n', encoding="utf-8")
    return folder


@pytest.fixture
def origins(tmp_path):
    """the arguments of the origins of the teams 1 and 2 (Italy) and 90001 (Kenya)"""
    (tmp_path / "texts.txt").write_text(
        "2 | sea | Bay | Waves.\n1 | sea | Bay | Waves.\n90001 | sea | Bay | Waves.\n", encoding="utf-8"
    )
    for country, ids in (("Italy", (1, 2)), ("Kenya", (90001,))):
        folder = tmp_path / "data" / country
        for i in ids:
            (folder / "out" / str(i)).mkdir(parents=True)
            (folder / "out" / str(i) / "kit.json").write_text('{"p3": {"texture": "city"}}', encoding="utf-8")
        teams = [{"id": i, "motif": {"kind": "sea", "why": "the sea"}} for i in ids]
        (folder / "teams.json").write_text(json.dumps(teams), encoding="utf-8")
    return ["--texts", str(tmp_path / "texts.txt"), "--drawings", str(tmp_path / "data")]


def test_the_leagues_of_the_game(run, made, shirts):
    said = run()
    assert made() == ["Italy - Italy D1.png"]
    assert "Italy - Italy D1.png: 3 teams" in said and said[0].startswith("to go on if it stops: --since")
    assert [(k.team_id, k.slot) for k in shirts.asked[0]][:4] == [(2, "p1"), (2, "p2"), (2, "p3"), (3, "p1")]


def test_the_posters_of_a_pack(run, made, pack, shirts):
    said = run("--folder", str(pack))
    assert made() == ["Italy - Italy D1.png", "Kenya - NSL.png"]
    assert "Kenya - NSL: no kits, left out: Equity" in said
    assert all(k.file.is_relative_to(pack) for kits in shirts.asked for k in kits)


def test_the_leagues_of_new_fantasy_kits(game, made, shirts, tmp_path):
    small_game(game)
    built = write_kits(tmp_path / "new", 3)
    said = []
    new = {3: SimpleNamespace(built=built, slots=("p1", "p2", "p3", "g1"))}
    assert make_poster.make_new(game, new, tmp_path / "out", "png", said.append, 1) == 0
    assert made() == ["Italy - Italy D1.png"] and said == ["Italy - Italy D1.png: 3 teams"]
    assert {k.team_id for k in shirts.asked[0] if k.file.is_relative_to(built)} == {3}


def chosen(game, out, ids, view=View(), stop=None):
    said = []
    make_poster.make_chosen(game, ids, view, out, "png", said.append, stop or threading.Event(), 1)
    assert all((p.file is not None and p.file.is_file()) == (p.state == "done") for p in said)
    return [(p.key[1], p.state, p.text) for p in said]


def test_the_posters_of_the_teams_chosen(game, made, shirts, tmp_path, monkeypatch):
    small_game(game)
    out, zone = tmp_path / "out", "Southern Europe and Mediterranean"
    view = View("socks", ("front", "back"))
    said = chosen(game, out, [1, 2, 5], view)
    name = "Italy - Italy D1 - 2 teams - with shorts and socks, front and back"
    assert shirts.view == view and [k.team_id for k in shirts.asked[0]] == [2, 2, 2, 1, 1, 1]
    assert made() == [f"{name}.png"] or made() == [f"{name}{TAG}.png"]
    assert ("Italy D1", "working", "") in said and any(s[:2] == ("Italy D1", "done") for s in said)
    # Italy, the national team, has no kits: said, and no poster
    assert (zone, "failed", f"National teams - {zone}: no kits, left out: Italy") in said

    stop = threading.Event()
    stop.set()
    assert chosen(game, out, [1], stop=stop) == [("Italy D1", "cancelled", "")]

    def broken(*args, **more):
        raise ValueError("broken texture")

    monkeypatch.setattr(league, "poster", broken)
    assert chosen(game, out, [1])[-1] == ("Italy D1", "failed", "broken texture")


def test_the_teams_drawn_are_told_one_by_one(game, made, shirts, tmp_path):
    small_game(game)
    said = []
    make_poster.make_chosen(
        game, [1, 2], View(), tmp_path / "out", "png", lambda p: said.append((p.state, p.teams)), threading.Event(), 1
    )
    assert said == [("working", 0), ("working", 1), ("working", 2), ("done", 0)]


def test_national_teams_chosen_are_called_teams(game, made, shirts, tmp_path, monkeypatch):
    small_game(game)
    write_kits(game / "SiderAddons" / "content" / "kits" / "I", 5)
    with open(game / "SiderAddons" / "content" / "kits" / "map.txt", "a", encoding="utf-8") as f:
        f.write('5, "I"\n')
    asked = []
    monkeypatch.setattr(league, "poster", lambda *a, **more: asked.append(more) or Image.new("RGB", (1, 1)))
    assert chosen(game, tmp_path / "out", [5])[-1][1] == "done"
    assert asked == [{"who": league.NATIONS}]


def test_an_invented_pack_says_so_for_whole_leagues(run, made, pack):
    run("summary", "leagues", "--folder", str(pack), "--fantasy")
    assert made() == ["Italy - Italy D1.png", f"Kenya - NSL{TAG}.png", "Pack - 2 leagues.png"]


def test_everything_of_the_game(run, made, origins, tmp_path):
    old = tmp_path / "out" / "Gone - League.png"
    old.parent.mkdir()
    old.write_bytes(b"")
    os.utime(old, (1e9, 1e9))
    said = run("all", *origins)
    assert made() == ["Gone - League.png", "Italy - Italy D1 - origins.png", "Italy - Italy D1.png"]
    assert "Southern Europe and Mediterranean: no kits, left out: Italy" in said
    # the shirts with the motif: of 1 and of 2, which has only some invented kits
    assert "summary: no league to show" in said and "Italy - Italy D1 - origins.png: 2 teams" in said
    assert "older than this run: Gone - League.png" in said and old.is_file()
    assert not any("older" in line for line in run("all", "--country", "Italy"))


def test_turned_shirts_have_posters_of_their_own(run, made, pack, shirts, tmp_path):
    run("--folder", str(pack), "--country", "Kenya", "--fantasy")
    assert not shirts.view.turned
    run("leagues", "summary", "--folder", str(pack), "--country", "Kenya", "--fantasy", "--turned")
    assert shirts.view.turned
    assert made() == [f"Kenya - NSL - turned{TAG}.png", f"Kenya - NSL{TAG}.png", "Pack - 1 leagues - turned.png"]
    for file in (tmp_path / "out").iterdir():
        os.utime(file, (1e9, 1e9))
    older = [line for line in run("all", "--folder", str(pack), "--turned") if "older" in line]
    assert older == ["older than this run: Pack - 1 leagues - turned.png"]  # not the ones from the front
    back = tmp_path / "out" / "Gone - with shorts, turned.png"  # nor another view's
    back.write_bytes(b"")
    os.utime(back, (1e9, 1e9))
    assert not any("Gone" in line for line in run("all", "--folder", str(pack), "--turned"))


def test_shorts_socks_and_the_back(run, made, pack, shirts):
    args = "--folder", str(pack), "--country", "Kenya"
    run(*args, "--wear", "socks", "--side", "both", "--turned")
    assert shirts.view == View("socks", ("front", "back"), True)
    run(*args, "--side", "back")
    assert shirts.view == View("shirt", ("back",))
    assert made() == ["Kenya - NSL - back.png", "Kenya - NSL - with shorts and socks, front and back, turned.png"]


def test_a_zone_of_national_teams(game, run, made):
    write_kits(game / "SiderAddons" / "content" / "kits" / "I", 5)
    with open(game / "SiderAddons" / "content" / "kits" / "map.txt", "a", encoding="utf-8") as f:
        f.write('5, "I"\n')
    zone = "Southern Europe and Mediterranean"
    run("nations", "--zone", zone)
    assert made() == [f"National teams/National teams - {zone}.png"]
    before = made(), run("nations", "--missing")
    assert not any("teams" in line for line in before[1])
    assert "error: no national teams of Balkans" in run("nations", "--zone", "Balkans", code=1)


def test_the_summary_of_the_game_has_the_leagues_where_all_is_invented(game, run, made, origins):
    kits = game / "SiderAddons" / "content" / "kits"
    lines = "".join(f'{i}, "FantasyKits\\{f}"\n' for i, f in ((1, "Z"), (2, "E"), (3, "G")))
    (kits / "map.txt").write_text(lines, encoding="utf-8")
    write_kits(kits / "FantasyKits" / "G", 3)
    run("summary", *origins)
    assert made() == [f"All fantasy leagues{TAG}.png"]
    assert not any("leagues" in line for line in run("summary", "--missing"))
    run("summary", "--title", "Mine")
    assert made() == [f"All fantasy leagues{TAG}.png", "Mine - 1 leagues.png"]


def test_the_summary_tries_a_few_teams_the_ones_with_a_motif_first(run, pack, shirts, origins):
    for n in range(6):
        write_kits(pack / "Kenya" / "NSL" / f"A{n}", 5)
    run("summary", "--folder", str(pack), "--country", "Kenya", *origins)
    assert [(k.file.parents[1].name, k.slot) for k in shirts.asked[0]] == [
        ("BB FC", "p3"),
        ("A0", "p1"),
        ("A1", "p1"),
        ("A2", "p1"),
    ]


def test_a_pack_has_one_poster_of_origins_and_the_game_one_for_each_eight(
    game, run, made, tmp_path, origins, monkeypatch
):
    entry = make_poster.origins.Entry("T", kit(), "sea", "Bay", "Waves.")
    monkeypatch.setattr(make_poster.origins, "entries", lambda *a: ([entry] * 10, ["a note"]))
    said = run("origins", *origins)
    assert made() == ["Italy - Italy D1 - origins 2.png", "Italy - Italy D1 - origins.png"]
    assert "Italy - Italy D1: a note" in said  # there is room for more
    assert not any(line.endswith("teams") for line in run("origins", "--missing", *origins))
    folder = tmp_path / "Other"
    write_kits(folder / "Kenya" / "NSL" / "BB FC", 1)
    assert "Kenya - NSL - origins.png: 8 teams" in run("origins", "--folder", str(folder), *origins)
    assert len(made()) == 3


def test_a_full_poster_of_origins_needs_no_notes(run, origins, monkeypatch):
    entry = make_poster.origins.Entry("T", kit(), "sea", "Bay", "Waves.")
    monkeypatch.setattr(make_poster.origins, "entries", lambda *a: ([entry] * 8, ["a note"]))
    assert not any("a note" in line for line in run("origins", *origins))


def test_only_some_leagues(run, made, pack, tmp_path):
    run("--folder", str(pack), "--country", "kenya")
    assert made() == ["Kenya - NSL.png"]
    run("--folder", str(pack), "--league", "ITALY D1", "--team", "1")
    assert made() == ["Italy - Italy D1.png", "Kenya - NSL.png"]  # the only team the pack has of it
    said = run("--folder", str(pack), "--country", "Kenia", code=1)
    assert said == ["error: no country Kenia. There are: Italy, Kenya"]


def test_only_some_teams(game, run, made, shirts):
    kits = game / "SiderAddons" / "content" / "kits"
    write_kits(kits / "I", 5)
    with open(kits / "map.txt", "a", encoding="utf-8") as f:
        f.write('5, "I"\n')
    zone, asked = "Southern Europe and Mediterranean", ("leagues", "nations", "--team", "1,3,5")
    run(*asked)
    national = f"National teams/National teams - {zone}.png"
    assert made() == ["Italy - Italy D1 - 2 teams.png", national]  # the zone has no other team
    assert {k.team_id for kits in shirts.asked for k in kits} == {1, 3, 5}
    run(*asked, "--whole")  # their whole leagues
    assert "Italy - Italy D1.png" in made()
    assert "error: no team 77" in run("--team", "1,77", code=1)
    assert "error: nothing to make: no such teams, leagues or zones" in run("nations", "--team", "1", code=1)
    run("nations", "--country", "italy")
    assert len(made()) == 3
    assert "error: nothing to make: no such teams, leagues or zones" in run(
        "nations", "--country", "Italy", "--team", "1", code=1
    )


def test_a_team_of_no_league_by_its_id(run, made, monkeypatch):
    lost = sources.Team(900, "Classics", "", None, None, None)
    known = sources.Game.__init__

    def game(self, cat):
        known(self, cat)
        self.others = [lost]

    monkeypatch.setattr(sources.Game, "__init__", game)
    monkeypatch.setattr(sources.Game, "kits", lambda self, team: [kit(team.id)])
    run("--team", "900")
    assert made() == ["Other teams.png"]


def test_posters_already_made_are_not_made_again(run, made, tmp_path):
    run()
    file = tmp_path / "out" / made()[0]
    assert not any("teams" in line for line in run("--missing"))
    os.utime(file, (1e9, 1e9))
    assert not any("teams" in line for line in run("--since", "2000-01-01 00:00"))
    assert any("3 teams" in line for line in run("--since", "2020-01-01 00:00"))
    assert any("3 teams" in line for line in run())


@pytest.mark.parametrize("kind, name", [("png", "PNG"), ("webp", "WEBP"), ("jpg", "JPEG")])
def test_the_format_of_the_files(run, pack, tmp_path, kind, name):
    asked = ("--folder", str(pack), "--country", "Kenya", "--format", kind)
    assert f"Kenya - NSL.{kind}: 1 teams" in run(*asked)
    file = tmp_path / "out" / f"Kenya - NSL.{kind}"
    with Image.open(file) as im:
        assert (im.format, im.size) == (name, (2560, 1440))
    assert not any("teams" in line for line in run(*asked, "--missing"))
    run(*asked, "--fantasy")
    assert [f.name for f in file.parent.iterdir()] == [f"Kenya - NSL{TAG}.{kind}"]  # the one of before goes


def test_a_poster_in_another_format_stays(run, made, pack, tmp_path):
    run("--folder", str(pack), "--country", "Kenya")
    run("--folder", str(pack), "--country", "Kenya", "--format", "webp")
    assert made() == ["Kenya - NSL.png"] and (tmp_path / "out" / "Kenya - NSL.webp").is_file()


def test_old_posters_are_said_only_in_the_format_asked(run, pack, tmp_path):
    (tmp_path / "out").mkdir()
    for name in ("Gone.png", "Lost.webp"):
        (tmp_path / "out" / name).write_bytes(b"x")
        os.utime(tmp_path / "out" / name, (1e9, 1e9))
    said = run("all", "--folder", str(pack), "--format", "webp")
    assert [line for line in said if "older" in line] == ["older than this run: Lost.webp"]


def test_the_poster_with_the_other_name_goes(run, made, pack):
    run("--folder", str(pack), "--country", "Kenya")
    assert made() == ["Kenya - NSL.png"]
    run("--folder", str(pack), "--country", "Kenya", "--fantasy")
    assert made() == [f"Kenya - NSL{TAG}.png"]
    run("--folder", str(pack), "--country", "Kenya")
    assert made() == ["Kenya - NSL.png"]


def test_the_title_the_badge_and_a_logo_of_the_user(run, pack, tmp_path, monkeypatch):
    seen = {}

    def poster(teams, shirts, emblem, name, country, badge):
        seen[country] = (name, badge, emblem and emblem.getpixel((0, 0)))
        return Image.new("RGB", (1, 1))

    monkeypatch.setattr(league, "poster", poster)
    logos = tmp_path / "logos"
    logos.mkdir()
    Image.new("RGB", (4, 4), (1, 2, 3)).save(logos / "Kenya - NSL.png")
    run("--folder", str(pack), "--logos", str(logos), "--title", "No")
    assert seen == {  # a title is of one league only
        "Kenya": ("NSL", ("KIT PACK", "PACK"), (1, 2, 3, 255)),
        "Italy": ("Italy D1", ("KIT PACK", "PACK"), None),
    }
    run("--league", "Italy D1", "--title", "Serie A")
    assert seen["Italy"][:2] == ("Serie A", ("KITS AS WORN", "IN THE GAME"))
    run("--folder", str(pack), "--league", "Italy D1", "--badge", "MADE BY | ME")
    assert seen["Italy"][1] == ("MADE BY", "ME")


def test_a_league_of_no_country_and_one_without_kits(run, made, tmp_path):
    write_kits(tmp_path / "Pack" / "Cup" / "A", 1)
    write_kits(tmp_path / "Pack" / "Empty" / "B", 1, ("g1",))
    said = run("leagues", "summary", "--folder", str(tmp_path / "Pack"))
    assert made() == ["Cup.png", "Pack - 1 leagues.png"] and "Empty: no kits, left out: B" in said


def test_one_poster_that_fails_does_not_stop_the_others(run, made, pack, monkeypatch):
    kits = sources.Folder.kits

    def broken(self, team):
        if team.name == "Zeta":
            raise ValueError("broken texture")
        return kits(self, team)

    monkeypatch.setattr(sources.Folder, "kits", broken)
    said = run("--folder", str(pack), code=1)
    assert made() == ["Kenya - NSL.png"] and any("broken texture" in line for line in said)


def test_no_game_is_said(tmp_path):
    said = []
    assert make_poster.main(["--out", str(tmp_path), "--game", str(tmp_path / "no")], said.append) == 1
    assert said[0].startswith("error: no game in")


@pytest.mark.parametrize(
    "args, reason",
    [
        (["posters"], "not a kind of poster: posters"),
        (["origins"], "origins needs --texts and --drawings"),
        (["--fantasy"], "they need --folder"),
        (["--teams", "x.json"], "they need --folder"),
        (["nations", "--zone", "Moon"], "not a zone: Moon"),
        (["--badge", "one line"], "two lines with a"),
        (["summary", "--side", "back"], "--wear and --side are for leagues and nations"),
        (["all", "--wear", "shorts"], "--wear and --side are for leagues and nations"),
    ],
)
def test_wrong_arguments(args, reason, capsys):
    with pytest.raises(SystemExit):
        make_poster.parse_args([*args, "--out", "x"])
    assert reason in re.sub(r"\s+", " ", capsys.readouterr().err)


def test_arguments_can_be_in_a_file(tmp_path):
    (tmp_path / "args.txt").write_text(f"# all of them\nall\n\n--out\n{tmp_path}\\my posters\n", encoding="utf-8")
    args = make_poster.parse_args([f"@{tmp_path / 'args.txt'}", "--missing"])
    assert args.out.endswith("my posters") and args.missing
    assert args.kinds == ["leagues", "nations", "summary"]  # no texts: no origins


def test_origins_and_summary_together(run, made, pack, origins):
    run("origins", "summary", "--folder", str(pack), *origins)
    assert made() == ["Italy - Italy D1 - origins.png", "Kenya - NSL - origins.png", "Pack - 2 leagues.png"]
