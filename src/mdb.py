from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from urllib.parse import quote
from collections.abc import Iterator, Sequence


class MDB:
    __slots__ = ("_mdb", "_c", "_lock", "_closed", "_path")

    def __init__(self, path: str | Path) -> None:
        # check_same_thread=False allows safe reads from GUI background workers
        # while _lock serializes query execution.
        self._lock = threading.Lock()
        resolved_path = Path(path).expanduser().resolve()
        self._path = resolved_path
        uri_path = quote(resolved_path.as_posix(), safe="/:")
        self._mdb: sqlite3.Connection = sqlite3.connect(
            f"file:{uri_path}?mode=ro",
            uri=True,
            check_same_thread=False,
        )
        self._c: sqlite3.Cursor = self._mdb.cursor()
        self._closed = False

    @property
    def path(self) -> Path:
        return self._path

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

    def iter_batches(
        self,
        query: str,
        parameters: Sequence[object] = (),
        *,
        batch_size: int = 500,
    ) -> Iterator[list[tuple]]:
        """Yield bounded row batches without materializing the full result set."""
        active_batch_size = max(1, int(batch_size))
        with self._lock:
            if self._closed:
                raise RuntimeError("The master database connection is closed.")
            cursor = self._mdb.execute(query, tuple(parameters))
        try:
            while True:
                with self._lock:
                    if self._closed:
                        raise RuntimeError("The master database connection is closed.")
                    rows = cursor.fetchmany(active_batch_size)
                if not rows:
                    break
                yield rows
        finally:
            with self._lock:
                try:
                    cursor.close()
                except sqlite3.Error:
                    pass

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                self._c.close()
            except sqlite3.Error:
                pass
            try:
                self._mdb.close()
            except sqlite3.Error:
                pass

    def __del__(self) -> None:
        self.close()
