"""The fantasy kits kept go among the changes that wait for Deploy; the game then knows them for invented ones."""

from fake_fantasy import make

from conftest import build_ftex, dxt5_block
from flkm import catalog, deploy, status
from flkm.fantasy import accept, install, job, kept
from flkm.fantasy.plan import KITS
from flkm.posters import sources
from flkm.staging import Staging


def built(tmp_path, look, slots):
    """a team's folder as `build` makes it"""
    folder = tmp_path / "install" / str(look.id)
    for s in slots:
        (folder / s).mkdir(parents=True)
        (folder / s / f"{look.id}{s}.ftex").write_bytes(build_ftex(4, 4, 4, [dxt5_block(0x07E0)]))
        (folder / s / "config.txt").write_text(f"KitFile={look.id}{s}\n", encoding="utf-8")
    (folder / "order.ini").write_text("\n".join(s for s in slots if s[0] == "p"), encoding="utf-8")
    (folder / "gk_order.ini").write_text("\n".join(s for s in slots if s[0] == "g"), encoding="utf-8")
    return folder


def test_from_the_kits_made_to_the_game(game, home, tmp_path, monkeypatch):
    make(game, monkeypatch)
    looks = job.looks(game, catalog.load(game).teams)
    staging = Staging(home / "staging")
    whole = job.Made(looks[101], tmp_path, {}, built(tmp_path, looks[101], KITS), tuple(KITS), True)
    some = ("p3", "g1", "g2")
    part = job.Made(looks[102], tmp_path, {}, built(tmp_path, looks[102], KITS), some, False)
    assert accept.stage(staging, whole, home, "Game") == 5 and accept.stage(staging, part, home, "Game") == 3
    assert [(c.team_id, c.kind, c.slot) for c in staging.changes] == [
        (101, "team", "team"),
        *((102, "kit", s) for s in some),
    ]
    deploy.deploy(game, staging, home, game_running=lambda: False)

    cat = catalog.load(game)
    now = job.looks(game, cat.teams, generic={})
    assert now[101].fantasy == tuple(KITS) and now[101].real == ()
    assert now[102].fantasy == some and now[102].real == ("p1",)  # its own shirt is as it was
    assert (now[102].folder / "p1" / install.MARK).exists() is False
    for folder in (now[101].folder / "p1", now[102].folder / "g1"):  # it goes with the kit, whoever gets it
        assert (folder / install.MARK).read_text(encoding="utf-8").startswith(install.NOTICE)
    assert status.of_team(cat, cat.get(101)) == ("fantasy", ())
    assert status.of_team(cat, cat.get(102)) == ("app", ("g1", "g2", "p3"))
    posters = sources.Game(cat)
    assert [k.slot for k in cat.kits(102) if posters.invented(cat.get(102), k)] == ["p3", "g1", "g2"]


def part(tmp_path, name, *slots, whole=False):
    look = job.Look(7, "Alfa", "L", "C")
    folder = built(tmp_path / name, look, slots)
    (folder / slots[0] / "extra.txt").write_text(name, encoding="utf-8")
    return job.Made(look, tmp_path, {}, folder, slots, whole)


def staged(staging):
    return sorted((c.slot, c.source) for c in staging.changes)


def test_a_set_is_chosen_again_on_the_kits_it_was_made_for(home, tmp_path):
    staging = Staging(home / "staging")
    accept.stage(staging, part(tmp_path, "a", "p1", "g1", whole=True), home, "Game")
    accept.stage(staging, part(tmp_path, "b", "p3"), home, "Fantasy kits #1")
    accept.stage(staging, part(tmp_path, "c", "p3"), home, "fan\\Alfa")
    one, two, three = kept.sets(home, 7)
    accept.choose(staging, 7, "Alfa", two, home, "Game")
    assert staged(staging) == [("p3", "Fantasy kits #2: Alfa"), ("team", "Fantasy kits #1: Alfa")]
    assert accept.staged_set(staging, 7) == "Fantasy kits #2"
    accept.choose(staging, 7, "Alfa", three, home, "Game")
    assert staged(staging) == [("p3", "Fantasy kits #3: Alfa"), ("source", "fan\\Alfa")]
    accept.choose(staging, 7, "Alfa", three, home, "fan\\Alfa")  # the game has those already
    assert staged(staging) == [("p3", "Fantasy kits #3: Alfa")]
    kept.delete(home, 7, one.name)
    accept.choose(staging, 7, "Alfa", two, home, "Game")
    assert staged(staging) == [("p3", "Fantasy kits #2: Alfa")]
    accept.drop(staging, 7)
    assert staging.changes == [] and accept.staged_set(staging, 7) is None


def test_the_newest_of_two_sets_staged_together(home, tmp_path):
    staging = Staging(home / "staging")
    for n in range(9):
        accept.stage(staging, part(tmp_path, f"x{n}", "p1", "p3"), home, "Game")
    accept.stage(staging, part(tmp_path, "b", "p3"), home, "Game")
    assert accept.staged_set(staging, 7) == "Fantasy kits #10"


def test_the_users_other_kits_stay_when_a_set_is_dropped(home, tmp_path):
    staging = Staging(home / "staging")
    files = {"a.ftex": build_ftex(4, 4, 4, [dxt5_block(0x07E0)])}
    staging.add_kit(7, "Alfa", "p2", files, "a.ftex", "a pack: Alfa")
    accept.stage(staging, part(tmp_path, "a", "p1"), home, "Game")
    accept.drop(staging, 7)
    assert staged(staging) == [("p2", "a pack: Alfa")]


def test_one_kit_left_out_of_a_whole_set_and_what_the_user_put_over_it_stays(home, tmp_path):
    staging, mine = Staging(home / "staging"), build_ftex(4, 4, 4, [dxt5_block(0xF800)])
    accept.stage(staging, part(tmp_path, "a", "p1", "p2", "p3", "p4", "g1", whole=True), home, "Game")
    picture = tmp_path / "mine.ftex"
    picture.write_bytes(mine)
    staging.add(7, "Alfa", "p2", picture)
    staging.add_kit(7, "Alfa", "p3", {"a.ftex": mine}, "a.ftex", "a pack: Alfa")
    staging.add_removal(7, "Alfa", "p4")
    accept.leave_out(staging, 7, "Alfa", "p1")
    assert staged(staging) == [
        ("g1", "Fantasy kits #1: Alfa"),
        ("p2", str(picture)),
        ("p3", "a pack: Alfa"),
        ("p4", ""),
    ]
    p2 = staging.for_team(7)["p2"]
    assert staging.texture_path(p2).read_bytes() == mine and not (staging.path(p2) / install.MARK).exists()
