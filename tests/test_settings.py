"""The app's settings (settings.json in the app data folder: FLKM_HOME, else %APPDATA%/FLKitsManager): the game folder
and how kits are shown. A missing or damaged file gives the defaults."""

from pathlib import Path

import pytest

from flkm import settings


def test_app_data_folder_is_flkm_home(home):
    assert settings.home() == home


def test_app_data_folder_defaults_to_appdata(monkeypatch, tmp_path):
    monkeypatch.delenv("FLKM_HOME")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert settings.home() == tmp_path / "FLKitsManager"


def test_without_appdata_the_user_profile_is_used(monkeypatch, tmp_path):
    monkeypatch.delenv("FLKM_HOME")
    monkeypatch.delenv("APPDATA")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert settings.home() == tmp_path / "AppData" / "Roaming" / "FLKitsManager"


def test_defaults_without_a_settings_file():
    s = settings.load()
    assert s.game_dir is None and s.view == "mannequin"


def test_saved_settings_are_loaded_back(home):
    settings.save(settings.Settings(game_dir="D:\\Games\\FL27", view="texture"))
    assert (home / "settings.json").is_file()
    assert settings.load() == settings.Settings(game_dir="D:\\Games\\FL27", view="texture")


@pytest.mark.parametrize("old, new", [("folded", "mannequin"), ("unrolled", "texture")])
def test_the_views_of_earlier_versions_become_the_new_ones(home, old, new):
    """0.0.1 showed the kits "folded" (a drawn mannequin) or "unrolled" (the texture)"""
    (home / "settings.json").parent.mkdir(parents=True, exist_ok=True)
    (home / "settings.json").write_text(f'{{"game_dir": "D:\\\\FL27", "view": "{old}"}}', encoding="utf-8")
    assert settings.load() == settings.Settings(game_dir="D:\\FL27", view=new)


def test_damaged_or_unknown_settings_give_the_defaults(home):
    home.mkdir()
    (home / "settings.json").write_text("{not json", encoding="utf-8")
    assert settings.load() == settings.Settings()
    (home / "settings.json").write_text('["a list"]', encoding="utf-8")
    assert settings.load() == settings.Settings()
    (home / "settings.json").write_text('{"view": "sideways", "game_dir": 5, "other": 1}', encoding="utf-8")
    assert settings.load() == settings.Settings()


def test_the_folder_of_the_posters_is_remembered(home):
    settings.save(settings.Settings(poster_folder="D:\\posters"))
    assert settings.load().poster_folder == "D:\\posters"
    (home / "settings.json").write_text('{"poster_folder": 5, "font_size": 14}', encoding="utf-8")
    assert settings.load() == settings.Settings(font_size=14)


def test_the_format_of_the_posters_is_remembered(home):
    assert settings.load().poster_format == "png"
    settings.save(settings.Settings(poster_format="webp"))
    assert settings.load().poster_format == "webp"
    (home / "settings.json").write_text('{"poster_format": "bmp", "font_size": 14}', encoding="utf-8")
    assert settings.load() == settings.Settings(font_size=14)


def test_text_size_is_remembered():
    assert settings.Settings().font_size is None  # the system's size
    settings.save(settings.Settings(font_size=14))
    assert settings.load().font_size == 14


def test_text_size_out_of_range_gives_the_defaults(home):
    home.mkdir()
    for bad in ('"big"', "3", "100", "true"):
        (home / "settings.json").write_text(f'{{"font_size": {bad}}}', encoding="utf-8")
        assert settings.load() == settings.Settings()


def test_claude_path_is_remembered(home):
    assert settings.Settings().claude_path is None  # looked for
    settings.save(settings.Settings(game_dir="D:/game", claude_path="C:/tools/claude.exe"))
    assert settings.load() == settings.Settings(game_dir="D:/game", claude_path="C:/tools/claude.exe")
    (home / "settings.json").write_text('{"game_dir": "D:/game", "claude_path": 7}', encoding="utf-8")
    assert settings.load() == settings.Settings(game_dir="D:/game")  # a bad Claude path does not lose the rest


def test_a_game_folder_has_sider(game, tmp_path):
    assert not settings.is_game_dir(tmp_path / "nowhere")
    assert not settings.is_game_dir(game)
    (game / "SiderAddons" / "sider.ini").write_text("", encoding="utf-8")
    assert settings.is_game_dir(game)


def test_kit_method_is_remembered(home):
    assert settings.Settings().kit_method == "mapping"
    settings.save(settings.Settings(kit_method="drawn"))
    assert settings.load().kit_method == "drawn"
    for bad in ('"painted"', "7", "null"):
        (home / "settings.json").write_text(f'{{"game_dir": "D:/game", "kit_method": {bad}}}', encoding="utf-8")
        assert settings.load() == settings.Settings(game_dir="D:/game")  # a bad method does not lose the rest


def test_the_check_of_the_fantasy_kits_is_remembered(home):
    assert not settings.Settings().fantasy_check  # it uses the user's Claude: only when asked
    settings.save(settings.Settings(fantasy_check=True, fantasy_check_model="opus"))
    assert settings.load() == settings.Settings(fantasy_check=True, fantasy_check_model="opus")
    (home / "settings.json").write_text('{"fantasy_check": "yes", "fantasy_check_model": [1]}', encoding="utf-8")
    assert settings.load() == settings.Settings()


def test_the_kit_methods_are_the_ones_of_kits_from_photos():
    """the window offers the methods of kits from photos; the FM 3D ones are for the kits command only"""
    from flkm.photokit import team

    assert settings.KIT_METHODS == tuple(m for m in team.METHODS if m not in team.METHODS_3D)


def test_the_game_a_command_works_on(game, tmp_path):
    """the folder asked, else the one the window uses"""
    with pytest.raises(FileNotFoundError, match="say where the game is with --game"):
        settings.game_folder(None)
    with pytest.raises(FileNotFoundError, match="no game in"):
        settings.game_folder(str(tmp_path / "none"))
    (game / "SiderAddons" / "sider.ini").write_text("", encoding="utf-8")
    settings.save(settings.Settings(game_dir=str(game)))
    assert settings.game_folder(None) == game == settings.game_folder(str(game))


def test_the_folder_of_the_sponsors_is_remembered(home):
    settings.save(settings.Settings(sponsor_folder="D:\\Sponsor", sponsors="only"))
    assert (settings.load().sponsor_folder, settings.load().sponsors) == ("D:\\Sponsor", "only")
    for text in ('{"sponsor_folder": 5, "sponsors": "only"}', '{"sponsors": "first"}'):
        (home / "settings.json").write_text(text, encoding="utf-8")
        assert settings.load() == settings.Settings()  # none without a folder
    (home / "settings.json").write_text('{"sponsor_folder": "D:", "sponsors": "x"}', encoding="utf-8")
    assert settings.load() == settings.Settings(sponsor_folder="D:")
