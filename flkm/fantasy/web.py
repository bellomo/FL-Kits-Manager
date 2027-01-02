"""What the fantasy kits ask the web: Wikidata's lists of a country (companies, towns, clubs, sights, waters) and logos
from Wikimedia Commons. Few questions, slowly, each answer kept in the data folder (brands_cache) and never asked again;
many come with the app (answers.py) and are not asked at all;
the questions name only the country or the company, never the user. A list that does not come is left out: the kits are
made all the same."""

import hashlib
import http.client
import json
import math
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flkm.fantasy import FantasyError
from flkm.fantasy.files import write_whole
from flkm.fantasy.tables import table

# with a contact, as Wikimedia asks: about five times as many pictures a minute as without. The program's page: never
# an address of the one who runs it
AGENT = {"User-Agent": "FLKitsManager-bot/1.0 (https://github.com/bellomo/FL-Kits-Manager) Python-urllib/3"}
PAUSE = 0.5  # seconds after an answer: under the five questions a second Wikimedia allows
TOGETHER = 4  # questions at once to Wikidata, which allows five
SIGHTS = 4  # kinds of sights in one question: more, and for a large country the site runs out of time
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
TITLES = [f"{n}.{kind}" for kind in ("svg", "png", "jpg") for n in ("{} logo", "{} Logo", "Logo {}")] + ["{}-Logo.svg"]
GLUE = "the of and for".split()  # words a logo's file may leave out of the company's name
ANYBODY = "hotel hostel radio casino market museum pharmacy restaurant store theatre".split()  # what, not who
A_LOGO = re.compile(r"logo|wordmark|\.svg$", re.I)
A_FIRM = re.compile(
    r"compan|business|enterprise|brand|corporation|manufactur|brewer|\bbank|conglomerate|retail|airline|operator|"
    r"insur|supermarket|\bchain\b",
    re.I,
)
KOSOVO = "Q1246"  # it has no ISO code on Wikidata
ASKED = {  # what each file of answers is about, for the user
    "countries": "the list of the countries",
    "flags": "the flags of the countries",
    "companies": "the companies of {}",
    "places": "the towns of {}",
    "arms": "the coats of arms of {}",
    "clubs": "the clubs of {}",
    "sights": "the sights of {}",
    "waters": "the rivers, lakes and seas of {}",
    "name": "the company {}",
}
COMPANY_KINDS = ("Q4830453", "Q6881511", "Q891723", "Q783794", "Q167037", "Q131524")


class WebError(FantasyError):
    """no answer, or an unusable one"""


class Unanswered(WebError):
    """the site refused, busy, or could not be reached: it says nothing about what was asked"""


def fetch(
    url: str, params: dict | None = None, tries=6, once=False, opener=urllib.request.urlopen, sleep=time.sleep
) -> bytes:
    """the answer's bytes; waits when the site asks (429, 403); gives up soon on 400, 404 or a too long query (500: at
    the first when once, for the site takes a minute to say so)"""
    request = urllib.request.Request(url + ("?" + urllib.parse.urlencode(params) if params else ""), headers=AGENT)
    for i in range(tries):
        try:
            with opener(request, timeout=90) as answer:
                data = answer.read()
            sleep(PAUSE)
            return data
        except urllib.error.HTTPError as e:
            error, wait = e, e.headers.get("Retry-After") or ""
            if e.code in (400, 404) or (e.code == 500 and (once or i >= 1)):
                break
            sleep(int(wait) if wait.isdigit() else (20 if e.code in (403, 429) else 3) * (i + 1))
        except (OSError, http.client.HTTPException) as e:  # also an answer cut halfway
            error = e
            sleep(3 * (i + 1))
    definite = isinstance(error, urllib.error.HTTPError) and error.code in (400, 404, 500)
    raise (WebError if definite else Unanswered)(f"{url}: {error}")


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


def anybodys(name) -> bool:
    """a name too short or too common to know a company by: a logo of that name may be another's"""
    return len(core(name)) < 4 or core(name) in ANYBODY


def says(file: str) -> set[str]:
    """whose logo a file is, by its name: with its numbers but the years, and with none"""
    title = re.sub(r"_", " ", file.split(":", 1)[-1].rsplit(".", 1)[0])
    return {core(re.sub(r"(?<!\d)(19|20)\d\d(?!\d)", " ", title)), core(re.sub(r"\d+", " ", title))} - {""}


def km(a, b) -> float:
    """between two (latitude, longitude)"""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def _so_many(n: int) -> str:
    return "1 company" if n == 1 else f"{n} companies"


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
    """the questions, with their answers kept in `cache`; `get` fetches a page (fetch; None: only what is kept), from
    more threads (together); `ready`: the answers that come with the app (answers.Ready)"""

    def __init__(self, cache, get=fetch, say=print, sleep=time.sleep, ready=None):
        self.cache, self.get, self.say, self.sleep = Path(cache), get, say, sleep
        self.ready, self.turns = ready, threading.Semaphore(TOGETHER)
        self.told = lambda text: None  # hears every question before it is asked, for the user
        self.unknown: dict[str, str] = {}  # company -> why nobody could say whether it has a logo
        self.found: dict[str, str] = {}  # Q number -> the logo found for a company Wikidata gives none for
        self.ahead: dict[str, tuple] = {}  # company -> its logo on Wikipedia and its other names (look_ahead)
        self.failed: dict[str, str] = {}
        self.missed: dict[str, str] = {}  # what no site answered -> why: not to be taken for "there is none"

    def _get(self, url, params=None, **more) -> bytes:
        if self.get is None:
            raise WebError("the web is not used (--offline)")
        asked = f"{url} {sorted(params.items()) if params else ''}"
        try:
            data = self.get(url, params, **more)
        except Unanswered as e:
            self.missed[asked] = str(e)
            raise
        self.missed.pop(asked, None)
        return data

    def _api(self, url: str, ask: dict, waits=(10, 30, 60, 0), **more) -> dict:
        """an answer of the sites' API; an error in it ("too busy") is no answer: asked again a little later"""
        for wait in waits:
            answer = json.loads(self._get(url, ask, **more))
            if "error" not in answer:
                return answer
            self.sleep(wait)
        error = f"{url}: {str(answer['error'])[:90]}"
        self.missed[f"{url} {sorted(ask.items())}"] = error
        raise Unanswered(error)

    def kept(self, name: str, make):
        """the answer kept in that file, else a new one; a question that failed is not asked again in this run"""
        file = self.cache / name
        if file.is_file():
            return json.loads(file.read_text(encoding="utf-8"))
        if self.ready and (answer := self.ready.read(name)) is not None:
            write_whole(file, answer)
            return json.loads(answer)
        if name in self.failed:
            raise WebError(self.failed[name])
        if self.get is None:  # said once, and nothing half known is kept
            self.failed[name] = f"{name}: the web is not used (--offline)"
            self.say(f"  without {self.failed[name]}")
            raise WebError(self.failed[name])
        what = f"Wikidata: {self._about(name)}"
        self.told(f"{what}…")
        try:
            data = make()
        except WebError as e:
            self.failed[name] = f"{name}: {e}"
            self.say(f"  without {name}: {str(e)[-80:]}")
            raise
        write_whole(file, json.dumps(data, ensure_ascii=False))
        if not name.startswith("name_"):
            self.told(f"{what}: {len(data)} found")
        return data

    def _about(self, name: str) -> str:
        """what a file of answers is about: a country by its name, once the countries are known"""
        kind, _, of = name.removesuffix(".json").partition("_")
        file = self.cache / "countries.json"
        lands = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        return ASKED[kind].format(lands[of]["name"] if of in lands else of.replace("_", " "))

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

    def together(self, *lists: tuple[str, str]) -> None:
        """asks for the lists (kind, ISO code) not known yet, some at a time: Wikidata takes up to half a minute for
        each. Whoever wants one then finds it kept, or failed"""
        names = {f"{kind}_{iso}.json": (kind, iso) for kind, iso in lists}
        known = {
            n for n in names if n in self.failed or (self.cache / n).is_file() or self.ready and self.ready.read(n)
        }
        if self.get is None or known == set(names):
            return
        try:
            self.countries()  # first, and once: every question needs it
        except WebError:
            return
        self._at_once(
            lambda n: self.optional(getattr(self, names[n][0]), names[n][1]), [n for n in names if n not in known]
        )

    def _at_once(self, work, items) -> list:
        """what work gives for each; an error, or a stop, ends those not begun"""
        pool = ThreadPoolExecutor(TOGETHER)
        try:
            return [f.result() for f in [pool.submit(work, i) for i in items]]
        finally:
            pool.shutdown(cancel_futures=True)

    def sparql(self, question: str, **more) -> list[dict]:
        try:
            with self.turns:
                answer = self._get(SPARQL, {"query": question, "format": "json"}, **more)
            return json.loads(answer)["results"]["bindings"]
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
                self.told("Wikidata: too many for one answer, asked for one kind at a time…")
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
            except Unanswered:
                raise
            except WebError:  # too long a question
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

    def flags(self) -> dict[str, str]:
        """ISO code -> the picture of the country's flag"""

        def make():
            rows = self.sparql("""SELECT ?iso (SAMPLE(?f) AS ?flag) WHERE { ?c wdt:P297 ?iso ; wdt:P41 ?f }
              GROUP BY ?iso""")
            return {_v(b, "iso"): _v(b, "flag") for b in rows}

        return self.kept("flags.json", make)

    def arms(self, iso) -> list:
        """the coats of arms of the country's towns: [town, latitude, longitude, picture]"""

        def make():
            rows = self.sparql(f"""SELECT ?l ?coord ?arms WHERE {{ ?p wdt:P17 wd:{self._q(iso)} ; wdt:P94 ?arms ;
              wdt:P1082 ?pop ; wdt:P625 ?coord ; rdfs:label ?l . FILTER(LANG(?l) IN ("en", "mul"))
              FILTER(?pop > 5000) }} LIMIT 20000""")
            return [[norm(_v(b, "l")), *w, _v(b, "arms")] for b in rows if (w := _coord(_v(b, "coord")))]

        return self.kept(f"arms_{iso}.json", make)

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
            parts = [types[i : i + SIGHTS] for i in range(0, len(types), SIGHTS)]
            for found in self._at_once(lambda part: self._sights(q, part), parts):
                for b in found:
                    where, i = _coord(_v(b, "xy")), _id(_v(b, "x"))
                    if where:
                        out.setdefault(i, [_v(b, "l") or "", motif_of[_id(_v(b, "t"))], int(_v(b, "sl")), *where])
            return list(out.values())

        return self.kept(f"sights_{iso}.json", make)

    def _sights(self, q, types) -> list[dict]:
        """the answer for these types; when it is too much for the site, for a few at a time"""
        try:
            return self.sparql(
                f"""SELECT ?x ?t ?xy ?sl ?l WHERE {{ VALUES ?t {{ {" ".join("wd:" + t for t in types)} }}
              ?x wdt:P31 ?t ; wdt:P17 wd:{q} ; wdt:P625 ?xy ; wikibase:sitelinks ?sl . FILTER(?sl > 1)
              OPTIONAL {{ ?x rdfs:label ?l FILTER(LANG(?l) = "en") }} }} ORDER BY DESC(?sl) LIMIT 1000""",
                once=len(types) > 2,
            )
        except Unanswered:
            raise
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
            hits = self._api(API, ask | {"format": "json"}).get("search", [])
            for hit in hits:
                ask = {"action": "wbgetentities", "ids": hit["id"], "props": "claims|sitelinks", "format": "json"}
                item = self._api(API, ask)["entities"][hit["id"]]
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
        out = self._logos_kept(companies)
        left = [n for n in companies if n not in out and "logos" not in self.failed]
        for i in range(0, len(left), 50):  # as many as a question may have
            some = left[i : i + 50]
            try:
                nameless = [n for n in some if not companies[n]]
                known = {n: companies[n] for n in some if companies[n]} | (self._items(nameless) if nameless else {})
                self._ask_wikipedia(known)
                for n in some:
                    logo, forms = self.ahead.get(n, (None, ()))
                    if not logo and (n in known or " " in norm(n)):  # one word alone may be anybody's
                        try:
                            logo = self._on_commons(n, forms)
                        except Unanswered as e:
                            self.unknown[n] = str(e)
                            self.missed = {k: v for k, v in self.missed.items() if not k.startswith(COMMONS)}
                            continue
                    out[n] = logo
                    write_whole(files[n], json.dumps(logo or False))
                    if logo and n in known:
                        self.found[known[n]] = logo
            except WebError as e:
                self.say(f"  logos not looked for: {e}")
                self.failed["logos"] = str(e)
                break
        return out

    def _logos_kept(self, companies: dict[str, str | None]) -> dict[str, str | None]:
        """of those looked for already; in the files, false: there is none; null: to be looked for again"""
        kept = {n: self.ready.logo(slug(n), q) for n, q in companies.items()} if self.ready else {}
        files = {n: self.cache / f"logo_{slug(n)}.json" for n in companies}
        kept |= {n: json.loads(f.read_text(encoding="utf-8")) for n, f in files.items() if f.is_file()}
        return {n: logo or None for n, logo in kept.items() if logo is not None}

    def look_ahead(self, companies: dict[str, str | None]) -> None:
        """asks Wikipedia and Commons for many companies at once, before find_logos wants them one by one: the sites
        answer only so many questions a minute. What there is goes into `found`. Those without a Q number wait for
        find_logos"""
        kept = self._logos_kept(companies)
        self.found |= {companies[n]: logo for n, logo in kept.items() if logo and companies[n]}
        left = [(n, q) for n, q in companies.items() if q and n not in kept]
        try:
            for i in range(0, len(left), 50):
                self._ask_wikipedia(dict(left[i : i + 50]))
        except WebError:  # find_logos asks again, and says so
            return

    def _ask_wikipedia(self, companies: dict[str, str]) -> None:
        """what the sites have for them, into `ahead`. That they have no logo is kept too (none_<name>.json), so that it
        is not asked again: only once every question was answered, for a site too busy to say (WebError) ends this"""
        for n, q in companies.items():
            file = self._none(n)
            if n not in self.ahead and file.is_file():
                known = json.loads(file.read_text(encoding="utf-8"))
                if known["q"] == q:
                    self.ahead[n] = (None, known["forms"])
        if new := {n: q for n, q in companies.items() if n not in self.ahead}:
            self.told(f"Wikipedia: the logo{'s' if len(new) > 1 else ''} of {_so_many(len(new))}…")
            found, forms = self._on_wikipedia(new)
            found = found | self._by_title([n for n in new if n not in found and not anybodys(n)])
            self.ahead |= {n: (found.get(n), forms.get(n, ())) for n in new}
            self.found |= {new[n]: logo for n, logo in found.items()}
            for n, logo in found.items():
                write_whole(self.cache / f"logo_{slug(n)}.json", json.dumps(logo))
            for n in new.keys() - found.keys():
                write_whole(self._none(n), json.dumps({"q": new[n], "forms": list(forms.get(n, ()))}))

    def _none(self, name: str) -> Path:
        return self.cache / f"none_{slug(name)}.json"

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
        items = self._api(API, ask | {"props": "sitelinks|labels|aliases", "format": "json"})["entities"]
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
            answer = self._api(f"https://{language}.wikipedia.org/w/api.php", ask | more)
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
        where = {f: i[0]["thumburl"] for f, p in there.items() if "thumburl" in (i := p.get("imageinfo") or [{}])[0]}
        return {n: where[f] for n, f in best.items() if f in where}

    def _by_title(self, names: list[str]) -> dict[str, str]:
        """name -> the logo on Commons under one of the names such files have, for some companies in one question"""
        guess = {
            f"File:{form}": name
            for name in names
            if (whole := re.sub(r"[#<>\[\]|{}]", "", LEGAL.sub("", name)).strip())
            for form in (f.format(whole[:1].upper() + whole[1:]) for f in TITLES)
        }
        titles, found = list(guess), {}
        for i in range(0, len(titles), 50):
            ask = {"action": "query", "titles": "|".join(titles[i : i + 50]), "redirects": 1, "format": "json"}
            answer = self._api(COMMONS, ask).get("query", {})
            moved = {m["from"]: m["to"] for m in answer.get("redirects", [])}
            there = {p["title"] for p in answer.get("pages", {}).values() if "missing" not in p and "invalid" not in p}
            for t in titles[i : i + 50]:  # the better kinds of file first
                if (file := moved.get(t, t)) in there:
                    found.setdefault(guess[t], file)
        return found

    def _on_commons(self, name: str, forms=()) -> str | None:
        """a file of the whole name, else of another of its names (forms) that says the whole name on its page: the
        same initials may be another company's. The search is slow and often busy for hours: _by_title comes first,
        and here there is no long wait"""
        whole = LEGAL.sub("", name).strip()
        if "search" in self.failed:  # not asked again in this run once it could not say
            raise Unanswered(self.failed["search"])
        self.told(f"Commons: a logo of {name}…")
        ask = {"action": "query", "list": "search", "srnamespace": 6, "srlimit": 500, "format": "json"}
        try:
            answer = self._api(COMMONS, ask | {"srsearch": f'intitle:logo "{whole}"'}, waits=(5, 0), tries=2)
        except Unanswered as e:
            self.failed["search"] = str(e)
            raise
        hits = answer.get("query", {}).get("search", [])
        for form in [
            *([] if anybodys(name) else [name]),
            *(f for f in forms if core(f) != core(name) and len(core(f)) > 2),
        ]:
            if logo := next((h["title"] for h in hits if core(form) in says(h["title"])), None):
                return logo
        return None

    def picture(self, title: str) -> bytes:
        """a picture of Commons by its title (or the end of its address), about 960 pixels wide; an SVG as a PNG; one
        of a Wikipedia by its address"""
        self.told(f"Commons: the picture {urllib.parse.unquote(title.split('?')[0].rsplit('/', 1)[-1])}…")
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
