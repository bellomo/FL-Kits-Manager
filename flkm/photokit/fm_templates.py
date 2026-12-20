"""Football Manager kit images of other templates than FC'12, laid on the FC'12 template for the FM mapping (fm.py).

Kit makers draw FM kit images on templates of their own: the shirt from the front again, every image of a template the
same drawing, but another outline, other sleeves and other folds. Such an image is laid on FC'12 before the FM mapping:
- the template is known by its shape (the image's outline overlaps the template's, at any size);
- its folds (the median of many of its images, like fm_folds.png) are taken away;
- a thin plate spline through pairs of points takes each pixel of the FC'12 image to its place on the image: the two
  outlines are cut at the same landmarks (middle of the collar, neck, top of the armhole seam, the cuff's two ends, the
  armpit, the hem's side and middle) and each piece is paired point by point along its length; so are the armhole
  seams and points down the middle; the left half mirrors the right;
- FC'12's folds are put on, for fm.unfold to take away, and the FC'12 shape is its outline.

  which(image) -> the Template of the image, None for FC'12 or another picture
  check(image) -> raises PhotoKitError for a picture of no known template (FC'12 included)
  to_fc12(image) -> the image on the FC'12 template (an FC'12 image as it is)
  shirt(meshes, photos, base, sess) -> fm.shirt with the front laid on FC'12

Templates (landmarks measured on the median of the template's images, in a 420 frame):
- WIDE: wider shirt, longer sleeves cut straight; 741 images of a pack of Austrian lower leagues, drawn at 200, 220,
  414 and 440 pixels, all of one shape and one set of folds.
"""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.interpolate import RBFInterpolator

from flkm.photokit import cutout, fm

SIZE = fm.SIZE  # the frame of the landmarks
PER_PIECE = 14  # points paired along each piece of the outlines and along the seam
MIDDLE = 8  # points paired down the middle of the shirt


@dataclass(frozen=True)
class Template:
    name: str
    outline: tuple  # the shirt, a polygon
    axis: float  # the column it is symmetric about
    top: float  # the top of the collar on the axis
    hem: float  # the bottom of the hem on the axis
    neck: tuple  # the right side of the collar's top
    cuff_out: tuple  # the right cuff's outer end
    cuff_in: tuple  # its inner end
    armpit: tuple  # the right armpit, where the seam ends
    hem_side: tuple  # the right end of the hem
    seam: tuple  # the right armhole seam, from the shoulder to the armpit
    folds_file: str  # grey: how much lighter or darker each pixel is, (grey - 128) / 127 the logarithm

    def landmarks(self) -> tuple:
        """the right half's outline is cut at these, in this order"""
        return (
            (self.axis, self.top), self.neck, self.seam[0], self.cuff_out, self.cuff_in, self.armpit,
            self.hem_side, (self.axis, self.hem),
        )  # fmt: skip


FC12 = Template(
    "FC'12", fm.OUTLINE, fm.AXIS, 20, 398, (247, 24), fm.CUFF[0], fm.CUFF[-1], fm.SEAM[-1], (302, 382), fm.SEAM, ""
)
WIDE = Template(
    "wide",
    (
        (171, 16), (157, 27), (100, 49), (79, 63), (36, 141), (30, 156), (30, 165), (55, 184), (71, 192), (83, 195),
        (91, 194), (107, 172), (111, 172), (114, 176), (119, 198), (114, 322), (106, 379), (106, 390), (109, 394),
        (122, 400), (152, 407), (230, 405), (261, 408), (290, 402), (307, 396), (313, 390), (305, 322), (300, 197),
        (305, 175), (308, 172), (312, 172), (328, 194), (342, 194), (362, 185), (383, 171), (389, 165), (389, 157),
        (375, 126), (343, 68), (329, 54), (268, 30), (248, 16), (216, 19),
    ),
    209.5, 19, 405, (247, 17), (389, 157), (331, 195), (308, 172), (307, 396),
    (
        (323, 55), (321, 70), (319, 82), (315, 94), (310, 106), (307, 118), (306, 135), (305, 155), (306, 165),
        (308, 172),
    ),
    "fm_wide_folds.png",
)  # fmt: skip
TEMPLATES = (WIDE,)


def silhouette(t: Template, size: int) -> np.ndarray:
    out = np.zeros((size, size), np.uint8)
    pts = (np.array(t.outline) + 0.5) * size / SIZE - 0.5
    cv2.fillPoly(out, [pts.round().astype(np.int32)], 1)
    return out > 0


def folds(t: Template, size: int) -> np.ndarray:
    """the template's folds in an image of that size: the logarithm of how much lighter each pixel is"""
    with Image.open(Path(__file__).parent / t.folds_file) as im:
        grey = np.asarray(im.convert("L"), np.float32)
    out = (grey - 128) / 127
    return out if size == SIZE else cv2.resize(out, (size, size), interpolation=cv2.INTER_LINEAR)


def which(img) -> Template | None:
    mask = cutout.alpha_mask(img)
    if mask is None or img.width != img.height:
        return None
    for t in TEMPLATES:
        shape = silhouette(t, img.width)
        if (mask & shape).sum() >= fm.SAME_SHAPE * (mask | shape).sum():
            return t
    return None


def check(img) -> None:
    if which(img) is None:
        fm.check(img)


def _along(poly, n):
    p = np.asarray(poly, float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    t = np.linspace(0, s[-1], n)
    return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]


def _outline_piece(c, a, b, axis):
    """the outline c from the point nearest a to the one nearest b, the way that stays in the right half"""
    n = len(c)
    i, j = (int(np.argmin(np.hypot(*(c - p).T))) for p in (a, b))
    ways = [c[(i + np.arange((j - i) % n + 1)) % n], c[(i - np.arange((i - j) % n + 1)) % n]]
    return min(ways, key=lambda w: (w[:, 0] < axis - 1).sum())


def _points(t: Template) -> np.ndarray:
    """the template's paired points, both halves, as places from the middle of the top"""
    big = 4  # the outline traced at 4 times the frame, for points between the polygon's corners
    cs, _ = cv2.findContours(silhouette(t, SIZE * big).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = (max(cs, key=len)[:, 0].astype(float) + 0.5) / big - 0.5
    marks = np.array(t.landmarks(), float)
    pieces = [_along(_outline_piece(c, a, b, t.axis), PER_PIECE) for a, b in zip(marks, marks[1:])]
    pieces.append(_along(t.seam, PER_PIECE))
    pieces.append(np.c_[np.full(MIDDLE, t.axis), np.linspace(t.top + 40, t.hem - 30, MIDDLE)])
    right = np.concatenate(pieces) - [t.axis, 0]
    return np.concatenate([right, right * [-1, 1]])


@cache
def _map(t: Template) -> np.ndarray:
    """for each pixel of a 420 FC'12 image, its place on an image of the template"""
    spline = RBFInterpolator(_points(FC12), _points(t), kernel="thin_plate_spline", smoothing=1.0)
    ys, xs = np.mgrid[0:SIZE, 0:SIZE].astype(float)
    here = np.c_[xs.ravel() - FC12.axis, ys.ravel()]
    return (spline(here) + [t.axis, 0]).reshape(SIZE, SIZE, 2).astype(np.float32)


def to_fc12(img: Image.Image) -> Image.Image:
    t = which(img)
    if t is None:
        return img
    size = img.width
    k = size / SIZE
    px = np.asarray(img.convert("RGBA"), np.float32)
    flat = (px[..., :3] + fm.DARK) / np.exp(folds(t, size))[..., None] - fm.DARK
    flat = cutout.spread(flat, px[..., 3] >= cutout.OPAQUE)  # the edges take the cloth, not the background
    place = cv2.resize(_map(t), (size, size), interpolation=cv2.INTER_LINEAR) * k + (k - 1) / 2
    laid = cv2.remap(flat, place[..., 0], place[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    shaded = (laid + fm.DARK) * np.exp(fm.folds(size))[..., None] - fm.DARK
    alpha = fm.silhouette(size) * 255.0
    return Image.fromarray(np.dstack([np.clip(shaded, 0, 255), alpha]).round().astype(np.uint8), "RGBA")


def shirt(meshes, photos: dict, base, sess):
    return fm.shirt(meshes, photos | {"front": to_fc12(photos["front"])}, base, sess)
