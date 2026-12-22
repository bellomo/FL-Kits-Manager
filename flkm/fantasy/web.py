"""What the fantasy kits ask the web: Wikidata's lists of a country (companies, towns, clubs, sights, waters) and logos
from Wikimedia Commons. Few questions, slowly, each answer kept in the data folder (brands_cache) and never asked again;
the questions name only the country or the company, never the user. A list that does not come is left out: the kits are
made all the same."""

import hashlib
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
KOSOVO = "Q1246"  # it has no ISO code on Wikidata
COMPANY_KINDS = ("Q4830453", "Q6881511", "Q891723", "Q783794", "Q167037", "Q131524")


class WebError(FantasyError):
    """no answer, or an unusable one"""


def fetch(url: str, params: dict | None = None, tries=6, opener=urllib.request.urlopen, sleep=time.sleep) -> bytes:
    """the answer's bytes; waits when the site asks to (429), gives up soon on a 400, a 404 or a query too long (500)"""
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
            sleep(int(wait) if wait.isdigit() else (20 if e.code == 429 else 3) * (i + 1))
        except OSError as e:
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


def km(a, b) -> float:
    """between two (latitude, longitude)"""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def _v(row, key):
    return row[key]["value"] if key in row else None


def _id(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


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

    def picture(self, title: str) -> bytes:
        """a picture of Commons by its title (or the end of its address), about 960 pixels wide; an SVG as a PNG"""
        title = urllib.parse.unquote(title.rsplit("/", 1)[-1]).removeprefix("File:").replace(" ", "_")
        title = title[:1].upper() + title[1:]
        h, name = hashlib.md5(title.encode()).hexdigest(), urllib.parse.quote(title)
        svg = title.lower().endswith(".svg")
        try:  # without asking the API where it is; 960 is one of the sizes Commons keeps
            size = f"960px-{name}{'.png' if svg else ''}"
            return self._get(f"{UPLOAD}thumb/{h[0]}/{h[:2]}/{name}/{size}", tries=2)
        except WebError:
            if svg:
                raise
            return self._get(f"{UPLOAD}{h[0]}/{h[:2]}/{name}", tries=2)  # smaller than 960: as it is
