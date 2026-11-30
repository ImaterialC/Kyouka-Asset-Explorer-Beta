from __future__ import annotations

import json
import warnings
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any

import UnityPy.config

SETTINGS_PATH = Path("pae_config.json")


class ManifestType(Enum):
    ASSET = "dl/Resources/%s/Jpn/AssetBundles/Windows/manifest/%s"
    MOVIE = "dl/Resources/%s/Jpn/Movie/PC/High/manifest/%s"
    SOUND = "dl/Resources/%s/Jpn/Sound/manifest/%s"


class AssetType(Enum):
    ASSET = "dl/pool/AssetBundles"
    MOVIE = "dl/pool/Movie"
    SOUND = "dl/pool/Sound"


class BundleType(Enum):
    TEXTURE_2D = "Texture2D"
    Sprite = "Sprite"
    TEXT_ASSET = "TextAsset"


class BundleSource(Enum):
    WEB = 0
    LOCAL = 1  # not implemented


class PricoHost(Enum):
    JP = "prd-priconne-redive.akamaized.net"
    EN = "assets-priconne-redive-us.akamaized.net"  # not implemented


class DownloadMode(str, Enum):
    """Behavior when a target file already exists locally."""

    SKIP = "skip"  # Skip if exists & matches manifest size; redownload if corrupt/size mismatch
    SKIP_ANY = "skip_any"  # Skip any non-empty existing file (fastest)
    REDOWNLOAD = "redownload"  # Always redownload and overwrite existing files


@dataclass
class RuntimeSettings:
    """User-configurable settings loaded at startup (saved to pae_config.json)."""

    # Existing file handling: "skip" | "skip_any" | "redownload"
    download_mode: str = DownloadMode.SKIP.value

    # Conversion controls (manual opt-in at startup instead of auto-converting)
    enable_convert: bool = False
    convert_images: bool = True
    convert_text: bool = True
    convert_storydata: bool = True
    convert_audio: bool = False
    convert_video: bool = False
    image_format: str = ".png"

    # Stability & performance settings
    max_workers: int = 4
    connect_timeout: int = 15
    read_timeout: int = 45
    max_retries: int = 4
    converter_timeout: int = 180

    # Optional pinned TruthVersion (None = auto-detect latest)
    version: int | None = None

    @property
    def mode(self) -> DownloadMode:
        try:
            return DownloadMode(self.download_mode)
        except ValueError:
            return DownloadMode.SKIP

    @property
    def overwrite(self) -> bool:
        return self.mode == DownloadMode.REDOWNLOAD

    @property
    def should_extract_unity(self) -> bool:
        return self.enable_convert and (
            self.convert_images or self.convert_text or self.convert_storydata
        )

    @property
    def should_convert_audio(self) -> bool:
        return self.enable_convert and self.convert_audio

    @property
    def should_convert_video(self) -> bool:
        return self.enable_convert and self.convert_video

    def save(self, path: Path = SETTINGS_PATH) -> None:
        path.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: Path = SETTINGS_PATH) -> "RuntimeSettings":
        if not path.exists():
            return cls()
        try:
            raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            valid = cls.__dataclass_fields__.keys()
            filtered = {k: v for k, v in raw.items() if k in valid}
            settings = cls(**filtered)
            settings.max_workers = max(1, min(12, int(settings.max_workers)))
            return settings
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return cls()

    @classmethod
    def for_legacy_api(cls) -> "RuntimeSettings":
        """Defaults matching original Dataminer() API for backward compatibility (example.py)."""
        return cls(
            download_mode=DownloadMode.SKIP.value,
            enable_convert=True,
            convert_images=True,
            convert_text=True,
            convert_storydata=True,
            convert_audio=True,
            convert_video=True,
            image_format=Config.image_format,
            max_workers=1 if Config.disable_multiprocessing else 4,
        )


@dataclass
class Config:
    image_format: str = ".png"
    bundle_source: BundleSource = BundleSource.WEB
    host: PricoHost = PricoHost.JP
    usmtoolkit_path: Path = Path("usmtoolkit/UsmToolkit.exe")
    vgmstream_path: Path = Path("usmtoolkit/vgmstream/vgmstream-cli.exe")
    disable_multiprocessing: bool = False


UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.58f2"

# disables UnityPy warnings
warnings.filterwarnings("ignore", module="UnityPy")
