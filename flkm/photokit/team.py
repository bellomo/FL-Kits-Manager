"""A team's kits from photos, end to end: the photos the user chose -> kit textures waiting for Deploy.

make_team works in a folder of its own (the photos in ref\\, the logos cut from them, team.json, the textures):
1. the crest is the game's own (the largest crest file of the team);
2. team.json is drafted from the photos (draft.py): colours, logos, pattern;
3. the maker's logo cut from a photo is looked up in the makers' cache (maker.py) and saved there if new, so shorts
   and socks get its mask, and kits whose photo hides it get it too;
4. one 2048x2048 texture per kit, for the game's slots p1 (home), p2 (away), p3 (third), g1 (goalkeeper), by one of
   three methods:
   - mapping (the default): the photos themselves mapped onto the game's models of the kit (mapping.py, lower.py;
     the models its config.txt chooses, models.py); shorts without a photo get the crest and the maker's logo;
   - fm: the same from Football Manager kit images, whose shirt is always the same drawing: a fixed map (fm.py;
     images of other templates are laid on FC'12 first, fm_templates.py);
   - drawn: the kit drawn from the colours and logos of team.json (build.py); Check with Claude corrects these;
   - fm27-3d, fm24-3d (the kits command only, not in the window): Football Manager 3D kits, already kit textures in
     FM's layout, converted by a fixed pixel map (fm3d.py), without crest, draft or maker's logo.
stage_textures then stages them like Replace… does: they wait for Deploy.
"""

import json
import re
import shutil
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from flkm.game import logos
from flkm.game.files import GameFiles
from flkm.photokit import (
    PhotoKitError,
    cutout,
    fm3d,
    fm_templates,
    kitcolours,
    kitfolder,
    lower,
    mapping,
    models,
    uvraster,
)
from flkm.photokit.build import build_team
from flkm.photokit.draft import draft_team, write_team_json
from flkm.photokit.maker import find_maker, save_maker
from flkm.photokit.photo import EXTENSIONS, kit_part

SLOTS = {"home": "p1", "away": "p2", "third": "p3", "gk": "g1"}
METHODS_3D = tuple(fm3d.LAYOUTS)  # FM 3D kits: the kits command only (settings.KIT_METHODS are the window's)
METHODS = ("mapping", "fm", "drawn", *METHODS_3D)  # how the kits are made (see above); the first is the default
PARTS = ("shirt", "back", "shorts", "socks")
CELLS = [(kit, part) for kit in SLOTS for part in PARTS]  # the photos of a team, in reading order


def place_photos(paths: list, chosen: dict) -> tuple[dict, list]:
    """(chosen, left over): each photo goes to the (kit, part) its file name says (home_1.png, back_away.png, h1.jpg,
    ...; it replaces the photo there), the others to the first empty cells in CELLS order; left over: no cell free."""
    chosen = dict(chosen)
    unnamed = []
    for p in paths:
        kit, part = kit_part(Path(p).name)
        if kit:
            chosen[(kit, part)] = p
        else:
            unnamed.append(p)
    free = [cell for cell in CELLS if cell not in chosen]
    for cell, p in zip(free, unnamed):
        chosen[cell] = p
    return chosen, unnamed[len(free) :]


def photos_in_folder(folder) -> list[Path]:
    """The photos (PNG, JPEG, WebP) of a folder, sorted by name; not its subfolders."""
    return sorted((p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS), key=str)


def save_pasted(image: Image.Image, folder) -> Path:
    """Saves a pasted or dropped picture as <folder>\\pasted\\pasted_<n>.png (the next free n); returns the file."""
    target = Path(folder) / "pasted"
    target.mkdir(parents=True, exist_ok=True)
    n = 1
    while (target / f"pasted_{n}.png").exists():
        n += 1
    image.save(target / f"pasted_{n}.png")
    return target / f"pasted_{n}.png"


def chosen_to_photos(chosen: dict) -> dict[str, dict[str, list]]:
    """{(kit, part): photo} -> {kit: {part: [photo]}}, the form copy_photos takes."""
    photos: dict[str, dict[str, list]] = {}
    for (kit, part), p in chosen.items():
        photos.setdefault(kit, {})[part] = [p]
    return photos


@dataclass
class MadeTeam:
    folder: Path
    textures: dict[str, Path]  # slot -> texture PNG
    maker: str | None  # the cached maker used, or None
    new_maker: bool = False  # the maker was not in the cache: saved now
    missing: list[str] = field(default_factory=list)  # kits without a shirt photo
    notes: list[str] = field(default_factory=list)  # what was found or not, what to check
    method: str = "mapping"
    models: dict = field(default_factory=dict)  # slot -> the models the kit is worn on (models.KitModels)


DEDUCED = {  # a part without its photo, and what it is made from (draft.py), in the order shown
    "back": "the back (the front mirrored, no back sponsor)",
    "shorts": "the shorts (the shirt colour)",
    "socks": "the socks (the shorts colour)",
}


MAPPED = {  # a part without its photo in the mapping method, and what it is made from, in the order shown
    "back": "the back (plain)",
    "shorts": "the shorts (the kit's darker colour, with the crest and the maker's logo)",
    "socks": "the socks (the kit's lighter colour)",
}


BACKS = {  # the same for the back, by how it was made (back.KINDS)
    "plain": "the back (plain)",
    "stripes": "the back (the stripes of the front)",
    "hoops": "the back (the hoops of the front)",
    "pattern": "the back (the pattern of the front's low part)",
}


def deduced_notes(team: dict) -> list[str]:
    """One note per kit with parts made without their photo (the "deduced" parts draft.py writes in team.json)."""
    notes = []
    for kit, spec in team["kits"].items():
        deduced = spec.get("_draft", {}).get("deduced", [])
        if deduced:
            notes.append(f"{kit}: no photo of " + ", ".join(DEDUCED[p] for p in DEDUCED if p in deduced))
    return notes


def _photo_name(kit: str, part: str, n: int, ext: str) -> str:
    if part == "shirt":
        return f"{kit}_{n}{ext}"
    if part == "back":
        return f"back_{kit}_{n}{ext}"
    return f"{kit}_{part}_{n}{ext}"


def copy_photos(photos: dict[str, dict[str, list]], folder) -> Path:
    """Copies the chosen photos ({kit: {part: [paths]}}, kit in home/away/third/gk, part in shirt/back/shorts/socks)
    into <folder>\\ref with the names draft.py reads (home_1.png, back_home_1.png, home_shorts_1.png, ...), replacing
    the photos copied before; returns the ref folder. Raises PhotoKitError for an unknown kit or part, or a file that
    is not a photo."""
    ref = Path(folder) / "ref"
    for kit, parts in photos.items():
        for part, paths in parts.items():
            if kit not in SLOTS or part not in PARTS:
                raise PhotoKitError(f"not a kit photo: {kit} {part}")
            bad = [Path(p).name for p in paths if Path(p).suffix.lower() not in EXTENSIONS]
            if bad:
                raise PhotoKitError(f"not a photo (PNG, JPEG or WebP): {bad[0]}")
    # read first: the photos chosen may be the ones copied before (the dialog opens with them)
    files = {
        _photo_name(kit, part, n, Path(p).suffix.lower()): Path(p).read_bytes()
        for kit, parts in photos.items()
        for part, paths in parts.items()
        for n, p in enumerate(paths, 1)
    }
    shutil.rmtree(ref, ignore_errors=True)
    ref.mkdir(parents=True)
    for name, data in files.items():
        (ref / name).write_bytes(data)
    return ref


def _cached_maker(folder: Path, team: dict, makers_dir, name: str | None) -> tuple[str | None, bool]:
    """(the cached maker of the team, saved now?): the maker logo cut from the first kit that shows it, recognised
    in the cache or saved there (as `name` when given); without one on the photos, `name` if the cache has it."""
    shown = [k["maker_logo"]["file"] for k in team["kits"].values() if "maker_logo" in k]
    if not shown:
        return (name, False) if name and (Path(makers_dir) / f"{name}.png").is_file() else (None, False)
    logo = Image.open(folder / shown[0])
    if name:
        known = (Path(makers_dir) / f"{name}.png").is_file()
        return (name, False) if known else (save_maker(logo, makers_dir, name), True)
    found = find_maker(logo, makers_dir)
    return (found, False) if found else (save_maker(logo, makers_dir), True)


class _Steps:
    """the steps of make_team said to progress(done, total, text): before each step, and (total, total, "done") at
    the end; done never goes past total"""

    def __init__(self, progress: Callable[[int, int, str], None], total: int):
        self.progress, self.total, self.done = progress, total, 0

    def __call__(self, text: str) -> None:
        self.progress(min(self.done, self.total), self.total, text)
        self.done += 1

    def end(self) -> None:
        self.progress(self.total, self.total, "done")


def make_team(
    game: GameFiles,
    team_id: int,
    folder,
    makers_dir,
    maker: str | None = None,
    keep_logos: bool = False,
    crest: Image.Image | None = None,
    tones: dict | None = None,
    method: str = "mapping",
    kit_models: dict | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    only: set | None = None,
):
    """The kit textures of a team from the photos in <folder>\\ref (see copy_photos), made in folder; maker: the name
    of the team's maker in the cache, when known; crest: a picture to use instead of the game's crest (a new crest
    waiting for Deploy); tones: kit -> which photo gives the colours of a kit with front and back photos in two tones
    ("front" or "back"; "auto" when not given, see pattern.read_kit_pattern; the drawn method only). The logos cut
    before are cut again unless keep_logos (kept: logos joined by hand). method: one of METHODS (see above);
    kit_models: slot -> the models the kit is worn on (models.KitModels; the usual ones when not given);
    progress(done, total, text): told each step (the draft, the logos on the photos, the maker's logo, then for each
    kit made its shirt and its shorts and socks, or its drawing), from any thread; only: the kits to make ("home", ...;
    every kit with a shirt photo when not given): the kits made before of the others stay, and so do the logos cut
    before from their photos (still drafted, for the logos one kit lends to another). Returns a
    MadeTeam; raises PhotoKitError for an unknown method, without a crest (given or in the game) or a shirt photo,
    for a shirt that is not a Football Manager image with "fm", or for the mapping without the game's kit models."""
    if method not in METHODS:
        raise PhotoKitError(f"no method {method}: {' or '.join(METHODS)}")
    folder = Path(folder)
    if method in METHODS_3D:
        return _converted_team(folder, method, kit_models, progress, only)
    if method == "fm":
        _check_fm(folder / "ref", only)
    if crest is None:
        found = logos.find_crest(game, team_id)
        if not found:
            raise PhotoKitError(f"the game has no crest for team {team_id}")
        crest = logos.picture(found)
    crest.save(folder / "crest.png")
    found = _kit_photos(folder / "ref")
    shirts = [k for k in SLOTS if "shirt" in found.get(k, {}) and (not only or k in only)]
    total = 3 + len(shirts) * (1 if method == "drawn" else 2)
    step = _Steps(progress or (lambda done, total, text: None), total)
    step("draft from the photos")
    if not keep_logos:
        _clear_logos(folder, only)
    before = chosen_colours(folder) if only else {}
    step(f"{', '.join(shirts)}: logos on the photos")  # the other kits too, in case one lends its logo
    path, missing, notes = draft_team(str(folder), crest="crest.png", force=True, tones=tones)
    if method != "drawn":
        notes = []  # the draft's notes are about the kits it draws (logos cut, name and number left out)
    team = _read(path)
    step("maker's logo")
    name, new = _cached_maker(folder, team, makers_dir, maker)
    team = {"crest": team["crest"], **({"maker": name} if name else {}), "method": method, "kits": team["kits"]}
    kept = {KIT_OF[slot]: c for slot, c in before.items() if KIT_OF[slot] not in only}
    if kept:  # the colours chosen for the kits that stay
        team["colours"] = kept
    write_team_json(path, team)
    if name:
        notes.append(f"maker: {name} ({'new in the cache' if new else 'from the cache'})")
    for old in folder.glob("*.png"):  # textures of kits made before (and as made, before a colour change)
        kit = old.stem.removesuffix(MADE)
        if kit in SLOTS and (not only or kit in only):
            old.unlink()
    chosen = {slot: (kit_models or {}).get(slot, models.KitModels()) for slot in SLOTS.values()}
    if method == "drawn":
        notes += deduced_notes(team)
        done = build_team(str(folder), str(makers_dir), lambda kit: step(f"{kit}: drawing"), only)
    else:
        maker_png = Path(makers_dir) / f"{name}.png" if name else None
        done = _mapped_team(game, folder, crest, maker_png, chosen, notes, step, only, method)
    textures = {SLOTS[k]: Path(p) for k, p in done.items()}
    step.end()
    return MadeTeam(folder, textures, name, new, missing, notes, method, {s: chosen[s] for s in textures})


def _clear_logos(folder: Path, only: set | None) -> None:
    """removes the logos cut from the photos of ref (the draft cuts them again): all of them without only, else
    those of the kits in only, of photos newer than their cut and of photos no longer there"""
    cut = folder / "logos"
    if not only:
        shutil.rmtree(cut, ignore_errors=True)
        return
    keep = set()
    for p in photos_in_folder(folder / "ref") if (folder / "ref").is_dir() else []:
        candidates = cut / f"_candidates_{p.stem}.json"
        kit = kit_part(p.name)[0]
        if kit not in only and candidates.is_file() and candidates.stat().st_mtime >= p.stat().st_mtime:
            keep.add(p.stem)
    for f in cut.iterdir() if cut.is_dir() else []:
        stem = f.stem.removeprefix("_candidates_") if f.suffix == ".json" else re.sub(r"_[cj]\d+$", "", f.stem)
        if stem not in keep:
            f.unlink()


def _kit_photos(ref: Path) -> dict[str, dict[str, Path]]:
    """kit -> part -> the first photo of ref (copy_photos names them)"""
    out: dict[str, dict[str, Path]] = {}
    for p in photos_in_folder(ref) if ref.is_dir() else []:
        kit, part = kit_part(p.name)
        if kit:
            out.setdefault(kit, {}).setdefault(part, p)
    return out


def _converted_team(folder: Path, method: str, kit_models: dict | None, progress, only: set | None) -> MadeTeam:
    """the FM 3D methods: each kit's 3D image (its shirt photo) converted into <kit>.png in folder; every image is
    checked before any texture is written"""
    found = _kit_photos(folder / "ref")
    asked = [k for k in SLOTS if not only or k in only]
    images = {}
    for kit in (k for k in asked if "shirt" in found.get(k, {})):
        with Image.open(found[kit]["shirt"]) as img:
            try:
                fm3d.check(img)
            except PhotoKitError as e:
                raise PhotoKitError(f"{kit}: {e}") from None
            images[kit] = img.convert("RGB")
    step = _Steps(progress or (lambda done, total, text: None), len(images))
    textures = {}
    for kit, img in images.items():
        step(f"{kit}: 3D kit converted")
        target = folder / f"{kit}.png"
        fm3d.convert(img, method).save(target)
        textures[SLOTS[kit]] = target
    step.end()
    missing = [k for k in asked if k not in images]
    notes = [f"made from Football Manager 3D kits by the {method} map"]
    chosen = {slot: (kit_models or {}).get(slot, models.KitModels()) for slot in textures}
    return MadeTeam(folder, textures, None, missing=missing, notes=notes, method=method, models=chosen)


def _check_fm(ref: Path, only: set | None) -> None:
    """raises PhotoKitError when the shirt of a kit to make is not a Football Manager kit image"""
    for kit, parts in _kit_photos(ref).items():
        if "shirt" in parts and (not only or kit in only):
            with Image.open(parts["shirt"]) as img:
                try:
                    fm_templates.check(img)
                except PhotoKitError as e:
                    raise PhotoKitError(f"{kit}: {e}") from None


def _mapped_team(
    game, folder: Path, crest: Image.Image, maker_png, chosen: dict, notes: list, step, only=None, method="mapping"
) -> dict[str, str]:
    """the mapping methods: kit -> its texture (<kit>.png in folder), for the kits with a shirt photo (in only, when
    given), in kit order; the kits are made at once (each in a thread of its own), the game's models of the kits
    are read once; step(text) is called from here, in kit order: before the shirt of each kit, then before its
    shorts and socks once its shirt is done"""
    sess = cutout.session()
    if sess is None:
        notes.append("no U2-Net model: the garments were cut out of the photos with GrabCut (check their edges)")
    maker = Image.open(maker_png) if maker_png and maker_png.is_file() else None
    found = _kit_photos(folder / "ref")
    todo = [kit for kit in SLOTS if "shirt" in found.get(kit, {}) and (not only or kit in only)]
    loaded = {}
    for kit in todo:
        kit_models = chosen[SLOTS[kit]]
        if kit_models not in loaded:
            loaded[kit_models] = mapping.load(game, kit_models), lower.load(game, kit_models)
        if None in loaded[kit_models]:
            raise PhotoKitError("the game's kit models were not found: make the kits with the drawn method")
    shirt_done = {kit: threading.Event() for kit in todo}

    def make(kit: str) -> list[str]:
        try:
            meshes, low = loaded[chosen[SLOTS[kit]]]
            return _mapped_kit(kit, found[kit], meshes, low, folder, crest, maker, sess, shirt_done[kit], method)
        finally:
            shirt_done[kit].set()  # also when it fails: the step waiting for it goes on

    done = {}
    with ThreadPoolExecutor(max(1, len(todo))) as pool:
        made = {kit: pool.submit(make, kit) for kit in todo}
        for kit in todo:
            step(f"{kit}: cut-out and mapping of the shirt")
            shirt_done[kit].wait()
            step(f"{kit}: shorts and socks")
            notes += made[kit].result()
            done[kit] = str(folder / f"{kit}.png")
            kit_models = chosen[SLOTS[kit]]
            if kit_models != models.KitModels():
                notes.append(f"{kit}: made on the kit's own models ({kit_models.describe()})")
    return done


def _mapped_kit(kit, parts, meshes, low, folder, crest, maker, sess, shirt_done, method) -> list[str]:
    """one kit of _mapped_team: <kit>.png in folder, shirt_done set once its shirt is mapped; returns its notes"""
    views = (("front", "shirt"), ("back", "back"), ("shorts", "shorts"), ("socks", "socks"))
    photos = {view: Image.open(parts[part]) if part in parts else None for view, part in views}
    shirt = (fm_templates if method == "fm" else mapping).shirt(meshes, photos, None, sess)
    shirt_done.set()
    made = lower.kit(shirt, low, photos, sess, crest=crest, maker=maker)
    Image.fromarray(made.texture).save(folder / f"{kit}.png")
    notes = []
    if shirt.main is None:
        notes.append(f"{kit}: no shirt front found on the photo: the kit's colours could not be read")
    words = MAPPED | {"back": BACKS[shirt.back]}
    unseen = [words[p] for p in MAPPED if p not in parts]
    if unseen:
        notes.append(f"{kit}: no photo of " + ", ".join(unseen))
    return notes


def made_before(folder) -> MadeTeam | None:
    """The kits made last in the work folder (their textures are still there), to see them again without making
    them; None when there are none."""
    folder = Path(folder)
    textures = {slot: folder / f"{kit}.png" for kit, slot in SLOTS.items() if (folder / f"{kit}.png").is_file()}
    if not textures:
        return None
    method = _read(str(folder / "team.json")).get("method", "drawn") if (folder / "team.json").is_file() else "drawn"
    return MadeTeam(folder, textures, None, method=method)  # team.json before the methods: drawn


def saved_tones(folder) -> dict[str, str]:
    """The tones chosen when the kits of the work folder were made last ("front" or "back" per kit; see make_team)."""
    path = Path(folder) / "team.json"
    if not path.is_file():
        return {}
    kits = _read(str(path))["kits"]
    return {k: v["_draft"]["tone"] for k, v in kits.items() if "tone" in v.get("_draft", {})}


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---- the shorts and socks colour, changed after the kits are made: <kit>_made.png keeps the kit as made, <kit>.png
# is it with the colours chosen, recorded in team.json ("colours": {kit: {"shorts": "#rrggbb", "socks": ...,
# "tones": [[front, back, "front" or "back"], ...]}}); tones: a colour of the shirt seen in two tones on the front
# and back photos, made one (the front's or the back's) on the whole shirt

MADE = "_made"
COLOUR_PARTS = ("shorts", "socks")
KIT_OF = {slot: kit for kit, slot in SLOTS.items()}


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(round(float(v))) for v in c)


def _rgb(h: str) -> np.ndarray:
    return np.array([int(h[i : i + 2], 16) for i in (1, 3, 5)], float)


def _as_made(folder: Path, kit: str) -> Path:
    made = folder / f"{kit}{MADE}.png"
    return made if made.is_file() else folder / f"{kit}.png"


def _fit(mask: np.ndarray, size: int) -> np.ndarray:
    """a model's texel mask at the texture's size"""
    if mask.shape[0] == size:
        return mask
    return cv2.resize(mask.astype(np.uint8), (size, size), interpolation=cv2.INTER_NEAREST).astype(bool)


def _models(game, kit_models):
    shirt, low = mapping.load(game, kit_models), lower.load(game, kit_models)
    if shirt is None or low is None:
        raise PhotoKitError("the game's kit models were not found: the colours cannot be changed")
    return shirt, low


def _sides(shirt, size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(front, back, rest) texels of the shirt models at the texture's size: the torso front, the torso back (the back
    photo), and the rest of the shirt (the front, the sleeves, the collar: the front photo's colours)"""
    body = [m for m in shirt if m.part != mapping.LONG_SLEEVE]
    pos, _ = uvraster.texel_positions(body)
    torso = uvraster.torso_mask(body)
    ys, xs, on_front = uvraster.front_back(pos, torso)
    front, back = np.zeros(torso.shape, bool), np.zeros(torso.shape, bool)
    front[ys[on_front], xs[on_front]] = True
    back[ys[~on_front], xs[~on_front]] = True
    back = _fit(back, size)
    return _fit(front, size), back, _fit(uvraster.uv_islands(shirt), size) & ~back


def kit_tones(game, folder, slot: str, kit_models=models.KitModels()) -> list[tuple[str, str]]:
    """the colours of the kit made for slot seen in two tones, (front tone, back tone) ("#rrggbb"): the front and
    back photos of the shirt taken in other light (kitcolours.match_tones), read from the kit as made"""
    shirt, _ = _models(game, kit_models)
    with Image.open(_as_made(Path(folder), KIT_OF[slot])) as im:
        tex = np.asarray(im.convert("RGB"))
    front, back, _ = _sides(shirt, tex.shape[0])
    pairs = kitcolours.match_tones(kitcolours.side_colours(tex, front), kitcolours.side_colours(tex, back))
    return [(_hex(f), _hex(b)) for f, b in pairs]


def kit_palette(game, folder, slot: str, kit_models=models.KitModels()) -> list[str]:
    """the colours of the kit made for slot ("#rrggbb", most common first), read from its shirt as made"""
    shirt, _ = _models(game, kit_models)
    with Image.open(_as_made(Path(folder), KIT_OF[slot])) as im:
        tex = np.asarray(im.convert("RGB"))
    return [_hex(c) for c in kitcolours.palette(tex, _fit(uvraster.uv_islands(shirt), tex.shape[0]))]


def chosen_colours(folder) -> dict[str, dict[str, str]]:
    """slot -> part -> the colour chosen for the shorts and socks of the kits made (team.json); none: as made"""
    path = Path(folder) / "team.json"
    colours = _read(str(path)).get("colours", {}) if path.is_file() else {}
    return {SLOTS[k]: v for k, v in colours.items() if k in SLOTS}


def recolour_kit(
    game, folder, makers_dir, slot: str, kit_models=models.KitModels(), shorts=None, socks=None, tones=()
) -> Path:
    """the kit made for slot with plain shorts and socks in the colours given ("#rrggbb"; None: as made), from the kit
    as made (kept as <kit>_made.png): the shorts with the crest and the maker's logo, like plain shorts made without
    their photo. tones: (front tone, back tone, "front" or "back") of the colours seen in two tones (kit_tones):
    the tone used on the whole shirt (the back's texels moved to the front tone, or the others to the back tone).
    Writes <kit>.png and records the colours in team.json; returns <kit>.png."""
    folder, kit = Path(folder), KIT_OF[slot]
    png, made = folder / f"{kit}.png", folder / f"{kit}{MADE}.png"
    shirt, low = _models(game, kit_models)
    if not made.is_file():
        shutil.copyfile(png, made)
    with Image.open(made) as im:
        tex = np.asarray(im.convert("RGB"), float)
    size = tex.shape[0]
    team = _read(str(folder / "team.json")) if (folder / "team.json").is_file() else {"kits": {}}
    if tones:
        _, back, rest = _sides(shirt, size)
        for front_tone, back_tone, use in tones:
            src, dst, where = (back_tone, front_tone, back) if use == "front" else (front_tone, back_tone, rest)
            tex = kitcolours.shift_tone(tex, where, _rgb(src), _rgb(dst))
    if shorts:
        light, _ = kitcolours.kit_pair(tex, _fit(uvraster.uv_islands(shirt), size))
        crest = Image.open(folder / "crest.png") if (folder / "crest.png").is_file() else None
        maker_png = Path(makers_dir) / f"{team['maker']}.png" if team.get("maker") else None
        maker = Image.open(maker_png) if maker_png and maker_png.is_file() else None
        tex = lower.plain_shorts(tex, _fit(low.shorts_mask(), size), _rgb(shorts), light, crest, maker)
    if socks:
        tex[_fit(low.socks_mask(), size)] = _rgb(socks)
    Image.fromarray(np.clip(tex, 0, 255).astype(np.uint8)).save(png)
    chosen = {part: c for part, c in (("shorts", shorts), ("socks", socks)) if c}
    if tones:
        chosen["tones"] = [list(t) for t in tones]
    colours = {k: v for k, v in team.get("colours", {}).items() if k != kit}
    team["colours"] = colours | ({kit: chosen} if chosen else {})
    write_team_json(str(folder / "team.json"), team)
    return png


def slot_photos(folder) -> dict[str, list[Path]]:
    """slot -> every photo of that kit in <folder>\\ref (copy_photos names them)"""
    ref = Path(folder) / "ref"
    out: dict[str, list[Path]] = {}
    for p in photos_in_folder(ref) if ref.is_dir() else []:
        kit, _ = kit_part(p.name)
        if kit:
            out.setdefault(SLOTS[kit], []).append(p)
    return out


def slot_notes(notes: list[str], slots) -> dict[str, list[str]]:
    """slot -> the notes about that kit ("<kit>: ...") and the ones about every kit"""
    kit_of = {f"{kit}:": slot for kit, slot in SLOTS.items()}
    out: dict[str, list[str]] = {slot: [] for slot in slots}
    for note in notes:
        slot = kit_of.get(note.split(" ", 1)[0])
        for s in [slot] if slot else slots:
            if s in out:
                out[s].append(note)
    return out


def keep_versions(versions, made: MadeTeam, originals: dict) -> MadeTeam:
    """keeps each kit of made as a new version of its kit (kit_versions.TeamVersions), with its photos and notes, and
    the game's own kit as the default version (originals: slot -> the game's Kit, without the app's installs);
    returns made with the versions' textures"""
    photos, notes = slot_photos(made.folder), slot_notes(made.notes, made.textures)
    colours = chosen_colours(made.folder)
    textures = {}
    for slot, png in made.textures.items():
        if slot in originals:
            versions.keep_default(slot, originals[slot].texture().data)
        as_made = Path(made.folder) / f"{KIT_OF[slot]}{MADE}.png"
        as_made = as_made if slot in colours and as_made.is_file() else None
        version = versions.add(
            slot, made.method, png, photos.get(slot, []), notes[slot], as_made=as_made, colours=colours.get(slot)
        )
        textures[slot] = version.texture
    return replace(made, textures=textures)


def open_version(folder, slot: str, version) -> None:
    """Puts a saved version of a kit made from photos (kit_versions.Version) back into the team's work folder, to
    change it in Kits from photos: its photos take the place of that kit's photos in ref, its texture (and the kit as
    made, when its colours were changed) the place of the kit made, and its colours and method go into team.json."""
    folder, kit = Path(folder), KIT_OF[slot]
    ref = folder / "ref"
    ref.mkdir(parents=True, exist_ok=True)
    for p in photos_in_folder(ref):
        if kit_part(p.name)[0] == kit:
            p.unlink()
    for p in version.photos:
        shutil.copyfile(p, ref / Path(p).name)
    shutil.copyfile(version.texture, folder / f"{kit}.png")
    made = folder / f"{kit}{MADE}.png"
    if version.as_made:
        shutil.copyfile(version.as_made, made)
    else:
        made.unlink(missing_ok=True)
    path = folder / "team.json"
    team = _read(str(path)) if path.is_file() else {"kits": {}}
    colours = {k: v for k, v in team.get("colours", {}).items() if k != kit}
    team["colours"] = colours | ({kit: dict(version.colours)} if version.colours else {})
    team["method"] = version.method
    write_team_json(str(path), team)


def stage_texture(staging, team_id: int, team_name: str, slot: str, png, kit, team_kits: dict | None = None):
    """Stages png (a PNG, or the FTEX of a version) as the team's kit of slot, whatever method made it. kit: the Kit
    it replaces (None: none); team_kits: slot -> the team's Kit (to make a slot it has not got; {slot: kit} when not
    given). A kitserver kit is staged whole (kitfolder.py): its fonts recoloured where they would not read, its colours
    in config.txt, a new slot made from the nearest one; the game's own kits get the texture alone, like Replace…,
    with the header of the kit it replaces. Returns the change."""
    if team_kits is None:
        team_kits = {slot: kit} if kit else {}
    made = kitfolder.kit_files(png, slot, team_id, team_kits)
    if made is None:
        return staging.add(team_id, team_name, slot, png, kit.texture().data[:0x40] if kit else None)
    return staging.add_kit(team_id, team_name, slot, made.files, made.texture, str(png))


def stage_textures(staging, team_id: int, team_name: str, made: MadeTeam, current: dict) -> list:
    """Stages the textures of made as the team's kits (stage_texture): each takes the header of the kit it replaces
    (current: slot -> the team's Kit, when it has one). Returns the changes."""
    return [
        stage_texture(staging, team_id, team_name, s, png, current.get(s), current) for s, png in made.textures.items()
    ]
