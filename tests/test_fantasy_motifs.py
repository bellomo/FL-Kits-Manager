import numpy as np
from fake_cloth import team, wear

from flkm.fantasy import motifs
from flkm.fantasy.tables import table


def test_every_motif_draws_something(tmp_path, monkeypatch):
    wear(monkeypatch)
    t = team(tmp_path)
    for name, f in [*motifs.CITY.items(), *motifs.OLD.items()]:
        for seed in range(6):
            m = np.asarray(f(t, np.random.default_rng(seed)), float)
            assert np.isfinite(m).all() and 0.005 < np.clip(m, 0, 1).mean() < 0.95, name


def test_every_motif_a_town_can_get_exists():
    from flkm.fantasy.prints import PRINTS

    brands = table("brands")
    kinds = (
        set(brands["sights"]) | {k for _, k in brands["club_names"]} | set(" ".join(brands["land"].values()).split())
    )
    assert kinds <= set(motifs.CITY) | set(PRINTS)
