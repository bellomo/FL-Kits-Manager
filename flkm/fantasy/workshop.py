"""The data folder of the fantasy kits, and the steps that read and write it (fantasy_cli.py runs them).

  scan.json              the generic shirts of the game's teams (scan.py)
  corrections.json       the user's own corrections, if any
  brands_cache/          Wikidata's answers    logos/    fonts/
  fantasy/<country>/     teams whose shirts are all generic: invented kits
  coherent/<country>/    teams with real shirts: the generic ones made like them
    teams.json  crests/<id>.png  out/<id>/ (the pictures)  install/ (the kitserver folders)

A country's folder may be anywhere one or two levels under the data folder; teams3.json, where there is one, comes
before teams.json."""

import json
from concurrent.futures import Future
from pathlib import Path

import numpy as np
from PIL import Image

from flkm import catalog
from flkm.fantasy import crest as crests
from flkm.fantasy import (
    FantasyError,
    brands,
    cities,
    cloth,
    coherent,
    corrections,
    details,
    install,
    kitfiles,
    logofiles,
    shirtmarks,
)
from flkm.fantasy import run as runs
from flkm.fantasy.colour import hexs, lum
from flkm.fantasy.files import write_whole
from flkm.fantasy.marks import Logos
from flkm.fantasy.plan import KITS, SHIRTS
from flkm.fantasy.sponsorfolder import SponsorFolder
from flkm.fantasy.tables import use_own
from flkm.fantasy.web import Web, WebError, km, slug
from flkm.game import kits, logos
from flkm.photokit import kitfolder, texture

ALL = list(KITS)
WHITE, DARK, GOLD = (np.array(c, float) for c in ((244, 244, 242), (22, 23, 26), (212, 175, 55)))


class Inline:
    """a pool of one: in this process"""

    def map(self, f, jobs):
        return map(f, jobs)

    def submit(self, f, job) -> Future:
        done = Future()
        done.set_result(f(job))
        return done

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def ready(data: Path) -> None:
    """in every process that works: the shirt's geometry and the user's corrections"""
    use_own(data)
    cloth.ready()


def write(file: Path, value) -> None:
    write_whole(file, json.dumps(value, ensure_ascii=False, indent=1))


def logos_of(data: Path) -> Logos:
    return Logos(data / "logos")


# ---------------------------------------------------------------- the countries' folders


def folders(data: Path, only=None) -> list[Path]:
    """the countries' folders with teams in them; only: their names, or paths under the data folder"""
    found = sorted({f.parent for p in ("*/teams*.json", "*/*/teams*.json") for f in data.glob(p)})
    if only is None:
        return found
    names = {catalog._fold(install.safe(n)) for n in only}
    chosen = [d for d in found if catalog._fold(d.name) in names or d.relative_to(data).as_posix() in only]
    if not chosen:
        raise FantasyError(f"nothing prepared for {', '.join(only)} in {data}")
    return chosen


def teams_of(folder: Path) -> list[dict]:
    """the country's teams, with the kits to make ("todo") and the crest's place"""
    file = next(f for f in (folder / "teams3.json", folder / "teams.json") if f.is_file())
    out = []
    for t in json.loads(file.read_text(encoding="utf-8")):
        t = {"todo": ALL, "country": folder.name, "brand_info": {}} | t
        t["crest"] = str(folder / "crests" / f"{t['id']}.png")
        if "plans" in t:
            t["plans"] = {s: {k: runs._array(v) for k, v in p.items()} for s, p in t["plans"].items()}
        out.append(t)
    return out


def in_league(team: dict, leagues=None) -> bool:
    """is it a team of those leagues (None: any)? Capitals and accents do not count"""
    return not leagues or catalog._fold(team["league"]) in map(catalog._fold, leagues)


def places(where: list[Path]) -> list[tuple[Path, dict, Path]]:
    """(country's folder, team, its folder under FantasyKits); two teams of one name in a league: the id tells them"""
    out, seen = [], set()
    for d in where:
        for t in teams_of(d):
            rel = Path(*(install.safe(t[k] or "-") for k in ("country", "league", "name")))
            if str(rel).lower() in seen:
                rel = rel.with_name(f"{rel.name} {t['id']}")
            seen.add(str(rel).lower())
            out.append((d, t, rel))
    return out


# ---------------------------------------------------------------- prepare


def crest_colours(crest: Image.Image, n=4) -> list[np.ndarray]:
    """the crest's main colours"""
    a = np.asarray(crest.convert("RGBA").resize((96, 96)), float).reshape(-1, 4)
    a = a[a[:, 3] > 200][:, :3]
    key = (a // 32).astype(int) @ np.array([64, 8, 1])
    u, counts = np.unique(key, return_counts=True)
    return [np.median(a[key == k], axis=0) for k in u[np.argsort(-counts)][:n]]


def kit_colours(found: dict[str, kits.Kit]) -> dict[str, dict]:
    """slot -> {zone: its median colour} of the kits the team has now"""
    zones, _, _ = texture.zone_masks()
    out = {}
    for s in SHIRTS:
        if s in found:
            a = np.asarray(found[s].picture(2048).convert("RGB").resize((2048, 2048)))
            out[s] = {
                z: np.median(a[zones[z]], axis=0).astype(int).astype(float)
                for z in ("body", "sleeve", "shorts", "socks", "collar")
            }
    return out


def club_colours(kit: dict[str, dict], crest: Image.Image) -> dict[str, str]:
    """primary = the home shirt; secondary and accent = the next colours of the kits and the crest that stand apart"""
    order = "p1 body,p1 sleeve,p1 shorts,p1 collar,p2 body,p1 socks,p2 sleeve,p2 shorts,p3 body,p3 sleeve".split(",")
    seen = [kit[s][z] for s, z in (o.split() for o in order) if s in kit] + crest_colours(crest)

    def apart(a, b, least):
        return abs(lum(a) - lum(b)) + 0.2 * np.abs(a - b).sum() > least

    first = seen[0]
    second = next((c for c in seen if apart(c, first, 80)), WHITE if lum(first) < 128 else DARK)
    accent = next((c for c in seen if apart(c, first, 60) and apart(c, second, 60)), GOLD)
    return {"primary": hexs(first), "secondary": hexs(second), "accent": hexs(accent)}


class Prepare:
    """from the generic shirts of scan.json to the teams.json of each country"""

    def __init__(
        self, data: Path, game: Path, web: Web, say=print, banks=False, sources=None, sponsors=None, only=False
    ):
        """sources: team id -> the folder its real shirts are read in, when it is not the one of the map; sponsors: the
        folder of the user's own (sponsorfolder.py), which come first; only: no others"""
        self.data, self.web, self.say = data, web, say
        self.doing = lambda what: None  # hears what is being done, for the user
        self.catalog = catalog.load(game)
        self.map = install.base_map(install.map_file(game))
        self.sources = sources or {}
        self.sponsors = SponsorFolder(sponsors, self.catalog.teams) if sponsors else None
        self.chooser = brands.Chooser(web, data / "logos", say, banks, self.sponsors, only)
        self.known: dict[int, dict] = {}  # team id -> its row, for some new kits beside those it was made with (known)
        self.skipped: list[tuple[int, str, str]] = []  # (id, name, why) of the teams left out
        self.letters: set[str] = set()  # the companies written in letters
        self.counted: set[int] = set()  # the teams of beside
        self.motifs: dict[tuple[str, str], dict] = {}  # (country, league) -> what cities.motif keeps

    def beside(self, data: Path, now) -> int:
        """the invented kits of another data folder, in the game already: their makers, sponsors and motifs count as
        used in their leagues; now: the teams prepared here, left out. How many teams it counts"""
        seen = set(now) | self.counted
        before = len(seen)
        for folder in folders(data):
            for t in teams_of(folder):
                if "motif" not in t or t["id"] in seen:
                    continue
                seen.add(t["id"])
                kind, name = t["motif"]["kind"], t["motif"].get("drawing")
                used = self.motifs.setdefault((t["country"], t["league"]), {})
                for k in [kind] + ([f"{kind}/{name}"] if name else []):
                    used[k] = used.get(k, 0) + 1
                self.chooser.seen(t)
        self.counted |= seen
        return len(seen) - before

    def teams(self, generic: dict, only=None, leagues=None) -> dict[tuple[str, str], list[dict]]:
        """(kind, country) -> its teams, by league and id"""
        out: dict = {}
        for t in self.catalog.teams:
            todo = generic.get(str(t.id))
            country = t.country or "No country"
            league = t.league or "No league"
            if (
                not todo
                or only
                and catalog._fold(country) not in map(catalog._fold, only)
                or not in_league({"league": league}, leagues)
            ):
                continue
            folder = self.map.path_of(t.id)
            if folder is None or not folder.is_dir():
                self.skipped.append((t.id, t.name, "the game's own kits, no kitserver folder"))
                continue
            todo = [s for s in (*SHIRTS, "g1") if s in todo]
            todo += ["g2"] if "g1" in todo else []  # the goalkeeper's two are of one design
            real = kit_real(folder, todo)
            kind = "coherent" if real else "fantasy"
            row = {"id": t.id, "name": t.name.strip(), "league": league, "country": country}
            row["todo"] = todo if real else ALL
            if row["todo"]:
                out.setdefault((kind, country), []).append(row)
        return {k: sorted(v, key=lambda t: (t["league"], t["id"])) for k, v in sorted(out.items())}

    def _crest(self, team: dict, folder: Path) -> Image.Image | None:
        found = logos.find_crest(self.catalog.files, team["id"])
        if not found:
            self.skipped.append((team["id"], team["name"], "no crest in the game"))
            return None
        crest = crests.off_paper(logos.picture(found).convert("RGBA"))
        file = folder / "crests" / f"{team['id']}.png"
        file.parent.mkdir(parents=True, exist_ok=True)
        crest.save(file)
        return crest

    def country(self, kind: str, country: str, teams: list[dict], leagues=None, among=False) -> Path:
        """one country's teams.json (and crests); corrections included. leagues: only those are made anew, the others
        prepared before stay; among: only these teams are, all the others stay (and none of these is of the other kind
        any more)"""
        folder = self.data / kind / install.safe(country)
        ready_ = [(t, crest) for t in teams if (crest := self._crest(t, folder))]
        made = self._invented(ready_) if kind == "fantasy" else self._coherent([t for t, _ in ready_])
        file = folder / "teams.json"
        if among:
            ids = {t["id"] for t in teams}
            made += [t for t in _rows(file) if t["id"] not in ids]
            other = self.data / ("coherent" if kind == "fantasy" else "fantasy") / folder.name / "teams.json"
            if any(t["id"] in ids for t in _rows(other)):
                write(other, [t for t in _rows(other) if t["id"] not in ids])
        elif leagues:
            made += [t for t in _rows(file) if not in_league(t, leagues)]
        write(file, sorted(made, key=lambda t: (t["league"], t["id"])) if among or leagues else made)
        return folder

    def _under(self, team_id: int) -> Path:
        """where the colours of the club are read: the kits under the invented ones, while they are there"""
        folder = self.map.path_of(team_id)
        return folder if folder and folder.is_dir() else self.sources.get(team_id, folder)

    def _invented(self, teams) -> list[dict]:
        for t, _ in teams:
            if t["id"] in self.known:
                self.chooser.seen(self.known[t["id"]])
        new = [t for t, _ in teams if t["id"] not in self.known]
        lists = ("places", "clubs", "sights", "waters", *([] if self.chooser.only else ["companies"]))
        lands = [iso for iso in dict.fromkeys(self.web.iso_of(t["country"]) for t in new) if iso]
        self.web.together(*((kind, iso) for iso in lands for kind in lists))
        chosen = self.chooser.choose(new)
        for row in chosen.values():
            self.letters |= {row["brand_info"][s]["name"] for s in corrections.MARKS if "text" in row.get(s, {})}
        out, kept = [], []
        for t, crest in teams:
            if t["id"] in self.known:
                kept.append(self.known[t["id"]] | t | {"plans": self._beside(t)})
                continue
            found = {k.slot: k for k in kits.folder_kits(t["id"], self._under(t["id"]), "")}
            self.doing(f"{t['name']}: its colours and its town")
            colours = kit_colours(found)
            if not colours:
                self.skipped.append((t["id"], t["name"], "no kit to read its colours from"))
                continue
            town = cities.motif(self.web, t["name"], self.web.iso_of(t["country"]), self._motifs(t))
            row = t | {"colours": club_colours(colours, crest), "motif": town} | chosen[t["id"]]
            if not set(ALL) <= set(t["todo"]):  # only some of its kits: the new shirts differ from those that stay
                row["plans"] = self._beside(t)
            out.append(row | self._emblem(row))
        for line in corrections.fix_names(out):
            self.say(line)
        corrections.true_logos(out, self._true_logo)
        out += kept
        corrections.by_team(out)
        return out

    def _beside(self, team: dict) -> dict:
        """the team's shirts that stay, as plans"""
        folder = self.sources.get(team["id"]) or self._under(team["id"])
        return _plain(coherent.plans_beside(folder, team["todo"]))

    def unanswered(self) -> list[str]:
        """the companies written in letters only because no site said whether they have a logo"""
        return sorted(f"logo of {n}: {why}" for n, why in self.web.unknown.items() if n in self.letters)

    def _emblem(self, team: dict) -> dict:
        """{"emblem": the mark in the middle of the chest}: for a few teams the country's flag or the town's arms"""
        iso, dice = self.web.iso_of(team["country"]), np.random.default_rng([team["id"], 78]).random()
        says = details.often(team)
        try:
            if dice < says["flag"]:
                name, title = f"flag_{iso}", self.web.flags().get(iso)
            elif iso and dice < says["flag"] + says["arms"] and (town := cities.town_of(self.web, team["name"], iso)):
                near = [a for a in self.web.arms(iso) if a[0] == town["name"] and km(a[1:3], town["coord"]) < 30]
                name, title = f"arms_{iso}_{slug(town['name'])}", near[0][3] if near else None
            else:
                return {}
            if title and logos_of(self.data).file(name, "color") is None:
                logofiles.prepare(self.web.picture(title), self.data / "logos", name, whole=name.startswith("flag"))
            mark = title and logos_of(self.data).open(name, "color")
        except (WebError, OSError):  # nice to have
            return {}
        # a town's wide picture is the wordmark of its council: nobody would read it there
        good = title and mark.width < (2.2 if name.startswith("flag") else 1.3) * mark.height
        return {"emblem": {"logo": name, "mode": "color"}} if good else {}

    def again(self, folder: Path) -> list[int]:
        """the logos of a country already prepared, asked for again (Chooser.again): its teams.json written anew where
        they change; the ids of those teams"""
        file = folder / "teams.json"
        made = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else []
        mine = [t for t in made if "brand_info" in t]
        changed = self.chooser.again(mine)
        if changed:
            corrections.by_team(mine)
            write(file, made)
        return changed

    def _motifs(self, team: dict) -> dict:
        return self.motifs.setdefault((team["country"], team["league"]), {})

    def _true_logo(self, name: str, title: str) -> tuple[str, str] | None:
        made = self.chooser._prepared(name, title)
        return made and (made, logofiles.mode(self.data / "logos", made))

    def makers(self) -> None:
        """the clean logos of the makers, to know the small ones of the real shirts by"""
        for name, brand in shirtmarks.KNOWN.items():
            if logos_of(self.data).file(name) is None:
                try:
                    title = self.web.by_name(brand).get("logo")
                except WebError:
                    title = None
                if title:
                    self.chooser._prepared(name, title)

    def _coherent(self, teams) -> list[dict]:
        self.makers()
        out = []
        for t in teams:
            self.doing(f"{t['name']}: its real shirts")
            hand = corrections.coherent(t["id"])
            folder, marks = self.sources.get(t["id"]) or self.map.path_of(t["id"]), self.data / "logos"
            made = coherent.team_of(t, folder, t["todo"], hand, logos_of(self.data), marks)
            if made is None:
                self.skipped.append((t["id"], t["name"], "its real shirts cannot be read"))
                continue
            made["plans"] = _plain(made["plans"])
            out.append(made)
        return out


def known(data: Path, country: str, team_id: int, folder: Path, slots) -> dict | None:
    """the team's row of teams.json, when one of those kits in its folder is the one painted here from it: its
    maker and sponsors are on them, and need not be cut out of the shirts"""
    where = data / "fantasy" / install.safe(country)
    made = where / "out" / str(team_id)
    for row in _rows(where / "teams.json"):
        if row["id"] == team_id and any(_painted(folder, s, made / f"{s}.png") for s in slots):
            return row
    return None


def _painted(folder: Path, slot: str, png: Path) -> bool:
    worn = shirtmarks.texture_of(folder, slot) if png.is_file() else None
    return worn is not None and kitfiles.same(worn, png)


def _plain(plans: dict) -> dict:
    """as teams.json keeps them"""
    return {s: {k: runs._plain(v) for k, v in p.items()} for s, p in plans.items()}


def _rows(file: Path) -> list[dict]:
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else []


def kit_real(folder: Path, todo) -> bool:
    """has the team a shirt that is not to be made again?"""
    for s in SHIRTS:
        config = folder / s / "config.txt"
        if s not in todo and config.is_file():
            text = config.read_text(encoding="utf-8-sig", errors="replace")
            m = kitfolder._value(text, "KitFile")
            if m and (folder / s / f"{m.group(2)}.ftex").is_file():
                return True
    return False


def generic_shirts(data: Path) -> dict:
    file = data / "scan.json"
    if not file.is_file():
        raise FantasyError("no scan yet: run the scan step first")
    return json.loads(file.read_text(encoding="utf-8"))


def in_letters(folder: Path) -> list[str]:
    """the sponsors still written in letters: a logo found by hand may take their place (the logo step)"""
    out = set()
    for t in teams_of(folder):
        for k in corrections.MARKS:
            if "text" in t.get(k, {}):
                out.add(t[k]["text"])
    return sorted(out)
