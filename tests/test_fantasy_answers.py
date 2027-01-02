"""The answers that come with the app: Wikidata's lists and where the logos found are, packed from a folder of kept
answers"""

import json
import zipfile

import pytest

from flkm.fantasy import answers
from flkm.fantasy.tables import DATA, region_of


def company(q, name, logo=None):
    return {"q": q, "name": name, "logo": logo, "emp": None, "coord": None, "links": 1, "labels": "|"}


@pytest.fixture
def cache(tmp_path):
    folder = tmp_path / "kept"
    folder.mkdir()

    def put(name, data):
        (folder / name).write_text(json.dumps(data), encoding="utf-8")

    put("countries.json", {"RS": {"q": "Q403", "name": "Serbia", "alts": []}})
    put(
        "companies_RS.json", [company("Q1", "Alfa"), company("Q2", "Beta"), company("Q3", "Gama"), company("Q4", "Dué")]
    )
    put("companies_ML.json", [company("Q9", "Gama")])
    put("name_alfa.json", {"q": "Q1", "logo": None})
    put("logo_alfa.json", "https://upload.wikimedia.org/wikipedia/en/a/Alfa.png?utm_source=x")
    put("logo_beta.json", False)
    put("logo_gama.json", "File:Gama logo.svg")
    put("logo_due.json", None)
    put("logo_stranger.json", "File:Stranger logo.svg")
    put("test_this.json", [1])
    put("out.json", [1])
    return folder


def test_what_is_packed(cache, tmp_path):
    ready = answers.Ready(answers.pack(cache, tmp_path / "answers.zip"))
    assert json.loads(ready.read("countries.json"))["RS"]["name"] == "Serbia"
    assert json.loads(ready.read("name_alfa.json"))["q"] == "Q1"
    assert ready.read("companies_FJ.json") is None is ready.read("test_this.json") is ready.read("logo_alfa.json")


def test_a_logo_is_known_only_of_that_company(cache, tmp_path):
    """two companies of the same name: nobody knows whose the logo is; one of no list: neither"""
    ready = answers.Ready(answers.pack(cache, tmp_path / "answers.zip"))
    assert ready.logo("alfa", "Q1") == "https://upload.wikimedia.org/wikipedia/en/a/Alfa.png"
    assert ready.logo("beta", "Q2") is False  # looked for: it has none
    assert ready.logo("alfa", "Q5") is None is ready.logo("alfa", None)
    assert [ready.logo(n, q) for n, q in (("gama", "Q3"), ("due", "Q4"), ("stranger", None))] == [None] * 3


def test_the_app_without_the_file_or_with_it(cache, monkeypatch, tmp_path):
    assert answers.ready() is None
    monkeypatch.setattr(answers, "SHIPPED", answers.pack(cache, tmp_path / "answers.zip"))
    assert answers.ready().read("countries.json")


def test_the_same_answers_give_the_same_file(cache, tmp_path):
    one, two = (answers.pack(cache, tmp_path / n).read_bytes() for n in ("one.zip", "two.zip"))
    assert one == two


def test_the_companies_of_every_country_come_with_the_app():
    with zipfile.ZipFile(DATA / "answers.zip") as file:
        names = set(file.namelist())
        assert {f"companies_{iso}.json" for iso in region_of()} <= names
        assert {n.split("_")[0] for n in names} <= {*answers.KINDS, "countries.json", "flags.json", "logos.json"}
