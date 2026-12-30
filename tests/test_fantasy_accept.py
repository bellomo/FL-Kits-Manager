"""The fantasy kits kept go among the changes that wait for Deploy; the game then knows them for invented ones."""

from fake_fantasy import make

from conftest import build_ftex, dxt5_block
from flkm import catalog, deploy, status
from flkm.fantasy import accept, install, job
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
    assert accept.stage(staging, whole) == 5 and accept.stage(staging, part) == 3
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
        assert (folder / install.MARK).read_text(encoding="utf-8") == install.NOTICE
    assert status.of_team(cat, cat.get(101)) == ("fantasy", ())
    assert status.of_team(cat, cat.get(102)) == ("app", ("g1", "g2", "p3"))
    posters = sources.Game(cat)
    assert [k.slot for k in cat.kits(102) if posters.invented(cat.get(102), k)] == ["p3", "g1", "g2"]
