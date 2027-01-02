"""A newer version of the app: what GitHub's latest release is, its zip fetched and checked, put in place of this one.

The exe cannot replace itself while it runs. fetch unpacks the new version in <app>\\_update; the app closes and the new
exe, run from there with --finish-update (cli.py), moves the old files aside, copies the new ones and opens the app;
when something fails it puts the old ones back. Only the files the app is made of are touched: posters or anything else
the user keeps beside the exe stay. GitHub is told nothing but the name of the program."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import flkm

LATEST = "https://api.github.com/repos/bellomo/FL-Kits-Manager/releases/latest"
PAGE = "https://github.com/bellomo/FL-Kits-Manager/releases"
DOWNLOADS = f"{PAGE}/download/"
AGENT = {"User-Agent": "FLKitsManager (https://github.com/bellomo/FL-Kits-Manager)"}
NAME, LIBRARY, WORK = "FLKitsManager", "_internal", "_update"
CHUNK = 1 << 18
ROOM = 5  # free space asked for, in sizes of the zip: it, what is in it, and that again in its place
FINISH, UPDATED, FAILED = "--finish-update", "--updated", "--update-failed"


class UpdateError(Exception):
    """what went wrong, for the user"""


class Stopped(Exception):
    """the user does not want it any more"""


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    size: int
    sha256: str
    notes: str  # what is new since the version in use


def _number(version: str) -> tuple[int, ...]:
    """(0, 12, 0); () for what is not a version"""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version.strip())
    return tuple(map(int, m.groups())) if m else ()


def _since(changelog: str, now: str) -> str:
    """the entries of the versions after that one"""
    entries = re.split(r"^(?=## )", changelog.replace("\r\n", "\n"), flags=re.M)
    return "".join(e for e in entries if _number(e.partition("\n")[0][3:]) > _number(now)).strip()


def newer(now: str = flkm.__version__, opener=urllib.request.urlopen) -> Release | None:
    """the latest release when it is newer than this version"""
    try:
        with opener(urllib.request.Request(LATEST, headers=AGENT), timeout=20) as answer:
            says = json.loads(answer.read())
        version = says["tag_name"].removeprefix("v")
        if _number(version) <= _number(now):
            return None
        (zipped,) = [a for a in says["assets"] if a["name"] == f"{NAME}_v{version}.zip"]
        sha256 = (zipped.get("digest") or "").removeprefix("sha256:")
        url = zipped["browser_download_url"]
        if not url.startswith(DOWNLOADS) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ValueError("its file cannot be checked")
        return Release(version, url, zipped["size"], sha256, _since(says.get("body") or "", now))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise UpdateError(f"GitHub did not say which version is the latest ({e}).") from e


def app_folder() -> Path | None:
    """where the exe and its files are; None when the app runs from its source"""
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else None


def fetch(
    release: Release,
    app: Path,
    tell: Callable[[int], None],
    stop: threading.Event,
    opener=urllib.request.urlopen,
) -> None:
    """the new version, fetched, checked and unpacked in <app>\\_update; tell: hears how many bytes have come"""
    work = app / WORK
    try:
        clean(app)
        work.mkdir()
        if shutil.disk_usage(work).free < ROOM * release.size:
            raise UpdateError(f"There is not enough room on the disk: {ROOM * release.size / 1e9:.1f} GB are needed.")
        file, sha256 = work / "new.zip", hashlib.sha256()
        with opener(urllib.request.Request(release.url, headers=AGENT), timeout=60) as answer, open(file, "wb") as out:
            while block := answer.read(CHUNK):
                if stop.is_set():
                    raise Stopped
                out.write(block)
                sha256.update(block)
                tell(out.tell())
        if sha256.hexdigest() != release.sha256:
            raise UpdateError("The file that came is not the one that was published. Nothing was changed.")
        with zipfile.ZipFile(file) as zipped:
            for member in zipped.infolist():
                if stop.is_set():
                    raise Stopped
                zipped.extract(member, work)
        file.unlink()
        if not (work / NAME / f"{NAME}.exe").is_file() or not (work / NAME / LIBRARY).is_dir():
            raise UpdateError("The file that came does not hold the app. Nothing was changed.")
    except BaseException as e:
        clean(app)
        if isinstance(e, PermissionError):
            raise UpdateError(f"Windows does not let the app write in its own folder, {app}.") from e
        if isinstance(e, (OSError, zipfile.BadZipFile)):
            raise UpdateError(f"The new version could not be fetched ({e}). Nothing was changed.") from e
        raise


def _start(exe: Path, *arguments: str, app: Path, popen=subprocess.Popen) -> None:
    alone = os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"}  # not as a process of the exe that starts it
    popen([str(exe), *arguments], cwd=app, env=alone)


def hand_over(app: Path, popen=subprocess.Popen) -> None:
    """the new exe does the rest, as soon as this one has closed"""
    _start(app / WORK / NAME / f"{NAME}.exe", FINISH, str(app), app=app, popen=popen)


def finish(app: Path, popen=subprocess.Popen, sleep=time.sleep, tries=240) -> bool:
    """the new version in place of the old one, which may still be closing (half a second a try); then the app opens"""
    new, old = app / WORK / NAME, app / WORK / "old"
    # first the libraries: Windows does not move them while the app is open, the exe alone it would
    names = sorted((f.name for f in new.iterdir()), key=lambda n: (n != LIBRARY, n))
    moved, copied, done = [], [], False
    try:
        old.mkdir(exist_ok=True)
        for name in names:
            if (app / name).exists():
                _move(app / name, old / name, sleep, tries)
                moved.append(name)
        for name in names:
            copied.append(name)
            (shutil.copytree if (new / name).is_dir() else shutil.copy2)(new / name, app / name)
        done = True
    except OSError:
        for name in copied:
            _remove(app / name)
        for name in moved:
            _move(old / name, app / name, sleep, tries)
    _start(app / f"{NAME}.exe", UPDATED if done else FAILED, app=app, popen=popen)
    return done


def _move(there: Path, to: Path, sleep, tries: int) -> None:
    while True:
        tries -= 1
        try:
            there.rename(to)
            return
        except PermissionError:
            if tries <= 0:
                raise
            sleep(0.5)


def _remove(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)


def clean(app: Path, sleep=time.sleep, tries=1) -> None:
    """without what an update leaves: the old version, the new one's copy (whose exe may still be closing)"""
    for _ in range(tries):
        shutil.rmtree(app / WORK, ignore_errors=True)
        if not (app / WORK).exists():
            return
        sleep(0.5)
