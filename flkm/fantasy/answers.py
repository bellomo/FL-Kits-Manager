"""The answers that come with the app (data/answers.zip), so that the first team of a country does not wait minutes for
Wikidata: its lists of every country (facts, CC0) and where on Wikimedia the logos found are; no picture. Packed from a
folder of kept answers (brands_cache) by scripts/pack_answers.py; what is not in it is asked as ever."""

import functools
import json
import zipfile
from pathlib import Path

from flkm.fantasy.tables import DATA

SHIPPED = DATA / "answers.zip"
KINDS = ("companies", "places", "clubs", "sights", "waters", "arms", "name")
LOGOS = "logos.json"


class Ready:
    """the answers of such a file"""

    def __init__(self, file: Path):
        self.zip = zipfile.ZipFile(file)
        self.names = set(self.zip.namelist())

    def read(self, name: str) -> str | None:
        return self.zip.read(name).decode("utf-8") if name in self.names else None

    @functools.cached_property
    def _logos(self) -> dict[str, list]:
        return json.loads(self.zip.read(LOGOS))

    def logo(self, name: str, q: str | None) -> str | bool | None:
        """the logo of the company (name as in the files: web.slug); False: it has none; None: not known"""
        whose, logo = self._logos.get(name, (None, None))
        return logo if q and q == whose else None


def ready() -> Ready | None:
    return Ready(SHIPPED) if SHIPPED.is_file() else None


def pack(cache: Path, file: Path) -> Path:
    """the answers kept in that folder as one file. A logo is kept by its company's name alone: here only where one
    company has that name, with its Q number"""
    from flkm.fantasy.web import slug

    lists = {f.name: f.read_text(encoding="utf-8") for f in sorted(Path(cache).glob("*.json"))}
    out = {n: text for n, text in lists.items() if n in ("countries.json", "flags.json") or n.split("_")[0] in KINDS}
    named: dict[str, set] = {}
    for name, text in out.items():
        for c in json.loads(text) if name.startswith("companies_") else []:
            named.setdefault(slug(c["name"]), set()).add(c["q"])
    logos = {}
    for name, text in lists.items():
        who, logo = name.removeprefix("logo_").removesuffix(".json"), json.loads(text)
        if name.startswith("logo_") and logo is not None and len(named.get(who, ())) == 1:
            logos[who] = [*named[who], logo and logo.split("?")[0]]
    out[LOGOS] = json.dumps(logos, ensure_ascii=False)
    with zipfile.ZipFile(file, "w", zipfile.ZIP_LZMA) as made:
        for name, text in out.items():
            made.writestr(
                zipfile.ZipInfo(name), text, zipfile.ZIP_LZMA
            )  # without the date: the same answers, the same file
    return file
