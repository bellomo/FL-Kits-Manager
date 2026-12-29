"""Many shirts drawn at once, each with its own collar."""

import struct
import zlib
from types import SimpleNamespace

import pytest
from PIL import Image

from conftest import build_ftex, dxt1_block
from flkm.fantasy import cloth
from flkm.game.kits import Kit
from flkm.photokit import fm
from flkm.posters import shirt, shirts


def parameters(rows) -> bytes:
    """a tiny UniformParameter.bin: name -> collar"""
    records, names = b"", b""
    start = 8
    data_at = start + 12 * len(rows)
    names_at = data_at + 32 * len(rows)
    table = b""
    for i, (name, collar) in enumerate(rows):
        table += struct.pack("<III", data_at + 32 * i, 32, names_at + len(names))
        records += bytes(20) + bytes([collar]) + bytes(11)
        names += name.encode() + b"\0" * 8
    return (
        b"\x00\x01\x01WESYS" + bytes(8) + zlib.compress(struct.pack("<II", len(rows), start) + table + records + names)
    )


def files(data=None):
    found = SimpleNamespace(read=lambda: data) if data else None
    return SimpleNamespace(find=lambda path: found if path == shirts.PARAMETERS else None)


def test_the_collars_of_the_game_s_own_kits():
    rows = [("12_DEF_1st.bin", 5), ("12_DEF_1st_realUni.bin", 7), ("12_DEF_1st.bin", 9), ("12_DEF_2nd.bin", 3)]
    assert shirts.game_collars(files(parameters([*rows, ("other.bin", 4)]))) == {(12, "p1"): 7, (12, "p2"): 3}
    assert shirts.game_collars(files()) == {}


@pytest.mark.parametrize("text, collar", [("Collar = 23 ; polo\n", 23), ("Collar=0\n", 1), ("Name=1\n", 1), (None, 1)])
def test_the_collar_of_a_kitserver_kit(tmp_path, text, collar):
    if text:
        (tmp_path / "config.txt").write_text(text, encoding="utf-8")
    assert shirts.collar_of(Kit(1, "p1", "", file=tmp_path / "u1p1.ftex"), {(1, "p1"): 9}) == collar


def test_the_collar_of_a_game_kit():
    assert shirts.collar_of(Kit(1, "p1", ""), {(1, "p1"): 9}) == 9
    assert shirts.collar_of(Kit(1, "p2", ""), {(1, "p1"): 9}) == 1


@pytest.fixture
def drawn(monkeypatch):
    """the collars measured and the shirts drawn, without a game"""
    seen = {"ready": 0, "measured": [], "drawn": []}

    def measured(files, collars, run):
        seen["measured"].append(collars)
        return {c: 1 if c == 77 else c for c in collars}

    def draw(texture, collar):
        seen["drawn"].append((texture.size, collar))
        return texture.convert("RGBA").crop((0, 0, 1024, 2048))

    monkeypatch.setattr(cloth, "ready", lambda *a: seen.update(ready=seen["ready"] + 1))
    monkeypatch.setattr(shirt, "measured", measured)
    monkeypatch.setattr(shirt, "shirt", draw)
    return seen


def test_kits_of_files_and_of_the_game_are_drawn(tmp_path, drawn):
    data = build_ftex(2, 8, 8, [dxt1_block(0xF800) * 4])
    (tmp_path / "u1p1.ftex").write_bytes(data)
    (tmp_path / "config.txt").write_text("Collar = 77\n", encoding="utf-8")
    kits = [
        Kit(1, "p1", "", file=tmp_path / "u1p1.ftex"),
        Kit(2, "p1", "", found=SimpleNamespace(read=lambda: data)),
    ]
    with shirts.Shirts(files(parameters([("2_DEF_1st.bin", 5)]))) as s:
        made = s.make(kits, 200)
    assert drawn["ready"] == 1 and drawn["measured"] == [[77, 5]]
    assert drawn["drawn"] == [((fm.TEXELS, fm.TEXELS), 1), ((fm.TEXELS, fm.TEXELS), 5)]
    assert [im.size for im in made] == [(100, 200)] * 2 and made[0].getpixel((50, 100))[0] > 200


def test_turned_shirts_come_from_the_other_view(monkeypatch, drawn):
    data = build_ftex(2, 8, 8, [dxt1_block(0xF800) * 4])
    monkeypatch.setattr(shirts.turned, "measured", lambda files, collars, run, angle, wear: dict.fromkeys(collars, 3))
    monkeypatch.setattr(shirts.turned, "shirt", lambda im, collar, angle, wear: Image.new("RGBA", (10 * collar, 60)))
    with shirts.Shirts(files(), view=shirts.View(turned=True)) as s:
        made = s.make([Kit(2, "p1", "", found=SimpleNamespace(read=lambda: data))], 120)
    assert [im.size for im in made] == [(60, 120)] and drawn["measured"] == []


VIEWS = [  # view -> (the angle, what is worn) of each picture; None: the straight shirt of shirt.py
    (shirts.View(), [None]),
    (shirts.View(turned=True), [(-31, "shirt")]),
    (shirts.View("shirt", ("back",)), [(180, "shirt")]),
    (shirts.View("shirt", ("front", "back")), [None, (180, "shirt")]),
    (shirts.View("shorts"), [(0, "shorts")]),
    (shirts.View("socks", ("front", "back"), True), [(-31, "socks"), (-149, "socks")]),
]


@pytest.mark.parametrize("view, expected", VIEWS)
def test_what_each_view_draws(monkeypatch, drawn, view, expected):
    data, asked = build_ftex(2, 8, 8, [dxt1_block(0xF800) * 4]), []

    def measured(files, collars, run, angle, wear):
        asked.append((angle, wear))
        return {c: c for c in collars}

    def draw(texture, collar, angle, wear):
        assert (angle, wear) in expected
        return Image.new("RGBA", (30, 60), (0, 0, 200 if angle in (180, -149) else 0, 255))

    monkeypatch.setattr(shirts.turned, "measured", measured)
    monkeypatch.setattr(shirts.turned, "shirt", draw)
    with shirts.Shirts(files(), view=view) as s:
        (made,) = s.make([Kit(2, "p1", "", found=SimpleNamespace(read=lambda: data))], 120)
    assert asked == [e for e in expected if e] and len(drawn["drawn"]) == expected.count(None)
    assert made.height == 120
    if view.sides == ("front", "back"):  # the front on the left, the back beside it, apart
        assert 0 in [made.getpixel((x, 60))[3] for x in range(made.width)]
        assert made.width > 120 and made.getpixel((made.width - 5, 60))[2] > 150 > made.getpixel((5, 60))[2]


def test_the_name_of_a_view():
    names = [v.name for v, _ in VIEWS]
    assert names == [
        "",
        " - turned",
        " - back",
        " - front and back",
        " - with shorts",
        " - with shorts and socks, front and back, turned",
    ]
    assert [v.fan for v, _ in VIEWS] == [True, True, True, False, False, False]


def test_a_texture_of_the_right_size_is_not_resized(monkeypatch, drawn):
    whole = Image.new("RGB", (fm.TEXELS, fm.TEXELS))
    monkeypatch.setattr(shirts.ftex, "parse", lambda data: None)
    monkeypatch.setattr(shirts.ftex, "to_image", lambda tex, opaque: whole)
    monkeypatch.setattr(whole, "resize", None)
    assert shirts.draw((b"", 1, 100, [shirts.shirt.shirt])).size == (50, 100)


def test_more_processes_are_closed_at_the_end(monkeypatch, drawn):
    calls = []

    class Pool:
        def __init__(self, jobs, initializer):
            calls.append(jobs)

        def map(self, work, jobs):
            calls.append(len(jobs))
            return map(work, jobs)

        def shutdown(self, cancel_futures):
            calls.append("closed")

    monkeypatch.setattr(shirts, "ProcessPoolExecutor", Pool)
    with shirts.Shirts(files(), 4) as s:
        assert s.make([], 100) == []
    assert calls == [4, 0, "closed"]
