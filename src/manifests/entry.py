from __future__ import annotations

import re
from dataclasses import dataclass


_MD5_RE = re.compile(r"^[0-9a-fA-F]{32}$")


@dataclass(frozen=True)
class ManifestEntry:
    """One CDN manifest row with its download token and byte checksum separated."""

    path: str
    content_md5: str
    cdn_pool_token: str
    size: int


def parse_manifest_entry(row: str) -> ManifestEntry | None:
    """Parse one legacy (5-column) or current (6+-column) CDN manifest row.

    Legacy rows use the same 32-character hash for both the pool URL and MD5.
    Current rows split this into field 2 (content MD5) and field 3 (pool token).
    Any trailing fields are ignored, as in the upstream manifest readers.
    """
    line = str(row or "").strip()
    if not line:
        return None

    parts = [part.strip() for part in line.split(",")]
    if len(parts) < 5:
        return None

    if len(parts) == 5:
        raw_path, legacy_hash, _stage, raw_size, _unused = parts
        content_md5 = legacy_hash
        pool_token = legacy_hash
    else:
        raw_path, content_md5, pool_token, _stage, raw_size, *_extra = parts

    if not raw_path:
        raise ValueError(f"Manifest row has an empty resource path: {line!r}")
    if not pool_token:
        raise ValueError(f"Manifest row has an empty CDN pool token: {line!r}")

    content_md5 = content_md5.casefold()
    if not _MD5_RE.fullmatch(content_md5):
        raise ValueError(
            f"Manifest row for {raw_path!r} must contain a valid 32-character content MD5; got {content_md5!r}"
        )

    try:
        size = int(raw_size)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Manifest row for {raw_path!r} has an invalid size: {raw_size!r}"
        ) from exc
    if size < 0:
        raise ValueError(f"Manifest row for {raw_path!r} has a negative size.")

    return ManifestEntry(
        path=raw_path,
        content_md5=content_md5,
        cdn_pool_token=pool_token,
        size=size,
    )
