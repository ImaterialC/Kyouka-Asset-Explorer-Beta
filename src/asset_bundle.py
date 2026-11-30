from __future__ import annotations

import re
from pathlib import Path

import UnityPy  # type: ignore[import]

from .abc.abstract_manifest_file import AbstractManifestFile
from .config import AssetType, BundleType, Config, RuntimeSettings
from .files import BundleFile, FileContainer


class AssetBundle(AbstractManifestFile, FileContainer[BundleFile]):
    def __init__(
        self,
        path: Path | str,
        hash_: str,
        size: int,
    ) -> None:
        super().__init__(path, hash_, AssetType.ASSET, size)

    @property
    def raw_path(self) -> str:
        return self._path.as_posix()

    @property
    def name(self) -> str:
        parts = self._name.split("_", 1)
        if len(parts) == 2 and parts[1]:
            return parts[1]
        return self._name

    @property
    def path(self) -> Path:
        parts = self._name.split("_", 1)
        if len(parts) == 2 and parts[1]:
            sub_folder, name = parts
            return self._path.parent / sub_folder / "assetbundle" / name
        return self._path

    @property
    def url(self) -> str:
        endpoint = f"{AssetType.ASSET.value}/{self._hash[:2]}/{self._hash}"
        return f"https://{Config.host.value}/{endpoint}"

    @property
    def files(self) -> list[BundleFile]:
        if self._files is None:
            self._files = self._read()
        return self._files

    def release(self) -> None:
        """Free loaded UnityPy objects and images from memory."""
        self._files = None

    def _read(self, *, auto_download: bool = True) -> list[BundleFile]:
        if auto_download:
            self.download()
        files: list[BundleFile] = []
        env = UnityPy.load(self.path.as_posix())
        supported_bundle_types = {t.value for t in BundleType}
        for obj in env.objects:
            if obj.type.name in supported_bundle_types:
                try:
                    files.append(BundleFile(self, obj))
                except Exception as exc:
                    print(f"[WARN] Skipping unreadable object in {self.name}: {exc}")
        return files

    def extract_matching(
        self,
        file_filter: str = "",
        *,
        settings: RuntimeSettings | None = None,
    ) -> tuple[int, int, list[str]]:
        """
        Safely unpack and convert matching objects inside this already-downloaded
        Unity AssetBundle, freeing memory immediately afterward.

        Returns:
            (extracted_count, skipped_count, error_messages)
        """
        extracted = 0
        skipped = 0
        errors: list[str] = []

        if not self.path.exists():
            return 0, 0, [f"Bundle not found on disk: {self.path}"]

        try:
            bundle_files = self._read(auto_download=False)
        except Exception as exc:
            return 0, 0, [f"Failed to load UnityPy bundle {self.name}: {exc}"]

        try:
            for bfile in bundle_files:
                if file_filter and not re.search(file_filter, bfile.name):
                    continue
                try:
                    status = bfile.extract(settings=settings)
                    if status == "extracted":
                        extracted += 1
                    else:
                        skipped += 1
                except Exception as exc:
                    errors.append(f"{self.name}::{bfile.name} -> {exc}")
        finally:
            self.release()

        return extracted, skipped, errors
