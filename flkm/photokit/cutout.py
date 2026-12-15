"""The garment cut out of a product photo, for the pixel mapping of kits from photos.

    prepare(img, session()) -> (white-balanced photo, garment mask, info)

a picture with a transparent background is cut out already: its opaque pixels are the garment (a soft shadow around
      it is not), no white balance; small pictures are made larger first.

mask: the U2-Net silhouette (u2net.onnx run with onnxruntime, the same steps as rembg's u2net session), refined with
      the pixels near its border that clearly differ from the backdrop (coloured sleeve bands the network drops) and
      with its holes filled; GrabCut from the backdrop when the model is not there.
check: mask_quality() -> [] or flags ("empty", "asymmetric", "sparse", "blocky").
white balance: only on a neutral (grey or white) backdrop; green, black or coloured backdrops are left alone.

The model (168 MB) is not in the repository: the exe has it in flkm/photokit/models (the build adds it); FLKM_U2NET
can name another copy of it.
"""

import os
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image
from scipy import ndimage

MODEL_FILE = Path(__file__).parent / "models" / "u2net.onnx"
SIZE = 320  # the network's input
SMALL = 1200  # transparent pictures smaller than this are made larger (folds and logos are measured in pixels)
OPAQUE = 250  # alpha from which a pixel of a transparent picture is the garment
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)

_session = None


def model_path() -> Path | None:
    """u2net.onnx: the file FLKM_U2NET names, else the app's own; None without one"""
    named = os.environ.get("FLKM_U2NET")
    if named and Path(named).is_file():
        return Path(named)
    return MODEL_FILE if MODEL_FILE.is_file() else None


def session():
    """the U2-Net session (opened once, on the CPU), or None without the model"""
    global _session
    if _session is None:
        path = model_path()
        if path is None:
            return None
        _session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return _session


def u2net_mask(img: Image.Image, sess) -> np.ndarray:
    """the garment's silhouette, a boolean array of the photo's size"""
    rgb = img.convert("RGB")
    a = np.array(rgb.resize((SIZE, SIZE), Image.LANCZOS)).astype(float)
    a /= max(a.max(), 1e-6)
    a = ((a - MEAN) / STD).transpose(2, 0, 1)[None].astype(np.float32)
    pred = sess.run(None, {sess.get_inputs()[0].name: a})[0][0, 0]
    lo, hi = pred.min(), pred.max()
    pred = (pred - lo) / (hi - lo) if hi > lo else np.zeros_like(pred)
    mask = Image.fromarray((pred.clip(0, 1) * 255).astype(np.uint8), "L").resize(rgb.size, Image.LANCZOS)
    return np.array(mask) > 127


def grabcut_mask(rgb: np.ndarray, work: int = 900) -> np.ndarray:
    """the garment by GrabCut, seeded with a flood fill of the backdrop from the photo's border"""
    h, w = rgb.shape[:2]
    sc = min(1.0, work / max(h, w))
    small = cv2.resize(rgb, (max(1, round(w * sc)), max(1, round(h * sc))), interpolation=cv2.INTER_AREA)
    bgr = cv2.cvtColor(small, cv2.COLOR_RGB2BGR)
    sh, sw = bgr.shape[:2]
    flood = np.zeros((sh + 2, sw + 2), np.uint8)
    flags = 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8)
    step = max(1, min(sh, sw) // 60)
    border = [(x, 0) for x in range(0, sw, step)] + [(x, sh - 1) for x in range(0, sw, step)]
    border += [(0, y) for y in range(0, sh, step)] + [(sw - 1, y) for y in range(0, sh, step)]
    for x, y in border:
        if not flood[y + 1, x + 1]:
            cv2.floodFill(bgr, flood, (x, y), 0, (4, 4, 4), (4, 4, 4), flags)
    bg = flood[1:-1, 1:-1] > 0
    gc = np.where(bg, cv2.GC_PR_BGD, cv2.GC_PR_FGD).astype(np.uint8)
    b = max(2, sw // 100)
    gc[:b, :], gc[-b:, :], gc[:, :b], gc[:, -b:] = cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD
    inner = cv2.erode((~bg).astype(np.uint8), np.ones((15, 15), np.uint8))
    gc[inner > 0] = cv2.GC_FGD
    if (gc == cv2.GC_FGD).any():
        cv2.grabCut(bgr, gc, None, np.zeros((1, 65)), np.zeros((1, 65)), 5, cv2.GC_INIT_WITH_MASK)
    m = ((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD)).astype(np.uint8)
    return cv2.resize(m, (w, h), interpolation=cv2.INTER_NEAREST) > 0


def solid(m: np.ndarray) -> np.ndarray:
    """the largest outer contour of a mask that is not empty, filled (no holes)"""
    cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = np.zeros(m.shape, np.uint8)
    cv2.drawContours(out, [max(cs, key=cv2.contourArea)], -1, 1, -1)
    return out > 0


def backdrop(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """the median colour of the backdrop (pixels well away from the garment; all of them when there are none)"""
    k = max(3, (max(mask.shape) // 40) | 1)
    far = ~cv2.dilate(mask.astype(np.uint8), np.ones((k, k), np.uint8)).astype(bool)
    px = rgb[far] if far.any() else rgb.reshape(-1, 3)
    return np.median(px, axis=0)


def _lab(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)


def refine(mask, rgb, near=0.02, dist=28, max_part=0.25) -> np.ndarray:
    """the mask with the regions touching it that clearly differ from the backdrop (each at most max_part of the
    mask's area, so a large shadow is not taken), then its holes filled"""
    if not mask.any():
        return mask
    bgl = _lab(np.uint8(backdrop(rgb, mask))[None, None])[0, 0]
    diff = np.sqrt(((_lab(rgb) - bgl) ** 2).sum(-1)) > dist
    k = max(3, int(near * max(mask.shape)) | 1)
    zone = cv2.dilate(mask.astype(np.uint8), np.ones((k, k), np.uint8)).astype(bool)
    _, labels, stats, _ = cv2.connectedComponentsWithStats((diff & ~mask).astype(np.uint8), connectivity=8)
    touching = np.unique(labels[zone & diff & ~mask])
    limit = max_part * mask.sum()
    keep = [i for i in touching if i and stats[i, cv2.CC_STAT_AREA] <= limit]
    m = (mask | np.isin(labels, keep)).astype(np.uint8)
    c = max(3, (max(mask.shape) // 150) | 1)
    return solid(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((c, c), np.uint8)))


def mask_quality(mask: np.ndarray) -> list[str]:
    """how plausible the silhouette of a shirt is: [] when fine, else flags"""
    if mask.sum() < 0.01 * mask.size:
        return ["empty"]
    ys, xs = np.nonzero(mask)
    box = mask[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    flags = []
    mirror = box[:, ::-1]
    if (box & mirror).sum() / (box | mirror).sum() < 0.85:
        flags.append("asymmetric")
    fill = box.mean()
    if fill < 0.45:
        flags.append("sparse")
    if fill > 0.97:
        flags.append("blocky")
    return flags


def white_balance(rgb, mask, max_chroma=12, max_gain=0.15) -> tuple[np.ndarray, dict]:
    """the colour cast taken away with a grey or white backdrop: (rgb, info)"""
    bg = backdrop(rgb, mask)
    lab = _lab(np.uint8(bg)[None, None])[0, 0]
    chroma = float(np.hypot(lab[1] - 128, lab[2] - 128))
    info = {"applied": False, "backdrop": [round(float(v)) for v in bg], "chroma": round(chroma, 1)}
    if chroma > max_chroma or bg.mean() < 60:
        return rgb, info
    gains = bg.mean() / np.maximum(bg, 1)
    if np.abs(gains - 1).max() > max_gain:
        return rgb, info
    out = np.clip(rgb.astype(np.float32) * gains, 0, 255).round().astype(np.uint8)
    info.update(applied=True, gains=[round(float(g), 3) for g in gains])
    return out, info


def alpha_mask(img: Image.Image) -> np.ndarray | None:
    """the garment of a picture with a transparent background; None without one"""
    if not img.has_transparency_data:
        return None
    opaque = np.asarray(img.convert("RGBA"))[..., 3] >= OPAQUE
    edge = np.concatenate([opaque[0], opaque[-1], opaque[:, 0], opaque[:, -1]])
    if edge.mean() > 0.5 or opaque.mean() < 0.05:  # a photo with a stray alpha channel
        return None
    return solid(opaque)


def spread(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """rgb with every pixel outside the mask taking the colour of the nearest one inside"""
    near = ndimage.distance_transform_edt(~mask, return_distances=False, return_indices=True)
    return rgb[near[0], near[1]]


def prepare(img: Image.Image, sess) -> tuple[Image.Image, np.ndarray, dict]:
    """(the photo white-balanced, the garment's mask, info: which mask, its flags, the white balance); sess: the
    U2-Net session, or None for GrabCut"""
    m = alpha_mask(img)
    if m is not None:
        out = Image.fromarray(spread(np.asarray(img.convert("RGB")), m))  # spread first: no dark edge when resized
        if max(img.size) < SMALL:
            k = SMALL / max(img.size)
            out = out.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
            m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize(out.size, Image.BILINEAR)) >= 128
        return out, m, {"mask": "alpha", "flags": mask_quality(m), "wb": {"applied": False}}
    rgb = np.asarray(img.convert("RGB"))
    m = u2net_mask(img, sess) if sess is not None else grabcut_mask(rgb)
    m = refine(m, rgb)
    out, wb = white_balance(rgb, m)
    info = {"mask": "u2net" if sess is not None else "grabcut", "flags": mask_quality(m), "wb": wb}
    return Image.fromarray(out), m, info
