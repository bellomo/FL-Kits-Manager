"""What the user changes by hand in a team's fantasy kits: its colours, its sponsors (letters, a logo from a picture,
none), the motif of its town, the design of a shirt. No Qt here.

It is the team's entry in the "teams" of the user's own corrections.json, as one written by hand: the generator follows
it every time the team is made again, until it is taken away. Only for kits that are all invented: the others follow the
team's real shirts."""

import hashlib
import json
from pathlib import Path

from PIL import Image

from flkm.fantasy import FantasyError, corrections, logofiles, motifs, workshop
from flkm.fantasy.job import Made
from flkm.fantasy.recipes import RECIPES
from flkm.fantasy.tables import table, use_own
from flkm.fantasy.web import slug

COLOURS = ("primary", "secondary", "accent")
MARKS = ("sponsor", "back_sponsor", "sleeve_sponsor")  # the large ones
SHIRTS = ("p1", "p2", "p3")
MOTIFS = tuple(sorted(motifs.CITY))
DESIGNS = tuple(sorted(set(RECIPES) - {"city"}))
BY_HAND = "chosen by hand"


def data_of(made: Made) -> Path:
    """the folder of the work the kits were made in"""
    return made.country.parents[1]


def entry(made: Made) -> dict:
    """what is fixed for the team now, by the app or by the user"""
    use_own(data_of(made))
    return dict(table("corrections")["teams"].get(str(made.look.id), {}))


def _own(data: Path) -> dict:
    file = Path(data) / "corrections.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def save(made: Made, fixed: dict) -> None:
    """the team's entry; an empty one gives the choice back to the generator"""
    data = data_of(made)
    if not fixed:
        return remove(data, "teams", str(made.look.id))
    mine = _own(data)
    mine.setdefault("teams", {})[str(made.look.id)] = fixed
    workshop.write(data / "corrections.json", mine)
    return use_own(data)


def letters(text: str) -> dict:
    return {"text": " ".join(text.split()), "font": corrections.FONT}


def motif(made: Made, kind: str) -> dict:
    return {"kind": kind, "why": BY_HAND, "town": (made.team.get("motif") or {}).get("town")}


def add_logo(made: Made, picture: Path) -> dict:
    """a sponsor's logo from a picture of the user's"""
    logos = data_of(made) / "logos"
    try:
        name = f"my_{slug(picture.stem)}_{hashlib.sha256(picture.read_bytes()).hexdigest()[:8]}"
        logofiles.prepare(picture, logos, name)
        return {"logo": name, "mode": logofiles.mode(logos, name)}
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise FantasyError(f"{picture.name} cannot be used as a logo: {e}") from e


# ---------------------------------------------------------------- all the user's own


def own(data: Path) -> list[tuple[str, str, object]]:
    """(table, key, value) of the user's own corrections"""
    return [(name, key, value) for name, its in _own(data).items() for key, value in its.items()]


def remove(data: Path, name: str, key: str) -> None:
    """one of the user's own taken away: the kits made from then on do not follow it"""
    mine = _own(data)
    if mine.get(name, {}).pop(key, None) is not None:
        workshop.write(Path(data) / "corrections.json", mine)
    use_own(data)
