import numpy as np
from fake_real import NAVY, RED, WHITE, kit, plain, shirt, striped, team
from PIL import Image

from flkm.fantasy import scan
from flkm.game import kitmap, kits


class Inline:
    map = staticmethod(map)


def flat(colour=RED, size=2048, dot=None):
    im = plain(colour).resize((size, size))
    if dot:
        im.paste(dot, (1100, 1130, 1190, 1190))
    return im


def looks(tmp_path, im, name="x"):
    kit(tmp_path / name, 1, "p1", im)
    return scan.looks_generic(kits.folder_kits(1, tmp_path / name, "")[0])


def test_flat_cloth_with_only_a_crest_is_generic(tmp_path):
    assert looks(tmp_path, flat(dot=WHITE)) == "P"


def test_a_fan_packs_generator(tmp_path):
    im = shirt(back=None)
    assert looks(tmp_path, im) == "F"
    r = np.random.default_rng(0)
    crowded = flat(dot=WHITE)
    crowded.paste(Image.fromarray(r.integers(0, 255, (200, 200, 3), np.uint8)), (1500, 1500))  # a larger file
    assert looks(tmp_path, crowded, "y") == "F"


def test_real_cloth_is_not_generic(tmp_path):
    r = np.random.default_rng(0)
    big = Image.fromarray(r.integers(0, 255, (2048, 2048, 3), np.uint8))
    assert looks(tmp_path, big) is None
    assert looks(tmp_path, striped(RED, NAVY, 4), "y") is None  # small, yet not flat
    many = flat()
    for i, c in enumerate(("#102030", "#40a040", "#a0a0f0", "#f0a020", "#20f0f0", "#909090")):
        many.paste(c, (700 + 60 * i, 1080, 750 + 60 * i, 1990))
    assert looks(tmp_path, many, "z") is None


def test_a_file_that_is_no_texture(tmp_path):
    kit(tmp_path / "x", 1, "p1", flat(size=64))
    (tmp_path / "x" / "p1" / "u1p1.ftex").write_bytes(b"broken")
    assert scan.looks_generic(kits.folder_kits(1, tmp_path / "x", "")[0]) is None


def test_few_colours_are_all_of_a_front():
    front = np.zeros((310, 335, 3), np.float32)
    assert scan._three_colours(front) == 1
    front[100:, :100], front[100:, 100:200] = 90, 180
    assert scan._three_colours(front) == 1


def test_the_teams_with_generic_shirts(tmp_path, monkeypatch):
    fixes = {"real_shirts": {"5": ["p1"]}, "generic_shirts": {"6": {"p2": "F"}}}
    monkeypatch.setattr(scan, "table", lambda name: fixes)
    k = tmp_path / "kits"
    drawn = team(k / "_FL26Megapack" / "L" / "Drawn", 1, p1=flat(size=256), g1=flat(NAVY, 256))
    (drawn / "kitmaker.txt").write_text("made")
    team(k / "made" / "M", 2, p1=flat(WHITE, 256), g1=flat(WHITE, 256))
    team(k / "copy", 3, p1=flat(size=256), p2=shirt(back=None))  # p1: the drawn file; no goalkeeper
    noise = np.random.default_rng(0).integers(0, 255, (512, 512, 3), np.uint8)
    team(k / "real", 4, p1=Image.fromarray(noise), g1=Image.fromarray(noise))
    team(k / "looks", 5, p1=flat(dot=WHITE), g1=Image.fromarray(noise))
    team(k / "said", 6, p1=Image.fromarray(noise), g1=Image.fromarray(noise))
    (k / "spaced" / "p1").mkdir(parents=True)
    lines = '1, "_FL26Megapack\\L\\Drawn" # FL26 Mod Studio: L/1 made\n2, "made\\M" # FL26 Mod Studio: L/2 made\n'
    lines += '3, "copy"\n4, "real"\n5, "looks"\n6, "said"\n7, "spaced"\n8, "nowhere"\n'
    got = scan.scan(kitmap.parse(lines, k), Inline)
    assert got == {
        1: {"p1": "S", "g1": "S"},
        2: {"p1": "S", "g1": "S"},
        3: {"p1": "S", "p2": "F", "g1": "M"},
        6: {"p2": "F"},
    }
