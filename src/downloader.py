from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Callable, Literal

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import DownloadMode, RuntimeSettings

DownloadStatus = Literal["downloaded", "skipped"]


class DownloadCancelledError(RuntimeError):
    """Raised when a download is interrupted by user cancellation."""


class RobustDownloader:
    """
    Resilient HTTP downloader designed to prevent hangs, silent crashes,
    and corrupted half-written files.

    Key guarantees:
    - Explicit (connect, read) socket timeouts on every request.
    - Automatic exponential backoff retries on transient HTTP/network errors.
    - Streaming writes to a temporary `.part` file followed by atomic `os.replace`.
    - Exact size verification against manifest size when known.
    - Configurable skip vs. redownload policies.
    - Thread-safe cancellation via shared `cancel_event` or `cancel()`.
    """

    def __init__(
        self,
        settings: RuntimeSettings | None = None,
        *,
        cancel_event: threading.Event | None = None,
        on_log: Callable[[str, str], None] | None = None,
    ) -> None:
        self.settings = settings or RuntimeSettings()
        self._cancel_event = cancel_event or threading.Event()
        self._on_log = on_log
        # requests.Session contains mutable state (for example cookies). Keep
        # sessions isolated per worker instead of sharing one across downloads.
        self._session_local = threading.local()
        self._sessions_lock = threading.Lock()
        self._sessions: list[requests.Session] = []
        self._closed = False
        self._session = self._build_session()
        self._sessions.append(self._session)
        self._session_local.session = self._session

    def _get_session(self) -> requests.Session:
        """Return an HTTP session dedicated to the current thread."""
        with self._sessions_lock:
            if self._closed:
                raise RuntimeError(
                    "Downloader is closed; create a new RobustDownloader."
                )
            session = getattr(self._session_local, "session", None)
            if session is None:
                session = self._build_session()
                self._sessions.append(session)
                self._session_local.session = session
            return session

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=self.settings.max_retries,
            connect=self.settings.max_retries,
            read=self.settings.max_retries,
            status=self.settings.max_retries,
            backoff_factor=1.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET", "HEAD"),
            raise_on_status=False,
        )
        pool_size = max(8, self.settings.max_workers * 2)
        adapter = HTTPAdapter(
            max_retries=retry,
            pool_connections=pool_size,
            pool_maxsize=pool_size,
        )
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        session.headers.update({"User-Agent": "PAE-Downloader/2.1"})
        return session

    def cancel(self) -> None:
        self._cancel_event.set()

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def close(self) -> None:
        """Close all per-thread sessions. Safe to call more than once."""
        with self._sessions_lock:
            if self._closed:
                return
            self._closed = True
            sessions = tuple(self._sessions)
            self._sessions.clear()
        for session in sessions:
            session.close()

    def should_skip(
        self,
        dest: Path,
        expected_size: int = 0,
        mode: DownloadMode | None = None,
    ) -> bool:
        active_mode = mode or self.settings.mode
        if active_mode == DownloadMode.REDOWNLOAD:
            return False
        if not dest.exists():
            return False
        try:
            local_size = dest.stat().st_size
        except OSError:
            return False
        if local_size <= 0:
            return False
        if active_mode == DownloadMode.SKIP_ANY:
            return True
        if expected_size > 0:
            return local_size == expected_size
        return True

    def download(
        self,
        url: str,
        dest: Path,
        *,
        expected_size: int = 0,
        mode: DownloadMode | None = None,
        quiet: bool = False,
    ) -> DownloadStatus:
        """Download `url` into `dest` safely, returning 'downloaded' or 'skipped'."""
        if self._cancel_event.is_set():
            raise DownloadCancelledError("Download cancelled by user.")

        if self.should_skip(dest, expected_size=expected_size, mode=mode):
            return "skipped"

        dest.parent.mkdir(parents=True, exist_ok=True)
        part_path = dest.with_name(f"{dest.name}.{threading.get_ident()}.part")
        timeout = (self.settings.connect_timeout, self.settings.read_timeout)

        attempts = max(1, self.settings.max_retries + 1)
        last_exc: Exception | None = None

        for attempt in range(1, attempts + 1):
            if self._cancel_event.is_set():
                part_path.unlink(missing_ok=True)
                raise DownloadCancelledError("Download cancelled by user.")

            try:
                with self._get_session().get(url, stream=True, timeout=timeout) as resp:
                    resp.raise_for_status()
                    bytes_written = 0
                    with part_path.open("wb") as f:
                        for chunk in resp.iter_content(chunk_size=64 * 1024):
                            if self._cancel_event.is_set():
                                raise DownloadCancelledError("Download cancelled by user.")
                            if chunk:
                                f.write(chunk)
                                bytes_written += len(chunk)

                if expected_size > 0 and bytes_written != expected_size:
                    part_path.unlink(missing_ok=True)
                    raise IOError(
                        f"Incomplete download for {dest.name}: "
                        f"expected {expected_size} bytes, got {bytes_written} bytes"
                    )

                os.replace(part_path, dest)
                if not quiet:
                    msg = f"DL {url} -> {dest.absolute()}"
                    if self._on_log:
                        self._on_log("info", msg)
                    else:
                        print(msg)
                return "downloaded"

            except DownloadCancelledError:
                part_path.unlink(missing_ok=True)
                raise
            except Exception as exc:
                part_path.unlink(missing_ok=True)
                last_exc = exc
                if attempt < attempts:
                    sleep_s = min(10.0, 1.5 * attempt)
                    # Sleep in short slices so cancellation responds quickly
                    waited = 0.0
                    while waited < sleep_s:
                        if self._cancel_event.is_set():
                            raise DownloadCancelledError("Download cancelled by user.")
                        step = min(0.25, sleep_s - waited)
                        time.sleep(step)
                        waited += step

        assert last_exc is not None
        raise last_exc
