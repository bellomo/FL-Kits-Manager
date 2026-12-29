"""A whole kit as on a poster, for the app's pages: the shirt (shirt.py) and, beside it, the shorts over the socks.

The shorts and the socks are the game's own models, in the light of the turned shirts (turned.py); the two socks are put
nearer than legs are. The shirt has short sleeves for goalkeepers too, as on the posters."""

import functools

from PIL import Image, ImageOps

from flkm.fantasy import cloth
from flkm.photokit import models
from flkm.posters import art, shirt, shirts, turned

SIZE = 500  # pixels of the view of the shorts, and of the socks
TURN = -15  # degrees, for the shorts: the maker's logo and the crest are both in sight
SHIRT, SHORTS, SOCKS, GAP = 0.9, 0.36, 0.5, 0.04  # heights, and the space between, for a picture 1 high
SMALL = 1024  # the texture's size for a small picture

_own = functools.lru_cache(1)(lambda files: shirts.game_collars(files))


def models_of(files, kit) -> models.KitModels:
    """the models of a kit (kits.Kit), with the collar the game gives to its own kits"""
    found = models.of_kit(kit)
    return found if kit.file else found._replace(collar=shirts.collar_of(kit, _own(files)))


@functools.lru_cache(8)
def _view(files, number: int, part: str) -> dict:
    """of the shorts model with that number, or of the socks"""
    meshes = models.meshes(files, models.KitModels(shorts=number), (part,))[part]
    return turned.view(meshes, TURN if part == models.SHORTS else 0, 0, SIZE)


def _collar(files, number: int) -> int:
    """the collar used, measured if it was not yet"""
    real = shirt.known(files, [number])[number]
    if not (shirt.cache() / f"{real}.npz").is_file():
        cloth.ready(files)
        shirt.measured(files, [real])
    return real


def _high(im: Image.Image, height: float) -> Image.Image:
    return ImageOps.contain(im, (10 * round(height), round(height)), Image.LANCZOS)


def _pair(socks: Image.Image, gap: int) -> Image.Image:
    half = socks.width // 2
    left, right = (
        s.crop(s.getchannel("A").getbbox())
        for s in (socks.crop((0, 0, half, socks.height)), socks.crop((half, 0, *socks.size)))
    )
    out = Image.new("RGBA", (left.width + gap + right.width, max(left.height, right.height)))
    out.paste(left, (0, 0))
    out.paste(right, (left.width + gap, 0))
    return out


def picture(files, texture: Image.Image, height: int, kit_models: models.KitModels | None = None) -> Image.Image:
    """the kit of that texture on the posters' background, `height` pixels high; files: the game (GameFiles)"""
    worn = kit_models or models.KitModels()
    if texture.width > SMALL:
        texture = texture.resize((SMALL, SMALL), Image.LANCZOS)
    top = _high(shirt.shirt(texture, _collar(files, worn.collar), 2), SHIRT * height)
    shorts = _high(turned.dressed(_view(files, worn.shorts, models.SHORTS), texture), SHORTS * height)
    socks = turned.dressed(_view(files, 1, models.SOCKS_PART), texture)
    socks = _high(_pair(socks, socks.height // 12), SOCKS * height)
    gap = round(GAP * height)
    side = max(shorts.width, socks.width)
    width = top.width + side + 4 * gap
    canvas = ImageOps.fit(art.background(), (width, height), Image.LANCZOS)
    shadow = max(1, height // 80)
    art.paste(canvas, top, 1.5 * gap + top.width / 2, height / 2, shadow)
    middle, first = 2.5 * gap + top.width + side / 2, (height - shorts.height - socks.height - gap) / 2
    art.paste(canvas, shorts, middle, first + shorts.height / 2, shadow)
    art.paste(canvas, socks, middle, height - first - socks.height / 2, shadow)
    return canvas
