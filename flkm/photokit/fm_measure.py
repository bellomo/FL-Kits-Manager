"""The shape of a Football Manager kit image template the app does not know, measured on many of its images (all of the
same drawing, at any size), to add it to fm_templates.py: its outline, its folds and its landmarks, in the 420 frame of
fm.py. Images of another shape than most are left out.

The landmarks of the right half are found on the outline; the armhole seam is the ridge of the mean colour edges: it
needs images whose sleeves have another colour than the body. The top of the seam and the armpit are a first guess, to
correct by eye before they go into fm_templates.py (WIDE's were)."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from flkm.photokit import PhotoKitError, fm

N = fm.SIZE
SAME = 0.95  # an image of the template overlaps the shape of most images this much


@dataclass
class Measured:
    images: int  # how many were of the template
    shape: np.ndarray  # the shirt, a mask
    outline: np.ndarray
    folds: np.ndarray  # the logarithm of how much lighter each pixel is
    edges: np.ndarray  # the mean colour edges
    seam: np.ndarray  # the right armhole seam, from the shoulder to the armpit
    landmarks: dict


def _images(folder) -> list[np.ndarray]:
    out = []
    for path in sorted(Path(folder).glob("*.png")):
        with Image.open(path) as im:
            if im.width == im.height:
                out.append(np.asarray(im.convert("RGBA").resize((N, N), Image.Resampling.BILINEAR), np.float32))
    if not out:
        raise PhotoKitError(f"no square pictures (PNG) in {folder}")
    return out


def _folds(images) -> np.ndarray:
    """per image the log lightness against its median; the median of all"""
    logs = []
    for a in images:
        light, solid = a[..., :3].mean(-1), a[..., 3] > 200
        logs.append(np.where(solid, np.log((light + fm.DARK) / (np.median(light[solid]) + fm.DARK)), np.nan))
    known = ~np.isnan(logs).all(0)
    out = np.zeros((N, N))
    out[known] = np.nanmedian(np.array(logs)[:, known], 0)
    return out


def _edges(images) -> np.ndarray:
    total = np.zeros((N, N))
    for a in images:
        lab = cv2.cvtColor(a[..., :3].astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
        steps = np.sqrt((cv2.Sobel(lab, cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(lab, cv2.CV_32F, 0, 1) ** 2).sum(-1))
        steps[cv2.erode((a[..., 3] > 128).astype(np.uint8), np.ones((5, 5))) == 0] = 0
        total += np.minimum(steps, 200)
    return total / len(images)


def _seam(edges, shape, axis: float, armpit) -> np.ndarray:
    """the ridge of the edges from the armpit up to the shoulder, inside the outer border"""
    seam = []
    for y in range(int(armpit[1]) - 2, 40, -4):
        xs = np.flatnonzero(shape[y])
        xs = xs[(xs >= int(axis) + 60) & (xs < xs[-1] - 6)] if len(xs) else xs
        if not len(xs):  # above the shoulder
            break
        seam.append((xs[np.argmax(edges[y, xs])], y))
    return np.array(seam[::-1], float)


def _landmarks(outline, shape) -> dict:
    columns = np.flatnonzero(shape.any(0))
    axis = (columns[0] + columns[-1]) / 2
    right = outline[outline[:, 0] > axis]
    x, y = right.T
    cuff_out = right[np.argmax(x - 0.2 * y)]
    low = right[(y > cuff_out[1]) & (y < cuff_out[1] + 80)]
    armpit = low[np.argmin(low[:, 0])]
    under = right[(y > cuff_out[1] - 10) & (y < armpit[1] + 40) & (x > armpit[0] + 5)]
    cuff_in = under[np.argmax(under[:, 1] - 0.3 * under[:, 0])]
    neck = int(axis + 38)
    return {
        "axis": axis,
        "neck": np.array([axis + 38, shape[:, neck].argmax()], float),
        "cuff_out": cuff_out,
        "cuff_in": cuff_in,
        "armpit": armpit,
        "hem_side": right[np.argmax(y + 0.5 * x)],
        "hem_mid": np.array([axis, np.flatnonzero(shape[:, int(axis)])[-1]], float),
    }


def measure(folder) -> Measured:
    images = _images(folder)
    masks = np.array([a[..., 3] > 128 for a in images])
    shape = masks.mean(0) > 0.5
    if not shape.any():
        raise PhotoKitError(f"no shirt most pictures of {folder} share")
    images = [a for a, m in zip(images, masks) if (m & shape).sum() > SAME * (m | shape).sum()]
    contours, _ = cv2.findContours(shape.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    outline = max(contours, key=len)[:, 0].astype(float)
    try:
        marks = _landmarks(outline, shape)
        edges = _edges(images)
        seam = _seam(edges, shape, marks["axis"], marks["armpit"])
        right = outline[outline[:, 0] > marks["axis"]]
        marks["seam_top"] = right[np.argmin(np.hypot(*(right - seam[0]).T))]  # where the ridge meets the outline
    except (ValueError, IndexError) as e:
        raise PhotoKitError(f"no shirt with sleeves in the pictures of {folder}") from e
    return Measured(len(images), shape, outline, _folds(images), edges, seam, marks)


def save(m: Measured, target) -> list[Path]:
    """the measures (npz) and, beside them, the folds as the picture fm_templates.Template.folds_file wants"""
    target = Path(target).with_suffix(".npz")
    np.savez(
        target, outline=m.outline, folds=m.folds, seam=m.seam, edges=m.edges, shape=m.shape, **m.landmarks
    )  # fmt: skip
    grey = np.where(m.shape, (128 + 127 * m.folds).round().clip(0, 255), 128).astype(np.uint8)
    Image.fromarray(grey, "L").save(target.with_suffix(".png"))
    return [target, target.with_suffix(".png")]
