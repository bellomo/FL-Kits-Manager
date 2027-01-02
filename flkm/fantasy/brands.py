"""Makers and sponsors for the fantasy kits, chosen for any team of any country.

Sponsors come in steps, nearest first, so a team of a small league or country is never left without one: the town
(companies with their seat within 40 km) -> the country -> its region -> companies working across the continent; and
small shops of the town for lower leagues of countries where few companies are known. Famous companies go to top
leagues, small and local ones to lower leagues; inside a league and a country the same company is picked less again.
Makers have weights by league level and region (data/brands.json). Without a usable logo the name is written in
letters. Banks only when asked for (`banks`): the kits made before that option have none. Companies: Wikidata (CC0);
logos: Wikimedia Commons, kept in the user's data folder."""

import functools
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image

from flkm.fantasy import FantasyError, logofiles, shops, sponsorfolder
from flkm.fantasy.cities import town_of
from flkm.fantasy.corrections import MARKS
from flkm.fantasy.run import pick
from flkm.fantasy.tables import region_of, table
from flkm.fantasy.web import Web, WebError, km, norm, slug

NOT_A_BRAND = re.compile(  # offices, schools, projects, arms makers...
    r"infrastruktur|infrastructure|\bTPP\b|\bHPP\b|power plant|postal|institut|[ée]cole|school|universit|projet|"
    r"project|programme|program\b|ministr|minist[èe]re|agence|agency|authority|autorit|office national|embassy|"
    r"ambassade|commission|council|conseil|federation|f[ée]d[ée]ration|association|hospital|h[ôo]pital|foundation|"
    r"fondation|centre |center |strat[ée]g|\bteam\b|\.\w{2,4}$|nekretnine|javno preduze|public enterprise|"
    r"national park|orchestra|zajednic|udruženje|aussiebum|apparel|nso group|uvision|spyware|cyber weapon|incident|"
    r"accident|disaster|YIFY|network of|^list of|^\w+s? in [A-Z]|organi[sz]ation|\bfund\b|tramway|\btrams\b|"
    r"chemins de fer|railways co|raytheon|lockheed|films company|healing|testing|research|\bPE\b|\bJP\b|society|"
    r"sociedad de|theat|\bopera\b|police|army|prison|cemetery|war crime|massacre|"
    r"forges de zeebrugge|\bindela\b|sikorsky|namchongang|martin-baker|motor sich|\bENAER\b|tobacco|"
    r"caisse nationale|\bGIZ\b|czechinvest|crown estate|social security",
    re.I,
)
NOT_A_KIND = re.compile(
    r"football (team|club)|soccer|sports? (club|team)|basketball|political party|trade union|central bank|"
    r"fictional|universe\b|(car|automobile) model|intergovernmental|non-?profit|consumer organi|charit|\bmine\b|"
    r"front organi|offshore company",
    re.I,
)
BUSINESS = re.compile(
    r"compan|business|enterprise|brand|corporation|cooperative|manufactur|brewer|bank|conglomerate|retail|mobile|"
    r"airline",
    re.I,
)
ALCOHOL = re.compile(
    r"\bbeer|brewer|brasserie|distill|winer|\bwine|\brum\b|vodka|whisk|casino|lotter|\bbet|bet\b|heineken|guinness|"
    r"carlsberg",
    re.I,
)
BANK = re.compile(r"\b(bank|banking|banque|banca|banco|banka)\b", re.I)
NOT_A_BANK = re.compile(  # central banks, those of many states, and what only has a bank's name
    r"central bank|reserve bank|monetary author|bank for international|\bclubs?\b|museum|school|universit|exchange|"
    r"multilateral|international financial institution|post office|bureau de poste|"
    r"software|petroleum|brew|historic|building$|\blist\b|ministry|agency",
    re.I,
)
# what a company adds to its brand's name: "Marjane Group" and "Marjane Market" are both Marjane
PLAIN = set("sa ag ltd inc plc spa gmbh co company corporation limited group groupe grupo holding the".split())
ABROAD = ("other", "media", "tech", "build", "transport")  # kinds that no one sponsors in the next country
TRIES = 8  # companies looked at for one with a logo, before a name in letters
SIGN_TRIES = 12  # and for one with a sign, for the sleeve, before none
AHEAD = 100  # companies of a country whose logos are asked for together
SEARCHES = 10  # companies of a country searched for one by one, which is slow, before the next countries' are taken
KNOWN = 4  # Wikipedias with a page on a company of another country, for it to be on a shirt when logos are few
SPARE = 1.25  # logos looked for, for each place of a country's shirts: some cannot be used, or do not suit a sleeve
Q = re.compile(r"Q\d+")
SIGN = 2.2  # a logo wider than this, in heights, is a name written out: not for the sleeve
SLOTS = MARKS
SMALL_WORDS = "de du des with for & la le les et of the and d l y del da do i a s to".split()
# how famous the sponsors of each level are: the place in the country's own ranking (0 the best known), how strictly
FAME = ((0.0, 0.25), (0.30, 0.22), (0.60, 0.25), (0.85, 0.30))
FOLDER = "folder"  # where a sponsor of the user's own comes from
LONG = 22  # letters of a name that would end up as initials


def category(labels) -> str:
    """the kind of company; a word must start a word of the labels: "bus" is not "business" """
    text = " " + re.sub(r"[^a-z]+", " ", (labels or "").lower()) + " "
    for name, words in table("brands")["categories"]:
        if any(f" {w[:-1]} " in text if w.endswith("=") else f" {w}" in text for w in words.split()):
            return name
    return "other"


def big(c: dict) -> bool:
    return (c.get("links") or 0) >= 15 or (c.get("emp") or 0) >= 5000


def clean_name(n: str) -> str:
    """without the company's legal form"""
    n = re.sub(r"\s*\(.*?\)|\s+(GmbH|SE|AG)\s*&\s*Co\.?\s*KG(aA)?$", "", n or "")
    n = re.split(r",| - |\s(?:d\.?o\.?o\.?|a\.d\.|Ltd\.?|DOO)(?=\s|$)", n)[0].strip() or n
    legal = (
        r"\b(d\.?o\.?o\.?|a\.?d\.?|s\.?a\.?|s\.?a\.?r\.?l\.?|ltd\.?|limited|plc|inc\.?|llc|gmbh|ag|s\.?p\.?a\.?|"
        r"sal|kft|zrt|nyrt|sp\.? z o\.?o\.?|"
        r"se|company|corporation|corp\.?|group|holding|holdings|j\.?s\.?c\.?|s\.?a\.?s\.?)$"
    )
    for _ in range(2):  # "Lapp Holding SE"
        n = re.sub(legal, "", n.strip(), flags=re.I).strip(" ,.-") or n
    return n


def shirt_text(web: Web, name: str) -> str:
    """the name as it fits on a shirt: "Orange Burkina" -> "Orange"; a long official name by its first words, when they
    say something by themselves ("Empresa de Energia" does not), else by its initials"""
    n = re.sub(r"(,?\s*(&\s*Co|\bCo)\.?)$", "", clean_name(name)).strip()
    m = re.match(r"([A-Z0-9]{2,6})\s*[-–:]\s*\w", n)  # "AWI-Ability With Innovation"
    n = m.group(1) if m else n
    places = {norm(c["name"]) for c in web.countries().values()} | {"srbija", "burkina", "faso", "cote d ivoire"}
    words = n.split()
    for k in (3, 2, 1):
        if len(words) > k and norm(" ".join(words[-k:])) in places:
            n = re.sub(r"(\s(du|de|des|of|del|da|do|la|the|in))+$", "", " ".join(words[:-k]), flags=re.I)
            break
    if len(n) <= LONG:
        return n
    words = [w for w in re.split(r"[\s'’-]+", n) if w and w.lower() not in SMALL_WORDS]
    generic = table("brands")["generic_words"].split()
    if words and norm(words[0]) not in generic:
        for k in (3, 2, 1):
            short = " ".join(words[:k])
            whole = norm(words[min(k, len(words)) - 1]) not in generic  # "Hungarian State" of the railways says nothing
            if len(words) > k and len(short) <= 18 and whole and (k > 1 or len(short) >= 5):
                return short
    initials = "".join(w[0].upper() for w in words)[:6]
    return initials if len(words) != 2 else n  # two letters say nothing


def level(country: str, league: str) -> int:
    """0 first division, 1 second, 2 third, 3 fourth and lower: from the corrections, else from the league's name"""
    known = table("corrections")["levels"].get(country, {})
    if league in known:
        return min(known[league], 3)
    n = norm(league)
    low = (
        r"\b(3|4|5|iii|iv|third|tercera|treca|zone|zona|regional|amateur|istok|zapad|sjever|jug|vojvodina|beograd|"
        r"group|pool|north|south|east|west|nord|sud|est|ouest)\b"
    )
    if re.search(low, n):
        return 2
    return int(bool(re.search(r"\b(2|ii|second|segunda|druga|b|prva|first|championship)\b", n)))


class Chooser:
    """gives every team of a list its maker and sponsors, remembering what the others got"""

    def __init__(self, web: Web, logos: Path, say=print, banks=False, folder=None, only=False):
        """folder: the user's own sponsors (sponsorfolder.SponsorFolder), before the companies of the web; only: and no
        other, where they are not enough the place stays empty"""
        self.folder, self.only = folder, only and folder is not None
        self.unusable: dict[Path, str] = {}  # the user's logos that cannot be read, and why
        self.web, self.logos, self.say, self.banks = web, Path(logos), say, banks
        self.doing = lambda what: None  # hears what is being done, for the user
        self.by_league: dict = {}
        self.by_country: dict = {}
        self.refused: set[str] = set()
        self.gathered: dict = {}  # Q number of the companies whose logos were gathered for a level
        self.marks: dict = {}  # company's name -> its brand
        self.wide: dict = {}  # league -> how many regions round the country its companies come from

    def seen(self, team: dict) -> None:
        """a team that has its maker and sponsors already: they count as given"""
        used = self.by_league.setdefault((team["country"], team["league"]), {})
        every = self.by_country.setdefault(team["country"], {})
        makers = {("NIKE" if n == "Nike" else n): n for n in table("brands")["makers"]}
        if name := makers.get(team.get("maker", {}).get("text")):
            used[name] = used.get(name, 0) + 1
        for slot in SLOTS:
            c = team["brand_info"].get(slot, {})
            if name := c.get("q") or c.get("name"):
                every[name] = every.get(name, 0) + 1
                for key in [name, *self._family(c.get("name") or name, c.get("from"))[0]] + (
                    ["kind:" + c["kind"]] if c.get("kind") and c.get("from") != FOLDER else []
                ):
                    used[key] = used.get(key, 0) + 1

    # ---------------------------------------------------------------- logos

    def logo(self, company: dict) -> str | None:
        """the company's logo from Commons, prepared; None without one that can be used"""
        return self._prepared(_logo_name(company), company["logo"]) if self._has_logo(company) else None

    def _has_logo(self, company: dict) -> bool:
        """is a logo known for it, and none that was refused?"""
        name = _logo_name(company)
        return bool(company.get("logo")) and name not in self.refused and name not in table("corrections")["no_logo"]

    def _mark(self, name: str, where: str | None) -> str:
        """the brand people read: "Orange Madagascar" and "Orange S.A." are one; a shop's town is part of its name"""
        if where in ("shop", FOLDER):
            return norm(name) or name.casefold()
        if name not in self.marks:
            try:
                self.marks[name] = norm(shirt_text(self.web, name))
            except WebError:  # without the countries' names
                self.marks[name] = norm(clean_name(name))
        return self.marks[name]

    def _family(self, name: str, where: str | None) -> tuple[list[str], list[str]]:
        """(what a company given to a team leaves among the used, what tells that another cannot have it): one brand,
        or a name that begins with the whole of the other's ("Coca-Cola" and "Coca-Cola FEMSA")"""
        mark = self._mark(name, where)
        whole = norm(clean_name(name))
        # a long name cut for the shirt may be a country's: "Cameroon" for its radio, and all of Cameroon's would be one
        words = [w for w in (mark if len(whole) <= LONG else whole).split() if w not in PLAIN]
        starts = [] if where == "shop" else [" ".join(words[: k + 1]) for k in range(len(words))]
        starts = [s for s in starts if len(s) > 3 and s not in table("brands")["generic_words"].split()]
        if not starts or starts[-1] != " ".join(words):
            return ["brand:" + mark], ["brand:" + mark]
        if where == FOLDER:  # the user's: another only when it has the same name, but the web's follow the rule
            return ["brand:" + mark, "whole:" + starts[-1], *("start:" + s for s in starts)], ["brand:" + mark]
        leaves = ["brand:" + mark, "whole:" + starts[-1], *("start:" + s for s in starts)]
        return leaves, ["brand:" + mark, "start:" + starts[-1], *("whole:" + s for s in starts)]

    def _given(self, used: dict, company: dict, where: str) -> bool:
        """has a team of the league that company, or another of its brand?"""
        name = company["q"] or company["name"]
        return bool(used.get(name) or any(map(used.get, self._family(company["name"], where)[1])))

    def _parents(self, name: str) -> str | None:
        """for a branch without a logo of its own, the one of the multinational of the same brand"""
        mark = self._mark(name, None)
        for parent in dict.fromkeys(n for some in table("brands")["multinationals"].values() for n in some):
            if parent != name and self._mark(parent, None) == mark:
                try:
                    return self.logo(self.web.by_name(parent))
                except WebError:
                    return None
        return None

    def _mark_of(self, name: str, where: str, kind: str, logo: str | None) -> dict:
        """how a sponsor is drawn: its logo; one invented with it for a shop of the town; its name in letters"""
        if where == "shop":
            return {"logo": shops.add(self.logos, name), "mode": "mono"}
        if logo:
            return {"logo": logo, "mode": logofiles.mode(self.logos, logo)}
        return self._letters(name, kind)

    def _letters(self, name: str, kind: str) -> dict:
        text = shirt_text(self.web, name)
        return {"text": text, "font": table("brands")["category_font"].get(kind, "bahnschrift.ttf")}

    def again(self, teams: list[dict]) -> list[int]:
        """in place: the logos of teams already made, asked for again. One the site refused, busy, takes the place of
        the letters; one refused by eye since then gives way to them, one that needs its colours
        has them, a shop in letters gets its own. The companies stay. The changed teams' ids"""
        slots = SLOTS
        before = {t["id"]: [t.get(k) for k in slots] for t in teams}
        known, no = self.web.company_logos(), table("corrections")["no_logo"]
        for t in teams:
            for slot in slots:
                info = t["brand_info"].get(slot)
                if slot not in t or not info:
                    continue
                if t[slot].get("logo") in no:
                    t[slot] = self._letters(info["name"], info["kind"])
                if t[slot].get("logo") in table("corrections")["in_colour"]:
                    t[slot] = t[slot] | {"mode": "color"}
                if "text" in t[slot] and info.get("from") == "shop":
                    t[slot] = self._mark_of(info["name"], "shop", info["kind"], None)
                if "text" in t[slot] and (logo := self.logo(info | {"logo": known.get(info["q"])})):
                    t[slot] = {"logo": logo, "mode": logofiles.mode(self.logos, logo)}
        self._look_for_logos({t["id"]: t for t in teams})
        return [t["id"] for t in teams if [t.get(k) for k in slots] != before[t["id"]]]

    def _looked_up(self, name: str, found: dict) -> str | None:
        """a logo that web.find_logos found, prepared"""
        logo = "wp_" + slug(name)
        if not found.get(name) or logo in self.refused or logo in table("corrections")["no_logo"]:
            return None
        return self._prepared(logo, found[name])

    def _look_for_logos(self, made: dict[int, dict]) -> None:
        """in place: the logos Wikidata does not have, for the sponsors still in letters (web.find_logos)"""
        slots = [(t, k, t["brand_info"][k]) for t in made.values() for k in SLOTS if k in t]
        bare = [
            (t, k, i["name"])
            for t, k, i in slots
            if "text" in t[k] and i["from"] != "shop" and re.fullmatch(r"Q\d+", i["q"] or "Q0")
        ]
        found = self.web.find_logos({n: t["brand_info"][k]["q"] for t, k, n in bare})
        for t, k, n in bare:
            if logo := self._looked_up(n, found):
                t[k] = {"logo": logo, "mode": logofiles.mode(self.logos, logo)}

    def _prepared(self, name: str, title: str) -> str | None:
        try:
            if not (self.logos / "mono" / f"{name}.png").is_file():
                logofiles.prepare(self.web.picture(title), self.logos, name)
            if logofiles.usable(self.logos, name):
                return name
        except (WebError, OSError, ValueError) as e:  # no picture, or not one that can be read
            self.say(f"  no logo {name}: {str(e)[-80:]}")
        self.refused.add(name)
        return None

    # ---------------------------------------------------------------- which companies a team may get

    def _market(self, iso) -> int:
        """how big a country's economy looks: its well known companies"""
        return sum(map(big, self.web.optional(self.web.companies, iso)))

    def _rings(self, iso) -> list[str]:
        """the regions to take companies from when the country's are not enough: its own, the next ones, then the others
        of the continent; none for a country without foreign companies"""
        tables, region = table("brands"), region_of().get(iso)
        if not region or iso == "KP":
            return []
        lands = tables["continents"]
        near = [k for k in tables["next_regions"].get(region, []) if k in tables["regions"]]
        return list(dict.fromkeys([region, *near, *(k for k in lands if lands[k] == lands.get(region))]))

    def pool(self, iso, town, tier: int, wide: int = 0) -> list[tuple]:
        """[(company, weight, from where, kind)], nearest first; wide: from so many regions round it as well (_rings)"""
        web, region, tables = self.web, region_of().get(iso), table("brands")
        mine = web.optional(web.companies, iso)
        out, seen = [], set()
        fit = [
            c
            for c in mine
            if _brand(c) and (self.banks and _bank(c) or category(c["labels"]) not in ("excluded", "sportswear"))
        ]
        fit.sort(key=lambda c: -((c["links"] or 0) + min((c["emp"] or 0) / 1000, 15) + (3 if c["logo"] else 0)))
        rank = {c["q"]: i / max(len(fit) - 1, 1) for i, c in enumerate(fit)}

        barred = set(table("corrections")["no_sponsor"].get(iso, []))

        def add(c, weight, where):
            if not c["logo"] and c["q"] in web.found:
                c = c | {"logo": web.found[c["q"]], "looked_up": True}
            kind = "bank" if self.banks and _bank(c) else _kind(c)
            if c["q"] in seen or c["name"] in barred or not _suits(c, kind, where, iso):
                return
            seen.add(c["q"] or c["name"])
            size = _size(rank.get(c["q"], 1.0), where, tier)
            known = 1.0 if (c["links"] or 0) >= 2 else 0.5 if c["links"] == 1 else 0.2
            if where in ("town", "country"):
                known = max(known, (0.2, 0.4, 0.7, 0.9)[tier])
            known *= 0.25 if len(clean_name(c["name"])) > LONG else 1
            weight *= known * tables["category_weight"].get(kind, 0.35) * size * (1.4 if c["logo"] else 0.8)
            out.append((c, weight, where, kind))

        for c in mine if town else []:
            if c["coord"] and km(c["coord"], town["coord"]) < 40:
                add(c, 6, "town")
        for c in mine:
            add(c, 3, "country")
        if iso == "KP":  # no foreign company there
            return out
        rings = self._rings(iso)[: max(wide, int(len(out) < 20))]
        web.together(*(("companies", o) for k in rings for o in tables["regions"][k].split() if "IL" not in (iso, o)))
        for i, ring in enumerate(rings):
            for other in tables["regions"][ring].split():
                if other != iso and "IL" not in (iso, other):  # they do no business with each other
                    where = "continent" if i else "region"
                    for c in web.optional(web.companies, other):
                        if big(c):
                            add(c, 0.5 if i else 1, where)
                        elif wide and c["logo"] and (c["links"] or 0) >= KNOWN:  # rather than a name in letters
                            add(c, 0.1 if i else 0.2, where)
        if wide or len(out) < 20 or sum(1 for o in out if o[0]["logo"]) < 8:
            near = tables["next_regions"].get(region, [tables["continents"].get(region, "")])
            for name in [n for k in [region, *near] for n in tables["multinationals"].get(k, [])]:
                try:
                    add(web.by_name(name), 1.2, "multinational")
                except WebError:
                    continue
        return out

    def _shops(self, pool, iso, town, country, tier, teams) -> list[tuple]:
        """small businesses of the town, where a country has few companies for its teams"""
        own = sum(1 for x in pool if x[2] in ("town", "country"))
        few = own < 12  # a small country: also in its top league
        if not few and not (tier == 3 or tier >= 1 and own < 3 * teams):
            return []
        name = " ".join(w[:1].upper() + w[1:] for w in town["label"].split()) if town else country if few else ""
        if not 3 <= len(name) <= 14:
            return []
        weight = (sum(x[1] for x in pool) or 1) * (0.08 if own >= 3 * teams else 0.25) / 10  # they are invented
        out = []
        for form in table("brands")["town_shops"][_language(iso)]:
            shop = form.format(name)
            out.append(({"q": shop, "name": shop, "logo": None}, weight, "shop", "shop " + form))
        return out

    # ---------------------------------------------------------------- the choice

    def maker(self, r, iso, tier: int, used: dict) -> dict:
        """in a small football market even the top league is dressed like a lower one elsewhere"""
        makers = table("brands")["makers"]
        tier = min(tier + (0 if self._market(iso) >= 12 else 1), 2)
        region = region_of().get(iso)
        name = pick(
            r,
            {n: m["weight"][tier] * m["more_in"].get(region, 1) / (1 + 3 * used.get(n, 0)) for n, m in makers.items()},
        )
        used[name] = used.get(name, 0) + 1
        out = {"text": "NIKE" if name == "Nike" else name, "font": "arialbd.ttf", "brand": name}
        self._own_files(makers[name].get("files", {}))
        logo = makers[name].get("logo")
        if logo and not (self.logos / "mono" / f"{logo}.png").is_file():
            logo = None
        if not logo:
            try:
                sportswear = name + " sportswear" if name in ("Select Sport", "Airness") else name
                logo = self.logo(self.web.by_name(sportswear))
            except WebError:
                logo = None
        return out | ({"logo": logo} if logo else {})

    def _own_files(self, files: dict) -> None:
        """a maker's marks, from the pictures the table names; one that does not come now is asked for the next time"""
        for name, says in files.items():
            says = says if isinstance(says, dict) else {"file": says}
            if (self.logos / "mono" / f"{name}.png").is_file():
                continue
            try:
                picture = self.web.picture(says["file"])
                more = {k: v for k, v in says.items() if k != "file"}
                logofiles.prepare(picture, self.logos, name, **more)
            except (WebError, OSError) as e:
                self.say(f"  no {name}: {e}")

    def _sponsor(self, r, pool, used, all_used, mine: list, sign=False) -> tuple | None:
        """(company, from where, kind, logo) for one more place of a shirt, of another kind than the chest's when there
        is. mine: the ones of that shirt, not to be given again under another name. Never one that another team of the
        league has: rather none. sign: only one whose logo is known and no long wordmark"""
        weights, worn = {}, {k: 1 for c, where, _ in mine for k in self._family(c["name"], where)[0]}
        for i, (c, weight, where, kind) in enumerate(pool):
            name = c["q"] or c["name"]
            if self._given(used, c, where) or self._given(worn, c, where) or sign and not c["logo"]:
                continue
            weight *= 0.3 if mine and kind == mine[0][2] else 1
            weight /= 1 + 2 * used.get("kind:" + kind, 0)
            weights[i] = weight * 0.12 ** all_used.get(name, 0)
        fresh = {i: w for i, w in weights.items() if not all_used.get(pool[i][0]["q"] or pool[i][0]["name"])}
        if any(
            w > 0 and self._has_logo(pool[i][0]) for i, w in fresh.items()
        ):  # not one of another league of the country
            weights = fresh
        if sum(weights.values()) <= 0:
            return None
        i, logo = self._with_logo(r, pool, weights, sign)
        if sign and not logo:
            return None
        c, _, where, kind = pool[i]
        name = c["q"] or c["name"]
        for key in (name, *self._family(c["name"], where)[0], "kind:" + kind):
            used[key] = used.get(key, 0) + 1
        all_used[name] = all_used.get(name, 0) + 1
        return c, where, kind, logo

    def _with_logo(self, r, pool, weights: dict, sign=False) -> tuple[int, str | None]:
        """one of the pool and its logo. A company without one gives way to those whose logo is known already (_gather),
        then it is looked for, and others, up to TRIES of each; when none of them has a logo, the first one, in
        letters. A shop of the town, invented with its logo, stays one time in three"""

        def fits(logo):
            return logo if logo and not (sign and self._long(logo)) else None

        first = pick(r, weights)
        shop = pool[first][2] == "shop"
        if shop and r.random() < 1 / 3:
            return first, None
        if logo := fits(self.logo(pool[first][0])):
            return first, logo
        left = {i: w for i, w in weights.items() if i != first and pool[i][2] != "shop" and w > 0}

        def some(known):
            """the next ones drawn, of those with a logo on Wikidata or of the others"""
            these = {i: w for i, w in left.items() if self._has_logo(pool[i][0]) == known}
            for _ in range(min(len(these), SIGN_TRIES if sign else TRIES)):
                yield (i := pick(r, these))
                del these[i]

        def searched(line):
            """the first of them with a logo; those after it are not asked for"""
            line = [(i, pool[i][0]["name"], pool[i][0]["q"]) for i in line]
            self.web.look_ahead({name: q for _, name, q in line})
            for i, name, q in line:
                if logo := fits(self._looked_up(name, self.web.find_logos({name: q}))):
                    return i, logo
            return None

        if not shop and (logo := fits(self._parents(pool[first][0]["name"]))):
            return first, logo
        for i in some(True):
            if logo := fits(self.logo(pool[i][0])):
                return i, logo
        line = [] if sign else ([] if shop else [first]) + list(some(False))
        return line and searched(line) or (first, None)

    def _long(self, logo: str) -> bool:
        """a wordmark rather than a sign, by its shape"""
        with Image.open(self.logos / "mono" / f"{logo}.png") as im:
            x0, y0, x1, y1 = im.convert("RGBA").getchannel("A").getbbox()
        return x1 - x0 > SIGN * (y1 - y0)

    def _gather(self, iso, tier: int, need: int) -> None:
        """before a country's teams of a level get their sponsors, the logos of enough companies for all of them (need),
        among the likeliest of that level: the little known ones for a minor league. What Wikidata has, then Wikipedia,
        asked for many together, then Commons, one by one until they are enough; then the same, without Commons, for
        the companies of the next countries"""

        def likely(n):
            ranked = sorted(self.pool(iso, None, tier, n), key=lambda x: -x[1])
            free = [c for c, *_ in ranked if not self.gathered.get(c["q"])]  # not those of the levels above
            return free[: max(AHEAD, 2 * need)]

        for n in range(len(self._rings(iso)) + 1):
            bare = [c for c in likely(n) if not c["logo"] and Q.fullmatch(c["q"] or "")]
            self.web.look_ahead({c["name"]: c["q"] for c in bare})
            have = sum(1 for c in likely(n) if self._has_logo(c))
            for c in [] if n else [c for c in bare if c["q"] not in self.web.found][:SEARCHES]:
                if have >= need or self.web.missed:  # without an answer now, all is asked again another time
                    break
                have += bool(self._looked_up(c["name"], self.web.find_logos({c["name"]: c["q"]})))
            if have >= need:
                break
        self.gathered |= dict.fromkeys([c["q"] for c in likely(n) if c["logo"]][:need], True)

    def _own_mark(self, logo) -> dict | None:
        """a logo of the user's, prepared; None when it cannot be read"""
        if logo.file in self.unusable:
            return None
        try:
            return sponsorfolder.mark(self.logos, logo)
        except FantasyError as e:
            self.unusable[logo.file] = str(e)
            self.say(f"  {e}")
            return None

    def _from_folder(self, teams: list[dict], others: dict) -> dict[tuple[int, str], tuple[dict, dict]]:
        """(team, place) -> (mark, brand_info), from the user's folder: all the chests first, from the top league down,
        as with the web's. A team's own logos go where the user says; of the others a league never has one twice"""
        out: dict = {}
        if self.folder is None:
            return out
        teams = sorted(teams, key=lambda t: level(t["country"], t["league"]))
        own = {t["id"]: self.folder.of_team(t["id"], others[t["id"]]) for t in teams}
        for t in teams:
            others[t["id"]] += [s for s in own[t["id"]] if s != "sponsor" and s not in others[t["id"]]]
        # the teams' own before all: no other team of the league has the same
        turns = [(t, s, [own[t["id"]][s]]) for t in teams for s in SLOTS if s in own[t["id"]]]
        for slots in (("sponsor",), ("sleeve_sponsor",), [s for s in SLOTS[1:] if s != "sleeve_sponsor"]):
            turns += [(t, s, None) for t in teams for s in slots if s == "sponsor" or s in others[t["id"]]]
        for t, slot, mine in turns:
            if (t["id"], slot) not in out and (got := self._own_for(t, slot, mine)):
                name, mark = got
                out[t["id"], slot] = mark, {"name": name, "q": None, "from": FOLDER, "kind": FOLDER}
        return out

    def _own_for(self, t, slot: str, mine) -> tuple[str, dict] | None:
        """(name, mark) of the user's logo for a place: one of mine, else one of the nearest folder that has some left,
        rather one that no team of the country has. A long wordmark goes on a sleeve only when there is no choice"""
        used = self.by_league.setdefault((t["country"], t["league"]), {})
        every = self.by_country.setdefault(t["country"], {})
        r = np.random.default_rng([t["id"], 80, SLOTS.index(slot)])
        near = [mine] if mine else self.folder.for_league(t["country"], t["league"])
        signs = slot == "sleeve_sponsor" and not mine
        for some, sign in [(x, signs) for x in near] + [(x, False) for x in near if signs and self.only]:
            free = [x for x in some if mine or not self._given(used, {"q": None, "name": x.name}, FOLDER)]
            ready = [(x, m) for x in free if (m := self._own_mark(x))]
            ready = [(x, m) for x, m in ready if not (sign and self._long(m["logo"]))]
            if ready:
                least = min(every.get(x.name, 0) for x, _ in ready)
                ready = [(x, m) for x, m in ready if every.get(x.name, 0) == least]
                logo, mark = ready[int(r.integers(len(ready)))]
                for key in (logo.name, *self._family(logo.name, FOLDER)[0]):
                    used[key] = used.get(key, 0) + 1
                every[logo.name] = every.get(logo.name, 0) + 1
                return logo.name, mark
        return None

    def _pool_for(self, team, iso, town, tier: int, used, teams: int) -> list[tuple]:
        """the companies for one more place of a shirt: from farther away when none with a logo is left"""
        key, near = (team["country"], team["league"]), None
        for n in range(self.wide.get(key, 0), len(self._rings(iso)) + 1):  # the neighbours', then the continent's
            pool = self.pool(iso, town, tier, n)
            left = [c for c, _, where, _ in pool if not self._given(used, c, where)]
            near = near or left and (n, pool)
            if any(map(self._has_logo, left)):
                near = n, pool
                break
        self.wide[key], pool = near or (n, pool)
        return pool + self._shops(pool, iso, town, team["country"], tier, teams)

    def choose(self, teams: list[dict]) -> dict[int, dict]:
        """team id -> {"maker", "sponsor" (on the chest), "back_sponsor" (under the number), "top_sponsor" (over it),
        "sleeve_sponsor", "second_sponsor" and "third_sponsor" (below the chest's), "shoulder_sponsor" (on both sides
        of the neck), "shorts_sponsor" (by the crest), "shorts_back_sponsor" (behind, on both legs),
        "brand_info"}; from the top league down: the famous sponsors go where they belong. How many teams have the
        others depends on the country (_other_places); every chest is served before them. The user's own sponsors
        (_from_folder) take their places first"""
        size: dict = {}
        for t in teams:
            size[t["country"]] = size.get(t["country"], 0) + 1
        out, line = {}, []

        def give(t, r, town, iso, tier, slot):
            used = self.by_league[t["country"], t["league"]]
            made, info = out[t["id"]], out[t["id"]]["brand_info"]
            if (t["id"], slot) in own:
                made[slot], info[slot] = own[t["id"], slot]
            if (t["id"], slot) in own or self.only:
                return
            mine = [(info[s], info[s]["from"], info[s]["kind"]) for s in SLOTS if s in info]
            every = self.by_country[t["country"]]
            if slot == "sleeve_sponsor":  # a sign from farther away rather than none
                pools = (self.pool(iso, town, tier, n) for n in range(len(self._rings(iso)) + 1))
                got = next(filter(None, (self._sponsor(r, p, used, every, mine, sign=True) for p in pools)), None)
            else:
                pool = self._pool_for(t, iso, town, tier, used, size[t["country"]])
                got = self._sponsor(r, pool, used, every, mine)
            if got:
                c, where, kind, logo = got
                made[slot] = self._mark_of(c["name"], where, kind, logo)
                info[slot] = {"name": c["name"], "q": c["q"], "from": where, "kind": kind}

        others, need = {}, {}  # which places each team fills: known before any company is looked for
        for t in teams:
            r = np.random.default_rng([t["id"], 79])
            others[t["id"]] = _other_places(r, self.web.iso_of(t["country"]))
        own = self._from_folder(teams, others)
        for t in [] if self.only else teams:
            key = t["country"], level(t["country"], t["league"])
            need[key] = need.get(key, 0) + sum((t["id"], s) not in own for s in ("sponsor", *others[t["id"]]))
        for t in sorted(teams, key=lambda t: level(t["country"], t["league"])):
            tier, iso = level(t["country"], t["league"]), self.web.iso_of(t["country"])
            if places := need.pop((t["country"], tier), 0):  # once, for all its leagues of that level
                self.doing("looking online for companies and their logos")
                self._gather(iso, tier, math.ceil(SPARE * places))
            self.doing(f"{t['name']}: its maker and its main sponsor")
            r = np.random.default_rng([t["id"], 77])
            used = self.by_league.setdefault((t["country"], t["league"]), {})
            self.by_country.setdefault(t["country"], {})
            town = town_of(self.web, t["name"], iso) if iso else None
            info = {"town": town and town["name"], "tier": tier, "region": region_of().get(iso), "iso": iso}
            out[t["id"]] = {"maker": self.maker(r, iso, tier, used), "brand_info": info}
            line.append((t, r, town, iso, tier))
            give(*line[-1], "sponsor")
        self.doing("the other sponsors")
        for sleeves in (True, False):  # few logos suit a sleeve: before the other places take them
            for where in line:
                for slot in others[where[0]["id"]]:
                    if (slot == "sleeve_sponsor") == sleeves:
                        give(*where, slot)
        return out


def _logo_name(company: dict) -> str:
    return ("wp_" if company.get("looked_up") else "wd_") + slug(company["name"])


def _other_places(r, iso) -> list[str]:
    """where a team of that country has sponsors besides the chest, as often as real ones there: by the country, else
    by its region, else as on all the real teams looked at ("places" in brands.json)"""
    known = table("brands")["places"]
    says = known.get(iso) or known.get(region_of().get(iso)) or known["else"]
    out = [s for k in ("back", "shorts") for s in pick(r, says[k]).split("+") if s]
    out += [f"{s}_sponsor" for s in ("sleeve", "shoulder") if r.random() < says[s]]
    return out + ["second_sponsor", "third_sponsor"][: int(pick(r, says["front"])) - 1]


@functools.cache
def _languages() -> dict[str, str]:
    return {iso: lang for lang, isos in table("brands")["languages"].items() for iso in isos.split()}


def _language(iso) -> str:
    return _languages().get(iso, "en")


def _brand(c) -> bool:
    return not NOT_A_KIND.search(c["labels"] or "") and not NOT_A_BRAND.search(c["name"] or "")


def _kind(c) -> str:
    """from the labels, else from the company's own name (Vista Bank, Brasserie..., Air...)"""
    kind = category(c["labels"])
    if kind != "other":
        return kind
    name = re.sub(r"(?i)brasserie|cervecer\w*|pivovar", "brewery", c["name"] or "")
    return category(re.sub(r"(?i)banque|banca|banco|banka", "bank", name))


def _bank(c) -> bool:
    """a bank with customers: by its labels, or a company with a bank's name"""
    name, labels = c["name"] or "", c["labels"] or ""
    if NOT_A_BANK.search(name) or NOT_A_BANK.search(labels):
        return False
    return bool(
        BANK.search(labels) or BANK.search(name) and re.search(r"business|compan|enterprise|financ|credit", labels)
    )


def _suits(c, kind, where, iso) -> bool:
    """may this company be on a shirt of that country"""
    name, labels = c["name"] or "", c["labels"] or ""
    if not name or re.match(r"Q\d+$", name) or kind in ("excluded", "sportswear") or not _brand(c):
        return False
    if name[0].islower() and " " in name:  # a thing, not a name
        return False
    if iso in table("brands")["dry"].split() and (kind in ("beer", "betting") or ALCOHOL.search(f"{name} {labels}")):
        return False
    if where == "region" and (kind in ABROAD or len(clean_name(name)) > LONG):
        return False
    return kind != "other" or bool(BUSINESS.search(labels))


def _size(rank: float, where: str, tier: int) -> float:
    """famous companies for the top league, less known and local ones going down; those of other countries, all well
    known, are hardly on a minor league's shirt"""
    if where not in ("town", "country"):
        return (1.6, 1.0, 0.35, 0.15)[tier]
    middle, wide = FAME[tier]
    size = 0.03 + math.exp(-(((rank - middle) / wide) ** 2) / 2)
    return size * ((1, 1.5, 3, 4)[tier] if where == "town" else 1)
