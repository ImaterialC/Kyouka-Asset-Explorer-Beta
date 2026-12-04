from __future__ import annotations

import hashlib
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Literal

import requests
from requests.adapters import HTTPAdapter

from .config import DownloadMode, RuntimeSettings

DownloadStatus = Literal["downloaded", "skipped"]


class DownloadCancelledError(RuntimeError):
    """Raised when a download is interrupted by user cancellation."""


class DownloadSizeLimitExceeded(OSError):
    """Raised when an unknown-size media transfer crosses its configured byte ceiling."""


class DownloadIntegrityError(OSError):
    """Raised for a deterministic manifest size or content-digest mismatch."""


class RobustDownloader:
    """
    Resilient HTTP downloader designed to prevent hangs, silent crashes,
    and corrupted half-written files.

    Key guarantees:
    - Explicit (connect, read) socket timeouts on every request.
    - Automatic exponential backoff retries on transient HTTP/network errors.
    - Streaming writes to a temporary `.part` file followed by atomic `os.replace`.
    - Exact size and optional full MD5 verification against manifest metadata.
    - Normal skip mode verifies cached AssetBundle MD5 values when available;
      skip-any deliberately prioritizes speed and bypasses cached-file checks.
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
        # The explicit loop in download() is the sole retry authority.
        # urllib3-level retries would multiply attempts and sleep without checking
        # the shared cancellation event.
        pool_size = max(8, self.settings.max_workers * 2)
        adapter = HTTPAdapter(
            max_retries=0,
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

    @staticmethod
    def _normalize_expected_md5(expected_md5: str | None) -> str:
        value = str(expected_md5 or "").strip().casefold()
        if value and re.fullmatch(r"[0-9a-f]{32}", value) is None:
            raise ValueError(
                "Expected content MD5 must be exactly 32 hexadecimal characters."
            )
        return value

    @staticmethod
    def _file_md5(path: Path) -> str:
        digest = hashlib.md5(usedforsecurity=False)
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _create_part_path(dest: Path) -> Path:
        """Create an exclusive short temporary filename beside the destination.

        A thread identifier is not process-unique. mkstemp uses exclusive
        creation, so independent processes downloading the same destination
        cannot open/truncate or unlink each other's in-progress file.
        """
        descriptor, filename = tempfile.mkstemp(
            prefix="kyouka-",
            suffix=".part",
            dir=dest.parent,
        )
        try:
            os.close(descriptor)
        except Exception:
            Path(filename).unlink(missing_ok=True)
            raise
        return Path(filename)

    @staticmethod
    def _is_retryable_error(exc: Exception) -> bool:
        """Do not retry policy-limit or permanent HTTP errors."""
        if isinstance(exc, (DownloadSizeLimitExceeded, DownloadIntegrityError)):
            return False
        if isinstance(exc, requests.HTTPError):
            response = getattr(exc, "response", None)
            status_code = getattr(response, "status_code", None)
            if isinstance(status_code, int) and 400 <= status_code < 500:
                return status_code in {408, 425, 429}
        return True

    def should_skip(
        self,
        dest: Path,
        expected_size: int = 0,
        mode: DownloadMode | None = None,
        expected_md5: str = "",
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
        # SKIP_ANY is an explicit speed-over-integrity choice. Normal SKIP checks
        # both the manifest size and its content digest when one is available.
        if active_mode == DownloadMode.SKIP_ANY:
            return True
        normalized_md5 = self._normalize_expected_md5(expected_md5)
        if expected_size > 0 and local_size != expected_size:
            return False
        if normalized_md5:
            try:
                return self._file_md5(dest) == normalized_md5
            except OSError:
                return False
        # Without a positive manifest size or content digest, normal SKIP has
        # no evidence that an existing non-empty cache is the requested asset.
        # Re-fetch it instead of silently treating unverifiable bytes as valid.
        return expected_size > 0

    def download(
        self,
        url: str,
        dest: Path,
        *,
        expected_size: int = 0,
        expected_md5: str = "",
        mode: DownloadMode | None = None,
        quiet: bool = False,
        max_bytes: int | None = None,
    ) -> DownloadStatus:
        """Download `url` into `dest` with optional streaming byte ceiling."""
        if max_bytes is not None:
            if isinstance(max_bytes, bool):
                raise ValueError("max_bytes must be a positive integer.")
            try:
                max_bytes = int(max_bytes)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("max_bytes must be a positive integer.") from exc
            if max_bytes <= 0:
                raise ValueError("max_bytes must be a positive integer.")
            if expected_size > max_bytes:
                raise DownloadSizeLimitExceeded(
                    f"Manifest size for {dest.name} ({expected_size:,} bytes) exceeds "
                    f"the configured transfer ceiling ({max_bytes:,} bytes)."
                )

        if self._cancel_event.is_set():
            raise DownloadCancelledError("Download cancelled by user.")

        normalized_md5 = self._normalize_expected_md5(expected_md5)
        if self.should_skip(
            dest,
            expected_size=expected_size,
            mode=mode,
            expected_md5=normalized_md5,
        ):
            return "skipped"

        dest.parent.mkdir(parents=True, exist_ok=True)
        # Keep the temporary file on the destination filesystem so os.replace
        # stays atomic. Its exclusive generated name is unique across processes.
        part_path = self._create_part_path(dest)
        timeout = (self.settings.connect_timeout, self.settings.read_timeout)
        attempts = max(1, self.settings.max_retries + 1)

        try:
            for attempt in range(1, attempts + 1):
                if self._cancel_event.is_set():
                    raise DownloadCancelledError("Download cancelled by user.")

                try:
                    with self._get_session().get(url, stream=True, timeout=timeout) as resp:
                        resp.raise_for_status()
                        if max_bytes is not None:
                            response_headers = getattr(resp, "headers", None) or {}
                            raw_content_length = response_headers.get("Content-Length")
                            if raw_content_length not in (None, ""):
                                try:
                                    content_length = int(str(raw_content_length).strip())
                                except (TypeError, ValueError, OverflowError) as exc:
                                    raise DownloadSizeLimitExceeded(
                                        f"Invalid Content-Length for unknown-size media "
                                        f"{dest.name}: {raw_content_length!r}."
                                    ) from exc
                                if content_length < 0 or content_length > max_bytes:
                                    raise DownloadSizeLimitExceeded(
                                        f"Unknown-size media {dest.name} declares "
                                        f"{content_length:,} bytes; configured ceiling is "
                                        f"{max_bytes:,} bytes."
                                    )
                        bytes_written = 0
                        digest = hashlib.md5(usedforsecurity=False) if normalized_md5 else None
                        with part_path.open("wb") as f:
                            for chunk in resp.iter_content(chunk_size=64 * 1024):
                                if self._cancel_event.is_set():
                                    raise DownloadCancelledError("Download cancelled by user.")
                                if chunk:
                                    next_size = bytes_written + len(chunk)
                                    if max_bytes is not None and next_size > max_bytes:
                                        raise DownloadSizeLimitExceeded(
                                            f"Unknown-size media {dest.name} exceeded its "
                                            f"configured ceiling of {max_bytes:,} bytes "
                                            f"(received at least {next_size:,} bytes)."
                                        )
                                    if expected_size > 0 and next_size > expected_size:
                                        raise DownloadIntegrityError(
                                            f"Download exceeded expected size for {dest.name}: "
                                            f"expected {expected_size} bytes, received at least {next_size} bytes"
                                        )
                                    f.write(chunk)
                                    bytes_written = next_size
                                    if digest is not None:
                                        digest.update(chunk)

                    if expected_size > 0 and bytes_written != expected_size:
                        raise DownloadIntegrityError(
                            f"Incomplete download for {dest.name}: "
                            f"expected {expected_size} bytes, got {bytes_written} bytes"
                        )

                    if digest is not None:
                        actual_md5 = digest.hexdigest()
                        if actual_md5 != normalized_md5:
                            raise DownloadIntegrityError(
                                f"Content MD5 mismatch for {dest.name}: "
                                f"expected {normalized_md5}, got {actual_md5}"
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
                    raise
                except Exception as exc:
                    part_path.unlink(missing_ok=True)
                    if not self._is_retryable_error(exc) or attempt >= attempts:
                        raise

                    sleep_s = min(10.0, 1.5 * (2 ** (attempt - 1)))
                    # Sleep in short slices so cancellation responds quickly.
                    waited = 0.0
                    while waited < sleep_s:
                        if self._cancel_event.is_set():
                            raise DownloadCancelledError("Download cancelled by user.")
                        step = min(0.25, sleep_s - waited)
                        time.sleep(step)
                        waited += step

            raise RuntimeError("Downloader exited its retry loop unexpectedly.")
        finally:
            # Also clean up after KeyboardInterrupt or other BaseException paths.
            part_path.unlink(missing_ok=True)

