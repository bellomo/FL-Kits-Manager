"""The cloth's grain: scans of real knit, mesh, pique and rib (data/fabrics, CC0) at their real size, by zone, and the
maker's taping on the shoulders and sleeves."""

import functools
from pathlib import Path

import numpy as np
from PIL import Image

from flkm.fantasy import cloth as C

FABRICS = Path(__file__).parent / "data" / "fabrics"
SIZE = {"knit": 0.265, "mesh": 0.10, "pique": 0.28, "rib": 0.264}  # metres each scan covers
AMP = {"knit": 0.035, "mesh": 0.075, "pique": 0.06, "rib": 0.06}  # how much it shows: the game shades its cloth too
LAYOUTS = {"modern": 4, "modern_back": 2, "pique": 1.5, "knit": 1}  # how often each one is drawn


@functools.lru_cache(maxsize=8)
def _tile(name: str, px: int) -> np.ndarray:
    with Image.open(FABRICS / f"{name}.png") as im:
        t = np.asarray(im.convert("L").resize((px, px), Image.LANCZOS), np.float32)
    t = (t - 127.5) / 127.5
    return np.tile(t, (2048 // px + 1, 2048 // px + 1))[:2048, :2048]


def grain(name: str) -> np.ndarray:
    """the scan tiled over the whole texture, -1..1"""
    return _tile(name, max(16, round(SIZE[name] * C.DENSITY)))


def mesh_zone(layout: str) -> np.ndarray:
    """where the mesh panels go: real kits have them on the sides and on the upper back"""
    if layout not in ("modern", "modern_back"):
        return np.zeros_like(C.BODY)
    back = (C.Y > 1.38) & (C.AX < 0.13) if layout == "modern" else C.AX < 0.05
    return C.BODY & (((C.AX > 0.125) & (C.Y < 1.47)) | ((C.Z < 0) & back))


def apply(img: np.ndarray, layout: str) -> np.ndarray:
    """knit (or pique) on the shirt, mesh panels by layout, ribbing on collar, cuffs and socks"""
    main, zone = "pique" if layout == "pique" else "knit", C.ZONE
    mesh, rib = mesh_zone(layout), zone["collar"] | zone["cuff"] | zone["socks"]
    detail = np.zeros(img.shape[:2], np.float32)
    shirt = C.SHIRT & ~mesh
    detail[shirt] = AMP[main] * grain(main)[shirt]
    detail[mesh] = AMP["mesh"] * grain("mesh")[mesh] - 0.015  # the holes show darker
    detail[rib] = AMP["rib"] * grain("rib")[rib]
    detail[zone["shorts"]] = AMP["knit"] * grain("knit")[zone["shorts"]]
    d, on = detail[..., None], (C.SHIRT | rib | zone["shorts"])[..., None]
    return np.where(on, img * (1 + d) + d * 90 * (1 - img / 255), img)  # shows on dark cloth too


def taping(style: str, img: np.ndarray, colour, ridge=None) -> None:
    """the maker's own tape: stripes3 (three stripes down the arms), tape, chevrons, diamonds, side; else nothing;
    ridge: the arms' ridge, when it is not the cloth's own (remotif.py)"""
    ridge = C.Z - (C.ZMID if ridge is None else ridge)
    arm = C.SHIRT & C.SHOULDER
    if style == "stripes3":
        for k in (-1, 0, 1):
            img[arm & (np.abs(ridge - k * 0.016) < 0.0045)] = colour
    elif style == "tape":
        img[arm & (np.abs(ridge) < 0.009)] = colour
        img[arm & (np.abs(np.abs(ridge) - 0.012) < 0.0018)] = colour
    elif style == "chevrons":
        d = (C.AX - 0.30) - 0.9 * np.abs(ridge)
        img[C.SLEEVE & ((np.abs(d) < 0.005) | (np.abs(d - 0.022) < 0.005))] = colour
    elif style == "diamonds":
        u = (C.AX % 0.03) - 0.015
        img[arm & (np.abs(u) + 1.4 * np.abs(ridge) < 0.011)] = colour
    elif style == "side":
        img[C.BODY & (np.abs(C.Z - 0.05) < 0.010) & (C.AX > 0.12) & (C.Y < 1.42)] = colour
