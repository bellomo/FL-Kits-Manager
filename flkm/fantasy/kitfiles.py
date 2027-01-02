"""The files of one fantasy kit in the kitserver's folder: the texture in a finer DXT5 than Pillow's (which breaks thin
two-colour lines), its config.txt, and number and name fonts in a colour that reads."""

import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from flkm.fantasy.plan import KITS, SHIRTS
from flkm.game import ftex, ftex_write, kits
from flkm.photokit import kitcolours, kitfolder, numbers
from flkm.photokit.photo import grown

WEIGHT = np.array([1.0, 0.0, 2 / 3, 1 / 3])  # of the first endpoint, for the DXT indexes 0..3
# numbers and name in the same place on every kit: the fonts of fontstore.py are all cut to these measures
LAYOUT = {
    "Name": 0,  # 0 is on
    "ChestNumbersFile": "",  # the sponsor is there
    "NameShape": 0,
    "NameY": 12,
    "NameStretch": 1,
    "BackNumberY": 19,
    "BackNumberSize": 25,
    "BackNumberSpacing": 8,
    "ShortsNumberSide": 0,  # the wearer's left leg, the maker's: the crest and the sponsor are on the other
    "ShortsNumberX": 16,
    "ShortsNumberY": 10,
    "ShortsNumberSize": 16,
}
# on a kit made from the team's real shirt: only the shorts' number, clear of the maker
SHORTS = {"ShortsNumberSide": 0, "ShortsNumberX": 16, "ShortsNumberY": 10, "ShortsNumberSize": 14}
LONG_SLEEVES = "62"  # the goalkeeper's


# ---------------------------------------------------------------- the texture


def _565(c):
    q = np.rint(c.clip(0, 255) * [31 / 255, 63 / 255, 31 / 255]).astype(np.uint16)
    return (q[..., 0] << 11) | (q[..., 1] << 5) | q[..., 2]


def _rgb(v):
    r, g, b = v >> 11, (v >> 5) & 63, v & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.float32)


def _index(px, a, b):
    """(indexes, squared error) of the blocks' pixels with those endpoints"""
    ea, eb = _rgb(a), _rgb(b)
    palette = np.stack([ea, eb, (2 * ea + eb) / 3, (ea + 2 * eb) / 3], 1)
    best, idx = np.full(px.shape[:2], np.inf, np.float32), np.zeros(px.shape[:2], np.int64)
    for i in range(4):  # one palette colour and one channel at a time: much less memory to walk
        d = sum((px[:, :, c] - palette[:, i, c, None]) ** 2 for c in range(3))
        idx[d < best] = i
        np.minimum(best, d, out=best)
    return idx, best.sum(-1)


def dxt5(rgb) -> bytes:
    """the blocks of an opaque RGB array (sides multiple of 4), in parts that stay in the processor's cache"""
    h, w = rgb.shape[:2]
    px = rgb.astype(np.float32).reshape(h // 4, 4, w // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)
    return b"".join(_blocks(px[i : i + 2048]) for i in range(0, len(px), 2048))


def _blocks(px) -> bytes:
    """endpoints along the main axis of each block's colours, then refined by least squares"""
    mean = px.mean(1, keepdims=True)
    dev = px - mean
    axis = np.linalg.eigh(np.einsum("nki,nkj->nij", dev, dev))[1][:, :, 2]
    t = np.einsum("nki,ni->nk", dev, axis)
    a = _565(mean[:, 0] + axis * t.max(1, keepdims=True))
    b = _565(mean[:, 0] + axis * t.min(1, keepdims=True))
    idx, err = _index(px, a, b)
    for _ in range(2):
        u = WEIGHT[idx].astype(np.float32)
        v = 1 - u
        aa, bb, ab = (u * u).sum(1), (v * v).sum(1), (u * v).sum(1)
        det = aa * bb - ab * ab
        ok = (det > 1e-3)[:, None]
        pa, pb = np.einsum("nk,nki->ni", u, px), np.einsum("nk,nki->ni", v, px)
        det = np.where(ok, det[:, None], 1)
        a2 = np.where(ok[:, 0], _565((pa * bb[:, None] - pb * ab[:, None]) / det), a)
        b2 = np.where(ok[:, 0], _565((pb * aa[:, None] - pa * ab[:, None]) / det), b)
        idx2, err2 = _index(px, a2, b2)
        better = err2 < err
        a, b, err = np.where(better, a2, a), np.where(better, b2, b), np.where(better, err2, err)
        idx = np.where(better[:, None], idx2, idx)
    swap = a < b  # the first endpoint is the larger, as four-colour blocks have it
    a, b = np.where(swap, b, a), np.where(swap, a, b)
    idx = np.where(swap[:, None], np.array([1, 0, 3, 2])[idx], idx)
    idx = np.where((a == b)[:, None], 0, idx)
    out = np.zeros(len(px), dtype=[("a", "u1", 8), ("c0", "<u2"), ("c1", "<u2"), ("i", "<u4")])
    out["a"][:, :2] = 255
    out["c0"], out["c1"] = a, b
    out["i"] = (idx.astype(np.uint32) << (2 * np.arange(16, dtype=np.uint32))).sum(1)
    return out.tobytes()


def texture(png: Path, header: bytes) -> bytes:
    """the kit texture as FTEX, with all its smaller sizes"""
    with Image.open(png) as im:
        im = im.convert("RGB")
    mips, size = [], im.width
    while size >= 1:
        m = im if size == im.width else im.resize((size, size), Image.LANCZOS)
        mips.append(dxt5(np.asarray(m if size >= 4 else m.resize((4, 4), Image.NEAREST))))
        size //= 2
    return ftex_write.build(ftex.DXT5, im.width, im.width, mips, header)


# ---------------------------------------------------------------- numbers and names that read


def _light(c):
    c = np.asarray(c, float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ [0.2126, 0.7152, 0.0722]


def _contrast(area, colour):
    a, b = _light(area), _light(colour)
    return (np.maximum(a, b) + 0.05) / (np.minimum(a, b) + 0.05)


def kit_colours(tex) -> list[np.ndarray]:
    """the colours of the whole kit, the most common first"""
    return numbers._colours(tex, np.ones(tex.shape[:2], bool))


def choose(tex, part: str, own=None):
    """(fill, outline or None) for the numbers on that part: a colour of the kit that reads on nearly all of the area
    they cover, else black or white, edged in the other when neither reads everywhere. own: its kit_colours, if known"""
    area = tex[numbers._area(tex.shape, numbers.PARTS[part])][::37]
    own = kit_colours(tex) if own is None else own
    options = [*own, kitcolours.NUMBER_BLACK, kitcolours.NUMBER_WHITE]
    scores = [np.percentile(_contrast(area, c), 10) for c in options]
    good = [i for i in range(len(own)) if scores[i] >= 4.5]
    if max(scores) >= 3:
        return np.asarray(options[good[0] if good else int(np.argmax(scores))], float), None
    pair = sorted(options[-2:], key=lambda c: -np.median(_contrast(area, c)))
    return np.asarray(pair[0], float), np.asarray(pair[1], float)


def recoloured(data: bytes, fill, edge, shape: Image.Image | None = None) -> bytes:
    """a font file in that colour; shape: another font (an alpha strip) in place of its own, with its own measures (the
    old one may be upright, or of sides that cannot be written)"""
    alpha = ftex.to_image(ftex.parse(data)).convert("RGBA").getchannel("A") if shape is None else shape.convert("L")
    a = np.asarray(alpha, float)[..., None] / 255
    rgb, cover = np.broadcast_to(fill, a.shape[:2] + (3,)), a
    if edge is not None:
        r = max(3, round(alpha.height / 256 * 9)) | 1  # the ring's width: about 4 pixels of 256
        ring = np.asarray(grown(alpha, r).filter(ImageFilter.GaussianBlur(0.7)), float)
        cover = np.maximum(ring[..., None] / 255, a)
        rgb = fill * a + edge * (1 - a)
    out = np.concatenate([rgb, cover * 255], -1).clip(0, 255).astype(np.uint8)
    return ftex_write.encode_strip(Image.fromarray(out, "RGBA"), header=data[:0x40])


def fonts(folder: Path, tex, shapes: dict | None = None) -> None:
    """the fonts of a kit's folder made to read on tex; shapes: {"num", "name"}: the font to use (fontstore.py), also
    where the kit has none"""
    text = (folder / "config.txt").read_text(encoding="utf-8-sig")
    own = kit_colours(tex)
    chosen = {part: choose(tex, part, own) for part in ("back", "shorts")}
    digits = {m.group(2).lower() for k, _ in numbers.FONTS if k != "NameFontFile" and (m := kitfolder._value(text, k))}
    for key, part in numbers.FONTS:
        m = kitfolder._value(text, key)
        stem = m.group(2) if m else ""
        if key == "NameFontFile" and stem.lower() in digits:
            stem = ""  # one file cannot hold both: the letters would be in the numbers' place
        if shapes and not stem:
            stem = kitfolder._value(text, "KitFile").group(2) + kitfolder.FILE_ENDS[key]
            text = kitfolder.with_colours(text, {key: stem})
            (folder / "config.txt").write_bytes(text.encode("utf-8"))
        file = folder / f"{stem}.ftex" if stem else None
        if file and (shapes or file.is_file()):
            fill, edge = chosen[part]
            name = key == "NameFontFile"
            shape = shapes and shapes["name" if name else "num"]
            file.write_bytes(
                recoloured(file.read_bytes() if file.is_file() else b"", fill, None if name else edge, shape)
            )


# ---------------------------------------------------------------- the kits of a team


def slots_of(made: Path) -> list[str]:
    """the kits painted for a team"""
    return [s for s in KITS if (made / f"{s}.png").is_file()]


def of_kit(made: Path, slot: str) -> dict:
    """what kit.json says of a painted kit"""
    return json.loads((made / "kit.json").read_text(encoding="utf-8"))[slot]


def _collar(made: Path, slot: str) -> dict[str, str]:
    n = str(of_kit(made, slot)["collar"])
    return {"Collar": n, "WinterCollar": n} | ({"LongSleevesType": LONG_SLEEVES} if slot[0] == "g" else {})


def _pixels(png: Path):
    with Image.open(png) as im:
        return np.asarray(im.convert("RGB"), float)


def lay(made: Path, source: Path, target: Path, team_id: int, todo, own=False) -> list[str]:
    """target = the team's folder ready for `fill`: the files of each kit, still with the old textures and fonts. In
    place of generic kits no other kit of the source stays (a fourth, a competition's own); a team with a real shirt
    keeps it byte for byte, and the kits of todo are made from it. own: todo is only some kits of an invented team: the
    others stay byte for byte, but lend nothing. The kits to fill"""
    if own and not set(KITS) <= set(todo):
        have = {k.slot: k for k in kits.folder_kits(team_id, source, "")}
        kitfolder.team_folder(target, team_id, have, {s: made / f"{s}.png" for s in todo}, bare=True)
        (target / "kitmaker.txt").unlink(missing_ok=True)
        for s in todo:
            _listed(target, s)
        return list(todo)
    if first_real(source, todo) is None:
        slots = slots_of(made)
        have = {k.slot: k for k in kits.folder_kits(team_id, source, "")}
        kitfolder.team_folder(target, team_id, have, {s: made / f"{s}.png" for s in slots}, bare=True)
        _only(target, slots)
        return slots
    _lay_beside(source, target, team_id, todo)
    return list(todo)


def fill(
    made: Path, source: Path, target: Path, team_id: int, todo, slot: str, font, store: Path, info: dict, own=False
) -> None:
    """a kit of the folder made by `lay` with its texture, colours and fonts: touches no other kit. font, store, info:
    the fonts of the store (fontstore.py), for a team without a real shirt or an invented one (own); each number
    and name in the same place"""
    png, folder = made / f"{slot}.png", target / slot
    tex, config = _pixels(png), folder / "config.txt"
    colours, collar = kitfolder.colours(tex), _collar(made, slot)
    new = own or first_real(source, todo) is None
    if new:
        key = font[slot == "p3"]
        keys = colours | collar | {k: str(v) for k, v in LAYOUT.items()} | {"NameSize": str(info[key]["name_size"])}
    else:
        keys = collar | {k: str(v) for k, v in SHORTS.items()} | colours
    text = kitfolder.with_colours(config.read_bytes().decode("utf-8-sig"), keys)
    config.write_bytes(text.encode("utf-8"))
    name = kits.KIT_FILE.search(text)
    file = folder / f"{name.group(1) if name else f'u{team_id}{slot}'}.ftex"
    file.write_bytes(texture(png, file.read_bytes()[:0x40]))
    if not new:
        return fonts(folder, tex)
    shapes = {}
    for n in ("num", "name"):
        with Image.open(store / f"{key}_{n}.png") as im:
            shapes[n] = im.convert("L")
    fonts(folder, tex, shapes)
    return _named(folder)


def _named(folder: Path) -> None:
    """a kit's folder with the files its config.txt names and no other"""
    text = (folder / "config.txt").read_text(encoding="utf-8")
    values = (kitfolder._value(text, k) for k in kitfolder.FILE_KEYS)
    keep = {"config.txt"} | {f"{m.group(2)}.ftex".lower() for m in values if m}
    for f in [f for f in folder.iterdir() if f.name.lower() not in keep]:
        f.unlink()


def _only(target: Path, slots) -> None:
    """the team's folder with those kits and nothing else, in its lists too"""
    for p in [p for p in target.iterdir() if p.name not in slots]:
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    for kind in "pg":
        mine = "".join(f"{s}\n" for s in slots if s[0] == kind)
        _list_of(target, kind).write_text(mine, encoding="utf-8", newline="\n")


def _lay_beside(source: Path, target: Path, team_id: int, todo) -> None:
    """the kits of todo from the team's first real shirt"""
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("kitmaker.txt"))
    for s in todo:
        files, _ = kitfolder._new_slot(first_real(source, todo), s, team_id)
        folder = target / s
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()
        for n, data in files.items():
            (folder / n).write_bytes(data)
        _listed(target, s)


def _list_of(folder: Path, slot: str) -> Path:
    return folder / ("gk_order.ini" if slot[0] == "g" else "order.ini")


def _listed(target: Path, slot: str) -> None:
    """slot in the team's kit list; a list its folder has not got is made, of the kits that are there"""
    order = _list_of(target, slot)
    if not order.is_file():
        there = sorted(p.name for p in target.glob(f"{slot[0]}[0-9]") if (p / "config.txt").is_file())
        order.write_text("".join(f"{s}\n" for s in there), encoding="utf-8", newline="\n")
    kitfolder.list_slot(target, slot)


def first_real(source: Path, todo) -> Path | None:
    return next((source / s for s in SHIRTS if s not in todo and (source / s / "config.txt").is_file()), None)


def same(worn: Image.Image, png: Path) -> bool:
    """is a kit of the game the painted one?"""
    with Image.open(png) as im:
        a, b = (np.asarray(x.convert("RGB").resize((256, 256), Image.BOX), float) for x in (worn, im))
    return np.abs(a - b).mean() < 4


def wrong(made: Path, now: Path, todo) -> list[str]:
    """the kits in `now` that are not the painted ones, or not whole"""
    bad = []
    for s in todo:
        config = now / s / "config.txt"
        text = config.read_text(encoding="utf-8-sig") if config.is_file() else ""
        values = {k: m.group(2) for k in (*kitfolder.FILE_KEYS, "Collar") if (m := kitfolder._value(text, k))}
        files = [now / s / f"{v}.ftex" for k, v in values.items() if k != "Collar" and v]
        order = _list_of(now, s)
        listed = order.is_file() and s in order.read_text(encoding="utf-8-sig").split()
        # the shorts may have the back's numbers, as some real kits do; texture, numbers and names are three files
        own = [v for k in ("KitFile", "BackNumbersFile", "NameFontFile") if (v := values.get(k))]
        # a name kept from the real shirt may be of a file it never had: only the slot's own files must be there
        there = all(f.is_file() for f in files if s in f.stem)
        whole = values.get("KitFile") and files[0].is_file() and there and len(set(own)) == len(own)
        if not whole or values.get("Collar") != str(of_kit(made, s)["collar"]) or not listed:
            bad.append(s)
            continue
        if not same(kits.Kit(0, s, "", file=files[0]).picture(2048), made / f"{s}.png"):
            bad.append(s)
    return bad
