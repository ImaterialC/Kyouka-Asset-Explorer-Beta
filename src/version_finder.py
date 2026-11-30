from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from .config import ManifestType, PricoHost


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
    max_rounds: int = 50,
    timeout: float = 8.0,
) -> int:
    max_test_amount = 30
    test_multiplier = 10
    version = default_version

    with requests.Session() as session:
        session.headers.update({"User-Agent": "PAE-VersionFinder/2.0"})
        with ThreadPoolExecutor(max_workers=10) as pool:
            for _ in range(max_rounds):
                urls = [
                    f"https://{host.value}/{ManifestType.ASSET.value % (version + (i + 1) * test_multiplier, 'manifest_assetmanifest')}"
                    for i in range(max_test_amount)
                ]
                results = list(
                    pool.map(lambda u: _probe_url(session, u, timeout), urls)
                )
                if not any(results):
                    return version
                version += (max_test_amount - results[::-1].index(True)) * test_multiplier

    return version


def find_version_fallback(host: PricoHost, *, timeout: float = 15.0) -> int:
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


def get_latest_version(host: PricoHost) -> int:
    print("Finding latest version...")
    default_version = 10068510
    versions: dict[str, int] = {}
    path = Path("versions.json")
    if path.exists():
        try:
            versions = json.loads(path.read_text(encoding="utf-8"))
            default_version = int(versions.get(host.value, default_version))
        except (OSError, json.JSONDecodeError, ValueError):
            versions = {}

    version: int | None = None
    # Try fast fallback endpoint first when cached version is likely very old,
    # then probe forward from whichever version is newer.
    try:
        fallback_ver = find_version_fallback(host)
        if fallback_ver > default_version:
            default_version = fallback_ver
        version = fallback_ver
    except Exception:
        pass

    try:
        probed = find_version(host, default_version)
        if version is None or probed >= version:
            version = probed
    except Exception as exc:
        if version is None:
            print(f"[WARN] Version probe failed ({exc}); retrying fallback...")
            version = find_version_fallback(host)

    versions[host.value] = version
    try:
        path.write_text(json.dumps(versions, indent=2), encoding="utf-8")
    except OSError:
        pass
    print(f"version={version}")
    return version
