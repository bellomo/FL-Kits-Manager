"""Control sheets, to look at the kits before they go in the game: worn by the game's own model, and the chests close,
beside the real one they were made like."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from flkm import mannequin
from flkm.fantasy import shirtmarks
from flkm.fantasy.kitfiles import first_real, slots_of
from flkm.fantasy.marks import Logos

HEIGHT, LABEL = 320, 24
CHEST = (770, 1080, 1280, 1590)
BACK = (800, 130, 1250, 310)
GROUND = (120, 138, 122)


def _font(size=16):
    try:
        return ImageFont.truetype("segoeui.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


def _row(pictures, label) -> Image.Image:
    out = Image.new("RGB", (sum(p.width for p in pictures) + 8, max(p.height for p in pictures) + LABEL), "white")
    x = 0
    for p in pictures:
        out.paste(p, (x, LABEL))
        x += p.width
    ImageDraw.Draw(out).text((4, 1), label, fill="black", font=_font())
    return out


def _shown(made: Path, slots) -> list[str]:
    """the kits painted; slots: only these (pictures of a run before may be there too)"""
    return [s for s in slots_of(made) if slots is None or s in slots]


def worn(made: Path, name: str, slots=None) -> Image.Image:
    """a team's kits on the model (mannequin.use first): front of each, and the keeper's back"""
    pictures = []
    for s in _shown(made, slots):
        with Image.open(made / f"{s}.png") as im:
            p = mannequin.kit_picture(im.convert("RGB"), HEIGHT, None, s[0] == "g").convert("RGB")
        n = p.width // 3 if p.width > p.height else p.width  # front, side, back
        pictures.append(p.crop((0, 0, n, HEIGHT)))
        if s[0] == "g" and n < p.width:
            pictures.append(p.crop((2 * n, 0, 3 * n, HEIGHT)))
    return _row(pictures, name)


def close(made: Path, team: dict, folder: Path | None, logos: Logos, slots=None) -> Image.Image:
    """the real chest (red frame), the marks cut out of it, and each new shirt's chest and back"""
    pictures, label = [], f"{team['id']} {team['name']}"
    real = folder and first_real(folder, team["todo"])
    texture = shirtmarks.texture_of(folder, real.name) if real else None
    if texture:
        pictures.append(ImageOps.expand(texture.crop(CHEST).resize((196, 196)), 2, "red"))
        marks = Image.new("RGB", (120, 200), GROUND)
        for i, key in enumerate(("sponsor", "back_sponsor", "maker")):
            logo = (team.get(key) or {}).get("logo")
            file = logo and (logos.file(logo, "color") or logos.file(logo))
            if file:
                with Image.open(file) as im:
                    im = ImageOps.contain(im.convert("RGBA"), (112, 60))
                marks.paste(im, (4, 4 + 66 * i), im)
        pictures.append(marks)
    for s in _shown(made, slots):
        with Image.open(made / f"{s}.png") as im:
            im = im.convert("RGB")
        tile = Image.new("RGB", (204, 284), "white")
        tile.paste(im.crop(CHEST).resize((200, 200), Image.LANCZOS), (2, 0))
        tile.paste(im.crop(BACK).rotate(180).resize((200, 80), Image.LANCZOS), (2, 202))
        pictures.append(tile)
    return _row(pictures, label)


def save(rows: list[Image.Image], folder: Path, name: str, high=2400) -> list[Path]:
    """the rows in two columns, on as many sheets as it takes"""
    files, page = [], []
    width = max((r.width for r in rows), default=0)
    each = max(2, 2 * (high // max((r.height for r in rows), default=1)))
    folder.mkdir(parents=True, exist_ok=True)
    for k in range(0, len(rows), each):
        page = rows[k : k + each]
        tall = max(r.height for r in page)
        sheet = Image.new("RGB", (2 * width, -(-len(page) // 2) * tall), "white")
        for i, r in enumerate(page):
            sheet.paste(r, (i % 2 * width, i // 2 * tall))
        files.append(folder / f"{name}_{k // each + 1}.png")
        sheet.save(files[-1])
    return files
