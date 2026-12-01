from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from urllib.parse import quote
from collections.abc import Sequence


class MDB:
    __slots__ = ("_mdb", "_c", "_lock", "_closed")

    def __init__(self, path: str | Path) -> None:
        # check_same_thread=False allows safe reads from GUI background workers
        # while _lock serializes query execution.
        self._lock = threading.Lock()
        resolved_path = Path(path).expanduser().resolve()
        uri_path = quote(resolved_path.as_posix(), safe="/:")
        self._mdb: sqlite3.Connection = sqlite3.connect(
            f"file:{uri_path}?mode=ro",
            uri=True,
            check_same_thread=False,
        )
        self._c: sqlite3.Cursor = self._mdb.cursor()
        self._closed = False

    @property
    def c(self) -> sqlite3.Cursor:
        return self._c

    def fetchall(
        self, query: str, parameters: Sequence[object] = ()
    ) -> list[tuple]:
        """Execute a read-only query with bound parameters under the connection lock."""
        with self._lock:
            if self._closed:
                raise RuntimeError("The master database connection is closed.")
            return self._mdb.execute(query, tuple(parameters)).fetchall()

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._mdb.close()
            except Exception:
                pass

    def __del__(self) -> None:
        self.close()
