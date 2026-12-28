"""The corrections made by hand, so that the method makes the same kits again (data/corrections.json).

names           company as Wikidata names it -> the name a shirt shows
swap            country -> {what was picked but is no sponsor (offices, arms makers, things): the real company put in
                its place, or some, one for each team in turn}
logos           company -> its true logo, chosen by eye: "file" on Commons, "mode" when the automatic one is wrong
no_logo         logo that came from Commons and is not to be used (blurred, not whole, a photograph) -> why: the name is
                written in letters
in_colour       logo that in one colour is a disc or a box without its name -> why: it keeps its colours
levels          country -> {league: 0 first division, 1 second, 2 third, 3 fourth and lower}
teams           fantasy team -> what is written over the automatic choice (any key of teams.json)
real_shirts     team -> its shirts that look generic to scan.py and are real
generic_shirts  team -> {shirt: why} that scan.py does not find: S drawn by Mod Studio, P same style, F made by a fan
                pack's generator, M missing
coherent        team with real shirts -> how to read its marks (shirtmarks.py, coherent.py):
  sponsor, back, maker  the shirt (p1, p2, p3) whose sponsor, back sponsor or maker is taken
  rect, ink       the sponsor's rectangle, units of 10 pixels from (774, 1190), and how it is cut: b as a printed box, o
                  as a disc, or its colours (w white, k black, #rrggbb), commas between them
  box             the shirt whose sponsor is taken with the cloth round it
  asis            the box stays as it is (its ground is printed)    nosmall  no search for the small writing
  clear           rectangles made plain cloth first                 mono     in one colour on every cloth
  same            its true logo or another team's cut, by name; one: in one colour (with rect: its size and place)
  text            its name in letters (with rect)                   y        the height of its middle
  keep            the cut is right, whatever its score              none     no sponsor: the real shirt has none
  noback          what was cut on the back is no mark
  kits            the design of a shirt the team lacks: {"p3": {"recipe"...}} as in plan.py
  logo            the maker's logo, by name; "-": what was cut there is no maker"""

from flkm.fantasy.tables import table
from flkm.fantasy.web import slug

FONT = "bahnschrift.ttf"
MARKS = ("sponsor", "back_sponsor", "top_sponsor", "sleeve_sponsor")


def coherent(team_id: int) -> dict:
    return table("corrections")["coherent"].get(str(team_id), {})


def fix_names(teams: list[dict]) -> list[str]:
    """better names and other companies on the teams of fantasy kits, in place; what changed, to say"""
    names, swap = table("corrections")["names"], table("corrections")["swap"]
    turn: dict[str, int] = {}
    said = []
    for t in teams:
        for k in MARKS:
            info = t.get("brand_info", {}).get(k)
            if not info:
                continue
            old = info["name"]
            new = swap.get(t["country"], {}).get(old)
            if isinstance(new, list):
                turn[old] = turn.get(old, -1) + 1
                new = new[turn[old] % len(new)]
            if new:
                info.update({"name": new, "q": None, "from": "corrections"})
            elif "text" in t[k]:  # a logo says its own name
                new = names.get(old)
            if new and new != t[k].get("text"):
                said.append(f"{t['id']} {t['name']}: {k} {old} -> {new}")
                t[k] = {"text": new, "font": t[k].get("font", FONT)}
    return said


def true_logos(teams: list[dict], prepared) -> None:
    """the true logo in place of a name in letters, in place; prepared(name, title) -> the logo's name, or None"""
    logos = table("corrections")["logos"]
    for t in teams:
        for k in MARKS:
            text = t.get(k, {}).get("text")
            if text not in logos:
                continue
            made = prepared("real_" + slug(text), logos[text]["file"])
            if made:
                t[k] = {"logo": made[0], "mode": logos[text].get("mode", made[1])}
                t["brand_info"].setdefault(k, {})["name"] = text


def by_team(teams: list[dict]) -> None:
    """what was chosen by hand for one team wins over all the rest"""
    for t in teams:
        t.update(table("corrections")["teams"].get(str(t["id"]), {}))
