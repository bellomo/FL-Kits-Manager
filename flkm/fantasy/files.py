"""Files written whole: the work of the fantasy kits may be stopped at any moment, and more processes read them."""

import os
import time
from pathlib import Path


def write_whole(file: Path, data: str | bytes, tries=20, sleep=time.sleep) -> None:
    """the file as it was or the new one, never half of it. While someone reads it Windows refuses for an instant"""
    file.parent.mkdir(parents=True, exist_ok=True)
    new = file.with_name(f"{file.name}.{os.getpid()}.new")
    new.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    while True:
        tries -= 1
        try:
            new.replace(file)
            return
        except PermissionError:
            if not tries:
                new.unlink()
                raise
            sleep(0.1)
