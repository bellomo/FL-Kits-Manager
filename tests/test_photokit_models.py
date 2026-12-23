"""Which of the game's kit models a kit is worn on (its config.txt), and their meshes."""

from pathlib import Path

from conftest import build_fmdl
from flkm.game.files import GameFiles
from flkm.game.kits import Kit
from flkm.photokit import models

QUAD = {"pos": [[0, 0, 0], [1, 0, 0], [1, 1, 0]], "uv": [[0, 1], [1, 1], [1, 0]], "faces": [[0, 1, 2]]}
CONFIG = """; shirt parameters
ShortSleevesModel=1
ShirtModel=144
Collar=40
TightKit=1
LongSleevesType=187

; shorts parameters
ShortsModel=14
KitFile=u5009p1
"""


def test_from_config():
    assert models.from_config(CONFIG) == models.KitModels(collar=40, shorts=14, tight=True)
    assert models.from_config("Collar=0\nShortsModel=0\nTightKit=0\n") == models.KitModels()
    assert models.from_config("") == models.KitModels()
    assert models.from_config("Collar = 2\n  ShortsModel=x\n") == models.KitModels(collar=2)


def test_from_config_with_a_comment_after_the_value():
    text = "Collar=2      ; 1 to 130\nTightKit=1 ; 0=Off, 1=On\nShortsModel=14;1 to 16\nWinterCollar=9 ; 1 to 130\n"
    assert models.from_config(text) == models.KitModels(collar=2, shorts=14, tight=True)
    assert models.from_config(text.replace("\n", "\r\n")) == models.KitModels(collar=2, shorts=14, tight=True)
    assert models.from_config("; Collar=5\nCollar= ; 1 to 130\n") == models.KitModels()  # no value of its own


def test_paths_the_kits_own_model_first():
    p = models.KitModels(collar=40, shorts=14, tight=True).paths()
    assert p[models.COLLAR] == [models.NOCLOTH + "collar_040.fmdl", models.NOCLOTH + "collar_001.fmdl"]
    assert p[models.SHORTS] == [models.CLOTH + "pants_014.fmdl", models.CLOTH + "pants_001.fmdl"]
    assert p[models.SHIRT][0].endswith("/shirt_out_tight.fmdl")
    assert p[models.SLEEVE][0].endswith("/sleeve_short_tight_001.fmdl")
    assert p[models.LONG_SLEEVE][0].endswith("/sleeve_long_tight_001.fmdl")
    assert p[models.SOCKS_PART] == [models.SOCKS]
    assert models.KitModels().paths()[models.SHIRT][0].endswith("/shirt_out.fmdl")


def test_describe():
    assert models.KitModels(40, 14, True).describe() == "collar 40, shorts 14, tight"
    assert models.KitModels().describe() == "collar 1, shorts 1"


def test_of_kit(tmp_path):
    folder = tmp_path / "p1"
    folder.mkdir()
    (folder / "u5009p1.ftex").write_bytes(b"x")
    kit = Kit(5009, "p1", "kitserver: x", file=folder / "u5009p1.ftex")
    assert models.of_kit(kit) == models.KitModels()  # no config.txt
    (folder / "config.txt").write_text("﻿Collar=66\n", encoding="utf-8")
    assert models.of_kit(kit) == models.KitModels(collar=66)
    assert models.of_kit(Kit(5009, "p1", "dt35_g4.cpk")) == models.KitModels()  # the game's own kit
    assert models.of_kit(None) == models.KitModels()


def game_with(game: Path, make_cpk, files: dict) -> GameFiles:
    (game / "Data").mkdir(exist_ok=True)
    make_cpk("game/Data/dt35_g4.cpk", files)
    return GameFiles(game)


def usual_files(broken=()):
    return {
        paths[0]: (b"FMDL broken" if role in broken else build_fmdl([QUAD]))
        for role, paths in models.KitModels().paths().items()
    }


def test_meshes_of_the_kits_models_named_by_role(game, make_cpk):
    files = usual_files()
    files[models.NOCLOTH + "collar_040.fmdl"] = build_fmdl([QUAD, QUAD])
    gf = game_with(game, make_cpk, files)
    m = models.meshes(gf, models.KitModels(collar=40, shorts=14))
    assert set(m) == set(models.ROLES)
    assert len(m[models.COLLAR]) == 2 and all(x.part == models.COLLAR for x in m[models.COLLAR])  # collar 40
    assert len(m[models.SHORTS]) == 1  # no shorts 14 in the game: the usual ones
    assert models.meshes(gf, models.KitModels(collar=40, shorts=14)) == m  # read once
    only = models.meshes(gf, models.KitModels(), (models.SHORTS,))
    assert list(only) == [models.SHORTS]


def test_meshes_a_broken_model_falls_back_or_is_missing(game, make_cpk):
    files = usual_files(broken=(models.SOCKS_PART,))
    files[models.NOCLOTH + "collar_040.fmdl"] = b"FMDL broken"
    gf = game_with(game, make_cpk, files)
    m = models.meshes(gf, models.KitModels(collar=40), (models.COLLAR,))
    assert len(m[models.COLLAR]) == 1  # the usual collar
    assert models.meshes(gf, models.KitModels(collar=40)) is None  # no socks
