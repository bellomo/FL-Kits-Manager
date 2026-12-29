"""Shirts for the posters' tests: plain rectangles in place of the drawn ones, and kits of teams on disk."""

from PIL import Image

from flkm.game.kits import Kit
from flkm.posters.shirts import View


class FakeShirts:
    """draws each kit as a rectangle, of its colour in `colours` (slot -> colour); keeps the kits asked"""

    def __init__(self, colours=None, turned=False, view=None):
        self.colours, self.asked = colours or {}, []
        self.view = view or View(turned=turned)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def make(self, kits, height, drawn=lambda n: None):
        self.asked.append(list(kits))
        size = (round(height * (0.9 if self.view.fan else self.view.shape)), height)
        for n in range(1, len(kits) + 1):
            drawn(n)
        return [Image.new("RGBA", size, (*self.colours.get(k.slot, (200, 30, 40)), 255)) for k in kits]


def kit(team=1, slot="p1"):
    return Kit(team, slot, "test")


def write_kits(folder, team, slots=("p1", "p2", "p3", "g1"), config="Collar = 1\n"):
    """a team's kitserver folder, with empty textures"""
    for slot in slots:
        (folder / slot).mkdir(parents=True)
        (folder / slot / f"u{team}{slot}.ftex").write_bytes(b"")
        if config:
            (folder / slot / "config.txt").write_text(config, encoding="utf-8")
    return folder


def has(picture, colour, box=None) -> bool:
    """a pixel of that colour in the picture (in the box)"""
    part = picture.crop(box) if box else picture
    return colour in {c for _, c in part.convert("RGB").getcolors(1 << 24)}
