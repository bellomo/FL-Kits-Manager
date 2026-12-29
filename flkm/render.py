"""Kit pictures from a kit texture (any size), in the app's three views:

- mannequin: the kit worn by the game's own models, front, side and back (mannequin.py); the texture when the models
  of the game are not there;
- poster: the shirt as on the posters, the shorts and the socks beside it (posters/whole.py); the texture as above;
- texture: the texture itself, square.
"""

from PIL import Image

from flkm import mannequin
from flkm.posters import art, whole

VIEWS = ("mannequin", "poster", "texture")


def texture(img: Image.Image, size: int) -> Image.Image:
    return img.convert("RGB").resize((size, size), Image.LANCZOS)


def picture(
    img: Image.Image, view: str, height: int, kit_models=None, long_sleeves: bool = False, plain=False
) -> Image.Image:
    """the kit of the texture img in the view, `height` pixels high; the mannequin wears the kit's own models when
    given (photokit.models.KitModels), and long sleeves for a goalkeeper; on the
    posters' stadium, or, plain, on light grey (pictures for Claude to read)"""
    if view == "poster" and (game := mannequin.game()):
        return whole.picture(game, img, height, kit_models)
    if view != "mannequin":
        return texture(img, height)
    worn = mannequin.current(kit_models, long_sleeves)
    if plain or worn is None:
        return mannequin.kit_picture(img, height, kit_models, long_sleeves)
    figures = worn.figures(img)
    figures = figures.resize((round(figures.width * height / figures.height), height), Image.LANCZOS)
    canvas = art.stadium(figures.size).copy()
    art.paste(canvas, figures, figures.width / 2, height / 2, max(1, height // 80))
    return canvas
