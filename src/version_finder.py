from __future__ import annotations

import json
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from threading import Lock, get_ident, local
from typing import Callable

import requests

from .config import ManifestType, PricoHost, runtime_state_path


_VERSION_CACHE_LOCK = Lock()


class VersionDetectionCancelled(RuntimeError):
    """Raised when the user cancels TruthVersion detection."""


def _probe_url(
    session: requests.Session,
    url: str,
    timeout: float = 8.0,
    cancel_event: threading.Event | None = None,
) -> bool:
    try:
        if cancel_event is not None and cancel_event.is_set():
            return False
        resp = session.head(url, timeout=timeout)
        if cancel_event is not None and cancel_event.is_set():
            return False
        if resp.status_code == 200:
            return True
        if resp.status_code in (403, 405):
            if cancel_event is not None and cancel_event.is_set():
                return False
            resp_get = session.get(url, timeout=timeout, stream=True)
            try:
                if cancel_event is not None and cancel_event.is_set():
                    return False
                return resp_get.status_code == 200
            finally:
                resp_get.close()
        return False
    except requests.RequestException:
        return False


def find_version(
    host: PricoHost,
    default_version: int,
    *,
    max_rounds: int = 40,
    timeout: float = 8.0,
    cancel_event: threading.Event | None = None,
) -> int:
    max_test_amount = 30
    test_multiplier = 10
    version = default_version

    # requests.Session is mutable and is not shared between concurrent workers.
    # Reuse one session per worker thread instead of racing over a single session.
    thread_state = local()
    sessions: list[requests.Session] = []
    sessions_lock = Lock()

    def _probe(url: str) -> bool:
        if cancel_event is not None and cancel_event.is_set():
            return False
        session = getattr(thread_state, "session", None)
        if session is None:
            session = requests.Session()
            session.headers.update({"User-Agent": "PAE-VersionFinder/2.1"})
            thread_state.session = session
            with sessions_lock:
                sessions.append(session)
        return _probe_url(session, url, timeout, cancel_event=cancel_event)

    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            for _ in range(max_rounds):
                if cancel_event is not None and cancel_event.is_set():
                    raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
                urls = [
                    f"https://{host.value}/{ManifestType.ASSET.value % (version + (i + 1) * test_multiplier, 'manifest_assetmanifest')}"
                    for i in range(max_test_amount)
                ]
                pending = {
                    pool.submit(_probe, url): index
                    for index, url in enumerate(urls)
                }
                results = [False] * len(urls)
                while pending:
                    if cancel_event is not None and cancel_event.is_set():
                        for future in pending:
                            future.cancel()
                        raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
                    completed, _ = wait(
                        tuple(pending),
                        timeout=0.1,
                        return_when=FIRST_COMPLETED,
                    )
                    for future in completed:
                        index = pending.pop(future)
                        results[index] = future.result()
                if cancel_event is not None and cancel_event.is_set():
                    raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
                if not any(results):
                    return version
                version += (max_test_amount - results[::-1].index(True)) * test_multiplier
    finally:
        for session in sessions:
            session.close()

    return version


def find_version_fallback(
    host: PricoHost,
    *,
    timeout: float = 12.0,
    cancel_event: threading.Event | None = None,
) -> int:
    if cancel_event is not None and cancel_event.is_set():
        raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
    if host == PricoHost.JP:
        with requests.Session() as session:
            resp = session.get(
                "https://redive.estertion.win/last_version_jp.json",
                timeout=timeout,
            )
            resp.raise_for_status()
            if cancel_event is not None and cancel_event.is_set():
                raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
            latest = resp.json()
        if cancel_event is not None and cancel_event.is_set():
            raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
        return int(latest["TruthVersion"])
    raise RuntimeError(f"Could not find version for unsupported host: {host.name}")


def _load_version_cache(path) -> dict[str, int]:
    """Load only positive integer TruthVersion values from a JSON object."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}

    versions: dict[str, int] = {}
    for key, value in raw.items():
        # JSON floats must not be truncated (e.g. 10070000.9 -> 10070000).
        # Accept native integers and digit-only strings for legacy cache files.
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            parsed = value
        elif isinstance(value, str) and value.strip().isdigit():
            try:
                parsed = int(value.strip())
            except (TypeError, ValueError, OverflowError):
                continue
        else:
            continue
        if parsed > 0:
            versions[str(key)] = parsed
    return versions


def get_cached_version(host: PricoHost) -> int | None:
    path = runtime_state_path("versions.json")
    if not path.exists():
        return None
    with _VERSION_CACHE_LOCK:
        return _load_version_cache(path).get(host.value)


def get_latest_version(
    host: PricoHost,
    *,
    on_log: Callable[[str, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> int:
    def _log(level: str, msg: str) -> None:
        if on_log is not None:
            on_log(level, msg)
        else:
            print(msg)

    if cancel_event is not None and cancel_event.is_set():
        raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
    _log("info", "Detecting the latest TruthVersion from the CDN...")
    default_version = 10068510
    path = runtime_state_path("versions.json")
    with _VERSION_CACHE_LOCK:
        versions = _load_version_cache(path)
    cached_version = versions.get(host.value)
    if cached_version is not None:
        default_version = cached_version

    # Only persist a value if it came from an authoritative fallback endpoint,
    # a previously verified cache entry, or a successful CDN manifest probe.
    cache_verified = cached_version is not None
    version: int | None = None
    try:
        fallback_ver = find_version_fallback(host, cancel_event=cancel_event)
        if fallback_ver >= default_version:
            default_version = fallback_ver
            cache_verified = True
        version = fallback_ver
    except VersionDetectionCancelled:
        raise
    except Exception:
        pass

    try:
        probed = find_version(host, default_version, cancel_event=cancel_event)
        if version is None or probed >= version:
            version = probed
        if probed > default_version:
            cache_verified = True
    except VersionDetectionCancelled:
        raise
    except Exception as exc:
        if version is None:
            if cached_version is not None:
                _log(
                    "warn",
                    f"Unable to contact version server ({exc}). Using cached version: {cached_version}",
                )
                return cached_version
            _log("warn", f"Version probe failed ({exc}); trying fallback endpoint...")
            version = find_version_fallback(host, cancel_event=cancel_event)

    assert version is not None
    if cancel_event is not None and cancel_event.is_set():
        raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
    if not cache_verified:
        _log(
            "warn",
            f"Unable to verify a newer TruthVersion for {host.value}; using built-in default {version} without caching it.",
        )
        return version
    # Merge under the lock so concurrent host probes do not discard each
    # other's cache entries, and replace atomically so interruption cannot
    # leave a partially written versions.json.
    with _VERSION_CACHE_LOCK:
        if cancel_event is not None and cancel_event.is_set():
            raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
        versions = _load_version_cache(path)
        versions[host.value] = version
        temporary = path.with_name(f".{path.name}.{get_ident()}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(json.dumps(versions, indent=2), encoding="utf-8")
            temporary.replace(path)
        except OSError:
            pass
        finally:
            temporary.unlink(missing_ok=True)
    _log("success", f"Active TruthVersion: {version}")
    return version
