"""The check of kits made from photos by Claude: the values it may change, its answer read, the corrections applied,
and the check of one kit or of a team's kits made before, on the fake Claude Code."""

import json

import pytest
from PIL import Image

from conftest import shirt_photo
from fake_claude import FakeClaude
from flkm import claude_kits as ck
from flkm import claude_run
from flkm.catalog import Team
from flkm.claude_run import Cancel, Cancelled
from flkm.game.files import GameFiles
from flkm.photokit import PhotoKitError
from flkm.photokit import team as photo_team

TEAM = Team(186, "Bologna", "BOL", "Serie A", "Italy", "UEFA")
NOWHERE = Team(1, "Test FC", "TFC", None, None, None)
RUN_TASK = claude_run.run_task  # the real one: conftest's no_claude replaces it
CREST_COLOUR = (0, 160, 80, 255)


# --- check and corrections -------------------------------------------------------------------------------------------

KIT = {
    "body": "#c81e28",
    "sleeve": "#c81e28",
    "shorts": "#141414",
    "crest_pos": {"from": "logos/home_1_c05.png", "tx": 0.7, "tw": 0.15, "cy": 0.2},
    "chest_logos": [{"file": "logos/home_1_c01.png", "tx": 0.5}, {"tx": 0.1}],
    "back_logos": [{"file": "logos/back_home_1_c02.png"}],
    "_draft": {"sources": []},
}


def test_the_values_a_check_may_change():
    assert ck.editable(KIT) == {
        "body": "#c81e28",
        "sleeve": "#c81e28",
        "shorts": "#141414",
        "crest_pos": {"tx": 0.7, "tw": 0.15, "cy": 0.2},
        "chest_logos": ["logos/home_1_c01.png"],
        "back_logos": ["logos/back_home_1_c02.png"],
    }


def test_check_task():
    task = ck.check_task(TEAM, {"home": KIT}, "opus")
    assert task.model == "opus" and task.tools == ("Read",) and task.kind == "kit check"
    assert '- home: {"body": "#c81e28"' in task.prompt and 'Put in "changes"' in task.prompt
    assert task.what == "Check the kits made for Bologna and correct them"
    again = ck.check_task(TEAM, {"home": KIT}, "sonnet", fix=False)
    assert "corrected already" in again.prompt and again.what == "Check the kits made for Bologna"


def test_verdicts():
    answer = (
        'Here: {"home": {"ok": true, "problems": [], "changes": {}}, "away": {"ok": true, "problems": ["  ", '
        '"the sleeves are white"], "changes": []}, "gk": "fine"}'
    )
    said = ck.verdicts(answer, ["home", "away", "gk", "third"])
    assert said == {
        "home": ck.Verdict(True, [], {}),
        "away": ck.Verdict(False, ["the sleeves are white"], {}),
    }
    assert ck.verdicts('[1] {"other": 1}', ["home"]) == {}


def test_apply_changes():
    kit = json.loads(json.dumps(KIT))
    done, refused = ck.apply_changes(
        kit,
        {
            "body": "#FFFFFF",
            "sleeve": "#c81e28",  # the same: nothing to do
            "shorts": "black",
            "crest_pos": {"tx": 0.5, "tw": 0.15, "cy": 2, "x": 1, "from": "x"},
            "maker_logo": {"tx": 0.5},
            "maker_pos": "left",
            "remove_logos": ["logos/back_home_1_c02.png", "logos/nope.png"],
            "body_pattern": "stripes",
        },
    )
    assert done == ["body #ffffff", "crest_pos.tx 0.5", "removed logos/back_home_1_c02.png"]
    assert refused == [
        "shorts: 'black' is not a colour",
        "crest_pos.cy: 2",
        "crest_pos.x: 1",
        "crest_pos.from: 'x'",
        "maker_logo: not on this kit",
        "maker_pos: not on this kit",
        "remove_logos: logos/nope.png is not on this kit",
        "body_pattern: cannot be changed",
    ]
    assert kit["body"] == "#ffffff" and kit["crest_pos"]["tx"] == 0.5 and kit["back_logos"] == []
    assert ck.apply_changes(kit, {"crest_pos": {"tw": True}}) == ([], ["crest_pos.tw: True"])


def test_previews(tmp_path):
    Image.new("RGBA", (2048, 2048), (200, 30, 40, 255)).save(tmp_path / "home.png")
    (tmp_path / "check").mkdir()
    (tmp_path / "check" / "old.png").write_bytes(b"x")
    ck.previews(tmp_path, ["home"])
    assert sorted(p.name for p in (tmp_path / "check").iterdir()) == ["home_mannequin.png", "home_texture.png"]
    assert Image.open(tmp_path / "check" / "home_texture.png").size == (1024, 1024)


def test_the_check_says_where_the_club_is():
    assert "football club Bologna (Serie A, Italy). In" in ck.check_task(TEAM, {}, "opus").prompt
    assert "football club Test FC. In" in ck.check_task(NOWHERE, {}, "opus").prompt


def test_json_in_a_code_block_first():
    answer = 'Not this {"home": 1} but\n```json\n{"home": 2}\n```\n```\n{broken}\n```'
    assert list(ck.json_values(answer))[:2] == [{"home": 2}, {"home": 1}]


# --- a check of kits made before -------------------------------------------------------------------------------------


@pytest.fixture
def fake_game(game):
    """a fake game whose livecpk has the crest of team 186"""
    (game / "SiderAddons" / "sider.ini").write_text('cpk.root = ".\\livecpk\\_World"\n', encoding="utf-8")
    flag = game / "SiderAddons" / "livecpk" / "_World" / "common" / "render" / "symbol" / "flag"
    flag.mkdir(parents=True)
    Image.new("RGBA", (512, 512), CREST_COLOUR).save(flag / "e_000186_r_ll.png")
    (game / "Data").mkdir()
    return GameFiles(game)


def made(fake_game, tmp_path):
    """the home and away kits of Bologna made from photos (as Kits from photos makes them), in their work folder"""
    photos = tmp_path / "photos"
    photos.mkdir()
    chosen = {}
    for kit, colour in (("home", (200, 30, 40)), ("away", (240, 240, 240))):
        shirt_photo(size=600, body=colour).save(photos / f"{kit}.png")
        chosen[(kit, "shirt")] = photos / f"{kit}.png"
    work = tmp_path / "work"
    photo_team.copy_photos(photo_team.chosen_to_photos(chosen), work)
    photo_team.make_team(fake_game, TEAM.id, work, tmp_path / "makers", method="drawn")
    return work


def context(tmp_path, fake, check_model="opus"):
    steps = []
    cancel = Cancel()

    def run(task, folder):
        return RUN_TASK("c", task, folder, popen=fake.popen, cancel=cancel)

    ctx = ck.Context(
        makers=tmp_path / "makers",
        run=run,
        step=lambda n, text: steps.append((n, text)),
        cancel=cancel,
        check_model=check_model,
    )
    return ctx, steps


def answers(check, again="{}"):
    """what the fake Claude answers to the check and to the check of its corrections"""
    return lambda prompt, folder: again if "corrected already" in prompt else check


def test_the_kits_made_from_photos(fake_game, tmp_path):
    work = made(fake_game, tmp_path)
    assert ck.made_kits(work) == ["home", "away"]
    (work / "away.png").unlink()
    assert ck.made_kits(work) == ["home"]  # its texture is gone
    assert ck.made_kits(tmp_path / "nowhere") == []
    t = json.loads((work / "team.json").read_text(encoding="utf-8"))
    (work / "team.json").write_text(json.dumps({**t, "method": "mapping"}), encoding="utf-8")
    assert ck.made_kits(work) == []  # made by the pixel mapping: Claude does not check them
    (work / "team.json").write_text("[]", encoding="utf-8")
    assert ck.made_kits(work) == []


def test_a_team_checked_and_corrected(fake_game, tmp_path):
    work = made(fake_game, tmp_path)
    check = json.dumps(
        {
            "home": {"ok": False, "problems": ["the sleeves are white"], "changes": {"sleeve": "#ffffff"}},
            "away": {"ok": False, "problems": ["a pinstripe pattern"], "changes": {"pattern": "pinstripes"}},
        }
    )
    fake = FakeClaude(answer=answers(check, '{"home": {"ok": false, "problems": ["the collar is yellow"]}}'))
    ctx, steps = context(tmp_path, fake)
    result = ck.check_made(TEAM, work, ctx)
    assert steps == list(enumerate(ck.CHECK_STEPS, 1))
    assert sorted(result.textures) == ["p1", "p2"]
    assert "home: corrected by Claude (sleeve #ffffff)" in result.notes
    assert "home: still the collar is yellow" in result.notes
    assert "away: correction refused, pattern: cannot be changed" in result.notes
    assert "away: a pinstripe pattern" in result.notes
    team_json = json.loads((work / "team.json").read_text(encoding="utf-8"))
    assert team_json["kits"]["home"]["sleeve"] == "#ffffff"
    assert [r["model"] for r in fake.runs] == ["claude-opus-5-5"] * 2
    assert fake.runs[0]["cwd"] == work and fake.runs[0]["tools"] == ["Read"]
    assert (work / "check" / "home_mannequin.png").is_file()


def test_a_check_without_corrections_or_without_an_answer(fake_game, tmp_path):
    work = made(fake_game, tmp_path)
    fake = FakeClaude(answer=answers('{"home": {"ok": true, "problems": [], "changes": {}}}'))
    ctx, steps = context(tmp_path, fake, "sonnet")
    result = ck.check_made(TEAM, work, ctx)
    assert result.notes == ["away: Claude did not say whether it is right"] and len(fake.runs) == 1
    assert fake.runs[0]["model"] == "claude-sonnet-5-5"
    assert steps == [(1, ck.CHECK_STEPS[0])]  # nothing corrected: no second check


def test_check_one_kit(fake_game, tmp_path):
    work = made(fake_game, tmp_path)
    fake = FakeClaude(answer=answers('{"away": {"ok": false, "problems": [], "changes": {"body": "#000000"}}}'))
    ctx, steps = context(tmp_path, fake, "sonnet")
    result = ck.check_made(TEAM, work, ctx, "away")
    assert list(result.textures) == ["p2"] and result.notes == ["away: corrected by Claude (body #000000)"]
    assert steps == [(1, ck.CHECK_STEPS[0]), (2, ck.CHECK_STEPS[1])]
    assert "- away: " in fake.runs[0]["prompt"] and "- home: " not in fake.runs[0]["prompt"]
    with pytest.raises(PhotoKitError, match="the goalkeeper kit of Bologna was not made from photos"):
        ck.check_made(TEAM, work, ctx, "gk")
    with pytest.raises(PhotoKitError, match="no kit of Bologna was not made from photos"):
        ck.check_made(TEAM, tmp_path / "nowhere", ctx)


def test_cancel_before_the_second_check(fake_game, tmp_path):
    work = made(fake_game, tmp_path)
    fake = FakeClaude(answer=answers('{"home": {"ok": false, "changes": {"body": "#000000"}}}'))
    ctx, steps = context(tmp_path, fake)
    ctx.step = lambda n, text: steps.append(n) or (n == 2 and ctx.cancel.cancel())
    with pytest.raises(Cancelled):
        ck.check_made(TEAM, work, ctx)
    assert steps == [1, 2] and len(fake.runs) == 1  # the corrections were not checked
