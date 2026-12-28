import numpy as np
import pytest
from fake_cloth import points, wear

from flkm.fantasy import FantasyError, cloth
from flkm.photokit import models, uvraster


@pytest.fixture
def bare(monkeypatch):
    for n in cloth.NAMES:
        monkeypatch.delitem(cloth.__dict__, n, raising=False)


def test_nothing_is_known_before_it_is_measured(bare):
    with pytest.raises(FantasyError, match="not measured"):
        cloth.X
    with pytest.raises(AttributeError):
        cloth.nothing_of_the_kind


def test_the_first_time_needs_the_game(bare, home):
    with pytest.raises(FantasyError, match="--game"):
        cloth.ready()


def test_measured_once_from_the_models_and_then_kept(bare, home, monkeypatch):
    pos, used, _ = points()
    asked = []

    def meshes(game, kit=models.KitModels()):
        asked.append(kit)
        return {models.COLLAR: ["collar"], models.SHIRT: ["shirt"]}

    monkeypatch.setattr(models, "meshes", meshes)
    monkeypatch.setattr(uvraster, "texel_positions", lambda ms: (pos.copy(), used.astype(np.int8)))
    file = cloth.ready("the game")
    assert file == home / "fantasy" / "cloth.npz" and file.is_file()
    assert len(asked) == 1 + sum(map(len, cloth.COLLAR_MODELS.values()))
    assert not cloth.COLLARS[5 + 1][:1800].any() and cloth.COLLARS[6][1800:, 100].all()  # only the strip at the foot
    assert cloth.ready() == file and len(asked) == 16  # the file is enough now
    assert cloth.DENSITY == pytest.approx(cloth.PX, rel=0.05)
    for n in cloth.NAMES:
        monkeypatch.delitem(cloth.__dict__, n)


def test_a_game_without_the_models(monkeypatch):
    monkeypatch.setattr(models, "meshes", lambda game, kit=None: None)
    with pytest.raises(FantasyError, match="models"):
        cloth.measure("game")


def test_unused_texels_take_the_nearest_point_and_lost_scraps_the_bodys():
    pos = np.zeros((6, 4, 3), np.float32)
    pos[..., 1] = np.arange(6)[:, None]
    used = np.ones((6, 4), bool)
    used[0, 0] = False
    pos[0, 0] = 99
    pos[3, 1] = (0.5, 50, 0)  # a scrap of the front far out under the arm
    pos[:, 2, 0] = 0.5  # a column with nothing good to take from
    body = lower = np.ones((6, 4), bool)
    out = cloth._mended(pos, used, body, lower)
    assert out[0, 0].tolist() in ([0, 0, 0], [0, 1, 0])
    assert out[3, 1].tolist() == [0, 3, 0]
    assert out[3, 2, 0] == 0.5


def test_front_back_and_sides(monkeypatch):
    wear(monkeypatch)
    assert (cloth.Z[cloth.FRONT] >= 0).all() and (cloth.Z[cloth.BACK] <= 0).all()
    assert not (cloth.FRONT & cloth.BACK).any() and not (cloth.BODY & cloth.SLEEVE).any()
    assert set(cloth.SIDES) == {"gusset", "curve", "flare", "straight"}
    assert (cloth.REL[cloth.SIDES["straight"]] > 0.8).all()


def test_a_level_line_is_straight_on_the_cloth_as_on_the_textures_of_real_kits(monkeypatch):
    pos, used, collars = points()
    pos[..., 1] += 0.4 * pos[..., 0] ** 2  # the cloth climbs towards the sides of the body
    for name in cloth.NAMES:
        monkeypatch.setitem(cloth.__dict__, name, None)
    cloth.use(pos, used, collars)
    for row in (300, 1300, 1600):
        v = cloth.V[row][cloth.BODY[row]]
        assert np.ptp(v) < 1e-5 and v[0] == pytest.approx(cloth.Y[row, 1024], abs=1e-3)
    assert np.ptp(cloth.Y[1300][cloth.BODY[1300]]) > 0.01


def test_the_flat_point_is_straight_on_the_body_and_the_bodys_own_on_the_sleeves(monkeypatch):
    pos, used, collars = points()
    pos[..., 0] *= 0.8  # the body turns away at the sides
    for name in cloth.NAMES:
        monkeypatch.setitem(cloth.__dict__, name, None)
    cloth.use(pos, used, collars)
    assert np.array_equal(cloth.FX[cloth.BODY], cloth.U[cloth.BODY])
    assert np.array_equal(cloth.FY[cloth.BODY], cloth.V[cloth.BODY])
    assert np.array_equal(cloth.FX[cloth.SLEEVE], cloth.X[cloth.SLEEVE])
    assert np.array_equal(cloth.FY[cloth.SLEEVE], cloth.Y[cloth.SLEEVE])
    assert np.array_equal(cloth.FAX, np.abs(cloth.FX))
