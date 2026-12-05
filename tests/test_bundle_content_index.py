from __future__ import annotations

import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path

from src.bundle_content_index import (
    BundleContentIndex,
    BundleContentSummary,
    INDEX_FORMAT_VERSION,
)


def _store_content_index_entry(path, bundle_hash, local_sha256, ready, release) -> None:
    """Spawn worker that deliberately saves from a preloaded stale snapshot."""
    index = BundleContentIndex(Path(path))
    summary = BundleContentSummary(image_assets=1 if bundle_hash == "worker-a" else 2)
    index.store(
        bundle_hash,
        100,
        f"a/{bundle_hash}.unity3d",
        f"{bundle_hash}.unity3d",
        summary,
        local_sha256=local_sha256,
        persist=False,
    )
    ready.put(bundle_hash)
    if not release.wait(timeout=10):
        raise RuntimeError("Timed out waiting for concurrent cache writers.")
    index.save()


class BundleContentIndexFreshnessTests(unittest.TestCase):
    def test_manifest_content_md5_is_part_of_cache_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            index = BundleContentIndex(Path(temp_dir) / "content-index.json")
            first_md5 = "1" * 32
            second_md5 = "2" * 32
            summary = BundleContentSummary(image_assets=3)

            index.store(
                "same-pool-token",
                100,
                "a/example.unity3d",
                "example.unity3d",
                summary,
                manifest_content_md5=first_md5,
            )

            self.assertEqual(
                index.lookup(
                    "same-pool-token",
                    100,
                    "a/example.unity3d",
                    manifest_content_md5=first_md5,
                ),
                summary,
            )
            self.assertIsNone(
                index.lookup(
                    "same-pool-token",
                    100,
                    "a/example.unity3d",
                    manifest_content_md5=second_md5,
                )
            )

    def test_missing_manifest_md5_requires_exact_local_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            index = BundleContentIndex(Path(temp_dir) / "content-index.json")
            first_sha = "a" * 64
            second_sha = "b" * 64
            summary = BundleContentSummary(text_assets=2)
            index.store(
                "same-pool-token",
                100,
                "a/example.unity3d",
                "example.unity3d",
                summary,
                local_sha256=first_sha,
            )

            self.assertIsNone(
                index.lookup("same-pool-token", 100, "a/example.unity3d")
            )
            self.assertEqual(
                index.lookup(
                    "same-pool-token",
                    100,
                    "a/example.unity3d",
                    local_sha256=first_sha,
                ),
                summary,
            )
            self.assertIsNone(
                index.lookup(
                    "same-pool-token",
                    100,
                    "a/example.unity3d",
                    local_sha256=second_sha,
                )
            )

    def test_pool_token_and_size_alone_cannot_create_a_cache_entry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            index = BundleContentIndex(Path(temp_dir) / "content-index.json")
            index.store(
                "same-pool-token",
                100,
                "a/example.unity3d",
                "example.unity3d",
                BundleContentSummary(image_assets=1),
            )

            self.assertEqual(index.indexed_bundles, 0)
            self.assertFalse(index.dirty)
            self.assertIsNone(
                index.lookup("same-pool-token", 100, "a/example.unity3d")
            )

    def test_legacy_cache_format_is_invalidated(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "content-index.json"
            path.write_text(
                json.dumps(
                    {
                        "format_version": INDEX_FORMAT_VERSION - 1,
                        "bundles": {
                            "sha:old|path:a/example.unity3d": {
                                "hash": "old",
                                "size": 100,
                                "content": {"image_assets": 1},
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )

            index = BundleContentIndex(path)
            self.assertEqual(index.indexed_bundles, 0)


    def test_concurrent_process_saves_merge_entries_from_stale_snapshots(self) -> None:
        context = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "content-index.json"
            ready = context.Queue()
            release = context.Event()
            workers = [
                context.Process(
                    target=_store_content_index_entry,
                    args=(str(path), "worker-a", "a" * 64, ready, release),
                ),
                context.Process(
                    target=_store_content_index_entry,
                    args=(str(path), "worker-b", "b" * 64, ready, release),
                ),
            ]
            for worker in workers:
                worker.start()
            try:
                observed = {ready.get(timeout=10), ready.get(timeout=10)}
                self.assertEqual(observed, {"worker-a", "worker-b"})
            finally:
                release.set()
            for worker in workers:
                worker.join(timeout=10)
                self.assertFalse(worker.is_alive(), "A cache writer failed to exit.")
                self.assertEqual(worker.exitcode, 0)

            reloaded = BundleContentIndex(path)
            self.assertEqual(
                reloaded.lookup(
                    "worker-a", 100, "a/worker-a.unity3d", local_sha256="a" * 64
                ),
                BundleContentSummary(image_assets=1),
            )
            self.assertEqual(
                reloaded.lookup(
                    "worker-b", 100, "a/worker-b.unity3d", local_sha256="b" * 64
                ),
                BundleContentSummary(image_assets=2),
            )
            self.assertEqual(reloaded.indexed_bundles, 2)


if __name__ == "__main__":
    unittest.main()
