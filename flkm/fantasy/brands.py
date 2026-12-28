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

from flkm.fantasy import logofiles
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
    r"sociedad de|theat|\bopera\b|police|army|prison|cemetery|war crime|massacre",
    re.I,
)
NOT_A_KIND = re.compile(
    r"football (team|club)|soccer|sports? (club|team)|basketball|political party|trade union|central bank|"
    r"fictional|universe\b|(car|automobile) model|intergovernmental|non-?profit|consumer organi|charit|\bmine\b",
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
ABROAD = ("other", "media", "tech", "build", "transport")  # kinds that no one sponsors in the next country
TRIES = 5  # companies looked at for one with a logo, before a name in letters
SIGN_TRIES = 12  # and for one with a sign, for the sleeve, before none
SIGN = 2.2  # a logo wider than this, in heights, is a name written out: not for the sleeve
SLOTS = MARKS  # chest, under the number, over it, sleeve
SMALL_WORDS = "de du des with for & la le les et of the and d l y del da do i a".split()
# how famous the sponsors of each level are: the place in the country's own ranking (0 the best known), how strictly
FAME = ((0.0, 0.25), (0.30, 0.22), (0.60, 0.25), (0.85, 0.30))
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
    if words and norm(words[0]) not in table("brands")["generic_words"].split():
        for k in (3, 2, 1):
            short = " ".join(words[:k])
            if len(words) > k and len(short) <= 18 and (k > 1 or len(short) >= 5):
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

    def __init__(self, web: Web, logos: Path, say=print, banks=False):
        self.web, self.logos, self.say, self.banks = web, Path(logos), say, banks
        self.by_league: dict = {}
        self.by_country: dict = {}
        self.refused: set[str] = set()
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
                for key in [name] + (["kind:" + c["kind"]] if c.get("kind") else []):
                    used[key] = used.get(key, 0) + 1

    # ---------------------------------------------------------------- logos

    def logo(self, company: dict) -> str | None:
        """the company's logo from Commons, prepared; None without one that can be used"""
        name = "wd_" + slug(company["name"])
        if not company.get("logo") or name in self.refused or name in table("corrections")["no_logo"]:
            return None
        return self._prepared(name, company["logo"])

    def _letters(self, name: str, where: str, kind: str) -> dict:
        text = name if where == "shop" else shirt_text(self.web, name)
        return {"text": text, "font": table("brands")["category_font"].get(kind, "bahnschrift.ttf")}

    def again(self, teams: list[dict]) -> list[int]:
        """in place: the logos of teams already made, asked for again. One the site refused, busy, takes the place of
        the letters; one refused by eye since then gives way to them, one that needs its colours
        has them. The companies stay. The changed teams' ids"""
        slots = SLOTS
        before = {t["id"]: [t.get(k) for k in slots] for t in teams}
        known, no = self.web.company_logos(), table("corrections")["no_logo"]
        for t in teams:
            for slot in slots:
                info = t["brand_info"].get(slot)
                if slot not in t or not info:
                    continue
                if t[slot].get("logo") in no:
                    t[slot] = self._letters(info["name"], info["from"], info["kind"])
                if t[slot].get("logo") in table("corrections")["in_colour"]:
                    t[slot] = t[slot] | {"mode": "color"}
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

        def add(c, weight, where):
            kind = "bank" if self.banks and _bank(c) else _kind(c)
            if c["q"] in seen or not _suits(c, kind, where, iso):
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
        for i, ring in enumerate(self._rings(iso)[: max(wide, int(len(out) < 20))]):
            for other in tables["regions"][ring].split():
                if other != iso and "IL" not in (iso, other):  # they do no business with each other
                    for c in filter(big, web.optional(web.companies, other)[:60]):
                        add(c, 0.5 if i else 1, "continent" if i else "region")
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
        weight = (sum(x[1] for x in pool) or 1) * (0.15 if own >= 3 * teams else 0.5) / 10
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
        weights = {}
        for i, (c, weight, where, kind) in enumerate(pool):
            name = c["q"] or c["name"]
            if used.get(name) or sign and not c["logo"]:
                continue
            weight *= 0.3 if mine and kind == mine[0][2] else 1
            weight /= 1 + 2 * used.get("kind:" + kind, 0)
            weights[i] = weight * 0.12 ** all_used.get(name, 0)

        def text(c, where):  # a shop's town is part of its name
            return norm(c["name"] if where == "shop" else shirt_text(self.web, c["name"]))

        texts = {text(c, where) for c, where, _ in mine}
        while sum(weights.values()) > 0:
            i, logo = self._with_logo(r, pool, weights, sign)
            if sign and not logo:
                return None
            c, _, where, kind = pool[i]
            if text(c, where) in texts:
                del weights[i]
                continue
            name = c["q"] or c["name"]
            for counts, key in ((used, name), (all_used, name), (used, "kind:" + kind)):
                counts[key] = counts.get(key, 0) + 1
            return c, where, kind, logo
        return None

    def _with_logo(self, r, pool, weights: dict, sign=False) -> tuple[int, str | None]:
        """one of the pool and its logo. A company without one gives way to the next drawn, up to TRIES; when none of
        them has a logo, the first one, in letters. A shop of the town has none and stays"""

        def fits(logo):
            return logo if logo and not (sign and self._long(logo)) else None

        first = pick(r, weights)
        if pool[first][2] == "shop":
            return first, None
        if logo := fits(self.logo(pool[first][0])):
            return first, logo
        line, left = [first], {i: w for i, w in weights.items() if i != first and pool[i][2] != "shop" and w > 0}
        while left and len(line) < (SIGN_TRIES if sign else TRIES):
            line.append(pick(r, left))
            del left[line[-1]]
        some = [pool[i][0] for i in line]
        bare = {} if sign else {c["name"]: c["q"] for c in some if c is some[0] or not c["logo"]}
        found = self.web.find_logos(bare) if bare else {}
        for i, c in zip(line, some):
            if logo := fits(self.logo(c)) or fits(self._looked_up(c["name"], found)):
                return i, logo
        return first, None

    def _long(self, logo: str) -> bool:
        """a wordmark rather than a sign, by its shape"""
        with Image.open(self.logos / "mono" / f"{logo}.png") as im:
            x0, y0, x1, y1 = im.convert("RGBA").getchannel("A").getbbox()
        return x1 - x0 > SIGN * (y1 - y0)

    def _pool_for(self, team, iso, town, tier: int, used, teams: int) -> list[tuple]:
        """the companies for one more place of a shirt: from farther away when no others are left"""
        pool, key = self.pool(iso, town, tier), (team["country"], team["league"])
        for n in range(self.wide.get(key, 0), len(self._rings(iso)) + 1):  # the neighbours', then the continent's
            if n:
                pool = self.pool(iso, town, tier, n)
                self.wide[key] = n
            if any(where != "shop" and not used.get(c["q"] or c["name"]) for c, _, where, _ in pool):
                break
        return pool + self._shops(pool, iso, town, team["country"], tier, teams)

    def choose(self, teams: list[dict]) -> dict[int, dict]:
        """team id -> {"maker", "sponsor" (on the chest), "back_sponsor" (under the number), "top_sponsor" (over it),
        "sleeve_sponsor", "brand_info"}; from the top league down: the famous sponsors go where they belong. Not every
        team has the others ("places" in brands.json); every chest is served before them"""
        size: dict = {}
        for t in teams:
            size[t["country"]] = size.get(t["country"], 0) + 1
        out, line = {}, []

        def give(t, r, town, iso, tier, slot):
            used = self.by_league[t["country"], t["league"]]
            made, info = out[t["id"]], out[t["id"]]["brand_info"]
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
                made[slot] = (
                    {"logo": logo, "mode": logofiles.mode(self.logos, logo)}
                    if logo
                    else self._letters(c["name"], where, kind)
                )
                info[slot] = {"name": c["name"], "q": c["q"], "from": where, "kind": kind}

        for t in sorted(teams, key=lambda t: level(t["country"], t["league"])):
            tier, iso = level(t["country"], t["league"]), self.web.iso_of(t["country"])
            r = np.random.default_rng([t["id"], 77])
            used = self.by_league.setdefault((t["country"], t["league"]), {})
            self.by_country.setdefault(t["country"], {})
            town = town_of(self.web, t["name"], iso) if iso else None
            info = {"town": town and town["name"], "tier": tier, "region": region_of().get(iso)}
            out[t["id"]] = {"maker": self.maker(r, iso, tier, used), "brand_info": info}
            line.append((t, r, town, iso, tier))
            give(*line[-1], "sponsor")
        places = table("brands")["places"]
        for t, r, *of in line:
            others = [s for s in pick(r, places["back"]).split("+") if s]
            others += ["sleeve_sponsor"] if r.random() < places["sleeve"] else []
            for slot in others:
                give(t, r, *of, slot)
        return out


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
