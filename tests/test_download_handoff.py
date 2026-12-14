"""Headless coverage for exact Download handoffs."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.config import Config, RuntimeSettings
from src.dataminer import Dataminer, DatamineSummary
from src.download_handoff import (
    DownloadTabEvent, DownloadTabState, QueuedDownloadItem, build_queue_preview_rows,
    compute_advanced_filter_badge, merge_queued_items, queue_item_identity, queue_target_key,
    reconcile_queue_after_run, reduce_download_tab_state, summarize_download_queue,
)
from src.files.sound_file import SoundFile
from src.manifests.sound_manifest import SoundManifest
from src.metadata_asset_links import MetadataAssetMatch
from src.preset_capabilities import PresetCapabilityKind


class Manifest:
    name = "manifest"

    def get_files(self, _filter):
        return [SimpleNamespace(name="file", size=15, path="a/file", raw_path="hidden.sig")]


class DownloadHandoffTests(unittest.TestCase):
    def setUp(self):
        self.match = MetadataAssetMatch("manifest", "file", "asset_bundle", 15, "a/file",
                                        matched_queries=("cdn_explorer",))
        self.items, _ = merge_queued_items(
            [], [replace(self.match, raw_path=f"A\\{i}") for i in range(5)],
            origin="metadata", source_truth_version=10,
        )

    def test_identity_origin_and_version(self):
        summary = summarize_download_queue(self.items)
        self.assertEqual((summary.count, summary.total_bytes, summary.source_badge),
                         (5, 75, "From Metadata"))
        self.assertEqual(summary.capability_kind, PresetCapabilityKind.ASSET_BUNDLE)
        same = replace(self.match, raw_path="a/0")
        items, added = merge_queued_items(
            self.items, [same, replace(same, hash="hash"), replace(same, content_md5="md5")],
            origin="explorer", source_truth_version=11,
        )
        self.assertEqual(added, 2)
        summary = summarize_download_queue(items, active_truth_version=11)
        self.assertEqual(summary.source_badge, "From Explorer & Metadata")
        self.assertEqual(summary.source_truth_versions, (10, 11))
        self.assertTrue(summary.truth_version_mismatch)
        self.assertFalse(summarize_download_queue(self.items, active_truth_version=10).truth_version_mismatch)
        self.assertTrue(summarize_download_queue(self.items, active_truth_version=11).truth_version_mismatch)
        self.assertEqual(items[0].origins, {"explorer", "metadata"})

    def test_guard_before_network_and_queue_operations(self):
        miner = object.__new__(Dataminer)
        with patch("src.dataminer.RobustDownloader") as downloader:
            for field, value in (("path", "evil.CDB"), ("raw_path", "evil.Sig"),
                                 ("asset_name", "evil.cdb"), ("kind", "cdb"), ("kind", "other")):
                match = replace(self.match, **{field: value})
                unsafe = [QueuedDownloadItem(match, frozenset({"explorer"}))]
                with self.subTest(field=field):
                    with self.assertRaises(ValueError):
                        merge_queued_items([], [match], origin="metadata", source_truth_version=None)
                    with self.assertRaises(ValueError):
                        summarize_download_queue(unsafe)
                    with self.assertRaises(ValueError):
                        build_queue_preview_rows(unsafe, ".")
                    with self.assertRaises(ValueError):
                        miner.download_cdn_assets([self.match, match], settings=RuntimeSettings())
            downloader.assert_not_called()

    def test_guard_after_resolution_closes_session(self):
        miner = object.__new__(Dataminer)
        with (patch("src.dataminer.RobustDownloader") as downloader,
              patch.object(Dataminer, "get_manifests", return_value=[Manifest()]),
              patch.object(Dataminer, "_run_pipeline") as pipeline):
            with self.assertRaisesRegex(ValueError, "CDB"):
                miner.download_cdn_assets([self.match], settings=RuntimeSettings())
            pipeline.assert_not_called()
            downloader.return_value.close.assert_called_once()

    def test_exact_resolution_rejects_changed_raw_path_or_field_two_before_download(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = RuntimeSettings(output_dir=tmp)
            miner = Dataminer(version=100, settings=settings)
            manifest = Manifest()
            manifest._base_dir = root
            bundle = AssetBundle("a/file", "b" * 32, 15, base_dir=root, content_md5="a" * 32)
            match = replace(self.match, hash=bundle.hash, raw_path=r"a\file", content_md5="A" * 32)
            with (patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                  patch.object(manifest, "get_files", return_value=[bundle]),
                  patch("src.dataminer.RobustDownloader") as downloader,
                  patch.object(Dataminer, "_run_pipeline") as pipeline):
                for stale in (replace(match, raw_path="a/moved"),
                              replace(match, content_md5=bundle.hash)):
                    with self.subTest(stale=stale), self.assertRaisesRegex(ValueError, "not found"):
                        miner.download_cdn_assets([match, stale])
                bundle.content_md5 = ""
                with self.assertRaisesRegex(ValueError, "not found"):
                    miner.download_cdn_assets([match])
                pipeline.assert_not_called()
                self.assertEqual(downloader.return_value.close.call_count, 3)

    def test_digest_only_difference_survives_resolution_and_prefilter_exclusion(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = RuntimeSettings(output_dir=tmp, skip_unindexed_content_bundles=True)
            miner = Dataminer(version=100, settings=settings)
            manifest = Manifest()
            manifest._base_dir = root
            bundles = [AssetBundle("a/file", "pool", 15, base_dir=root, content_md5=c * 32)
                       for c in "ab"]
            matches = [replace(self.match, hash="pool", raw_path="a/file", content_md5=b.content_md5)
                       for b in bundles]
            with (patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                  patch.object(manifest, "get_files", return_value=bundles),
                  patch.object(Dataminer, "_run_pipeline") as pipeline):
                summary = miner.download_cdn_assets(
                    [*matches, matches[0]], honor_skip_unindexed=True, content_profile="text_story",
                )
                pipeline.assert_not_called()
            self.assertEqual(summary.unknown_content_skipped, 2)
            self.assertEqual(summary.excluded_queue_identities, list(map(queue_item_identity, matches)))
            self.assertEqual(summary.excluded_target_keys, list(map(queue_target_key, matches)))
            with (patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                  patch.object(manifest, "get_files", return_value=bundles),
                  patch.object(AssetBundle, "download") as download):
                with self.assertRaisesRegex(ValueError, "one entry per output path"):
                    miner.download_cdn_assets(matches)
                download.assert_not_called()

    def test_inventory_failure_retains_valid_raw_download_for_retry(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            miner = Dataminer(version=100, settings=RuntimeSettings(output_dir=tmp, enable_convert=False))
            manifest = Manifest()
            manifest._base_dir = root
            bundle = AssetBundle("a/file", "pool", 15, base_dir=root)
            bundle.path.parent.mkdir(parents=True)
            bundle.path.write_bytes(b"x" * 15)
            match = replace(self.match, hash="pool", raw_path="a/file")
            items, _ = merge_queued_items([], [match], origin="metadata", source_truth_version=100)
            with (patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                  patch.object(manifest, "get_files", return_value=[bundle]),
                  patch.object(AssetBundle, "download", return_value="skipped"),
                  patch("src.dataminer.AssetInventory", side_effect=OSError("unavailable")),
                  patch.object(Dataminer, "_save_failed_records")):
                summary = miner.download_cdn_assets([match])
            self.assertEqual(summary.asset_inventory_failures, 1)
            self.assertEqual(summary.satisfied_queue_identities, [])
            self.assertEqual(reconcile_queue_after_run(items, items, summary).remaining_items, items)
            self.assertEqual(bundle.path.read_bytes(), b"x" * 15)

    def test_successful_queue_conversions_release_both_selections_and_keep_raw(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = RuntimeSettings(output_dir=tmp, enable_convert=True, convert_audio=True)
            miner = Dataminer(version=100, settings=settings)
            manifest = SoundManifest(100, base_dir=root)
            sounds = [SoundFile(f"v/{token}.awb", token, 15, base_dir=root)
                      for token in ("one", "two")]
            matches = [MetadataAssetMatch(manifest.name, item.name, "sound", 15,
                                          item.raw_path, item.hash, raw_path=item.raw_path)
                       for item in sounds]
            items, _ = merge_queued_items([], matches, origin="explorer", source_truth_version=100)

            def download(item, **kwargs):
                item.path.parent.mkdir(exist_ok=True, parents=True)
                item.path.write_bytes(b"x" * 15)
                return "downloaded"

            with (patch.object(Config, "disable_multiprocessing", True),
                  patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                  patch.object(manifest, "get_files", return_value=sounds),
                  patch.object(SoundFile, "download", download),
                  patch.object(SoundFile, "convert", return_value="converted"),
                  patch("src.dataminer.RawCleanup") as cleanup,
                  patch.object(Dataminer, "_save_failed_records")):
                summary = miner.download_cdn_assets(matches)
                cleanup.assert_not_called()
            self.assertEqual((summary.converted, summary.downloaded_bytes), (2, 30))
            self.assertEqual(reconcile_queue_after_run(items, items, summary).remaining_items, [])
            for item in sounds:
                self.assertEqual(item.path.read_bytes(), b"x" * 15)

    def test_media_without_digest_reports_only_the_successful_exact_identity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            miner = Dataminer(version=100, settings=RuntimeSettings(output_dir=tmp, enable_convert=False))
            manifest = SoundManifest(100, base_dir=root)
            sounds = [SoundFile(f"v/{token}/voice.awb", token, 15, base_dir=root, raw_path="v/voice.awb")
                      for token in ("one", "two")]
            matches = [MetadataAssetMatch(manifest.name, s.name, "sound", 15,
                                          s.path.relative_to(root).as_posix(), s.hash, raw_path=s.raw_path)
                       for s in sounds]
            items, _ = merge_queued_items([], matches, origin="explorer", source_truth_version=100)
            with (patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                  patch.object(manifest, "get_files", return_value=sounds),
                  patch.object(sounds[0], "download", return_value="downloaded"),
                  patch.object(sounds[1], "download", side_effect=OSError("unavailable")),
                  patch.object(Dataminer, "_save_failed_records")):
                summary = miner.download_cdn_assets(matches)
            self.assertEqual((summary.downloaded, summary.failed_downloads), (1, 1))
            self.assertEqual(summary.satisfied_target_keys, [queue_target_key(matches[0])])
            self.assertEqual(summary.satisfied_queue_identities, [queue_item_identity(matches[0])])
            self.assertEqual(reconcile_queue_after_run(items, items, summary).remaining_items, items[1:])

    def test_ambiguous_delta_keys_cannot_resolve_a_failed_cancelled_or_excluded_sibling(self):
        a = replace(self.match, raw_path="a/file", hash="pool", content_md5="a" * 32)
        for b in (replace(a, hash="other"), replace(a, content_md5="b" * 32)):
            items, _ = merge_queued_items([], [a, b], origin="metadata", source_truth_version=10)
            key = queue_target_key(a)
            self.assertEqual(key, queue_target_key(b))
            for flags in (dict(failed_converts=1), dict(cancelled=True), dict(excluded_target_keys=[key])):
                with self.subTest(b=b, flags=flags):
                    summary = DatamineSummary(satisfied_target_keys=[key], **flags)
                    self.assertEqual(reconcile_queue_after_run(items, items, summary).remaining_items, items)
                    summary.satisfied_queue_identities = [queue_item_identity(a)]
                    if summary.excluded_target_keys:
                        summary.excluded_queue_identities = [queue_item_identity(b)]
                    result = reconcile_queue_after_run(items, items, summary)
                    self.assertEqual(result.remaining_items, items[1:])
                    self.assertEqual((result.resolved_count, result.retained_count), (1, 1))

    def test_preview_containment_and_media(self):
        items, _ = merge_queued_items(
            self.items[:1], [replace(self.match, kind="movie", path="../escape"),
                             replace(self.match, kind="sound", path="v/file")],
            origin="explorer", source_truth_version=None,
        )
        self.assertEqual(summarize_download_queue(items).capability_kind, PresetCapabilityKind.CUSTOM)
        rows = build_queue_preview_rows(items, "out")
        self.assertEqual(Path(rows[0][2]).resolve(), Path("out/a/file").resolve())
        self.assertIn("path unavailable", rows[1][2])
        self.assertIn("Audio", rows[2][0])

    def test_partial_and_cancelled_runs_do_not_drop_unresolved_targets(self):
        batch = self.items[:4]
        keys = [queue_target_key(item.match) for item in batch]
        for field in ("cancelled", "failed_downloads", "failed_converts", "content_scan_failures",
                      "asset_inventory_failures", "content_filtered_bundles", "unknown_content_skipped"):
            with self.subTest(field=field):
                summary = DatamineSummary(**{field: 1})
                self.assertEqual(reconcile_queue_after_run(self.items, batch, summary).remaining_items,
                                 self.items)
                summary.satisfied_target_keys = keys[:3]
                result = reconcile_queue_after_run(self.items, batch, summary)
                self.assertEqual(result.remaining_items, self.items[3:])
                self.assertTrue(result.had_unresolved)
        excluded = DatamineSummary(satisfied_target_keys=keys, excluded_target_keys=keys[2:])
        self.assertEqual(reconcile_queue_after_run(self.items, batch, excluded).remaining_items,
                         self.items[2:])
        self.assertEqual(reconcile_queue_after_run(self.items, batch, DatamineSummary()).remaining_items,
                         self.items[4:])

    def test_reducer_highlights_parking_and_resume(self):
        state = DownloadTabState()
        def send(kind, count=1, **kwargs):
            nonlocal state
            state = reduce_download_tab_state(state, DownloadTabEvent(kind, **kwargs), queue_count=count)
        send("drawer_toggled")
        self.assertTrue(state.advanced_expanded)
        send("queue_added")
        send("drawer_toggled")
        send("preset_highlighted", preset_kind="builtin", label="Movie")
        self.assertEqual(state.mode, "queue")
        self.assertFalse(state.advanced_expanded)
        for special in ("delta", "cdb"):
            send("preset_highlighted", preset_kind=special)
            self.assertEqual(state.mode, "filter")
            self.assertEqual(state.applied_origin, "default")
            send("queue_resumed")
            self.assertEqual(state.highlighted_preset_kind, "none")
        send("queue_run_finished")
        self.assertEqual(state.mode, "queue")
        send("queue_run_finished", 0)
        self.assertEqual(state.mode, "filter")
        send("preset_applied", preset_kind="saved", label="Recipe")
        send("preset_highlighted", preset_kind="builtin", label="Other")
        self.assertEqual(state.applied_label, "Recipe")
        send("manual_filter_edit")
        self.assertTrue(state.applied_manual_modified)
        for event in ("validation_error_on_action", "exact_target_applied", "manifest_sent",
                      "preset_all_cdn_cleared"):
            send(event)
            self.assertTrue(state.advanced_expanded)
            send("drawer_toggled")

    def test_wcag_badge_contrast(self):
        from src.ui.download_right_panel import BADGE_COLORS

        def luminance(color):
            components = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                      for v in components]
            return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

        for tone, pair in BADGE_COLORS.items():
            with self.subTest(tone=tone):
                dark, light = sorted(map(luminance, pair))
                self.assertGreaterEqual((light + 0.05) / (dark + 0.05), 4.5)

    def test_badge_priority(self):
        for valid, modified, prefix in [(False, False, "Invalid"), (True, False, "Saved recipe"),
                                        (True, True, "Custom")]:
            badge = compute_advanced_filter_badge(
                "m", "", "", True, "a/", "one,two", filters_valid=valid,
                applied_origin="saved", applied_manual_modified=modified,
            )
            self.assertTrue(badge.badge_text.startswith(prefix))
            if valid:
                self.assertIn("2 excl. · Literal", badge.badge_text)
