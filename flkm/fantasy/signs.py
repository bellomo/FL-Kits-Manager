"""What tells a maker's kits from the others': its signs on shoulders, sides, shorts and socks, as on real kits.

data/brands.json says them, for each maker in "makers":
  "shirt", "shorts", "socks"  {sign: how often}; a sign of the shirt says where: "arms:stripes", "sides:chevrons",
                              "cuffs:diamonds", two with a "+"; "" = none (shorts and socks then as anybody's)
  "logo"                      its mark on the chest
  "small"                     the one on the shoulders and the sides ("logo", "high", "row", "band"), when it is another
  "other"                     {"logo", "often"}: another mark it uses on away and third shirts
  "files"                     {logo: its picture on Commons or in a Wikipedia, or {"file"} and how to cut it, as
                              logofiles.prepare: "box", "without", "inside"}
Those on the shoulders have the measures of real kits in the game (Real Madrid, Juventus, Milan, Dortmund, Genoa,
Udinese, Lazio, Aarhus, Bremen, Radnik Surdulica, Slaven Belupo): the makers' marks lie astride the shoulders' ridge.
No maker wears the sign of another: three stripes and three rings are adidas's, chevrons hummel's."""

import numpy as np
from PIL import Image
from scipy import ndimage

from flkm.fantasy import cloth as C
from flkm.fantasy.run import pick
from flkm.fantasy.tables import table

# metres before the shoulders' ridge; the makers' marks are astride it
FORWARD = {"stripes": 0.009, "chevrons": 0.02, "dashes": 0.012, "dots": 0.008}
SLEEVE_END = 0.255  # the stripes stop on the upper arm, not at the cuff; the sponsor of the sleeve is after it
LAST = 0.305
STRIPE, PITCH = 0.0065, 0.0245  # adidas's: half as wide, from the middle of one to that of the next
MARKS = {"high": 0.17, "logo": 0.235}  # metres from the neck's middle of one mark alone: on the shoulder, on the sleeve
SEAM_Y, SEAM_Z = [1.0, 1.1, 1.2, 1.3], [0.061, 0.050, 0.045, 0.024]  # the shirt's side seam
SHORTS_SEAM = 0.07
# Jako's: metres from the neck's middle, radius
DISCS = [(0.108, 0.0165), (0.148, 0.0125), (0.188, 0.0105), (0.221, 0.0095), (0.25, 0.007), (0.271, 0.005)]
READS, PLAIN = 60, 200  # how far in RGB from the cloth a sign must be; from here on it cannot be plainer
STEP = 0.038  # metres from one mark of a row to the next
SHIN = 265, 1783  # the columns of the socks' marks


def of(maker: dict | None) -> dict:
    """what the table says of a team's maker; nothing for one without a "brand" (unknown, or a team prepared before)"""
    return table("brands")["makers"].get((maker or {}).get("brand"), {})


def worn(r, maker: dict | None, slot: str, logos) -> dict:
    """the signs of this kit: {"shirt": [(where, sign)], "shorts", "socks": sign or "", "small": logo, "logo": the
    chest's}. A sign made of a mark whose picture is not there is left out"""
    says = of(maker)
    shirt, shorts, socks = (pick(r, says.get(k) or {"": 1}) for k in ("shirt", "shorts", "socks"))
    logo = (maker or {}).get("logo")
    small = says.get("small", logo)
    small = small if small and logos.file(small) else None
    signs = [tuple(s.split(":")) for s in shirt.split("+") if s]
    signs = [s for s in signs if small or s[1] not in ("logo", "high", "row", "band")]
    other = says.get("other")
    if other and r.random() < other["often"] and slot in ("p2", "p3") and logos.file(other["logo"]):
        logo = other["logo"]
    return {"shirt": signs, "shorts": shorts, "socks": socks, "small": small, "logo": logo}


def _place(where: str, sign: str = "") -> tuple:
    """(the cloth a sign may be on, metres along it, metres off its middle)"""
    if where == "arms":
        return C.SHIRT & C.SHOULDER, C.AX, C.Z - C.ZMID - FORWARD.get(sign, 0)
    if where == "cuffs":  # a ring just before the cuff, whose strip starts at column 1536 (and 511)
        before = 1534 - np.maximum(C.XS, 2047 - C.XS)
        return C.SLEEVE & C.SHIRT & (C.AX < 0.36) & (before >= 0) & (before < 30), C.AX, 0 * C.AX
    # not BODY: the texture's last finger before the seam is in the sleeves' zone; the arms are further out
    body = C.SHIRT & (C.AX > 0.1) & (C.AX < 0.23) & (C.Y < 1.34)
    return body, -C.Y, C.Z - np.interp(C.Y, SEAM_Y, SEAM_Z)


def readable(img: np.ndarray, shirt: list, colours: list):
    """the one of the colours that reads best on the cloth under these signs (as `worn` says them), the first when they
    are equal; black or white when none does"""
    here = np.zeros(C.SHIRT.shape, bool)
    for where, sign in shirt:
        on, _, off = _place(where, sign)
        here |= on & (np.abs(off) < 0.022) & ((C.AX > 0.1) & (C.AX < SLEEVE_END) if where == "arms" else on)
    under = img[here][::7]

    def reads(colour):
        return np.minimum(np.sqrt(((under - colour) ** 2).sum(-1)), PLAIN).mean()

    best = max(colours, key=reads)
    return best if reads(best) >= READS else max((np.full(3, 24.0), np.full(3, 250.0)), key=reads)


def on_shirt(img: np.ndarray, where: str, sign: str, colour, ground, mark=None, last=LAST) -> None:
    """one sign on the shoulders ("arms"), down the sides or round the end of the sleeves ("cuffs"); mark: the picture
    of "logo" and "high", "row", "band"; ground: the colour of the marks on a band;
    last: where a row on the arms ends, metres from the neck's middle"""
    on, along, off = _place(where, sign)
    if where == "arms":
        first, up = 0.115, -C.AX
    else:
        first, last, up = -1.34, -0.93, C.Y
    if where == "cuffs":
        img[on & _diamonds(C.YS, 1534 - np.maximum(C.XS, 2047 - C.XS) - 15, 44, 14)] = colour
    elif sign == "stripes":
        for k in (-1, 0, 1):
            img[on & (along < SLEEVE_END) & (np.abs(off - k * PITCH) < STRIPE)] = colour
    elif sign == "chevrons" and where == "arms":  # three; they point away from the neck
        img[_chevrons(on, along, off, 0.1, 0.044, 0.026, rows=3)] = colour
    elif sign == "chevrons":
        img[_chevrons(on & (along > first), along, off, first, 0.036, 0.024)] = colour
    elif sign == "dashes":
        img[on & (along > first) & (along < last) & (np.abs(off) < 0.014) & (along % 0.018 < 0.008)] = colour
    elif sign == "dots":  # six discs, smaller and smaller: the maker's sign cut out of the first, the others paler
        for i, (at, radius) in enumerate(DISCS):
            here = on & (np.hypot(1.15 * (along - at), off) < radius)
            img[here] = colour if i == 0 else 0.7 * np.asarray(colour) + 0.3 * img[here]
        if mark:
            _stamp(
                img, on, -np.sign(C.X) * off, 1.15 * (up + DISCS[0][0]), _inside(mark), ground, (2 * DISCS[0][1],) * 2
            )
    else:
        if sign == "band":
            img[on & (np.abs(off) < 0.021) & ((along < last) | (last == LAST))] = colour
            colour = ground
        across = -np.sign(C.X) * off  # as who looks at that side reads it
        if sign in MARKS:
            _stamp(img, on, across, up + MARKS[sign], mark, colour, (0.068, 0.042))
            return
        for m in np.arange(first + 0.02, last - 0.015, STEP):
            _stamp(img, on, across, up + m, mark, colour, (0.044, 0.030))


def _chevrons(on, along, off, first, step, half, rows=99):
    """a row of arrows, `rows` of them or as long as `on`"""
    level = along + 0.8 * np.abs(off) - first
    return on & (np.abs(off) < half) & (level > 0) & (level < rows * step) & (level % step < 0.4 * step)


def _inside(mark: Image.Image) -> Image.Image:
    """a round sign without the ring round it"""
    a = np.array(mark)
    h, w = a.shape[:2]
    y, x = np.mgrid[:h, :w]
    a[np.hypot((x + 0.5) / w - 0.5, (y + 0.5) / h - 0.5) > 0.44] = 0
    return Image.fromarray(a, "RGBA")


def _diamonds(along, across, step, high):
    """a row of diamonds, each with another in it, `step` long and 2 * `high` wide"""
    u = np.abs(along % step - step / 2) / (step / 2 - 2) + np.abs(across) / high
    return (np.abs(u - 0.85) < 0.16) | (u < 0.34)


def _stamp(img, on, across, up, mark: Image.Image, colour, most: tuple) -> None:
    """a mark on the cloth's own points: it keeps its shape over seams and folds; most: its most width and
    height, in metres"""
    a = np.asarray(mark.getchannel("A"), np.float32) / 255
    h, w = a.shape
    size = min(most[0] / w, most[1] / h)  # metres a pixel of it
    a = ndimage.gaussian_filter(a, max(0.0, 0.35 / (C.DENSITY * size) - 0.35))  # it gets smaller
    here = on & (np.abs(across) < size * w / 2) & (np.abs(up) < size * h / 2)
    at = h / 2 - up[here] / size - 0.5, w / 2 + across[here] / size - 0.5
    share = ndimage.map_coordinates(a, at, order=1, mode="constant")[:, None]
    img[here] = img[here] * (1 - share) + np.asarray(colour, np.float32) * share


def on_shorts(img: np.ndarray, sign: str, colour) -> None:
    """stripes, dashes or two chevrons down the outer side, or an edge at the foot"""
    zone, off = C.ZONE["shorts"], C.Z - SHORTS_SEAM
    side = zone & (C.AX > 0.15)
    foot = np.minimum(C.XS, 2047 - C.XS)  # texels up from the hem
    if sign == "stripes":
        for k in (-1, 0, 1):
            img[side & (np.abs(off - 0.014 * k) < 0.004)] = colour
    elif sign == "dashes":
        img[side & (np.abs(off) < 0.013) & (foot > 50) & (foot % 24 < 11)] = colour
    elif sign == "chevrons":
        img[_chevrons(side & (foot > 40), 150 - foot, off * C.PX, 0, 46, 34, rows=2)] = colour
    else:  # "hem"
        img[zone & (foot < 58)] = colour


def on_socks(img: np.ndarray, sign: str, colour) -> None:
    """three rings, one thin ring, a ring of diamonds, or two chevrons under the turnover"""
    zone, y = C.ZONE["socks"], C.YS - 590
    if sign == "rings":
        img[zone & (y > 62) & (y < 114) & ((y - 62) % 20 < 12)] = colour
    elif sign == "ring":
        img[zone & (y > 88) & (y < 98)] = colour
    elif sign == "diamonds":
        img[zone & (_diamonds(C.XS, y - 88, 72, 17) | (np.abs(np.abs(y - 88) - 24) < 2.5))] = colour
    else:  # "chevrons"
        for x in SHIN:
            img[_chevrons(zone, y, C.XS - x, 140, 46, 34, rows=2)] = colour
