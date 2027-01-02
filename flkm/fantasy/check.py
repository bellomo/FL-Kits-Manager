"""The check of the kits just made by Claude: it looks at each team's kits (worn, and the chests and backs close) as a
person would, and what it finds is put right as by hand. No Qt here.

Claude only answers; what it may correct is a closed list, and every value is looked at before it is believed:

  no_logo     a logo that is blurred, cut, empty or a photograph: the sponsor is written in letters, or changes
  in_colour   a logo that in one colour is only a disc or a box: it keeps its colours
  no_sponsor  a company no shirt would carry: another one is chosen
  names       a sponsor written in letters with its official name: the short one, made of the same letters
  colours     the club's three colours, read wrong

The corrections go in the user's own corrections.json, in the data folder: the generator follows them from then on. Only
the teams corrected are made again, then they are looked at once more; what is still wrong, or cannot be corrected, is
said on the team. Kits made like a team's real shirts have no such values: they are only looked at.

When Claude does not answer, or a usage limit is reached, the kits stay as they are, and those teams are not checked."""

import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from flkm.claude_kits import json_values
from flkm.claude_run import Cancel, Cancelled, ClaudeError, Done, Task
from flkm.fantasy import brands, corrections, sheets, workshop
from flkm.fantasy.job import PLACES, Look, Made, Step

from flkm.fantasy.tables import table, use_own
from flkm.fantasy.web import norm

KIND = "fantasy check"
TOGETHER = 6  # teams looked at in a run
GUESS = 60000  # tokens of a run, before the app has seen any
MODEL = "sonnet"
FIXES = ("no_logo", "in_colour", "no_sponsor", "names", "colours")
COLOURS = ("primary", "secondary", "accent")
LONGEST = 24  # letters of a name on a shirt
_HEX = re.compile(r"#[0-9a-fA-F]{6}")

PROMPT = """You check football kits that a program invented for the teams of a video game. The sponsors and makers are
real companies, the designs are invented: do not judge the taste, nor whether the club really has that sponsor.

Read every picture. Each one is a team's: above, its kits worn (home, away, third, the goalkeepers' with their backs);
below, the chest and the back of each kit from near. A frame in red is the chest of a real shirt of the team, and the
marks beside it were cut out of real shirts.

{teams}

Look only for defects a player of the game would see:
- a sponsor's logo that is blurred, cut off, empty, a photograph, or a plain disc or box where its name is lost;
- a mark that cannot be read on its cloth, or that covers another one;
- a "company" no shirt would carry (an office, a weapon, a thing that is not a company);
- a sponsor in letters that is a long official name, where people know a short one;
- something painted in the wrong place, torn or left out.
A small mark that is hard to read at this size is not a defect. Most kits are right: say so.
{fix}
Answer with a JSON object only, nothing else, one entry per team, by its id:
{{"123": {{"problems": [], "fixes": []}},
 "456": {{"problems": ["the chest sponsor is an empty box"], "fixes": [{{"fix": "in_colour", "mark": "sponsor"}}]}}}}
"""
FIX = """
In "fixes" put what corrects a problem, only these:
- {"fix": "no_logo", "mark": "sponsor"}: this logo is not to be used;
- {"fix": "in_colour", "mark": "sponsor"}: this logo, now in one colour, keeps its own colours;
- {"fix": "no_sponsor", "mark": "sponsor"}: this is no sponsor, another is to be chosen;
- {"fix": "names", "mark": "sponsor", "name": "SABC"}: the short name people know, for a sponsor in letters;
- {"fix": "colours", "primary": "#rrggbb", "secondary": "#rrggbb", "accent": "#rrggbb"}: the club's colours, only when
  they were clearly read wrong.
"mark" is one of the marks listed for the team; a team without marks can have no fixes. Say in "problems", in a few
words each, everything that is wrong, also what no fix corrects."""
REPORT = """
These kits were corrected already: only say what is still wrong, in "problems"; leave "fixes" empty."""


class Stop(threading.Event):
    """the Event that stops a run; set, it ends Claude's process too"""

    def __init__(self):
        super().__init__()
        self.claude = Cancel()

    def set(self) -> None:
        super().set()
        self.claude.cancel()


@dataclass(frozen=True)
class Checked:
    """what a check says of a team, to `tell`: checking, right, corrected (the kits are other ones), noted, or not
    checked (text: why); notes: what is left to look at"""

    id: int
    state: str
    text: str = ""
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Verdict:
    problems: list[str]
    fixes: list[dict]


# ---------------------------------------------------------------- what Claude is asked


def runs(teams: int) -> int:
    """how many runs of Claude look at so many teams once"""
    return -(-teams // TOGETHER)


def about(teams: int, model: str = MODEL) -> Task:
    """a run as the user is told of it before: for its estimate"""
    some = f", in {runs(teams)} runs like the one below" if runs(teams) > 1 else ""
    what = f"Look at the new kits of {teams} team{'' if teams == 1 else 's'}{some}, and correct them"
    return Task(KIND, what, "", model, ("Read",), GUESS)


def picture(made: Made, data: Path, file: Path) -> Path:
    """what Claude looks at for a team: its kits worn, and the chests from near"""
    team = made.team
    real = made.look.folder if not made.invented else None
    rows = [
        sheets.worn(made.pictures, made.look.name, made.slots),
        sheets.close(made.pictures, team, real, workshop.logos_of(data), made.slots),
    ]
    out = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)), "white")
    out.paste(rows[0], (0, 0))
    out.paste(rows[1], (0, rows[0].height))
    file.parent.mkdir(parents=True, exist_ok=True)
    out.save(file)
    return file


def marks_of(made: Made) -> dict[str, dict]:
    """the team's sponsors that can be corrected: mark -> company, and its logo or the letters"""
    info = made.team.get("brand_info", {})
    out = {}
    for mark in corrections.MARKS:
        drawn, company = made.team.get(mark), info.get(mark, {})
        if made.invented and drawn and company.get("name"):
            how = {"letters": drawn["text"]} if "text" in drawn else {"logo": drawn["logo"], "in": drawn.get("mode")}
            out[mark] = {"company": company["name"]} | how
    return out


def _described(made: Made, file: Path) -> str:
    look = made.look
    lines = [
        f"- {file.name}: team {look.id}, {look.name} ({look.league}, {look.country}); kits {', '.join(made.slots)}"
    ]
    if made.invented:
        colours = made.team.get("colours", {})
        lines.append("  colours: " + ", ".join(f"{k} {colours[k]}" for k in COLOURS if k in colours))
    for mark, m in marks_of(made).items():
        how = f'in letters: "{m["letters"]}"' if "letters" in m else f"logo in {_in(m['in'])}"
        lines.append(f"  {mark} ({PLACES[mark]}): {m['company']}, {how}")
    return "\n".join(lines)


def _in(mode: str | None) -> str:
    return "its colours" if mode == "color" else "one colour"


def task(some: list[tuple[Made, Path]], model: str, fix: bool = True) -> Task:
    """a look at some teams' pictures"""
    said = about(len(some), model)
    prompt = PROMPT.format(teams="\n".join(_described(m, f) for m, f in some), fix=FIX if fix else REPORT)
    return Task(said.kind, said.what, prompt, model, said.tools, said.tokens)


# ---------------------------------------------------------------- what it answered


def verdicts(answer: str, ids) -> dict[int, Verdict]:
    """what Claude said of each team (one it said nothing of is not there)"""
    for value in json_values(answer):
        if not isinstance(value, dict) or not any(str(i) in value for i in ids):
            continue
        out = {}
        for i in ids:
            v = value.get(str(i))
            if isinstance(v, dict):
                problems, fixes = (v.get(k) if isinstance(v.get(k), list) else [] for k in ("problems", "fixes"))
                problems = [" ".join(str(p).split())[:200] for p in problems if str(p).strip()]
                out[i] = Verdict(problems, [f for f in fixes if isinstance(f, dict)])
        return out
    return {}


def _shortens(name: str, whole: str) -> bool:
    """is it made of the other's letters, in their order? "SABC" is of the South African Broadcasting Corporation"""
    letters = iter(norm(whole).replace(" ", ""))
    mine = norm(name).replace(" ", "")
    return bool(mine) and all(c in letters for c in mine)


def correction(made: Made, fix: dict) -> tuple[str, str, object] | str:
    """a fix as an entry of corrections.json (table, key, value); a text: why it is refused"""
    kind, mark = fix.get("fix"), fix.get("mark")
    if kind not in FIXES:
        return f"{kind}: not a correction it can make"
    if not made.invented:
        return f"{kind}: these kits follow the team's real shirts"
    if kind == "colours":
        given = {k: fix[k].lower() for k in COLOURS if isinstance(fix.get(k), str) and _HEX.fullmatch(fix[k])}
        now = made.team["colours"]
        if not given or now | given == now:
            return "colours: none that is another"
        return "teams", str(made.look.id), {"colours": now | given}
    m = marks_of(made).get(mark) if isinstance(mark, str) else None
    if m is None:
        return f"{kind}: no such mark, {mark}"
    company = made.team["brand_info"][mark]
    if company.get("from") == brands.FOLDER and kind != "in_colour":
        return f"{kind}: {m['company']} is of the user's own sponsors"
    if kind == "no_sponsor":
        if company.get("from") == "shop" or not made.team["brand_info"].get("iso"):
            return f"no_sponsor: {m['company']} is not in a country's list"
        return "no_sponsor", made.team["brand_info"]["iso"], m["company"]
    if kind == "names":
        name = fix.get("name")
        if "letters" not in m or not isinstance(name, str) or len(name) > LONGEST or not _shortens(name, m["company"]):
            return f"names: {name} for {m['company']}"
        name = " ".join(name.split())
        return ("names", m["company"], name) if name != m["letters"] else f"names: {name} is there already"
    if "logo" not in m or company.get("from") == "shop":
        return f"{kind}: {m['company']} has no logo of its own"
    if kind == "in_colour" and m["in"] == "color":
        return f"in_colour: {m['logo']} has its colours already"
    return kind, m["logo"], "seen by Claude"


def _holds(made: Made, entry: tuple[str, str, object]) -> bool:
    """does a correction made for another team concern this one too?"""
    name, key, value = entry
    for m in marks_of(made).values():
        if (
            name in ("no_logo", "in_colour")
            and m.get("logo") == key
            or name == "names"
            and m["company"] == key
            and "letters" in m
        ):
            return True
        if name == "no_sponsor" and m["company"] == value and made.team["brand_info"].get("iso") == key:
            return True
    return False


def _in_words(entry: tuple[str, str, object]) -> str:
    name, key, value = entry
    return {
        "no_logo": f"logo {key} not used",
        "in_colour": f"logo {key} in its colours",
        "no_sponsor": f"{value} is no sponsor",
        "names": f"{key} is {value}",
        "teams": "the club's colours",
    }[name]


def write(data: Path, entries: list[tuple[str, str, object]]) -> None:
    """into the user's own corrections; what they and the app had for the same key stays, unless it is said anew"""
    use_own(data)
    file = Path(data) / "corrections.json"
    mine = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    for name, key, value in entries:
        mine_ = mine.setdefault(name, {})
        before = mine_.get(key, table("corrections")[name].get(key))
        if name == "teams":
            value = (before or {}) | value
        elif name == "no_sponsor":
            value = list(dict.fromkeys([*(before or []), value]))
        mine_[key] = value
    workshop.write(file, mine)
    use_own(data)


# ---------------------------------------------------------------- the check


class Check:
    def __init__(
        self,
        data: Path,
        ask: Callable[[Task, Path], Done],
        again: Callable[[list[Look]], dict[int, Made]],
        tell: Callable,
        stop: threading.Event,
        model: str = MODEL,
    ):
        """ask runs a task of Claude in a folder; again makes some teams anew (job.py), with the corrections as they
        are then"""
        self.data, self.ask, self.again, self.tell, self.stop, self.model = Path(data), ask, again, tell, stop, model
        self.why = ""  # why Claude is asked no more

    def run(self, made: dict[int, Made]) -> dict[int, Made]:
        """the kits after the check: other ones for the teams corrected"""
        made = dict(made)
        notes: dict[int, list[str]] = {}
        entries: dict[int, list] = {}
        for team_id, verdict in self._look(made, fix=True).items():
            notes[team_id] = list(verdict.problems)
            for fix in verdict.fixes:
                entry = correction(made[team_id], fix)
                if isinstance(entry, str):
                    notes[team_id].append(f"correction refused, {entry}")
                else:
                    entries.setdefault(team_id, []).append(entry)
        every = [e for its in entries.values() for e in its]
        for team_id, m in made.items():  # what holds for all: the other teams with that logo, or that company
            if team_id not in entries and any(_holds(m, e) for e in every):
                entries[team_id] = []
        for team_id, its in notes.items():
            if team_id not in entries:
                self._said(team_id, "noted" if its else "right", its)
        if not entries:
            return made
        write(self.data, every)
        self.tell(Step(f"Making again the kits of {len(entries)} team{'' if len(entries) == 1 else 's'}, corrected"))
        new = self.again([made[i].look for i in entries])
        for team_id in entries:
            made.pop(team_id)  # its old pictures are gone
        made |= new
        self.why = ""
        done = self._look(new, fix=False, unsaid="corrected, not checked again")
        for team_id, verdict in done.items():
            what = ", ".join(_in_words(e) for e in entries[team_id]) or "a logo or a sponsor corrected on another team"
            self.tell(Checked(team_id, "corrected", what, tuple(verdict.problems)))
        return made

    def _said(self, team_id: int, state: str, notes) -> None:
        self.tell(Checked(team_id, state, notes=tuple(notes)))

    def _look(self, made: dict[int, Made], fix: bool, unsaid="") -> dict[int, Verdict]:
        """what Claude says of the teams, some at a time; the teams it does not answer about are told as not checked"""
        out: dict[int, Verdict] = {}
        ids = list(made)
        for n in range(0, len(ids), TOGETHER):
            some = ids[n : n + TOGETHER]
            said = {} if self.why else self._some({i: made[i] for i in some}, fix, (n, len(ids)))
            out |= said
            for i in some:
                if i not in said:
                    why = self.why or "Claude did not say whether they are right"
                    self.tell(Checked(i, "not checked", f"{unsaid}: {why}" if unsaid else why))
        return out

    def _some(self, made: dict[int, Made], fix: bool, at: tuple[int, int]) -> dict[int, Verdict]:
        if self.stop.is_set():
            self.why = "cancelled"
            return {}
        first, teams = at
        self.tell(Step(f"Claude looks at the kits: {first + 1}-{first + len(made)} of {teams} teams"))
        folder = self.data / "check"
        for i in made:
            self.tell(Checked(i, "checking"))
        try:
            shown = [(m, picture(m, self.data, folder / f"{i}.png")) for i, m in made.items()]
            return verdicts(self.ask(task(shown, self.model, fix), folder).text, list(made))
        except Cancelled:
            self.why = "cancelled"
        except (ClaudeError, OSError) as e:
            self.why = str(e)
        return {}
