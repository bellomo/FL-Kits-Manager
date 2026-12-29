"""A shirt turned a little towards its left sleeve, seen from a little above: the front, and the sponsor on that sleeve.

The front view (shirt.py) is a template that has no side: this one is the game's own model, collar and short sleeves
included. `measured` finds once for each collar which texel every pixel shows and how much light it gets (<app
data>/collars: game data, never in the repository); `shirt` uses it."""

import functools

import numpy as np
from PIL import Image

from flkm import mannequin
from flkm.photokit import fm, models
from flkm.posters import shirt as front

TURN, TILT = -31, 12  # degrees
N = 1800  # pixels of the view
LIGHT = np.array([0.30, 0.42, 0.86])  # from where it comes: the right, above, the front
INSIDE = 0.3  # the light inside the shirt, through the neck and the sleeves


def _flat(m):
    """the mesh with three corners of its own for every face, tilted: (the mesh with each face's true direction, the
    smooth normals of its corners). The mean of the smooth ones would leave out faces at the edge of the view"""
    c, s = np.cos(np.radians(TILT)), np.sin(np.radians(TILT))
    tilt = np.array([[1, 0, 0], [0, c, s], [0, -s, c]])  # for row vectors
    corners, smooth = (m.pos @ tilt)[m.faces], (m.normals @ tilt)[m.faces]
    true = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    true *= np.sign((true * smooth.mean(1)).sum(1))[:, None]
    faces = np.arange(m.faces.size).reshape(-1, 3)
    uv = m.uv[m.faces].reshape(-1, 2)
    return m._replace(pos=corners.reshape(-1, 3), uv=uv, faces=faces, normals=np.repeat(true, 3, 0)), smooth


def _file(collar):
    return front.cache() / f"{collar}_turned{TURN}_{TILT}.npz"


def _measure(job) -> None:
    files, collar, target = job
    worn = mannequin.turned(mannequin.load(files, models.KitModels(collar=collar)), TURN)
    pieces = [_flat(m) for m in worn if not m.part.startswith(("pants", "socks"))]
    box = mannequin.bounds([m for m, _ in pieces])
    outer = mannequin.rasterise([m for m, _ in pieces], False, N, box)
    nx, ny = np.moveaxis(
        mannequin.rasterise([m._replace(uv=n.reshape(-1, 3)[:, :2]) for m, n in pieces], False, N, box), -1, 0
    )
    inner = mannequin.rasterise([m._replace(normals=-m.normals) for m, _ in pieces], False, N, box)
    out = np.isnan(outer[..., 0])
    lit = np.stack([nx, ny, np.sqrt(np.clip(1 - nx**2 - ny**2, 0, 1))], -1) @ LIGHT
    lit = np.clip(np.nan_to_num(lit), 0, 1)
    uv = np.where(out[..., None], inner, outer) * fm.TEXELS - 0.5
    np.savez_compressed(
        target,
        uv=np.nan_to_num(uv).astype(np.float32),
        there=~np.isnan(uv[..., 0]),
        light=np.where(out, INSIDE, (0.42 + 0.66 * lit) ** 1.5).astype(np.float32),
        gloss=np.where(out, 0, 0.035 * lit**8).astype(np.float32),
    )


def measured(files, collars, run=map) -> dict[int, int]:
    """like shirt.measured: number -> number used"""
    real = front.known(files, collars)
    if todo := sorted(n for n in set(real.values()) if not _file(n).is_file()):
        list(run(_measure, [(files, n, _file(n)) for n in todo]))
    return real


@functools.lru_cache(8)
def _view(collar):
    with np.load(_file(collar)) as z:
        return {k: z[k] for k in z.files}


def shirt(texture: Image.Image, collar: int) -> Image.Image:
    """the shirt turned, RGBA, cropped; the collar is one `measured` has measured"""
    v = _view(collar)
    img = front._sample(np.asarray(texture.convert("RGB"), np.float32), v["uv"])
    lin = (img / 255) ** 1.7 * v["light"][..., None] + v["gloss"][..., None]
    rgb = np.clip(lin, 0, 1) ** (1 / 1.7) * 255
    im = Image.fromarray(np.dstack([rgb, v["there"] * 255.0]).astype(np.uint8), "RGBA")
    return im.crop(im.getchannel("A").getbbox())
