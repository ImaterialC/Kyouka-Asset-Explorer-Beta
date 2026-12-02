from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.config import DownloadMode, ManifestType, RuntimeSettings
from src.downloader import RobustDownloader
from src.manifests.entry import parse_manifest_entry
from src.manifests.manifest import Manifest
from src.manifests.movie_manifest import MovieManifest
from src.manifests.sound_manifest import SoundManifest


def _md5(data: bytes) -> str:
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


class ManifestEntryTests(unittest.TestCase):
    def test_parses_current_manifest_with_separate_md5_and_pool_token(self) -> None:
        checksum = "a" * 32
        pool_token = "0123456789abcdef"
        entry = parse_manifest_entry(
            f"a/sample.unity3d,{checksum},{pool_token},1,1234,\n"
        )

        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertEqual(entry.path, "a/sample.unity3d")
        self.assertEqual(entry.content_md5, checksum)
        self.assertEqual(entry.cdn_pool_token, pool_token)
        self.assertEqual(entry.size, 1234)

    def test_parses_legacy_five_column_manifest_using_one_hash_for_both_fields(self) -> None:
        legacy_hash = "b" * 32
        entry = parse_manifest_entry(
            f"a/legacy.unity3d,{legacy_hash},0,5678,\n"
        )

        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertEqual(entry.content_md5, legacy_hash)
        self.assertEqual(entry.cdn_pool_token, legacy_hash)
        self.assertEqual(entry.size, 5678)

    def test_rejects_invalid_content_md5_and_size(self) -> None:
        with self.assertRaisesRegex(ValueError, "valid 32-character content MD5"):
            parse_manifest_entry("a/file,not-md5,0123456789abcdef,1,10,")
        with self.assertRaisesRegex(ValueError, "valid 32-character content MD5"):
            parse_manifest_entry("a/file,,0123456789abcdef,1,10,")
        with self.assertRaisesRegex(ValueError, "invalid size"):
            parse_manifest_entry(f"a/file,{'c' * 32},0123456789abcdef,1,NaN,")

    def test_blank_and_short_rows_are_ignored(self) -> None:
        self.assertIsNone(parse_manifest_entry(""))
        self.assertIsNone(parse_manifest_entry("a/file,only,two"))

    def test_sound_and_movie_manifests_keep_checksum_metadata(self) -> None:
        checksum = "f" * 32
        pool_token = "0011223344556677"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)

            sound_manifest = SoundManifest(10071800, base_dir=root)
            sound_manifest.path.parent.mkdir(parents=True, exist_ok=True)
            sound_manifest.path.write_text(
                f"v/voice.awb,{checksum},{pool_token},1,100,\\n",
                encoding="utf-8",
            )
            with patch.object(SoundManifest, "download", return_value="downloaded"):
                sounds = sound_manifest._read()

            movie_manifest = MovieManifest(10071800, base_dir=root)
            movie_manifest.path.parent.mkdir(parents=True, exist_ok=True)
            movie_manifest.path.write_text(
                f"m/intro.usm,{checksum},{pool_token},1,200,\\n",
                encoding="utf-8",
            )
            with patch.object(MovieManifest, "download", return_value="downloaded"):
                movies = movie_manifest._read()

        self.assertEqual(len(sounds), 1)
        self.assertEqual(sounds[0].hash, pool_token)
        self.assertEqual(sounds[0].content_md5, checksum)
        self.assertEqual(sounds[0].path.as_posix(), (root / "v/awb/voice.awb").as_posix())
        self.assertEqual(len(movies), 1)
        self.assertEqual(movies[0].hash, pool_token)
        self.assertEqual(movies[0].content_md5, checksum)
        self.assertEqual(movies[0].path.as_posix(), (root / "m/usm/intro.usm").as_posix())

    def test_asset_bundle_manifest_keeps_pool_token_for_url_and_checksum_separately(self) -> None:
        checksum = "d" * 32
        pool_token = "fedcba9876543210"
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest = Manifest(
                "assetmanifest",
                "manifest-hash",
                10071800,
                ManifestType.ASSET,
                base_dir=Path(temp_dir),
            )
            manifest.path.parent.mkdir(parents=True, exist_ok=True)
            manifest.path.write_text(
                f"a/storydata_1236001.unity3d,{checksum},{pool_token},1,42,\n",
                encoding="utf-8",
            )
            with patch.object(Manifest, "download", return_value="downloaded"):
                entries = manifest._read()

        self.assertEqual(len(entries), 1)
        bundle = entries[0]
        self.assertEqual(bundle.hash, pool_token)
        self.assertEqual(bundle.cdn_pool_token, pool_token)
        self.assertEqual(bundle.content_md5, checksum)
        self.assertIn(f"/{pool_token[:2]}/{pool_token}", bundle.url)


class _FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size: int):
        midpoint = max(1, len(self.payload) // 2)
        yield self.payload[:midpoint]
        if self.payload[midpoint:]:
            yield self.payload[midpoint:]


class _FakeSession:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        self.calls = 0

    def get(self, *_args, **_kwargs) -> _FakeResponse:
        self.calls += 1
        return _FakeResponse(self.payload)


class DownloadChecksumTests(unittest.TestCase):
    def _downloader(self) -> RobustDownloader:
        return RobustDownloader(
            settings=RuntimeSettings(
                max_retries=0,
                connect_timeout=3,
                read_timeout=5,
                max_workers=1,
            )
        )

    def test_download_verifies_streamed_md5_before_atomic_publish(self) -> None:
        payload = b"correct asset bytes"
        checksum = _md5(payload)
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.bin"
            session = _FakeSession(payload)
            downloader = self._downloader()
            try:
                with patch.object(downloader, "_get_session", return_value=session):
                    status = downloader.download(
                        "https://cdn.invalid/asset",
                        destination,
                        expected_size=len(payload),
                        expected_md5=checksum,
                        mode=DownloadMode.REDOWNLOAD,
                        quiet=True,
                    )
                self.assertEqual(status, "downloaded")
                self.assertEqual(destination.read_bytes(), payload)
                self.assertEqual(session.calls, 1)
                self.assertEqual(list(destination.parent.glob("*.part")), [])
            finally:
                downloader.close()

    def test_md5_mismatch_preserves_existing_destination_and_removes_partial_file(self) -> None:
        expected_payload = b"right bytes"
        wrong_payload = b"wrong bytes"
        self.assertEqual(len(expected_payload), len(wrong_payload))
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.bin"
            original = b"previous known-good file"
            destination.write_bytes(original)
            session = _FakeSession(wrong_payload)
            downloader = self._downloader()
            try:
                with patch.object(downloader, "_get_session", return_value=session):
                    with self.assertRaisesRegex(IOError, "Content MD5 mismatch"):
                        downloader.download(
                            "https://cdn.invalid/asset",
                            destination,
                            expected_size=len(wrong_payload),
                            expected_md5=_md5(expected_payload),
                            mode=DownloadMode.REDOWNLOAD,
                            quiet=True,
                        )
                self.assertEqual(destination.read_bytes(), original)
                self.assertEqual(list(destination.parent.glob("*.part")), [])
            finally:
                downloader.close()

    def test_same_size_corrupt_cache_is_redownloaded_in_skip_mode(self) -> None:
        payload = b"good"
        checksum = _md5(payload)
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.bin"
            destination.write_bytes(b"evil")
            session = _FakeSession(payload)
            downloader = self._downloader()
            try:
                with patch.object(downloader, "_get_session", return_value=session):
                    status = downloader.download(
                        "https://cdn.invalid/asset",
                        destination,
                        expected_size=len(payload),
                        expected_md5=checksum,
                        mode=DownloadMode.SKIP,
                        quiet=True,
                    )
                self.assertEqual(status, "downloaded")
                self.assertEqual(destination.read_bytes(), payload)
                self.assertEqual(session.calls, 1)
            finally:
                downloader.close()

    def test_matching_local_file_is_skipped_without_network_request(self) -> None:
        payload = b"verified"
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.bin"
            destination.write_bytes(payload)
            downloader = self._downloader()
            try:
                with patch.object(downloader, "_get_session") as get_session:
                    status = downloader.download(
                        "https://cdn.invalid/asset",
                        destination,
                        expected_size=len(payload),
                        expected_md5=_md5(payload),
                        mode=DownloadMode.SKIP,
                        quiet=True,
                    )
                self.assertEqual(status, "skipped")
                get_session.assert_not_called()
            finally:
                downloader.close()

    def test_skip_any_is_an_explicit_integrity_bypass(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.bin"
            destination.write_bytes(b"existing bytes")
            downloader = self._downloader()
            try:
                with patch.object(downloader, "_get_session") as get_session:
                    status = downloader.download(
                        "https://cdn.invalid/asset",
                        destination,
                        expected_size=999,
                        expected_md5="e" * 32,
                        mode=DownloadMode.SKIP_ANY,
                        quiet=True,
                    )
                self.assertEqual(status, "skipped")
                get_session.assert_not_called()
            finally:
                downloader.close()


if __name__ == "__main__":
    unittest.main()
