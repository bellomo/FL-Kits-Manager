"""Which of the game's kit models a kit is worn on, from its config.txt, and their meshes.

    Collar=N       -> uniform/nocloth/collar_<NNN>.fmdl (the collar)
    ShortsModel=N  -> uniform/cloth/pants_<NNN>.fmdl (the shorts)
    TightKit=1     -> the tight shirt and sleeves (shirt_out_tight, sleeve_short_tight_001, sleeve_long_tight_001)

A kit without config.txt (the game's own kits) or a model the game does not have gets the usual one (collar 1, shorts 1,
not tight). LongSleevesType (62, 187...) is not a model number: the long sleeves are always sleeve_long_001. The
meshes are named by their role, the usual model's name (shirt_out, sleeve_short_001, ...), whatever model they come
from, so the pixel mapping and the mannequin treat them alike.
"""

import re
from pathlib import Path
from typing import NamedTuple

from flkm.game import fmdl
from flkm.game.cpk import CpkError

NOCLOTH = "Asset/model/character/uniform/nocloth/#Win/"
CLOTH = "Asset/model/character/uniform/cloth/#Win/"
SOCKS = "Asset/model/character/#Win/common_package_fpk/Assets/pes16/model/character/common/socks_long.fmdl"
SHIRT, SLEEVE, LONG_SLEEVE, COLLAR = "shirt_out", "sleeve_short_001", "sleeve_long_001", "collar_001"
SHORTS, SOCKS_PART = "pants_001", "socks_long"
ROLES = (SHIRT, SLEEVE, LONG_SLEEVE, COLLAR, SHORTS, SOCKS_PART)
_KEY = re.compile(r"^\s*(Collar|ShortsModel|TightKit)[ \t]*=[ \t]*(\d+)[ \t]*(?:;.*)?\r?$", re.MULTILINE)


class KitModels(NamedTuple):
    collar: int = 1
    shorts: int = 1
    tight: bool = False

    def paths(self) -> dict[str, list[str]]:
        """role -> the game paths to try, the kit's own model first"""
        t = "_tight" if self.tight else ""
        return {
            SHIRT: [f"{NOCLOTH}shirt_out{t}.fmdl", f"{NOCLOTH}shirt_out.fmdl"],
            SLEEVE: [f"{NOCLOTH}sleeve_short{t}_001.fmdl", f"{NOCLOTH}{SLEEVE}.fmdl"],
            LONG_SLEEVE: [f"{NOCLOTH}sleeve_long{t}_001.fmdl", f"{NOCLOTH}{LONG_SLEEVE}.fmdl"],
            COLLAR: [f"{NOCLOTH}collar_{self.collar:03d}.fmdl", f"{NOCLOTH}{COLLAR}.fmdl"],
            SHORTS: [f"{CLOTH}pants_{self.shorts:03d}.fmdl", f"{CLOTH}{SHORTS}.fmdl"],
            SOCKS_PART: [SOCKS],
        }

    def describe(self) -> str:
        """e.g. "collar 40, shorts 1, tight" """
        return f"collar {self.collar}, shorts {self.shorts}" + (", tight" if self.tight else "")


def from_config(text: str) -> KitModels:
    """the models a config.txt chooses (0 or a missing key: the usual model)"""
    values = {k: int(v) for k, v in _KEY.findall(text)}
    return KitModels(values.get("Collar") or 1, values.get("ShortsModel") or 1, values.get("TightKit", 0) == 1)


def of_kit(kit) -> KitModels:
    """the models of a kit of the game (kits.Kit): from the config.txt beside its texture (a kitserver kit), else the
    usual ones"""
    file = getattr(kit, "file", None)  # kits.Kit; None: no kit, or one without a file of its own
    if file is None:
        return KitModels()
    config = Path(file).parent / "config.txt"
    try:
        return from_config(config.read_text(encoding="utf-8-sig", errors="replace"))
    except OSError:
        return KitModels()


_cache: dict = {}  # (game folder, models) -> {role: meshes} of the roles found


def meshes(game, models: KitModels = KitModels(), roles=ROLES) -> dict[str, list[fmdl.Mesh]] | None:
    """role -> the meshes of the kit's models in the game (GameFiles), each from the first path found that can be
    read; None when one of the roles asked has none. Read once per game folder and models."""
    key = (Path(game.game_dir), models)
    if key not in _cache:
        _cache[key] = _load(game, models)
    found = _cache[key]
    return None if any(r not in found for r in roles) else {r: found[r] for r in roles}


def _load(game, models: KitModels):
    out = {}
    for role, paths in models.paths().items():
        for path in paths:
            found = game.find(path)
            if found is None:
                continue
            try:
                out[role] = fmdl.meshes(found.read(), role)
                break
            except (fmdl.FmdlError, CpkError, OSError):
                continue
    return out
