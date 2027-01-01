"""One build command for everyone: scripts/build.ps1 builds the one-folder exe and smoke-tests it. The local
post-commit hook (scripts/hooks, enabled with `git config core.hooksPath scripts/hooks`) runs it after every commit,
in the background; the release workflow runs the same script."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "scripts" / "build.ps1"


def test_build_script_makes_the_one_folder_exe_and_smoke_tests_it():
    text = BUILD.read_text(encoding="utf-8")
    assert "--onedir" in text and "--onefile" not in text
    assert "--name FLKitsManager" in text
    assert "--smoke-test" in text


def test_a_build_never_empties_the_folder_of_the_exe():
    """PyInstaller empties the folder it writes into: the user may have saved posters beside the exe"""
    text = BUILD.read_text(encoding="utf-8")
    assert r'--distpath "$root\build\new"' in text and "Remove-Item" not in text
    assert "-m flkm.buildfiles place build\\new\\FLKitsManager dist\\FLKitsManager" in text


def test_the_exe_has_the_app_icon_and_the_windows_too():
    text = BUILD.read_text(encoding="utf-8")
    assert r'--icon "$root\flkm\flkm.ico"' in text
    assert r'--add-data "$root\flkm\flkm.ico;flkm"' in text


def test_post_commit_hook_runs_the_build_script_in_the_background():
    hook = (ROOT / "scripts" / "hooks" / "post-commit").read_text(encoding="utf-8")
    assert hook.startswith("#!/bin/sh")
    assert "scripts/build.ps1" in hook
    assert hook.rstrip().endswith("&")  # the commit does not wait for the build


def test_release_workflow_uses_the_same_build_script():
    workflow = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    assert "scripts/build.ps1" in workflow
    assert "pyinstaller " not in workflow  # no second copy of the build command
    [copied] = [line for line in workflow.splitlines() if "Copy-Item" in line]
    names = copied.replace("Copy-Item", "").replace("dist/FLKitsManager/", "").replace(",", " ").split()
    assert "LICENSE.md" in names and all((ROOT / n).is_file() for n in names)  # what goes in the zip is there


def test_the_build_puts_the_checked_u2net_model_in_the_exe():
    text = BUILD.read_text(encoding="utf-8")
    fetch = text.index("-m flkm.buildfiles model")
    assert fetch < text.index("PyInstaller")  # fetched and checked before the exe is made
    assert r'--add-data "$root\flkm\photokit\models\u2net.onnx;flkm\photokit\models"' in text
    assert "_internal\\flkm\\photokit\\models\\u2net.onnx" in text and "--check-model" in text


def test_the_exe_has_the_license_notes():
    text = BUILD.read_text(encoding="utf-8")
    assert "Copy-Item THIRD_PARTY_LICENSES.md, KITS_TERMS.md dist\\FLKitsManager" in text
    assert "-m flkm.buildfiles licenses dist\\FLKitsManager\\licenses" in text
    assert "Copy-Item licenses\\*.txt dist\\FLKitsManager\\licenses\\common" in text
    names = sorted(p.name for p in (ROOT / "licenses").iterdir())
    assert names == ["Apache-2.0.txt", "GPL-3.0.txt", "LGPL-3.0.txt"]
    for name, head in (("Apache-2.0", "Apache License"), ("GPL-3.0", "GNU GENERAL"), ("LGPL-3.0", "GNU LESSER")):
        assert (ROOT / "licenses" / f"{name}.txt").read_text(encoding="utf-8").lstrip().startswith(head)


def test_the_release_workflow_keeps_the_model_between_builds():
    workflow = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    from flkm import buildfiles

    assert f"key: u2net-{buildfiles.MODEL_SHA256}" in workflow


def test_the_exe_and_the_package_have_the_tables_of_the_fantasy_command():
    assert r'--add-data "$root\flkm\fantasy\data;flkm\fantasy\data"' in BUILD.read_text(encoding="utf-8")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]
    folders = {p.parent for p in (ROOT / "flkm").rglob("*.py")}
    assert set(project["packages"]) == {".".join(f.relative_to(ROOT).parts) for f in folders}
    have = {f for g in project["package-data"]["flkm.fantasy"] for f in (ROOT / "flkm" / "fantasy").glob(g)}
    assert have == {f for f in (ROOT / "flkm" / "fantasy" / "data").rglob("*") if f.is_file()}


def test_every_data_file_is_in_the_exe_and_in_the_package():
    """the map of the FM27 export was in neither: it worked from the source only"""
    text = BUILD.read_text(encoding="utf-8")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]
    have = {
        f
        for package, globs in project["package-data"].items()
        for g in globs
        for f in ROOT.joinpath(*package.split(".")).glob(g)
    }
    added = [ROOT / src for src in re.findall(r'--add-data "\$root\\([^;]+);', text)]
    data = {
        f for f in (ROOT / "flkm").rglob("*") if f.suffix in (".npz", ".png", ".ico", ".json", ".ttf") and f.is_file()
    }
    assert data and not data - have
    assert not [f for f in data if not any(f == a or a in f.parents for a in added)]
