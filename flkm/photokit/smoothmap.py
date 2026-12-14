"""A smooth, nearly affine map between two point sets, robust to bad points (pixel mapping of kits from photos).

Used for the torso: model outline and landmarks -> photo outline and landmarks. A thin-plate spline with strong
smoothing is an affine map plus a gentle bend, so straight lines stay straight or slightly curved, and the bumps of
the photo outline (folds) are not copied inside. Robust: iteratively reweighted (Huber), points that do not agree
with the others (a fold, a wrong landmark) lose weight.

    m = fit(src (n, 2), dst (n, 2), weights=None)  ->  m(points (k, 2)) -> (k, 2)
"""

import numpy as np
from scipy.interpolate import RBFInterpolator

LAMBDA = 1.0  # smoothing (coordinates normalised to unit size): higher = closer to affine
HUBER = 0.005  # residual (share of the size) above which a point weighs less
ROUNDS = 5
BLOCK = 200000  # points mapped at once (memory: the kernel matrix of a block)


class Map:
    def __init__(self, rbf, c, s):
        self.rbf, self.c, self.s = rbf, c, s

    def __call__(self, p) -> np.ndarray:
        p = (np.asarray(p, float) - self.c) / self.s
        out = np.empty((len(p), 2))
        for i in range(0, len(p), BLOCK):
            out[i : i + BLOCK] = self.rbf(p[i : i + BLOCK])
        return out * self.s + self.c


def fit(src, dst, weights=None, lam=LAMBDA, huber=HUBER, rounds=ROUNDS) -> Map:
    src, dst = np.asarray(src, float), np.asarray(dst, float)
    c = src.mean(0)
    s = float(np.ptp(src, 0).max()) or 1.0
    s_src, s_dst = (src - c) / s, (dst - c) / s
    w0 = np.ones(len(s_src)) if weights is None else np.asarray(weights, float)
    w = w0.copy()
    for _ in range(rounds):
        rbf = RBFInterpolator(s_src, s_dst, kernel="thin_plate_spline", degree=1, smoothing=lam / np.maximum(w, 1e-6))
        r = np.hypot(*(rbf(s_src) - s_dst).T)
        w = w0 * np.where(r < huber, 1.0, huber / np.maximum(r, 1e-9))
    return Map(rbf, c, s)
