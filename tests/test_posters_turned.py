"""A shirt turned towards its left sleeve, on a made-up box of a body (no game data)."""

from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from fake_shirt import FRONT, HALF, HEM, TOP, mesh, quad_uv
from flkm import mannequin
from flkm.photokit import fm
from flkm.posters import turned

RED, GREEN, BLUE, YELLOW, PINK = (220, 0, 0), (0, 220, 0), (0, 0, 220), (220, 220, 0), (220, 0, 220)


def texture():
    """five strips: the front, the left arm's side, the right arm's, the back, the shorts"""
    im = Image.new("RGB", (fm.TEXELS, fm.TEXELS))
    for i, colour in enumerate((RED, GREEN, BLUE, YELLOW, PINK)):
        im.paste(colour, (400 * i, 0, 400 * i + 400, fm.TEXELS))
    return im


def body(files, models):
    def strip(i):
        return quad_uv((400 * i + 100) / fm.TEXELS, (400 * i + 300) / fm.TEXELS, 0.2, 0.8)

    def side(x):
        return [[x, TOP, FRONT], [x, TOP, -FRONT], [x, HEM, -FRONT], [x, HEM, FRONT]]

    def flat(z, top=TOP, hem=HEM):
        return [[-HALF, top, z], [HALF, top, z], [HALF, hem, z], [-HALF, hem, z]]

    return [
        mesh("shirt_out", flat(FRONT), strip(0), [0, 0, 1]),
        mesh("sleeve_short_001", side(HALF), strip(1), [1, 0, 0]),
        mesh("sleeve_short_001", side(-HALF), strip(2), [-1, 0, 0]),
        mesh("shirt_out", flat(-FRONT), strip(3), [0, 0, -1]),
        mesh("pants_001", flat(FRONT, HEM, 0.5), strip(4), [0, 0, 1]),
        mesh("socks_long", flat(FRONT, 0.5, 0.1), strip(4), [0, 0, 1]),
    ]


@pytest.fixture
def files(monkeypatch, home):
    monkeypatch.setattr(mannequin, "load", body)
    monkeypatch.setattr(turned, "N", 200)
    turned._view.cache_clear()
    yield SimpleNamespace(find=lambda path: path.endswith(("collar_001.fmdl", "collar_012.fmdl")))
    turned._view.cache_clear()


def test_the_front_and_the_left_sleeve_are_seen_and_not_the_shorts(files):
    turned.measured(files, [1])
    picture = turned.shirt(texture(), 1)
    a = np.asarray(picture).astype(int)
    solid = a[..., 3] > 0

    def where(colour):
        on = np.array(colour) > 0
        return solid & (a[..., :3][..., on].min(-1) > 40) & (a[..., :3][..., ~on].max(-1) < 40)

    front, left, right, back, shorts = map(where, (RED, GREEN, BLUE, YELLOW, PINK))
    assert front.sum() > 2 * left.sum() > 0 == shorts.sum()
    assert np.nonzero(left)[1].min() > np.median(np.nonzero(front)[1])  # the wearer's left is on the right
    # from a little above: only the inside of the back and of the other side, through the neck, in the shade
    for inside in (back, right):
        assert inside.sum() and np.nonzero(inside)[0].max() < picture.height / 4
        assert a[inside][:, :3].max() < a[front][:, :3].max() - 40


def test_the_back_is_seen_from_behind_and_the_lower_parts_when_asked(files):
    def seen(**view):
        turned.measured(files, [1], **view)
        a = np.asarray(turned.shirt(texture(), 1, **view)).astype(int)
        lit = (a[..., 3] > 0) & (a[..., :3].max(-1) > 80)
        found = {}
        for name, c in (("front", RED), ("left", GREEN), ("back", YELLOW), ("lower", PINK)):
            on = np.array(c) > 0
            found[name] = (lit & (a[..., :3][..., on].min(-1) > 80) & (a[..., :3][..., ~on].max(-1) < 60)).sum()
        return found, a.shape[1] / a.shape[0]

    front, back, turned_back = (seen(angle=a)[0] for a in (0, 180, -149))
    # of the other side only its inside, through the neck, from a little above
    assert front["front"] > 4 * front["back"] and back["back"] > 4 * back["front"]
    assert front["lower"] == back["lower"] == 0
    assert turned_back["back"] > turned_back["left"] > 0 and turned_back["back"] > 4 * turned_back["front"]
    whole, short, shirt = (seen(angle=0, wear=w) for w in ("socks", "shorts", "shirt"))
    assert whole[0]["lower"] > 0 < short[0]["lower"] and shirt[1] > short[1] > whole[1]


def test_a_smaller_picture_shows_the_same(files):
    turned.measured(files, [1])
    whole, half = turned.shirt(texture(), 1), turned.shirt(texture().resize((fm.TEXELS // 2,) * 2), 1, step=2)
    assert abs(half.width - whole.width / 2) <= 1 and abs(half.height - whole.height / 2) <= 1
    a, b = (np.asarray(im.resize((40, 60), Image.BOX).convert("RGB")).astype(int) for im in (whole, half))
    assert np.abs(a - b).mean() < 8


def test_each_collar_is_measured_once(files, home):
    asked = []

    def run(work, jobs):
        asked.extend(j[1] for j in jobs)
        return map(work, jobs)

    assert turned.measured(files, [12, 77], run) == {1: 1, 12: 12, 77: 1}  # 77: the game does not have it
    assert turned.measured(files, [12], run) == {1: 1, 12: 12} and sorted(asked) == [1, 12]
    assert len(list((home / "collars").iterdir())) == 2
