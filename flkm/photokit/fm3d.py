"""Football Manager 3D kits -> the game's kit texture (2048x2048, the PES 2021 layout), by a fixed pixel map.

An FM 3D kit is a square texture (1024 or 2048 px) in FM's own layout of the kit. Each pixel of the game's texture
reads the place the map gives in the FM image (bilinear). Two layouts:
- fm27-3d: FM26 and FM27 3D kits (fm3d_fm27.npz);
- fm24-3d: FM18 to FM24 3D kits (fm3d_fm24.npz).
The maps were measured once from calibration images (each pixel tells its own place) converted by the FM Tigrotto
online kit converter (fmtigrotto.com): FM27 -> PES 2021, and FM24 -> FM27 chained with the first. The pixels of the
game's texture the converter leaves out take the place of the nearest mapped one.

The other way round, to_fm makes an FM27 3D kit of a texture of the game (fm3d_to_fm27.npz, measured in the same way,
PES 2021 -> FM27). The converter reads the collar's strip from other places for each collar of the game: the map is the
one of collar 1, with the strip of the collars most kits wear; the others get the strip of collar 1.
"""

from functools import cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.photokit import PhotoKitError

HERE = Path(__file__).parent
LAYOUTS = {"fm27-3d": "fm3d_fm27.npz", "fm24-3d": "fm3d_fm24.npz"}  # method -> its pixel map
TO_FM = "fm3d_to_fm27.npz"
EIGHTH = 8  # the places in TO_FM are in eighths of a pixel, each row as steps from pixel to pixel
SIDE = 2048  # the game's kit texture, and the FM image the maps measure
SMALLEST = 256  # an FM 3D kit is at least this wide


@cache
def pixel_map(layout: str) -> tuple[np.ndarray, np.ndarray]:
    """(x, y): for each pixel of the game's texture, its place in a 2048 FM image (every pixel has one)"""
    if layout not in LAYOUTS:
        raise PhotoKitError(f"no FM 3D layout {layout}: {' or '.join(LAYOUTS)}")
    with np.load(HERE / LAYOUTS[layout]) as d:
        x, y = d["x"], d["y"]
    nearest = ndimage.distance_transform_edt(x < 0, return_distances=False, return_indices=True)
    return x[tuple(nearest)], y[tuple(nearest)]


def check(image: Image.Image) -> None:
    """raises PhotoKitError for an image that cannot be an FM 3D kit (not square, or too small)"""
    w, h = image.size
    if w != h or w < SMALLEST:
        raise PhotoKitError(f"not a Football Manager 3D kit: {w}x{h}")


def convert(image: Image.Image, layout: str) -> Image.Image:
    """the game's 2048 kit texture (RGB) of an FM 3D kit of that layout (LAYOUTS)"""
    mx, my = pixel_map(layout)
    a = np.asarray(image.convert("RGB"), dtype=np.float32)
    s = a.shape[0] / SIDE
    out = np.dstack([ndimage.map_coordinates(a[..., c], [my * s, mx * s], order=1, mode="nearest") for c in range(3)])
    return Image.fromarray(out.clip(0, 255).round().astype(np.uint8), "RGB")


@cache
def _to_fm() -> tuple:
    """(x, y): for each pixel of an FM27 3D kit, its place in the game's texture; and the strips of the other collars:
    collar, pixel, x, y"""
    with np.load(HERE / TO_FM) as d:
        x, y = (np.cumsum(d[k], 1, dtype=np.uint16).astype(np.float32) / EIGHTH for k in "xy")
        return x, y, d["collar"], d["at"], d["cx"].astype(np.float32) / EIGHTH, d["cy"].astype(np.float32) / EIGHTH


def fm_map(collar: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """(x, y): for each pixel of an FM27 3D kit, its place in the game's 2048 texture of a kit with that collar"""
    x, y, of, at, cx, cy = _to_fm()
    mine = of == collar
    if mine.any():
        x, y = x.copy(), y.copy()
        x.flat[at[mine]], y.flat[at[mine]] = cx[mine], cy[mine]
    return x, y


def to_fm(texture: Image.Image, collar: int = 1) -> Image.Image:
    """the FM27 3D kit (2048, RGB) of a kit texture of the game"""
    x, y = fm_map(collar)
    s = texture.width / SIDE
    a = np.asarray(texture.convert("RGB"))
    return Image.fromarray(cv2.remap(a, x * s, y * s, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), "RGB")
