"""The tables of the fantasy kits (data/*.json).

brands       regions, makers and how often each league level gets them, kinds of company, what a town is known for
corrections  what was put right by hand (corrections.py says what each key means); the user's own, corrections.json in
             the data folder, are added to them and win
fonts        the real kits whose number and name fonts are used"""

import functools
import json
from pathlib import Path

from flkm.fantasy import FantasyError

DATA = Path(__file__).parent / "data"
_own: dict = {}


@functools.cache
def _read(name: str) -> dict:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def table(name: str) -> dict:
    return _own if name == "corrections" and _own else _read(name)


def use_own(folder: Path | None) -> None:
    """the user's corrections in that folder (None, or no file there: only the app's)"""
    _own.clear()
    file = folder and Path(folder) / "corrections.json"
    if not file or not file.is_file():
        return
    try:
        mine = json.loads(file.read_text(encoding="utf-8"))
        unknown = set(mine) - set(_read("corrections"))
        if unknown:
            raise ValueError(f"unknown keys {', '.join(sorted(unknown))}")
        _own.update({k: v | mine.get(k, {}) for k, v in _read("corrections").items()})
    except (ValueError, TypeError) as e:
        raise FantasyError(f"{file}: {e}") from e


@functools.cache
def region_of() -> dict[str, str]:
    """ISO code -> region"""
    return {iso: r for r, isos in table("brands")["regions"].items() for iso in isos.split()}
