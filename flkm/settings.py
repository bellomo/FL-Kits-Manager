"""The app's settings: settings.json in the app data folder (FLKM_HOME, else %APPDATA%/FLKitsManager)."""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

VIEWS = ("mannequin", "poster", "texture")
OLD_VIEWS = {"folded": "mannequin", "unrolled": "texture"}  # the views of 0.0.1
FONT_SIZES = tuple(range(8, 29))  # text sizes the user can choose, in points
# kits from photos: photos or Football Manager images mapped onto the game's models, or kits drawn from the photos
KIT_METHODS = ("mapping", "fm", "drawn")
POSTER_FORMATS = ("png", "webp", "jpg")
SPONSORS = ("app", "first", "only")  # of the fantasy kits: the app's, those of the user's folder first, only those
CHECK_MODELS = ("haiku", "sonnet", "opus")


@dataclass(frozen=True)
class Settings:
    game_dir: str | None = None
    view: str = "mannequin"  # how kits are shown: worn by the game's model, as on a poster, or their texture
    font_size: int | None = None  # text size in points; None = the system's
    claude_path: str | None = None  # Claude Code chosen by the user; None = looked for (claude.find)
    kit_method: str = "mapping"  # how Kits from photos makes the kits (KIT_METHODS)
    fantasy_check: bool = False  # Claude looks at the fantasy kits just made
    fantasy_check_model: str = "sonnet"  # which one (CHECK_MODELS)
    poster_folder: str | None = None  # where the posters are saved, chosen last time
    poster_format: str = "png"  # their files (POSTER_FORMATS), chosen last time
    sponsor_folder: str | None = None  # the user's own sponsors for the fantasy kits
    sponsors: str = "app"  # how they are used (SPONSORS)


def home() -> Path:
    if os.environ.get("FLKM_HOME"):
        return Path(os.environ["FLKM_HOME"])
    appdata = os.environ.get("APPDATA")
    return (Path(appdata) if appdata else Path.home() / "AppData" / "Roaming") / "FLKitsManager"


def _file() -> Path:
    return home() / "settings.json"


def load() -> Settings:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    game_dir, view, font_size = data.get("game_dir"), data.get("view", "mannequin"), data.get("font_size")
    view = OLD_VIEWS.get(view, view)
    if not (game_dir is None or isinstance(game_dir, str)) or view not in VIEWS:
        return Settings()
    if font_size is not None and (isinstance(font_size, bool) or font_size not in FONT_SIZES):
        return Settings()
    claude_path = data.get("claude_path")
    if not (claude_path is None or isinstance(claude_path, str)):
        claude_path = None  # only this setting is lost
    kit_method = data.get("kit_method", "mapping")
    if kit_method not in KIT_METHODS:
        kit_method = "mapping"  # only this setting is lost
    model = data.get("fantasy_check_model")
    check = data.get("fantasy_check") is True, model if model in CHECK_MODELS else "sonnet"
    folder = data.get("poster_folder")
    folder = folder if isinstance(folder, str) else None  # only this setting is lost
    kind = data.get("poster_format")
    kind = kind if kind in POSTER_FORMATS else "png"
    mine, use = data.get("sponsor_folder"), data.get("sponsors")
    mine = mine if isinstance(mine, str) else None
    use = use if mine and use in SPONSORS else "app"
    return Settings(game_dir, view, font_size, claude_path, kit_method, *check, folder, kind, mine, use)


def save(s: Settings) -> None:
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")


def is_game_dir(path: Path) -> bool:
    return (Path(path) / "SiderAddons" / "sider.ini").is_file()


def game_folder(asked: str | None) -> Path:
    """the game folder a command works on: the one asked, else the window's; raises FileNotFoundError without one"""
    folder = asked or load().game_dir
    if not folder or not is_game_dir(Path(folder)):
        raise FileNotFoundError(f"no game in {folder}" if folder else "say where the game is with --game")
    return Path(folder)
