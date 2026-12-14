"""A small fake shirt model for the pixel-mapping tests (no game data): a box torso with a front and a back, two
short sleeves sticking out and down, a collar patch on the chest, long sleeves and their cuff band; and photos of it
taken by rendering the model with a texture on a plain backdrop.

Texture layout (u, v in 0..1): torso front u 0.35..0.65, v 0.5..0.9, the short sleeves next to it (same UV chart);
torso back u 0.35..0.65, v 0.1..0.5 (one chart with the front, as in the game); collar u 0.45..0.55, v 0.92..0.97;
long sleeves u 0.02..0.3, v 0.05..0.3 and their cuff band u 0.02..0.3, v 0.6..0.62.
"""

import numpy as np
from PIL import Image

from flkm.game.fmdl import Mesh
from flkm.photokit import uvraster

FRONT, BACK = 0.1, -0.1  # z of the torso's front and back
TOP, HEM = 1.45, 0.9  # y of the shoulders and the hem
HALF = 0.2  # half the torso width
BACKDROP = (235, 235, 235)


def mesh(part, pos, uv, normal):
    pos, uv = np.array(pos, float), np.array(uv, float)
    faces = np.array([[0, 1, 2], [0, 2, 3]])
    return Mesh(part, pos, uv, faces, np.tile(np.array(normal, float), (len(pos), 1)))


def quad_uv(u0, u1, v0, v1):
    """corner UVs matching corners listed top-left, top-right, bottom-right, bottom-left (as seen from the front)"""
    return [[u0, v0], [u1, v0], [u1, v1], [u0, v1]]


def sleeve(side, z, uv_box, normal):
    """a sleeve: shoulder top, tip top, tip bottom, armpit (x mirrored for the left side)"""
    s = 1 if side == "r" else -1
    pts = [[s * HALF, TOP, z], [s * 0.42, 1.31, z], [s * 0.37, 1.19, z], [s * HALF, 1.27, z]]
    u0, u1, v0, v1 = uv_box
    uv = [[u0, v0], [u1, v0], [u1, v1], [u0, v1]] if side == "r" else [[u1, v0], [u0, v0], [u0, v1], [u1, v1]]
    return mesh("sleeve_short_001", pts, uv, normal)


def meshes(long_sleeves=True):
    out = [
        mesh(
            "shirt_out",
            [[-HALF, TOP, FRONT], [HALF, TOP, FRONT], [HALF, HEM, FRONT], [-HALF, HEM, FRONT]],
            quad_uv(0.35, 0.65, 0.5, 0.9),
            [0, 0, 1],
        ),
        mesh(  # seen from the back the image's left is the model's +x
            "shirt_out",
            [[HALF, TOP, BACK], [-HALF, TOP, BACK], [-HALF, HEM, BACK], [HALF, HEM, BACK]],
            quad_uv(0.35, 0.65, 0.1, 0.5),
            [0, 0, -1],
        ),
        sleeve("r", FRONT, (0.65, 0.8, 0.5, 0.62), [0, 0, 1]),
        sleeve("l", FRONT, (0.2, 0.35, 0.5, 0.62), [0, 0, 1]),
        sleeve("r", BACK, (0.65, 0.8, 0.62, 0.74), [0, 0, -1]),
        sleeve("l", BACK, (0.2, 0.35, 0.62, 0.74), [0, 0, -1]),
        mesh(
            "collar_001",
            [
                [-0.05, TOP, FRONT + 0.01],
                [0.05, TOP, FRONT + 0.01],
                [0.05, 1.4, FRONT + 0.01],
                [-0.05, 1.4, FRONT + 0.01],
            ],
            quad_uv(0.45, 0.55, 0.92, 0.97),
            [0, 0, 1],
        ),
    ]
    if long_sleeves:
        out += [
            mesh("sleeve_long_001", [[0.2, 1.4, 0], [0.6, 1.4, 0], [0.6, 1.3, 0], [0.2, 1.3, 0]],
                 quad_uv(0.02, 0.3, 0.05, 0.3), [0, 0, 1]),
            mesh("sleeve_long_001", [[0.55, 1.1, 0], [0.6, 1.1, 0], [0.6, 1.05, 0], [0.55, 1.05, 0]],
                 quad_uv(0.02, 0.3, 0.6, 0.62), [0, 0, 1]),
        ]  # fmt: skip
    return out


def tube(part, cx, y0, y1, radius, uv_box, n=16):
    """an open tube around the vertical axis x = cx, z = 0 (a leg, a sock); its UVs unrolled in the box, u following
    the angle from the back (z < 0) round the front and back again"""
    u0, u1, v0, v1 = uv_box
    pos, uv, normals = [], [], []
    for y, v in ((y1, v0), (y0, v1)):
        for i in range(n + 1):
            a = -np.pi + 2 * np.pi * i / n  # 0 = the front (+z)
            pos.append((cx + radius * np.sin(a), y, radius * np.cos(a)))
            uv.append((u0 + (u1 - u0) * i / n, v))
            normals.append((np.sin(a), 0, np.cos(a)))
    faces = []
    for i in range(n):
        a, b, c, d = i, i + 1, n + 1 + i + 1, n + 1 + i
        faces += [[a, d, c], [a, c, b]]
    return Mesh(part, np.array(pos), np.array(uv), np.array(faces), np.array(normals))


def lower_meshes():
    """(shorts, socks): two legs touching at x = 0 (the lower blocks of the texture), two socks (the side blocks)"""
    shorts = [
        tube("pants_001", -0.1, 0.6, 0.9, 0.1, (0.02, 0.32, 0.6, 0.95)),
        tube("pants_001", 0.1, 0.6, 0.9, 0.1, (0.68, 0.98, 0.6, 0.95)),
    ]
    socks = [
        tube("socks_long", -0.1, 0.1, 0.5, 0.05, (0.02, 0.18, 0.33, 0.55)),
        tube("socks_long", 0.1, 0.1, 0.5, 0.05, (0.82, 0.98, 0.33, 0.55)),
    ]
    return shorts, socks


def photo(texture: np.ndarray, view="front", size=320, margin=40, meshes=None) -> tuple[Image.Image, np.ndarray]:
    """(the model (default: the fake shirt) wearing the texture, seen from the view on a plain backdrop, and the
    shirt's mask)"""
    body = [m for m in (meshes or globals()["meshes"](False)) if m.part != "sleeve_long_001"]
    uv, _, _ = uvraster.uvmap(body, view, size, uvraster.bounds(body))
    ok = ~np.isnan(uv[..., 0])
    th, tw = texture.shape[:2]
    img = np.empty((size, size, 3), np.uint8)
    img[:] = BACKDROP
    u = np.clip((uv[..., 0][ok] * tw).astype(int), 0, tw - 1)
    v = np.clip((uv[..., 1][ok] * th).astype(int), 0, th - 1)
    img[ok] = texture[v, u, :3]
    img = np.pad(img, ((margin, margin), (margin, margin), (0, 0)), constant_values=BACKDROP[0])
    return Image.fromarray(img), np.pad(ok, margin)
