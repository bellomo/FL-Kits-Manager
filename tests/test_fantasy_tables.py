import json

import pytest

from flkm.fantasy import FantasyError, tables


@pytest.fixture(autouse=True)
def only_the_apps():
    yield
    tables.use_own(None)


def test_the_users_corrections_are_added_and_win(tmp_path):
    app = tables.table("corrections")
    old = next(iter(app["names"]))
    mine = {"names": {old: "MINE"}, "coherent": {"1": {"none": 1}}}
    (tmp_path / "corrections.json").write_text(json.dumps(mine), encoding="utf-8")
    tables.use_own(tmp_path)
    now = tables.table("corrections")
    assert now["names"][old] == "MINE" and len(now["names"]) == len(app["names"])
    assert now["coherent"]["1"] == {"none": 1} and now["no_sponsor"] == app["no_sponsor"]
    tables.use_own(tmp_path / "nothing there")
    assert tables.table("corrections") == app


@pytest.mark.parametrize("text", ["{", '{"nmaes": {}}', "[1]", '{"names": 5}'])
def test_a_wrong_file_is_said(tmp_path, text):
    (tmp_path / "corrections.json").write_text(text, encoding="utf-8")
    with pytest.raises(FantasyError, match="corrections.json"):
        tables.use_own(tmp_path)


def test_regions():
    assert tables.region_of()["RS"] == "balkans"
