"""The `kits` command: a team's kits from photos in a terminal, without the window (also to try the kit making in
Claude sessions on real photos).

    python -m flkm kits --game <game folder> --team <id> --photos <folder> --out <folder>
                        [--method mapping|fm|drawn|fm27-3d|fm24-3d] [--kits home,away,third,gk] [--preview]
                        [--makers <folder>] [--team-folder]

The photos are named like the window saves them (home_1.png, back_home_1.png, home_shorts_1.png, home_socks_1.png;
the short names h1, hs, hso work too); --photos can also be the app's work folder of a team (its photos are in ref).
The game is only read. Everything is written into --out: the textures (<kit>.png, 2048x2048), the work files of the
method, report.txt (what is printed, without the progress bar) and, with --preview, preview_<kit>.png (photos,
the kit worn by the game's model from the front, the side and the back, texture). Nothing is staged or deployed.
While the kits are made, a progress bar tells each step: [#####...............] 1/4 maker's logo.
Methods: mapping (the default) lays the photos onto the game's models of each kit, the ones the config.txt of the
team's kit chooses (collar, shorts, tight kit); fm does the same with Football Manager kit images (square PNGs of the
FC'12 template, named like the photos) by a fixed map; drawn draws the kits from the colours and logos read on the
photos. Two methods are only here, not in the window: fm27-3d (FM26 and FM27) and fm24-3d (FM18 to FM24) convert
Football Manager 3D kits (square textures named like the photos: home.png...) by a fixed pixel map, without a crest.
With --team-folder, <out>\team is also written: a copy of the team's kitserver folder with the kits made put in
(photokit/kitfolder.py, as Deploy would install them): their fonts recoloured where they would not read, their colours
in config.txt, a kit the team has not got made from the nearest one and added to order.ini/gk_order.ini.
Exit code 0 when the kits are made, 1 on an error (its message is the last line).
"""

import argparse
import time
from pathlib import Path

from PIL import Image

from flkm import mannequin, render
from flkm.game import kitmap, kits
from flkm.game.files import GameFiles
from flkm.photokit import PhotoKitError, kitfolder, models
from flkm.photokit import team as photo_team
from flkm.photokit.photo import kit_part

METHODS = photo_team.METHODS  # mapping: the photos laid onto the models; fm: the same for FM images; drawn: drawn
PREVIEW = 512  # height of the preview pictures
BAR = 20  # width of the progress bar, characters


def _kits(value: str) -> list[str]:
    kits = [k.strip() for k in value.split(",") if k.strip()]
    unknown = [k for k in kits if k not in photo_team.SLOTS]
    if unknown or not kits:
        raise argparse.ArgumentTypeError(f"kits are {', '.join(photo_team.SLOTS)}; not: {value}")
    return kits


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="FLKitsManager kits", description="A team's kits from photos, into a folder.")
    p.add_argument("--game", required=True, help="folder of SP Football Life 2027 (only read)")
    p.add_argument("--team", required=True, type=int, help="id of the team in the game")
    p.add_argument("--photos", required=True, help="folder of the photos (or the app's work folder of the team)")
    p.add_argument("--out", required=True, help="folder for the textures, notes and previews")
    p.add_argument(
        "--method",
        choices=METHODS,
        default=METHODS[0],
        help="how the kits are made (default: mapping; fm27-3d, fm24-3d: FM 3D kits)",
    )
    p.add_argument("--kits", type=_kits, help="only these kits, e.g. home,away (default: all with a photo)")
    p.add_argument(
        "--team-folder",
        action="store_true",
        help="also write <out>\\team: the team's kitserver folder with the kits made put in, ready to install",
    )
    p.add_argument("--preview", action="store_true", help="also write preview_<kit>.png (photos, mannequin, texture)")
    p.add_argument("--makers", help="makers' logos cache (default: <out>\\makers)")
    return p.parse_args(argv)


def open_game(folder: str) -> GameFiles:
    return GameFiles(Path(folder))


def photos_of(folder, kits: list[str] | None = None) -> tuple[dict, list[str]]:
    """({kit: {part: [photo]}}, names of the pictures whose name says no kit) of a folder, or of its ref folder when
    it has one (the app's work folder of a team: beside ref are the textures made last, home.png..., not photos);
    only the kits asked, when given."""
    folder = Path(folder)
    if not folder.is_dir():
        raise PhotoKitError(f"no folder {folder}")
    if (folder / "ref").is_dir():
        folder = folder / "ref"
    files = photo_team.photos_in_folder(folder)
    found: dict[str, dict[str, list]] = {}
    ignored = []
    for f in files:
        kit, part = kit_part(f.name)
        if kit is None:
            ignored.append(f.name)
        elif kits is None or kit in kits:
            found.setdefault(kit, {}).setdefault(part, []).append(f)
    return found, ignored


def team_kits(game: GameFiles, team_id: int) -> dict:
    """slot -> the team's Kit in the game (its kitserver folder, else the game's own)"""
    kit_map = kitmap.load(game.sider_folder / "content" / "kits" / "map.txt")
    return {k.slot: k for k in kits.team_kits(team_id, kit_map, game)}


def team_models(game: GameFiles, team_id: int) -> dict:
    """slot -> the models the team's kit of that slot is worn on (its config.txt; models.of_kit)"""
    return {slot: models.of_kit(k) for slot, k in team_kits(game, team_id).items()}


def preview(photos: dict[str, list], texture: Path, target: Path, kit_models=None, long_sleeves=False) -> Path:
    """One picture, PREVIEW high: the photos of a kit (shirt, back, shorts, socks), the kit worn by the game's model
    (front, side, back; the kit's own models when given, long sleeves for a goalkeeper; left out without the models)
    and its texture, side by side."""
    pictures = [Image.open(p).convert("RGB") for part in photo_team.PARTS for p in photos.get(part, [])]
    with Image.open(texture) as t:
        if mannequin.current() is not None:
            pictures.append(render.picture(t, "mannequin", PREVIEW, kit_models, long_sleeves, plain=True))
        pictures.append(render.texture(t, PREVIEW))
    for pic in pictures:
        pic.thumbnail((10 * PREVIEW, PREVIEW))
    sheet = Image.new("RGB", (sum(p.width for p in pictures), PREVIEW), "white")
    x = 0
    for pic in pictures:
        sheet.paste(pic, (x, (PREVIEW - pic.height) // 2))
        x += pic.width
    sheet.save(target)
    return target


def bar(done: int, total: int, text: str) -> str:
    """one line of the progress bar: [#####...............] 1/4 maker's logo"""
    n = BAR * done // total
    return f"[{'#' * n}{'.' * (BAR - n)}] {done}/{total} {text}"


def make(args: argparse.Namespace, say, steps=print) -> None:
    out = Path(args.out)
    photos, ignored = photos_of(args.photos, args.kits)
    say(f"method: {args.method}")
    say(f"team: {args.team}")
    if ignored:
        say("ignored (no kit in the name): " + ", ".join(ignored))
    if not photos:
        asked = ", ".join(args.kits) if args.kits else "any"
        raise PhotoKitError(f"no photo of the kits asked ({asked}) in {args.photos}")
    photo_team.copy_photos(photos, out)
    makers = Path(args.makers) if args.makers else out / "makers"
    makers.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    game = open_game(args.game)
    kit_models = team_models(game, args.team)
    made = photo_team.make_team(
        game,
        args.team,
        out,
        makers,
        method=args.method,
        kit_models=kit_models,
        progress=lambda done, total, text: steps(bar(done, total, text)),
    )
    kits = {slot: kit for kit, slot in photo_team.SLOTS.items()}
    for slot, png in made.textures.items():
        say(f"{slot} {kits[slot]}: {png}")
    missing = [k for k in (args.kits or photo_team.SLOTS) if k not in photos]  # asked, without a photo
    if missing:
        say("missing: " + ", ".join(missing))
    for note in made.notes:
        say(f"note: {note}")
    if args.team_folder:
        for note in kitfolder.team_folder(out / "team", args.team, team_kits(game, args.team), made.textures):
            say(f"note: {note}")
        say(f"team folder: {out / 'team'}")
    say(f"time: {time.perf_counter() - start:.1f} s")
    if args.preview:
        if mannequin.use(game) is None:
            say("note: the game's kit models were not found: the previews show no mannequin")
        for slot, png in made.textures.items():
            kit = kits[slot]
            target = preview(photos[kit], png, out / f"preview_{kit}.png", made.models.get(slot), slot[0] == "g")
            say(f"preview: {target}")


def main(argv: list[str], out=print, steps=print) -> int:
    """Runs the command; every line said goes to `out` (printed by default) and to <out>\\report.txt; the
    progress bar, one line per step, to `steps` only (printed by default)."""
    args = parse_args(argv)
    lines = []

    def say(line: str) -> None:
        lines.append(line)
        out(line)

    code = 0
    try:
        make(args, say, steps)
    except (PhotoKitError, OSError, ValueError) as e:
        say(f"error: {e}")
        code = 1
    Path(args.out).mkdir(parents=True, exist_ok=True)
    (Path(args.out) / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return code
