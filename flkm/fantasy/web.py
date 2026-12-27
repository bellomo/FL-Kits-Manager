"""What the fantasy kits ask the web: Wikidata's lists of a country (companies, towns, clubs, sights, waters) and logos
from Wikimedia Commons. Few questions, slowly, each answer kept in the data folder (brands_cache) and never asked again;
the questions name only the country or the company, never the user. A list that does not come is left out: the kits are
made all the same."""

import hashlib
import http.client
import json
import math
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from flkm.fantasy import FantasyError
from flkm.fantasy.tables import table

AGENT = {"User-Agent": "fantasy-kits-brands/1.0 (personal, low volume)"}
SPARQL = "https://query.wikidata.org/sparql"
API = "https://www.wikidata.org/w/api.php"
UPLOAD = "https://upload.wikimedia.org/wikipedia/commons/"
WIKIPEDIA = re.compile(r"https://\w+\.wikimedia\.org/wikipedia/")
MAP = re.compile(r"(?<![a-z])(map|maps|mapa|karte|carte)(?![a-z])", re.I)  # of the places a company is in
COMMONS = "https://commons.wikimedia.org/w/api.php"
LEGAL = re.compile(
    r"\s*\(.*?\)|\b(d\.?o\.?o|a\.?d|s\.?a|ltd|limited|plc|inc|llc|gmbh|ag|s\.?p\.?a|corp|co)\b\.?$", re.I
)
LOGO_WORDS = "logo logos logotype logotipo logotip wordmark new company".split()
GLUE = "the of and for".split()  # words a logo's file may leave out of the company's name
A_LOGO = re.compile(r"logo|wordmark|\.svg$", re.I)
A_FIRM = re.compile(
    r"compan|business|enterprise|brand|corporation|manufactur|brewer|\bbank|conglomerate|retail|airline|operator|"
    r"insur|supermarket|\bchain\b",
    re.I,
)
KOSOVO = "Q1246"  # it has no ISO code on Wikidata
COMPANY_KINDS = ("Q4830453", "Q6881511", "Q891723", "Q783794", "Q167037", "Q131524")


class WebError(FantasyError):
    """no answer, or an unusable one"""


def fetch(url: str, params: dict | None = None, tries=6, opener=urllib.request.urlopen, sleep=time.sleep) -> bytes:
    """the answer's bytes; waits when the site asks (429, 403); gives up soon on 400, 404 or a too long query (500)"""
    request = urllib.request.Request(url + ("?" + urllib.parse.urlencode(params) if params else ""), headers=AGENT)
    for i in range(tries):
        try:
            with opener(request, timeout=90) as answer:
                data = answer.read()
            sleep(1.5)
            return data
        except urllib.error.HTTPError as e:
            error, wait = e, e.headers.get("Retry-After") or ""
            if e.code in (400, 404) or (e.code == 500 and i >= 1):
                break
            sleep(int(wait) if wait.isdigit() else (20 if e.code in (403, 429) else 3) * (i + 1))
        except (OSError, http.client.HTTPException) as e:  # also an answer cut halfway
            error = e
            sleep(3 * (i + 1))
    raise WebError(f"{url}: {error}")


# ---------------------------------------------------------------- small helpers


def norm(s) -> str:
    """lower case ASCII words"""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def slug(s) -> str:
    return norm(s).replace(" ", "_")[:40] or "x"


def core(s) -> str:
    """what is left of a name, or of a logo's file name, to tell whose it is, as one word"""
    words = [re.sub(r"^logo(?=.)|(?<=.)logo$", "", w) for w in norm(LEGAL.sub("", s or "")).split()]
    return "".join(w for w in words if w not in LOGO_WORDS and w not in GLUE)


def initials(name) -> list[str]:
    """of a name of three words or more, with and without its small words"""
    words = norm(LEGAL.sub("", name or "")).split()
    return ["".join(w[0] for w in some) for some in ([w for w in words if w not in GLUE], words) if len(some) >= 3]


def says(file: str) -> set[str]:
    """whose logo a file is, by its name: with its numbers but the years, and with none"""
    title = re.sub(r"_", " ", file.split(":", 1)[-1].rsplit(".", 1)[0])
    return {core(re.sub(r"(?<!\d)(19|20)\d\d(?!\d)", " ", title)), core(re.sub(r"\d+", " ", title))} - {""}


def km(a, b) -> float:
    """between two (latitude, longitude)"""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def _v(row, key):
    return row[key]["value"] if key in row else None


def _id(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _newest(file: str) -> tuple:
    """a logo without a year in its name is the one of now; a drawing before a picture"""
    years = re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", file)
    return max(map(int, years), default=9999), file.lower().endswith(".svg")


def _number(s) -> float | None:
    return float(s) if s and re.fullmatch(r"[-+]?[\d.]+(e[-+]?\d+)?", s, re.I) else None


def _coord(s) -> tuple[float, float] | None:
    m = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", s or "")
    return (float(m.group(2)), float(m.group(1))) if m else None


class Web:
    """the questions, with their answers kept in `cache`; `get` fetches a page (fetch; None: only what is kept)"""

    def __init__(self, cache, get=fetch, say=print):
        self.cache, self.get, self.say = Path(cache), get, say
        self.failed: dict[str, str] = {}

    def _get(self, url, params=None, **more) -> bytes:
        if self.get is None:
            raise WebError("the web is not used (--offline)")
        return self.get(url, params, **more)

    def kept(self, name: str, make):
        """the answer kept in that file, else a new one; a question that failed is not asked again in this run"""
        file = self.cache / name
        if file.is_file():
            return json.loads(file.read_text(encoding="utf-8"))
        if name in self.failed:
            raise WebError(self.failed[name])
        if self.get is None:  # said once, and nothing half known is kept
            self.failed[name] = f"{name}: the web is not used (--offline)"
            self.say(f"  without {self.failed[name]}")
            raise WebError(self.failed[name])
        try:
            data = make()
        except WebError as e:
            self.failed[name] = f"{name}: {e}"
            self.say(f"  without {name}: {str(e)[-80:]}")
            raise
        self.cache.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data

    def company_logos(self) -> dict[str, str]:
        """Q number -> its logo, of the companies of every country asked for until now"""
        lists = (json.loads(f.read_text(encoding="utf-8")) for f in sorted(self.cache.glob("companies_*.json")))
        return {c["q"]: c["logo"] for some in lists for c in some if c["logo"]}

    def optional(self, ask, iso) -> list:
        """a list that is nice to have"""
        try:
            return ask(iso)
        except WebError:
            return []

    def sparql(self, question: str) -> list[dict]:
        try:
            return json.loads(self._get(SPARQL, {"query": question, "format": "json"}))["results"]["bindings"]
        except ValueError as e:  # the site ran out of time while answering
            raise WebError(f"answer cut short: {str(e)[:60]}") from e

    # ---------------------------------------------------------------- countries

    def countries(self) -> dict[str, dict]:
        """ISO code -> {"q", "name", "alts"}"""

        def make():
            rows = self.sparql("""SELECT ?c ?iso ?cLabel (GROUP_CONCAT(DISTINCT ?alt; separator="|") AS ?alts) WHERE {
              ?c wdt:P297 ?iso . OPTIONAL { ?c skos:altLabel ?alt FILTER(LANG(?alt) = "en") }
              SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } GROUP BY ?c ?iso ?cLabel""")
            out = {
                _v(b, "iso"): {
                    "q": _id(_v(b, "c")),
                    "name": _v(b, "cLabel"),
                    "alts": [a for a in (_v(b, "alts") or "").split("|") if a],
                }
                for b in rows
            }
            return out | {"XK": {"q": KOSOVO, "name": "Kosovo", "alts": []}}

        return self.kept("countries.json", make)

    def iso_of(self, name: str) -> str | None:
        """the ISO code of a country as the game names it"""
        if name in table("brands")["countries"]:
            return table("brands")["countries"][name]
        n = norm(name)
        try:
            every = self.countries()
        except WebError:
            return None
        return next((i for i, c in every.items() if n in (norm(c["name"]), *(norm(a) for a in c["alts"]))), None)

    def _q(self, iso) -> str:
        every = self.countries()
        if iso not in every:
            raise WebError(f"no country {iso}")
        return every[iso]["q"]

    # ---------------------------------------------------------------- a country's companies, towns, clubs

    def companies(self, iso) -> list[dict]:
        """the country's best known companies: {"q", "name", "logo", "emp", "coord", "links", "labels"}"""

        def make():
            q = self._q(iso)
            kinds = " ".join("wd:" + k for k in COMPANY_KINDS)
            whole = f"""{{ SELECT DISTINCT ?c ?sl WHERE {{ {{ ?c wdt:P17 wd:{q} ; wdt:P452 [] }} UNION
              {{ VALUES ?k {{ {kinds} }} ?c wdt:P17 wd:{q} ; wdt:P31 ?k }}
              ?c wikibase:sitelinks ?sl . FILTER NOT EXISTS {{ ?c wdt:P576 [] }} }} ORDER BY DESC(?sl) LIMIT 600 }}"""
            try:
                rows = self._companies(whole)
            except WebError:
                rows = self._best_companies(q)
            out = {}
            for b in rows:
                i = _id(_v(b, "c"))
                out.setdefault(
                    i,
                    {
                        "q": i,
                        "name": _v(b, "cLabel"),
                        "logo": _v(b, "logo"),
                        "emp": _number(_v(b, "emp")),
                        "coord": _coord(_v(b, "coord")),
                        "links": int(_v(b, "sl") or 0),
                        "labels": (_v(b, "inds") or "") + "|" + (_v(b, "types") or ""),
                    },
                )
            return list(out.values())

        return self.kept(f"companies_{iso}.json", make)

    def _companies(self, which: str) -> list[dict]:
        return self.sparql(f"""SELECT ?c ?cLabel ?sl ?logo ?emp ?coord
          (GROUP_CONCAT(DISTINCT ?indL; separator="|") AS ?inds)
          (GROUP_CONCAT(DISTINCT ?tL; separator="|") AS ?types) WHERE {{ {which}
          OPTIONAL {{ ?c wdt:P452 ?ind . ?ind rdfs:label ?indL FILTER(LANG(?indL) = "en") }}
          OPTIONAL {{ ?c wdt:P31 ?t . ?t rdfs:label ?tL FILTER(LANG(?tL) = "en") }}
          OPTIONAL {{ ?c wdt:P154 ?logo }} OPTIONAL {{ ?c wdt:P1128 ?emp }}
          OPTIONAL {{ ?c wdt:P159/wdt:P625 ?coord }}
          SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul,fr,es,pt,sr-el,hr,de,it". }}
          }} GROUP BY ?c ?cLabel ?sl ?logo ?emp ?coord ORDER BY DESC(?sl)""")

    def _best_companies(self, q) -> list[dict]:
        """a large country: first the best known of each kind, then their details, some at a time"""
        best = {}
        for kind in COMPANY_KINDS:
            try:
                rows = self.sparql(f"""SELECT ?c ?sl WHERE {{ ?c wdt:P31 wd:{kind} ; wdt:P17 wd:{q} ;
                  wikibase:sitelinks ?sl . FILTER(?sl > 1) FILTER NOT EXISTS {{ ?c wdt:P576 [] }} }}
                  ORDER BY DESC(?sl) LIMIT 400""")
            except WebError:
                continue
            best |= {_id(_v(b, "c")): int(_v(b, "sl")) for b in rows}
        if len(best) < 30:
            raise WebError("too few companies")
        ids = sorted(best, key=best.get, reverse=True)[:600]
        rows = []
        for n in range(0, len(ids), 100):
            values = " ".join("wd:" + i for i in ids[n : n + 100])
            rows += self._companies(f"VALUES ?c {{ {values} }} ?c wikibase:sitelinks ?sl .")
        return rows

    def places(self, iso) -> list:
        """the country's towns: [name, population, latitude, longitude]"""

        def make():
            q = self._q(iso)

            def ask(languages, least):
                return self.sparql(f"""SELECT ?l ?pop ?coord WHERE {{ ?p wdt:P17 wd:{q} ; wdt:P1082 ?pop ;
                  wdt:P625 ?coord ; rdfs:label ?l . FILTER(LANG(?l) IN ({languages}))
                  FILTER(?pop < 40000000 && ?pop >= {least}) }} LIMIT 40000""")

            try:
                rows = ask('"en", "mul", "es", "fr", "sr-el", "hr"', 0)
            except WebError:  # a large country: without the villages
                rows = ask('"en"', 3000)
            out = {}
            for b in rows:
                n, pop, where = norm(_v(b, "l")), _number(_v(b, "pop")) or 0, _coord(_v(b, "coord"))
                if n and where and pop > out.get(n, (0, -1))[1]:
                    out[n] = (n, pop, *where)
            return list(out.values())

        return self.kept(f"places_{iso}.json", make)

    def clubs(self, iso) -> list:
        """the country's football clubs: [names, town, latitude, longitude]"""

        def make():
            rows = self.sparql(f"""SELECT ?c (SAMPLE(?pl) AS ?place) (SAMPLE(?xy) AS ?coord)
              (GROUP_CONCAT(DISTINCT ?l; separator="|") AS ?names) WHERE {{ ?c wdt:P31 wd:Q476028 ;
              wdt:P17 wd:{self._q(iso)} ; rdfs:label|skos:altLabel ?l .
              ?c wdt:P159|wdt:P131|(wdt:P115/wdt:P131) ?p . ?p wdt:P625 ?xy ; rdfs:label ?pl .
              FILTER(LANG(?pl) IN ("en", "mul"))
              FILTER(LANG(?l) IN ("en", "mul", "es", "fr", "pt", "de", "hr", "sr-el", "it")) }} GROUP BY ?c""")
            return [
                [sorted({norm(n) for n in (_v(b, "names") or "").split("|")}), _v(b, "place"), *where]
                for b in rows
                if (where := _coord(_v(b, "coord")))
            ]

        return self.kept(f"clubs_{iso}.json", make)

    # ---------------------------------------------------------------- what stands in a country

    def sights(self, iso) -> list:
        """castles, bridges, mines, ports...: [name, motif, how known, latitude, longitude]"""
        motif_of = {q: k for k, v in table("brands")["sights"].items() for q in v["types"].split()}

        def make():
            q, out, types = self._q(iso), {}, list(motif_of)
            for part in (types[:16], types[16:32], types[32:]):  # in three, so that none takes too long
                for b in self._sights(q, part):
                    where, i = _coord(_v(b, "xy")), _id(_v(b, "x"))
                    if where:
                        out.setdefault(i, [_v(b, "l") or "", motif_of[_id(_v(b, "t"))], int(_v(b, "sl")), *where])
            return list(out.values())

        return self.kept(f"sights_{iso}.json", make)

    def _sights(self, q, types) -> list[dict]:
        """the answer for these types; when it is too much for the site, for a few at a time"""
        try:
            return self.sparql(f"""SELECT ?x ?t ?xy ?sl ?l WHERE {{ VALUES ?t {{ {" ".join("wd:" + t for t in types)} }}
              ?x wdt:P31 ?t ; wdt:P17 wd:{q} ; wdt:P625 ?xy ; wikibase:sitelinks ?sl . FILTER(?sl > 1)
              OPTIONAL {{ ?x rdfs:label ?l FILTER(LANG(?l) = "en") }} }} ORDER BY DESC(?sl) LIMIT 3000""")
        except WebError:
            if len(types) <= 2:
                return []
            half = len(types) // 2
            return self._sights(q, types[:half]) + self._sights(q, types[half:])

    def waters(self, iso) -> list:
        """the rivers, lakes and seas its towns stand on: [name, kind, latitude, longitude]"""

        def make():
            rows = self.sparql(f"""SELECT DISTINCT ?xy ?wl ?tl WHERE {{ ?p wdt:P17 wd:{self._q(iso)} ; wdt:P206 ?w ;
              wdt:P1082 [] ; wdt:P625 ?xy . ?w rdfs:label ?wl ; wdt:P31/rdfs:label ?tl .
              FILTER(LANG(?wl) = "en") FILTER(LANG(?tl) = "en") }} LIMIT 6000""")
            return [[_v(b, "wl"), _v(b, "tl"), *where] for b in rows if (where := _coord(_v(b, "xy")))]

        return self.kept(f"waters_{iso}.json", make)

    # ---------------------------------------------------------------- one company, one picture

    def by_name(self, name: str) -> dict:
        """a company known by its name (the multinationals, the makers)"""

        def make():
            ask = {"action": "wbsearchentities", "search": name, "language": "en", "type": "item", "limit": 5}
            hits = json.loads(self._get(API, ask | {"format": "json"})).get("search", [])
            for hit in hits:
                ask = {"action": "wbgetentities", "ids": hit["id"], "props": "claims|sitelinks", "format": "json"}
                item = json.loads(self._get(API, ask))["entities"][hit["id"]]
                claims = item.get("claims", {})
                if "P31" not in claims:
                    continue
                logo = claims.get("P154", [{}])[0].get("mainsnak", {}).get("datavalue", {}).get("value")
                return {
                    "q": hit["id"],
                    "name": name,
                    "logo": "Special:FilePath/" + urllib.parse.quote(logo) if logo else None,
                    "links": len(item.get("sitelinks", {})),
                    "labels": hit.get("description", ""),
                }
            return {"q": None, "name": name, "logo": None, "links": 20, "labels": ""}

        return self.kept(f"name_{slug(name)}.json", make)

    def find_logos(self, companies: dict[str, str | None]) -> dict[str, str | None]:
        """name -> the logo of a company Wikidata gives none for (companies: name -> its Q number, None when only the
        name is known): the picture at the top of its page on Wikipedia, when that is a logo, else one of the others of
        the page that has its name, else a file of its name on Commons; what picture() takes, or None. Many are asked
        together: the sites want few questions. Without an answer now: not in it"""
        files = {n: self.cache / f"logo_{slug(n)}.json" for n in companies}
        kept = {n: json.loads(f.read_text(encoding="utf-8")) for n, f in files.items() if f.is_file()}
        out = {n: logo or None for n, logo in kept.items() if logo is not None}  # false: nothing; null: before 0.9
        left = [n for n in companies if n not in out]
        for i in range(0, len(left), 50):  # as many as a question may have
            some = left[i : i + 50]
            try:
                nameless = [n for n in some if not companies[n]]
                known = {n: companies[n] for n in some if companies[n]} | (self._items(nameless) if nameless else {})
                found, forms = self._on_wikipedia(known) if known else ({}, {})
                for n in some:
                    logo = found.get(n)
                    if not logo and (n in known or " " in norm(n)):  # one word alone may be anybody's
                        logo = self._on_commons(n, forms.get(n, ()))
                    out[n] = logo
                    self.cache.mkdir(parents=True, exist_ok=True)
                    files[n].write_text(json.dumps(logo or False), encoding="utf-8")
            except WebError as e:
                if "logos" not in self.failed:  # said once
                    self.say(f"  logos not looked for: {e}")
                self.failed["logos"] = str(e)
        return out

    def _items(self, names: list[str]) -> dict[str, str]:
        """name -> its Q number, of those whose page on the English Wikipedia is about a company of that name"""
        ask = {"action": "query", "prop": "pageprops|description", "ppprop": "wikibase_item", "redirects": 1}
        found = self._pages("en", ask, names)
        return {
            n: p["pageprops"]["wikibase_item"]
            for n, p in found.items()
            if "pageprops" in p and A_FIRM.search(p.get("description", "")) and core(p["title"]) == core(n)
        }

    def _on_wikipedia(self, companies: dict[str, str]) -> tuple[dict[str, str], dict[str, list[str]]]:
        """name -> its logo, of those that have one there; name -> the other names of the company, its initials first"""
        ask = {"action": "wbgetentities", "ids": "|".join(sorted(set(companies.values())))}
        answer = json.loads(self._get(API, ask | {"props": "sitelinks|labels|aliases", "format": "json"}))
        if "entities" not in answer:
            raise WebError(str(answer)[:90])
        items = answer["entities"]
        wikis: dict[str, dict[str, str]] = {}  # language -> company -> its page
        forms = {}
        for name, q in companies.items():
            item = items.get(q, {})
            links = item.get("sitelinks", {})
            mine = sorted((k for k in links if re.fullmatch(r"[a-z]{2}wiki", k)), key=lambda k: k != "enwiki")
            for wiki in mine[:2]:  # the English one and another
                wikis.setdefault(wiki[:-4], {})[name] = links[wiki]["title"]
            labels, more = item.get("labels", {}), item.get("aliases", {})
            full = [name, *(labels[k]["value"] for k in sorted(labels, key=lambda k: k != "en"))]
            others = [a["value"] for k in sorted(more, key=lambda k: k != "en") for a in more[k]]
            every = [i for n in full for i in initials(n)] + others + full + [links[w]["title"] for w in mine]
            forms[name] = list({core(f): f for f in reversed(every) if len(core(f)) > 1}.values())[::-1]
        out: dict[str, str] = {}
        for look in (self._page_pictures, self._pictures_below):
            for language, titles in sorted(wikis.items(), key=lambda w: w[0] != "en"):
                titles = {n: t for n, t in titles.items() if n not in out}
                if titles:
                    out |= look(language, titles, forms)
        return out, forms

    def _pages(self, language: str, ask: dict, titles) -> dict[str, dict]:
        """title -> its page, as a Wikipedia answers"""
        ask = {**ask, "titles": "|".join(sorted(set(titles))), "format": "json"}
        found: dict[str, dict] = {}
        moved: dict[str, str] = {}
        more: dict = {}
        for _ in range(10):  # the pictures of many pages come in more answers
            answer = json.loads(self._get(f"https://{language}.wikipedia.org/w/api.php", ask | more))
            got = answer.get("query", {})
            moved |= {m["from"]: m["to"] for k in ("normalized", "redirects") for m in got.get(k, [])}
            for p in got.get("pages", {}).values():
                page = found.setdefault(p["title"], {"images": []})
                page |= p | {"images": page["images"] + p.get("images", [])}
            more = answer.get("continue", {})
            if not more:
                break
        ends = {t: moved.get(moved.get(t, t), moved.get(t, t)) for t in titles}
        return {t: found[end] for t, end in ends.items() if end in found}

    def _page_pictures(self, language: str, titles: dict[str, str], forms: dict) -> dict[str, str]:
        """name -> the picture at the top of its page, where it is a logo"""
        ask = {"action": "query", "prop": "pageimages", "piprop": "name|thumbnail", "pithumbsize": 960, "redirects": 1}
        found = self._pages(language, ask | {"pilimit": 50, "pilicense": "any"}, titles.values())
        return {
            n: found[t]["thumbnail"]["source"]
            for n, t in titles.items()
            if A_LOGO.search(top := found.get(t, {}).get("pageimage", "")) and not MAP.search(top)
        }

    def _pictures_below(self, language: str, titles: dict[str, str], forms: dict) -> dict[str, str]:
        """name -> a logo elsewhere on its page: only one with a name of the company, for a page also shows those of its
        partners; the newest"""
        ask = {"action": "query", "prop": "images", "imlimit": 500, "redirects": 1}
        found = self._pages(language, ask, titles.values())
        best = {}
        for n, t in titles.items():
            mine = {core(f) for f in forms[n]}
            files = [i["title"] for i in found.get(t, {}).get("images", [])]
            files = [f for f in files if A_LOGO.search(f) and says(f) & mine]
            if files:
                best[n] = max(files, key=_newest)
        if not best:
            return {}
        ask = {"action": "query", "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 960}
        there = self._pages(language, ask, best.values())
        where = {f: p["imageinfo"][0]["thumburl"] for f, p in there.items() if p.get("imageinfo")}
        return {n: where[f] for n, f in best.items() if f in where}

    def _on_commons(self, name: str, forms=()) -> str | None:
        """a file of the whole name, else of another of its names (forms) that says the whole name on its page: the
        same initials may be another company's"""
        whole = LEGAL.sub("", name).strip()
        others = [f for f in forms if core(f) != core(name) and len(core(f)) > 2][:3]
        for form in [name, *others]:
            words = [w for w in norm(LEGAL.sub("", form)).split() if w not in LOGO_WORDS]
            ask = {"action": "query", "list": "search", "srnamespace": 6, "srlimit": 20, "format": "json"}
            ask["srsearch"] = " ".join(f"intitle:{w}" for w in words) + " intitle:logo"
            if form != name:
                ask["srsearch"] += f' "{whole}"'
            hits = json.loads(self._get(COMMONS, ask)).get("query", {}).get("search", [])
            if logo := next((h["title"] for h in hits if core(form) in says(h["title"])), None):
                return logo
        return None

    def picture(self, title: str) -> bytes:
        """a picture of Commons by its title (or the end of its address), about 960 pixels wide; an SVG as a PNG; one
        of a Wikipedia by its address"""
        if WIKIPEDIA.match(title):
            return self._get(title.split("?")[0], tries=5)
        title = urllib.parse.unquote(title.rsplit("/", 1)[-1]).removeprefix("File:").replace(" ", "_")
        title = title[:1].upper() + title[1:]
        h, name = hashlib.md5(title.encode()).hexdigest(), urllib.parse.quote(title)
        svg = title.lower().endswith(".svg")
        try:  # without asking the API where it is; 960 is one of the sizes Commons keeps
            size = f"960px-{name}{'.png' if svg else ''}"
            return self._get(f"{UPLOAD}thumb/{h[0]}/{h[:2]}/{name}/{size}", tries=5)
        except WebError:
            if svg:
                raise
            return self._get(f"{UPLOAD}{h[0]}/{h[:2]}/{name}", tries=5)  # smaller than 960: as it is
