"""Kit pictures from a kit texture (any size), in the app's two views:

- mannequin: the kit worn by the game's own models, front, side and back (mannequin.py); the texture when the models
  of the game are not there;
- texture: the texture itself, square.
"""

from PIL import Image

from flkm import mannequin

VIEWS = ("mannequin", "texture")


def texture(img: Image.Image, size: int) -> Image.Image:
    return img.convert("RGB").resize((size, size), Image.LANCZOS)


def picture(img: Image.Image, view: str, height: int) -> Image.Image:
    """the kit of the texture img in the view, `height` pixels high"""
    return mannequin.kit_picture(img, height) if view == "mannequin" else texture(img, height)
