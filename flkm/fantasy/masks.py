"""What the fantasy prints are made of: smooth noise, soft edges, turned axes, cells.
Lengths are metres of flat cloth."""

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from flkm.fantasy import cloth as C


def noise(x, y, scale, seed=0, octaves=3):
    """smooth noise -1..1 that repeats without a seam (fantasy._noise shows one where its grid ends)"""
    g, out, tot = np.random.default_rng(seed), np.zeros_like(x, np.float32), 0.0
    for o in range(octaves):
        grid, s, a = g.uniform(-1, 1, (64, 64)).astype(np.float32), scale / 2**o, 0.5**o
        out += a * ndimage.map_coordinates(grid, [(y / s) % 64, (x / s) % 64], order=3, mode="grid-wrap")
        tot += a
    return out / tot


def step(d, soft=0.0008):
    return np.clip(d / soft + 0.5, 0, 1)


def band(d, half):  # 1 where |d| < half
    return step(half - np.abs(d))


def rot(a, u=None, v=None):
    u, v = (C.U if u is None else u), (C.V if v is None else v)
    a = np.radians(a)
    return u * np.cos(a) + v * np.sin(a), -u * np.sin(a) + v * np.cos(a)


def hash2(i, j, s=0):
    h = np.sin(i * 12.9898 + j * 78.233 + s * 3.17) * 43758.5453
    return h - np.floor(h)


def voronoi(s, r, k=3):
    """distances to the k nearest of random points about s apart, and the nearest one's number (half resolution)"""
    n = int(1.5 * 1.5 / s**2)
    pts = np.stack([r.uniform(-0.9, 0.9, n), r.uniform(0.7, 2.0, n)], 1)
    u, v = C.U[::2, ::2], C.V[::2, ::2]
    d, i = cKDTree(pts).query(np.stack([u.ravel(), v.ravel()], 1), k=k, workers=4)

    def up(a):
        return np.repeat(np.repeat(a.reshape(*u.shape), 2, 0), 2, 1)

    return [up(d[:, n]) for n in range(k)], up(i[:, 0])


def tri(x):  # 0 at whole numbers, 1 half way
    return 1 - np.abs(2 * (x % 1) - 1)


def cells(s, u=None, v=None, brick=False):
    """square cells s wide: number across, number up, place inside each (-0.5..0.5)"""
    u, v = (C.U if u is None else u), (C.V if v is None else v)
    j = np.floor(v / s)
    x = u / s + (0.5 * (j % 2) if brick else 0)
    i = np.floor(x)
    return i, j, x - i - 0.5, v / s - j - 0.5
