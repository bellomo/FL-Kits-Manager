"""A new kit texture as a whole kitserver kit, whatever method made it: the files of the kit's folder with

- the texture, with the header of the kit it replaces;
- the number and name fonts recoloured where they would not read on the new texture (numbers.py); a font the game
  reads but that cannot be written again (sides not powers of two) keeps its colour, with a note;
- the kit's colours in config.txt (the game's kit menu shows them), read on the texture's zones (texture.py):
  shirt = the two main colours of the front, undershirt = the sleeves', shorts and socks = their main colour.

A slot the team has not got (a third kit, a second goalkeeper kit) is made from the nearest one it has (NEAREST), its
files named u<id><slot>... and config.txt naming them; the team's kit list (order.ini, gk_order.ini) gets it in its
own list, before the lists of competitions. A team with the game's own kits has no folder: the texture goes alone. For
a team without any kit in the game, team_folder can make a whole folder from the kit of another team (model).
"""

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from flkm.game import ftex, ftex_write, kits
from flkm.photokit import PhotoKitError, kitcolours, numbers, texture

NEAREST = {"p1": ("p2",), "p2": ("p1",), "p3": ("p2", "p1"), "g1": ("p1",), "g2": ("g1", "p2"), "g3": ("g1", "p1")}
# the files config.txt names, renamed for a new slot; the endings tell them apart when their own names do not
FILE_ENDS = {
    "KitFile": "",
    "BackNumbersFile": "_back",
    "LegNumbersFile": "_leg",
    "NameFontFile": "_name",
    "ChestNumbersFile": "_chest",
}
FILE_KEYS = tuple(FILE_ENDS)
COLOUR_KEYS = (
    "ShirtColor1",
    "ShirtColor2",
    "UndershirtColor",
    "ShortsColor",
    "SocksColor",
    "UniColor_Color1",
    "UniColor_Color2",
)
SHARE = 0.05  # a colour of a zone that covers at least this much of it


@dataclass
class KitFiles:
    files: dict[str, bytes]  # file name -> bytes: the kit's folder
    texture: str  # the texture's name among them
    new: bool = False  # a slot the team had not got
    source: str = ""  # the slot it was made from (a new slot)
    notes: list[str] = field(default_factory=list)


def _value(text: str, key: str) -> re.Match | None:
    return re.search(rf"^([ \t]*{key}[ \t]*=[ \t]*)([^\r\n;]*?)[ \t]*(?=;|\r?$)", text, re.MULTILINE)


def _hex(colour) -> str:
    return "#%02x%02x%02x" % tuple(int(round(v)) for v in colour[:3])


def colours(tex) -> dict[str, str]:
    """config.txt key -> the kit's colour (#rrggbb) read on the texture (RGB array, any size: read at the game's)"""
    a = np.asarray(tex, float)
    if a.shape[0] != texture.SIZE:
        image = Image.fromarray(a.clip(0, 255).astype(np.uint8), "RGB")
        a = np.asarray(image.resize((texture.SIZE, texture.SIZE), Image.Resampling.NEAREST), float)
    zones, _, ys = texture.zone_masks()

    def main(mask, n=1):
        return kitcolours.palette(a, mask, n=n, min_share=SHARE)

    shirt = main(zones["body"] & (ys > 1012), 2)  # the front
    s1, s2 = shirt[0], shirt[-1]
    shorts = (main(zones["shorts"]) or [s1])[0]
    socks = (main(zones["socks"]) or [shorts])[0]
    sleeve = (main(zones["sleeve"]) or [s1])[0]
    found = (s1, s2, sleeve, shorts, socks, s1, s2)
    return {key: _hex(c) for key, c in zip(COLOUR_KEYS, found)}


def with_colours(text: str, chosen: dict[str, str]) -> str:
    """config.txt with the colours chosen: each key's value replaced (its comment kept), else added at the end"""
    for key, value in chosen.items():
        m = _value(text, key)
        if m:
            text = text[: m.start(2)] + value + text[m.end(2) :]
        else:
            text = text.rstrip("\r\n") + ("\n" if text.strip() else "") + f"{key}={value}\n"
    return text


def with_slot(text: str, slot: str) -> str:
    """a kit list (order.ini) with slot in the team's own list (the first one, before a [competition] or a blank
    line) when it is not there"""
    lines = text.splitlines()
    end = next((i for i, s in enumerate(lines) if not s.strip() or s.startswith("[")), len(lines))
    if slot in (s.strip() for s in lines[:end]):
        return text
    lines.insert(end, slot)
    return "\n".join(lines) + "\n"


def without_slot(text: str, slot: str) -> str:
    """a kit list (order.ini) with slot in none of its lists, the competitions' neither; a list left empty is no
    trouble: the kitserver then takes the team's own"""
    return "".join(s for s in text.splitlines(keepends=True) if re.split(r"[;#]", s)[0].strip() != slot)


def list_slot(target: Path, slot: str) -> None:
    """slot in the team's kit list, when its folder has one"""
    order = target / ("gk_order.ini" if slot[0] == "g" else "order.ini")
    if order.is_file():
        raw = order.read_bytes()
        bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
        order.write_bytes(bom + with_slot(raw.decode("utf-8-sig"), slot).encode("utf-8"))


def _kit_folder(kit) -> Path | None:
    """the kitserver folder of a kit (one with config.txt), or None (the game's own kit)"""
    return kit.file.parent if kit is not None and kit.file and (kit.file.parent / "config.txt").is_file() else None


def _nearest(slot: str, team_kits: dict):
    """(slot, its folder) of the team's kit a new slot is made from"""
    have = {s: _kit_folder(k) for s, k in team_kits.items()}
    have = {s: f for s, f in have.items() if f is not None}
    order = [*NEAREST.get(slot, ()), *sorted(s for s in have if s[0] == slot[0]), *sorted(have)]
    return next(((s, have[s]) for s in order if s in have), (None, None))


def _new_slot(folder: Path, slot: str, team_id: int) -> tuple[dict[str, bytes], str]:
    """(files, texture name) of a new slot from the kit in folder: the files config.txt names renamed for the slot"""
    text = (folder / "config.txt").read_text(encoding="utf-8-sig", errors="replace")
    files = {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file() and p.name != "config.txt"}
    kit = _value(text, "KitFile")
    old_texture = (
        f"{kit.group(2)}.ftex" if kit and kit.group(2) else next(n for n in files if n.endswith(f"{folder.name}.ftex"))
    )
    out, texture_name, given = {}, f"u{team_id}{slot}.ftex", {}
    for key in FILE_KEYS:
        m = _value(text, key)
        if not m or not m.group(2) or f"{m.group(2)}.ftex" not in files:
            continue  # a file the folder has not got: the reference stays as it is
        old = m.group(2)
        new = f"u{team_id}{slot}" + (old[old.rfind("_") :] if "_" in old else "")
        if given.setdefault(new, old) != old:  # another file has that name (fonts called "EFL BLACK", without a "_")
            new = f"u{team_id}{slot}{FILE_ENDS[key]}"
            given[new] = old
        out[f"{new}.ftex"] = files[f"{old}.ftex"]
        text = text[: m.start(2)] + new + text[m.end(2) :]
        if key == "KitFile":
            texture_name = f"{new}.ftex"
    if texture_name not in out:  # the texture by its default name
        out[texture_name] = files[old_texture]
    out["config.txt"] = text.encode("utf-8")
    return out, texture_name


def _fonts(files: dict[str, bytes], slot: str, tex, notes: list) -> None:
    """the kit's fonts recoloured in files where their numbers would not read on tex (numbers.choose)"""
    text = files["config.txt"].decode("utf-8-sig", errors="replace")
    for key, part in numbers.FONTS:
        m = _value(text, key)
        name = f"{m.group(2)}.ftex" if m and m.group(2) else None
        if name not in files:
            continue
        try:
            current = numbers.font_colour(ftex.to_image(ftex.parse(files[name])))
            new = numbers.choose(tex, current, part) if current is not None else None
            if new is not None:
                files[name] = numbers.recolour(files[name], new)
        except ftex.FtexError as e:
            notes.append(f"{slot}: {name} keeps its colour ({e})")


def kit_files(png, slot: str, team_id: int, team_kits: dict, model=None, bare=False) -> KitFiles | None:
    """the whole kit of slot with the texture png (a PNG, or the FTEX of a version); team_kits: slot -> the team's
    Kit; model: the kit folder of another team, for a slot with nothing of the team's own to be made from. None when
    there is no kitserver kit to make it from (the game's own kits): the texture goes alone. bare: the files as they
    are, for who puts texture, colours and fonts in them afterwards."""
    folder = _kit_folder(team_kits.get(slot))
    if folder is not None:
        files = {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}
        made = KitFiles(files, team_kits[slot].file.name)
    elif slot in team_kits:
        return None  # the game's own kit
    else:
        source, folder = _nearest(slot, team_kits)
        source, folder = (source, folder) if folder or not model else ("the model", Path(model))
        if folder is None:
            return None
        made = KitFiles(*_new_slot(folder, slot, team_id), new=True, source=source)
    if bare:
        return made
    tex = numbers.texture_rgb(png)
    made.files[made.texture] = ftex_write.kit_texture(Path(png), made.files[made.texture][:0x40])
    _fonts(made.files, slot, tex, made.notes)
    text = made.files["config.txt"].decode("utf-8-sig", errors="replace")
    made.files["config.txt"] = with_colours(text, colours(tex)).encode("utf-8")
    return made


def team_folder(target, team_id: int, team_kits: dict, textures: dict, model=None, bare=False) -> list[str]:
    """target = a copy of the team's kitserver folder (the folder of its kits; target is emptied first) with the kits
    of textures (slot -> PNG) put in (kit_files), the new slots in its kit lists. model: for a team with no folder, the
    kit folder of another team, whose config.txt and fonts its kits are made from; the folder then has only the kits of
    textures. bare: see kit_files. Returns the notes; raises PhotoKitError for a team with no folder and no model."""
    folders = [f for f in (_kit_folder(k) for k in team_kits.values()) if f is not None]
    if not folders and model is None:
        raise PhotoKitError("the team's kits are the game's own: no kitserver folder to copy")
    target = Path(target)
    if target.exists():
        shutil.rmtree(target)
    if folders:
        shutil.copytree(folders[0].parent, target)
    else:
        target.mkdir(parents=True)
        for name in ("order.ini", "gk_order.ini"):
            (target / name).write_bytes(b"")
    notes = []
    for slot, png in textures.items():
        have = {k.slot: k for k in kits.folder_kits(team_id, target, "")}
        made = kit_files(png, slot, team_id, have, model, bare)
        slot_dir = target / slot
        for old in slot_dir.glob("*") if slot_dir.is_dir() else []:
            old.unlink()
        slot_dir.mkdir(exist_ok=True)
        for name, data in made.files.items():
            (slot_dir / name).write_bytes(data)
        notes += made.notes
        if made.new:
            notes.append(f"{slot}: a new kit (made from {made.source})")
            list_slot(target, slot)
    return notes
