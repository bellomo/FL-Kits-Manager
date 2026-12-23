"""A real mark on cloth of another colour, so that it reads and is still itself.

It is looked at piece by piece (what is joined together). A picture or a plate (more colours in one piece, or letters
cut out of it) keeps its colours, and gets a white or black line round it where the cloth would swallow its edge. What
is of one colour (letters, simple shapes) becomes white or black when the cloth swallows it: the letters
of a word together, or in the colour the rest of the word keeps."""

import numpy as np
from scipy import ndimage

from flkm.fantasy.colour import BLACK, LUM, WHITE, lum

READS, EDGE_READS = 150, 100  # how far from the cloth a colour must be: letters, and the edge of a picture
OTHER = 90  # two colours further apart than this are two colours
LINE = 0.012  # the line round a picture, in parts of the mark's longer side


def standout(c, cloth):
    """how much a colour stands out: mostly by lightness"""
    return np.abs((c - cloth) @ LUM) + 0.2 * np.abs(c - cloth).sum(-1)


def readable(mark, cloth) -> np.ndarray | None:
    """mark: RGBA as floats; cloth: its colour. The mark for that cloth (larger, same middle, when a line goes round
    it), or None when it reads as it is"""
    lab, _ = ndimage.label(mark[..., 3] > 60)
    pieces = [_Piece(mark, lab, i, box) for i, box in enumerate(ndimage.find_objects(lab), 1)]
    for word in words(pieces):
        if len(word) > 2 and 3 * sum(not p.picture for p in word) >= len(word):
            for p in word:  # a little of another colour in a letter: left by the cut
                p.picture = p.picture and p.other > 0.25
                p.plate = p.plate and p.picture
    pictures = [p for p in pieces if p.picture]
    covered = np.zeros(lab.shape, bool)
    for p in pictures:
        covered[p.box] |= p.full
    letters = [p for p in pieces if not p.picture and covered[p.box][p.mask].mean() < 0.8]
    ink = _ink(letters, cloth, sum(p.size for p in pieces))
    lost, swallowed = _lost(letters, cloth), _swallowed(pictures, cloth)
    if not lost and not swallowed:
        return None
    out = mark.copy()
    for p, colour in lost:
        out[p.box][..., :3][p.mask] = ink if colour is None else colour
    return _lined(out, swallowed, ink) if swallowed else out


class _Piece:
    def __init__(self, mark, lab, i, box):
        self.box, self.mask = box, lab[box] == i
        colours, solid = mark[box][..., :3], self.mask & (mark[box][..., 3] > 200)
        solid = solid if solid.any() else self.mask
        self.size, self.colour = int(solid.sum()), np.median(colours[solid], axis=0)
        self.full = ndimage.binary_fill_holes(self.mask)
        self.height = box[0].stop - box[0].start
        other = solid & (np.linalg.norm(colours - self.colour, axis=-1) > OTHER)
        other = ndimage.binary_opening(other, iterations=2 if min(self.mask.shape) > 40 else 1)  # not just its edges
        holes = ndimage.label(self.full & ~self.mask)[1]
        self.plate = bool(
            holes >= 3
            and self.full.sum() > 0.04 * lab.size
            and self.mask.sum() > 0.45 * self.full.sum()
            and self.full.mean() > 0.55
        )
        self.other = float(other.sum() / self.size)
        self.picture = self.plate or bool(self.size > max(400, 0.001 * lab.size) and self.other > 0.08)
        inside = ndimage.binary_erosion(np.pad(self.full, 1), iterations=4)[1:-1, 1:-1]
        self.rim = colours[solid & ~inside]


def words(pieces) -> list[list]:
    """pieces side by side, of about the same height"""
    out = []
    for p in sorted(pieces, key=lambda p: p.box[1].start):
        for word in out:
            (ys, xs), last = p.box, word[-1]
            both = min(ys.stop, last.box[0].stop) - max(ys.start, last.box[0].start)
            low, high = sorted((p.height, last.height))
            if both > 0.6 * low > 0.3 * high and -0.3 * high < xs.start - last.box[1].stop < 0.9 * high:
                word.append(p)
                break
        else:
            out.append([p])
    return out


def _ink(letters, cloth, whole) -> np.ndarray:
    """white or black for what the cloth swallows: white on dark cloth, and beside white letters that read"""
    pale = sum(p.size for p in letters if lum(p.colour) > 190 and standout(p.colour, cloth) >= READS)
    return np.array(WHITE if lum(cloth) <= 128 or pale > 0.2 * whole else BLACK, np.float32)


def _lost(letters, cloth) -> list:
    """[(letter, colour)] to print in another colour: all those of one colour, or none of them. The colour is the one
    most of its word keeps, or None"""
    weak = {id(p): bool(standout(p.colour, cloth) < READS) for p in letters}
    groups = []
    for p in sorted(letters, key=lambda p: -p.size):
        near = (g for g in groups if np.linalg.norm(g[0].colour - p.colour) < OTHER)
        group = next(near, None)
        if group is None:
            groups.append([p])
        else:
            group.append(p)
    longer = [w for w in words(letters) if len(w) > 2]
    out = {}
    for group in (*groups, *(w for w in longer if _one_colour(w))):  # the word has the last say
        whole = sum(p.size for p in group)
        change = sum(p.size for p in group if weak[id(p)]) > 0.35 * whole
        out |= {id(p): change for p in group}
    colours = {}
    for word in longer:
        kept = [p for p in word if not out[id(p)] and not weak[id(p)]]
        if 2 * sum(p.size for p in kept) > sum(p.size for p in word):
            colours |= {id(p): max(kept, key=lambda p: p.size).colour for p in word}
    return [(p, colours.get(id(p))) for p in letters if out[id(p)]]


def _one_colour(word) -> bool:
    middle = np.median([p.colour for p in word], axis=0)
    return all(np.linalg.norm(p.colour - middle) < 1.4 * OTHER for p in word)


def _swallowed(pictures, cloth) -> list:
    """the pictures whose edge the cloth swallows, with the others of the same word"""
    out = {id(p): bool((standout(p.rim, cloth) < EDGE_READS).mean() > 0.2) for p in pictures}
    for word in words(pictures):
        if len(word) > 2 and 2 * sum(out[id(p)] for p in word) >= len(word):
            out |= {id(p): True for p in word}
    return [p for p in pictures if out[id(p)]]


def _lined(mark, pictures, ink) -> np.ndarray:
    """the mark with a line under those pieces, a little wider than they are"""
    width = max(3.0, LINE * max(mark.shape[:2]))
    pad = int(width) + 3
    edge, holes = np.zeros(mark.shape[:2], bool), np.zeros(mark.shape[:2], bool)
    for p in pictures:
        edge[p.box] |= p.mask
        if p.plate:
            holes[p.box] |= p.full & ~p.mask
    out, edge, holes = np.pad(mark, ((pad, pad), (pad, pad), (0, 0))), np.pad(edge, pad), np.pad(holes, pad)
    away = ndimage.gaussian_filter(ndimage.distance_transform_edt(~edge), width / 3)  # not the steps of a small cut
    line = np.clip(width - away + 0.5, 0, 1) * ~holes
    cover = out[..., 3] / 255
    whole = cover + line * (1 - cover)
    under = (line * (1 - cover))[..., None]
    out[..., :3] = (out[..., :3] * cover[..., None] + ink * under) / np.maximum(whole, 1e-3)[..., None]
    out[..., 3] = whole * 255
    return out
