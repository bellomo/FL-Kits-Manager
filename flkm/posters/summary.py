"""The one poster of many leagues: for each a shirt, the logo, the name and the country."""

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from flkm.posters import art

W, H, FOOT, TOP = 5120, 2880, 280, 16
TRIES = 4  # shirts tried for each league, not to have two of the same colour side by side


@dataclass(frozen=True)
class League:
    name: str
    country: str
    kits: list  # up to TRIES
    emblem: Image.Image | None


def _colour(shirt) -> np.ndarray:
    a = np.asarray(shirt, float)
    body = a[a.shape[0] // 4 : -a.shape[0] // 6, a.shape[1] // 3 : -a.shape[1] // 3]
    return np.median(body[..., :3].reshape(-1, 3), axis=0)


def _glow(e):
    """the logo with the halo of art.lit; dark ones always have it"""
    a = np.asarray(e.convert("RGBA"), float)
    seen = a[..., 3] > 40
    light = (a[..., :3] @ (0.3, 0.59, 0.11) * a[..., 3] / 255)[seen].mean() if seen.any() else 255
    return art.lit(e, 10, 0 if light < 85 else 0.3)


def scale_of(n: int) -> float:
    """how much larger shirts, logos and names are: 1 is right for 212 leagues"""
    return min(2.4, (212 / n) ** 0.5)


def rows_of(n: int, high: float) -> list[int]:
    r = min(round((H - FOOT - TOP) / high), max(1, round((n / 1.6) ** 0.5)))  # a few leagues: side by side too
    return [n // r + (i < n % r) for i in range(r)]


def _cell(canvas, x, y, wide, high, shirt, league: League, k0) -> None:
    """the shirt and the logo side by side; below, the league (two lines at most) and the country"""
    size, least, edge = round(27 * k0), round(17 * k0), round(18 * k0)
    while True:
        f = art.font(size)
        lines = art.wrap(league.name, f, wide - edge)
        if len(lines) <= 2 and max(map(f.getlength, lines)) <= wide - edge or size <= least:
            break
        size -= 1
    if len(lines) == 2:  # smaller, or they would touch the shirt below
        size = min(size, round(23 * k0))
        f = art.font(size)
    mid = y + 6 + shirt.height / 2
    if league.emblem:
        e = art.cropped(league.emblem, 92 * k0, wide - shirt.width - 34 * k0)
        left = x - (shirt.width + 12 + e.width) / 2
        art.paste(canvas, shirt, left + shirt.width / 2, mid, 6)
        art.paste(canvas, _glow(e), left + shirt.width + 12 + e.width / 2, mid)
    else:
        art.paste(canvas, shirt, x, mid, 6)
    d, at = ImageDraw.Draw(canvas), y + shirt.height + 10
    at += (high - shirt.height - 10 - size * 1.05 * len(lines) - 25 * k0) / 2 - 2
    for s in lines:
        d.text((x, at + size / 2), s, font=f, fill="white", anchor="mm", stroke_width=2, stroke_fill=art.INK)
        at += size * 1.05
    g, country = art.fitted(league.country.upper(), wide - edge, round(23 * k0)), league.country.upper()
    d.text((x, at + 13 * k0), country, font=g, fill=art.LIME, anchor="mm", stroke_width=2, stroke_fill=art.INK)


def background() -> Image.Image:
    back = art.background().resize((W, H), Image.BICUBIC)
    return Image.blend(back, Image.new("RGB", (W, H), art.NIGHT), 0.25)


def footer(canvas, title, subtitle, items) -> None:
    top = H - FOOT
    canvas.paste(art.NIGHT, (0, top), Image.new("L", (W, FOOT), 215))
    d, mid = ImageDraw.Draw(canvas), top + 4 + FOOT / 2
    d.rectangle((0, top, W, top + 7), fill=art.LIME)
    big, small = art.title(title, 2000, 190), art.brush(subtitle, 800, 84)
    y = mid - (big.height + small.height * 0.7) / 2
    art.paste(canvas, big, 100 + big.width / 2, y + big.height / 2, 6)
    art.paste(canvas, small, 90 + small.width / 2, y + big.height + small.height * 0.33, 4)
    for i, (first, second) in enumerate(items):
        x, y = 2340 + 700 * i, mid - 58
        d.line([(x - 52, y - 16), (x - 52, y + 132)], fill=art.GREY, width=4)
        d.ellipse((x, y, x + 116, y + 116), outline=art.LIME, width=8)
        d.line([(x + 34, y + 60), (x + 52, y + 80), (x + 84, y + 38)], fill=art.LIME, width=10, joint="curve")
        for text, down, colour in ((first, -14, "white"), (second, 58, art.LIME)):
            d.text((x + 144, y + down), text, font=art.fitted(text, 490, 70), fill=colour)


def poster(leagues: list[League], shirts, title, subtitle, items):
    k0 = scale_of(len(leagues))
    drawn = iter(shirts.make([kit for x in leagues for kit in x.kits], round(146 * k0)))
    made = [[(s, _colour(s)) for s in (next(drawn) for _ in x.kits)] for x in leagues]
    canvas, rows = background(), rows_of(len(leagues), 232 * k0)
    left, high, above = iter(zip(leagues, made)), (H - FOOT - TOP) / len(rows), []
    for r, n in enumerate(rows):
        wide, line = W / n, []
        for i in range(n):
            league, tries = next(left)
            x = wide * (i + 0.5)
            near = [tone for _, tone in line[-2:]] + [tone for at, tone in above if abs(at - x) < wide * 1.2]
            shirt, tone = max(tries, key=lambda m: min((np.abs(m[1] - q).sum() for q in near), default=0))
            line.append((x, tone))
            _cell(canvas, x, TOP + r * high, wide, high, shirt, league, k0)
        above = line
    footer(canvas, title, subtitle, items)
    return canvas
