"""The kit models in texture space and in a view (pixel mapping of kits from photos).

    uvmap(meshes, view, size, box)           -> the texel (u, v) each pixel of the worn view shows, its depth, its mesh
    texel_map(meshes, view, box, size, tex)  -> the inverse: where every texel appears in the view, facing, visible
    texel_positions(meshes, size)            -> the 3D point of every texel and its UV chart
    uv_islands, torso_mask, sleeve_regions, front_back: texture areas of the shirt

view: "front" looks at the chest (+z towards the camera), "back" at the back. Orthographic.
"""

import cv2
import numpy as np

TEX = 2048  # texture size


def bounds(meshes) -> tuple[np.ndarray, np.ndarray]:
    allp = np.concatenate([m.pos for m in meshes])
    return allp.min(0), allp.max(0)


def project(pos, view, box, size) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """model coordinates -> pixel coordinates (x, y) and depth (bigger = nearer the camera)"""
    lo, hi = box
    span = max(hi[0] - lo[0], hi[1] - lo[1]) * 1.04
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    s = 1 if view == "front" else -1
    px = s * (pos[:, 0] - cx) / span * size + size / 2
    py = (cy - pos[:, 1]) / span * size + size / 2
    return px, py, s * pos[:, 2]


def _barycentric(xs, ys, x0, x1, y0, y1):
    """the weights of the three corners at the pixel centres of the box, or None for a flat triangle"""
    den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
    if abs(den) < 1e-12:
        return None
    gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
    w0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
    w1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
    return w0, w1, 1 - w0 - w1


def _box(xs, ys, w, h):
    return (
        max(int(np.floor(xs.min())), 0),
        min(int(np.ceil(xs.max())), w - 1),
        max(int(np.floor(ys.min())), 0),
        min(int(np.ceil(ys.max())), h - 1),
    )


def uvmap(meshes, view, size, box) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(uv size x size x 2 in [0, 1] or NaN, depth, mesh index or -1) of the worn view. Faces turned away from the
    camera are left out (no inside of the shirt through the neck)."""
    uvimg = np.full((size, size, 2), np.nan)
    depth = np.full((size, size), -np.inf)
    mid = np.full((size, size), -1, np.int16)
    s = 1 if view == "front" else -1
    for mi, m in enumerate(meshes):
        px, py, z = project(m.pos, view, box, size)
        faces = m.faces
        if m.normals is not None:
            faces = faces[s * m.normals[faces, 2].mean(1) > 0]
        for a, b, c in faces:
            xs, ys = px[[a, b, c]], py[[a, b, c]]
            x0, x1, y0, y1 = _box(xs, ys, size, size)
            if x0 > x1 or y0 > y1:
                continue
            w = _barycentric(xs, ys, x0, x1, y0, y1)
            if w is None:
                continue
            w0, w1, w2 = w
            inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            zz = w0 * z[a] + w1 * z[b] + w2 * z[c]
            sub = depth[y0 : y1 + 1, x0 : x1 + 1]
            win = inside & (zz > sub)
            if not win.any():
                continue
            sub[win] = zz[win]
            for ch in range(2):
                t = w0 * m.uv[a, ch] + w1 * m.uv[b, ch] + w2 * m.uv[c, ch]
                uvimg[y0 : y1 + 1, x0 : x1 + 1, ch][win] = t[win]
            mid[y0 : y1 + 1, x0 : x1 + 1][win] = mi
    return uvimg, depth, mid


def texel_map(meshes, view, box, size_view, tex, depth) -> dict:
    """For every texel of the models, where it appears in the worn view: x, y (view pixels, NaN where no model), z,
    nz (how much it faces the camera), part (mesh index), visible (the front-most surface at its pixel)."""
    xx = np.full((tex, tex), np.nan)
    yy = np.full((tex, tex), np.nan)
    zz = np.full((tex, tex), -np.inf)
    nzz = np.zeros((tex, tex))
    pp = np.full((tex, tex), -1, np.int16)
    s = 1 if view == "front" else -1
    for mi, m in enumerate(meshes):
        px, py, z = project(m.pos, view, box, size_view)
        tu, tv = m.uv[:, 0] * tex, m.uv[:, 1] * tex
        nz = s * m.normals[:, 2] if m.normals is not None else np.ones(len(m.pos))
        for a, b, c in m.faces:
            xs, ys = tu[[a, b, c]], tv[[a, b, c]]
            x0, x1, y0, y1 = _box(xs, ys, tex, tex)
            if x0 > x1 or y0 > y1:
                continue
            w = _barycentric(xs, ys, x0, x1, y0, y1)
            if w is None:
                continue
            w0, w1, w2 = w
            inside = (w0 >= -1e-3) & (w1 >= -1e-3) & (w2 >= -1e-3)
            fnz = w0 * nz[a] + w1 * nz[b] + w2 * nz[c]
            sub = nzz[y0 : y1 + 1, x0 : x1 + 1]
            pnew = pp[y0 : y1 + 1, x0 : x1 + 1] < 0
            win = inside & (pnew | (fnz > sub))  # texels shared by two faces: the one facing most
            if not win.any():
                continue
            for arr, vals in ((xx, px), (yy, py), (zz, z)):
                t = w0 * vals[a] + w1 * vals[b] + w2 * vals[c]
                arr[y0 : y1 + 1, x0 : x1 + 1][win] = t[win]
            sub[win] = fnz[win]
            pp[y0 : y1 + 1, x0 : x1 + 1][win] = mi
    vis = np.zeros((tex, tex), bool)
    ok = ~np.isnan(xx)
    xi = np.clip(xx[ok].astype(int), 0, depth.shape[1] - 1)
    yi = np.clip(yy[ok].astype(int), 0, depth.shape[0] - 1)
    span = np.ptp(np.concatenate([m.pos[:, 2] for m in meshes]))
    vis[ok] = (zz[ok] >= depth[yi, xi] - 0.02 * span) & (nzz[ok] > 0)
    return dict(x=xx, y=yy, z=zz, nz=nzz, part=pp, visible=vis)


_positions = {}  # (size, meshes) -> (positions, charts): the same models give the same texels


def texel_positions(meshes, size=None) -> tuple[np.ndarray, np.ndarray]:
    """the 3D point of every texel the models use (rasterised in UV) and its UV chart id (0 = not used). Charts are
    the pieces of the UV layout; the same 3D seam is on the edge of two charts."""
    size = size or TEX
    key = (size, tuple((m.part, len(m.pos), float(m.pos.sum()), float(m.uv.sum())) for m in meshes))
    if key in _positions:
        return _positions[key]
    pos = np.zeros((size, size, 3))
    cov = np.zeros((size, size), bool)
    for m in meshes:
        uv = m.uv * size
        for f in m.faces:
            (x0, y0), (x1, y1), (x2, y2) = uv[f]
            lo_x, hi_x = int(max(0, np.floor(min(x0, x1, x2)))), int(min(size - 1, np.ceil(max(x0, x1, x2))))
            lo_y, hi_y = int(max(0, np.floor(min(y0, y1, y2)))), int(min(size - 1, np.ceil(max(y0, y1, y2))))
            den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(den) < 1e-12:
                continue
            gy, gx = np.mgrid[lo_y : hi_y + 1, lo_x : hi_x + 1] + 0.5
            a = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
            b = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
            c = 1 - a - b
            ins = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6)
            p = m.pos[f]
            iy, ix = (gy[ins] - 0.5).astype(int), (gx[ins] - 0.5).astype(int)
            pos[iy, ix] = a[ins, None] * p[0] + b[ins, None] * p[1] + c[ins, None] * p[2]
            cov[iy, ix] = True
    _, chart = cv2.connectedComponents(cov.astype(np.uint8), connectivity=8)
    _positions[key] = (pos, chart)
    return pos, chart


def uv_islands(meshes, size=None) -> np.ndarray:
    """the texels the models use (rasterised in UV space, grown by 2)"""
    size = size or TEX
    m = np.zeros((size, size), np.uint8)
    for me in meshes:
        cv2.fillPoly(m, list((me.uv[me.faces] * size).round().astype(np.int32)), 1)
    return cv2.dilate(m, np.ones((5, 5), np.uint8)) > 0


def torso_mask(meshes, size=None) -> np.ndarray:
    """the texels of the torso body: the main UV chart, between the left and right edges of the shirt body parts"""
    size = size or TEX
    _, chart = texel_positions(meshes, size)
    body = [m for m in meshes if m.part.startswith("shirt")]
    u0 = min(m.uv[:, 0].min() for m in body) * size
    u1 = max(m.uv[:, 0].max() for m in body) * size
    k = np.bincount(chart[chart > 0]).argmax()
    cols = np.zeros(size, bool)
    cols[int(np.ceil(u0)) : int(u1)] = True
    return (chart == k) & cols[None, :]


def sleeve_regions(meshes, size=None) -> list[np.ndarray]:
    """the sleeve parts of the main UV chart (outside the torso columns), each split at its middle row"""
    size = size or TEX
    _, chart = texel_positions(meshes, size)
    k = np.bincount(chart[chart > 0]).argmax()
    rest = (chart == k) & ~torso_mask(meshes, size)
    n, lab = cv2.connectedComponents(rest.astype(np.uint8), connectivity=4)
    out = []
    rows = np.arange(size)[:, None]
    for i in range(1, n):
        r = lab == i
        if r.sum() < 0.002 * size * size:
            continue
        ys = np.nonzero(r)[0]
        mid = (ys.min() + ys.max()) / 2
        out += [r & (rows < mid), r & (rows >= mid)]
    return out


def front_back(pos, torso, nbins=64) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """the torso texels (ys, xs) and whether each is on the front: z against the middle of the body at its height"""
    ys, xs = np.nonzero(torso)
    p = pos[ys, xs]
    y = p[:, 1]
    b = np.minimum(((y - y.min()) / max(np.ptp(y), 1e-9) * nbins).astype(int), nbins - 1)
    zmax = np.full(nbins, -np.inf)
    zmin = np.full(nbins, np.inf)
    np.maximum.at(zmax, b, p[:, 2])
    np.minimum.at(zmin, b, p[:, 2])
    return ys, xs, p[:, 2] >= (zmax[b] + zmin[b]) / 2
