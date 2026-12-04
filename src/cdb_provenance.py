"""Atomic provenance reports for read-only raw CDB acquisition."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from uuid import uuid4

from . import __version__
from .config import Config
from .downloader import DownloadIntegrityError
from .files.cdb_file import CdbFile
from .path_safety import resolve_output_path


def _hash_cdb_file(path: Path) -> tuple[int, str, str]:
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            md5.update(chunk)
            sha256.update(chunk)
    return size, md5.hexdigest(), sha256.hexdigest()


def write_cdb_provenance_report(
    targets: Iterable[tuple[CdbFile, str, str, str]],
    *,
    output_dir: Path | str,
    truth_version: int,
) -> tuple[Path, int]:
    """Write one atomic batch report; each tuple is (file, status, retrieved UTC, error)."""
    rows: list[dict[str, object]] = []
    integrity_failures = 0
    retrieved_at_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
    root = Path(output_dir).expanduser()

    for item, status, item_retrieved_at, error in targets:
        actual_size: int | None = None
        actual_md5 = ""
        sha256 = ""
        integrity_status = "not_downloaded"
        target_error = str(error or "")
        if status in {"downloaded", "skipped"}:
            try:
                actual_size, actual_md5, sha256 = _hash_cdb_file(item.path)
                if actual_size != item.size:
                    raise DownloadIntegrityError(
                        f"Local size mismatch for {item.name}: expected {item.size}, got {actual_size}."
                    )
                if actual_md5 != item.content_md5:
                    raise DownloadIntegrityError(
                        f"Local content MD5 mismatch for {item.name}: expected "
                        f"{item.content_md5}, got {actual_md5}."
                    )
                integrity_status = "verified"
            except (OSError, DownloadIntegrityError) as exc:
                integrity_status = "failed"
                target_error = str(exc)
                integrity_failures += 1

        try:
            local_relative = item.path.resolve().relative_to(root.resolve()).as_posix()
        except (OSError, ValueError):
            local_relative = item.path.as_posix()
        rows.append(
            {
                "manifest_name": item.manifest_name,
                "truth_version": item.truth_version,
                "raw_cdn_path": item.raw_path,
                "pool_token": item.hash,
                "expected_size": item.size,
                "content_md5": item.content_md5,
                "local_path": local_relative,
                "actual_local_size": actual_size,
                "actual_local_md5": actual_md5,
                "actual_local_sha256": sha256,
                "download_status": status,
                "integrity_status": integrity_status,
                "retrieval_utc": item_retrieved_at or retrieved_at_utc,
                "error": target_error,
            }
        )

    report = {
        "schema_version": 1,
        "application_version": __version__,
        "truth_version": int(truth_version),
        "platform": Config.host.name,
        "cdn_host": Config.host.value,
        "manifest_names": sorted({str(row["manifest_name"]) for row in rows}),
        "generated_utc": retrieved_at_utc,
        "targets": rows,
    }
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    filename = f"cdb-acquisition-{stamp}-{uuid4().hex[:8]}.json"
    destination = resolve_output_path(
        root,
        Path("reports") / "cdb-acquisition" / filename,
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination, integrity_failures
