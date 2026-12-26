from __future__ import annotations

import errno
import hashlib
import ipaddress
import json
import math
import os
import re
import shutil
import socket
import sqlite3
import tempfile
import threading
import time
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from http.client import HTTPSConnection
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterator, Mapping
from urllib.parse import unquote, urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
    getproxies,
)

from .config import (
    APP_ROOT,
    MASTER_CDB_DERIVED_FILENAME,
    MASTER_DB_FILENAME,
    MASTER_DB_SOURCE_CUSTOM,
    MASTER_DB_SOURCE_OFFICIAL_CDB,
    MASTER_DB_SOURCE_ROBO_NINON,
    DownloadMode,
    PricoHost,
    RuntimeSettings,
    get_master_db_path,
)
from .metadata_catalog import validate_metadata_connection
from .path_safety import build_sqlite_file_uri


ROBONINON_DATABASE_URL = "https://roboninon.win/db/download"
OFFICIAL_CDB_SOURCE_URL = f"https://{PricoHost.JP.value}/dl/Resources"

# The documented 10071800 mirror snapshot is about 107 MiB; 512 MiB leaves
# substantial growth headroom while still bounding an untrusted/malformed response.
MAX_MASTER_DB_DOWNLOAD_BYTES = 512 * 1024 * 1024


def _validate_https_endpoint(url: str, *, context: str) -> None:
    """Require HTTPS, a host, a valid port, and no embedded credentials."""
    try:
        parsed = urlsplit(str(url).strip())
        port = parsed.port
        valid = (
            parsed.scheme.casefold() == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and (port is None or 1 <= port <= 65535)
        )
    except ValueError:
        valid = False
    if not valid:
        raise DatabaseUpdateError(
            f"{context} must use HTTPS and include a valid hostname without embedded credentials."
        )


def _resolve_public_addresses(host: str, port: int) -> tuple[str, ...]:
    """Resolve every A/AAAA destination and reject the host if any result is non-global."""
    normalized_host = str(host or "").strip()
    if not normalized_host:
        raise DatabaseUpdateError("Master DB HTTPS endpoint has no hostname.")

    try:
        literal = ipaddress.ip_address(normalized_host)
        resolved = (literal,)
    except ValueError:
        try:
            results = socket.getaddrinfo(
                normalized_host,
                int(port),
                type=socket.SOCK_STREAM,
            )
        except OSError as exc:
            raise DatabaseUpdateError(
                f"Could not resolve Master DB host {normalized_host!r}: {exc}"
            ) from exc
        resolved_values: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
        for result in results:
            try:
                address = ipaddress.ip_address(result[4][0])
            except (IndexError, TypeError, ValueError) as exc:
                raise DatabaseUpdateError(
                    f"DNS for Master DB host {normalized_host!r} returned an invalid address."
                ) from exc
            if isinstance(address, ipaddress.IPv6Address):
                if address.scope_id:
                    raise DatabaseUpdateError(
                        f"Master DB host {normalized_host!r} resolved to a scoped IPv6 address."
                    )
                if address.ipv4_mapped is not None:
                    address = address.ipv4_mapped
            resolved_values.append(address)
        resolved = tuple(resolved_values)

    if not resolved:
        raise DatabaseUpdateError(
            f"Master DB host {normalized_host!r} did not resolve to any IP address."
        )

    unique: list[str] = []
    for address in resolved:
        if isinstance(address, ipaddress.IPv6Address):
            if (
                address.scope_id
                or address.sixtofour is not None
                or address.teredo is not None
                or any(address in prefix for prefix in _NAT64_PREFIXES)
            ):
                raise DatabaseUpdateError(
                    f"Master DB host {normalized_host!r} resolved to a scoped or translated IPv6 address."
                )
            if address.ipv4_mapped is not None:
                address = address.ipv4_mapped
        if not address.is_global:
            raise DatabaseUpdateError(
                f"Master DB host {normalized_host!r} resolved to a non-public address "
                f"({address}); private, loopback, link-local, reserved, and shared ranges are blocked."
            )
        value = str(address)
        if value not in unique:
            unique.append(value)
    return tuple(unique)


def _pinned_https_connection_class(
    addresses: tuple[str, ...],
) -> type[HTTPSConnection]:
    """Create a TLS connection class that connects only to the IPs validated for this hop."""
    class PinnedHTTPSConnection(HTTPSConnection):
        def __init__(self, host: str, *args, **kwargs) -> None:
            super().__init__(host, *args, **kwargs)
            # HTTPSConnection still uses self.host for SNI and certificate checks;
            # only the socket destination is replaced with the validated IP list.
            self._create_connection = self._connect_to_validated_ip

        def _connect_to_validated_ip(self, address, timeout=None, source_address=None):
            failures: list[OSError] = []
            for ip_address in addresses:
                try:
                    return socket.create_connection(
                        (ip_address, address[1]),
                        timeout,
                        source_address,
                    )
                except OSError as exc:
                    failures.append(exc)
            if failures:
                raise failures[-1]
            raise OSError("No validated public IP address is available for this HTTPS host.")

    return PinnedHTTPSConnection


class _PinnedHTTPSHandler(HTTPSHandler):
    """Resolve and pin every HTTPS request/redirect hop before opening its TLS socket."""

    def https_open(self, request):
        _validate_https_endpoint(
            request.full_url,
            context="Master DB request URL",
        )
        parsed = urlsplit(request.full_url)
        host = parsed.hostname or ""
        port = parsed.port or 443
        addresses = _resolve_public_addresses(host, port)
        connection_class = _pinned_https_connection_class(addresses)
        return self.do_open(
            connection_class,
            request,
            context=getattr(self, "_context", None),
            # Older urllib versions may not expose this optional handler field.
            # Leaving it unset preserves HTTPSConnection's secure default context.
            check_hostname=getattr(self, "_check_hostname", None),
        )


class _HTTPSOnlyRedirectHandler(HTTPRedirectHandler):
    """Allow cross-host HTTPS redirects, but never downgrade or embed URL credentials."""

    def redirect_request(self, request, file_pointer, code, message, headers, newurl):
        _validate_https_endpoint(newurl, context="Master DB redirect target")
        return super().redirect_request(
            request,
            file_pointer,
            code,
            message,
            headers,
            newurl,
        )


def _open_https_url(request: Request, *, timeout: int):
    """Open a direct, IP-pinned HTTPS request with safe redirect handling.

    Proxy use is rejected because a proxy would resolve/connect to the target on
    our behalf and bypass the per-hop destination pinning performed here.
    """
    _validate_https_endpoint(request.full_url, context="Master DB source")
    configured_proxies = {
        key: value
        for key, value in getproxies().items()
        if key.casefold() in {"http", "https", "all"} and value
    }
    if configured_proxies:
        raise DatabaseUpdateError(
            "Master DB downloads require a direct connection for destination-IP validation; "
            "environment/system HTTP proxies are not supported by this secure request path."
        )
    opener = build_opener(
        ProxyHandler({}),
        _HTTPSOnlyRedirectHandler(),
        _PinnedHTTPSHandler(),
    )
    return opener.open(request, timeout=timeout)


def master_db_source_details(settings: object | None = None) -> tuple[str, str]:
    """Resolve a saved provider choice to its display name and endpoint URL."""
    source = str(
        getattr(settings, "master_db_source", MASTER_DB_SOURCE_OFFICIAL_CDB)
        or MASTER_DB_SOURCE_OFFICIAL_CDB
    )
    if source == MASTER_DB_SOURCE_OFFICIAL_CDB:
        return "Official Direct CDN (0003.cdb)", OFFICIAL_CDB_SOURCE_URL
    if source == MASTER_DB_SOURCE_ROBO_NINON:
        return "Third-Party Mirror", ROBONINON_DATABASE_URL
    if source == MASTER_DB_SOURCE_CUSTOM:
        url = str(getattr(settings, "master_db_custom_url", "") or "").strip()
        _validate_https_endpoint(url, context="Custom Master DB source")
        return "Custom source", url
    raise DatabaseUpdateError(f"Unknown Master DB source: {source!r}")


MASTER_DB_PATH = APP_ROOT / MASTER_DB_FILENAME
MASTER_CDB_DERIVED_PATH = APP_ROOT / MASTER_CDB_DERIVED_FILENAME
USER_AGENT = "KyoukaAssetExplorer/1.1 (+https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta)"
MIN_EXPECTED_TABLES = 50
MIN_DERIVED_TABLES = 15
_BUNDLED_DATABASE_PATTERN = re.compile(
    r"^PriconneMasterDatabase_(\d{8})\.db$", re.IGNORECASE
)
_NAT64_PREFIXES = (
    ipaddress.IPv6Network("64:ff9b::/96"),
    ipaddress.IPv6Network("64:ff9b:1::/48"),
)


def bundled_database_candidates(app_root: Path | str = APP_ROOT) -> tuple[Path, ...]:
    """Return versioned repository database snapshots, newest filename version first."""
    root = Path(app_root)
    candidates = [
        path for path in root.glob("PriconneMasterDatabase_*.db")
        if path.is_file() and _BUNDLED_DATABASE_PATTERN.match(path.name)
    ]
    candidates.sort(
        key=lambda path: _BUNDLED_DATABASE_PATTERN.match(path.name).group(1),
        reverse=True,
    )
    return tuple(candidates)

REQUIRED_TABLE_COLUMNS: dict[str, set[str]] = {
    "unit_data": {"unit_id", "prefab_id", "prefab_id_battle", "motion_type"},
    "unit_enemy_data": {"unit_id", "prefab_id", "motion_type"},
}


class DatabaseUpdateError(RuntimeError):
    """Raised when the remote master database cannot be safely installed."""


class DatabaseUpdateCancelledError(DatabaseUpdateError):
    """Raised when a user cancels a Master DB check or download."""


def _raise_if_cancelled(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise DatabaseUpdateCancelledError("Master DB update cancelled.")


_MASTER_DB_UPDATE_THREAD_LOCK = threading.RLock()

MASTER_DB_UPDATE_SCHEMA_VERSION = 1


def _validate_lock_timeout(timeout: float | None) -> float | None:
    if timeout is None:
        return None
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("Master DB lock timeout must be a positive finite number.")  # noqa: TRY004
    value = float(timeout)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Master DB lock timeout must be a positive finite number.")
    return value


def _dedupe_warnings(messages: Any) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for raw in messages or ():
        text = str(raw or "").strip()
        if text and text not in seen:
            seen.add(text)
            ordered.append(text)
    return tuple(ordered)


@dataclass(frozen=True)
class MasterDbUpdateResult:
    """Structured outcome returned by ``DatabaseUpdater.ensure_latest_detailed()``."""

    status: str
    updated: bool
    provider: str
    db_path: Path
    previous_truth_version: str | None = None
    truth_version: str | None = None
    previous_sha256: str | None = None
    sha256: str | None = None
    adapter_schema_version: int | None = None
    adapter_contract_sha256: str | None = None
    table_count: int | None = None
    rsa_signature_status: str | None = None
    aes_gcm_status: str | None = None
    warnings: tuple[str, ...] = ()
    error: str | None = None

    def to_json_dict(self, *, application_version: str) -> dict[str, Any]:
        return {
            "schema_version": MASTER_DB_UPDATE_SCHEMA_VERSION,
            "application_version": str(application_version),
            "status": self.status,
            "updated": bool(self.updated),
            "provider": self.provider,
            "db_path": str(self.db_path),
            "previous_truth_version": self.previous_truth_version,
            "truth_version": self.truth_version,
            "previous_sha256": self.previous_sha256,
            "sha256": self.sha256,
            "adapter_schema_version": self.adapter_schema_version,
            "adapter_contract_sha256": self.adapter_contract_sha256,
            "table_count": self.table_count,
            "rsa_signature_status": self.rsa_signature_status,
            "aes_gcm_status": self.aes_gcm_status,
            "warnings": list(self.warnings),
            "error": self.error,
        }


@contextmanager
def _master_db_update_lock(
    db_path: Path | str,
    cancel_event: threading.Event | None = None,
    *,
    timeout: float | None = None,
) -> Iterator[None]:
    """Serialize one canonical Master DB update across threads and processes."""
    timeout_val = _validate_lock_timeout(timeout)
    deadline = (time.monotonic() + timeout_val) if timeout_val is not None else None
    canonical_path = Path(db_path).expanduser().resolve()
    lock_path = canonical_path.with_name(f".{canonical_path.name}.update.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    # File locks alone have platform-specific thread semantics. Keep one local
    # RLock as well, while still using an OS lock for independent app processes.
    while True:
        _raise_if_cancelled(cancel_event)
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise DatabaseUpdateError(
                    f"Timed out after {timeout_val:g}s waiting for Master DB update lock ({lock_path.name})."
                )
            wait_s = min(0.05, remaining)
        else:
            wait_s = 0.05
        if _MASTER_DB_UPDATE_THREAD_LOCK.acquire(timeout=wait_s):
            break
    try:
        with lock_path.open("a+b") as lock_file:
            acquired = False
            if os.name == "nt":
                import msvcrt

                while not acquired:
                    _raise_if_cancelled(cancel_event)
                    lock_file.seek(0)
                    try:
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                        acquired = True
                    except OSError as exc:
                        if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                            raise
                        _raise_if_cancelled(cancel_event)
                        if deadline is not None:
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                raise DatabaseUpdateError(
                                    f"Timed out after {timeout_val:g}s waiting for Master DB update lock ({lock_path.name})."
                                ) from exc
                            time.sleep(min(0.05, max(0.005, remaining)))
                        else:
                            time.sleep(0.05)
            else:
                import fcntl

                while not acquired:
                    _raise_if_cancelled(cancel_event)
                    try:
                        fcntl.flock(
                            lock_file.fileno(),
                            fcntl.LOCK_EX | fcntl.LOCK_NB,
                        )
                        acquired = True
                    except BlockingIOError as exc:
                        _raise_if_cancelled(cancel_event)
                        if deadline is not None:
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                raise DatabaseUpdateError(
                                    f"Timed out after {timeout_val:g}s waiting for Master DB update lock ({lock_path.name})."
                                ) from exc
                            time.sleep(min(0.05, max(0.005, remaining)))
                        else:
                            time.sleep(0.05)
                    except OSError as exc:
                        if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                            raise
                        _raise_if_cancelled(cancel_event)
                        if deadline is not None:
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                raise DatabaseUpdateError(
                                    f"Timed out after {timeout_val:g}s waiting for Master DB update lock ({lock_path.name})."
                                ) from exc
                            time.sleep(min(0.05, max(0.005, remaining)))
                        else:
                            time.sleep(0.05)
            try:
                _raise_if_cancelled(cancel_event)
                yield
            finally:
                if os.name == "nt":
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
    finally:
        _MASTER_DB_UPDATE_THREAD_LOCK.release()


def _write_atomic_backup(source: Path, backup_path: Path) -> None:
    """Replace the backup entry without ever opening a planted link for writing."""
    if backup_path.is_dir():
        raise IsADirectoryError(backup_path)
    fd, name = tempfile.mkstemp(
        prefix=f".{backup_path.name}.", suffix=".bak.tmp", dir=backup_path.parent
    )
    staged = Path(name)
    try:
        with os.fdopen(fd, "wb") as dst, source.open("rb") as src:
            shutil.copyfileobj(src, dst, length=1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
        os.replace(staged, backup_path)
    finally:
        staged.unlink(missing_ok=True)


def _create_unique_staging_path(destination: Path, *, suffix: str) -> Path:
    """Create a unique staging file next to its destination for atomic promotion."""
    descriptor, filename = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=suffix,
        dir=destination.parent,
    )
    try:
        os.close(descriptor)
    except Exception:
        Path(filename).unlink(missing_ok=True)
        raise
    return Path(filename)


def _enforce_master_db_download_limit(size_bytes: int, *, source: str) -> None:
    """Reject declared Master DB transfer sizes above the application safety ceiling."""
    if size_bytes > MAX_MASTER_DB_DOWNLOAD_BYTES:
        raise DatabaseUpdateError(
            f"Master DB {source} declares {size_bytes:,} bytes, exceeding the "
            f"{MAX_MASTER_DB_DOWNLOAD_BYTES:,}-byte application safety limit."
        )


@dataclass(frozen=True)
class RemoteDatabaseInfo:
    url: str
    filename: str = ""
    version: str = ""
    size_bytes: int = 0
    etag: str = ""
    last_modified: str = ""
    content_md5: str = ""
    pool_token: str = ""
    raw_path: str = ""
    provider: str = ""


@dataclass(frozen=True)
class DatabaseValidation:
    valid: bool
    message: str
    table_count: int = 0


def _header(headers: Mapping[str, str], name: str) -> str:
    wanted = name.casefold()
    for key, value in headers.items():
        if str(key).casefold() == wanted:
            return str(value)
    return ""


def parse_remote_database_info(
    headers: Mapping[str, str],
    url: str = ROBONINON_DATABASE_URL,
) -> RemoteDatabaseInfo:
    """Parse the versioned filename and transfer metadata from HTTP headers."""
    disposition = _header(headers, "Content-Disposition")
    filename = ""

    # Support both ordinary filename= and RFC 5987 filename*= forms.
    match = re.search(
        r"""filename\*\s*=\s*(?:UTF-8''|utf-8'')?([^;]+)""",
        disposition,
        flags=re.IGNORECASE,
    )
    if match:
        filename = unquote(match.group(1).strip().strip('"'))
    else:
        match = re.search(
            r"""filename\s*=\s*("[^"]+"|[^;]+)""",
            disposition,
            flags=re.IGNORECASE,
        )
        if match:
            filename = match.group(1).strip().strip('"')

    version_match = re.search(r"(?<!\d)(\d{8})(?!\d)", filename)
    length = _header(headers, "Content-Length")
    try:
        size_bytes = max(0, int(length)) if length else 0
    except ValueError:
        size_bytes = 0

    return RemoteDatabaseInfo(
        url=url,
        filename=filename,
        version=version_match.group(1) if version_match else "",
        size_bytes=size_bytes,
        etag=_header(headers, "ETag"),
        last_modified=_header(headers, "Last-Modified"),
    )


class DatabaseUpdater:
    """Fetch, validate, and atomically activate a selected Master DB provider."""

    def __init__(
        self,
        db_path: Path | str = MASTER_DB_PATH,
        *,
        remote_url: str = ROBONINON_DATABASE_URL,
        source_name: str = "Third-Party Mirror",
        timeout: int = 30,
        provider: str = "",
        settings: object | None = None,
        certificate_path: Path | str | None = None,
        tally_path: Path | str | None = None,
    ) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.remote_url = str(remote_url).strip()
        _validate_https_endpoint(self.remote_url, context="Master DB source")
        resolved_provider = str(provider or "").strip()
        if not resolved_provider:
            if self.remote_url == OFFICIAL_CDB_SOURCE_URL:
                resolved_provider = MASTER_DB_SOURCE_OFFICIAL_CDB
            elif self.remote_url == ROBONINON_DATABASE_URL:
                resolved_provider = MASTER_DB_SOURCE_ROBO_NINON
            else:
                resolved_provider = MASTER_DB_SOURCE_CUSTOM
        self.provider = resolved_provider
        if self.provider == MASTER_DB_SOURCE_OFFICIAL_CDB and source_name in (
            "Third-Party Mirror",
            "Robo Ninon",
        ):
            source_name = "Official Direct CDN (0003.cdb)"
        self.source_name = str(source_name).strip() or "Custom source"
        self.timeout = max(5, int(timeout))
        self.settings = settings
        self.certificate_path = Path(certificate_path).expanduser() if certificate_path else None
        self.tally_path = Path(tally_path).expanduser() if tally_path else None
        self.meta_path = self.db_path.with_name(self.db_path.name + ".meta.json")
        self.backup_path = self.db_path.with_name(self.db_path.name + ".bak")
        self._telemetry: Any = None

    def set_telemetry(self, telemetry: Any) -> None:
        """Attach an optional TransferTelemetryMailbox for download activity tracking."""
        self._telemetry = telemetry

    @contextmanager
    def _tracked_https_open(self, request: Request) -> Iterator[Any]:
        """Open a direct HTTPS request while tracking active HTTP activity in telemetry."""
        tel = getattr(self, "_telemetry", None)
        if tel is not None:
            tel.begin_http()
        try:
            with _open_https_url(request, timeout=self.timeout) as response:
                yield response
        finally:
            if tel is not None:
                tel.end_http()

    @classmethod
    def for_settings(
        cls,
        settings: object,
        db_path: Path | str | None = None,
        *,
        timeout: int = 30,
        certificate_path: Path | str | None = None,
        tally_path: Path | str | None = None,
    ) -> "DatabaseUpdater":
        """Build an updater for the provider saved in RuntimeSettings."""
        source = str(
            getattr(settings, "master_db_source", MASTER_DB_SOURCE_OFFICIAL_CDB)
            or MASTER_DB_SOURCE_OFFICIAL_CDB
        )
        source_name, remote_url = master_db_source_details(settings)
        resolved_path = Path(db_path) if db_path is not None else get_master_db_path(settings)
        return cls(
            resolved_path,
            remote_url=remote_url,
            source_name=source_name,
            timeout=timeout,
            provider=source,
            settings=settings,
            certificate_path=certificate_path,
            tally_path=tally_path,
        )

    def _log(
        self,
        callback: Callable[[str, str], None] | None,
        level: str,
        message: str,
    ) -> None:
        if callback:
            callback(level, message)
        else:
            print(f"[{level.upper()}] {message}")

    @staticmethod
    def validate_database_file(
        path: Path | str,
        *,
        min_tables: int = MIN_DERIVED_TABLES,
    ) -> DatabaseValidation:
        """Check SQLite integrity, expected table coverage, and Spine-required columns."""
        db_path = Path(path)
        if not db_path.is_file():
            return DatabaseValidation(False, "Database file does not exist.")
        try:
            if db_path.stat().st_size < 100:
                return DatabaseValidation(False, "Database file is unexpectedly small.")
            with db_path.open("rb") as stream:
                if stream.read(16) != b"SQLite format 3\x00":
                    return DatabaseValidation(False, "File is not a SQLite 3 database.")

            # URI mode prevents this validation pass from modifying the database.
            conn = sqlite3.connect(build_sqlite_file_uri(db_path, mode="ro"), uri=True)
            try:
                result = conn.execute("PRAGMA quick_check").fetchone()
                if not result or str(result[0]).casefold() != "ok":
                    return DatabaseValidation(
                        False, f"SQLite quick_check failed: {result!r}"
                    )

                table_rows = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
                table_names = {str(row[0]) for row in table_rows}
                table_count = len(table_names)
                required_min = max(1, int(min_tables))
                if table_count < required_min:
                    return DatabaseValidation(
                        False,
                        f"Only {table_count} tables found; expected at least "
                        f"{required_min} for a validated Master DB.",
                        table_count,
                    )

                for table_name, required_columns in REQUIRED_TABLE_COLUMNS.items():
                    if table_name not in table_names:
                        return DatabaseValidation(
                            False, f"Required table '{table_name}' is missing.", table_count
                        )
                    actual_columns = {
                        str(row[1])
                        for row in conn.execute(f'PRAGMA table_info("{table_name}")')
                    }
                    missing = sorted(required_columns - actual_columns)
                    if missing:
                        return DatabaseValidation(
                            False,
                            f"Table '{table_name}' is missing required columns: "
                            + ", ".join(missing),
                            table_count,
                        )

                metadata_ok, metadata_message = validate_metadata_connection(conn)
                if not metadata_ok:
                    return DatabaseValidation(
                        False, metadata_message, table_count
                    )
                return DatabaseValidation(
                    True,
                    f"SQLite quick_check passed; {table_count} tables, Spine dependencies, "
                    f"and core metadata coverage verified. {metadata_message}",
                    table_count,
                )
            finally:
                conn.close()
        except (OSError, sqlite3.Error, ValueError) as exc:
            return DatabaseValidation(False, f"SQLite validation failed: {exc}")

    def get_local_metadata(self) -> dict[str, object]:
        if not self.db_path.is_file():
            return {}
        try:
            raw = json.loads(self.meta_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _record_adopted_database(
        self,
        source_path: Path,
        validation: DatabaseValidation,
    ) -> None:
        """Record provenance/version when a legacy or bundled DB becomes master.db."""
        source_meta_path = source_path.with_name(source_path.name + ".meta.json")
        source_metadata: dict[str, object] = {}
        try:
            raw = json.loads(source_meta_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                source_metadata = raw
        except (OSError, json.JSONDecodeError):
            pass

        version_match = _BUNDLED_DATABASE_PATTERN.match(source_path.name)
        version = str(
            source_metadata.get("version")
            or (version_match.group(1) if version_match else "")
        )
        metadata = {
            **source_metadata,
            "source": source_metadata.get("source")
            or ("Repository database snapshot" if version_match else "Adopted local database"),
            "source_filename": source_path.name,
            "filename": source_metadata.get("filename") or source_path.name,
            "version": version,
            "size_bytes": self.db_path.stat().st_size,
            "table_count": validation.table_count,
            "adopted_from": str(source_path),
            "adopted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        temporary = _create_unique_staging_path(self.meta_path, suffix=".tmp")
        try:
            temporary.write_text(
                json.dumps(metadata, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            os.replace(temporary, self.meta_path)
        finally:
            temporary.unlink(missing_ok=True)

    def _downloader_settings(self) -> RuntimeSettings:
        if isinstance(self.settings, RuntimeSettings):
            return self.settings
        return RuntimeSettings(
            connect_timeout=self.timeout,
            read_timeout=max(self.timeout, 45),
        )

    def _cdb_cache_dir(self) -> Path:
        return self.db_path.parent / "cdb_cache"

    def _resolve_official_cdb_target(
        self,
        *,
        cancel_event: threading.Event | None = None,
    ) -> tuple[int, Any]:
        """Resolve TruthVersion and ``masterdata_master_0003.cdb`` from ``masterdata_assetmanifest``."""
        from .downloader import DownloadCancelledError, RobustDownloader
        from .files import CdbFile
        from .manifests import AssetManifest
        from .version_finder import VersionDetectionCancelled, get_latest_version

        _raise_if_cancelled(cancel_event)
        pinned_version = getattr(self.settings, "version", None) if self.settings is not None else None
        try:
            if isinstance(pinned_version, int) and not isinstance(pinned_version, bool) and pinned_version > 0:
                truth_version = int(pinned_version)
            else:
                truth_version = get_latest_version(PricoHost.JP, cancel_event=cancel_event)
        except VersionDetectionCancelled as exc:
            raise DatabaseUpdateCancelledError("Master DB update cancelled.") from exc
        except Exception as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise DatabaseUpdateCancelledError("Master DB update cancelled.") from exc
            raise DatabaseUpdateError(
                f"Unable to detect JP TruthVersion for {self.source_name}: {exc}"
            ) from exc

        _raise_if_cancelled(cancel_event)
        cache_dir = self._cdb_cache_dir()
        dl = RobustDownloader(
            self._downloader_settings(),
            cancel_event=cancel_event,
            telemetry=getattr(self, "_telemetry", None),
        )
        try:
            asset_manifest = AssetManifest(truth_version, downloader=dl, base_dir=cache_dir)
            master_manifest = next(
                (entry for entry in asset_manifest.files if entry.name == "masterdata_assetmanifest"),
                None,
            )
            if master_manifest is None:
                raise DatabaseUpdateError(
                    f"masterdata_assetmanifest was not found for TruthVersion {truth_version}."
                )
            master_manifest.bind_downloader(dl, mode=DownloadMode.SKIP, base_dir=cache_dir)
            cdb_target = next(
                (
                    item
                    for item in master_manifest.files
                    if isinstance(item, CdbFile)
                    and PurePosixPath(item.raw_path.replace("\\", "/")).name == "masterdata_master_0003.cdb"
                ),
                None,
            )
            if cdb_target is None:
                raise DatabaseUpdateError(
                    f"masterdata_master_0003.cdb was not found in masterdata_assetmanifest "
                    f"for TruthVersion {truth_version}."
                )
            return truth_version, cdb_target
        except DownloadCancelledError as exc:
            raise DatabaseUpdateCancelledError("Master DB update cancelled.") from exc
        except DatabaseUpdateError:
            raise
        except Exception as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise DatabaseUpdateCancelledError("Master DB update cancelled.") from exc
            raise DatabaseUpdateError(
                f"Unable to check {self.source_name} manifest for TruthVersion {truth_version}: {exc}"
            ) from exc
        finally:
            dl.close()

    @staticmethod
    def _file_md5(path: Path) -> str:
        digest = hashlib.md5(usedforsecurity=False)
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _file_sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _is_valid_hex(value: str, expected_length: int) -> bool:
        return len(value) == expected_length and all(c in "0123456789abcdef" for c in value)

    def _read_official_cdb_provenance(self) -> dict[str, object] | None:
        from .cdb_master_adapter import MASTER_CDB_PROVENANCE_FILENAME

        prov_path = self.db_path.with_name(MASTER_CDB_PROVENANCE_FILENAME)
        if not prov_path.is_file():
            return None
        try:
            raw = json.loads(prov_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else None
        except (OSError, json.JSONDecodeError):
            return None

    def _is_local_official_cdb_contract_current(
        self,
        local_validation: DatabaseValidation,
    ) -> bool:
        if not local_validation.valid:
            return False
        metadata = self.get_local_metadata()
        if not metadata or metadata.get("provider") != MASTER_DB_SOURCE_OFFICIAL_CDB:
            return False
        from .cdb_master_adapter import is_matching_adapter_contract

        if not is_matching_adapter_contract(metadata):
            return False
        expected_sha256 = str(metadata.get("sha256") or "").strip().casefold()
        if not self._is_valid_hex(expected_sha256, 64):
            return False
        try:
            actual_sha256 = self._file_sha256(self.db_path)
        except OSError:
            return False
        if actual_sha256 != expected_sha256:
            return False

        prov = self._read_official_cdb_provenance()
        if not prov or prov.get("provider") != MASTER_DB_SOURCE_OFFICIAL_CDB:
            return False
        recorded_filename = str(prov.get("derived_db_filename") or "").strip()
        if recorded_filename and recorded_filename != self.db_path.name:
            return False
        prov_sha = str(prov.get("derived_db_sha256") or "").strip().casefold()
        if prov_sha != expected_sha256:
            return False
        if not is_matching_adapter_contract(prov):
            return False
        if self.certificate_path is not None or self.tally_path is not None:
            if (
                str(metadata.get("rsa_signature_status") or "").strip() != "verified"
                or str(prov.get("rsa_signature_status") or "").strip() != "verified"
            ):
                return False
        return True

    def _local_cdb_candidates(self) -> list[Path]:
        candidates: list[Path] = [
            self._cdb_cache_dir() / "a" / "masterdata_master_0003.cdb",
            self._cdb_cache_dir() / "masterdata_master_0003.cdb",
        ]
        if self.settings is not None and hasattr(self.settings, "resolve_output_dir"):
            try:
                out_dir = Path(self.settings.resolve_output_dir())
                candidates.append(out_dir / "a" / "masterdata_master_0003.cdb")
            except Exception:
                pass
        return candidates

    def _find_verified_local_cdb_for_offline_rebuild(
        self,
        *,
        cancel_event: threading.Event | None = None,
    ) -> tuple[Path, RemoteDatabaseInfo, str | None] | None:
        metadata = self.get_local_metadata()
        prov = self._read_official_cdb_provenance() or {}

        meta_sha = str(metadata.get("source_cdb_sha256") or "").strip().casefold()
        prov_sha = str(prov.get("source_cdb_sha256") or "").strip().casefold()
        if meta_sha and not self._is_valid_hex(meta_sha, 64):
            return None
        if prov_sha and not self._is_valid_hex(prov_sha, 64):
            return None
        if meta_sha and prov_sha and meta_sha != prov_sha:
            return None
        recorded_source_sha256 = prov_sha or meta_sha

        raw_md5 = str(metadata.get("content_md5") or metadata.get("etag") or "").strip().casefold()
        recorded_md5 = raw_md5 if self._is_valid_hex(raw_md5, 32) else ""

        if not recorded_source_sha256 and not recorded_md5:
            return None

        seen: set[Path] = set()
        for candidate in self._local_cdb_candidates():
            _raise_if_cancelled(cancel_event)
            try:
                if candidate.is_symlink():
                    continue
                resolved = candidate.resolve()
            except OSError:
                continue
            if resolved in seen or not resolved.is_file():
                continue
            seen.add(resolved)
            try:
                if recorded_source_sha256 and self._file_sha256(resolved) != recorded_source_sha256:
                    continue
                actual_md5 = self._file_md5(resolved)
                if recorded_md5 and actual_md5 != recorded_md5:
                    continue
                size_bytes = resolved.stat().st_size
            except OSError:
                continue
            offline_remote = RemoteDatabaseInfo(
                url=str(metadata.get("download_url") or OFFICIAL_CDB_SOURCE_URL),
                filename=str(metadata.get("filename") or resolved.name),
                version=str(metadata.get("version") or prov.get("truth_version") or ""),
                size_bytes=size_bytes,
                etag=str(metadata.get("etag") or actual_md5),
                content_md5=recorded_md5 or actual_md5,
                pool_token=str(metadata.get("pool_token") or ""),
                raw_path="a/masterdata_master_0003.cdb",
                provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
            )
            return resolved, offline_remote, (recorded_source_sha256 or None)
        return None

    def _find_verified_local_cdb(
        self,
        expected_size: int,
        expected_md5: str,
    ) -> Path | None:
        normalized_md5 = str(expected_md5 or "").strip().casefold()
        if expected_size <= 0 or len(normalized_md5) != 32:
            return None
        candidates: list[Path] = [
            self._cdb_cache_dir() / "a" / "masterdata_master_0003.cdb",
            self._cdb_cache_dir() / "masterdata_master_0003.cdb",
        ]
        if self.settings is not None and hasattr(self.settings, "resolve_output_dir"):
            try:
                out_dir = Path(self.settings.resolve_output_dir())
                candidates.append(out_dir / "a" / "masterdata_master_0003.cdb")
            except Exception:
                pass
        seen: set[Path] = set()
        for candidate in candidates:
            try:
                if candidate.is_symlink():
                    continue
                resolved = candidate.resolve()
            except OSError:
                continue
            if resolved in seen or not resolved.is_file():
                continue
            seen.add(resolved)
            try:
                if resolved.stat().st_size != expected_size:
                    continue
                if self._file_md5(resolved) == normalized_md5:
                    return resolved
            except OSError:
                continue
        return None

    def inspect_remote(
        self,
        *,
        cancel_event: threading.Event | None = None,
    ) -> RemoteDatabaseInfo:
        if self.provider == MASTER_DB_SOURCE_OFFICIAL_CDB:
            truth_version, cdb_target = self._resolve_official_cdb_target(
                cancel_event=cancel_event
            )
            return RemoteDatabaseInfo(
                url=cdb_target.url,
                filename="masterdata_master_0003.cdb",
                version=str(truth_version),
                size_bytes=int(cdb_target.size),
                etag=str(cdb_target.content_md5),
                content_md5=str(cdb_target.content_md5),
                pool_token=str(cdb_target.hash),
                raw_path=str(cdb_target.raw_path),
                provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
            )

        request = Request(
            self.remote_url,
            headers={"User-Agent": USER_AGENT},
            method="HEAD",
        )
        try:
            with self._tracked_https_open(request) as response:
                info = parse_remote_database_info(response.headers, self.remote_url)
        except Exception as exc:
            raise DatabaseUpdateError(
                f"Unable to check the {self.source_name} database endpoint: {exc}"
            ) from exc
        if not info.filename and not info.version and not info.etag and not info.size_bytes:
            raise DatabaseUpdateError(
                "The database server returned no usable version or file metadata."
            )
        return info

    def check_for_update(
        self,
        *,
        cancel_event: threading.Event | None = None,
    ) -> RemoteDatabaseInfo:
        """Check the configured provider for the latest Master DB metadata."""
        return self.inspect_remote(cancel_event=cancel_event)

    def _needs_update(
        self,
        remote: RemoteDatabaseInfo,
        local_validation: DatabaseValidation,
    ) -> bool:
        if not local_validation.valid:
            return True
        metadata = self.get_local_metadata()
        if self.provider == MASTER_DB_SOURCE_OFFICIAL_CDB:
            if not self._is_local_official_cdb_contract_current(local_validation):
                return True
            local_version = str(metadata.get("version") or "")
            local_md5 = str(metadata.get("content_md5") or metadata.get("etag") or "").casefold()
            if remote.version and local_version != remote.version:
                return True
            if remote.content_md5 and local_md5 != remote.content_md5.casefold():
                return True
            return False

        local_source_url = str(metadata.get("source_url") or "")
        if local_source_url and local_source_url.rstrip("/") != self.remote_url.rstrip("/"):
            return True
        if metadata and not local_source_url and self.remote_url != ROBONINON_DATABASE_URL:
            return True
        # The sidecar records the digest of the exact activated SQLite file.
        # Size/version/ETag alone cannot detect same-size local modification.
        expected_sha256 = str(metadata.get("sha256") or "").strip().casefold()
        if expected_sha256:
            if len(expected_sha256) != 64 or any(
                character not in "0123456789abcdef" for character in expected_sha256
            ):
                return True
            digest = hashlib.sha256()
            try:
                with self.db_path.open("rb") as database_file:
                    for chunk in iter(lambda: database_file.read(1024 * 1024), b""):
                        digest.update(chunk)
            except OSError:
                return True
            if digest.hexdigest() != expected_sha256:
                return True

        local_version = str(metadata.get("version") or "")
        local_etag = str(metadata.get("etag") or "")
        local_size = self.db_path.stat().st_size

        if remote.version and not local_version:
            return True
        if remote.version and local_version and remote.version != local_version:
            return True
        if remote.etag and (not local_etag or remote.etag != local_etag):
            return True
        if remote.size_bytes and remote.size_bytes != local_size:
            return True
        if remote.version and local_version:
            return False
        # A valid but untracked legacy DB should be refreshed once from Robo Ninon.
        return not metadata

    def _snapshot_local_db_state(
        self,
        validation: DatabaseValidation | None = None,
    ) -> dict[str, Any]:
        """Collect normalized local Master DB version, digest, and provenance fields."""
        db_exists = self.db_path.is_file()
        meta = self.get_local_metadata() if db_exists else {}
        is_official_cdb = self.provider == MASTER_DB_SOURCE_OFFICIAL_CDB
        prov = (
            (self._read_official_cdb_provenance() or {})
            if (is_official_cdb and db_exists)
            else {}
        )

        truth_version = (
            str(meta.get("version") or prov.get("truth_version") or "").strip() or None
        )

        raw_sha = (
            str(meta.get("sha256") or prov.get("derived_db_sha256") or "")
            .strip()
            .casefold()
        )
        sha256: str | None = raw_sha if self._is_valid_hex(raw_sha, 64) else None
        if sha256 is None and db_exists and (validation is None or validation.valid):
            try:
                sha256 = self._file_sha256(self.db_path)
            except OSError:
                sha256 = None

        adapter_schema_version: int | None = None
        adapter_contract_sha256: str | None = None
        rsa_signature_status: str | None = None
        aes_gcm_status: str | None = None
        if is_official_cdb:
            for candidate in (
                prov.get("adapter_schema_version"),
                meta.get("adapter_schema_version"),
            ):
                if isinstance(candidate, int) and not isinstance(candidate, bool):
                    adapter_schema_version = candidate
                    break
            for candidate in (
                prov.get("adapter_contract_sha256"),
                meta.get("adapter_contract_sha256"),
            ):
                norm = str(candidate or "").strip().casefold()
                if self._is_valid_hex(norm, 64):
                    adapter_contract_sha256 = norm
                    break
            rsa_signature_status = (
                str(
                    meta.get("rsa_signature_status")
                    or prov.get("rsa_signature_status")
                    or ""
                ).strip()
                or None
            )
            aes_gcm_status = (
                str(
                    meta.get("aes_gcm_status") or prov.get("aes_gcm_status") or ""
                ).strip()
                or None
            )

        table_count: int | None = None
        if validation is not None:
            table_count = int(validation.table_count) if validation.valid else None
        elif db_exists:
            for candidate in (meta.get("table_count"), prov.get("table_count")):
                if (
                    isinstance(candidate, int)
                    and not isinstance(candidate, bool)
                    and candidate > 0
                ):
                    table_count = candidate
                    break

        return {
            "truth_version": truth_version,
            "sha256": sha256,
            "adapter_schema_version": adapter_schema_version,
            "adapter_contract_sha256": adapter_contract_sha256,
            "table_count": table_count,
            "rsa_signature_status": rsa_signature_status,
            "aes_gcm_status": aes_gcm_status,
        }

    def ensure_latest_detailed(
        self,
        *,
        on_log: Callable[[str, str], None] | None = None,
        legacy_candidates: tuple[Path | str, ...] = (),
        force: bool = False,
        check_only: bool = False,
        cancel_event: threading.Event | None = None,
        lock_timeout: float | None = None,
    ) -> MasterDbUpdateResult:
        """Check freshness and optionally update the Master DB, returning structured status.

        When ``check_only=True``, never modifies the target Master DB, ``.meta.json``,
        ``cdb_master_provenance.json``, or ``.bak`` sidecars.
        """
        if force and check_only:
            raise ValueError("force and check_only cannot be combined.")
        validated_timeout = _validate_lock_timeout(lock_timeout)

        if check_only:
            lock_path = self.db_path.with_name(f".{self.db_path.name}.update.lock")
            lock_ctx = (
                _master_db_update_lock(
                    self.db_path, cancel_event, timeout=validated_timeout
                )
                if lock_path.exists()
                else nullcontext()
            )
        else:
            lock_ctx = _master_db_update_lock(
                self.db_path, cancel_event, timeout=validated_timeout
            )

        with lock_ctx:
            return self._ensure_latest_detailed_locked(
                on_log=on_log,
                legacy_candidates=legacy_candidates,
                force=force,
                check_only=check_only,
                cancel_event=cancel_event,
            )

    def ensure_latest(
        self,
        *,
        on_log: Callable[[str, str], None] | None = None,
        legacy_candidates: tuple[Path | str, ...] = (),
        force: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> Path:
        """Ensure a current DB exists while serializing every update attempt."""
        with _master_db_update_lock(self.db_path, cancel_event):
            return self._ensure_latest_locked(
                on_log=on_log,
                legacy_candidates=legacy_candidates,
                force=force,
                cancel_event=cancel_event,
            )

    def _ensure_latest_locked(
        self,
        *,
        on_log: Callable[[str, str], None] | None = None,
        legacy_candidates: tuple[Path | str, ...] = (),
        force: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> Path:
        """Backward-compatible Path wrapper around ``_ensure_latest_detailed_locked``."""
        return self._ensure_latest_detailed_locked(
            on_log=on_log,
            legacy_candidates=legacy_candidates,
            force=force,
            check_only=False,
            cancel_event=cancel_event,
        ).db_path

    def _ensure_latest_detailed_locked(
        self,
        *,
        on_log: Callable[[str, str], None] | None = None,
        legacy_candidates: tuple[Path | str, ...] = (),
        force: bool = False,
        check_only: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> MasterDbUpdateResult:
        """
        Ensure an up-to-date database is available and return a structured result.

        Valid local candidates are adopted when the canonical file is missing
        or invalid (unless ``check_only=True``). The selected provider is checked
        when reachable, and the local copy is refreshed when its version or
        transfer metadata differs.
        """
        _raise_if_cancelled(cancel_event)
        if not check_only:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        required_min_tables = (
            MIN_DERIVED_TABLES
            if self.provider == MASTER_DB_SOURCE_OFFICIAL_CDB
            else MIN_EXPECTED_TABLES
        )
        local_validation = self.validate_database_file(
            self.db_path, min_tables=required_min_tables
        )
        pre_state = self._snapshot_local_db_state(local_validation)
        previous_truth_version = pre_state["truth_version"]
        previous_sha256 = pre_state["sha256"]
        current_state = pre_state
        adopted_legacy = False

        if (
            not check_only
            and not local_validation.valid
            and self.provider != MASTER_DB_SOURCE_OFFICIAL_CDB
        ):
            for candidate in legacy_candidates:
                _raise_if_cancelled(cancel_event)
                legacy_path = Path(candidate).expanduser()
                if legacy_path.resolve() == self.db_path or not legacy_path.is_file():
                    continue
                candidate_validation = self.validate_database_file(
                    legacy_path, min_tables=MIN_EXPECTED_TABLES
                )
                if not candidate_validation.valid:
                    continue

                adopting_path = _create_unique_staging_path(
                    self.db_path,
                    suffix=".adopting",
                )
                try:
                    # Stage and validate the copy before replacing a missing or
                    # corrupt canonical DB. A failed copy never damages the active path.
                    shutil.copy2(legacy_path, adopting_path)
                    staged_validation = self.validate_database_file(
                        adopting_path, min_tables=MIN_EXPECTED_TABLES
                    )
                    if not staged_validation.valid:
                        self._log(
                            on_log,
                            "warn",
                            f"Could not adopt database snapshot from {legacy_path}: "
                            f"{staged_validation.message}",
                        )
                        continue
                    _raise_if_cancelled(cancel_event)
                    os.replace(adopting_path, self.db_path)
                    local_validation = staged_validation
                    adopted_legacy = True
                    try:
                        self._record_adopted_database(legacy_path, staged_validation)
                    except OSError as exc:
                        self._log(
                            on_log,
                            "warn",
                            f"Database snapshot was adopted, but its sidecar metadata "
                            f"could not be saved: {exc}",
                        )
                    current_state = self._snapshot_local_db_state(local_validation)
                    self._log(
                        on_log,
                        "info",
                        f"Adopted valid database snapshot from {legacy_path}.",
                    )
                    break
                finally:
                    adopting_path.unlink(missing_ok=True)

        try:
            remote = self.inspect_remote(cancel_event=cancel_event)
            _raise_if_cancelled(cancel_event)
        except DatabaseUpdateCancelledError:
            raise
        except DatabaseUpdateError as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise DatabaseUpdateCancelledError("Master DB update cancelled.") from exc
            if self.provider == MASTER_DB_SOURCE_OFFICIAL_CDB:
                if self._is_local_official_cdb_contract_current(local_validation):
                    warn_msg = (
                        f"{self.source_name} could not be checked; "
                        f"using the validated local database. {exc}"
                    )
                    self._log(on_log, "warn", warn_msg)
                    return MasterDbUpdateResult(
                        status="offline_fallback",
                        updated=False,
                        provider=self.provider,
                        db_path=self.db_path,
                        previous_truth_version=previous_truth_version,
                        truth_version=current_state["truth_version"],
                        previous_sha256=previous_sha256,
                        sha256=current_state["sha256"],
                        adapter_schema_version=current_state["adapter_schema_version"],
                        adapter_contract_sha256=current_state["adapter_contract_sha256"],
                        table_count=current_state["table_count"],
                        rsa_signature_status=current_state["rsa_signature_status"],
                        aes_gcm_status=current_state["aes_gcm_status"],
                        warnings=(warn_msg,),
                        error=None,
                    )
                offline_match = self._find_verified_local_cdb_for_offline_rebuild(
                    cancel_event=cancel_event
                )
                if offline_match is not None:
                    local_cdb_path, offline_remote, expected_source_sha256 = offline_match
                    if check_only:
                        warn_msg = (
                            f"{self.source_name} could not be checked; a verified local "
                            f"{local_cdb_path.name} is available to rebuild {self.db_path.name} "
                            f"to match the current adapter contract. {exc}"
                        )
                        self._log(on_log, "warn", warn_msg)
                        return MasterDbUpdateResult(
                            status="update_available",
                            updated=False,
                            provider=self.provider,
                            db_path=self.db_path,
                            previous_truth_version=previous_truth_version,
                            truth_version=(offline_remote.version or previous_truth_version),
                            previous_sha256=previous_sha256,
                            sha256=current_state["sha256"],
                            adapter_schema_version=current_state["adapter_schema_version"],
                            adapter_contract_sha256=current_state["adapter_contract_sha256"],
                            table_count=current_state["table_count"],
                            rsa_signature_status=current_state["rsa_signature_status"],
                            aes_gcm_status=current_state["aes_gcm_status"],
                            warnings=(warn_msg,),
                            error=None,
                        )
                    warn_msg = (
                        f"{self.source_name} could not be checked; rebuilding {self.db_path.name} "
                        f"locally from verified {local_cdb_path.name} to match the current adapter contract. {exc}"
                    )
                    self._log(on_log, "warn", warn_msg)
                    _, derived = self._install_official_cdb_from_local_with_outcome_locked(
                        local_cdb_path,
                        offline_remote,
                        expected_sha256=expected_source_sha256,
                        on_log=on_log,
                        force=True,
                        cancel_event=cancel_event,
                    )
                    post_val = self.validate_database_file(
                        self.db_path, min_tables=MIN_DERIVED_TABLES
                    )
                    post_state = self._snapshot_local_db_state(post_val)
                    warnings = _dedupe_warnings(
                        (warn_msg, *getattr(derived, "warnings", ()))
                    )
                    return MasterDbUpdateResult(
                        status="rebuilt_local",
                        updated=True,
                        provider=self.provider,
                        db_path=self.db_path,
                        previous_truth_version=previous_truth_version,
                        truth_version=post_state["truth_version"]
                        or (offline_remote.version or None),
                        previous_sha256=previous_sha256,
                        sha256=post_state["sha256"],
                        adapter_schema_version=post_state["adapter_schema_version"],
                        adapter_contract_sha256=post_state["adapter_contract_sha256"],
                        table_count=post_state["table_count"],
                        rsa_signature_status=post_state["rsa_signature_status"],
                        aes_gcm_status=post_state["aes_gcm_status"],
                        warnings=warnings,
                        error=None,
                    )
                raise DatabaseUpdateError(
                    f"Local {self.db_path.name} does not match the current Official CDB adapter contract, "
                    f"no verified local masterdata_master_0003.cdb is available to rebuild it, "
                    f"and {self.source_name} is unreachable. {exc}"
                ) from exc
            if local_validation.valid:
                warn_msg = (
                    f"{self.source_name} could not be checked; "
                    f"using the validated local database. {exc}"
                )
                self._log(on_log, "warn", warn_msg)
                return MasterDbUpdateResult(
                    status="rebuilt_local" if adopted_legacy else "offline_fallback",
                    updated=adopted_legacy,
                    provider=self.provider,
                    db_path=self.db_path,
                    previous_truth_version=previous_truth_version,
                    truth_version=current_state["truth_version"],
                    previous_sha256=previous_sha256,
                    sha256=current_state["sha256"],
                    adapter_schema_version=current_state["adapter_schema_version"],
                    adapter_contract_sha256=current_state["adapter_contract_sha256"],
                    table_count=current_state["table_count"],
                    rsa_signature_status=current_state["rsa_signature_status"],
                    aes_gcm_status=current_state["aes_gcm_status"],
                    warnings=(warn_msg,),
                    error=None,
                )
            raise DatabaseUpdateError(
                f"No valid local {self.db_path.name} is available and {self.source_name} is unreachable. {exc}"
            ) from exc

        if not force and not self._needs_update(remote, local_validation):
            self._log(
                on_log,
                "info",
                f"{self.db_path.name} is current (version {remote.version or 'unknown'}; "
                f"{local_validation.table_count} tables).",
            )
            return MasterDbUpdateResult(
                status="rebuilt_local" if adopted_legacy else "up_to_date",
                updated=adopted_legacy,
                provider=self.provider,
                db_path=self.db_path,
                previous_truth_version=previous_truth_version,
                truth_version=current_state["truth_version"] or (remote.version or None),
                previous_sha256=previous_sha256,
                sha256=current_state["sha256"],
                adapter_schema_version=current_state["adapter_schema_version"],
                adapter_contract_sha256=current_state["adapter_contract_sha256"],
                table_count=local_validation.table_count,
                rsa_signature_status=current_state["rsa_signature_status"],
                aes_gcm_status=current_state["aes_gcm_status"],
                warnings=(),
                error=None,
            )

        if check_only:
            self._log(
                on_log,
                "info",
                f"Update available for {self.db_path.name} (version {remote.version or 'unknown'}).",
            )
            return MasterDbUpdateResult(
                status="update_available",
                updated=False,
                provider=self.provider,
                db_path=self.db_path,
                previous_truth_version=previous_truth_version,
                truth_version=(remote.version or previous_truth_version),
                previous_sha256=previous_sha256,
                sha256=current_state["sha256"],
                adapter_schema_version=current_state["adapter_schema_version"],
                adapter_contract_sha256=current_state["adapter_contract_sha256"],
                table_count=current_state["table_count"],
                rsa_signature_status=current_state["rsa_signature_status"],
                aes_gcm_status=current_state["aes_gcm_status"],
                warnings=(),
                error=None,
            )

        reason = (
            "installing the initial database"
            if not local_validation.valid
            else f"updating to version {remote.version or 'latest'}"
        )
        self._log(
            on_log,
            "info",
            f"Downloading {self.source_name} {self.db_path.name} ({reason})...",
        )
        if self.provider == MASTER_DB_SOURCE_OFFICIAL_CDB:
            _, downloaded_from_cdn, derived = (
                self._download_and_install_official_cdb_with_outcome_locked(
                    remote,
                    on_log=on_log,
                    force=force,
                    cancel_event=cancel_event,
                )
            )
            post_val = self.validate_database_file(
                self.db_path, min_tables=MIN_DERIVED_TABLES
            )
            post_state = self._snapshot_local_db_state(post_val)
            warnings = _dedupe_warnings(getattr(derived, "warnings", ()))
            return MasterDbUpdateResult(
                status="updated" if downloaded_from_cdn else "rebuilt_local",
                updated=True,
                provider=self.provider,
                db_path=self.db_path,
                previous_truth_version=previous_truth_version,
                truth_version=post_state["truth_version"] or (remote.version or None),
                previous_sha256=previous_sha256,
                sha256=post_state["sha256"],
                adapter_schema_version=post_state["adapter_schema_version"],
                adapter_contract_sha256=post_state["adapter_contract_sha256"],
                table_count=post_state["table_count"],
                rsa_signature_status=post_state["rsa_signature_status"],
                aes_gcm_status=post_state["aes_gcm_status"],
                warnings=warnings,
                error=None,
            )

        self._download_and_install_locked(remote, on_log=on_log, cancel_event=cancel_event)
        post_val = self.validate_database_file(
            self.db_path, min_tables=MIN_EXPECTED_TABLES
        )
        post_state = self._snapshot_local_db_state(post_val)
        return MasterDbUpdateResult(
            status="updated",
            updated=True,
            provider=self.provider,
            db_path=self.db_path,
            previous_truth_version=previous_truth_version,
            truth_version=post_state["truth_version"] or (remote.version or None),
            previous_sha256=previous_sha256,
            sha256=post_state["sha256"],
            adapter_schema_version=None,
            adapter_contract_sha256=None,
            table_count=post_state["table_count"],
            rsa_signature_status=None,
            aes_gcm_status=None,
            warnings=(),
            error=None,
        )

    def _download_and_install_official_cdb_locked(
        self,
        remote: RemoteDatabaseInfo | None = None,
        *,
        on_log: Callable[[str, str], None] | None = None,
        force: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> Path:
        db_path, _, _ = self._download_and_install_official_cdb_with_outcome_locked(
            remote,
            on_log=on_log,
            force=force,
            cancel_event=cancel_event,
        )
        return db_path

    def _download_and_install_official_cdb_with_outcome_locked(
        self,
        remote: RemoteDatabaseInfo | None = None,
        *,
        on_log: Callable[[str, str], None] | None = None,
        force: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> tuple[Path, bool, Any]:
        from .downloader import DownloadCancelledError, RobustDownloader
        from .files import CdbFile

        _raise_if_cancelled(cancel_event)
        if remote is None or not remote.content_md5 or not remote.raw_path:
            remote = self.inspect_remote(cancel_event=cancel_event)
        _raise_if_cancelled(cancel_event)
        _enforce_master_db_download_limit(remote.size_bytes, source="Official CDB manifest")

        raw_cdb_path = self._find_verified_local_cdb(remote.size_bytes, remote.content_md5)
        downloaded_from_cdn = False
        if raw_cdb_path is not None:
            self._log(
                on_log,
                "info",
                f"Reusing verified local {raw_cdb_path.name} "
                f"(size={remote.size_bytes:,} bytes, md5={remote.content_md5[:12]}...).",
            )
        else:
            cache_dir = self._cdb_cache_dir()
            cache_dir.mkdir(parents=True, exist_ok=True)
            cdb_item = CdbFile(
                remote.raw_path or "a/masterdata_master_0003.cdb",
                remote.pool_token or "direct",
                remote.size_bytes,
                base_dir=cache_dir,
                content_md5=remote.content_md5,
                manifest_name="masterdata_assetmanifest",
                truth_version=int(remote.version or 0),
            )
            dl = RobustDownloader(
                self._downloader_settings(),
                cancel_event=cancel_event,
                on_log=on_log,
                telemetry=getattr(self, "_telemetry", None),
            )
            try:
                dl.download(
                    remote.url or cdb_item.url,
                    cdb_item.path,
                    expected_size=cdb_item.size,
                    expected_md5=cdb_item.content_md5,
                    mode=DownloadMode.SKIP,
                    quiet=True,
                    max_bytes=MAX_MASTER_DB_DOWNLOAD_BYTES,
                )
            except DownloadCancelledError as exc:
                raise DatabaseUpdateCancelledError("Master DB update cancelled.") from exc
            except Exception as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise DatabaseUpdateCancelledError("Master DB update cancelled.") from exc
                raise DatabaseUpdateError(
                    f"Failed to download verified masterdata_master_0003.cdb: {exc}"
                ) from exc
            finally:
                dl.close()
            raw_cdb_path = cdb_item.path
            downloaded_from_cdn = True

        db_path, derived = self._install_official_cdb_from_local_with_outcome_locked(
            raw_cdb_path,
            remote,
            on_log=on_log,
            force=force,
            cancel_event=cancel_event,
        )
        return db_path, downloaded_from_cdn, derived

    def _install_official_cdb_from_local_locked(
        self,
        raw_cdb_path: Path,
        remote: RemoteDatabaseInfo,
        *,
        expected_sha256: str | None = None,
        on_log: Callable[[str, str], None] | None = None,
        force: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> Path:
        db_path, _ = self._install_official_cdb_from_local_with_outcome_locked(
            raw_cdb_path,
            remote,
            expected_sha256=expected_sha256,
            on_log=on_log,
            force=force,
            cancel_event=cancel_event,
        )
        return db_path

    def _install_official_cdb_from_local_with_outcome_locked(
        self,
        raw_cdb_path: Path,
        remote: RemoteDatabaseInfo,
        *,
        expected_sha256: str | None = None,
        on_log: Callable[[str, str], None] | None = None,
        force: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> tuple[Path, Any]:
        from .cdb_master_adapter import (
            MASTER_CDB_PROVENANCE_FILENAME,
            CdbMasterAdapterError,
            build_derived_master_db,
        )

        _raise_if_cancelled(cancel_event)

        skip_signature = self.certificate_path is None and self.tally_path is None
        prov_path = self.db_path.with_name(MASTER_CDB_PROVENANCE_FILENAME)
        previous_exists = self.db_path.is_file()
        previous_prov_exists = prov_path.is_file()
        rollback_db_backup: Path | None = None
        rollback_prov_backup: Path | None = None
        meta_temp: Path | None = None

        try:
            if previous_exists:
                rollback_db_backup = _create_unique_staging_path(
                    self.db_path, suffix=".rollback_src"
                )
                shutil.copy2(self.db_path, rollback_db_backup)
                try:
                    if self.validate_database_file(
                        self.db_path, min_tables=MIN_DERIVED_TABLES
                    ).valid:
                        _write_atomic_backup(self.db_path, self.backup_path)
                except OSError:
                    pass
            if previous_prov_exists:
                rollback_prov_backup = _create_unique_staging_path(
                    prov_path, suffix=".rollback_src"
                )
                shutil.copy2(prov_path, rollback_prov_backup)

            build_kwargs: dict[str, object] = {
                "truth_version": remote.version,
                "certificate_path": self.certificate_path,
                "tally_path": self.tally_path,
                "skip_signature": skip_signature,
                "expected_size": remote.size_bytes or None,
                "expected_md5": remote.content_md5 or None,
                "force": force,
            }
            if expected_sha256 is not None:
                build_kwargs["expected_sha256"] = expected_sha256

            try:
                derived = build_derived_master_db(
                    raw_cdb_path,
                    self.db_path,
                    **build_kwargs,
                )
            except CdbMasterAdapterError as exc:
                raise DatabaseUpdateError(
                    f"Failed to derive Master DB from {raw_cdb_path.name}: {exc}"
                ) from exc

            def _rollback_official_cdb_state() -> None:
                if previous_exists and rollback_db_backup is not None and rollback_db_backup.is_file():
                    rb_db = _create_unique_staging_path(self.db_path, suffix=".rollback")
                    try:
                        shutil.copy2(rollback_db_backup, rb_db)
                        os.replace(rb_db, self.db_path)
                    finally:
                        rb_db.unlink(missing_ok=True)
                elif not previous_exists:
                    self.db_path.unlink(missing_ok=True)

                if (
                    previous_prov_exists
                    and rollback_prov_backup is not None
                    and rollback_prov_backup.is_file()
                ):
                    rb_prov = _create_unique_staging_path(prov_path, suffix=".rollback")
                    try:
                        shutil.copy2(rollback_prov_backup, rb_prov)
                        os.replace(rb_prov, prov_path)
                    finally:
                        rb_prov.unlink(missing_ok=True)
                elif not previous_prov_exists:
                    prov_path.unlink(missing_ok=True)

            try:
                _raise_if_cancelled(cancel_event)
                metadata = {
                    "source": self.source_name,
                    "provider": MASTER_DB_SOURCE_OFFICIAL_CDB,
                    "source_url": OFFICIAL_CDB_SOURCE_URL,
                    "download_url": remote.url,
                    "filename": remote.filename or raw_cdb_path.name,
                    "version": remote.version,
                    "content_md5": remote.content_md5,
                    "pool_token": remote.pool_token,
                    "size_bytes": self.db_path.stat().st_size,
                    "etag": remote.etag,
                    "sha256": derived.derived_db_sha256,
                    "source_cdb_sha256": derived.source_cdb_sha256,
                    "decoded_sqlite_sha256": derived.decoded_sqlite_sha256,
                    "rsa_signature_status": derived.rsa_signature_status,
                    "aes_gcm_status": derived.aes_gcm_status,
                    "decryption_outcome": derived.provenance.get("decryption_outcome"),
                    "adapter_schema_version": derived.provenance.get("adapter_schema_version"),
                    "adapter_contract_sha256": derived.provenance.get("adapter_contract_sha256"),
                    "provenance_path": str(derived.provenance_path),
                    "table_count": derived.table_count,
                    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
                meta_temp = _create_unique_staging_path(self.meta_path, suffix=".tmp")
                meta_temp.write_text(
                    json.dumps(metadata, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                _raise_if_cancelled(cancel_event)
                os.replace(meta_temp, self.meta_path)
                meta_temp = None
            except DatabaseUpdateCancelledError:
                try:
                    _rollback_official_cdb_state()
                except Exception:
                    pass
                raise
            except Exception as metadata_error:
                try:
                    _rollback_official_cdb_state()
                except Exception as rollback_error:
                    raise DatabaseUpdateError(
                        "Master DB metadata activation failed and restoring the "
                        f"previous derived database also failed: {metadata_error}; {rollback_error}"
                    ) from metadata_error
                raise DatabaseUpdateError(
                    "Master DB metadata activation failed; the previous derived database "
                    f"was restored: {metadata_error}"
                ) from metadata_error
        finally:
            if meta_temp is not None:
                meta_temp.unlink(missing_ok=True)
            if rollback_db_backup is not None:
                rollback_db_backup.unlink(missing_ok=True)
            if rollback_prov_backup is not None:
                rollback_prov_backup.unlink(missing_ok=True)

        prov_note = f"{derived.rsa_signature_status}/{derived.aes_gcm_status}"
        self._log(
            on_log,
            "success",
            f"Installed {self.source_name} {self.db_path.name} version "
            f"{remote.version or 'unknown'} ({derived.table_count} tables, {prov_note}).",
        )
        return self.db_path, derived

    def download_and_install(
        self,
        remote: RemoteDatabaseInfo | None = None,
        *,
        on_log: Callable[[str, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> Path:
        """Download and activate a Master DB under the per-database update lock."""
        with _master_db_update_lock(self.db_path, cancel_event):
            if self.provider == MASTER_DB_SOURCE_OFFICIAL_CDB:
                return self._download_and_install_official_cdb_locked(
                    remote,
                    on_log=on_log,
                    cancel_event=cancel_event,
                )
            return self._download_and_install_locked(
                remote,
                on_log=on_log,
                cancel_event=cancel_event,
            )

    def _download_and_install_locked(
        self,
        remote: RemoteDatabaseInfo | None = None,
        *,
        on_log: Callable[[str, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> Path:
        _raise_if_cancelled(cancel_event)
        remote = remote or self.inspect_remote()
        _validate_https_endpoint(remote.url, context="Master DB download URL")
        _raise_if_cancelled(cancel_event)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        _enforce_master_db_download_limit(remote.size_bytes, source="remote metadata")
        request = Request(
            remote.url,
            headers={"User-Agent": USER_AGENT},
            method="GET",
        )
        temporary = _create_unique_staging_path(self.db_path, suffix=".downloading")
        digest = hashlib.sha256()
        downloaded = 0
        headers: Mapping[str, str] = {}

        try:
            with self._tracked_https_open(request) as response:
                headers = response.headers
                response_info = parse_remote_database_info(headers, remote.url)
                _enforce_master_db_download_limit(
                    response_info.size_bytes,
                    source="GET Content-Length",
                )
                expected_size = remote.size_bytes or response_info.size_bytes
                with temporary.open("wb") as output:
                    while True:
                        _raise_if_cancelled(cancel_event)
                        chunk = response.read(256 * 1024)
                        if not chunk:
                            break
                        next_size = downloaded + len(chunk)
                        if next_size > MAX_MASTER_DB_DOWNLOAD_BYTES:
                            raise DatabaseUpdateError(
                                "Master DB response exceeded the "
                                f"{MAX_MASTER_DB_DOWNLOAD_BYTES:,}-byte application safety limit "
                                f"(received at least {next_size:,} bytes)."
                            )
                        if expected_size and next_size > expected_size:
                            raise DatabaseUpdateError(
                                "Database response exceeded its declared size: "
                                f"expected {expected_size:,} bytes, received at least {next_size:,} bytes."
                            )
                        output.write(chunk)
                        digest.update(chunk)
                        downloaded = next_size

            if expected_size and downloaded != expected_size:
                raise DatabaseUpdateError(
                    f"Incomplete database download: expected {expected_size:,} bytes, "
                    f"received {downloaded:,} bytes."
                )

            _raise_if_cancelled(cancel_event)
            validation = self.validate_database_file(
                temporary, min_tables=MIN_EXPECTED_TABLES
            )
            if not validation.valid:
                raise DatabaseUpdateError(
                    f"Downloaded master.db failed validation: {validation.message}"
                )

            effective_info = response_info
            if not effective_info.version and remote.version:
                effective_info = RemoteDatabaseInfo(
                    url=remote.url,
                    filename=remote.filename,
                    version=remote.version,
                    size_bytes=remote.size_bytes or downloaded,
                    etag=remote.etag,
                    last_modified=remote.last_modified,
                )
            metadata = {
                "source": self.source_name,
                "source_url": self.remote_url,
                "download_url": effective_info.url,
                "filename": effective_info.filename,
                "version": effective_info.version,
                "size_bytes": downloaded,
                "etag": effective_info.etag or remote.etag,
                "last_modified": effective_info.last_modified or remote.last_modified,
                "sha256": digest.hexdigest(),
                "table_count": validation.table_count,
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            meta_temp = _create_unique_staging_path(self.meta_path, suffix=".tmp")
            previous_database_exists = self.db_path.is_file()
            try:
                # Complete every fallible metadata write before activating either file.
                meta_temp.write_text(
                    json.dumps(metadata, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                _raise_if_cancelled(cancel_event)
                if previous_database_exists:
                    # Keep the old, known-good database as the user's recovery backup.
                    _write_atomic_backup(self.db_path, self.backup_path)
                _raise_if_cancelled(cancel_event)
                os.replace(temporary, self.db_path)
                try:
                    os.replace(meta_temp, self.meta_path)
                except Exception as metadata_error:
                    # The sidecar is still the old one because os.replace is atomic.
                    # Restore the active DB so it continues to match that sidecar.
                    try:
                        if previous_database_exists:
                            rollback_temp = _create_unique_staging_path(
                                self.db_path,
                                suffix=".rollback",
                            )
                            try:
                                shutil.copy2(self.backup_path, rollback_temp)
                                os.replace(rollback_temp, self.db_path)
                            finally:
                                rollback_temp.unlink(missing_ok=True)
                        else:
                            self.db_path.unlink(missing_ok=True)
                    except Exception as rollback_error:
                        raise DatabaseUpdateError(
                            "Master DB metadata activation failed and restoring the "
                            f"previous database also failed: {metadata_error}; {rollback_error}"
                        ) from metadata_error
                    raise DatabaseUpdateError(
                        "Master DB metadata activation failed; the previous database "
                        f"was restored: {metadata_error}"
                    ) from metadata_error
            finally:
                meta_temp.unlink(missing_ok=True)

            self._log(
                on_log,
                "success",
                f"Installed {self.source_name} master.db version "
                f"{effective_info.version or 'unknown'} "
                f"({validation.table_count} tables, {downloaded:,} bytes).",
            )
            return self.db_path
        except DatabaseUpdateError:
            raise
        except Exception as exc:
            raise DatabaseUpdateError(f"Could not download/install master.db: {exc}") from exc
        finally:
            temporary.unlink(missing_ok=True)
