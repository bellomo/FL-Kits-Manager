"""A newer version of the app: which one GitHub has, its file checked before anything is touched, the old files put back
when it cannot take their place"""

import hashlib
import io
import json
import sys
import threading
import urllib.error
import zipfile
from types import SimpleNamespace

import pytest

from flkm import update
from flkm.update import Release, Stopped, UpdateError

NOTES = "# Changelog\r\n\r\n## 0.14.0\r\n\r\n- new\r\n\r\n## 0.13.0\r\n\r\n- also new\r\n\r\n## 0.12.0\r\n\r\n- old\r\n"
URL = update.DOWNLOADS + "v0.14.0/FLKitsManager_v0.14.0.zip"


def says(tag="v0.14.0", url=URL, digest="sha256:" + "a" * 64, **more):
    asset = {"name": "FLKitsManager_v0.14.0.zip", "browser_download_url": url, "size": 9, "digest": digest}
    return {"tag_name": tag, "body": NOTES, "assets": [{"name": "other.txt"}, asset]} | more


def site(answer):
    def open_(request, timeout):
        open_.asked.append(request)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer if isinstance(answer, bytes) else json.dumps(answer).encode())

    open_.asked = []
    return open_


def test_a_newer_version_with_what_is_new_since_this_one():
    github = site(says())
    found = update.newer("0.12.0", github)
    assert found == Release("0.14.0", URL, 9, "a" * 64, "## 0.14.0\n\n- new\n\n## 0.13.0\n\n- also new")
    assert github.asked[0].full_url == update.LATEST and "@" not in github.asked[0].get_header("User-agent")


@pytest.mark.parametrize("now", ["0.14.0", "0.15.0", "1.0.0"])
def test_no_newer_version(now):
    assert update.newer(now, site(says())) is None


def test_versions_are_numbers():
    assert update.newer("0.9.0", site(says())).version == "0.14.0"


@pytest.mark.parametrize(
    "answer",
    [
        urllib.error.URLError("no network"),
        b"<html>",
        {"message": "rate limit"},
        says(assets=[]),
        says(digest=None),
        says(url="https://example.com/FLKitsManager_v0.14.0.zip"),
        [],
    ],
)
def test_github_that_does_not_say_it(answer):
    with pytest.raises(UpdateError, match="GitHub"):
        update.newer("0.12.0", site(answer))


def test_the_apps_folder(monkeypatch, tmp_path):
    assert update.app_folder() is None  # from the source
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "FLKitsManager.exe"))
    assert update.app_folder() == tmp_path


# ---------------------------------------------------------------- the file


def zipped(files=("FLKitsManager.exe", "_internal/lib.dll", "README.md", "licenses/a.txt")):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in files:
            z.writestr(f"FLKitsManager/{name}", f"new {name}")
    return out.getvalue()


def release(data):
    return Release("0.14.0", URL, len(data), hashlib.sha256(data).hexdigest(), "")


@pytest.fixture
def app(tmp_path):
    folder = tmp_path / "FL Kits"
    for name in ("FLKitsManager.exe", "_internal/lib.dll", "_internal/gone.dll", "README.md", "posters/mine.png"):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(f"old {name}", encoding="utf-8")
    return folder


def texts(folder):
    return {f.relative_to(folder).as_posix(): f.read_text(encoding="utf-8") for f in folder.rglob("*") if f.is_file()}


def get(app, data, this=None, stop=None, tell=lambda n: None):
    update.fetch(this or release(data), app, tell, stop or threading.Event(), site(data))


def test_the_new_version_is_fetched_beside_the_old_one(app):
    before, heard, data = texts(app), [], zipped()
    (app / "_update").mkdir()
    (app / "_update" / "left.txt").write_text("of another time")
    get(app, data, tell=heard.append)
    assert heard[-1] == len(data)
    new = app / "_update" / "FLKitsManager"
    assert texts(new)["_internal/lib.dll"] == "new _internal/lib.dll"
    assert {n for n in texts(app) if not n.startswith("_update/")} == set(before)
    assert [f.name for f in (app / "_update").iterdir()] == ["FLKitsManager"]


@pytest.mark.parametrize(
    "data, this, why",
    [
        (zipped(), Release("0.14.0", URL, 9, "b" * 64, ""), "not the one that was published"),
        (b"no zip", None, "could not be fetched"),
        (zipped(["README.md"]), None, "does not hold the app"),
        (zipped(["FLKitsManager.exe"]), None, "does not hold the app"),
    ],
)
def test_a_file_that_is_not_right_changes_nothing(app, data, this, why):
    before = texts(app)
    with pytest.raises(UpdateError, match=why):
        get(app, data, this)
    assert texts(app) == before and not (app / "_update").exists()


def test_no_network_half_way(app):
    with pytest.raises(UpdateError, match="could not be fetched"):
        update.fetch(release(b""), app, print, threading.Event(), site(urllib.error.URLError("gone")))
    assert not (app / "_update").exists()


def test_a_full_disk_is_said_before(app, monkeypatch):
    monkeypatch.setattr(update.shutil, "disk_usage", lambda p: SimpleNamespace(free=10))
    with pytest.raises(UpdateError, match="room"):
        get(app, zipped())


def test_a_folder_windows_protects(app, monkeypatch):
    def no(self):
        raise PermissionError("denied")

    monkeypatch.setattr(update.Path, "mkdir", no)
    with pytest.raises(UpdateError, match="does not let the app write"):
        get(app, zipped())


def test_a_stop_while_it_comes_or_is_unpacked(app):
    stop = threading.Event()
    stop.set()
    with pytest.raises(Stopped):
        get(app, zipped(), stop=stop)
    late = threading.Event()
    with pytest.raises(Stopped):
        get(app, zipped(), stop=late, tell=lambda n: late.set())
    assert not (app / "_update").exists()


# ---------------------------------------------------------------- in place of the old one


class Started(list):
    def __call__(self, args, cwd, env):
        assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
        self.append([*args, cwd])


def test_the_new_exe_is_asked_to_finish(app):
    started = Started()
    update.hand_over(app, started)
    exe = app / "_update" / "FLKitsManager" / "FLKitsManager.exe"
    assert started == [[str(exe), "--finish-update", str(app), app]]


def test_the_new_version_takes_the_place_and_what_is_the_users_stays(app):
    get(app, zipped())
    started = Started()
    assert update.finish(app, started)
    assert started == [[str(app / "FLKitsManager.exe"), "--updated", app]]
    update.clean(app)
    assert texts(app) == {
        n: f"new {n}" for n in ("FLKitsManager.exe", "_internal/lib.dll", "README.md", "licenses/a.txt")
    } | {"posters/mine.png": "old posters/mine.png"}


def test_it_waits_for_the_old_app_to_close(app, monkeypatch):
    get(app, zipped())
    rename, slept = update.Path.rename, []

    def busy(self, to):
        if self.name == "_internal" and len(slept) < 3:
            raise PermissionError("in use")
        return rename(self, to)

    monkeypatch.setattr(update.Path, "rename", busy)
    assert update.finish(app, Started(), slept.append) and len(slept) == 3


def test_an_app_that_never_closes_keeps_its_files(app, monkeypatch):
    get(app, zipped())
    before = {n: t for n, t in texts(app).items() if not n.startswith("_update/")}

    def busy(self, to):
        raise PermissionError("in use")

    monkeypatch.setattr(update.Path, "rename", busy)
    started = Started()
    assert not update.finish(app, started, lambda s: None, tries=3)
    assert started[0][1] == "--update-failed"
    update.clean(app)
    assert texts(app) == before


def test_a_copy_that_fails_puts_the_old_version_back(app, monkeypatch):
    get(app, zipped())
    before = {n: t for n, t in texts(app).items() if not n.startswith("_update/")}
    copy = update.shutil.copy2

    def full(a, b):
        if str(a).endswith("README.md"):
            raise OSError("disk full")
        return copy(a, b)

    monkeypatch.setattr(update.shutil, "copy2", full)
    started = Started()
    assert not update.finish(app, started)
    assert started[0][:2] == [str(app / "FLKitsManager.exe"), "--update-failed"]
    update.clean(app)
    assert texts(app) == before


def test_what_is_still_in_use_is_cleaned_a_little_later(app, monkeypatch):
    get(app, zipped())
    rmtree, slept = update.shutil.rmtree, []
    monkeypatch.setattr(update.shutil, "rmtree", lambda p, **k: rmtree(p, **k) if slept else None)
    update.clean(app, slept.append, tries=1)
    assert (app / "_update").exists() and slept.pop() == 0.5
    update.clean(app, slept.append, tries=5)
    assert not (app / "_update").exists() and len(slept) == 1
