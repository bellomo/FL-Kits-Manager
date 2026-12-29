from pathlib import Path

import pytest

from flkm.fantasy.files import write_whole


def test_a_file_is_written_whole(tmp_path):
    file = tmp_path / "new" / "a.json"
    write_whole(file, "è")
    write_whole(file, b"2")
    assert file.read_bytes() == b"2" and [f.name for f in file.parent.iterdir()] == ["a.json"]


def test_a_file_someone_reads_is_tried_again(tmp_path, monkeypatch):
    file, waits, replace = tmp_path / "a.json", [], Path.replace
    file.write_text("old")

    def busy(self, target):
        if len(waits) < 2:
            raise PermissionError
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", busy)
    write_whole(file, "new", sleep=waits.append)
    assert file.read_text() == "new" and len(waits) == 2
    waits.clear()
    with pytest.raises(PermissionError):
        write_whole(file, "newer", tries=2, sleep=lambda _: None)
    assert file.read_text() == "new" and len(list(tmp_path.iterdir())) == 1
