"""The check of the new kits by Claude (fantasy/check.py): what it is shown and asked, which corrections are
believed and where they are written, what is made again, what is said when it does not answer."""

import json

import pytest
from fake_claude import PATH, FakeClaude, use_fake_claude
from PIL import Image

from flkm import claude_run
from flkm.fantasy import check, tables, workshop
from flkm.fantasy.check import Checked, Stop
from flkm.fantasy.job import Look, Made, Step


def team_of(team_id, **more) -> dict:
    info = {"iso": "RS", "sponsor": {"name": "Beogradska pivara", "q": "Q1", "from": "town", "kind": "drinks"}}
    info["back_sponsor"] = {"name": "Radio Televizija Srbije", "q": "Q2", "from": "country", "kind": "media"}
    info["sleeve_sponsor"] = {"name": "Corner Bar", "q": None, "from": "shop", "kind": "food"}
    team = {"id": team_id, "name": f"Team {team_id}", "todo": ["p1", "g1"], "brand_info": info}
    team["colours"] = {"primary": "#aa0000", "secondary": "#ffffff", "accent": "#000000"}
    team["sponsor"] = {"logo": "wd_pivara", "mode": "mono"}
    team["back_sponsor"] = {"text": "RADIO TELEVIZIJA SRBIJE", "font": "arial.ttf"}
    team["sleeve_sponsor"] = {"logo": "shop_corner_bar", "mode": "mono"}
    return team | more


@pytest.fixture
def made(tmp_path):
    def kits(team_id, whole=True, **more):
        country = tmp_path / "data" / ("fantasy" if whole else "coherent") / "Serbia"
        out = country / "out" / str(team_id)
        out.mkdir(parents=True, exist_ok=True)
        for s in ("p1", "g1"):
            Image.new("RGB", (2048, 2048), "navy").save(out / f"{s}.png")
        look = Look(team_id, f"Team {team_id}", "First League", "Serbia", folder=tmp_path)
        return Made(look, country, team_of(team_id, **more), tmp_path / "built", ("p1", "g1"), whole)

    yield kits
    tables.use_own(None)


@pytest.fixture
def checking(made, tmp_path, monkeypatch):
    """a check with a fake Claude: answers, one for each run"""

    def run(ids, *answers, stop=None, more=None, **claude):
        left = list(answers)
        fake = FakeClaude(answer=lambda prompt, folder: left.pop(0), **claude)
        use_fake_claude(monkeypatch, fake)
        stop = stop or Stop()
        said, again = [], []

        def ask(task, folder):
            return claude_run.run_task(PATH, task, folder, cancel=stop.claude)

        def make_again(looks):
            again.append([look.id for look in looks])
            return {look.id: made(look.id, new=True) for look in looks}

        work = check.Check(tmp_path / "data", ask, make_again, said.append, stop, "opus")
        out = work.run({i: made(i, **(more or {}).get(i, {})) for i in ids})
        return out, said, again, fake

    return run


def answer(**teams) -> str:
    return json.dumps({k[1:]: v for k, v in teams.items()})


RIGHT = {"problems": [], "fixes": []}


def ended(said) -> dict:
    return {e.id: (e.state, e.text, e.notes) for e in said if isinstance(e, Checked)}


def own(tmp_path) -> dict:
    return json.loads((tmp_path / "data" / "corrections.json").read_text(encoding="utf-8"))


def test_what_claude_is_shown_and_asked(checking, tmp_path):
    out, said, again, fake = checking([1, 2], answer(t1=RIGHT, t2={"problems": ["a torn sleeve"], "fixes": []}))
    (run,) = fake.runs
    assert run["tools"] == ["Read"] and run["model"].startswith("claude-opus")
    for text in (
        "1.png: team 1, Team 1 (First League, Serbia); kits p1, g1",
        "colours: primary #aa0000",
        "sponsor (chest): Beogradska pivara, logo in one colour",
        'back_sponsor (back, under the number): Radio Televizija Srbije, in letters: "RADIO TELEVIZIJA SRBIJE"',
        "no_logo",
    ):
        assert text in run["prompt"]
    with Image.open(tmp_path / "data" / "check" / "1.png") as im:
        assert im.width > 300 and im.height > 500
    assert ended(said) == {1: ("right", "", ()), 2: ("noted", "", ("a torn sleeve",))}
    assert said[0] == Step("Claude looks at the kits: 1-2 of 2 teams") and said[1] == Checked(1, "checking")
    assert set(out) == {1, 2} and again == [] and not (tmp_path / "data" / "corrections.json").exists()


def test_the_teams_corrected_are_made_again_and_looked_at_once_more(checking, tmp_path):
    fixes = [{"fix": "in_colour", "mark": "sponsor"}, {"fix": "names", "mark": "back_sponsor", "name": "RTS"}]
    first = answer(t1={"problems": ["a red disc"], "fixes": fixes}, t2=RIGHT)
    other = {"sponsor": {"logo": "wd_x", "mode": "mono"}, "back_sponsor": {"logo": "wd_rts", "mode": "mono"}}
    second = answer(t1={"problems": ["pale"], "fixes": fixes})
    out, said, again, fake = checking([1, 2], first, second, more={2: other})
    assert again == [[1]] and out[1].team["new"] and "new" not in out[2].team
    assert own(tmp_path) == {
        "in_colour": {"wd_pivara": "seen by Claude"},
        "names": {"Radio Televizija Srbije": "RTS"},
    }
    assert tables.table("corrections")["names"]["Radio Televizija Srbije"] == "RTS"
    what = "logo wd_pivara in its colours, Radio Televizija Srbije is RTS"
    assert ended(said) == {1: ("corrected", what, ("pale",)), 2: ("right", "", ())}  # no third look
    assert len(fake.runs) == 2 and "corrected already" in fake.runs[1]["prompt"]


@pytest.mark.parametrize("kind", ["no_logo", "in_colour", "no_sponsor", "names"])
def test_a_correction_holds_for_the_other_teams_of_the_run(checking, kind):
    """a logo, a company or a name corrected on a team: those with the same one are made again too"""
    mark = "back_sponsor" if kind == "names" else "sponsor"
    first = answer(t1={"problems": ["x"], "fixes": [{"fix": kind, "mark": mark, "name": "RTS"}]}, t2=RIGHT)
    out, said, again, _ = checking([1, 2], first, answer(t1=RIGHT, t2=RIGHT))
    assert again == [[1, 2]]
    assert ended(said)[2][:2] == ("corrected", "a logo or a sponsor corrected on another team")


def test_the_colours_are_of_a_team_only(checking):
    first = answer(t1={"problems": ["x"], "fixes": [{"fix": "colours", "primary": "#00aa00"}]}, t2=RIGHT)
    _, said, again, _ = checking([1, 2], first, answer(t1=RIGHT))
    assert again == [[1]] and ended(said)[1][1] == "the club's colours"


def test_corrected_and_not_looked_at_again(checking):
    first = answer(t1={"problems": ["x"], "fixes": [{"fix": "no_logo", "mark": "sponsor"}]})
    out, said, _, _ = checking([1], first, "I cannot say")
    state, text, _ = ended(said)[1]
    assert state == "not checked" and text.startswith("corrected, not checked again: Claude did not say")
    assert out[1].team["new"]


def test_a_correction_refused_is_said(checking):
    out, said, again, _ = checking([1], answer(t1={"problems": [], "fixes": [{"fix": "repaint"}]}))
    assert ended(said)[1] == ("noted", "", ("correction refused, repaint: not a correction it can make",))
    assert again == []


def test_teams_are_looked_at_some_at_a_time(checking, monkeypatch):
    monkeypatch.setattr(check, "TOGETHER", 2)
    _, said, _, fake = checking([1, 2, 3], answer(t1=RIGHT, t2=RIGHT), answer(t3=RIGHT))
    assert len(fake.runs) == 2 == check.runs(3) and {e[0] for e in ended(said).values()} == {"right"}
    assert Step("Claude looks at the kits: 3-3 of 3 teams") in said


def test_when_a_limit_is_reached_the_kits_stay(checking, monkeypatch):
    monkeypatch.setattr(check, "TOGETHER", 1)
    out, said, again, fake = checking([1, 2], limit_reached=True)
    assert len(fake.runs) == 1  # not asked again for the others
    assert all(state == "not checked" and "usage limit" in text for state, text, _ in ended(said).values())
    assert set(out) == {1, 2} and again == []


def test_cancelled(checking, monkeypatch):
    stop = Stop()
    stop.set()
    _, said, _, fake = checking([1], stop=stop)
    assert fake.runs == [] and ended(said)[1][:2] == ("not checked", "cancelled")

    late = Stop()
    real = check.picture

    def cancelled_meanwhile(*args):
        late.set()
        return real(*args)

    monkeypatch.setattr(check, "picture", cancelled_meanwhile)
    _, said, _, fake = checking([1], stop=late)
    assert fake.runs == [] and ended(said)[1][:2] == ("not checked", "cancelled")


def test_kits_like_the_real_ones_are_only_looked_at(made, tmp_path):
    m = made(1, whole=False)
    text = check.task([(m, tmp_path / "1.png")], "sonnet").prompt
    assert "colours: primary" not in text and "Beogradska" not in text
    assert check.correction(m, {"fix": "no_logo", "mark": "sponsor"}) == (
        "no_logo: these kits follow the team's real shirts"
    )
    assert check.picture(m, tmp_path, tmp_path / "x" / "1.png").is_file()


@pytest.mark.parametrize(
    "fix, entry",
    [
        ({"fix": "no_logo", "mark": "sponsor"}, ("no_logo", "wd_pivara", "seen by Claude")),
        ({"fix": "no_sponsor", "mark": "sponsor"}, ("no_sponsor", "RS", "Beogradska pivara")),
        ({"fix": "names", "mark": "back_sponsor", "name": " RTS "}, ("names", "Radio Televizija Srbije", "RTS")),
        (
            {"fix": "colours", "primary": "#00AA00", "accent": "green"},
            ("teams", "1", {"colours": {"primary": "#00aa00", "secondary": "#ffffff", "accent": "#000000"}}),
        ),
    ],
)
def test_corrections_believed(made, fix, entry):
    assert check.correction(made(1), fix) == entry


@pytest.mark.parametrize(
    "fix, why",
    [
        ({"fix": "no_logo", "mark": "maker"}, "no such mark"),
        ({"fix": "no_logo", "mark": ["sponsor"]}, "no such mark"),
        ({"fix": "no_logo", "mark": "back_sponsor"}, "no logo of its own"),  # it is in letters
        ({"fix": "in_colour", "mark": "sleeve_sponsor"}, "no logo of its own"),  # a shop: drawn by the generator
        ({"fix": "no_sponsor", "mark": "sleeve_sponsor"}, "not in a country's list"),
        ({"fix": "names", "mark": "sponsor", "name": "BIP"}, "BIP for"),  # a logo says its own name
        ({"fix": "names", "mark": "back_sponsor", "name": "Coca-Cola"}, "Coca-Cola for"),  # an invented one
        ({"fix": "names", "mark": "back_sponsor", "name": "-"}, "- for"),
        ({"fix": "names", "mark": "back_sponsor", "name": 7}, "7 for"),
        ({"fix": "names", "mark": "back_sponsor", "name": "Radio Televizija Srbije a"}, "for Radio"),
        ({"fix": "names", "mark": "back_sponsor", "name": "RADIO TELEVIZIJA SRBIJE"}, "there already"),
        ({"fix": "colours", "primary": "#AA0000"}, "none that is another"),
        ({"fix": "colours", "primary": "red"}, "none that is another"),
    ],
)
def test_corrections_refused(made, fix, why):
    assert why in check.correction(made(1), fix)


def test_a_logo_with_its_colours_already(made):
    m = made(1, sponsor={"logo": "wd_pivara", "mode": "color"})
    assert "its colours already" in check.correction(m, {"fix": "in_colour", "mark": "sponsor"})
    assert "logo in its colours" in check.task([(m, m.pictures)], "sonnet").prompt


def test_answers_that_say_nothing(made):
    assert check.verdicts("no JSON", [1]) == {} and check.verdicts('[1] {"9": {}}', [1]) == {}
    said = check.verdicts('{"1": {"problems": "x", "fixes": ["y"]}, "2": "right"}', [1, 2])
    assert list(said) == [1] and said[1] == check.Verdict([], [])


def test_written_beside_the_corrections_there(made, tmp_path):
    data = tmp_path / "data"
    first = {"names": {"A": "B"}, "teams": {"1": {"maker": {"text": "X"}}}}
    workshop.write(data / "corrections.json", first)
    app = tables._read("corrections")["no_sponsor"]["IT"]
    colours = {"colours": {"primary": "#000000"}}
    check.write(data, [("teams", "1", colours), ("no_sponsor", "IT", "Ufficio"), ("teams", "2", colours)])
    assert own(tmp_path) == {
        "names": {"A": "B"},
        "teams": {"1": {"maker": {"text": "X"}} | colours, "2": colours},
        "no_sponsor": {"IT": [*app, "Ufficio"]},  # the app's stay: the user's take their place
    }


def test_the_estimate_before_a_run():
    task = check.about(1)
    assert task.what == "Look at the new kits of 1 team, and correct them" and task.tokens > 0
    assert "7 teams, in 2 runs" in check.about(7).what


def test_a_sponsor_of_the_users_folder_is_not_taken_away(made):
    m = made(1)
    m.team["brand_info"]["sponsor"] = {"name": "Elixir", "q": None, "from": "folder", "kind": "folder"}
    for fix in ("no_logo", "no_sponsor"):
        assert "Elixir is of the user's own" in check.correction(m, {"fix": fix, "mark": "sponsor"})
    assert check.correction(m, {"fix": "in_colour", "mark": "sponsor"})[0] == "in_colour"
