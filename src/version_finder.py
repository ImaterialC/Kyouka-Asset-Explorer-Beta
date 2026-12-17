from __future__ import annotations

import json
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from threading import Lock, get_ident, local
from typing import Callable, Literal

import requests

from .config import ManifestType, PricoHost, runtime_state_path


_VERSION_CACHE_LOCK = Lock()
# Only the GUI automatic worker reserves this slot. Foreground discovery
# remains independent even when its predecessor is stuck inside requests.
_AUTOMATIC_SLOT = Lock()
_issued: dict[PricoHost, int] = {}
_published: dict[PricoHost, int] = {}


@dataclass(frozen=True)
class _VersionResult:
    host: PricoHost
    sequence: int
    version: int
    source: Literal["endpoint", "manifest", "cache", "builtin"]
    diagnostic: str = ""

    @property
    def confirmed(self) -> bool:
        return self.source in {"endpoint", "manifest"}


def _issue_sequence(host: PricoHost) -> int:
    with _VERSION_CACHE_LOCK:
        _issued[host] = _issued.get(host, 0) + 1
        return _issued[host]


def _check_cancel(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")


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


def _candidate_urls(host: PricoHost, version: int) -> list[str]:
    return [
        f"https://{host.value}/{ManifestType.ASSET.value % (version + i * 10, 'manifest_assetmanifest')}"
        for i in range(1, 31)
    ]


def _serial_scan(host: PricoHost, version: int, cancel_event: threading.Event | None) -> int:
    """Run entirely on the startup daemon. Executor threads are joined at exit."""
    with requests.Session() as session:
        session.headers.update({"User-Agent": "PAE-VersionFinder/2.1"})
        for _ in range(40):
            highest = version
            for index, url in enumerate(_candidate_urls(host, version), 1):
                _check_cancel(cancel_event)
                if _probe_url(session, url, cancel_event=cancel_event):
                    highest = version + index * 10
            if highest == version:
                break
            version = highest
    return version


def find_version(
    host: PricoHost,
    default_version: int,
    *,
    max_rounds: int = 40,
    timeout: float = 8.0,
    cancel_event: threading.Event | None = None,
) -> int:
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
        with ThreadPoolExecutor(max_workers=9 if _AUTOMATIC_SLOT.locked() else 10) as pool:
            for _ in range(max_rounds):
                if cancel_event is not None and cancel_event.is_set():
                    raise VersionDetectionCancelled("TruthVersion detection cancelled by user.")
                urls = _candidate_urls(host, version)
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
                version += (len(urls) - results[::-1].index(True)) * 10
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
        value = latest.get("TruthVersion") if isinstance(latest, dict) else None
        if isinstance(value, str) and value.isascii() and value.isdecimal():
            value = int(value)
        if type(value) is not int or value <= 0:
            raise ValueError("Invalid TruthVersion from version endpoint.")
        return value
    raise RuntimeError(f"Could not find version for unsupported host: {host.name}")


def _load_version_cache(path, *, writing: bool = False) -> dict[str, int]:
    """Load only positive integer TruthVersion values from a JSON object."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except OSError:
        if writing:
            raise
        return {}
    except (TypeError, ValueError):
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
    with _VERSION_CACHE_LOCK:
        return _load_version_cache(runtime_state_path("versions.json")).get(host.value)


def _discover_version(
    host: PricoHost,
    *,
    cancel_event: threading.Event | None,
    automatic: bool = False,
    sequence: int | None = None,
) -> _VersionResult:
    """Select evidence for the exact candidate. Never publish a probe here."""
    _check_cancel(cancel_event)
    if sequence is None:
        sequence = _issue_sequence(host)
    cached = get_cached_version(host)
    result = _VersionResult(host, sequence, cached or 10068510, "cache" if cached else "builtin")
    try:
        endpoint = find_version_fallback(host, cancel_event=cancel_event)
        if cached is None or endpoint >= cached:
            result = _VersionResult(host, sequence, endpoint, "endpoint")
        else:
            result = replace(result, diagnostic=f"Endpoint {endpoint} is older than cache {cached}.")
    except VersionDetectionCancelled:
        raise
    except Exception as exc:
        result = replace(result, diagnostic=f"Endpoint unavailable ({type(exc).__name__}).")

    _check_cancel(cancel_event)
    try:
        scan = _serial_scan if automatic else find_version
        probed = scan(host, result.version, cancel_event=cancel_event)
        # Both scans return the search seed when no manifest returned HTTP 200.
        if probed > result.version:
            result = _VersionResult(host, sequence, probed, "manifest")
    except VersionDetectionCancelled:
        raise
    except Exception as exc:
        if result.source == "builtin" and not automatic:
            # Preserve the public API's last-chance endpoint retry.
            _check_cancel(cancel_event)
            result = _VersionResult(
                host, sequence, find_version_fallback(host, cancel_event=cancel_event), "endpoint"
            )
        else:
            result = replace(result, diagnostic=f"Manifest check failed ({type(exc).__name__}).")
    _check_cancel(cancel_event)
    return result


def _publish_version(
    result: _VersionResult, cancel_event: threading.Event | None = None,
) -> _VersionResult:
    """Serialize accepted GUI and compatibility callers, with no network under the lock."""
    host = result.host
    with _VERSION_CACHE_LOCK:
        _check_cancel(cancel_event)
        path = runtime_state_path("versions.json")
        temporary = path.with_name(f".{path.name}.{get_ident()}.tmp")
        try:
            versions = _load_version_cache(path, writing=True)
            current = versions.get(host.value)
            stale = result.sequence <= _published.get(host, 0)
            if current is not None and (current > result.version or (stale and current != result.version)):
                return replace(result, version=current, source="cache",
                               diagnostic="A newer cache publication took precedence.")
            if not result.confirmed or stale:
                return result
            if current != result.version:
                path.parent.mkdir(parents=True, exist_ok=True)
                versions[host.value] = result.version
                temporary.write_text(json.dumps(versions, indent=2), encoding="utf-8")
                _check_cancel(cancel_event)
                temporary.replace(path)
            _published[host] = result.sequence
        except OSError as exc:
            return replace(result, diagnostic=f"Version cache update failed ({type(exc).__name__}).")
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
    return result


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

    _check_cancel(cancel_event)
    _log("info", "Detecting the latest TruthVersion from the CDN...")
    result = _publish_version(_discover_version(host, cancel_event=cancel_event), cancel_event)
    if result.diagnostic:
        _log("warn", result.diagnostic)
    if result.confirmed:
        _log("success", f"Active TruthVersion: {result.version}")
    else:
        _log("warn", f"Unable to confirm live TruthVersion. Using {result.source}: {result.version}")
    return result.version
