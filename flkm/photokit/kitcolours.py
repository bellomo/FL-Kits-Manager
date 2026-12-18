"""The kit's colours from the texels of the seen torso front (pixel mapping of kits from photos): the main colour (for
the plain back) and the number colour.

User rules (11/12): main = the dominant colour, or on a striped or hooped shirt the lighter stripe colour; number =
the kit's other, darker colour, black or white when it would not be readable on the shirt. Sleeves (15/12): plain, in
the colour they have on the photo.
"""

import cv2
import numpy as np

NUMBER_MIN_CONTRAST = 2.5  # WCAG contrast ratio shirt/number below this: the number is black or white
NUMBER_BLACK = np.array((15.0, 15.0, 15.0))
NUMBER_WHITE = np.array((250.0, 250.0, 250.0))


def to_lab(rgb) -> np.ndarray:
    """RGB (n, 3) 0..255 -> Lab (L 0..100, a/b centred)"""
    u8 = np.clip(np.asarray(rgb, float), 0, 255).astype(np.uint8)
    lab = cv2.cvtColor(u8[:, None, :], cv2.COLOR_RGB2LAB)[:, 0, :].astype(float)
    lab[:, 0] *= 100.0 / 255.0
    lab[:, 1:] -= 128.0
    return lab


def _cells(q: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """np.unique(q, axis=0) with the inverse and the counts, for (n, 3) integers in a small range (Lab cells):
    counted, not sorted (a texture has millions of texels)"""
    low = q.min(0)
    shape = tuple(q.max(0) - low + 1)
    code = np.ravel_multi_index(tuple((q - low).T), shape)
    counts = np.bincount(code, minlength=int(np.prod(shape)))
    used = np.flatnonzero(counts)
    place = np.zeros(len(counts), int)
    place[used] = np.arange(len(used))
    return np.stack(np.unravel_index(used, shape), 1) + low, place[code], counts[used]


def dominant_colour(rgb, step=8.0) -> np.ndarray:
    """the most common colour: Lab in `step` cells, the fullest cell with its neighbours; their median RGB"""
    rgb = np.asarray(rgb, float)
    q = np.floor(to_lab(rgb) / step).astype(int)
    keys, inv, cnt = _cells(q)
    if len(keys) <= 4000:
        near = np.abs(keys[:, None, :] - keys[None, :, :]).max(2) <= 1
    else:
        near = np.eye(len(keys), dtype=bool)
    best = int(np.argmax(near.astype(float) @ cnt))
    return np.median(rgb[near[best][inv]], 0)


def stripe_colours(img, mask, de=20.0, min_share=0.2, min_changes=4, purity=0.8):
    """the two colours (RGB) if the masked area (UV image, rows = height) is striped: two colours alternating at
    least `min_changes` times across most rows (vertical stripes) or down most columns (hoops), each line along the
    stripes keeping one colour (`purity`; not a camouflage print). Else None."""
    rgb = img[mask].astype(float)
    if len(rgb) < 50:
        return None
    lab = to_lab(rgb)
    c1 = dominant_colour(rgb)
    l1 = to_lab(c1[None])[0]
    far = np.linalg.norm(lab - l1, axis=1) > de
    if far.mean() < min_share:
        return None
    c2 = dominant_colour(rgb[far])
    l2 = to_lab(c2[None])[0]
    d1, d2 = np.linalg.norm(lab - l1, axis=1), np.linalg.norm(lab - l2, axis=1)
    lab_id = np.where(np.minimum(d1, d2) > de, -1, (d2 < d1).astype(int))
    if (lab_id == 1).mean() < min_share:
        return None
    ids = np.full(mask.shape, -1)
    ids[mask] = lab_id

    def across(m):  # rows of m cross the stripes, columns run along them
        ch = [np.count_nonzero(np.diff(v)) for v in (row[row >= 0] for row in m) if len(v) >= 10]
        if not ch or np.median(ch) < min_changes:
            return False
        pur = [max((v == 0).mean(), (v == 1).mean()) for v in (col[col >= 0] for col in m.T) if len(v) >= 10]
        return bool(pur) and np.median(pur) >= purity

    if across(ids) or across(ids.T):
        return c1, c2
    return None


def contrast_ratio(a, b) -> float:
    """the WCAG contrast ratio (1..21) of two RGB colours"""

    def lum(c):
        c = np.asarray(c, float) / 255.0
        c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    la, lb = lum(a), lum(b)
    return float((max(la, lb) + 0.05) / (min(la, lb) + 0.05))


def black_or_white(c) -> np.ndarray:
    return max((NUMBER_BLACK, NUMBER_WHITE), key=lambda x: contrast_ratio(c, x))


def two_colours(tex, mask, de=20.0, min_share=0.03):
    """(main colour, other colour or None) of the texels in mask: striped -> (lighter, darker stripe), else
    (dominant, dominant of what is more than `de` from it if it covers at least `min_share`). (None, None) for an
    empty mask."""
    if not mask.any():
        return None, None
    img = np.asarray(tex, float)
    st = stripe_colours(img, mask)
    if st is not None:
        a, b = sorted(st, key=lambda c: -to_lab(np.asarray(c)[None])[0, 0])
        return a, b
    rgb = img[mask]
    main = dominant_colour(rgb)
    far = np.linalg.norm(to_lab(rgb) - to_lab(main[None])[0], axis=1) > de
    return main, (dominant_colour(rgb[far]) if far.mean() >= min_share else None)


def kit_pair(tex, mask):
    """(lighter, darker) of the kit's two colours, for the shorts and socks without photos (user rule 11/12: socks
    lighter, shorts darker). The kit's own colours, no contrast check; a one-colour shirt is paired with black or
    white. (None, None) for an empty mask."""
    a, b = two_colours(tex, mask)
    if a is None:
        return None, None
    if b is None:
        b = black_or_white(a)
    la, lb = to_lab(np.array([a, b]))[:, 0]
    return (a, b) if la >= lb else (b, a)


WIDE = 0.015  # of the texture's side: what is narrower (lines, trims, letters) is not a colour for shorts and socks
WIDE_MIN_SHARE = 0.06  # of the shirt's front: a colour for the shorts and socks covers at least this much of it
WIDE_DE = 9.0  # the wide areas of a colour are not farther from it (Lab, median): else they are a shade between others


def wide_pair(tex, mask, de=20.0):
    """kit_pair for a shirt with its sponsor on it (FM images): only the colours in wide areas count, not those of thin
    lines, trims and small prints, nor the shades between two colours (gradients, the sides no photo shows); a shirt
    with one such colour has it on the shorts and socks too."""
    colours = palette(tex, mask, de=de)
    if not colours:
        return None, None
    img = np.asarray(tex, np.float32)
    lab = np.zeros(img.shape, np.float32)
    lab[mask] = to_lab(img[mask])
    kernel = np.ones((max(3, round(WIDE * mask.shape[0])),) * 2, np.uint8)
    share = []
    for c in colours:
        far = np.linalg.norm(lab - to_lab(c[None])[0], axis=2)
        wide = cv2.morphologyEx((mask & (far <= de)).astype(np.uint8), cv2.MORPH_OPEN, kernel) > 0
        share.append(wide.sum() / mask.sum() if wide.any() and np.median(far[wide]) <= WIDE_DE else 0.0)
    order = [i for i in np.argsort(share)[::-1][:2] if share[i] >= WIDE_MIN_SHARE] or [0]
    pair = sorted((colours[i] for i in order), key=lambda c: -to_lab(c[None])[0, 0])
    return pair[0], pair[-1]


SLEEVE_DE = 25.0  # a sleeve colour this near (Lab) to a colour of the shirt is that colour, in shade
SLEEVE_MAIN_SHARE = 0.3  # the main colour on at least this share of the sleeves: they are striped, main stays
SLEEVE_MIN_SHARE = 0.05  # the sleeves' colour is read when at least this share of them was seen


def sleeve_colour(tex, seen, sleeves, main, colours) -> np.ndarray:
    """the colour of the plain sleeves: the most common one of their texels that a photo shows, as the nearest of the
    shirt's colours (main first, then `colours`) when it is close to one; main when the sleeves were hardly seen or
    have it too (striped sleeves)"""
    m = seen & sleeves
    if not m.any() or m.sum() < SLEEVE_MIN_SHARE * sleeves.sum():
        return main
    rgb = np.asarray(tex, float)[m]
    own = dominant_colour(rgb)
    kit = np.array([main, *colours], float)
    d = np.linalg.norm(to_lab(kit) - to_lab(own[None])[0], axis=1)
    has_main = np.linalg.norm(to_lab(rgb) - to_lab(kit[:1])[0], axis=1) <= SLEEVE_DE
    if d[0] <= SLEEVE_DE or has_main.mean() >= SLEEVE_MAIN_SHARE:
        return main
    return kit[d.argmin()] if d.min() <= SLEEVE_DE else own


PALETTE_MAX = 4  # the kit's colours offered for the shorts and socks


def palette(tex, mask, n=PALETTE_MAX, de=20.0, min_share=0.03) -> list[np.ndarray]:
    """the kit's colours (RGB), most common first: the dominant colour of the texels in mask, then the dominant colour
    of what is more than `de` from every colour found, while that covers at least `min_share` of the texels; at most
    n. [] for an empty mask."""
    if not mask.any():
        return []
    rgb = np.asarray(tex, float)[mask]
    lab = to_lab(rgb)
    left = np.ones(len(rgb), bool)
    out: list[np.ndarray] = []
    while len(out) < n and left.sum() >= min_share * len(rgb):
        c = dominant_colour(rgb[left])
        out.append(c)
        left &= np.linalg.norm(lab - to_lab(c[None])[0], axis=1) > de
    return out


def kit_colours(tex, mask):
    """(main colour, number colour) of the texels in mask (the seen torso front); (None, None) for an empty mask"""
    main, num = two_colours(tex, mask)
    if main is None:
        return None, None
    if num is None or contrast_ratio(main, num) < NUMBER_MIN_CONTRAST:  # unreadable: black or white
        num = black_or_white(main)
    return main, num


TONE_DE = 50.0  # the same colour on two photos in two tones: at most this far apart (Lab; 74389: 43, an orange
# front photo and its back photo in shade, brown)
TONE_MIN_SHARE = 0.05  # a side's colours for the tones: at least this share of it (the front and back meet at
# the sides, where a few texels of the other side's colour are)
SAME_TONE_DE = 3.0  # closer than this: one tone, nothing to choose


def side_colours(tex, mask, min_share=TONE_MIN_SHARE, de=20.0) -> list[np.ndarray]:
    """the colours of one side of the shirt for its tones: the palette's colours that cover at least min_share of the
    texels in mask each (within de of them)"""
    lab = to_lab(np.asarray(tex, float)[mask]) if mask.any() else None
    out = []
    for c in palette(tex, mask):
        near = np.linalg.norm(lab - to_lab(np.asarray(c, float)[None])[0], axis=1) <= de
        if near.mean() >= min_share:
            out.append(c)
    return out


def match_tones(front: list, back: list, de=TONE_DE) -> list[tuple[np.ndarray, np.ndarray]]:
    """the colours seen on the front and on the back of the shirt in two tones (photos taken in other light): each
    front colour (most common first) with the nearest back colour not taken, when it is within de; the pairs whose
    tones are the same (closer than SAME_TONE_DE) are left out"""
    left = list(back)
    pairs = []
    for f in front:
        if not left:
            break
        d = [float(np.linalg.norm(to_lab(f[None])[0] - to_lab(b[None])[0])) for b in left]
        i = int(np.argmin(d))
        if d[i] <= de:
            b = left.pop(i)
            if d[i] >= SAME_TONE_DE:
                pairs.append((f, b))
    return pairs


def shift_tone(tex, mask, src, dst, de=20.0) -> np.ndarray:
    """the texture (a copy) with the texels in mask within de of colour src moved by dst - src (their shading kept)"""
    out = np.asarray(tex, float).copy()
    ys, xs = np.nonzero(mask)
    lab = to_lab(out[ys, xs])
    near = np.linalg.norm(lab - to_lab(np.asarray(src, float)[None])[0], axis=1) <= de
    out[ys[near], xs[near]] = np.clip(out[ys[near], xs[near]] + (np.asarray(dst, float) - src), 0, 255)
    return out
