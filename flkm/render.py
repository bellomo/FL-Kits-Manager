"""Kit pictures from a kit texture (any size), in the app's three views:

- mannequin: the kit worn by the game's own models, front, side and back (mannequin.py); the texture when the models
  of the game are not there;
- poster: the shirt as on the posters, the shorts and the socks beside it (posters/whole.py); the texture as above;
- texture: the texture itself, square.
"""

from PIL import Image

from flkm import mannequin
from flkm.posters import whole

VIEWS = ("mannequin", "poster", "texture")


def texture(img: Image.Image, size: int) -> Image.Image:
    return img.convert("RGB").resize((size, size), Image.LANCZOS)


def picture(img: Image.Image, view: str, height: int, kit_models=None, long_sleeves: bool = False) -> Image.Image:
    """the kit of the texture img in the view, `height` pixels high; the mannequin wears the kit's own models when
    given (photokit.models.KitModels), and long sleeves for a goalkeeper"""
    if view == "poster" and (game := mannequin.game()):
        return whole.picture(game, img, height, kit_models)
    if view != "mannequin":
        return texture(img, height)
    return mannequin.kit_picture(img, height, kit_models, long_sleeves)
