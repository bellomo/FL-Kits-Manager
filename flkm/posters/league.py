"""The poster of a league (or of a zone's national teams): the home, away and third shirt of every team."""

from PIL import ImageDraw

from flkm.posters import art

CLUBS, NATIONS = ("CLUB KITS", "CLUBS"), ("NATIONAL KITS", "TEAMS")


def _label(high):
    """the height of the line with the team's name, below the shirts"""
    return max(30, min(56, high * 0.105))


def _size(high, step):
    return min((high - _label(high)) * 0.9, step * 0.78)


def rows_of(n: int) -> list[int]:
    """how many teams in each row, so that the shirts are the largest"""
    rows = [[n // r + (i < n % r) for i in range(r)] for r in range(1, min(n, 8) + 1)]
    return max(rows, key=lambda x: _size((art.H - art.FOOT - 20) / len(x), art.W / x[0]))


def places(n: int):
    """the centre of each team's shirts and the width it has; the height of a row"""
    rows = rows_of(n)
    high = (art.H - art.FOOT - 20) / len(rows)
    middles = [
        (art.W / k * (i + 0.5), 10 + high * (row + 0.5), art.W / k) for row, k in enumerate(rows) for i in range(k)
    ]
    return middles, high


def poster(teams, shirts, emblem, name, country, badge, who=CLUBS):
    """teams: [(name, its one to three kits)]; badge: two lines of the banner that say where the kits are from"""
    spots, high = places(len(teams))
    size = int(min(_size(high, s[2]) for s in spots))
    made = iter(shirts.make([k for _, kits in teams for k in kits], size))
    canvas = art.background().copy()
    label = _label(high)
    dy = (high - label - size) / 2
    for (team, kits), (x, y, step) in zip(teams, spots, strict=True):
        home, away, third = ([next(made) for _ in kits] + [None, None])[:3]
        spread = min((step - home.width * 1.04) / 2, home.width * 0.62)
        y -= label / 2
        x0 = x + spread / 2 if who is NATIONS and away and not third else x  # two shirts only: over the name
        line = ((third, 1, -0.9), (away, -1, -0.9), (home, 0, 0.9))
        if shirts.turned:  # each one's left sleeve, on the right, is in sight
            x0 = x if third or not away else x + spread / 2
            line = ((third, 1, 0), (away, 0, 0), (home, -1 if away else 0, 0))
        for s, k, up in line:
            if s is not None:
                art.paste(canvas, s, x0 + k * spread, y + up * dy, 12)
        at = (x, y + (high - label) / 2 + label * 0.42)
        f = art.fitted(team, step - 24, round(label * 0.86))
        d = ImageDraw.Draw(canvas)
        d.text(at, team, font=f, fill="white", anchor="mm", stroke_width=3, stroke_fill=art.INK)
    count = sum(len(kits) for _, kits in teams)
    items = [
        (who[0], f"{len(teams)} {who[1]}"),
        ("HOME, AWAY, THIRD", f"{count} SHIRTS"),
        badge,
        ("FOOTBALL LIFE", "2027"),
    ]
    art.footer(canvas, name, country, emblem, items)
    return canvas
