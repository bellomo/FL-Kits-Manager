"""More prints traced on real shirts, the ones that stand for the most shirts no other print came near to. As in
traced.py: measured in texels on one real texture each, drawn in code, (team, r) in and a mask 0..1 out."""

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from flkm.fantasy import cloth as C
from flkm.fantasy.drawn import HIGH, LEFT, LOW, MM, RIGHT, Sheet, _spots, _turn
from flkm.fantasy.masks import band, hash2, noise, rot, step, tri, voronoi

GRID = 0.0015  # metres between two points of a field


def field(r, wave, lean=None, spread=0.16):
    """a random field that rises and falls every `wave` metres whichever way one goes: cut at 0 it is a labyrinth.
    With lean (degrees) its hills are long that way"""
    h, w = int((HIGH - LOW) / GRID), int((RIGHT - LEFT) / GRID)
    fy, fx = np.meshgrid(np.fft.fftfreq(h, GRID), np.fft.rfftfreq(w, GRID), indexing="ij")
    keep = np.exp(-(((np.hypot(fx, fy) * wave - 1) / spread) ** 2) / 2)
    if lean is not None:
        a = np.arctan2(fy, fx) - np.deg2rad(lean + 90)
        keep = keep * np.exp(-((np.sin(a) / 0.38) ** 2) / 2)
    f = np.fft.irfft2(np.fft.rfft2(r.normal(size=(h, w))) * keep, (h, w))
    at = [(C.V - LOW) / GRID, (C.U - LEFT) / GRID]
    return ndimage.map_coordinates((f / f.std()).astype(np.float32), at, order=1, mode="nearest")


def _polygons(r, size):
    """how far from the edge of its own cell each point is (cells about size wide), and the number of the cell"""
    p = _spots(r, size, 0.42)
    q = np.stack([C.U[::2, ::2].ravel(), C.V[::2, ::2].ravel()], 1)
    d, i = cKDTree(p).query(q, k=6, workers=4)
    away = np.linalg.norm(p[i[:, 1:]] - p[i[:, :1]], axis=2)
    edge = ((d[:, 1:] ** 2 - d[:, :1] ** 2) / (2 * away)).min(1)
    shape = C.U[::2, ::2].shape
    return tuple(np.repeat(np.repeat(a.reshape(shape), 2, 0), 2, 1) for a in (edge, i[:, 0]))


def labyrinth(t, r):  # carved ways: plates of bent parallel grooves, each plate turned its own way
    near, i = voronoi(r.choice([0.085, 0.10]), r, 2)
    g, s = r.choice([25, 30]) * MM, int(r.integers(99))
    a = 2 * np.pi * hash2(i, i * 0.37, s)
    far = 0.05 + 0.10 * hash2(i, i * 0.71, s + 1)
    u, v = C.U + 0.012 * noise(C.U, C.V, 0.06, s, 1), C.V + 0.012 * noise(C.U, C.V, 0.06, s + 1, 1)
    arcs = np.hypot(u - 0.5 * np.round(u / 0.5) + far * np.cos(a), (v - 1.3) % 0.4 - 0.2 + far * np.sin(a))
    return band((arcs / g) % 1 - 0.5, 0.21) * step(near[1] - near[0] - 6 * MM, 0.002)


def foliage(t, r):  # curled leaves painted with a full brush, one over the other
    s = int(r.integers(999))
    w1, w2 = noise(C.U, C.V, 0.055, s, 1), noise(C.U, C.V, 0.055, s + 1, 1)
    f = noise(C.U + 0.06 * w1, (C.V + 0.06 * w2) * 0.7, 0.013, s + 2, 2)
    return step(f - 0.03, 0.05)


def honeycomb(t, r):  # broad cells of a comb, each lit from its own side
    w, s = r.choice([92, 110]) * MM, int(r.integers(99))
    d, e, n = np.full_like(C.U, 9.0), np.full_like(C.U, 9.0), np.zeros_like(C.U)
    for off in (0, 0.5):
        i, j = np.round(C.U / w - off), np.round(C.V / w / 1.732 - off)
        x, y = C.U / w - i - off, C.V / w - (j + off) * 1.732
        near = np.hypot(x, y) < np.hypot(d, e)
        d, e, n = np.where(near, x, d), np.where(near, y, e), np.where(near, hash2(i + 7 * off, j, s), n)
    side = np.maximum(np.abs(d), np.abs(d) * 0.5 + np.abs(e) * 0.866)
    return np.clip(0.15 + 0.6 * n + 0.8 * e, 0, 1) * (1 - 0.6 * band(side - 0.5, 0.02))


def isobars(t, r):  # the lines of a weather map, broad and far from each other
    s = int(r.integers(999))
    f = noise(C.U, C.V, r.choice([0.15, 0.19]), s, 2)
    return band((f * r.choice([5.5, 7])) % 1 - 0.5, 0.20)


def slats(t, r):  # stripes cut aslant into dark blocks, thin upright lines between one block and the next
    w, p = r.choice([80, 96]) * MM, r.choice([176, 150]) * MM
    x = (C.U + w / 2) / (2 * w)
    stripe = band(x % 1 - 0.25, 0.25)
    block = band(((C.V - 0.9 * r.choice([-1, 1]) * C.U) / p) % 1 - 0.5, 0.25)
    lines = 0.7 * band((C.U / (9 * MM)) % 1 - 0.5, 0.22)
    return stripe * np.maximum(block, lines)


def fans(t, r):  # open fans in rows, seven ribs each
    s = r.choice([76, 92]) * MM
    m = np.zeros_like(C.U)
    for k in range(3):  # nearer rows cover the ones behind
        j = np.floor(C.V / (s / 2)) - k + 1
        cx = (np.floor(C.U / s - 0.5 * (j % 2)) + 0.5 + 0.5 * (j % 2)) * s
        x, y = (C.U - cx) / (s / 2), (C.V - (j - 0.0) * s / 2) / (s / 2)
        d, a = np.hypot(x, y), np.arctan2(x, y + 1e-6)
        rib = band((a / np.pi * 8 + 0.5) % 1 - 0.5, 0.30) * (d > 0.22) * (d < 0.84)
        lit = np.maximum(rib, band(d - 0.93, 0.035))
        m = np.where((d < 1) & (y > 0), lit, m) if k < 2 else np.where((d < 1) & (y > 0) & (m == 0), m, m)
    return m


def zigwarp(t, r):  # zigzag hoops on a cloth that somebody twists
    s, side = int(r.integers(999)), r.choice([-1, 1])
    g, p = r.choice([32, 40]) * MM, r.choice([27, 33]) * MM
    u = C.U + 0.05 * noise(C.U, C.V, 0.16, s, 1)
    v = C.V + 0.085 * noise(C.U * 0.8 + 0.4 * side * C.V, C.V * 0.6, 0.13, s + 1, 1)
    swell = 0.25 + 0.14 * noise(C.U, C.V, 0.10, s + 2, 1)
    return band(((v + 0.75 * p * (tri(u / p) - 0.5)) / g) % 1 - 0.5, swell)


def sketch(t, r):  # leaves sketched in haste: long brushed strokes, most of them edged, and scratches between them
    s, side = Sheet(), r.choice([-1, 1])
    q = np.linspace(-1, 1, 11)
    for gap, tone in ((34, 110), (30, 255)):
        for at in r.permutation(_spots(r, gap * MM, 0.5)):
            long, wide = r.uniform(22, 70) * MM, r.uniform(2.5, 9) * MM
            bend = r.uniform(-0.25, 0.25) * long
            top = wide * (1 - q**2) ** 0.6 * r.uniform(0.5, 1.3, 11)
            low = -wide * (1 - q**2) ** 0.6 * r.uniform(0.5, 1.3, 11)
            x, y = np.r_[q, q[::-1]] * long, np.r_[top, low[::-1]] + bend * (1 - np.r_[q, q[::-1]] ** 2)
            s.poly(
                _turn(np.stack([x, y], 1), side * r.normal(0.42, 0.22), at), tone, 0 if tone == 255 else None, 2 * MM
            )
    return s.mask()


def shoals(t, r):  # a shoal of long bodies that swim aslant, some of them all in specks
    lean = r.choice([58, -58, 40])
    f = field(r, r.choice([36, 44]) * MM, lean, 0.25)
    s = int(r.integers(999))
    speck = step(noise(C.U, C.V, 0.0042, s, 1) - 0.02, 0.15)
    where = noise(C.U, C.V, 0.06, s + 1, 1) > 0.12
    return step(f, 0.2) * np.where(where, speck, 1)


def scaffold(t, r):  # a trellis of hair-thin poles on the slant, short thick beams on some of them
    g, s = r.choice([118, 140]) * MM, int(r.integers(99))
    m = np.zeros_like(C.U)
    for k, side in enumerate((52, -52)):
        a, b = rot(side)
        j = np.floor(b / g)
        y = (b / g - j - 0.5) * g
        x = a / (150 * MM) + 5 * hash2(j, k, s)
        i = np.floor(x)
        q = hash2(i, j + 31 * k, s + 1)
        thin = band(y, 1.8 * MM) * (q < 0.75)
        thick = band(y, 8 * MM) * (q > 0.55) * (np.abs(x - i - 0.5) < 0.32)
        m = np.maximum(m, np.maximum(0.8 * thin, thick))
    return m


def bubbles(t, r):  # foam: large bubbles with small ones crowded round them
    s = Sheet()
    for step_, low, high, tone in ((62, 22, 44, 150), (26, 6, 14, 230)):
        for at in _spots(r, step_ * MM, 0.5):
            q = r.uniform(low, high) * MM
            a = np.linspace(0, 2 * np.pi, 30)
            ring = np.stack([at[0] + q * np.cos(a), at[1] + q * np.sin(a)], 1)
            s.poly(ring, int(tone * r.uniform(0.15, 0.6)), tone, 0.09 * q + 1.2 * MM)
            s.poly(_turn([(0, 0), (0.22, 0.05), (0.2, 0.25), (0.02, 0.2)], 0, at + 0.35 * q, q), 255)
    return s.mask()


def pinhoops(t, r):  # level threads close together, thicker towards the hem and unsteady at the sides
    g, s = r.choice([20, 25]) * MM, int(r.integers(999))
    v = C.V + 6 * MM * noise(C.U * 1.5, C.V, 0.05, s, 2) * np.clip(np.abs(C.U) * 9 - 0.7, 0.1, 1)
    return band((v / g) % 1 - 0.5, np.clip(0.36 - 0.62 * (C.V - 0.98), 0.10, 0.36))


def beads(t, r):  # strings of beads hung close together that fade out in the middle of the chest
    g = r.choice([13, 17]) * MM
    i = np.floor(C.U / g)
    swing = np.sin(2 * np.pi * (C.V / r.choice([0.017, 0.021]) + 0.5 * (i % 2)))
    side = np.clip((np.abs(C.U) - 0.012) / 0.13, 0, 1)
    return band(C.U / g - i - 0.5, 0.10 + 0.26 * side * (0.5 + 0.5 * swing)) * (0.08 + 0.92 * side)


def sparks(t, r):  # short bent threads of light, thin at both ends
    s = Sheet()
    q = np.linspace(-1, 1, 15)
    for at in _spots(r, r.choice([64, 78]) * MM, 0.5):
        long, bend = r.uniform(24, 62) * MM, r.uniform(-0.45, 0.45)
        a = r.normal(-0.7, 0.6)
        path = _turn(np.stack([q * long, bend * long * (1 - q**2) + 0.12 * long * np.sin(3 * q)], 1), a, at)
        s.line(path, r.uniform(2.5, 5) * MM * (1 - q**2) + 0.6 * MM, int(r.choice([110, 180, 255])))
    return s.mask()


def nested_cells(t, r):  # broken plates, each filled with its own outline over and over; a few left solid
    edge, i = _polygons(r, r.choice([104, 128]) * MM)
    g, s = r.choice([11, 14]) * MM, int(r.integers(99))
    lines = band((edge / g) % 1 - 0.5, 0.17)
    kind = hash2(i, i * 0.7, s)
    return np.where(kind < 0.18, 0.55, np.where(kind < 0.30, 0, lines)) * step(edge - 2 * MM, 0.001)


def lozenge_fade(t, r):  # tall lozenges in rows, faint on the chest and full at the hem, half lit half dark
    w, h = r.choice([54, 66]) * MM, r.choice([72, 86]) * MM
    x, y = C.U / w - np.round(C.U / w), C.V / h - np.round(C.V / h)
    inside = step(0.49 - np.abs(x) - np.abs(y), 0.03)
    return inside * np.where(x > 0, 1, 0.55) * np.clip(1.25 - (C.V - 1.0) * 2.6, 0.12, 1)


def pixel_spine(t, r):  # small squares crowded down the middle that scatter towards the sides
    s, k = r.choice([15, 20]) * MM, int(r.integers(99))
    i, j = np.floor(C.U / s), np.floor(C.V / s)
    near = np.exp(-(((i + 0.5) * s / 0.095) ** 2))
    return (hash2(i, j, k) < 0.10 + 0.85 * near) * (0.3 + 0.7 * hash2(j, i, k + 1))


def totem(t, r):  # a carved mask, the same left and right: solid leaves that crumble into rows of dots
    u, v = np.abs(C.U), C.V
    s, g = int(r.integers(999)), 9 * MM
    f = noise(u + 0.03 * noise(u, v, 0.05, s, 1), v + 0.5 * u, r.choice([0.042, 0.05]), s + 1, 1)
    x, y = u / g, (v - 0.35 * u) / g
    dot = np.hypot(x % 1 - 0.5, y % 1 - 0.5)
    return np.maximum(step(f - 0.14, 0.02), step(np.clip(0.42 + 1.3 * (f - 0.10), 0, 0.46) - dot, 0.15))
