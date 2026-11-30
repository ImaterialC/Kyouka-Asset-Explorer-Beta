from __future__ import annotations

from pathlib import Path
from typing import Callable

try:
    import UnityPy  # type: ignore[import]
except ImportError:
    UnityPy = None  # type: ignore[assignment]

from .abc.abstract_manifest_file import AbstractManifestFile
from .config import AssetType, BundleType, Config, RuntimeSettings
from .files import BundleFile, FileContainer
from .files.file_container import compile_filter


class AssetBundle(AbstractManifestFile, FileContainer[BundleFile]):
    def __init__(
        self,
        path: Path | str,
        hash_: str,
        size: int = 0,
        *,
        base_dir: Path | None = None,
        local_path: Path | None = None,
    ) -> None:
        super().__init__(path, hash_, AssetType.ASSET, size)
        self._base_dir: Path = base_dir if base_dir is not None else Path(".")
        self._local_override: Path | None = local_path

    @classmethod
    def from_local(
        cls, file_path: Path | str, *, base_dir: Path | None = None
    ) -> "AssetBundle":
        p = Path(file_path)
        size = p.stat().st_size if p.exists() else 0
        resolved_base = base_dir if base_dir is not None else p.parent
        return cls(p.name, "", size, base_dir=resolved_base, local_path=p)

    @property
    def base_dir(self) -> Path:
        return self._base_dir

    @property
    def raw_path(self) -> str:
        return self._path.as_posix()

    @property
    def name(self) -> str:
        if self._local_override is not None:
            return self._local_override.name
        parts = self._name.split("_", 1)
        if len(parts) == 2 and parts[1]:
            return parts[1]
        return self._name

    @property
    def path(self) -> Path:
        if self._local_override is not None:
            return self._local_override
        parts = self._name.split("_", 1)
        if len(parts) == 2 and parts[1]:
            sub_folder, name = parts
            rel = self._path.parent / sub_folder / "assetbundle" / name
        else:
            rel = self._path
        return self._base_dir / rel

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

    def _read(
        self,
        *,
        auto_download: bool = True,
        on_log: Callable[[str, str], None] | None = None,
    ) -> list[BundleFile]:
        if UnityPy is None:
            raise RuntimeError(
                "UnityPy belum terpasang. Jalankan: python -m pip install -r requirements.txt"
            )
        if auto_download and self._local_override is None:
            self.download()
        files: list[BundleFile] = []
        env = UnityPy.load(str(self.path))
        supported_bundle_types = {t.value for t in BundleType}
        for obj in env.objects:
            if obj.type.name in supported_bundle_types:
                try:
                    files.append(BundleFile(self, obj))
                except Exception as exc:
                    msg = f"Melewati objek rusak di {self.name}: {exc}"
                    if on_log is not None:
                        on_log("warn", msg)
                    else:
                        print(f"[WARN] {msg}")
        del env
        return files

    def extract_matching(
        self,
        file_filter: str = "",
        *,
        literal: bool = False,
        settings: RuntimeSettings | None = None,
        on_log: Callable[[str, str], None] | None = None,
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
            return 0, 0, [f"Bundle tidak ditemukan di disk: {self.path}"]

        try:
            regex = compile_filter(file_filter, literal=literal)
        except ValueError as exc:
            return 0, 0, [str(exc)]

        try:
            bundle_files = self._read(auto_download=False, on_log=on_log)
        except Exception as exc:
            return 0, 0, [f"Gagal membuka UnityPy bundle {self.name}: {exc}"]

        try:
            for bfile in bundle_files:
                if regex is not None and not regex.search(bfile.name):
                    continue
                try:
                    status = bfile.extract(settings=settings, on_log=on_log)
                    if status == "extracted":
                        extracted += 1
                    else:
                        skipped += 1
                except Exception as exc:
                    errors.append(f"{self.name}::{bfile.name} -> {exc}")
        finally:
            self.release()

        return extracted, skipped, errors
