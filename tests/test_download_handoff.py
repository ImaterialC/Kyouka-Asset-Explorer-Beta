"""Headless coverage for exact Download handoffs."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.config import RuntimeSettings
from src.dataminer import Dataminer, DatamineSummary
from src.download_handoff import (
    DownloadTabEvent, DownloadTabState, QueuedDownloadItem, build_queue_preview_rows,
    compute_advanced_filter_badge, merge_queued_items, queue_target_key,
    reconcile_queue_after_run, reduce_download_tab_state, summarize_download_queue,
)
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
