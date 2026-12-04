"""Opaque raw-file targets for Master Data CDB acquisition."""
from __future__ import annotations

import re
from pathlib import Path

from ..abc.abstract_manifest_file import AbstractManifestFile
from ..config import AssetType
from ..path_safety import resolve_output_path


_CONTENT_MD5_RE = re.compile(r"^[0-9a-f]{32}$", re.IGNORECASE)


class CdbFile(AbstractManifestFile):
    """A manifest-backed CDB/signature file; deliberately not a Unity container."""

    def __init__(
        self,
        raw_path: str,
        pool_token: str,
        size: int,
        *,
        base_dir: Path | str,
        content_md5: str,
        manifest_name: str,
        truth_version: int,
    ) -> None:
        original_path = str(raw_path or "").replace("\\", "/")
        if not original_path:
            raise ValueError("CDB manifest path is empty.")
        if isinstance(size, bool) or int(size) <= 0:
            raise ValueError("CDB manifest entries must declare a positive exact size.")
        normalized_md5 = str(content_md5 or "").strip().casefold()
        if _CONTENT_MD5_RE.fullmatch(normalized_md5) is None:
            raise ValueError("CDB manifest entries must include a valid field-2 content MD5.")
        normalized_pool_token = str(pool_token or "").strip()
        if not normalized_pool_token:
            raise ValueError("CDB manifest entries must include a field-3 CDN pool token.")

        self.raw_path = original_path
        self.content_md5 = normalized_md5
        self.manifest_name = str(manifest_name or "")
        self.truth_version = int(truth_version)
        self._base_dir = Path(base_dir).expanduser()
        local_path = resolve_output_path(self._base_dir, original_path)
        super().__init__(local_path, normalized_pool_token, AssetType.ASSET, int(size))

    @property
    def base_dir(self) -> Path:
        return self._base_dir

    @property
    def original_name(self) -> str:
        return self._path.name
