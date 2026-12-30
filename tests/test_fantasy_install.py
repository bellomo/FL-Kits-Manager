from pathlib import Path

import pytest

from flkm.fantasy import FantasyError, install
from flkm.game import kitmap

APP, APP_END = kitmap._BEGIN, kitmap._END
MAP = (
    '1, "Real\\One"\r\n2, "Real\\Two" # note\r\n3, "Real\\Three"\r\n'
    f'{APP}\r\n3, "FLKitsManager\\Three"\r\n{APP_END}\r\n'
)


@pytest.fixture
def file(tmp_path):
    f = tmp_path / "kits" / "map.txt"
    f.parent.mkdir()
    f.write_bytes(b"\xef\xbb\xbf" + MAP.encode())
    return f


def folder_of(file, team):
    return kitmap.load(file).entries[team].folder


def built(tmp_path, team, text="KitFile=a"):
    d = tmp_path / "built" / str(team)
    (d / "p1").mkdir(parents=True, exist_ok=True)
    (d / "p1" / "config.txt").write_text(text)
    return team, d, Path("Land") / "League" / f"T{team}", "note"


def closed():
    return False


def test_installed_and_back_as_it_was(file, tmp_path):
    before = file.read_bytes()
    backup = install.install(file, [built(tmp_path, 1), built(tmp_path, 3)], running=closed)
    assert backup.read_bytes() == before and file.read_bytes().startswith(b"\xef\xbb\xbf")
    assert folder_of(file, 1) == "FantasyKits\\Land\\League\\T1"
    assert folder_of(file, 3) == "FantasyKits\\Land\\League\\T3"  # wins over the app's own line
    assert folder_of(file, 2) == "Real\\Two"
    assert (file.parent / "FantasyKits" / "Land" / "League" / "T1" / "p1" / "config.txt").is_file()
    assert (file.parent / "FantasyKits" / install.MARK).read_text(encoding="utf-8") == install.NOTICE
    assert install.base_map(file).entries[3].folder == "FLKitsManager\\Three"
    assert install.undo(file, {3}, running=closed) and folder_of(file, 3) == "FLKitsManager\\Three"
    assert install.undo(file, running=closed) and file.read_bytes() == before
    assert install.undo(file, running=closed) is None


def test_installing_again_changes_only_what_is_new(file, tmp_path):
    install.install(file, [built(tmp_path, 1), built(tmp_path, 2)], running=closed)
    text = file.read_bytes()
    install.install(file, [built(tmp_path, 2, "KitFile=b")], running=closed)
    assert folder_of(file, 1).startswith("FantasyKits") and folder_of(file, 2).startswith("FantasyKits")
    assert file.read_bytes().count(b"\r\n") == text.count(b"\r\n")
    kit = file.parent / "FantasyKits" / "Land" / "League" / "T2" / "p1" / "config.txt"
    assert kit.read_text() == "KitFile=b"
    assert install.install(file, [built(tmp_path, 2)], running=closed) is None  # the map is as it must be


def test_after_the_app_deployed_again_its_block_goes_last(file, tmp_path):
    text = kitmap.with_app_block(file.read_bytes().decode("utf-8-sig"), [(3, "Three"), (2, "Two")])
    file.write_bytes(text.encode())
    install.install(file, [built(tmp_path, 3), built(tmp_path, 2)], running=closed)
    file.write_bytes(kitmap.with_app_block(file.read_bytes().decode("utf-8-sig"), [(3, "Three"), (2, "Two")]).encode())
    assert folder_of(file, 3) == "FLKitsManager\\Three" == folder_of(file, 2).replace("Two", "Three")
    install.install(file, [built(tmp_path, 3)], running=closed)  # one of the two: both are back
    assert folder_of(file, 3).startswith("FantasyKits") and folder_of(file, 2).startswith("FantasyKits")


def test_a_dry_run_and_a_running_game_write_nothing(file, tmp_path):
    before = file.read_bytes()
    assert install.install(file, [built(tmp_path, 1)], dry=True) is None
    for state in (True, None):
        with pytest.raises(FantasyError, match="close it"):
            install.install(file, [built(tmp_path, 1)], running=lambda: state)
    assert file.read_bytes() == before and [p.name for p in file.parent.iterdir()] == ["map.txt"]


def test_the_notice_says_the_kits_are_invented_whose_the_logos_are_and_that_they_stay_free():
    for said in ("NOT REAL", "invented", "respective owners", "never for sale", install.TERMS_URL):
        assert said in install.NOTICE
    terms = Path(__file__).resolve().parents[1] / install.TERMS_URL.rsplit("/", 1)[-1]
    assert terms.is_file()


def test_a_map_without_the_apps_block(tmp_path):
    lines = install.with_teams(['1, "A"', '2, "B"'], {2: (Path("X"), "n"), 5: (Path("Y"), "new")})
    got = kitmap.parse("\n".join(lines)).entries
    assert got[2].folder == "FantasyKits\\X" and got[5].folder == "FantasyKits\\Y" and got[1].folder == "A"


def test_a_broken_block_is_not_touched():
    begin = install.BLOCKS[0][0]
    with pytest.raises(FantasyError, match="missing"):
        install.without([begin, "1, 'x'"])


def test_a_line_that_would_win_is_refused():
    begin, end = install.BLOCKS[0]
    lines = [begin, '9, "Z"', end, '1, "Other"', APP, APP_END]
    with pytest.raises(FantasyError, match="another line wins"):
        install.with_teams(lines, {1: (Path("X"), "n")})


def test_the_other_teams_never_change(monkeypatch):
    real = install.without
    monkeypatch.setattr(install, "without", lambda lines, ids=None: [x for x in real(lines, ids) if "2," not in x])
    with pytest.raises(FantasyError, match="other teams"):
        install.with_teams(['2, "B"', ""], {1: (Path("X"), "n")})


def test_which_kits_of_a_folder_are_invented(tmp_path):
    for s in ("p1", "p3", "g1", "other"):
        (tmp_path / s).mkdir()
    (tmp_path / "p3" / install.MARK).write_text("")

    def found(line):
        return install.fantasy_slots(kitmap.parse(line).entries[1], tmp_path)

    assert found('1, "FantasyKits\\X"   # X - fantasy kit') == ["g1", "p1", "p3"]
    assert found('1, "FantasyKits\\X"   # X - fantasy: p3, g1 | was: "fan\\X"') == ["g1", "p3"]
    assert found('1, "FLKitsManager\\1 X"') == ["p3"]  # the app's mark


def test_no_map_and_names_of_folders(tmp_path):
    assert install.read(tmp_path / "none.txt") == [""]
    assert install.map_file(tmp_path / "game").parts[-3:] == ("content", "kits", "map.txt")
    assert install.safe(' A/B: "C"? . ') == "A_B_ _C__"
