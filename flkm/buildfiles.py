"""Files the build adds to the exe (scripts/build.ps1), never at run time:

    python -m flkm.buildfiles model              # u2net.onnx into flkm/photokit/models, fetched once and checked
    python -m flkm.buildfiles licenses <folder>  # the license files of the packages the exe holds, into <folder>
    python -m flkm.buildfiles place <new> <old>  # the exe just built in place of the one before

model: the U2-Net model (168 MB, Apache-2.0) is not in the repository. The build takes the copy already there when its
SHA256 is the expected one, else fetches rembg's published copy and checks it; a file that does not match is never
used. licenses: each package's own license files (from its installed metadata), one folder per package.
place: what is in <new> takes the place of the same in <old>; the rest of <old>, like posters the user saved beside the
exe, stays.
"""

import hashlib
import shutil
import sys
import urllib.request
from importlib import metadata
from pathlib import Path

MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx"
MODEL_SHA256 = "8d10d2f3bb75ae3b6d527c77944fc5e7dcd94b29809d47a739a7a728a912b491"
MODEL_FILE = Path(__file__).parent / "photokit" / "models" / "u2net.onnx"  # = cutout.MODEL_FILE
PACKAGES = (  # what the exe holds besides Python: the dependencies and theirs
    "PySide6",
    "PySide6_Essentials",
    "PySide6_Addons",
    "shiboken6",
    "pillow",
    "numpy",
    "onnxruntime",
    "flatbuffers",
    "protobuf",
    "packaging",
    "opencv-python-headless",
    "scipy",
)
LICENSE_WORDS = ("licen", "copying", "notice", "authors")
CHUNK = 1 << 20


class BuildFileError(Exception):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def ensure_model(target: Path = MODEL_FILE, url: str = MODEL_URL, expected: str = MODEL_SHA256, opener=None, say=print):
    """the model at target, checked: kept when its SHA256 matches, else fetched from url (opener: urlopen) and
    checked before it takes the place of the old one. Raises BuildFileError when the file fetched does not match."""
    target = Path(target)
    if target.is_file():
        if sha256(target) == expected:
            say(f"{target.name}: there, SHA256 checked")
            return target
        say(f"{target.name}: there but not the expected file: fetched again")
    say(f"{target.name}: fetching {url}")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    with (opener or urllib.request.urlopen)(url) as response, open(part, "wb") as f:
        shutil.copyfileobj(response, f, CHUNK)
    got = sha256(part)
    if got != expected:
        part.unlink()
        raise BuildFileError(f"{url} is not the expected file (SHA256 {got}, expected {expected})")
    part.replace(target)
    say(f"{target.name}: fetched, SHA256 checked")
    return target


def license_files(package: str) -> list[Path]:
    """the license files of an installed package (from its metadata), or [] when it is not installed"""
    try:
        dist = metadata.distribution(package)
    except metadata.PackageNotFoundError:
        return []
    files = [f for f in dist.files or [] if any(w in f.name.lower() for w in LICENSE_WORDS)]
    return [Path(dist.locate_file(f)) for f in files if f.suffix not in (".py", ".pyc")]


def collect_licenses(folder: Path, packages=PACKAGES, say=print) -> int:
    """copies each package's license files into <folder>/<package>/; returns how many files"""
    n = 0
    for package in packages:
        files = [f for f in license_files(package) if f.is_file()]
        if not files:
            say(f"{package}: no license file found (see THIRD_PARTY_LICENSES.md)")
            continue
        target = Path(folder) / package
        target.mkdir(parents=True, exist_ok=True)
        for f in files:
            name, k = f.name, 1
            while (target / name).exists():  # several files of the same name (LICENSE): none lost
                name, k = f"{f.parent.name}_{k}_{f.name}", k + 1
            shutil.copyfile(f, target / name)
            n += 1
    say(f"licenses: {n} files in {folder}")
    return n


def place(new: Path, old: Path) -> None:
    """the files and folders of a build in place of the same ones of the build before; nothing else there is touched"""
    old.mkdir(parents=True, exist_ok=True)
    for made in sorted(new.iterdir()):
        there = old / made.name
        if there.is_dir():
            shutil.rmtree(there)
        there.unlink(missing_ok=True)
        shutil.move(made, there)


def main(argv: list[str]) -> int:
    try:
        if argv == ["model"]:
            ensure_model()
        elif len(argv) == 2 and argv[0] == "licenses":
            collect_licenses(Path(argv[1]))
        elif len(argv) == 3 and argv[0] == "place":
            place(Path(argv[1]), Path(argv[2]))
        else:
            print(__doc__)
            return 2
    except (BuildFileError, OSError) as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
