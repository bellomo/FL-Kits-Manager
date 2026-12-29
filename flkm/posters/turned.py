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
FRONT, BACK = 0, 180  # the other turns; BACK_TURNED: the back with the left sleeve towards who looks, as TURN
BACK_TURNED = -149
LEFT_OUT = {"shirt": ("pants", "socks"), "shorts": ("socks",), "socks": ()}  # what is worn, down to there
N = 1800  # pixels of the view
LIGHT = np.array([0.30, 0.42, 0.86])  # from where it comes: the right, above, the front
INSIDE = 0.3  # the light inside the shirt, through the neck and the sleeves


def _flat(m, degrees):
    """the mesh with three corners of its own for every face, tilted: (the mesh with each face's true direction, the
    smooth normals of its corners). The mean of the smooth ones would leave out faces at the edge of the view"""
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    tilt = np.array([[1, 0, 0], [0, c, s], [0, -s, c]])  # for row vectors
    corners, smooth = (m.pos @ tilt)[m.faces], (m.normals @ tilt)[m.faces]
    true = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    true *= np.sign((true * smooth.mean(1)).sum(1))[:, None]
    faces = np.arange(m.faces.size).reshape(-1, 3)
    uv = m.uv[m.faces].reshape(-1, 2)
    return m._replace(pos=corners.reshape(-1, 3), uv=uv, faces=faces, normals=np.repeat(true, 3, 0)), smooth


def _file(collar, angle, wear):
    name = "turned" if wear == "shirt" else wear
    return front.cache() / f"{collar}_{name}{angle}_{TILT}.npz"


def view(meshes, turn: float, tilt: float, n: int) -> dict:
    """what each pixel of a view n pixels wide shows: its texel, whether there is cloth, its light and its gloss"""
    pieces = [_flat(m, tilt) for m in mannequin.turned(meshes, turn)]
    box = mannequin.bounds([m for m, _ in pieces])
    outer = mannequin.rasterise([m for m, _ in pieces], False, n, box)
    nx, ny = np.moveaxis(
        mannequin.rasterise([m._replace(uv=s.reshape(-1, 3)[:, :2]) for m, s in pieces], False, n, box), -1, 0
    )
    inner = mannequin.rasterise([m._replace(normals=-m.normals) for m, _ in pieces], False, n, box)
    out = np.isnan(outer[..., 0])
    lit = np.stack([nx, ny, np.sqrt(np.clip(1 - nx**2 - ny**2, 0, 1))], -1) @ LIGHT
    lit = np.clip(np.nan_to_num(lit), 0, 1)
    uv = np.where(out[..., None], inner, outer) * fm.TEXELS - 0.5
    return dict(
        uv=np.nan_to_num(uv).astype(np.float32),
        there=~np.isnan(uv[..., 0]),
        light=np.where(out, INSIDE, (0.42 + 0.66 * lit) ** 1.5).astype(np.float32),
        gloss=np.where(out, 0, 0.035 * lit**8).astype(np.float32),
    )


def _measure(job) -> None:
    files, collar, angle, wear, target = job
    worn = mannequin.load(files, models.KitModels(collar=collar))
    shown = [m for m in worn if not m.part.startswith(LEFT_OUT[wear])]
    np.savez_compressed(target, **view(shown, angle, TILT, N))


def measured(files, collars, run=map, angle: int = TURN, wear: str = "shirt") -> dict[int, int]:
    """like shirt.measured: number -> number used"""
    real = front.known(files, collars)
    if todo := sorted(n for n in set(real.values()) if not _file(n, angle, wear).is_file()):
        list(run(_measure, [(files, n, angle, wear, _file(n, angle, wear)) for n in todo]))
    return real


@functools.lru_cache(16)
def _view(collar, angle, wear, step):
    with np.load(_file(collar, angle, wear)) as z:
        there = z["there"]
        box = tuple(slice(i.min(), i.max() + 1) for i in np.nonzero(there))  # a figure is narrow: less to keep
        return {k: z[k][box][::step, ::step].copy() for k in z.files}  # copy: the whole one is not kept


def shirt(texture: Image.Image, collar: int, angle: int = TURN, wear: str = "shirt", step: int = 1) -> Image.Image:
    """the shirt turned, also with the shorts (wear: shorts) and the socks (socks), RGBA, cropped; the collar is one
    `measured` has measured for that angle and wear; step: as in shirt.shirt"""
    return dressed(_view(collar, angle, wear, step), texture)


def dressed(v: dict, texture: Image.Image) -> Image.Image:
    """a view with the kit of that texture, RGBA, cropped"""
    k = texture.width / fm.TEXELS
    img = front._sample(np.asarray(texture.convert("RGB"), np.float32), (v["uv"] + 0.5) * k - 0.5)
    lin = (img / 255) ** 1.7 * v["light"][..., None] + v["gloss"][..., None]
    rgb = np.clip(lin, 0, 1) ** (1 / 1.7) * 255
    im = Image.fromarray(np.dstack([rgb, v["there"] * 255.0]).astype(np.uint8), "RGBA")
    return im.crop(im.getchannel("A").getbbox())
