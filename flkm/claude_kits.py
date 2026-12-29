"""The check of kits made from photos by Claude (Sonnet or Opus): Claude compares the kits made with their photos and
corrects team.json (colours, the place and size of the crest and of the maker's logo, logos found by mistake); the
kits are made again from it and checked once more, and what is still wrong becomes a note. For one kit, or for all the
kits of a team made from photos.

No time limit and no spending cap: Cancel stops a check (cancel.check() between the steps, and Claude's process).
"""

import json
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from flkm import render
from flkm.claude_run import Cancel, Done, Task
from flkm.photokit import PhotoKitError
from flkm.photokit import team as photo_team
from flkm.photokit.build import build_team
from flkm.photokit.draft import write_team_json

KITS = tuple(photo_team.SLOTS)  # home, away, third, gk
KIT_NAMES = {"home": "home", "away": "away", "third": "third", "gk": "goalkeeper"}
CHECK_STEPS = ("Checking the kits with Claude", "Checking the corrections")


def _where(team) -> str:
    place = ", ".join(p for p in (team.league, team.country) if p)
    return f" ({place})" if place else ""


FENCED = re.compile(r"```(?:json)?\s*(\[.*?\]|\{.*?\})\s*```", re.DOTALL)


def json_values(answer: str):
    """the JSON lists and objects in an answer: the ones in a code block first, then the others (Claude may write
    a few words around the JSON)"""
    for match in FENCED.finditer(answer):
        try:
            yield json.loads(match.group(1))
        except ValueError:
            pass
    decoder = json.JSONDecoder()
    for i, ch in enumerate(answer):
        if ch in "[{":
            try:
                found, _ = decoder.raw_decode(answer, i)
            except ValueError:
                continue
            yield found


COLOURS = ("body", "sleeve", "cuff", "collar", "shorts", "socks", "maker_color", "numbers")
PLACED = ("crest_pos", "maker_logo", "maker_pos")  # a logo placed on the shirt: tx, tw, cy
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

CHECK_PROMPT = """You check kit textures that an app made from product photos of the football club {name}{where}. In
this folder:
- ref/: the product photos (home_1.png is the home shirt, back_home_1.png its back, home_shorts_1.png,
  home_socks_1.png; the same for away, third, gk);
- check/<kit>_mannequin.png: the kit made, worn by the game's model (front, side and back), and
  check/<kit>_texture.png: its texture;
- team.json: what the kits are made from.

Compare each kit made with its photos: the colours of the body, sleeves, collar, cuffs, shorts and socks; the colour of
the maker's logo and of the numbers; the place and size of the crest and of the maker's logo on the chest; logos that
are on the kit made but not on the shirt.

The kits to check, with the values you may change:
{kits}

Colours are "#rrggbb". A logo's place: tx = the horizontal centre as a fraction of the torso width (0 left, 0.5
middle, 1 right, as seen from the front), tw = its width as a fraction of the torso width, cy = its vertical centre as
a fraction of the shirt's height (0 collar, 1 hem). remove_logos: the "file" of logos in chest_logos or back_logos that
are not on the shirt.
{fix}
Answer with a JSON object only, nothing else, one entry per kit:
{{"home": {{"ok": true, "problems": [], "changes": {{}}}},
 "away": {{"ok": false, "problems": ["the sleeves are white on the photo"], "changes": {{"sleeve": "#ffffff",
 "crest_pos": {{"tx": 0.7, "tw": 0.16, "cy": 0.19}}, "remove_logos": ["logos/away_1_c03.png"]}}}}}}
"""
FIX = """Put in "changes" what corrects a problem; leave out what is right. Say in "problems" what you cannot correct
with these values (a pattern, a sponsor, a detail)."""
REPORT = """These kits were corrected already: only say what is still wrong, in "problems"; leave "changes" empty."""


def editable(kit: dict) -> dict:
    """the values of a kit of team.json that a check may change"""
    out = {k: kit[k] for k in COLOURS if k in kit}
    for k in PLACED:
        if k in kit:
            out[k] = {p: kit[k][p] for p in ("tx", "tw", "cy") if p in kit[k]}
    for k in ("chest_logos", "back_logos"):
        if kit.get(k):
            out[k] = [logo["file"] for logo in kit[k] if "file" in logo]
    return out


def check_task(team, kits: dict[str, dict], model: str, fix: bool = True) -> Task:
    """the check of kits ({kit: its team.json entry}) by Claude: it reads the photos and the kits made"""
    shown = "\n".join(f"- {k}: {json.dumps(editable(v), ensure_ascii=False)}" for k, v in kits.items())
    return Task(
        kind="kit check",
        what=f"Check the kits made for {team.name}" + (" and correct them" if fix else ""),
        prompt=CHECK_PROMPT.format(name=team.name, where=_where(team), kits=shown, fix=FIX if fix else REPORT),
        model=model,
        tools=("Read",),
        tokens=80000,
    )


@dataclass(frozen=True)
class Verdict:
    ok: bool
    problems: list[str]
    changes: dict


def verdicts(answer: str, kits) -> dict[str, Verdict]:
    """what Claude said of each kit checked (a kit it said nothing of is not in it)"""
    for value in json_values(answer):
        if isinstance(value, dict) and any(k in value for k in kits):
            out = {}
            for k in kits:
                v = value.get(k)
                if isinstance(v, dict):
                    problems = [str(p) for p in v.get("problems") or [] if str(p).strip()]
                    changes = v.get("changes") if isinstance(v.get("changes"), dict) else {}
                    out[k] = Verdict(bool(v.get("ok")) and not problems, problems, changes)
            return out
    return {}


def _fraction(value, low: float, high: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        return None
    return round(float(value), 4)


def apply_changes(kit: dict, changes: dict) -> tuple[list[str], list[str]]:
    """applies a check's changes to a kit of team.json (in place): (what was changed, what was refused)"""
    done, refused = [], []
    for key, value in changes.items():
        if key in COLOURS:
            if isinstance(value, str) and _HEX.match(value):
                if kit.get(key, "").lower() != value.lower():
                    kit[key] = value.lower()
                    done.append(f"{key} {value.lower()}")
            else:
                refused.append(f"{key}: {value!r} is not a colour")
        elif key in PLACED:
            if key not in kit or not isinstance(value, dict):
                refused.append(f"{key}: not on this kit")
                continue
            limits = {"tx": (0, 1), "tw": (0.01, 1), "cy": (0, 1)}
            for p, v in value.items():
                f = _fraction(v, *limits[p]) if p in limits else None
                if f is None:
                    refused.append(f"{key}.{p}: {v!r}")
                elif kit[key].get(p) != f:
                    kit[key][p] = f
                    done.append(f"{key}.{p} {f:g}")
        elif key == "remove_logos" and isinstance(value, list):
            for file in value:
                for where in ("chest_logos", "back_logos"):
                    kept = [lg for lg in kit.get(where, []) if lg.get("file") != file]
                    if len(kept) != len(kit.get(where, [])):
                        kit[where] = kept
                        done.append(f"removed {file}")
                        break
                else:
                    refused.append(f"remove_logos: {file} is not on this kit")
        else:
            refused.append(f"{key}: cannot be changed")
    return done, refused


def previews(work: Path, kits) -> None:
    """the kits made, as the check shows them to Claude: check/<kit>_mannequin.png and check/<kit>_texture.png"""
    folder = Path(work) / "check"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for k in kits:
        texture = Image.open(Path(work) / f"{k}.png")
        render.picture(texture, "mannequin", 600, plain=True).save(folder / f"{k}_mannequin.png")
        render.texture(texture, 1024).save(folder / f"{k}_texture.png")


def _read_team(work: Path) -> dict:
    return json.loads((Path(work) / "team.json").read_text(encoding="utf-8"))


# --- a check -------------------------------------------------------------------------------------------------------


@dataclass
class Context:
    """what a check needs: run(task, folder) runs a Claude task (logged; Cancelled when stopped); step(number, text)
    says which step starts"""

    makers: Path
    run: Callable[[Task, Path], Done]
    step: Callable[[int, str], None]
    cancel: Cancel
    check_model: str  # "sonnet" or "opus"


def check_kits(team, work: Path, kits: list[str], ctx: Context) -> list[str]:
    """Claude checks the kits made in work (and corrects team.json; they are made again, then checked once more):
    the notes of what is still wrong. Uses ctx.check_model."""
    work = Path(work)
    previews(work, kits)
    ctx.step(1, CHECK_STEPS[0])
    team_json = _read_team(work)
    done = ctx.run(check_task(team, {k: team_json["kits"][k] for k in kits}, ctx.check_model), work)
    said = verdicts(done.text, kits)
    notes, changed = [], []
    for k in kits:
        v = said.get(k)
        if v is None:
            notes.append(f"{k}: Claude did not say whether it is right")
            continue
        applied, refused = apply_changes(team_json["kits"][k], v.changes)
        if applied:
            changed.append(k)
            notes.append(f"{k}: corrected by Claude ({', '.join(applied)})")
        notes += [f"{k}: correction refused, {r}" for r in refused]
        if not applied:
            notes += [f"{k}: {p}" for p in v.problems]
    if not changed:
        return notes
    write_team_json(str(work / "team.json"), team_json)
    build_team(str(work), str(ctx.makers))
    previews(work, changed)
    ctx.cancel.check()
    ctx.step(2, CHECK_STEPS[1])
    done = ctx.run(check_task(team, {k: team_json["kits"][k] for k in changed}, ctx.check_model, fix=False), work)
    again = verdicts(done.text, changed)
    for k in changed:
        notes += [f"{k}: still {p}" for p in (again[k].problems if k in again else [])]
    return notes


def made_kits(work: Path) -> list[str]:
    """the kits drawn from photos in a team's work folder (in team.json, with their texture): the ones Claude can
    check (it corrects team.json and the kits are drawn again from it); none for kits made by the pixel mapping"""
    work = Path(work)
    try:
        team = _read_team(work)
        kits = team["kits"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    if team.get("method", "drawn") != "drawn":
        return []
    return [k for k in KITS if k in kits and (work / f"{k}.png").is_file()]


def check_made(team, work: Path, ctx: Context, kit: str | None = None) -> photo_team.MadeTeam:
    """the Check with Claude… of one kit made from photos, or of all the team's kits made from photos (kit None):
    checked, corrected, made again; the textures of the kits checked, with the notes"""
    work = Path(work)
    made_here = made_kits(work)
    kits = [kit] if kit else made_here
    if not kits or not set(kits) <= set(made_here):
        what = f"the {KIT_NAMES[kit]} kit" if kit else "no kit"
        raise PhotoKitError(f"{what} of {team.name} was not made from photos")
    notes = check_kits(team, work, kits, ctx)
    made = photo_team.made_before(work)
    made.textures = {s: p for s, p in made.textures.items() if s in {photo_team.SLOTS[k] for k in kits}}
    made.notes = notes
    return made
