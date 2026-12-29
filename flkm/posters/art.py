"""What every poster is drawn with: the stadium behind, the lettering, the shadows and halos, the banner at the foot."""

import functools

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H = 2560, 1440
FOOT = 176  # the banner
LIME, NIGHT, INK, GREY = (190, 240, 30), (3, 8, 30), (2, 6, 26), (120, 140, 190)
BOLD, BRUSH, BODY = "bahnschrift.ttf", "segoeprb.ttf", "seguisb.ttf"  # fonts of Windows


@functools.lru_cache(1)
def background() -> Image.Image:
    """a floodlit stadium at night, in blue; to copy, not to draw on"""
    r = np.random.default_rng(1)
    y, x = np.mgrid[:H, :W].astype(np.float32)
    mid = np.exp(-(((x - W / 2) / 1100) ** 2 + ((y - H * 0.45) / 620) ** 2))[..., None]
    img = np.array([3, 6, 22.0]) + mid * np.array([8, 28, 92.0])
    for sx in (-1, 1):  # floodlights at the sides, with their rays
        cx, cy = W / 2 + sx * W * 0.5, H * 0.2
        dist, ang = np.hypot(x - cx, y - cy), np.arctan2(y - cy, x - cx)
        rays = 0.75 + 0.25 * np.cos(ang * 23 + sx) * np.cos(ang * 9)
        img += (np.exp(-dist / 420) * rays)[..., None] * np.array([40, 105, 255.0]) * 0.9
        for k in range(7):
            lx, ly = cx - sx * (30 + 34 * (k % 4)), cy - 40 + 40 * (k // 4)
            img += np.exp(-(((x - lx) ** 2 + (y - ly) ** 2) / 260))[..., None] * np.array([215, 232, 255.0])
    horizon = H * 0.62  # stands and pitch
    crowd = r.normal(0, 1, (H // 4, W // 4))
    crowd = np.asarray(Image.fromarray(crowd.astype(np.float32)).resize((W, H), Image.BILINEAR))
    band = np.exp(-(((y - horizon + 60) / 110) ** 2))
    img += (np.clip(crowd - 1.2, 0, 2) * band)[..., None] * np.array([60, 110, 230.0])
    t = np.clip((y - horizon) / (H - horizon), 0, 1)
    fan = np.abs(((x - W / 2) / (0.12 + t) / 150) % 1 - 0.5)
    img += (np.clip(1 - fan * 16, 0, 1) * t * (1 - t) * 1.4)[..., None] * np.array([20, 80, 235.0])
    cross = np.abs(((1 / (t + 0.08)) * 2.2) % 1 - 0.5)
    img += (np.clip(1 - cross * 14, 0, 1) * t * 0.35)[..., None] * np.array([20, 80, 235.0])
    for _ in range(90):
        bx, by, s = r.uniform(0, W), r.uniform(0, H), r.uniform(2, 9)
        x0, x1, y0, y1 = (int(v) for v in (max(bx - 40, 0), min(bx + 40, W), max(by - 40, 0), min(by + 40, H)))
        part = np.exp(-(((x[y0:y1, x0:x1] - bx) ** 2 + (y[y0:y1, x0:x1] - by) ** 2) / (s * s)))
        img[y0:y1, x0:x1] += part[..., None] * np.array([90, 150, 255.0]) * r.uniform(0.2, 0.7)
    return Image.fromarray(img.clip(0, 255).astype(np.uint8))


@functools.lru_cache(8)
def stadium(size: tuple[int, int]) -> Image.Image:
    """the background as large as that, cut to its shape; to copy too"""
    return ImageOps.fit(background(), size, Image.LANCZOS)


def typeface(file, size):
    """a font of Windows; Pillow's own where it is missing"""
    try:
        return ImageFont.truetype(file, size)
    except OSError:
        return ImageFont.load_default(size)


def font(size, style="Bold Condensed"):
    f = typeface(BOLD, size)
    if str(f.path).lower().endswith(BOLD):
        f.set_variation_by_name(style)
    return f


def fitted(text, width, size, make=font):
    """the font at that size, or as small as the text needs to be that wide at most"""
    while size > 20 and make(size).getlength(text) > width:
        size -= 4
    return make(size)


def title(text, width, size):
    """white, worn like a print on concrete"""
    f = fitted(text, width, int(size))
    x0, y0, x1, y1 = f.getbbox(text)
    m = Image.new("L", (x1 - x0 + 20, y1 - y0 + 20))
    ImageDraw.Draw(m).text((10 - x0, 10 - y0), text, font=f, fill=255)
    r = np.random.default_rng(4)
    n = Image.fromarray(r.normal(0, 1, (m.height // 3 + 1, m.width // 3 + 1)).astype(np.float32)).resize(m.size, 3)
    worn = np.clip(1.25 - 0.55 * np.clip(np.asarray(n) - 0.55, 0, 2), 0.55, 1)
    grey = (np.linspace(255, 205, m.height)[:, None] * worn).clip(0, 255).astype(np.uint8)
    return Image.merge("RGBA", [Image.fromarray(grey)] * 3 + [m])


def brush(text, width, size):
    """green handwriting, a little slanted"""
    f = fitted(text, width / 1.12, size, lambda s: typeface(BRUSH, s))
    x0, y0, x1, y1 = f.getbbox(text)
    im = Image.new("RGBA", (int((x1 - x0) * 1.15) + 60, y1 - y0 + 50), (*LIME, 0))
    ImageDraw.Draw(im).text((25 - x0, 25 - y0), text, font=f, fill=(*LIME, 255), stroke_width=max(2, size // 28))
    im = im.transform(im.size, Image.AFFINE, (1, 0.22, -0.22 * im.height / 2 - 6, 0, 1, 0), Image.BICUBIC)
    return im.rotate(3, Image.BICUBIC, expand=True)


def paste(canvas, im, cx, cy, shadow=0):
    """im centred there, with its shadow"""
    x, y = round(cx - im.width / 2), round(cy - im.height / 2)
    if shadow:
        pad = shadow * 3
        a = Image.new("L", (im.width + 2 * pad, im.height + 2 * pad))
        a.paste(im.getchannel("A"), (pad, pad))
        a = a.filter(ImageFilter.GaussianBlur(shadow)).point(lambda v: int(v * 0.75))
        canvas.paste((0, 2, 10), (x - pad + shadow // 2, y - pad + shadow), a)
    canvas.paste(im, (x, y), im)


def lit(emblem, pad=60, least=0.3):
    """the logo with a light halo behind, when dark or blue parts of its edge would be lost on the background"""
    a = np.asarray(emblem.convert("RGBA"), float)
    solid = a[..., 3] > min(128, a[..., 3].max() / 2)
    far = np.abs(a[..., :3] - np.array([25, 80, 230.0])).sum(-1)
    lost = solid & ((a[..., :3].max(-1) < 90) | (far < 170))
    rim = solid & ~np.asarray(emblem.getchannel("A").filter(ImageFilter.MinFilter(9)), bool)
    if not rim.any() or lost[rim].mean() < least:
        return emblem
    out = Image.new("RGBA", (emblem.width + 2 * pad, emblem.height + 2 * pad), (255, 255, 255, 0))
    shape = Image.new("L", out.size)
    shape.paste(emblem.getchannel("A"), (pad, pad))
    halo = shape.filter(ImageFilter.MaxFilter(pad // 5 * 2 + 1)).filter(ImageFilter.GaussianBlur(pad / 4))
    out.putalpha(halo.point(lambda v: min(255, int(v * 1.25))))
    out.alpha_composite(emblem, (pad, pad))
    return out


def footer(canvas, name, country, emblem, items):
    """the banner: the league's logo, name and country on the left, the ticked items (two lines each) on the right"""
    top = H - FOOT
    shade = Image.new("L", (W, FOOT), 205)
    canvas.paste(NIGHT, (0, top), shade)
    d = ImageDraw.Draw(canvas)
    d.rectangle((0, top, W, top + 4), fill=LIME)
    mid = top + 4 + (FOOT - 4) / 2
    x = 50
    if emblem:
        e = cropped(emblem, 142, 230)
        paste(canvas, lit(e, 16), x + e.width / 2, mid)
        x += e.width + 40
    big, pack = title(name.upper(), 1130 - x, 90), brush(country, 400, 48)
    if big.height > 92:  # accented capitals are higher
        big = title(name.upper(), 1130 - x, 72)
    y = mid - (big.height + pack.height * 0.7) / 2
    paste(canvas, big, x + big.width / 2, y + big.height / 2, 4)
    paste(canvas, pack, x + pack.width / 2 - 8, y + big.height + pack.height * 0.33, 3)
    step = 340
    for i, (first, second) in enumerate(items):
        cx, y = 1200 + step * i, mid - 29
        d.line([(cx - 26, y - 8), (cx - 26, y + 66)], fill=GREY, width=2)
        d.ellipse((cx, y, cx + 58, y + 58), outline=LIME, width=4)
        d.line([(cx + 17, y + 30), (cx + 26, y + 40), (cx + 42, y + 19)], fill=LIME, width=5, joint="curve")
        for text, down, colour in ((first, -7, "white"), (second, 29, LIME)):
            d.text((cx + 72, y + down), text, font=fitted(text, step - 98, 35), fill=colour)


def cropped(emblem, high, wide):
    """the logo without its empty border, as large as fits"""
    e = emblem.crop(emblem.getchannel("A").getbbox())
    k = min(high / e.height, wide / e.width)
    return e.resize((max(1, round(e.width * k)), max(1, round(e.height * k))), Image.LANCZOS)


def wrap(text, f, width) -> list[str]:
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if f.getlength(longer) > width and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = longer
    return lines
