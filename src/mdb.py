from __future__ import annotations

import sqlite3
import threading
from pathlib import Path


class MDB:
    __slots__ = ("_mdb", "_c", "_lock", "_closed")

    def __init__(self, path: str | Path) -> None:
        # check_same_thread=False allows safe reads from GUI background workers
        # while _lock serializes query execution.
        self._lock = threading.Lock()
        self._mdb: sqlite3.Connection = sqlite3.connect(
            str(path), check_same_thread=False
        )
        self._c: sqlite3.Cursor = self._mdb.cursor()
        self._closed = False

    @property
    def c(self) -> sqlite3.Cursor:
        return self._c

    def fetchall(self, query: str) -> list[tuple]:
        with self._lock:
            return self._mdb.execute(query).fetchall()

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._mdb.close()
            except Exception:
                pass

    def __del__(self) -> None:
        self.close()
