"""The cloth the fantasy kits are painted on: where each texel of the game's kit texture lies on the body.

Stripes, sashes and prints are computed on the 3D point of every texel, so they run on from the front to the back and
the sleeves. The points come from the game's own kit models (photokit/uvraster.py), measured once and kept in a file
(<app data>/fantasy/cloth.npz): they are game data, never in the repository.

`ready(game)` measures or loads them; then this module has, as arrays of the texture's size (2048):
  X, Y, Z   the point (metres; X across, Y up, Z to the front)
  U, V      the same on the flat cloth: rows and columns stay straight and even, as in the textures of real kits;
            on the sleeves U runs across the arm and V along it
  FX, FY    U and V on the body, X and Y on the sleeves: for designs that go from one to the other; FAX = abs(FX)
  XS, YS    the texel's column and row                             AX     abs(X)
  ZONE      {zone: mask} (photokit/texture.py)                     SHIRT, BODY, SLEEVE, FRONT, BACK, LOWER, RAGLAN
  REL       across the body: 0 in the middle, 1 at the side seam   RAG_D  above 0: the raglan part of the body
  SIDES     panels under the arms, by shape                        SHOULDER, ZMID  the shoulders' upper half, its ridge
  COLLARS   {collar model: mask of its texels}                     DENSITY  texels per metre on the body
"""

import contextlib
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

from flkm import settings
from flkm.fantasy import FantasyError
from flkm.photokit import models, texture, uvraster

PX = 1279.0  # texels per metre along the flat cloth
COLLAR_MODELS = {"crew": [1, 12, 37, 45, 56], "v": [2, 23, 49, 54, 69], "polo": [6, 26, 29, 51, 61]}  # by shape
NAMES = (
    "X Y Z U V FX FY FAX XS YS AX ZONE SHIRT BODY SLEEVE FRONT BACK LOWER RAGLAN REL RAG_D SIDES SHOULDER ZMID "
    "COLLARS DENSITY"
).split()


def __getattr__(name):  # only for names not set yet
    if name in NAMES:
        raise FantasyError("the cloth is not measured yet (cloth.ready)")
    raise AttributeError(name)


@contextlib.contextmanager
def reshaped(arrays: dict):
    """for a while these arrays instead of the module's own: a design drawn then comes out larger, aslant..."""
    here = globals()
    own = {n: here[n] for n in arrays}
    here.update(arrays)
    try:
        yield
    finally:
        here.update(own)


def sketch() -> dict:
    """the module's arrays with one texel in 64, for `reshaped`: a design drawn on them throws the same dice, for none
    depends on how many texels there are"""

    def thin(v):
        if isinstance(v, dict):
            return {k: thin(q) for k, q in v.items()}
        return v[::4, ::16] if isinstance(v, np.ndarray) else v

    return {n: thin(globals()[n]) for n in NAMES}


def cache_file() -> Path:
    return settings.home() / "fantasy" / "cloth.npz"


def measure(game) -> tuple[np.ndarray, np.ndarray, dict[int, np.ndarray]]:
    """(the 3D point of each texel, whether a model uses it, {collar model: the texels it uses}) from the game"""
    parts = models.meshes(game)
    if parts is None:
        raise FantasyError("the game's kit models were not found")
    pos, chart = uvraster.texel_positions([m for ms in parts.values() for m in ms])
    collars = {}
    for n in sorted(sum(COLLAR_MODELS.values(), [])):
        own = models.meshes(game, models.KitModels(collar=n))
        used = uvraster.texel_positions(own[models.COLLAR])[1] > 0
        used[:1800] = False  # the collar's strip is at the foot of the texture
        collars[n] = used
    return pos.astype(np.float32), chart > 0, collars


def ready(game=None, file: Path | None = None) -> Path:
    """the cloth from its file, measured on the game the first time; the file's path (for other processes)"""
    file = file or cache_file()
    if not file.is_file():
        if game is None:
            raise FantasyError(f"no {file}: name the game's folder once (--game), to measure its kit models")
        pos, used, collars = measure(game)
        file.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(file, pos=pos, used=used, **{f"c{n}": m for n, m in collars.items()})
    d = np.load(file)
    use(d["pos"], d["used"], {int(k[1:]): d[k] for k in d.files if k[0] == "c"})
    return file


def _mended(pos, used, body, lower):
    """every texel a point: those no model uses take the nearest one's (no seams when the game filters the texture);
    two scraps of the front under the arms, shared with the inside of the long sleeves' cuffs, get the body's"""
    pos = pos[tuple(ndimage.distance_transform_edt(~used, return_distances=False, return_indices=True))]
    lost = body & lower & (np.abs(pos[..., 0]) > 0.3)
    for x in np.flatnonzero(lost.any(0)):
        good = np.flatnonzero(body[:, x] & lower[:, x] & ~lost[:, x])
        if len(good):
            y = np.flatnonzero(lost[:, x])
            for c in range(3):
                pos[y, x, c] = np.interp(y, good, pos[good, x, c])
    return pos


def _height(y, ys, body, lower):
    """the height of each row of the texture: the one it has along the middle of the front or of the back"""
    v = np.empty_like(y)
    for half in (lower, ~lower):
        rows = np.flatnonzero((body & half)[:, 1024] & (y[:, 1024] > 1.05) & (y[:, 1024] < 1.42))
        slope, start = np.polyfit(rows, y[rows, 1024], 1)
        v[half] = (start + slope * ys[half]).astype(np.float32)
    return v


def edge(kind: str, y: np.ndarray) -> np.ndarray:
    """where a side panel of that shape begins (as REL) at each height"""
    return {
        "gusset": 1.02 - 0.45 * np.exp(-(((y - 1.42) / 0.085) ** 2)),
        "curve": 0.84 - 0.16 * np.clip(np.abs(y - 1.24) / 0.2, 0, 1) ** 2,
        "flare": np.where(y < 1.30, 0.58 + 0.44 * np.clip((y - 1.0) / 0.26, 0, 1), 9),
        "straight": np.full_like(y, 0.86),
    }[kind]


def use(pos: np.ndarray, used: np.ndarray, collars: dict[int, np.ndarray]) -> None:
    """sets this module's arrays from the measures"""
    zone, xs, ys = texture.zone_masks()
    body, sleeve, lower = zone["body"], zone["sleeve"], ys > 1012
    pos = _mended(pos, used, body, lower)
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    ax = np.abs(x)
    rel = np.abs(xs - 1023.5) / (np.abs(xs - 1023.5) * body).max()
    rag = y - 1.54 + 0.75 * (ax - 0.07)
    step = np.linalg.norm(pos[:, 1:] - pos[:, :-1], axis=-1)
    step = step[body[:, 1:] & body[:, :-1] & (step > 0) & (step < 0.01)]
    values = {
        "X": x,
        "Y": y,
        "Z": z,
        "XS": xs,
        "YS": ys,
        "AX": ax,
        "U": np.where(sleeve, (ys - 1024) / PX, (xs - 1024) / PX).astype(np.float32),
        "V": np.where(sleeve, 1.75 - np.abs(xs - 1024) / PX, _height(y, ys, body, lower)).astype(np.float32),
        "ZONE": zone,
        "SHIRT": body | sleeve,
        "BODY": body,
        "SLEEVE": sleeve,
        "LOWER": lower,
        "FRONT": body & lower,
        "BACK": body & ~lower,
        "REL": rel,
        "RAG_D": rag,
        "RAGLAN": sleeve | (body & (ax > 0.07) & (rag > 0)),
        "SIDES": {k: body & (y < 1.47) & (rel > edge(k, y)) for k in ("gusset", "curve", "flare", "straight")},
        # the upper half of the arms, and the height of their ridge (the forearm bends forward)
        "SHOULDER": (ax > 0.085) & (y > np.where(ax < 0.22, 1.47, 1.43 - 0.92 * (ax - 0.22))),
        "ZMID": np.interp(ax, [0.40, 0.475, 0.525, 0.575, 0.62], [0.025, 0.032, 0.041, 0.055, 0.062]),
        "COLLARS": collars,
        "DENSITY": 1 / float(np.median(step)),
    }
    values["FX"] = np.where(body, values["U"], x).astype(np.float32)
    values["FY"] = np.where(body, values["V"], y).astype(np.float32)
    values["FAX"] = np.abs(values["FX"])
    for name, value in values.items():
        setattr(sys.modules[__name__], name, value)
