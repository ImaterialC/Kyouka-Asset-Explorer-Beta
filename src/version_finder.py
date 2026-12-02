from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, local
from typing import Callable

import requests

from .config import ManifestType, PricoHost, runtime_state_path


def _probe_url(session: requests.Session, url: str, timeout: float = 8.0) -> bool:
    try:
        resp = session.head(url, timeout=timeout)
        if resp.status_code == 200:
            return True
        if resp.status_code in (403, 405):
            resp_get = session.get(url, timeout=timeout, stream=True)
            resp_get.close()
            return resp_get.status_code == 200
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
        session = getattr(thread_state, "session", None)
        if session is None:
            session = requests.Session()
            session.headers.update({"User-Agent": "PAE-VersionFinder/2.1"})
            thread_state.session = session
            with sessions_lock:
                sessions.append(session)
        return _probe_url(session, url, timeout)

    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            for _ in range(max_rounds):
                if cancel_event is not None and cancel_event.is_set():
                    return version
                urls = [
                    f"https://{host.value}/{ManifestType.ASSET.value % (version + (i + 1) * test_multiplier, 'manifest_assetmanifest')}"
                    for i in range(max_test_amount)
                ]
                results = list(pool.map(_probe, urls))
                if not any(results):
                    return version
                version += (max_test_amount - results[::-1].index(True)) * test_multiplier
    finally:
        for session in sessions:
            session.close()

    return version


def find_version_fallback(host: PricoHost, *, timeout: float = 12.0) -> int:
    if host == PricoHost.JP:
        with requests.Session() as session:
            resp = session.get(
                "https://redive.estertion.win/last_version_jp.json",
                timeout=timeout,
            )
            resp.raise_for_status()
            latest = resp.json()
        return int(latest["TruthVersion"])
    raise RuntimeError(f"Could not find version for unsupported host: {host.name}")


def get_cached_version(host: PricoHost) -> int | None:
    path = runtime_state_path("versions.json")
    if not path.exists():
        return None
    try:
        versions = json.loads(path.read_text(encoding="utf-8"))
        val = versions.get(host.value)
        return int(val) if val is not None else None
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return None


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

    _log("info", "Detecting the latest TruthVersion from the CDN...")
    default_version = 10068510
    versions: dict[str, int] = {}
    path = runtime_state_path("versions.json")
    cached_version: int | None = None
    if path.exists():
        try:
            versions = json.loads(path.read_text(encoding="utf-8"))
            if host.value in versions:
                cached_version = int(versions[host.value])
                default_version = cached_version
        except (OSError, json.JSONDecodeError, ValueError):
            versions = {}

    version: int | None = None
    try:
        fallback_ver = find_version_fallback(host)
        if fallback_ver > default_version:
            default_version = fallback_ver
        version = fallback_ver
    except Exception:
        pass

    try:
        probed = find_version(host, default_version, cancel_event=cancel_event)
        if version is None or probed >= version:
            version = probed
    except Exception as exc:
        if version is None:
            if cached_version is not None:
                _log(
                    "warn",
                    f"Unable to contact version server ({exc}). Using cached version: {cached_version}",
                )
                return cached_version
            _log("warn", f"Version probe failed ({exc}); trying fallback endpoint...")
            version = find_version_fallback(host)

    assert version is not None
    versions[host.value] = version
    try:
        path.write_text(json.dumps(versions, indent=2), encoding="utf-8")
    except OSError:
        pass
    _log("success", f"Active TruthVersion: {version}")
    return version
