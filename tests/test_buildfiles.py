"""Files the build adds to the exe: the U2-Net model (fetched once and checked by its SHA256) and the packages' license
files. No network: the fetch is given a fake opener."""

import hashlib
import io

import pytest

from flkm import buildfiles
from flkm.photokit import cutout

DATA = b"a model" * 1000
GOOD = hashlib.sha256(DATA).hexdigest()


class Opener:
    def __init__(self, data=DATA):
        self.data, self.urls = data, []

    def __call__(self, url):
        self.urls.append(url)
        return io.BytesIO(self.data)


def test_the_model_file_is_the_one_cutout_reads():
    assert buildfiles.MODEL_FILE == cutout.MODEL_FILE
    assert buildfiles.MODEL_URL.startswith("https://") and len(buildfiles.MODEL_SHA256) == 64


def test_sha256(tmp_path):
    (tmp_path / "f").write_bytes(DATA)
    assert buildfiles.sha256(tmp_path / "f") == GOOD


def test_model_fetched_when_missing(tmp_path):
    target, opener, said = tmp_path / "models" / "u2net.onnx", Opener(), []
    assert buildfiles.ensure_model(target, "https://x/u2net.onnx", GOOD, opener, said.append) == target
    assert target.read_bytes() == DATA and opener.urls == ["https://x/u2net.onnx"]
    assert said == ["u2net.onnx: fetching https://x/u2net.onnx", "u2net.onnx: fetched, SHA256 checked"]
    assert not (tmp_path / "models" / "u2net.onnx.part").exists()


def test_model_already_there_is_kept(tmp_path):
    target, opener, said = tmp_path / "u2net.onnx", Opener(), []
    target.write_bytes(DATA)
    buildfiles.ensure_model(target, "https://x", GOOD, opener, said.append)
    assert opener.urls == [] and said == ["u2net.onnx: there, SHA256 checked"]


def test_a_wrong_model_there_is_fetched_again(tmp_path):
    target, opener, said = tmp_path / "u2net.onnx", Opener(), []
    target.write_bytes(b"old")
    buildfiles.ensure_model(target, "https://x", GOOD, opener, said.append)
    assert target.read_bytes() == DATA and said[0] == "u2net.onnx: there but not the expected file: fetched again"


def test_a_fetched_file_that_does_not_match_is_never_used(tmp_path):
    target = tmp_path / "u2net.onnx"
    target.write_bytes(b"old")
    with pytest.raises(buildfiles.BuildFileError, match="not the expected file"):
        buildfiles.ensure_model(target, "https://x", GOOD, Opener(b"tampered"), lambda s: None)
    assert target.read_bytes() == b"old" and not (tmp_path / "u2net.onnx.part").exists()


def test_license_files_of_installed_packages():
    files = buildfiles.license_files("pillow")
    assert files and all(f.is_file() and f.suffix not in (".py", ".pyc") for f in files)
    assert buildfiles.license_files("no-such-package-here") == []


def test_collect_licenses(tmp_path):
    said = []
    n = buildfiles.collect_licenses(tmp_path, ("pillow", "numpy", "no-such-package-here"), said.append)
    assert n == sum(p.is_file() for p in tmp_path.rglob("*")) and (tmp_path / "pillow").is_dir()
    assert len(list((tmp_path / "numpy").iterdir())) > 1  # several files called LICENSE: none lost
    assert said[0] == "no-such-package-here: no license file found (see THIRD_PARTY_LICENSES.md)"
    assert said[-1] == f"licenses: {n} files in {tmp_path}"


def test_every_package_the_exe_holds_is_in_the_notes():
    notes = (buildfiles.Path(__file__).resolve().parents[1] / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
    for package in buildfiles.PACKAGES + ("U2-Net",):
        assert package.split("_")[0] in notes


def test_a_new_build_leaves_what_the_user_put_beside_the_exe(tmp_path):
    new, old = tmp_path / "new", tmp_path / "dist" / "App"
    for run in (1, 2):
        (new / "_internal").mkdir(parents=True)
        (new / "_internal" / f"{run}.dll").write_text("x")
        (new / "App.exe").write_text(f"build {run}")
        assert buildfiles.main(["place", str(new), str(old)]) == 0
        (old / "posters").mkdir(exist_ok=True)
        (old / "posters" / "Laos.png").write_text("mine")
    assert (old / "App.exe").read_text() == "build 2" and not list(new.iterdir())
    assert [p.name for p in (old / "_internal").iterdir()] == ["2.dll"]  # nothing of the build before
    assert (old / "posters" / "Laos.png").read_text() == "mine"


def test_main(monkeypatch, tmp_path, capsys):
    done = []
    monkeypatch.setattr(buildfiles, "ensure_model", lambda: done.append("model"))
    monkeypatch.setattr(buildfiles, "collect_licenses", lambda folder: done.append(folder))
    assert buildfiles.main(["model"]) == 0 and buildfiles.main(["licenses", str(tmp_path)]) == 0
    assert done == ["model", tmp_path]
    assert buildfiles.main([]) == 2 and "python -m flkm.buildfiles model" in capsys.readouterr().out

    def broken():
        raise buildfiles.BuildFileError("not the expected file")

    monkeypatch.setattr(buildfiles, "ensure_model", broken)
    assert buildfiles.main(["model"]) == 1 and capsys.readouterr().out == "error: not the expected file\n"
