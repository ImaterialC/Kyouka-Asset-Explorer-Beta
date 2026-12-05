from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.config import DownloadMode, ManifestType, RuntimeSettings
from src.downloader import RobustDownloader
from src.manifests.asset_manifest import AssetManifest
from src.manifests.manifest import Manifest


class _Response:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_args: object) -> bool:
        return False

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size: int = 64 * 1024):
        del chunk_size
        yield self.payload


def _md5(payload: bytes) -> str:
    return hashlib.md5(payload, usedforsecurity=False).hexdigest()


class _ChunkedResponse:
    def __init__(self, chunks: list[bytes]) -> None:
        self.chunks = chunks
        self.chunks_yielded = 0

    def __enter__(self) -> "_ChunkedResponse":
        return self

    def __exit__(self, *_args: object) -> bool:
        return False

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size: int = 64 * 1024):
        del chunk_size
        for chunk in self.chunks:
            self.chunks_yielded += 1
            yield chunk


class DownloaderContentMd5Tests(unittest.TestCase):
    def _downloader(self) -> RobustDownloader:
        return RobustDownloader(
            settings=RuntimeSettings(
                download_mode=DownloadMode.SKIP.value,
                max_retries=0,
            )
        )

    def test_download_verifies_md5_before_replacing_existing_file(self) -> None:
        expected_payload = b"correct bytes"
        incorrect_payload = b"invalid bytes"
        self.assertEqual(len(expected_payload), len(incorrect_payload))

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.unity3d"
            previous_file = b"previous good"
            self.assertEqual(len(previous_file), len(expected_payload))
            destination.write_bytes(previous_file)
            downloader = self._downloader()
            try:
                with patch.object(
                    downloader._session,
                    "get",
                    return_value=_Response(incorrect_payload),
                ):
                    with self.assertRaisesRegex(IOError, "Content MD5 mismatch"):
                        downloader.download(
                            "https://cdn.invalid/asset",
                            destination,
                            expected_size=len(expected_payload),
                            expected_md5=_md5(expected_payload),
                        )

                # Failed verification must not replace the previous local file.
                self.assertEqual(destination.read_bytes(), previous_file)
                self.assertEqual(list(Path(temp_dir).glob("*.part")), [])
            finally:
                downloader.close()

    def test_stream_stops_before_writing_bytes_beyond_manifest_size(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.unity3d"
            previous = b"previous verified bytes"
            destination.write_bytes(previous)
            response = _ChunkedResponse([b"abc", b"de", b"not-read"])
            downloader = self._downloader()
            try:
                with patch.object(downloader._session, "get", return_value=response):
                    with self.assertRaisesRegex(IOError, "Download exceeded expected size"):
                        downloader.download(
                            "https://cdn.invalid/asset",
                            destination,
                            expected_size=4,
                        )

                self.assertEqual(response.chunks_yielded, 2)
                self.assertEqual(destination.read_bytes(), previous)
                self.assertEqual(list(Path(temp_dir).glob("*.part")), [])
            finally:
                downloader.close()

    def test_same_size_cache_with_wrong_md5_is_redownloaded(self) -> None:
        expected_payload = b"correct bytes"
        stale_payload = b"invalid bytes"
        self.assertEqual(len(expected_payload), len(stale_payload))

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.unity3d"
            destination.write_bytes(stale_payload)
            downloader = self._downloader()
            try:
                with patch.object(
                    downloader._session,
                    "get",
                    return_value=_Response(expected_payload),
                ) as get:
                    status = downloader.download(
                        "https://cdn.invalid/asset",
                        destination,
                        expected_size=len(expected_payload),
                        expected_md5=_md5(expected_payload),
                    )

                self.assertEqual(status, "downloaded")
                self.assertEqual(destination.read_bytes(), expected_payload)
                get.assert_called_once()
            finally:
                downloader.close()

    def test_skip_any_preserves_explicit_non_empty_cache_bypass(self) -> None:
        stale_payload = b"same size, wrong bytes"

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.unity3d"
            destination.write_bytes(stale_payload)
            downloader = self._downloader()
            try:
                with patch.object(downloader._session, "get") as get:
                    status = downloader.download(
                        "https://cdn.invalid/asset",
                        destination,
                        expected_size=len(stale_payload),
                        expected_md5=_md5(b"same size, valid bytes"),
                        mode=DownloadMode.SKIP_ANY,
                    )

                self.assertEqual(status, "skipped")
                self.assertEqual(destination.read_bytes(), stale_payload)
                get.assert_not_called()
            finally:
                downloader.close()

    def test_matching_size_and_md5_cache_is_skipped_without_network(self) -> None:
        payload = b"verified cached asset"

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.unity3d"
            destination.write_bytes(payload)
            downloader = self._downloader()
            try:
                with patch.object(downloader._session, "get") as get:
                    status = downloader.download(
                        "https://cdn.invalid/asset",
                        destination,
                        expected_size=len(payload),
                        expected_md5=_md5(payload),
                    )

                self.assertEqual(status, "skipped")
                get.assert_not_called()
            finally:
                downloader.close()


    def test_unknown_size_without_digest_redownloads_non_empty_cache(self) -> None:
        previous_payload = b"stale or corrupt cached media"
        fresh_payload = b"fresh bytes from the configured CDN"

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "voice.awb"
            destination.write_bytes(previous_payload)
            downloader = self._downloader()
            try:
                with patch.object(
                    downloader._session,
                    "get",
                    return_value=_Response(fresh_payload),
                ) as get:
                    status = downloader.download(
                        "https://cdn.invalid/voice",
                        destination,
                        expected_size=0,
                        expected_md5="",
                    )

                self.assertEqual(status, "downloaded")
                self.assertEqual(destination.read_bytes(), fresh_payload)
                get.assert_called_once()
                self.assertEqual(list(Path(temp_dir).glob("*.part")), [])
            finally:
                downloader.close()

    def test_skip_any_remains_explicit_bypass_for_unknown_size_media(self) -> None:
        previous_payload = b"unverified cached media"

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "voice.awb"
            destination.write_bytes(previous_payload)
            downloader = self._downloader()
            try:
                with patch.object(downloader._session, "get") as get:
                    status = downloader.download(
                        "https://cdn.invalid/voice",
                        destination,
                        expected_size=0,
                        expected_md5="",
                        mode=DownloadMode.SKIP_ANY,
                    )

                self.assertEqual(status, "skipped")
                self.assertEqual(destination.read_bytes(), previous_payload)
                get.assert_not_called()
            finally:
                downloader.close()



class MalformedManifestRowTests(unittest.TestCase):
    def _write_rows(self, manifest, rows: list[str]) -> None:
        manifest.path.parent.mkdir(parents=True, exist_ok=True)
        manifest.path.write_text("\n".join(rows) + "\n", encoding="utf-8")

    def test_asset_manifest_skips_invalid_size_rows_and_keeps_valid_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest = Manifest(
                "assetmanifest",
                "manifest-token",
                10071800,
                ManifestType.ASSET,
                base_dir=Path(temp_dir),
            )
            self._write_rows(
                manifest,
                [
                    "a/bad.unity3d,md5,pool,0,not-a-number",
                    "a/negative.unity3d,md5,pool,0,-1",
                    "a/short.unity3d,md5",
                    "a/good.unity3d,md5,pool,0,123",
                ],
            )
            with patch.object(manifest, "download"):
                bundles = manifest._read()
            self.assertEqual([item.name for item in bundles], ["good.unity3d"])
            self.assertEqual(bundles[0].size, 123)

    def test_sound_and_movie_manifests_skip_invalid_size_rows(self) -> None:
        from src.manifests.movie_manifest import MovieManifest
        from src.manifests.sound_manifest import SoundManifest

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            sound = SoundManifest(10071800, base_dir=root)
            self._write_rows(
                sound,
                [
                    "v/bad.awb,old,new,0,NaN",
                    "v/good.awb,old,new,0,456",
                ],
            )
            movie = MovieManifest(10071800, base_dir=root)
            self._write_rows(
                movie,
                [
                    "m/bad.usm,old,new,0,",
                    "m/good.usm,old,new,0,789",
                ],
            )
            with patch.object(sound, "download"), patch.object(movie, "download"):
                sounds = sound._read()
                movies = movie._read()
            self.assertEqual([item.name for item in sounds], ["good.awb"])
            self.assertEqual(sounds[0].size, 456)
            self.assertEqual([item.name for item in movies], ["good.usm"])
            self.assertEqual(movies[0].size, 789)


    def test_asset_manifest_skips_malformed_index_rows_and_keeps_valid_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest = AssetManifest(10071800, base_dir=Path(temp_dir))
            self._write_rows(
                manifest,
                [
                    "assetmanifest,bad-hash,pool,0,not-a-number",
                    "assetmanifest,negative-hash,pool,0,-5",
                    ",empty-path,pool,0,10",
                    "too,few,columns",
                    "assetmanifest,good-hash,pool,0,123",
                ],
            )
            with patch.object(manifest, "download"):
                entries = manifest._read()

            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0].name, "assetmanifest")
            self.assertEqual(entries[0].size, 123)


class ManifestContentMd5Tests(unittest.TestCase):
    def test_manifest_keeps_content_md5_separate_from_pool_url_token(self) -> None:
        payload = b"manifest fixture"
        content_md5 = _md5(payload)
        pool_token = "09a0933e0a0055cd"

        with tempfile.TemporaryDirectory() as temp_dir:
            manifest = Manifest(
                "assetmanifest",
                "manifest-index-token",
                10071800,
                ManifestType.ASSET,
                base_dir=Path(temp_dir),
            )
            manifest.path.parent.mkdir(parents=True, exist_ok=True)
            manifest.path.write_text(
                f"a/example.unity3d,{content_md5},{pool_token},0,{len(payload)}\n",
                encoding="utf-8",
            )

            with patch.object(manifest, "download"):
                bundles = manifest._read()

            self.assertEqual(len(bundles), 1)
            bundle = bundles[0]
            self.assertEqual(bundle.content_md5, content_md5)
            self.assertEqual(bundle.hash, pool_token)
            self.assertTrue(bundle.url.endswith(f"/{pool_token[:2]}/{pool_token}"))

            downloader = Mock()
            bundle.download(downloader=downloader)
            self.assertEqual(
                downloader.download.call_args.kwargs["expected_md5"],
                content_md5,
            )




class OriginalMediaManifestPathTests(unittest.TestCase):
    def test_sound_manifest_retains_cdn_path_separately_from_awb_storage_path(self) -> None:
        from src.manifests.sound_manifest import SoundManifest

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = SoundManifest(10071800, base_dir=root)
            manifest.path.parent.mkdir(parents=True, exist_ok=True)
            manifest.path.write_text(
                "v/voice_100101.awb,old-token,new-token,0,123\n"
                "b/bgm_0001.awb,old-token,new-token,0,456\n"
                "s/se_0001.awb,old-token,new-token,0,789\n",
                encoding="utf-8",
            )
            with patch.object(manifest, "download"):
                files = manifest._read()

            self.assertEqual(
                [item.raw_path for item in files],
                ["v/voice_100101.awb", "b/bgm_0001.awb", "s/se_0001.awb"],
            )
            self.assertEqual(
                files[0].path,
                root / "v" / "awb" / "voice_100101.awb",
            )

    def test_movie_manifest_retains_cdn_path_separately_from_usm_storage_path(self) -> None:
        from src.manifests.movie_manifest import MovieManifest

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = MovieManifest(10071800, base_dir=root)
            manifest.path.parent.mkdir(parents=True, exist_ok=True)
            manifest.path.write_text(
                "m/ub_1001001.usm,old-token,new-token,0,1234\n",
                encoding="utf-8",
            )
            with patch.object(manifest, "download"):
                files = manifest._read()

            self.assertEqual(files[0].raw_path, "m/ub_1001001.usm")
            self.assertEqual(
                files[0].path,
                root / "m" / "usm" / "ub_1001001.usm",
            )


if __name__ == "__main__":
    unittest.main()
