"""Temporary file management with guaranteed cleanup (JAR-20).

Temporary files may hold personal data (voice, photos), so every file
created here is removed after use, even when an error occurs.
A file left by a crash is removed by ``purge_expired_files`` (QUA-05). The
application writes no temporary file today: this is for the next features.
"""

from __future__ import annotations

import os
import re
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Self

PREFIX = "echo_session_7f3a9c1e_"
# Our files only: the prefix, the 8 characters of ``mkstemp``, an extension or not
_OURS = re.compile(re.escape(PREFIX) + r"[a-z0-9_]{8}(?:\.[A-Za-z0-9]{1,8})?")


def purge_expired_files(max_age_s: float) -> int:
    """Delete our temporary files older than ``max_age_s``. Returns how many; a locked file waits for the next time."""
    deleted = 0
    for path in Path(tempfile.gettempdir()).glob(f"{PREFIX}*"):
        try:
            if not _OURS.fullmatch(path.name) or path.is_symlink() or not path.is_file():
                continue
            if time.time() - path.stat().st_mtime >= max_age_s:
                path.unlink(missing_ok=True)
                deleted += 1
        except OSError:
            continue
    return deleted


class TempFileManager:
    def __init__(self, prefix: str = PREFIX) -> None:
        self._prefix = prefix
        self._paths: set[Path] = set()
        self._lock = threading.Lock()

    def create(self, data: bytes = b"", suffix: str = "") -> Path:
        fd, name = tempfile.mkstemp(prefix=self._prefix, suffix=suffix)
        path = Path(name)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(data)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        with self._lock:
            self._paths.add(path)
        return path

    def remove(self, path: str | Path) -> None:
        path = Path(path)
        with self._lock:
            if path not in self._paths:
                return  # not ours: never delete it
        try:
            path.unlink(missing_ok=True)
        except OSError:
            return  # keep it tracked so cleanup() retries
        with self._lock:
            self._paths.discard(path)

    @contextmanager
    def temp_file(self, data: bytes = b"", suffix: str = "") -> Iterator[Path]:
        path = self.create(data, suffix)
        try:
            yield path
        finally:
            self.remove(path)

    def cleanup(self) -> None:
        with self._lock:
            paths = list(self._paths)
        for path in paths:
            self.remove(path)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info) -> None:
        self.cleanup()
