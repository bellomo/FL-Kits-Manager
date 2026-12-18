"""The back of a shirt whose front alone is known (FM mapping without a back photo): made from the low part of the
front, the cloth under the sponsor.

  from_front(texture, front, back) -> (texture, kind)

The band of the front from BAND_LOW to BAND_HIGH of its height is read as one of KINDS:
- plain: the back stays as it is (also when only the sides have trims: they stay on the front);
- stripes: each column of the back in the colour of its column;
- hoops: each row in the colour of its row, repeated with the hoops' own step up to the shoulders when the sides of the
  front show that they go on so; else the rows higher up are the ones seen at the sides;
- pattern: the band itself, mirrored again and again upwards.
A low sponsor is not a pattern: it is in the middle only, the sides of the shirt go on without it. Nor is a drawing near
the hem: its colours are not seen higher on the shirt, and they are in one place only. Such a shirt has its stripes on
the back, or a plain one.

Everything is copied in the texture, column by column and row by row from the hem, as the game's own kits are drawn:
lines are straight there, and the shape of the body bends them a little. The front is upright in the texture, the back
upside down above it, so both go away from their hem.
"""

import numpy as np

KINDS = ("plain", "stripes", "hoops", "pattern")

# rows of the game's 2048 texture (parts of its side): the shoulder line, the hem of the front, the hem of the back
SHOULDER, HEM, BACK_HEM = 952 / 2048, 1855 / 2048, 48 / 2048
# parts of the front's height from the hem: above the small tags, under most sponsors
BAND_LOW, BAND_HIGH = 0.12, 0.42
TOP = 0.9  # the front is read up to here, only to see whether hoops go on
HIGHER = 0.72  # the cloth up to here tells a pattern from a drawing near the hem
PATTERN_HIGH = 0.32  # a pattern is copied as it is, so from lower down: some sponsors come down to 0.33
DIFFERENT = 18.0  # mean difference of R, G and B from which two colours are not the same
LINE = 12.0  # the same for the rows of hoops: thin lines are paler
SAG = 14 / 2048  # how much a line across may be lower or higher at the sides
SIDES = ((0.14, 0.32), (0.68, 0.86))  # where a line across must be seen too, parts of the width
EDGES = ((0.05, 0.2), (0.8, 0.95))  # the sides of the shirt, where no sponsor comes
SIDES_FIT = 0.7  # the part of the band's rows that the sides must have too
SPOTS = 0.65  # the part of the band's rows in one colour from which a column is a stripe
LETTERS = 110 / 2048  # the height of a line of letters
BOARD = (0.2, 0.75)  # where a sponsor's board is, parts of the rows read (BAND_LOW to HIGHER)

THIRDS = ((0.04, 0.3), (0.35, 0.65), (0.7, 0.96))  # left, middle and right of the width


def _differs(a, b) -> np.ndarray:
    return np.abs(a - b).mean(-1) > DIFFERENT


def _columns(band, part) -> np.ndarray:
    width = band.shape[1]
    return band[:, round(width * part[0]) : round(width * part[1])]


def _hoops(band, unit) -> np.ndarray | None:
    """the colour of each row when lines go across the whole shirt, else None; the rows of a low sponsor (in the middle
    only) take the cloth's colour"""
    n = len(band)
    middle = _columns(band, (0.38, 0.62))  # lines sag a little at the sides
    row = np.median(middle, 1)
    cloth = np.median(row, 0)
    other = np.abs(row - cloth).mean(1) > LINE
    across = other.copy()
    sag = max(1, round(SAG * unit))
    for part in SIDES:
        side = np.median(_columns(band, part), 1)
        same = np.zeros(n, bool)
        for k in range(-sag, sag + 1):
            same |= np.abs(np.roll(side, k, 0) - row).mean(1) < DIFFERENT
        far = np.abs(side - cloth).mean(1)
        near = np.array([far[max(0, i - sag) : i + sag + 1].max() for i in range(n)])
        across &= same & (near > 10)
    uneven = _differs(middle, row[:, None]).mean()
    sponsor = across.sum() <= 0.75 * other.sum()
    if across.mean() <= 0.025 or across.sum() <= 0.3 * other.sum() or uneven >= (0.15 if sponsor else 0.08):
        return None
    ends = np.array([[np.median(_columns(band, e), 1)] for e in EDGES])[:, 0]
    reach = np.abs(ends - cloth).mean(2).min(0)  # a sponsor's line ends before the sides
    reach = np.array([reach[max(0, i - sag) : i + sag + 1].max() for i in range(n)])
    across &= reach > 10
    if not across.any():
        return None
    row[other & ~across] = cloth
    return row


def _runs(flags) -> list[tuple[int, int]]:
    """(first, after the last) of each run of True"""
    edge = np.flatnonzero(np.diff(np.concatenate([[0], flags.astype(int), [0]])))
    return list(zip(edge[::2], edge[1::2]))


def _repeated(row, step, y) -> np.ndarray:
    """the colours of hoops at the rows y (from the band's low edge): the band's, then its last `step` rows again and
    again; without a step they go on in their last colour"""
    n = len(row)
    if step:
        y = np.where(y >= n, n - step + (y - n) % step, np.where(y < 0, y % step, y))
    return row[np.clip(y, 0, n - 1)]


def _goes_on(row, side, agree, unit) -> bool:
    """the hoops of the band are seen higher too, at their step, on the sides of the front (some may be
    under a sponsor)"""
    step = _step(row, unit)
    if not step:
        return False
    sag = round(SAG * unit)
    y = np.arange(len(row), len(side) - sag)
    real = np.stack([side[y + k] for k in range(-sag, sag + 1)])
    made = _repeated(row, step, y)
    same = (~_differs(real, made)).any(0)
    line = _differs(made, np.median(row, 0))
    seen = agree[y]
    return all((same & seen)[w].sum() >= part * max(1, (seen & w).sum()) for w, part in ((line, 0.4), (~line, 0.6)))


def _rows_above(row, whole, higher, unit) -> np.ndarray:
    """the hoops of the band; when they do not simply go on, also the real rows of the front above it, read at the sides
    where hardly any sponsor comes. Only `row` when the sides are not as the band (trims)"""
    n, sag = len(row), max(1, round(SAG * unit))
    sides = [np.median(_columns(whole, e), 1) for e in EDGES]
    side, agree = sum(sides) / 2, ~_differs(*sides)
    shifts = range(-sag, sag + 1)
    fits = [(~_differs(side[max(0, k) : n + k], row[max(0, -k) :]) & agree[max(0, k) : n + k]).mean() for k in shifts]
    k = shifts[int(np.argmax(fits))]  # how much higher the lines are at the sides
    good = np.flatnonzero(agree[n + k : higher])
    if max(fits) < SIDES_FIT or not len(good) or _goes_on(row, side, agree, unit):
        return row
    above = side[n + k : higher]
    out = np.concatenate([row, above[good[np.abs(np.arange(len(above))[:, None] - good).argmin(1)]]])
    strange = np.array([_differs(c, row).mean() > 0.98 for c in out])
    for a, b in _runs(strange):  # letters that reach the sides: a thin line inside one colour
        if b < len(out) and b - a < LETTERS * unit and not _differs(out[a - 1], out[b]):
            out[a:b] = out[a - 1]
    return out


def _is_board(row, band) -> bool:
    """the only lines of the shirt are where a sponsor's board is: above the cloth of the low rows, with cloth over
    it"""
    line = np.flatnonzero(_differs(row, np.median(row, 0)))
    return len(row) > band and len(line) > 0 and line[0] > BOARD[0] * len(row) and line[-1] < BOARD[1] * len(row)


def _all_hoops(row, whole, higher, unit) -> tuple[str, np.ndarray | None]:
    """what read() gives for a band with these hoops"""
    rows = _rows_above(row, whole, higher, unit)
    return ("plain", None) if _is_board(rows, len(row)) else ("hoops", rows)


def _without_sponsor(band, unit) -> tuple[str, np.ndarray] | None:
    """what a pattern is when it is only a low sponsor on the shirt: ("stripes", colour of each column) when the sides
    keep their colours from row to row, ("hoops", colour of each row) when both change together with it; else None"""
    left, right = (_columns(band, e) for e in EDGES)
    sides = np.concatenate([left, right], 1)
    if _differs(sides, np.median(sides, 0)).mean() < 0.06:
        high = max(3, round(12 / 2048 * unit))
        pieces = [band[i : i + high] for i in range(0, len(band) - high + 1, max(1, high // 3))]
        rows = [np.median(p, 0) for p in pieces]
        rows = [r for p, r in zip(pieces, rows) if _differs(p, r).mean() < 0.02]  # between two lines of the sponsor
        if not rows:
            return None
        alike = [sum(_differs(a, b).mean() < 0.03 for b in rows) for a in rows]
        return "stripes", rows[int(np.argmax(alike))]
    a, b = np.median(left, 1), np.median(right, 1)
    if _differs(sides, np.median(sides, 1)[:, None]).mean() < 0.08 and _differs(a, b).mean() < 0.08:
        return "hoops", (a + b) / 2
    return None


def _sample(pixels, n=1500) -> np.ndarray:
    pixels = pixels.reshape(-1, 3)
    return pixels if len(pixels) <= n else pixels[np.random.default_rng(0).choice(len(pixels), n, replace=False)]


def _share(colours, among) -> np.ndarray:
    """for each colour, the part of the pixels `among` that have it"""
    parts = np.array_split(colours, max(1, len(colours) // 500))
    return np.concatenate([(~_differs(c[:, None], among[None])).mean(1) for c in parts])


def _in_one_place(low, above, moving) -> bool:
    """a sponsor or a drawing, not a pattern, in the low rows: colours that the sides of the shirt above hardly have, in
    the middle only (a sponsor) or hardly at all in one third of the width (a drawing). moving: the part of the pixels
    that is not as its column: with most of them the shirt is spotted all over"""
    low = low[:: max(1, len(low) // 45), :: max(1, low.shape[1] // 150)]
    colours = low.reshape(-1, 3)
    often = 0.2 * _share(colours, _sample(low))
    sides = _sample(np.concatenate([_columns(above, e) for e in EDGES], 1))
    new = _share(colours, sides) < often
    sides = np.concatenate([sides, _sample(np.concatenate([_columns(low, e) for e in EDGES], 1))])
    middle_only = (_share(colours, sides) < often).reshape(low.shape[:2])
    share = new.mean()
    left, middle, right = (_columns(new.reshape(low.shape[:2]), t).mean() for t in THIRDS)
    least, most = min(left, middle, right), max(left, middle, right)
    sponsor = _columns(middle_only, (0.25, 0.75)).mean() > 0.1 or (share > 0.1 and middle > 2.2 * max(left, right))
    drawing = share > 0.04 and least <= 0.15 * most and moving < 0.6
    return bool(sponsor or drawing or (share > 0.6 and least < 0.5 * most))


def _under_prints(whole, part=0.55) -> np.ndarray | None:
    """the colour of each column over more than `part` of the height, so without sponsors; a column without such a
    colour takes the nearest one's. None when there are too many: the shirt has no stripes"""
    column = np.median(whole, 0)
    holds = 1 - _differs(whole, column).mean(0) > part
    if _columns(holds[None], (0.12, 0.88)).mean() < 0.5:
        return None
    good = np.flatnonzero(holds)
    return column[good[np.abs(np.arange(len(holds))[:, None] - good).argmin(1)]]


def _all_one(colours, part=(0.2, 0.8)) -> bool:
    """the columns between the sides are in one colour"""
    middle = _columns(colours[None], part)[0]
    return _differs(middle, np.median(middle, 0)).mean() < 0.03


def read(whole, rows, unit) -> tuple[str, np.ndarray | None]:
    """(kind, its colours) of a front (rows from the band's low edge up to TOP, columns, RGB) of a texture with side
    `unit`; rows: how many of them are the band, the part copied as a pattern and the cloth up to HIGHER. The colours:
    None for plain, one per column for stripes, one per row for hoops, the part copied for a pattern"""
    band_rows, pattern_rows, higher = rows
    band = whole[:band_rows]
    row = _hoops(band, unit)
    if row is not None:
        return _all_hoops(row, whole, higher, unit)
    low = _columns(band[: band_rows // 2], (0.2, 0.8))  # under any sponsor
    if _differs(low, np.median(low, (0, 1))).mean() < 0.03:
        return "plain", None
    column = np.median(band, 0)
    middle = (0.12, 0.88)
    moving = _differs(_columns(band, middle), _columns(column[None], middle)).mean()
    if moving < 0.03 and _all_one(column, middle):
        return "plain", None
    if moving < 0.12:
        clean = _under_prints(band, SPOTS)  # spots down the middle are no stripe
        if _all_one(clean, middle) and _all_one(column, (0.12, 0.35)) and _all_one(column, (0.65, 0.88)):
            return "plain", None
        return "stripes", column
    found = _without_sponsor(band, unit)
    if found is None and _in_one_place(band[:pattern_rows], whole[band_rows:higher], moving):
        found = "stripes", _under_prints(whole[:higher])
        if found[1] is None:
            return "plain", None
    if found is None:
        return "pattern", band[:pattern_rows]
    if found[0] == "hoops":
        return _all_hoops(found[1], whole, higher, unit)
    return ("plain", None) if _all_one(found[1]) else found


def _step(row, unit) -> int:
    """the rows after which hoops repeat; 0 when that is not seen in the band"""
    n = len(row)
    far = np.abs(row - np.median(row, 0)).mean(1)
    far = far - far.mean()
    lags = range(max(2, round(8 / 2048 * unit)), n // 2)
    alike = [far[:-k] @ far[k:] / (np.linalg.norm(far[:-k]) * np.linalg.norm(far[k:]) + 1e-9) for k in lags]
    opposite = int(np.argmin(alike))  # the first repeat comes after it, not at the next row
    best = opposite + int(np.argmax(alike[opposite:]))
    if alike[best] > 0.3:
        return lags[best]
    # wide hoops, too few to see them repeat: from where the two colours change
    a, b = np.percentile(row, (10, 90), 0)
    second = (row - a) @ (b - a) / max(1e-9, ((b - a) ** 2).sum()) > 0.5
    change = np.flatnonzero(np.diff(second.astype(int)))
    change = change[np.diff(change, prepend=-n) > 12 / 2048 * unit]
    if len(change) < 2:
        return 0
    step = change[2] - change[0] if len(change) > 2 else 2 * (change[1] - change[0])
    return int(step) if step <= n else 0


def from_front(texture, front, back) -> tuple[np.ndarray, str]:
    """(a copy of the texture with the back made from the front, its kind of KINDS); front, back: the masks of the
    torso's two sides"""
    unit = texture.shape[0]
    hem, height = round(HEM * unit), round((HEM - SHOULDER) * unit)
    low = round(height * BAND_LOW)
    rows = np.arange(hem - low, hem - round(height * TOP), -1)
    n, pattern, higher = (round(height * part) - low for part in (BAND_HIGH, PATTERN_HIGH, HIGHER))
    columns = np.flatnonzero(front[rows[:n]].all(0))
    out = texture.copy()
    if not len(columns):  # another model than the game's
        return out, "plain"
    first, last = columns[0], columns[-1]
    kind, colours = read(texture[rows][:, first : last + 1].astype(float), (n, pattern, higher), unit)
    if kind == "plain":
        return out, kind
    ys, xs = np.nonzero(back)
    x = np.clip(xs, first, last) - first
    y = ys - round(BACK_HEM * unit) - low  # rows above the band's low edge
    if kind == "stripes":
        new = colours[x]
    elif kind == "hoops":
        new = _repeated(colours, _step(colours, unit), y)
    else:
        n = len(colours)
        y = np.abs(y) % (2 * n - 2)
        new = colours[np.where(y >= n, 2 * n - 2 - y, y), x]
    out[ys, xs] = np.clip(new, 0, 255).astype(np.uint8)
    return out, kind
