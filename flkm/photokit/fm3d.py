"""Football Manager 3D kits -> the game's kit texture (2048x2048, the PES 2021 layout), by a fixed pixel map.

An FM 3D kit is a square texture (1024 or 2048 px) in FM's own layout of the kit. Each pixel of the game's texture
reads the place the map gives in the FM image (bilinear). Two layouts:
- fm27-3d: FM26 and FM27 3D kits (fm3d_fm27.npz);
- fm24-3d: FM18 to FM24 3D kits (fm3d_fm24.npz).
The maps were measured once from calibration images (each pixel tells its own place) converted by the FM Tigrotto
online kit converter (fmtigrotto.com): FM27 -> PES 2021, and FM24 -> FM27 chained with the first. The pixels of the
game's texture the converter leaves out take the place of the nearest mapped one.
"""

from functools import cache
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.photokit import PhotoKitError

HERE = Path(__file__).parent
LAYOUTS = {"fm27-3d": "fm3d_fm27.npz", "fm24-3d": "fm3d_fm24.npz"}  # method -> its pixel map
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
