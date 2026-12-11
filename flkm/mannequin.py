"""The mannequin: the game's own kit models (shirt, sleeves, collar, shorts, socks) worn with a kit texture, seen
from the front, the side and the back, as in the game but flat (no light or folds).

The models are read from the game (read only) when it is opened: use(game). Each view is rasterised once, to the
texture point (u, v) every pixel shows; a kit's picture is then only a look-up in its texture (fast). Without the
models (another game version, files not found) the kits are shown as their texture: kit_picture.
"""

from pathlib import Path

import numpy as np
from PIL import Image

from flkm.game import fmdl
from flkm.game.cpk import CpkError

MODELS = {  # part -> path in the game
    "shirt_out": "Asset/model/character/uniform/nocloth/#Win/shirt_out.fmdl",
    "sleeve_short_001": "Asset/model/character/uniform/nocloth/#Win/sleeve_short_001.fmdl",
    "collar_001": "Asset/model/character/uniform/nocloth/#Win/collar_001.fmdl",
    "pants_001": "Asset/model/character/uniform/cloth/#Win/pants_001.fmdl",
    "socks_long": "Asset/model/character/#Win/common_package_fpk/Assets/pes16/model/character/common/socks_long.fmdl",
}
SIZE = 600  # height of a view, in pixels
BACKGROUND = (235, 235, 235)
MARGIN = 0.04  # around the body, a fraction of SIZE


def load(game) -> list[fmdl.Mesh] | None:
    """The meshes of the kit models of the game (GameFiles), or None without all of them."""
    out = []
    for part, path in MODELS.items():
        found = game.find(path)
        if found is None:
            return None
        try:
            out += fmdl.meshes(found.read(), part)
        except (fmdl.FmdlError, CpkError, OSError):
            return None
    return out


def bounds(meshes) -> tuple[np.ndarray, np.ndarray]:
    allp = np.concatenate([m.pos for m in meshes])
    return allp.min(0), allp.max(0)


def turned(meshes, degrees: float) -> list[fmdl.Mesh]:
    """the meshes turned about the vertical axis"""
    a = np.radians(degrees)
    r = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    return [m._replace(pos=m.pos @ r.T, normals=None if m.normals is None else m.normals @ r.T) for m in meshes]


def rasterise(meshes, back: bool, size: int, box) -> np.ndarray:
    """size x size x 2: the texture point (u, v) each pixel of the view shows (NaN: no model there). Seen from the
    front (+z towards the camera) or the back; triangles facing away from the camera are left out (no inside of the
    shirt through the neck), the nearest one wins."""
    lo, hi = box
    span = max(hi[0] - lo[0], hi[1] - lo[1]) * (1 + 2 * MARGIN)
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    s = -1 if back else 1
    uv_img = np.full((size, size, 2), np.nan)
    depth = np.full((size, size), -np.inf)
    for m in meshes:
        px = s * (m.pos[:, 0] - cx) / span * size + size / 2
        py = (cy - m.pos[:, 1]) / span * size + size / 2
        z = s * m.pos[:, 2]
        faces = m.faces if m.normals is None else m.faces[s * m.normals[m.faces, 2].mean(1) > 0]
        for a, b, c in faces:
            xs, ys = px[[a, b, c]], py[[a, b, c]]
            x0, x1 = max(int(np.floor(xs.min())), 0), min(int(np.ceil(xs.max())), size - 1)
            y0, y1 = max(int(np.floor(ys.min())), 0), min(int(np.ceil(ys.max())), size - 1)
            den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if x0 > x1 or y0 > y1 or abs(den) < 1e-12:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            w0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
            w1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
            w2 = 1 - w0 - w1
            zz = w0 * z[a] + w1 * z[b] + w2 * z[c]
            sub = depth[y0 : y1 + 1, x0 : x1 + 1]
            win = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6) & (zz > sub)
            sub[win] = zz[win]
            for ch in range(2):
                t = w0 * m.uv[a, ch] + w1 * m.uv[b, ch] + w2 * m.uv[c, ch]
                uv_img[y0 : y1 + 1, x0 : x1 + 1, ch][win] = t[win]
    return uv_img


def _cropped(uv_img: np.ndarray) -> np.ndarray:
    """the columns of the view with the body, and a margin (all of it when the view shows nothing)"""
    cols = np.flatnonzero(~np.isnan(uv_img[..., 0]).all(0))
    if not len(cols):
        return uv_img
    pad = int(uv_img.shape[1] * MARGIN)
    return uv_img[:, max(cols[0] - pad, 0) : cols[-1] + pad + 1]


class Mannequin:
    def __init__(self, meshes, size: int = SIZE):
        side = turned(meshes, -90)
        self.views = [
            _cropped(rasterise(meshes, False, size, bounds(meshes))),
            _cropped(rasterise(side, False, size, bounds(side))),
            _cropped(rasterise(meshes, True, size, bounds(meshes))),
        ]

    def view(self, i: int, texture: Image.Image) -> Image.Image:
        """view i (0 front, 1 side, 2 back) of the kit of this texture"""
        tex = np.asarray(texture.convert("RGB"))
        th, tw = tex.shape[:2]
        uv = self.views[i]
        out = np.empty(uv.shape[:2] + (3,), np.uint8)
        out[:] = BACKGROUND
        ok = ~np.isnan(uv[..., 0])
        u = np.clip((uv[..., 0][ok] * tw).astype(int), 0, tw - 1)
        v = np.clip((uv[..., 1][ok] * th).astype(int), 0, th - 1)
        out[ok] = tex[v, u]
        return Image.fromarray(out)

    def picture(self, texture: Image.Image) -> Image.Image:
        """the front, the side and the back side by side"""
        views = [self.view(i, texture) for i in range(3)]
        out = Image.new("RGB", (sum(v.width for v in views), views[0].height), BACKGROUND)
        x = 0
        for v in views:
            out.paste(v, (x, 0))
            x += v.width
        return out


_current: tuple[Path, Mannequin | None] | None = None  # (game folder, its mannequin)


def use(game) -> Mannequin | None:
    """The mannequin of the game (GameFiles) from now on: made from its models (once per game folder), or None
    without them."""
    global _current
    if _current is None or _current[0] != game.game_dir:
        meshes = load(game)
        _current = (game.game_dir, Mannequin(meshes) if meshes else None)
    return _current[1]


def current() -> Mannequin | None:
    return _current[1] if _current else None


def kit_picture(texture: Image.Image, height: int) -> Image.Image:
    """The kit worn by the mannequin, `height` pixels high; without a mannequin, its texture (height x height)."""
    m = current()
    if m is None:
        return texture.convert("RGB").resize((height, height), Image.LANCZOS)
    picture = m.picture(texture)
    return picture.resize((round(picture.width * height / picture.height), height), Image.LANCZOS)
