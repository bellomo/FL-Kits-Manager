import http.client
import io
import json
import threading
import time
import urllib.error

import pytest

from flkm.fantasy import web
from flkm.fantasy.web import Unanswered, Web, WebError


class Site:
    """answers by a part of the question; each question asked is written down"""

    def __init__(self, **answers):
        self.answers, self.asked = answers, []

    def __call__(self, url, params=None, **more):
        self.asked.append(what := f"{url} {params}")
        for part, answer in self.answers.items():
            if part in what:
                if isinstance(answer, Exception):
                    raise answer
                return answer if isinstance(answer, bytes) else json.dumps(answer).encode()
        raise WebError("400")


def rows(*found):
    return {"results": {"bindings": [{k: {"value": str(v)} for k, v in r.items()} for r in found]}}


COUNTRIES = rows(
    {"c": "http://x/Q403", "iso": "RS", "cLabel": "Serbia", "alts": "Srbija|Republic of Serbia"},
    {"c": "http://x/Q912", "iso": "ML", "cLabel": "Mali"},
)


def ask(tmp_path, said=None, **answers):
    site = Site(**{"wdt:P297": COUNTRIES} | answers)
    return Web(tmp_path / "cache", site, (said if said is not None else []).append, lambda s: None), site


# ---------------------------------------------------------------- one page


class Answer(io.BytesIO):
    pass


def opener(*answers):
    left = list(answers)

    def open_(request, timeout):
        a = left.pop(0)
        if isinstance(a, Exception):
            raise a
        return Answer(a)

    return open_


def refused(code, **headers):
    return urllib.error.HTTPError("http://x", code, "no", headers, None)


def test_a_page_is_asked_slowly_and_without_saying_who_asks():
    slept, seen = [], []

    def open_(request, timeout):
        seen.append(request)
        return Answer(b"data")

    assert web.fetch("http://x", {"q": "a b"}, opener=open_, sleep=slept.append) == b"data"
    assert seen[0].full_url == "http://x?q=a+b" and slept == [web.PAUSE]
    assert "https://" in seen[0].get_header("User-agent") and "@" not in seen[0].get_header("User-agent")
    assert "@" not in seen[0].get_header("User-agent")


def test_it_waits_as_the_site_asks():
    slept = []
    page = opener(refused(429, **{"Retry-After": "7"}), refused(429), refused(503), OSError("cut"), b"ok")
    assert web.fetch("http://x", opener=page, sleep=slept.append) == b"ok"
    assert slept == [7, 40, 9, 12, web.PAUSE]
    slept.clear()
    assert web.fetch("http://x", opener=opener(refused(403), b"ok"), sleep=slept.append) == b"ok"
    assert slept == [20, web.PAUSE]  # Commons may refuse like this too when it is asked too much


def test_an_answer_cut_halfway_is_asked_again():
    page = opener(http.client.IncompleteRead(b""), b"whole")
    assert web.fetch("http://x", opener=page, sleep=lambda s: None) == b"whole"


def test_a_logo_is_not_given_up_at_the_first_refusals(tmp_path):
    tries = []
    w = Web(tmp_path, lambda url, params=None, tries_=None, **more: tries.append(more["tries"]) or b"png")
    assert w.picture("File:Good.svg") == b"png" and tries == [5]


@pytest.mark.parametrize("errors", [[refused(404)], [refused(400)], [refused(500), refused(500)], [OSError("x")] * 6])
def test_it_gives_up(errors):
    with pytest.raises(WebError):
        web.fetch("http://x", opener=opener(*errors), sleep=lambda s: None)


# ---------------------------------------------------------------- answers kept


def test_an_answer_is_asked_once_and_kept(tmp_path):
    w, site = ask(tmp_path)
    assert w.countries()["RS"] == {"q": "Q403", "name": "Serbia", "alts": ["Srbija", "Republic of Serbia"]}
    assert w.countries()["XK"]["name"] == "Kosovo"
    again = Web(tmp_path / "cache", None)
    assert again.countries()["ML"]["q"] == "Q912" and len(site.asked) == 1


def test_a_question_that_failed_is_said_and_not_asked_again(tmp_path):
    said = []
    w, site = ask(tmp_path, said)
    assert w.optional(w.waters, "RS") == [] == w.optional(w.waters, "RS")
    assert len([q for q in site.asked if "P206" in q]) == 1 and len(said) == 1


def test_every_question_is_told_before_its_answer(tmp_path):
    w, site = ask(tmp_path, P452=rows({"c": "http://x/Q1", "cLabel": "Acme", "sl": 3}))
    told = []
    w.told = lambda text: told.append((text, len(site.asked)))
    assert len(w.companies("RS")) == 1
    assert told == [
        ("Wikidata: the companies of RS…", 0),
        ("Wikidata: the list of the countries…", 0),
        ("Wikidata: the list of the countries: 3 found", 1),
        ("Wikidata: the companies of RS: 1 found", 2),
    ]
    told.clear()
    w.companies("RS")  # kept: nothing is asked
    w.optional(w.waters, "RS")
    assert [t for t, _ in told] == ["Wikidata: the rivers, lakes and seas of Serbia…"]


def test_the_logos_asked_for_are_told(tmp_path):
    told = []

    def busy(url, params=None, **more):
        raise web.Unanswered("busy")

    w = Web(tmp_path, busy, lambda text: None, lambda s: None)
    w.told = told.append
    w.look_ahead({"Acme": "Q1", "Beta": "Q2"})
    with pytest.raises(WebError):
        w._on_commons("Acme")
    with pytest.raises(WebError):
        w.picture("File:Acme logo.svg")
    assert told == [
        "Wikipedia: the logos of 2 companies…",
        "Commons: a logo of Acme…",
        "Commons: the picture File:Acme logo.svg…",
    ]


def test_offline_nothing_is_asked_and_nothing_half_known_kept(tmp_path):
    said = []
    w = Web(tmp_path / "cache", None, said.append)
    assert w.optional(w.sights, "RS") == [] and w.iso_of("Serbia") is None
    assert not (tmp_path / "cache").exists() and all("--offline" in s for s in said)
    with pytest.raises(WebError, match="offline"):
        w.picture("A.png")


def test_a_cut_answer_is_an_error(tmp_path):
    w, _ = ask(tmp_path, P206=b'{"results": {"bind')
    with pytest.raises(WebError, match="cut short"):
        w.waters("RS")


def test_countries_as_the_game_names_them(tmp_path):
    w, _ = ask(tmp_path)
    assert (w.iso_of("SERBIA"), w.iso_of("srbija"), w.iso_of("Nowhere")) == ("RS", "RS", None)
    from flkm.fantasy.tables import table

    name, iso = next(iter(table("brands")["countries"].items()))
    assert w.iso_of(name) == iso
    with pytest.raises(WebError, match="no country"):
        w.waters("ZZ")


# ---------------------------------------------------------------- the lists


COMPANY = {
    "c": "http://x/Q1",
    "cLabel": "Delta",
    "sl": 12,
    "emp": "5e3",
    "coord": "Point(20.5 44.8)",
    "inds": "food",
    "types": "business",
}


def test_companies(tmp_path):
    w, _ = ask(tmp_path, P452=rows(COMPANY, COMPANY, {"c": "http://x/Q2", "cLabel": "Bank", "emp": "many"}))
    a, b = w.companies("RS")
    assert a == {
        "q": "Q1",
        "name": "Delta",
        "logo": None,
        "emp": 5000,
        "coord": (44.8, 20.5),
        "links": 12,
        "labels": "food|business",
    }
    assert (b["emp"], b["coord"], b["links"], b["labels"]) == (None, None, 0, "|")


def test_companies_of_a_large_country_some_at_a_time(tmp_path):
    first = rows(*({"c": f"http://x/Q{i}", "sl": i + 2} for i in range(120)))
    w, site = ask(
        tmp_path,
        **{"SELECT DISTINCT ?c ?sl": WebError("500"), "Q891723 ; wdt": WebError("500"), "?sl > 1": first}
        | {"P452": rows(COMPANY)},
    )
    assert len(w.companies("RS")) == 1
    assert sum("VALUES ?c" in q for q in site.asked) == 2


def test_too_few_companies(tmp_path):
    w, _ = ask(tmp_path, **{"SELECT DISTINCT ?c ?sl": WebError("500"), "?sl > 1": rows({"c": "x/Q1", "sl": 3})})
    with pytest.raises(WebError, match="too few"):
        w.companies("RS")


TOWNS = rows(
    {"l": "Niš", "pop": 180000, "coord": "Point(21.9 43.3)"},
    {"l": "Nis", "pop": 5, "coord": "Point(1 1)"},
    {"l": "Bor", "pop": 30000},
)


def test_towns_the_largest_of_a_name(tmp_path):
    w, _ = ask(tmp_path, P1082=TOWNS)
    assert [list(p) for p in w.places("RS")] == [["nis", 180000, 43.3, 21.9]]


def test_towns_of_a_large_country_without_the_villages(tmp_path):
    w, _ = ask(tmp_path, **{"?pop >= 0": WebError("500"), "?pop >= 3000": TOWNS})
    assert len(w.places("RS")) == 1


def test_clubs(tmp_path):
    found = rows(
        {"c": "x", "place": "Niš", "coord": "Point(21.9 43.3)", "names": "FK Radnički|Radnicki Nis|FK Radnicki"},
        {"c": "y", "place": "Bor", "names": "Bor"},
    )
    w, _ = ask(tmp_path, Q476028=found)
    assert w.clubs("RS") == [[["fk radnicki", "radnicki nis"], "Niš", 43.3, 21.9]]


def test_sights_with_the_motif_each_gives(tmp_path):
    from flkm.fantasy.tables import table

    kind, sight = next(iter(table("brands")["sights"].items()))
    t = sight["types"].split()[0]
    one = {"x": "x/Q9", "t": f"x/{t}", "xy": "Point(21 43)", "sl": 9, "l": "Old Fort"}
    w, _ = ask(tmp_path, P625=rows(one, one | {"x": "x/Q8", "xy": "nowhere"}))
    assert [list(s) for s in w.sights("RS")] == [["Old Fort", kind, 9, 43.0, 21.0]]


def test_sights_are_asked_a_few_kinds_at_a_time(tmp_path):
    """all the castles, bridges and the rest of a large country are too much for one answer"""
    w, site = ask(tmp_path, P625=rows())
    w.sights("RS")
    kinds = [q.split("VALUES ?t {")[1].split("}")[0].split() for q in site.asked if "P625" in q]
    assert max(map(len, kinds)) == web.SIGHTS
    assert sorted(k for some in kinds for k in some) == sorted({k for some in kinds for k in some})


def test_sights_that_are_too_many_are_asked_in_halves(tmp_path):
    w, site = ask(tmp_path)
    assert w.sights("RS") == []  # each part refused down to two types
    assert len(site.asked) > 30


def test_a_question_too_long_is_not_repeated_where_it_can_be_halved():
    left = [refused(500), refused(500)]

    def open_(request, timeout):
        raise left.pop()

    with pytest.raises(WebError):
        web.fetch("http://x", once=True, opener=open_, sleep=lambda s: None)
    assert len(left) == 1


def test_waters(tmp_path):
    w, _ = ask(tmp_path, P206=rows({"xy": "Point(20 45)", "wl": "Danube", "tl": "river"}, {"wl": "x", "tl": "y"}))
    assert [list(x) for x in w.waters("RS")] == [["Danube", "river", 45.0, 20.0]]


# ---------------------------------------------------------------- one company, one picture


def entity(i, **claims):
    return {"entities": {i: {"claims": claims, "sitelinks": {"a": 1, "b": 2}}}}


def test_a_company_by_name_passing_over_what_is_no_thing(tmp_path):
    logo = [{"mainsnak": {"datavalue": {"value": "Big one.svg"}}}]
    w, _ = ask(
        tmp_path,
        wbsearchentities={"search": [{"id": "Q5"}, {"id": "Q6", "description": "maker of shoes"}]},
        **{"'ids': 'Q5'": entity("Q5"), "'ids': 'Q6'": entity("Q6", P31=[1], P154=logo)},
    )
    assert w.by_name("Big") == {
        "q": "Q6",
        "name": "Big",
        "logo": "Special:FilePath/Big%20one.svg",
        "links": 2,
        "labels": "maker of shoes",
    }


def test_a_company_without_logo_and_an_unknown_one(tmp_path):
    w, _ = ask(tmp_path, wbsearchentities={"search": [{"id": "Q5"}]}, **{"'ids'": entity("Q5", P31=[1])})
    assert w.by_name("Small")["logo"] is None
    w, _ = ask(tmp_path / "b", wbsearchentities={})
    assert w.by_name("None")["q"] is None


def test_a_picture_of_commons(tmp_path):
    w, site = ask(tmp_path, **{"960px-Big_one.svg.png": b"PNG"})
    assert w.picture("http://x/Special:FilePath/big%20one.svg") == b"PNG" == w.picture("File:Big one.svg")
    w, site = ask(tmp_path, **{"960px": WebError("400"), "Small.png": b"small"})
    assert w.picture("Small.png") == b"small" and len(site.asked) == 2
    with pytest.raises(WebError):
        w.picture("Small.svg")


def page(name, title="Alfa", address="http://x/pic.png"):
    return {"title": title, "pageimage": name, "thumbnail": {"source": address}}


def pages(*found, **more):
    return {"query": {"pages": dict(enumerate(found))} | more}


def links(*wikis, title="Alfa"):
    return {"sitelinks": {f"{w}wiki": {"title": title} for w in wikis}}


NOWHERE = {"commons.wikimedia.org": {"query": {}}}


@pytest.mark.parametrize("name", ["Alfa_world_map.svg", "Map_world_alfa.svg", "Alfa-Karte.svg", "Mapa_Alfa.svg"])
def test_a_map_of_the_companys_places_is_not_its_logo(tmp_path, name):
    found = NOWHERE | {"wbgetentities": {"entities": {"Q1": links("en")}}, "en.wikipedia.org": pages(page(name))}
    assert ask(tmp_path, **found)[0].find_logos({"Alfa": "Q1"}) == {"Alfa": None}


def test_logos_looked_for_in_the_companies_wikipedia_pages(tmp_path):
    many = {
        "Q1": links("ceb", "en", "commons", "sr", "zh_yue"),
        "Q2": links("en", "fr", title="beta"),
        "Q3": links("en"),
        "Q4": {},
    }
    known = {"normalized": [{"from": "beta", "to": "Beta"}], "redirects": [{"from": "Beta", "to": "Beta Group"}]}
    found = NOWHERE | {
        "wbgetentities": {"entities": many},
        "en.wikipedia.org": pages(page("Alfa_building.jpg"), page("Beta.svg", "Beta Group", "http://x/beta"), **known),
        "sr.wikipedia.org": pages(page("Alfa_logotip.png"), {"title": "No picture"}),
    }
    w, site = ask(tmp_path, **found)
    asked = {"Alfa": "Q1", "Beta": "Q2", "Alfa Two": "Q3", "Gone": "Q4"}
    want = {"Alfa": "http://x/pic.png", "Beta": "http://x/beta", "Alfa Two": None, "Gone": None}
    assert w.find_logos(asked) == want  # a drawing or a logo at the top of the page; a photograph is none
    tops = [a[:10] for a in site.asked if ".wikipedia." in a and "pageimages" in a]
    assert tops == ["https://en", "https://sr"]
    n = len(site.asked)
    assert w.find_logos(asked) == want and len(site.asked) == n  # kept
    assert w.find_logos({}) == {}


def test_a_logo_looked_for_on_commons_by_its_whole_name(tmp_path):
    names = ("Alfa Foods Cup logo.svg", "Logo Alfa-Foods 2019.png")
    hits = {"query": {"search": [{"title": f"File:{n}"} for n in names]}}
    w, _ = ask(tmp_path, **{"commons.wikimedia.org": hits, "wbgetentities": {"entities": {}}})
    assert w.find_logos({"Alfa Foods d.o.o.": "Q7"}) == {"Alfa Foods d.o.o.": "File:Logo Alfa-Foods 2019.png"}


def pictures_of(title, *files):
    """the files a page shows, wherever they are in it"""
    return {"query": {"pages": {"1": {"title": title, "images": [{"title": f} for f in files]}}}}


def addresses(*files):
    return {"query": {"pages": {f: {"title": f, "imageinfo": [{"thumburl": f"http://x/{f}"}]} for f in files}}}


GULF = links("en", title="Gulf Bank of Trade") | {
    "labels": {"en": {"value": "Gulf Bank of Trade"}, "ar": {"value": "بنك"}},
    "aliases": {"en": [{"value": "GulfTrade"}]},
}


def test_a_picture_the_site_cannot_draw_is_none(tmp_path):
    found = NOWHERE | {
        "wbgetentities": {"entities": {"Q1": GULF}},
        "pageimages": pages(page("Head_office.jpg", "Gulf Bank of Trade")),
        "'images'": pictures_of("Gulf Bank of Trade", "File:GBT logo.svg"),
        "imageinfo": {"query": {"pages": {"1": {"title": "File:GBT logo.svg", "imageinfo": [{"url": "http://x/a"}]}}}},
    }
    assert ask(tmp_path, **found)[0].find_logos({"Gulf Bank of Trade": "Q1"}) == {"Gulf Bank of Trade": None}


@pytest.mark.parametrize(
    "files, want",
    [
        (["File:Commons-logo.svg", "File:GBT Logo.svg"], "File:GBT Logo.svg"),  # its initials
        (["File:Gulftrade logo.png"], "File:Gulftrade logo.png"),  # another name of it
        (["File:GBTLogo.png"], "File:GBTLogo.png"),
        (["File:GBT logo 1990.svg", "File:GBT logo 2015.svg"], "File:GBT logo 2015.svg"),
        (["File:GBT logo 1990.svg", "File:GBT logo.png"], "File:GBT logo.png"),  # no year: the one of now
        (["File:GBT logo.png", "File:GBT logo.svg"], "File:GBT logo.svg"),
        (["File:Gulf Bank of Trade.jpg", "File:Partner logo.svg", "File:Gulf Cup logo.svg", "File:Logo.svg"], None),
    ],
)
def test_a_logo_further_down_the_companys_page(tmp_path, files, want):
    """only a file that has the company's name, another name of it or its initials: a page shows others' logos too"""
    found = NOWHERE | {
        "wbgetentities": {"entities": {"Q1": GULF}},
        "pageimages": pages(page("Head_office.jpg", "Gulf Bank of Trade")),
        "'images'": pictures_of("Gulf Bank of Trade", *files),
        "imageinfo": addresses(*files),
    }
    got = ask(tmp_path, **found)[0].find_logos({"Gulf Bank of Trade": "Q1"})
    assert got == {"Gulf Bank of Trade": want and f"http://x/{want}"}


def test_a_page_whose_pictures_come_in_more_answers(tmp_path):
    first = pictures_of("Gulf Bank of Trade", "File:Head office.jpg") | {"continue": {"imcontinue": "7|x"}}
    found = NOWHERE | {
        "wbgetentities": {"entities": {"Q1": GULF}},
        "imcontinue": pictures_of("Gulf Bank of Trade", "File:GBT logo.svg"),
        "'images'": first,
        "imageinfo": addresses("File:GBT logo.svg"),
        "pageimages": pages(),
    }
    got = ask(tmp_path, **found)[0].find_logos({"Gulf Bank of Trade": "Q1"})
    assert got == {"Gulf Bank of Trade": "http://x/File:GBT logo.svg"}


def test_a_page_that_never_ends_is_left(tmp_path):
    found = NOWHERE | {
        "wbgetentities": {"entities": {"Q1": GULF}},
        "'images'": pictures_of("Gulf Bank of Trade", "File:Head office.jpg") | {"continue": {"imcontinue": "7|x"}},
        "pageimages": pages(),
    }
    w, site = ask(tmp_path, **found)
    assert w.find_logos({"Gulf Bank of Trade": "Q1"}) == {"Gulf Bank of Trade": None}
    assert sum("'images'" in a for a in site.asked) == 10


def test_a_logo_whose_address_does_not_come(tmp_path):
    found = NOWHERE | {
        "wbgetentities": {"entities": {"Q1": GULF}},
        "'images'": pictures_of("Gulf Bank of Trade", "File:GBT logo.svg"),
        ".wikipedia.": pages(),
    }
    got = ask(tmp_path, **found)[0].find_logos({"Gulf Bank of Trade": "Q1"})
    assert got == {"Gulf Bank of Trade": None}


def test_a_logo_on_commons_by_another_name_of_the_company(tmp_path):
    """the initials alone may be another company's: the file's page has to say the whole name"""
    hits = {"query": {"search": [{"title": "File:GBT Cup logo.svg"}, {"title": "File:GBT logo.svg"}]}}
    found = {
        "wbgetentities": {"entities": {"Q1": GULF | {"sitelinks": {}}}},
        'intitle:logo "Gulf Bank of Trade"': hits,
        "commons.wikimedia.org": {"query": {}},
    }
    w, _ = ask(tmp_path, **found)
    assert w.find_logos({"Gulf Bank of Trade": "Q1"}) == {"Gulf Bank of Trade": "File:GBT logo.svg"}


def about(title, says, q="Q1"):
    return {"query": {"pages": {"1": {"title": title, "description": says, "pageprops": {"wikibase_item": q}}}}}


@pytest.mark.parametrize(
    "answer, want",
    [
        (about("Alfa (company)", "Bahraini food company"), "http://x/pic.png"),
        (about("Alfa", "Star in the constellation Orion"), None),  # another thing of that name
        (about("Alfa Holding", "Bahraini company"), None),  # sent to the page of another: its owner
        ({"query": {"pages": {"-1": {"title": "Alfa"}}}}, None),
    ],
)
def test_a_company_that_only_has_a_name(tmp_path, answer, want):
    answer = {
        "query": answer["query"]
        | {"redirects": [{"from": "Alfa", "to": answer["query"]["pages"].copy().popitem()[1]["title"]}]}
    }
    found = NOWHERE | {
        "pageprops": answer,
        "wbgetentities": {"entities": {"Q1": links("en")}},
        "pageimages": pages(page("Alfa.svg")),
    }
    w, site = ask(tmp_path, **found)
    assert w.find_logos({"Alfa": None}) == {"Alfa": want}
    assert not [a for a in site.asked if "commons" in a]  # one word there may be anybody's


def test_a_company_that_only_has_a_long_name_is_looked_for_on_commons(tmp_path):
    hits = {"query": {"search": [{"title": "File:Alfa Foods logo.svg"}]}}
    w, _ = ask(tmp_path, pageprops=pages(), **{"commons.wikimedia.org": hits})
    assert w.find_logos({"Alfa Foods": None}) == {"Alfa Foods": "File:Alfa Foods logo.svg"}


def test_a_logo_not_found_when_less_was_looked_at_is_looked_for_again(tmp_path):
    hits = {"query": {"search": [{"title": "File:Alfa logo.svg"}]}}
    w, _ = ask(tmp_path, wbgetentities={"entities": {}}, **{"commons.wikimedia.org": hits})
    w.cache.mkdir()
    (w.cache / "logo_alfa.json").write_text("null", encoding="utf-8")
    assert w.find_logos({"Alfa": "Q1"}) == {"Alfa": "File:Alfa logo.svg"}


def test_the_web_that_does_not_answer_is_said_once(tmp_path):
    said = []
    w, _ = ask(tmp_path, said)
    assert w.find_logos({"Alfa": "Q1"}) == w.find_logos({"Beta": "Q2"}) == {} and len(said) == 1


def test_logos_that_cannot_be_looked_for_now_are_asked_another_time(tmp_path):
    said = []
    w, _ = ask(tmp_path, said)
    assert w.find_logos({"Alfa": "Q1"}) == {} and "logos" in said[0]
    w, _ = ask(tmp_path, said, wbgetentities={"error": "busy"}, **NOWHERE)
    assert w.find_logos({"Alfa": "Q1"}) == {} and "busy" in said[1]
    w, _ = ask(tmp_path, wbgetentities={"entities": {}}, **NOWHERE)
    assert w.find_logos({"Alfa": "Q1"}) == {"Alfa": None}


def test_commons_too_busy_is_not_a_company_without_a_logo(tmp_path):
    busy = {"error": {"code": "cirrussearch-too-busy-error"}}
    w, site = ask(tmp_path, wbgetentities={"entities": {}}, **{"srsearch": busy, "commons.wikimedia.org": {}})
    slept = []
    w.sleep = slept.append
    assert w.find_logos({"Alfa": "Q1", "Beta": "Q2"}) == {} and slept == [5, 0]  # it is not insisted
    assert set(w.unknown) == {"Alfa", "Beta"} and not w.missed
    assert not (w.cache / "logo_alfa.json").exists()


def test_logos_under_their_usual_names_come_before_the_search(tmp_path):
    """many companies in one question; the drawing before the photograph; also a file that was moved"""
    there = ["File:Alfa Logo.png", "File:Alfa logo.svg", "File:Beta 2020.svg"]
    pages = {str(i): {"title": t} for i, t in enumerate(there)} | {"-1": {"title": "File:Logo Alfa.svg", "missing": ""}}
    moved = [{"from": "File:Logo Beta.svg", "to": "File:Beta 2020.svg"}]
    answer = {"query": {"pages": pages, "redirects": moved}}
    w, site = ask(tmp_path, wbgetentities={"entities": {}}, **{"File:Alfa": answer})
    w.look_ahead({"Alfa": "Q1", "beta S.A.": "Q2"})
    assert w.found == {"Q1": "File:Alfa logo.svg", "Q2": "File:Beta 2020.svg"}
    assert w.find_logos({"Alfa": "Q1"}) == {"Alfa": "File:Alfa logo.svg"}
    assert len([a for a in site.asked if "commons" in a]) == 1


@pytest.mark.parametrize("name", ["Hotel", "ADA"])
def test_the_logo_of_a_name_that_may_be_anybodys_is_not_taken(tmp_path, name):
    page = {"title": f"File:{name} logo.svg"}
    there = {"query": {"search": [page], "pages": {"1": page}}}
    w, _ = ask(tmp_path, wbgetentities={"entities": {}}, **{"commons.wikimedia.org": there})
    assert w.find_logos({name: "Q1"}) == {name: None}


def test_wikipedia_is_asked_once_for_many_companies(tmp_path):
    w, site = ask(tmp_path, wbgetentities={"entities": {}}, **NOWHERE)
    w.cache.mkdir()
    (w.cache / "logo_gama.json").write_text("false", encoding="utf-8")
    many = {"Alfa": "Q1", "Beta": "Q2", "Gama": "Q3", "Nobody": None}
    w.look_ahead(many)
    w.look_ahead(many)
    assert w.find_logos({"Alfa": "Q1"}) == {"Alfa": None} and w.find_logos({"Beta": "Q2"}) == {"Beta": None}
    assert len([a for a in site.asked if "wbgetentities" in a]) == 1 and set(w.ahead) == {"Alfa", "Beta"}


def test_companies_without_a_logo_are_not_asked_for_again(tmp_path):
    """nor another day, with their other names; one that is another company now is"""
    w, _ = ask(tmp_path, **NOWHERE)
    w._on_wikipedia = lambda names: ({}, {"Alfa": ["alfa", "aa"]})
    w.look_ahead({"Alfa": "Q1", "Beta": "Q2"})
    again, site = ask(tmp_path, wbgetentities={"entities": {}}, **NOWHERE)
    again.look_ahead({"Alfa": "Q1", "Beta": "Q2"})
    assert not site.asked and again.ahead == {"Alfa": (None, ["alfa", "aa"]), "Beta": (None, [])}
    other, site = ask(tmp_path, wbgetentities={"entities": {}}, **NOWHERE)
    other.look_ahead({"Alfa": "Q9"})
    assert site.asked


@pytest.mark.parametrize("silent", ["_on_wikipedia", "_by_title"])
def test_a_site_too_busy_to_say_is_asked_again(tmp_path, silent):
    """also when the other one had answered: nothing is kept as missing"""
    w, _ = ask(tmp_path, wbgetentities={"entities": {}}, **NOWHERE)

    def busy(*a):
        raise Unanswered("busy")

    setattr(w, silent, busy)
    w.look_ahead({"Alfa": "Q1"})
    assert not list(tmp_path.rglob("none_*")) and not w.ahead
    again, site = ask(tmp_path, wbgetentities={"entities": {}}, **NOWHERE)
    again.look_ahead({"Alfa": "Q1"})
    assert site.asked and list(tmp_path.rglob("none_alfa.json"))


def test_a_logo_on_wikipedia_is_known_after_the_look_ahead(tmp_path):
    w, _ = ask(tmp_path, **{"commons.wikimedia.org": {}})
    w._on_wikipedia = lambda names: ({"Alfa": "File:Alfa logo.svg"}, {})
    w.look_ahead({"Alfa": "Q1", "Beta": "Q2"})
    again, _ = ask(tmp_path)
    again.look_ahead({"Alfa": "Q1"})  # kept
    assert w.found == again.found == {"Q1": "File:Alfa logo.svg"}


def test_what_is_missed_is_forgotten_when_the_answer_comes(tmp_path):
    answers = [Unanswered("busy"), b"PNG"]

    def get(url, params=None, **more):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    w = Web(tmp_path, get)
    with pytest.raises(Unanswered):
        w._get("http://x", {"a": 1})
    assert list(w.missed.values()) == ["busy"]
    assert w._get("http://x", {"a": 1}) == b"PNG" and not w.missed


@pytest.mark.parametrize("what", ["_best_companies", "_sights"])
def test_a_busy_site_is_not_a_question_too_long(tmp_path, what):
    w, _ = ask(tmp_path)

    def busy(question, **more):
        raise Unanswered("busy")

    w.sparql = busy
    with pytest.raises(Unanswered):
        getattr(w, what)("Q1", *([["Q2", "Q3", "Q4"]] if what == "_sights" else []))


def test_a_look_ahead_without_an_answer_says_nothing(tmp_path):
    said = []
    ask(tmp_path, said)[0].look_ahead({"Alfa": "Q1"})
    assert not said


def test_a_picture_that_is_only_on_a_wikipedia(tmp_path):
    address = "https://thumb.wikimedia.org/wikipedia/en/thumb/1/12/Alfa.svg/960px-Alfa.svg.png"
    w, site = ask(tmp_path, **{address: b"PNG"})
    assert w.picture(address + "?utm_source=en.wikipedia.org") == b"PNG"
    assert site.asked == [f"{address} None"]


def test_names_and_distances():
    assert web.norm("Čačak - Zrinjski 1920") == "cacak zrinjski 1920" and web.slug("!") == "x"
    assert web.km((45.0, 20.0), (45.0, 21.0)) == pytest.approx(78.6, abs=0.5)


def test_the_logos_of_the_companies_already_asked_for(tmp_path):
    w = Web(tmp_path, None)
    assert w.company_logos() == {}
    for iso, rows in {"RS": [{"q": "Q1", "logo": "a.svg"}, {"q": "Q2", "logo": None}], "ML": []}.items():
        (tmp_path / f"companies_{iso}.json").write_text(json.dumps(rows), encoding="utf-8")
    assert w.company_logos() == {"Q1": "a.svg"}


def test_flags_and_the_towns_arms(tmp_path):
    w, _ = ask(tmp_path, **{"wdt:P297": rows({"iso": "RS", "flag": "http://x/Flag.svg"})})
    assert w.flags() == {"RS": "http://x/Flag.svg"}
    found = rows(
        {"l": "Niš", "coord": "Point(21.9 43.3)", "arms": "http://x/Nis.svg"}, {"l": "Bor", "arms": "http://x/Bor.svg"}
    )
    w, _ = ask(tmp_path, **{"wdt:P94": found})
    assert w.arms("RS") == [["nis", 43.3, 21.9, "http://x/Nis.svg"]]


# ---------------------------------------------------------------- answers that come with the app


class Ready:
    def __init__(self, **files):
        self.files = files

    def read(self, name):
        return self.files.get(name.removesuffix(".json"))

    def logo(self, name, q):
        return {("alfa", "Q1"): "File:Alfa logo.svg", ("beta", "Q2"): False}.get((name, q))


def test_a_list_that_comes_with_the_app_is_not_asked(tmp_path):
    w, site = ask(tmp_path)
    w.ready = Ready(companies_RS='[{"q": "Q1", "logo": "a.svg"}]')
    told = []
    w.told = told.append
    assert w.companies("RS")[0]["q"] == "Q1" and w.company_logos() == {"Q1": "a.svg"}
    assert not site.asked and not told
    assert w.optional(w.clubs, "RS") == [] and site.asked  # what does not come with it is asked


def test_a_list_kept_wins_over_the_one_of_the_app(tmp_path):
    w, _ = ask(tmp_path)
    w.ready = Ready(clubs_RS="[1]")
    w.cache.mkdir()
    (w.cache / "clubs_RS.json").write_text("[2]", encoding="utf-8")
    assert w.clubs("RS") == [2]


def test_the_logos_that_come_with_the_app_are_not_looked_for(tmp_path):
    w, site = ask(tmp_path)
    w.ready = Ready()
    w.look_ahead({"Alfa": "Q1", "Beta": "Q2"})
    assert w.found == {"Q1": "File:Alfa logo.svg"}
    assert w.find_logos({"Alfa": "Q1", "Beta": "Q2"}) == {"Alfa": "File:Alfa logo.svg", "Beta": None}
    assert not site.asked


# ---------------------------------------------------------------- more questions at once


def test_lists_are_asked_some_at_a_time(tmp_path):
    now, most, lock = [0], [0], threading.Lock()

    def get(url, params=None, **more):
        with lock:
            now[0] += 1
            most[0] = max(most[0], now[0])
        time.sleep(0.03)
        with lock:
            now[0] -= 1
        return json.dumps(COUNTRIES if "P297" in str(params) else rows()).encode()

    w = Web(tmp_path, get, lambda s: None, lambda s: None)
    w.together(*((kind, iso) for kind in ("clubs", "waters", "sights") for iso in ("RS", "ML")))
    assert 1 < most[0] <= web.TOGETHER
    assert {f.name for f in tmp_path.glob("*_*.json")} == {
        f"{kind}_{iso}.json" for kind in ("clubs", "waters", "sights") for iso in ("RS", "ML")
    }


def test_together_only_what_is_not_known_is_asked(tmp_path):
    w, site = ask(tmp_path)
    w.ready = Ready(clubs_RS="[]")
    w.together(("clubs", "RS"))
    assert not site.asked
    w.together(("waters", "RS"), ("waters", "RS"))  # it fails
    asked = len(site.asked)
    w.together(("waters", "RS"))
    assert asked == 2 == len(site.asked)


def test_together_without_the_web_nothing_is_said(tmp_path):
    said = []
    Web(tmp_path, None, said.append).together(("clubs", "RS"))
    assert not said


def test_together_without_the_countries_nothing_else_is_asked(tmp_path):
    w, site = ask(tmp_path, **{"wdt:P297": WebError("no")})
    w.together(("clubs", "RS"), ("waters", "RS"))
    assert len(site.asked) == 1


def test_a_stop_ends_the_questions_together(tmp_path):
    class Stop(Exception):
        pass

    w, _ = ask(tmp_path, P206=Stop(), P476028=Stop())
    with pytest.raises(Stop):
        w.together(("waters", "RS"), ("clubs", "RS"))
