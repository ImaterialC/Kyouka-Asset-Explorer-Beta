"""Headless unit tests for src/cdn_explorer_tree.py (Wave 4C, Issue #146 Stage 3)."""
from __future__ import annotations

import ast
import random
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import src.cdn_explorer_tree as cet
from src.alias_catalog import AliasCatalog, AliasResolution, UnitAliasRecord
from src.asset_bundle import AssetBundle
from src.config import ManifestType, RuntimeSettings
from src.dataminer import Dataminer
from src.files.cdb_file import CdbFile
from src.files.movie_file import MovieFile
from src.files.sound_file import SoundFile
from src.manifests.manifest import Manifest
from src.manifests.movie_manifest import MovieManifest
from src.manifests.sound_manifest import SoundManifest


def _sample_targets() -> list[cet.ExplorerTarget]:
    md5_a = "11111111111111111111111111111111"
    md5_b = "22222222222222222222222222222222"
    md5_c = "33333333333333333333333333333333"
    md5_cdb = "44444444444444444444444444444444"
    return [
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="storydata_assetmanifest",
            raw_path="a/storydata_storydata_1001012.unity3d",
            size=2048,
            content_md5=md5_a,
            pool_token="pool_story_1",
        ),
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="storydata2_assetmanifest",
            raw_path="a/storydata_movie_210800901.unity3d",
            size=4096,
            content_md5=md5_b,
            pool_token="pool_sub_1",
        ),
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="unit_assetmanifest",
            raw_path="a/unit_unit_103601.unity3d",
            size=8192,
            content_md5=md5_c,
            pool_token="pool_unit_kyouka",
        ),
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="unit_assetmanifest",
            raw_path="a/unit_unit_122701.unity3d",
            size=9000,
            content_md5=md5_c,
            pool_token="pool_unit_skyouka",
        ),
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="storydata_assetmanifest",
            raw_path="a/storydata_1036012.unity3d",
            size=3000,
            content_md5=md5_a,
            pool_token="pool_story_7digit",
        ),
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="room_assetmanifest",
            raw_path="a/room_furniture_001.unity3d",
            size=1024,
            content_md5=md5_a,
            pool_token="pool_room_1",
        ),
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="hatsune_assetmanifest",
            raw_path="a/hatsune_event_001.unity3d",
            size=512,
            content_md5=md5_a,
            pool_token="pool_hatsune_1",
        ),
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="comic_assetmanifest",
            raw_path="a/comic_loading_001.unity3d",
            size=768,
            content_md5=md5_b,
            pool_token="pool_comic_1",
        ),
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="masterdata_assetmanifest",
            raw_path="a/masterdata_master_0003.cdb",
            size=50000,
            content_md5=md5_cdb,
            pool_token="pool_cdb_0003",
        ),
        cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="masterdata_assetmanifest",
            raw_path="a/masterdata_master_0004.cdb.sig",
            size=256,
            content_md5=md5_cdb,
            pool_token="pool_cdb_sig",
        ),
        cet.ExplorerTarget.create(
            root_key="sound",
            manifest_name="soundmanifest",
            raw_path="v/vo_cmn_103601.acb",
            size=12345,
            content_md5="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            pool_token="pool_vo_kyouka",
        ),
        cet.ExplorerTarget.create(
            root_key="sound",
            manifest_name="soundmanifest",
            raw_path="b/bgm_M01.awb",
            size=23456,
            pool_token="pool_bgm_1",
        ),
        cet.ExplorerTarget.create(
            root_key="movie",
            manifest_name="movie2manifest",
            raw_path="m/movie_210800901.usm",
            size=99999,
            pool_token="pool_movie_1",
        ),
    ]


class CdnExplorerTreeTests(unittest.TestCase):
    def test_module_hygiene_zero_tkinter_unitypy_or_japanese_dialogue(self) -> None:
        japanese_re = re.compile(
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9d]"
        )
        forbidden_imports = {"tkinter", "ttk", "UnityPy", "gui"}
        for path in (Path(cet.__file__), Path(__file__)):
            raw = path.read_bytes()
            self.assertNotIn(b"\x00", raw)
            text = raw.decode("utf-8")
            self.assertIsNone(
                japanese_re.search(text),
                msg=f"Unexpected raw JP character in {path.name}",
            )
            if path == Path(cet.__file__):
                tree = ast.parse(text)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split(".", 1)[0]
                            self.assertNotIn(top, forbidden_imports)
                    elif isinstance(node, ast.ImportFrom):
                        mod = str(node.module or "").split(".", 1)[0]
                        self.assertNotIn(mod, forbidden_imports)

    def test_builds_deterministic_three_root_tree_with_prefix_grouping_and_separate_hashes(self) -> None:
        targets = _sample_targets()
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)

        self.assertEqual(tree.root_ids, ("root:asset_bundles", "root:sound", "root:movie"))
        self.assertEqual(tree.truth_version, 10071800)
        self.assertEqual(tree.total_file_count, len(targets))

        # storydata_movie_ must NOT fall into storydata.
        asset_groups = tree.get_children("root:asset_bundles")
        self.assertIn("grp:asset_bundles:masterdata_cdb", asset_groups)
        self.assertIn("grp:asset_bundles:storydata_movie_", asset_groups)
        self.assertIn("grp:asset_bundles:storydata", asset_groups)
        self.assertIn("grp:asset_bundles:other", asset_groups)

        sub_leaves = tree.get_children("grp:asset_bundles:storydata_movie_")
        self.assertEqual(len(sub_leaves), 1)
        self.assertEqual(
            tree.get_node(sub_leaves[0]).target.raw_path,
            "a/storydata_movie_210800901.unity3d",
        )

        # Catch-all subgrouping keeps comic cleanly grouped under other -> comic.
        other_subs = tree.get_children("grp:asset_bundles:other")
        self.assertIn("sub:asset_bundles:other:comic", other_subs)

        # Field-2 content_md5 and field-3 pool_token remain strictly separate,
        # and Sound/Movie never fabricate content_md5 while preserving local_rel_path.
        vo_leaf = tree.get_children("grp:sound:voice")[0]
        vo_target = tree.get_node(vo_leaf).target
        self.assertEqual(vo_target.raw_path, "v/vo_cmn_103601.acb")
        self.assertEqual(vo_target.local_rel_path, "v/awb/vo_cmn_103601.acb")
        self.assertEqual(vo_target.content_md5, "")
        self.assertEqual(vo_target.pool_token, "pool_vo_kyouka")

        movie_leaf = tree.get_children("grp:movie:other_movie")[0]
        movie_target = tree.get_node(movie_leaf).target
        self.assertEqual(movie_target.raw_path, "m/movie_210800901.usm")
        self.assertEqual(movie_target.local_rel_path, "m/usm/movie_210800901.usm")
        self.assertEqual(movie_target.content_md5, "")
        self.assertEqual(movie_target.pool_token, "pool_movie_1")

        # Verify from_manifest_item round-trip with real AssetBundle, CdbFile, SoundFile, MovieFile.
        base = Path("/tmp/kyouka_out")
        ab = AssetBundle(
            "a/unit_unit_103601.unity3d",
            "pool_ab",
            100,
            base_dir=base,
            manifest_name="unit_assetmanifest",
            content_md5="11111111111111111111111111111111",
        )
        cdb = CdbFile(
            "a/masterdata_master_0003.cdb",
            "pool_cdb",
            500,
            base_dir=base,
            content_md5="22222222222222222222222222222222",
            manifest_name="masterdata_assetmanifest",
            truth_version=10071800,
        )
        sf = SoundFile(
            Path("v") / "awb" / "vo_cmn_103601.acb",
            "pool_sf",
            200,
            base_dir=base,
            raw_path="v/vo_cmn_103601.acb",
        )
        mf = MovieFile(
            Path("m") / "usm" / "movie_210800901.usm",
            "pool_mf",
            300,
            base_dir=base,
            raw_path="m/movie_210800901.usm",
        )

        ab_t = cet.ExplorerTarget.from_manifest_item(
            ab, manifest_name="unit_assetmanifest", root_key="asset_bundles", base_dir=base
        )
        cdb_t = cet.ExplorerTarget.from_manifest_item(
            cdb, manifest_name="masterdata_assetmanifest", root_key="asset_bundles", base_dir=base
        )
        sf_t = cet.ExplorerTarget.from_manifest_item(
            sf, manifest_name="soundmanifest", root_key="sound", base_dir=base
        )
        mf_t = cet.ExplorerTarget.from_manifest_item(
            mf, manifest_name="movie2manifest", root_key="movie", base_dir=base
        )

        ab_match = cet.explorer_target_to_metadata_match(ab_t)
        self.assertEqual(ab_match.kind, "asset_bundle")
        self.assertEqual(ab_match.path, ab.path.relative_to(base).as_posix())
        self.assertEqual(ab_match.path, "a/unit/assetbundle/unit_unit_103601.unity3d")
        self.assertEqual(ab_match.raw_path, "a/unit_unit_103601.unity3d")
        self.assertEqual(ab_match.hash, "pool_ab")
        self.assertEqual(ab_match.content_md5, "11111111111111111111111111111111")

        sf_match = cet.explorer_target_to_metadata_match(sf_t)
        self.assertEqual(sf_match.kind, "sound")
        self.assertEqual(sf_match.path, "v/awb/vo_cmn_103601.acb")
        self.assertEqual(sf_match.raw_path, "v/vo_cmn_103601.acb")
        self.assertEqual(sf_match.hash, "pool_sf")
        self.assertEqual(sf_match.content_md5, "")

        mf_match = cet.explorer_target_to_metadata_match(mf_t)
        self.assertEqual(mf_match.kind, "movie")
        self.assertEqual(mf_match.path, "m/usm/movie_210800901.usm")
        self.assertEqual(mf_match.raw_path, "m/movie_210800901.usm")
        self.assertEqual(mf_match.hash, "pool_mf")
        self.assertEqual(mf_match.content_md5, "")

        self.assertTrue(cdb_t.is_cdb_or_sig)
        with self.assertRaises(ValueError):
            cet.explorer_target_to_metadata_match(cdb_t)

    def test_raw_cdn_path_toggle_preserves_underlying_target_identity(self) -> None:
        tree = cet.CdnExplorerTree.from_targets(_sample_targets())
        vo_leaf = tree.get_children("grp:sound:voice")[0]
        before_target = tree.get_node(vo_leaf).target

        friendly_grp = tree.format_node_label("grp:sound:voice", show_raw_path=False)
        raw_grp = tree.format_node_label("grp:sound:voice", show_raw_path=True)
        friendly_leaf = tree.format_node_label(vo_leaf, show_raw_path=False)
        raw_leaf = tree.format_node_label(vo_leaf, show_raw_path=True)

        self.assertEqual(friendly_grp, "[ ] Character Voices (v/)")
        self.assertEqual(raw_grp, "[ ] v/")
        self.assertEqual(friendly_leaf, "[ ] vo_cmn_103601.acb")
        self.assertEqual(raw_leaf, "[ ] v/vo_cmn_103601.acb")
        self.assertEqual(tree.get_node(vo_leaf).target, before_target)

    def test_tri_state_selection_propagates_downward_and_upward_deterministically(self) -> None:
        tree = cet.CdnExplorerTree.from_targets(_sample_targets())

        # Toggle entire sound root -> checked for root, voice, bgm, and leaves.
        tree.toggle_node("root:sound")
        self.assertEqual(tree.get_check_state("root:sound"), "checked")
        self.assertEqual(tree.get_check_state("grp:sound:voice"), "checked")
        self.assertEqual(tree.get_check_state("grp:sound:bgm"), "checked")

        # Uncheck one child -> parent root becomes partial.
        bgm_leaf = tree.get_children("grp:sound:bgm")[0]
        tree.toggle_node(bgm_leaf)
        self.assertEqual(tree.get_check_state(bgm_leaf), "unchecked")
        self.assertEqual(tree.get_check_state("grp:sound:bgm"), "unchecked")
        self.assertEqual(tree.get_check_state("root:sound"), "partial")

        summary = tree.get_selection_summary()
        self.assertEqual(summary.file_count, 1)
        self.assertEqual(summary.total_bytes, 12345)

        # Toggling a partial parent checks all descendants.
        tree.toggle_node("root:sound")
        self.assertEqual(tree.get_check_state("root:sound"), "checked")
        self.assertEqual(tree.get_selection_summary().file_count, 2)
        self.assertEqual(tree.get_selection_summary().total_bytes, 12345 + 23456)

        # Toggling a checked parent unchecks all descendants.
        tree.toggle_node("root:sound")
        self.assertEqual(tree.get_check_state("root:sound"), "unchecked")
        self.assertEqual(tree.get_selection_summary().file_count, 0)

    def test_tri_state_folder_toggle_under_active_filter_scopes_to_visible_leaves_only(self) -> None:
        tree = cet.CdnExplorerTree.from_targets(_sample_targets())
        # First check one file outside the upcoming filter (movie).
        movie_leaf = tree.get_children("grp:movie:other_movie")[0]
        tree.toggle_node(movie_leaf)

        # Now filter for "hatsune" (only matches a/hatsune_event_001.unity3d).
        flt = tree.filter_tree("hatsune")
        self.assertEqual(flt.matched_leaf_count, 1)

        # Toggling root:asset_bundles under the active filter MUST check ONLY the 1 visible leaf.
        tree.toggle_node("root:asset_bundles", visible_leaf_ids=flt.visible_leaf_ids)
        self.assertEqual(
            tree.get_check_state("root:asset_bundles", visible_leaf_ids=flt.visible_leaf_ids),
            "checked",
        )
        # Without filter, root:asset_bundles is partial (only 1 of 10 asset bundles checked).
        self.assertEqual(tree.get_check_state("root:asset_bundles"), "partial")

        summary = tree.get_selection_summary(visible_leaf_ids=flt.visible_leaf_ids)
        self.assertEqual(summary.file_count, 2)
        self.assertEqual(summary.visible_selected_count, 1)
        self.assertEqual(summary.hidden_selected_count, 1)

    def test_alias_and_glossary_filter_resolves_romaji_features_and_boundary_safe_unit_ids(self) -> None:
        # Synthetic UnitAliasRecords using ASCII escape sequences (zero raw JP literals in file).
        units = [
            UnitAliasRecord(
                unit_id=103601,
                unit_name="Kyouka",
                unit_name_jp="\u30ad\u30e7\u30a6\u30ab",
                kana="\u304d\u3087\u3046\u304b",
            ),
            UnitAliasRecord(
                unit_id=122701,
                unit_name="Kyouka (Summer)",
                unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30b5\u30de\u30fc\uff09",
                kana="\u304d\u3087\u3046\u304b",
            ),
        ]
        catalog = AliasCatalog(units=units)
        tree = cet.CdnExplorerTree.from_targets(_sample_targets())

        # "kyouka" resolves unit_ids (103601, 122701). Boundary-safe regex must match
        # a/unit_unit_103601, a/unit_unit_122701, v/vo_cmn_103601 and MUST NOT match
        # 7-digit story ID a/storydata_1036012.unity3d!
        flt_kyouka = tree.filter_tree("kyouka", alias_catalog=catalog)
        matched_paths = {
            tree.get_node(lid).target.raw_path for lid in flt_kyouka.visible_leaf_ids
        }
        self.assertIn("a/unit_unit_103601.unity3d", matched_paths)
        self.assertIn("a/unit_unit_122701.unity3d", matched_paths)
        self.assertIn("v/vo_cmn_103601.acb", matched_paths)
        self.assertNotIn("a/storydata_1036012.unity3d", matched_paths)
        self.assertIn("103601", flt_kyouka.alias_banner_text)

        # Variant alias "s.kyouka" resolves only 122701.
        flt_summer = tree.filter_tree("s.kyouka", alias_catalog=catalog)
        summer_paths = {
            tree.get_node(lid).target.raw_path for lid in flt_summer.visible_leaf_ids
        }
        self.assertEqual(summer_paths, {"a/unit_unit_122701.unity3d"})
        self.assertIn("122701", flt_summer.alias_banner_text)

        # Feature/glossary aliases: "guildhouse" -> room, "subtitle" -> storydata_movie_ & m/.
        flt_gh = tree.filter_tree("guildhouse", alias_catalog=catalog)
        gh_paths = {tree.get_node(lid).target.raw_path for lid in flt_gh.visible_leaf_ids}
        self.assertIn("a/room_furniture_001.unity3d", gh_paths)
        self.assertTrue(flt_gh.alias_banner_text)

        flt_sub = tree.filter_tree("subtitle", alias_catalog=catalog)
        sub_paths = {tree.get_node(lid).target.raw_path for lid in flt_sub.visible_leaf_ids}
        self.assertIn("a/storydata_movie_210800901.unity3d", sub_paths)
        self.assertIn("m/movie_210800901.usm", sub_paths)

        # Literal numeric ID search continues working directly.
        flt_num = tree.filter_tree("1001012", alias_catalog=catalog)
        num_paths = {tree.get_node(lid).target.raw_path for lid in flt_num.visible_leaf_ids}
        self.assertEqual(num_paths, {"a/storydata_storydata_1001012.unity3d"})

    def test_handoff_plan_strictly_isolates_cdb_and_sig_targets(self) -> None:
        targets = _sample_targets()
        cdb_only = [t for t in targets if t.is_cdb_or_sig]
        std_targets = [t for t in targets if not t.is_cdb_or_sig]

        self.assertEqual(cet.build_explorer_handoff_plan([]).action, "empty")

        plan_cdb = cet.build_explorer_handoff_plan(cdb_only)
        self.assertEqual(plan_cdb.action, "cdb_only")
        self.assertEqual(plan_cdb.standard_targets, ())
        self.assertEqual(len(plan_cdb.cdb_targets), 2)
        self.assertIn("isolated", plan_cdb.warning_message.casefold())

        plan_single = cet.build_explorer_handoff_plan([std_targets[0]])
        self.assertEqual(plan_single.action, "single_standard")
        self.assertEqual(plan_single.cdb_targets, ())
        self.assertEqual(plan_single.warning_message, "")

        plan_mixed = cet.build_explorer_handoff_plan([std_targets[0], std_targets[1], cdb_only[0]])
        self.assertEqual(plan_mixed.action, "multi_standard")
        self.assertEqual(len(plan_mixed.standard_targets), 2)
        self.assertEqual(len(plan_mixed.cdb_targets), 1)
        self.assertIn("Excluded 1", plan_mixed.warning_message)

        for cdb_t in cdb_only:
            with self.assertRaises(ValueError):
                cet.explorer_target_to_metadata_match(cdb_t)

    def test_50k_synthetic_entries_build_filter_and_toggle_within_budget(self) -> None:
        targets: list[cet.ExplorerTarget] = []
        for idx in range(40_000):
            prefix = ("storydata", "unit", "bg", "icon")[idx & 3]
            targets.append(
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name=f"{prefix}_assetmanifest",
                    raw_path=f"a/{prefix}_{idx:06d}.unity3d",
                    size=1024,
                    content_md5="a" * 32,
                    pool_token=f"p{idx}",
                )
            )
        for idx in range(8_000):
            targets.append(
                cet.ExplorerTarget.create(
                    root_key="sound",
                    manifest_name="soundmanifest",
                    raw_path=f"v/vo_cmn_{idx:06d}.acb",
                    size=512,
                    pool_token=f"sv{idx}",
                )
            )
        for idx in range(2_000):
            targets.append(
                cet.ExplorerTarget.create(
                    root_key="movie",
                    manifest_name="movie2manifest",
                    raw_path=f"m/movie_{idx:06d}.usm",
                    size=4096,
                    pool_token=f"mv{idx}",
                )
            )

        t0 = time.monotonic()
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        flt = tree.filter_tree("004200")
        tree.toggle_node("root:asset_bundles", visible_leaf_ids=flt.visible_leaf_ids)
        elapsed = time.monotonic() - t0

        self.assertEqual(tree.total_file_count, 50_000)
        self.assertGreaterEqual(flt.matched_leaf_count, 1)
        self.assertLess(elapsed, 10.0, msg=f"50k build+filter took too long: {elapsed:.2f}s")

        # Folder toggle and clear_selection return only container IDs (never 50k leaf IDs).
        affected_toggle = tree.toggle_node("root:asset_bundles")
        self.assertLess(len(affected_toggle), 100)
        affected_clear = tree.clear_selection()
        self.assertLess(len(affected_clear), 100)
        self.assertEqual(tree.get_selection_summary().file_count, 0)

    def test_from_manifests_honors_cancellation(self) -> None:
        cancel = threading.Event()
        cancel.set()
        fake_manifest = SimpleNamespace(name="unit_assetmanifest", get_files=lambda _m: [])
        with self.assertRaises(InterruptedError):
            cet.CdnExplorerTree.from_manifests([fake_manifest], cancel_event=cancel)

    def test_monotonic_g07_cdb_and_sig_isolation_cannot_be_bypassed(self) -> None:
        # Passing is_cdb_or_sig=False MUST NEVER override .cdb, .cdb.sig, or standalone .sig detection.
        for raw_path in (
            "a/masterdata_master_0003.cdb",
            "a/masterdata_master_0003.cdb.sig",
            "a/custom_payload.sig",
        ):
            target = cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="masterdata_assetmanifest",
                raw_path=raw_path,
                size=1024,
                content_md5="a" * 32,
                pool_token="tok_cdb",
                is_cdb_or_sig=False,
            )
            self.assertTrue(target.is_cdb_or_sig, msg=f"Expected monotonic CDB flag for {raw_path}")
            self.assertEqual(target.kind, "cdb")
            plan = cet.build_explorer_handoff_plan([target])
            self.assertEqual(plan.action, "cdb_only")
            self.assertEqual(plan.standard_targets, ())
            self.assertEqual(len(plan.cdb_targets), 1)
            with self.assertRaises(ValueError):
                cet.explorer_target_to_metadata_match(target)

        # Defense-in-depth: even a manually forged ExplorerTarget dataclass is blocked.
        for forged_path, forged_name in (
            ("a/masterdata_master_0003.cdb", "masterdata_master_0003.cdb"),
            ("a/detached.sig", "detached.sig"),
        ):
            forged = cet.ExplorerTarget(
                target_id=f"forged|{forged_path}",
                root_key="asset_bundles",
                kind="asset_bundle",
                manifest_name="masterdata_assetmanifest",
                asset_name=forged_name,
                raw_path=forged_path,
                local_rel_path=forged_path,
                size=512,
                content_md5="b" * 32,
                pool_token="tok_forged",
                is_cdb_or_sig=False,
            )
            plan = cet.build_explorer_handoff_plan([forged])
            self.assertEqual(plan.action, "cdb_only")
            self.assertEqual(plan.standard_targets, ())
            self.assertEqual(len(plan.cdb_targets), 1)
            with self.assertRaises(ValueError):
                cet.explorer_target_to_metadata_match(forged)

    def test_derive_local_rel_path_normalization_and_download_cdn_assets_round_trip(self) -> None:
        # ExplorerTarget.create fallback mirrors AssetBundle.path for non-CDB asset_bundles.
        ab_created = cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="unit_assetmanifest",
            raw_path="a/unit_unit_103601.unity3d",
            size=100,
            content_md5="1" * 32,
            pool_token="pool_ab",
        )
        self.assertEqual(ab_created.local_rel_path, "a/unit/assetbundle/unit_unit_103601.unity3d")

        ab_simple = cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="all_assetmanifest",
            raw_path="a/simple.unity3d",
            size=100,
            content_md5="1" * 32,
            pool_token="pool_simple",
        )
        self.assertEqual(ab_simple.local_rel_path, "a/simple.unity3d")

        cdb_created = cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="masterdata_assetmanifest",
            raw_path="a/masterdata_master_0003.cdb",
            size=500,
            content_md5="2" * 32,
            pool_token="pool_cdb",
        )
        self.assertEqual(cdb_created.local_rel_path, "a/masterdata_master_0003.cdb")

        # Relative base_dir=Path(".") vs resolved base_dir produces exact relative path.
        ab_dot = AssetBundle(
            "a/storydata_storydata_1001012.unity3d",
            "pool_dot",
            200,
            base_dir=Path("."),
            manifest_name="storydata_assetmanifest",
            content_md5="3" * 32,
        )
        dot_target = cet.ExplorerTarget.from_manifest_item(
            ab_dot,
            manifest_name="storydata_assetmanifest",
            root_key="asset_bundles",
            base_dir=Path(".").resolve(),
        )
        self.assertEqual(
            dot_target.local_rel_path,
            "a/storydata/assetbundle/storydata_storydata_1001012.unity3d",
        )

        # End-to-end round-trip into Dataminer.download_cdn_assets() manifest matching.
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            tv = 10071800
            m_dir = out_dir / "manifests" / str(tv)
            m_dir.mkdir(parents=True, exist_ok=True)
            (m_dir / "unit_assetmanifest").write_text(
                f"a/unit_unit_103601.unity3d,{'1' * 32},pool_ab,all,100\n",
                encoding="utf-8",
            )
            (m_dir / "soundmanifest").write_text(
                "v/vo_cmn_103601.acb,old,pool_sf,all,200\n",
                encoding="utf-8",
            )
            (m_dir / "movie2manifest").write_text(
                "m/movie_210800901.usm,old,pool_mf,all,300\n",
                encoding="utf-8",
            )

            asset_m = Manifest("unit_assetmanifest", "h1", tv, ManifestType.ASSET, 50, base_dir=out_dir)
            sound_m = SoundManifest(tv, base_dir=out_dir)
            movie_m = MovieManifest(tv, base_dir=out_dir)

            with patch("src.manifests.abstract_manifest.AbstractManifest.download", return_value="skipped"):
                tree = cet.CdnExplorerTree.from_manifests(
                    [asset_m, sound_m, movie_m],
                    truth_version=tv,
                    base_dir=out_dir,
                )
                matches = [
                    cet.explorer_target_to_metadata_match(tree.get_node(lid).target)
                    for rid in tree.root_ids
                    for lid in tree._leaf_ids_by_node[rid]
                ]
                self.assertEqual(len(matches), 3)

                settings = RuntimeSettings(output_dir=str(out_dir), version=tv, enable_convert=False)
                dm = object.__new__(Dataminer)
                dm._settings = settings
                dm._version = tv

                with (
                    patch.object(Dataminer, "get_manifests", return_value=[asset_m, sound_m, movie_m]),
                    patch.object(Dataminer, "_run_pipeline", return_value=SimpleNamespace(downloaded=0, skipped=3)) as exec_mock,
                ):
                    dm.download_cdn_assets(matches, settings=settings)
                exec_mock.assert_called_once()
                call_kwargs = exec_mock.call_args.kwargs
                self.assertEqual(len(call_kwargs["bundles"]), 1)
                self.assertEqual(len(call_kwargs["sounds"]), 1)
                self.assertEqual(len(call_kwargs["movies"]), 1)

    def test_filter_tree_anchors_slash_cdn_prefixes_and_avoids_glossary_prose_overmatch(self) -> None:
        targets = [
            *_sample_targets(),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="room_assetmanifest",
                raw_path="a/room/item_001.unity3d",
                size=128,
                content_md5="5" * 32,
                pool_token="p_room_slash",
            ),
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="v/bgm/track_001.awb",
                size=256,
                pool_token="p_bgm_slash",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="misc_assetmanifest",
                raw_path="a/cm/banner_001.unity3d",
                size=64,
                content_md5="6" * 32,
                pool_token="p_cm_slash",
            ),
        ]
        catalog = AliasCatalog(units=[])
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)

        # "subtitle" has cdn_prefixes=("storydata_movie_", "m/"); "m/" MUST NOT match internal "m/".
        flt_sub = tree.filter_tree("subtitle", alias_catalog=catalog)
        sub_paths = {tree.get_node(lid).target.raw_path for lid in flt_sub.visible_leaf_ids}
        self.assertIn("m/movie_210800901.usm", sub_paths)
        self.assertIn("a/storydata_movie_210800901.unity3d", sub_paths)
        self.assertNotIn("a/room/item_001.unity3d", sub_paths)
        self.assertNotIn("v/bgm/track_001.awb", sub_paths)
        self.assertNotIn("a/cm/banner_001.unity3d", sub_paths)

        # Common words/short tokens must not explode across unrelated roots via glossary prose.
        flt_unit = tree.filter_tree("unit")
        unit_paths = {tree.get_node(lid).target.raw_path for lid in flt_unit.visible_leaf_ids}
        self.assertIn("a/unit_unit_103601.unity3d", unit_paths)
        self.assertNotIn("a/masterdata_master_0003.cdb", unit_paths)
        self.assertNotIn("a/", flt_unit.matched_glossary_codes)

        flt_story = tree.filter_tree("story")
        story_paths = {tree.get_node(lid).target.raw_path for lid in flt_story.visible_leaf_ids}
        self.assertNotIn("a/masterdata_master_0003.cdb", story_paths)
        self.assertNotIn("v/vo_cmn_103601.acb", story_paths)
        self.assertNotIn("a/comic_loading_001.unity3d", story_paths)
        self.assertNotIn("a/", flt_story.matched_glossary_codes)
        self.assertNotIn("v/", flt_story.matched_glossary_codes)

        for short_or_prose in ("s", "in", "e", "text", "ui", "2018"):
            flt = tree.filter_tree(short_or_prose)
            self.assertEqual(
                flt.matched_glossary_codes,
                (),
                msg=f"Query {short_or_prose!r} should not trigger glossary explosion",
            )
        for non_universal in ("in", "text", "ui", "2018"):
            self.assertLess(tree.filter_tree(non_universal).matched_leaf_count, tree.total_file_count)

        # Blocked alias resolution suppresses glossary expansion cleanly.
        blocked_catalog = SimpleNamespace(
            resolve=lambda q: AliasResolution(
                original_query=q,
                normalized_query=q,
                blocked_reason="Short token requires a character name.",
            )
        )
        flt_blocked = tree.filter_tree("guildhouse", alias_catalog=blocked_catalog)
        self.assertEqual(flt_blocked.matched_glossary_codes, ())
        self.assertIn("Alias notice:", flt_blocked.alias_banner_text)

        # Regex metacharacters never raise re.error.
        for special in ("[unit(", ".*?", "a\\b", "(story+"):
            flt_special = tree.filter_tree(special, alias_catalog=catalog)
            self.assertEqual(flt_special.query, special)

    def test_restore_checked_leaf_ids_preserves_valid_file_leaves_only(self) -> None:
        tree = cet.CdnExplorerTree.from_targets(_sample_targets(), truth_version=10071800)
        vo_leaf = tree.get_children("grp:sound:voice")[0]
        restored = tree.restore_checked_leaf_ids(
            [vo_leaf, "root:sound", "leaf:nonexistent|id"]
        )
        self.assertEqual(restored, 1)
        self.assertEqual(tree.get_checked_leaf_ids(), frozenset({vo_leaf}))

    # ------------------------------------------------------------------
    # Wave 5C (1.0.112) Model Upgrades (T-1..T-11, T-24..T-28)
    # ------------------------------------------------------------------
    def test_virtual_root_all_projection_and_folder_children_only_folders(self) -> None:
        tree = cet.CdnExplorerTree.from_targets(_sample_targets(), truth_version=10071800)
        self.assertEqual(tree.root_ids, ("root:asset_bundles", "root:sound", "root:movie"))
        self.assertEqual(tree.top_folder_id, cet.ROOT_ALL_ID)
        self.assertEqual(tree.folder_children(cet.ROOT_ALL_ID), tree.root_ids)

        all_folders = tree.iter_folder_ids()
        self.assertEqual(all_folders[0], cet.ROOT_ALL_ID)
        self.assertEqual(tree.folder_count, len(all_folders))
        for fid in all_folders:
            self.assertTrue(tree.is_folder(fid))
            self.assertNotIn("__placeholder__", fid)
            self.assertNotIn("__more__", fid)
            for child in tree.folder_children(fid):
                self.assertTrue(tree.is_folder(child))
                self.assertNotEqual(tree.get_node(child).node_kind, "file")

        # Folder count stays invariant when file count scales 100x with identical prefixes.
        def _build_scaled(count: int) -> cet.CdnExplorerTree:
            items = [
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name="storydata_assetmanifest",
                    raw_path=f"a/{('storydata', 'bg', 'unit')[idx % 3]}_{idx:06d}.unity3d",
                    size=100,
                    content_md5="a" * 32,
                    pool_token=f"t{idx}",
                )
                for idx in range(count)
            ]
            return cet.CdnExplorerTree.from_targets(items, truth_version=10071800)

        t_small = _build_scaled(600)
        t_large = _build_scaled(60_000)
        self.assertEqual(t_small.folder_count, t_large.folder_count)

    def test_folder_parent_path_and_nearest_existing_ancestor(self) -> None:
        tree = cet.CdnExplorerTree.from_targets(_sample_targets(), truth_version=10071800)
        self.assertIsNone(tree.folder_parent(cet.ROOT_ALL_ID))
        for rid in tree.root_ids:
            self.assertEqual(tree.folder_parent(rid), cet.ROOT_ALL_ID)

        sub_id = "sub:asset_bundles:other:comic"
        self.assertEqual(
            tree.folder_path(sub_id),
            (cet.ROOT_ALL_ID, "root:asset_bundles", "grp:asset_bundles:other", sub_id),
        )
        self.assertEqual(
            tree.qualified_folder_label(sub_id, show_raw_path=False),
            "AssetBundles / Other / Four-Panel Comics (comic)",
        )
        self.assertEqual(tree.qualified_folder_label(sub_id, show_raw_path=True), "a/comic*")
        self.assertEqual(
            tree.qualified_folder_label("grp:sound:voice", show_raw_path=False),
            "Sound / Character Voices (v/)",
        )
        self.assertEqual(tree.qualified_folder_label("grp:sound:voice", show_raw_path=True), "v/")

        # nearest_existing_folder falls back sub -> grp -> root -> root:all cleanly.
        self.assertEqual(
            tree.nearest_existing_folder(
                (cet.ROOT_ALL_ID, "root:asset_bundles", "grp:asset_bundles:other", "sub:asset_bundles:other:gone")
            ),
            "grp:asset_bundles:other",
        )
        self.assertEqual(
            tree.nearest_existing_folder((cet.ROOT_ALL_ID, "root:missing", "grp:missing:x")),
            cet.ROOT_ALL_ID,
        )
        self.assertEqual(tree.nearest_existing_folder(()), cet.ROOT_ALL_ID)

    def test_get_item_page_bounds_offsets_clamp_and_determinism(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:05d}.unity3d",
                size=100 + idx,
                content_md5="a" * 32,
                pool_token=f"tok_{idx}",
            )
            for idx in range(620)
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        grp = "grp:asset_bundles:storydata"

        p0 = tree.get_item_page(grp, offset=0, limit=250)
        p1 = tree.get_item_page(grp, offset=250, limit=250)
        p2 = tree.get_item_page(grp, offset=500, limit=250)
        self.assertEqual((len(p0.rows), len(p1.rows), len(p2.rows)), (250, 250, 120))
        self.assertEqual((p0.page_count, p0.start_display, p0.end_display), (3, 1, 250))
        self.assertEqual((p2.page_index, p2.start_display, p2.end_display), (2, 501, 620))

        # Oversized offset clamps to last page; oversized limit clamps to 250.
        p_clamped = tree.get_item_page(grp, offset=9999, limit=10_000)
        self.assertEqual(p_clamped.limit, cet.MAX_ITEM_PAGE_SIZE)
        self.assertEqual(p_clamped.offset, 500)
        self.assertEqual(p_clamped.rows, p2.rows)

        # Empty folder returns total=0, page_count=1.
        empty_page = tree.get_item_page("root:movie", offset=0, limit=250)
        self.assertEqual(empty_page.total, 0)
        self.assertEqual(empty_page.page_count, 1)
        self.assertEqual(empty_page.start_display, 0)
        self.assertEqual(empty_page.end_display, 0)

        # Deterministic repeat call.
        self.assertEqual(tree.get_item_page(grp, offset=250, limit=250), p1)

    def test_get_item_page_sorting_cache_identity_and_invalidation(self) -> None:
        base_targets = list(_sample_targets()) + [
            # Duplicate raw_path / same-size / same-type across manifests & pool tokens
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="a_manifest",
                raw_path="a/unit_unit_103601.unity3d",
                size=100,
                content_md5="d" * 32,
                pool_token="tok_z",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="z_manifest",
                raw_path="a/unit_unit_103601.unity3d",
                size=100,
                content_md5="e" * 32,
                pool_token="tok_a",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="a_manifest",
                raw_path="a/unit_unit_103601.unity3d",
                size=100,
                content_md5="f" * 32,
                pool_token="tok_a",
            ),
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="b/bgm_M01.awb",
                size=256,
                pool_token="bgm_0",
            ),
            cet.ExplorerTarget.create(
                root_key="movie",
                manifest_name="movie2manifest",
                raw_path="m/mv_001.usm",
                size=512,
                pool_token="mv_0",
            ),
        ]
        rng = random.Random(0x5C5047)
        shuffled = list(base_targets)
        rng.shuffle(shuffled)

        tree = cet.CdnExplorerTree.from_targets(base_targets, truth_version=10071800)
        tree_rev = cet.CdnExplorerTree.from_targets(reversed(base_targets), truth_version=10071800)
        tree_shuf = cet.CdnExplorerTree.from_targets(shuffled, truth_version=10071800)

        def _expected_order(
            folder_id: str,
            *,
            key: cet.ItemSortKey,
            desc: bool,
            show_raw: bool = False,
        ) -> list[str]:
            nodes = tree._nodes
            leaves = list(tree._leaf_ids_by_node[folder_id])

            def _tie(lid: str) -> tuple[str, str, str]:
                t = nodes[lid].target
                assert t is not None
                return (t.raw_path.casefold(), t.manifest_name.casefold(), t.pool_token)

            def _primary(lid: str):
                t = nodes[lid].target
                assert t is not None
                if key == "path":
                    return t.raw_path.casefold()
                if key == "name":
                    return t.asset_name.casefold()
                if key == "size":
                    return t.size
                if key == "type":
                    return cet.icon_key_for_target(t)
                if key == "manifest":
                    return t.manifest_name.casefold()
                return tree.qualified_folder_label(
                    nodes[lid].parent_id or cet.ROOT_ALL_ID, show_raw_path=show_raw
                ).casefold()

            if not desc:
                return [
                    lid
                    for lid in sorted(leaves, key=lambda l: (_primary(l), *_tie(l)))
                ]
            tie_sorted = sorted(leaves, key=_tie)
            tie_sorted.sort(key=_primary, reverse=True)
            return tie_sorted

        for folder_id in (cet.ROOT_ALL_ID, "root:asset_bundles", "root:sound", "root:movie"):
            for key in ("path", "name", "size", "type", "manifest", "folder"):
                for desc in (False, True):
                    page = tree.get_item_page(folder_id, sort_key=key, sort_desc=desc)  # type: ignore[arg-type]
                    got = [r.leaf_id for r in page.rows]
                    self.assertEqual(
                        got,
                        _expected_order(folder_id, key=key, desc=desc),
                        msg=f"Mismatch for folder={folder_id}, key={key}, desc={desc}",
                    )
                    self.assertEqual(
                        [r.leaf_id for r in tree_rev.get_item_page(folder_id, sort_key=key, sort_desc=desc).rows],  # type: ignore[arg-type]
                        got,
                    )
                    self.assertEqual(
                        [r.leaf_id for r in tree_shuf.get_item_page(folder_id, sort_key=key, sort_desc=desc).rows],  # type: ignore[arg-type]
                        got,
                    )

        # Unscoped _ordered_folder_leaf_ids never calls _active_descendant_leaves.
        with patch.object(
            tree, "_active_descendant_leaves", side_effect=AssertionError("unscoped scan!")
        ):
            unscoped_asc = tree._ordered_folder_leaf_ids(cet.ROOT_ALL_ID, sort_key="path", sort_desc=False)
            unscoped_desc = tree._ordered_folder_leaf_ids(cet.ROOT_ALL_ID, sort_key="path", sort_desc=True)
        self.assertEqual(list(unscoped_asc), _expected_order(cet.ROOT_ALL_ID, key="path", desc=False))
        self.assertEqual(list(unscoped_desc), _expected_order(cet.ROOT_ALL_ID, key="path", desc=True))

        # Cache hit returns exact same tuple object; LRU size stays <= 4.
        ord1 = tree._ordered_folder_leaf_ids(cet.ROOT_ALL_ID, sort_key="size", sort_desc=False)
        ord2 = tree._ordered_folder_leaf_ids(cet.ROOT_ALL_ID, sort_key="size", sort_desc=False)
        self.assertIs(ord1, ord2)
        self.assertLessEqual(len(tree._page_order_cache), cet.ITEM_PAGE_CACHE_MAX_SIZE)

        # Distinct filter_tree results create distinct scoped entries.
        flt1 = tree.filter_tree("103601")
        sc1 = tree._ordered_folder_leaf_ids(
            cet.ROOT_ALL_ID, visible_leaf_ids=flt1.visible_leaf_ids, sort_key="path"
        )
        flt2 = tree.filter_tree("hatsune")
        sc2 = tree._ordered_folder_leaf_ids(
            cet.ROOT_ALL_ID, visible_leaf_ids=flt2.visible_leaf_ids, sort_key="path"
        )
        self.assertNotEqual(sc1, sc2)
        self.assertLessEqual(len(tree._page_order_cache), cet.ITEM_PAGE_CACHE_MAX_SIZE)

        # "folder" sort reflects show_raw_path cleanly for both asc and desc.
        for desc in (False, True):
            f_friendly = tree.get_item_page(cet.ROOT_ALL_ID, sort_key="folder", sort_desc=desc, show_raw_path=False)
            f_raw = tree.get_item_page(cet.ROOT_ALL_ID, sort_key="folder", sort_desc=desc, show_raw_path=True)
            self.assertEqual(
                [r.leaf_id for r in f_friendly.rows],
                _expected_order(cet.ROOT_ALL_ID, key="folder", desc=desc, show_raw=False),
            )
            self.assertEqual(
                [r.leaf_id for r in f_raw.rows],
                _expected_order(cet.ROOT_ALL_ID, key="folder", desc=desc, show_raw=True),
            )

    def test_get_item_page_global_vs_folder_narrowed_scope(self) -> None:
        units = [
            UnitAliasRecord(
                unit_id=103601,
                unit_name="Kyouka",
                unit_name_jp="\u30ad\u30e7\u30a6\u30ab",
                kana="\u304d\u3087\u3046\u304b",
            )
        ]
        catalog = AliasCatalog(units=units)
        tree = cet.CdnExplorerTree.from_targets(_sample_targets(), truth_version=10071800)

        flt = tree.filter_tree("kyouka", alias_catalog=catalog)
        self.assertIn(cet.ROOT_ALL_ID, flt.visible_node_ids)

        global_page = tree.get_item_page(cet.ROOT_ALL_ID, visible_leaf_ids=flt.visible_leaf_ids)
        global_paths = {r.target.raw_path for r in global_page.rows}
        self.assertIn("a/unit_unit_103601.unity3d", global_paths)
        self.assertIn("v/vo_cmn_103601.acb", global_paths)

        voice_page = tree.get_item_page("grp:sound:voice", visible_leaf_ids=flt.visible_leaf_ids)
        voice_paths = {r.target.raw_path for r in voice_page.rows}
        self.assertEqual(voice_paths, {"v/vo_cmn_103601.acb"})

    def test_incremental_counts_property_invariant_seeded(self) -> None:
        rng = random.Random(0x5C112)
        targets: list[cet.ExplorerTarget] = []
        prefixes = ("storydata", "storydata_movie_", "bg", "unit", "comic", "wac", "tower")
        for idx in range(600):
            pfx = prefixes[idx % len(prefixes)]
            targets.append(
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name=f"m{idx % 3}_assetmanifest",
                    raw_path=f"a/{pfx}_{idx:05d}.unity3d",
                    size=50 + (idx * 17) % 4096,
                    content_md5="a" * 32,
                    pool_token=f"ap{idx}",
                )
            )
        for idx in range(100):
            targets.append(
                cet.ExplorerTarget.create(
                    root_key="sound",
                    manifest_name="soundmanifest",
                    raw_path=f"{'v/vo_' if idx % 2 == 0 else 'b/bgm_'}{idx:04d}.acb",
                    size=100 + idx,
                    pool_token=f"sp{idx}",
                )
            )
        for idx in range(80):
            targets.append(
                cet.ExplorerTarget.create(
                    root_key="movie",
                    manifest_name="movie2manifest",
                    raw_path=f"m/movie_{idx:04d}.usm",
                    size=1000 + idx,
                    pool_token=f"mp{idx}",
                )
            )
        for idx in range(10):
            targets.append(
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name="masterdata_assetmanifest",
                    raw_path=f"a/masterdata_master_{idx:04d}.cdb{'.sig' if idx % 2 else ''}",
                    size=500 + idx,
                    content_md5="b" * 32,
                    pool_token=f"cp{idx}",
                )
            )
        # Duplicate basenames across manifests/pool tokens.
        for idx in range(6):
            targets.append(
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name=f"dup_{idx % 2}_assetmanifest",
                    raw_path="a/bg_shared.unity3d",
                    size=256 + idx,
                    content_md5="c" * 32,
                    pool_token=f"dup_tok_{idx}",
                )
            )

        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        all_leaves = list(tree._leaf_ids_by_node[cet.ROOT_ALL_ID])
        all_folders = list(tree.iter_folder_ids())
        queries = ["", "0001", "storydata", "vo_", "cdb", "no_match_zzz_999"]
        active_flt = tree.filter_tree("")
        ext_scratch_scope = frozenset(rng.sample(all_leaves, k=max(1, len(all_leaves) // 5)))

        def _brute_state(fid: str, scope: frozenset[str] | None) -> cet.CheckState:
            leaves = tree._leaf_ids_by_node.get(fid, ())
            if scope is not None:
                leaves = tuple(lid for lid in leaves if lid in scope)
            if not leaves:
                return "unchecked"
            cnt = sum(1 for lid in leaves if lid in tree._checked_leaf_ids)
            if cnt == 0:
                return "unchecked"
            if cnt == len(leaves):
                return "checked"
            return "partial"

        for step in range(1_200):
            op = rng.random()
            active_scope = active_flt.visible_leaf_ids if active_flt.is_filtered else None
            if op < 0.42:
                tree.toggle_node(rng.choice(all_leaves))
            elif op < 0.68:
                fid = rng.choice(all_folders)
                use_scope = active_scope if rng.random() < 0.5 else None
                tree.toggle_node(fid, visible_leaf_ids=use_scope)
            elif op < 0.80:
                active_flt = tree.filter_tree(rng.choice(queries))
            elif op < 0.87:
                # Interleave external scratch-scope toggle/query alongside active filter.
                if rng.random() < 0.5:
                    tree.toggle_node(rng.choice(all_folders), visible_leaf_ids=ext_scratch_scope)
                else:
                    _ = tree.get_selection_stats(visible_leaf_ids=ext_scratch_scope)
            elif op < 0.93:
                tree.clear_selection()
            else:
                sample = rng.sample(all_leaves, k=rng.randint(1, 12)) + [
                    "root:sound",
                    "leaf:nonexistent|bogus",
                ]
                tree.restore_checked_leaf_ids(sample)

            # Verify full brute-force O(N) invariants on 100% of steps.
            cur_scope = active_flt.visible_leaf_ids if active_flt.is_filtered else None
            stats = tree.get_selection_stats(visible_leaf_ids=cur_scope)
            checked_ids = tree._checked_leaf_ids
            expected_bytes = sum(tree._nodes[lid].total_bytes for lid in checked_ids)
            expected_cdb_count = sum(1 for lid in checked_ids if lid in tree._cdb_leaf_ids)
            expected_cdb_bytes = sum(
                tree._nodes[lid].total_bytes for lid in checked_ids if lid in tree._cdb_leaf_ids
            )
            self.assertEqual(stats.selected_count, len(checked_ids))
            self.assertEqual(stats.selected_bytes, expected_bytes)
            self.assertEqual(stats.cdb_selected_count, expected_cdb_count)
            self.assertEqual(stats.cdb_selected_bytes, expected_cdb_bytes)
            if cur_scope is not None:
                exp_vis = sum(1 for lid in checked_ids if lid in cur_scope)
                self.assertEqual(stats.visible_selected_count, exp_vis)
                self.assertEqual(stats.hidden_selected_count, len(checked_ids) - exp_vis)
            else:
                self.assertEqual(stats.visible_selected_count, len(checked_ids))
                self.assertEqual(stats.hidden_selected_count, 0)

            for fid in all_folders:
                self.assertEqual(tree.get_check_state(fid), _brute_state(fid, None))
                if cur_scope is not None:
                    self.assertEqual(
                        tree.get_check_state(fid, visible_leaf_ids=cur_scope),
                        _brute_state(fid, cur_scope),
                    )
                if step % 10 == 0:
                    self.assertEqual(
                        tree.get_check_state(fid, visible_leaf_ids=ext_scratch_scope),
                        _brute_state(fid, ext_scratch_scope),
                    )

            if step % 20 == 0 or step > 1_180:
                summary = tree.get_selection_summary(visible_leaf_ids=cur_scope)
                self.assertEqual(stats.selected_count, summary.file_count)
                self.assertEqual(stats.selected_bytes, summary.total_bytes)
                self.assertEqual(stats.visible_selected_count, summary.visible_selected_count)
                self.assertEqual(stats.hidden_selected_count, summary.hidden_selected_count)
                self.assertEqual(stats.cdb_selected_count, len(summary.cdb_targets))
                self.assertEqual(
                    stats.cdb_selected_bytes, sum(t.size for t in summary.cdb_targets)
                )

    def test_selection_stats_o1_never_builds_targets_at_50k(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:06d}.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token=f"p{idx}",
            )
            for idx in range(50_000)
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        tree.toggle_node(cet.ROOT_ALL_ID)
        with patch.object(
            tree, "get_selected_targets", side_effect=AssertionError("must not sort targets")
        ), patch.object(
            tree, "get_selection_summary", side_effect=AssertionError("must not build summary")
        ):
            stats = tree.get_selection_stats()
        self.assertEqual(stats.selected_count, 50_000)
        self.assertEqual(stats.selected_bytes, 5_000_000)
        self.assertEqual(stats.cdb_selected_count, 0)

    def test_50k_leaf_toggle_hot_path_does_not_scan_descendants(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:06d}.unity3d",
                size=128,
                content_md5="a" * 32,
                pool_token=f"p{idx}",
            )
            for idx in range(50_000)
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        flt = tree.filter_tree("00")
        leaves = list(tree._leaf_ids_by_node[cet.ROOT_ALL_ID][:5_000])

        t0 = time.monotonic()
        with patch.object(
            tree, "_active_descendant_leaves", side_effect=AssertionError("descendant scan!")
        ), patch.object(
            tree, "_build_scope_maps", side_effect=AssertionError("scope rebuild!")
        ):
            for lid in leaves:
                tree.toggle_node(lid)
                tree.get_check_state(cet.ROOT_ALL_ID)
                tree.get_check_state("root:asset_bundles", visible_leaf_ids=flt.visible_leaf_ids)
                tree.get_selection_stats(visible_leaf_ids=flt.visible_leaf_ids)
        elapsed = time.monotonic() - t0
        self.assertEqual(tree.get_selection_stats().selected_count, 5_000)
        self.assertLess(elapsed, 2.0, msg=f"5000 leaf toggles took {elapsed:.2f}s")

    def test_duplicate_basenames_distinct_ids_across_manifests_and_pool_tokens(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="m1_assetmanifest",
                raw_path="a/bg_common.unity3d",
                size=100,
                content_md5="1" * 32,
                pool_token="tok_a",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="m2_assetmanifest",
                raw_path="a/bg_common.unity3d",
                size=200,
                content_md5="2" * 32,
                pool_token="tok_a",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="m2_assetmanifest",
                raw_path="a/bg_common.unity3d",
                size=300,
                content_md5="3" * 32,
                pool_token="tok_b",
            ),
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        page = tree.get_item_page("grp:asset_bundles:bg")
        self.assertEqual(len(page.rows), 3)
        leaf_ids = [r.leaf_id for r in page.rows]
        self.assertEqual(len(set(leaf_ids)), 3)
        for lid in leaf_ids:
            tree.toggle_node(lid)
        plan = cet.build_explorer_handoff_plan(tree.get_selected_targets())
        self.assertEqual(len(plan.standard_targets), 3)
        for t in plan.standard_targets:
            self.assertNotEqual(t.raw_path, t.local_rel_path)
            self.assertNotEqual(t.content_md5, t.pool_token)

    def test_icon_key_for_target_is_g07_monotonic_and_generic_reachable(self) -> None:
        cdb_cases = (
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="masterdata_assetmanifest",
                raw_path="a/masterdata_master_0003.cdb",
                size=10,
                is_cdb_or_sig=False,
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="masterdata_assetmanifest",
                raw_path="a/masterdata_master_0003.cdb.sig",
                size=10,
                is_cdb_or_sig=False,
            ),
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="v/foo.sig",
                size=10,
                is_cdb_or_sig=False,
            ),
        )
        for t in cdb_cases:
            self.assertEqual(cet.icon_key_for_target(t), "cdb_raw")

        self.assertEqual(
            cet.icon_key_for_target(
                cet.ExplorerTarget.create(
                    root_key="sound", manifest_name="soundmanifest", raw_path="v/vo_1.acb", size=1
                )
            ),
            "audio",
        )
        self.assertEqual(
            cet.icon_key_for_target(
                cet.ExplorerTarget.create(
                    root_key="sound", manifest_name="soundmanifest", raw_path="b/bgm_1.awb", size=1
                )
            ),
            "audio",
        )
        self.assertEqual(
            cet.icon_key_for_target(
                cet.ExplorerTarget.create(
                    root_key="movie", manifest_name="movie2manifest", raw_path="m/mv_1.usm", size=1
                )
            ),
            "video",
        )
        self.assertEqual(
            cet.icon_key_for_target(
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name="unit_assetmanifest",
                    raw_path="a/unit_103601.unity3d",
                    size=1,
                )
            ),
            "unity_bundle",
        )
        # Non-.unity3d entry under asset_bundles cleanly reaches "generic".
        self.assertEqual(
            cet.icon_key_for_target(
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name="misc_assetmanifest",
                    raw_path="a/notes_readme.txt",
                    size=1,
                )
            ),
            "generic",
        )

    def test_root_all_does_not_pollute_search_or_ancestors(self) -> None:
        tree = cet.CdnExplorerTree.from_targets(_sample_targets(), truth_version=10071800)
        flt = tree.filter_tree("cdn")
        self.assertEqual(flt.matched_leaf_count, 0)
        for lid in tree._leaf_ids_by_node[cet.ROOT_ALL_ID]:
            self.assertNotIn(cet.ROOT_ALL_ID, tree.get_ancestors(lid))

    def test_root_all_50k_toggle_and_clear_selection_zeroes_all_counters_including_scope(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:06d}.unity3d",
                size=64,
                content_md5="a" * 32,
                pool_token=f"p{idx}",
            )
            for idx in range(50_000)
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        flt = tree.filter_tree("000")
        affected = tree.toggle_node(cet.ROOT_ALL_ID)
        self.assertLess(len(affected), 100)
        self.assertEqual(tree.get_check_state(cet.ROOT_ALL_ID), "checked")
        self.assertEqual(
            tree.get_check_state(cet.ROOT_ALL_ID, visible_leaf_ids=flt.visible_leaf_ids),
            "checked",
        )
        self.assertEqual(tree.get_selection_stats().selected_count, 50_000)

        tree.clear_selection()
        self.assertEqual(tree.get_selection_stats().selected_count, 0)
        self.assertEqual(tree.get_selection_stats().selected_bytes, 0)
        self.assertEqual(tree.get_check_state(cet.ROOT_ALL_ID), "unchecked")
        self.assertEqual(
            tree.get_check_state(cet.ROOT_ALL_ID, visible_leaf_ids=flt.visible_leaf_ids),
            "unchecked",
        )
        self.assertEqual(
            tree.get_selection_stats(visible_leaf_ids=flt.visible_leaf_ids).visible_selected_count,
            0,
        )
        self.assertTrue(all(v == 0 for v in tree._checked_count.values()))
        self.assertEqual(len(tree._active_scope_checked), 0)

    def test_zero_match_filter_frozenset_vs_none_and_noop_toggle(self) -> None:
        tree = cet.CdnExplorerTree.from_targets(_sample_targets(), truth_version=10071800)
        vo_leaf = tree.get_children("grp:sound:voice")[0]
        tree.toggle_node(vo_leaf)

        flt = tree.filter_tree("definitely_no_matches_xyz_999")
        self.assertEqual(flt.matched_leaf_count, 0)
        self.assertEqual(flt.visible_leaf_ids, frozenset())
        self.assertIn(cet.ROOT_ALL_ID, flt.visible_node_ids)
        self.assertEqual(flt.filtered_counts[cet.ROOT_ALL_ID], (0, 0))
        self.assertEqual(
            tree.get_check_state(cet.ROOT_ALL_ID, visible_leaf_ids=flt.visible_leaf_ids),
            "unchecked",
        )
        self.assertEqual(
            tree.toggle_node(cet.ROOT_ALL_ID, visible_leaf_ids=flt.visible_leaf_ids),
            (),
        )
        stats = tree.get_selection_stats(visible_leaf_ids=flt.visible_leaf_ids)
        self.assertEqual(stats.selected_count, 1)
        self.assertEqual(stats.visible_selected_count, 0)
        self.assertEqual(stats.hidden_selected_count, 1)
        self.assertEqual(
            tree.item_count(cet.ROOT_ALL_ID, visible_leaf_ids=flt.visible_leaf_ids), 0
        )
        page = tree.get_item_page(cet.ROOT_ALL_ID, visible_leaf_ids=flt.visible_leaf_ids)
        self.assertEqual(page.total, 0)
        self.assertEqual(page.rows, ())

    def test_active_ui_scope_survives_external_arbitrary_visible_leaf_ids_queries(self) -> None:
        tree = cet.CdnExplorerTree.from_targets(_sample_targets(), truth_version=10071800)
        flt = tree.filter_tree("103601")
        rebuilds_before = tree._scope_rebuild_count

        # External query with an arbitrary frozenset uses the scratch slot.
        arbitrary = frozenset(tree._leaf_ids_by_node[cet.ROOT_ALL_ID][:2])
        _ = tree.get_selection_stats(visible_leaf_ids=arbitrary)
        self.assertEqual(tree._scope_rebuild_count, rebuilds_before + 1)

        # Subsequent UI calls using the active filter scope incur ZERO rebuilds.
        rebuilds_after_ext = tree._scope_rebuild_count
        for _ in range(50):
            tree.get_check_state(cet.ROOT_ALL_ID, visible_leaf_ids=flt.visible_leaf_ids)
            tree.get_selection_stats(visible_leaf_ids=flt.visible_leaf_ids)
            tree.item_count("root:asset_bundles", visible_leaf_ids=flt.visible_leaf_ids)
        self.assertEqual(tree._scope_rebuild_count, rebuilds_after_ext)

    def test_catchall_subgroup_prefix_diversity_150_and_500_determinism(self) -> None:
        for diversity in (150, 500):
            targets = [
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name="misc_assetmanifest",
                    raw_path=f"a/zgrp{idx:04d}_item.unity3d",
                    size=100,
                    content_md5="a" * 32,
                    pool_token=f"t{idx}",
                )
                for idx in range(diversity)
            ]
            t1 = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
            t2 = cet.CdnExplorerTree.from_targets(reversed(targets), truth_version=10071800)
            self.assertEqual(t1.iter_folder_ids(), t2.iter_folder_ids())
            self.assertEqual(len(t1.folder_children("grp:asset_bundles:other")), diversity)

    def test_page_size_bounds_zero_negative_one_250_and_10000(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:04d}.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token=f"t{idx}",
            )
            for idx in range(300)
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        self.assertEqual(tree.get_item_page(cet.ROOT_ALL_ID, limit=0).limit, 1)
        self.assertEqual(tree.get_item_page(cet.ROOT_ALL_ID, limit=-1).limit, 1)
        self.assertEqual(tree.get_item_page(cet.ROOT_ALL_ID, limit=1).limit, 1)
        self.assertEqual(tree.get_item_page(cet.ROOT_ALL_ID, limit=250).limit, 250)
        self.assertEqual(tree.get_item_page(cet.ROOT_ALL_ID, limit=10_000).limit, 250)

    def test_filter_tree_evicts_scoped_lru_clears_scratch_and_compacts_large_counts(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:05d}.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token=f"t{idx}",
            )
            for idx in range(15_000)
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)

        # Seed unscoped cache entry, scoped cache entry, and scratch scope.
        _ = tree.get_item_page(cet.ROOT_ALL_ID, sort_key="size")
        flt = tree.filter_tree("storydata_1")
        _ = tree.get_item_page(cet.ROOT_ALL_ID, visible_leaf_ids=flt.visible_leaf_ids, sort_key="path")
        arbitrary = frozenset(tree._leaf_ids_by_node[cet.ROOT_ALL_ID][:5])
        _ = tree.get_selection_stats(visible_leaf_ids=arbitrary)
        self.assertIs(tree._scratch_scope_key, arbitrary)
        self.assertTrue(any(v[0] is not None for v in tree._page_order_cache.values()))
        self.assertTrue(any(v[0] is None for v in tree._page_order_cache.values()))

        # Compact matched count uses k-suffix at >= 10,000.
        flt_large = tree.filter_tree("storydata_")
        self.assertEqual(
            tree.format_folder_compact_count(cet.ROOT_ALL_ID, filter_result=flt_large),
            "15k/15k",
        )
        # Non-empty filter_tree already evicted prior scoped LRU entries while keeping unscoped.
        self.assertFalse(any(v[0] is not None for v in tree._page_order_cache.values()))
        self.assertTrue(any(v[0] is None for v in tree._page_order_cache.values()))

    def test_stage1_census_classification_still_event_and_eight_movie_groups(self) -> None:
        targets = [
            # CGs must land in still BEFORE storydata; subtitles stay in storydata_movie_
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_still_103600701.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token="st1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_spine_still_103600701.unity3d",
                size=110,
                content_md5="b" * 32,
                pool_token="st2",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_1036001.unity3d",
                size=120,
                content_md5="c" * 32,
                pool_token="sd1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_movie_210800901.unity3d",
                size=130,
                content_md5="d" * 32,
                pool_token="sm1",
            ),
            # Event Assets (event_) auto-subgroups + numeric misc + hatsune/shiori fallback
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_shiori_teaser_20001.unity3d",
                size=200,
                content_md5="e" * 32,
                pool_token="ev1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_hatsuneeffect.unity3d",
                size=210,
                content_md5="f" * 32,
                pool_token="ev2",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_abd.unity3d",
                size=220,
                content_md5="1" * 32,
                pool_token="ev3",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_acn_banner_logo.unity3d",
                size=230,
                content_md5="2" * 32,
                pool_token="ev4",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_12345.unity3d",
                size=240,
                content_md5="3" * 32,
                pool_token="ev5",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="hatsune_assetmanifest",
                raw_path="a/hatsune_legacy_001.unity3d",
                size=250,
                content_md5="4" * 32,
                pool_token="ev6",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="shiori_assetmanifest",
                raw_path="a/shiori_legacy_001.unity3d",
                size=260,
                content_md5="5" * 32,
                pool_token="ev7",
            ),
            # 8 census-verified Movie (m/) groups + non-m/ fallback -> other_movie
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_103601.usm", size=10, pool_token="m1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/character_103631_000001.usm", size=11, pool_token="m2"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/new_character_3007101.usm", size=12, pool_token="m3"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/story_000044201.usm", size=13, pool_token="m4"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/story_extra_00001.usm", size=14, pool_token="m5"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/event_1000101.usm", size=15, pool_token="m6"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/p_skill_normal_1801001_1.usm", size=16, pool_token="m7"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/p_skill_shadow_1801001_1.usm", size=17, pool_token="m8"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/view_gacha_pickup_300072.usm", size=18, pool_token="m9"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/view_quest.usm", size=19, pool_token="m10"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/arcade_1001.usm", size=20, pool_token="m11"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="other/cutin_999901.usm", size=21, pool_token="m12"),
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)

        still_paths = {tree.get_node(l).target.raw_path for l in tree.get_children("grp:asset_bundles:still")}
        self.assertEqual(
            still_paths,
            {"a/storydata_still_103600701.unity3d", "a/storydata_spine_still_103600701.unity3d"},
        )
        story_paths = {tree.get_node(l).target.raw_path for l in tree.get_children("grp:asset_bundles:storydata")}
        self.assertEqual(story_paths, {"a/storydata_1036001.unity3d"})
        sub_paths = {tree.get_node(l).target.raw_path for l in tree.get_children("grp:asset_bundles:storydata_movie_")}
        self.assertEqual(sub_paths, {"a/storydata_movie_210800901.unity3d"})

        event_subs = tree.get_children("grp:asset_bundles:event")
        self.assertEqual(
            set(event_subs),
            {
                "sub:asset_bundles:event:shiori_teaser",
                "sub:asset_bundles:event:hatsune",
                "sub:asset_bundles:event:abd",
                "sub:asset_bundles:event:acn",
                "sub:asset_bundles:event:misc",
            },
        )
        # Honest raw_label for numeric/misc fallback (Tempering Lock 2)
        self.assertEqual(tree.get_node("sub:asset_bundles:event:misc").raw_label, "a/event_* (misc)")
        self.assertIn("grp:asset_bundles:hatsune", tree.get_children("root:asset_bundles"))
        self.assertIn("grp:asset_bundles:shiori", tree.get_children("root:asset_bundles"))

        movie_groups = tree.get_children("root:movie")
        self.assertEqual(
            movie_groups,
            (
                "grp:movie:cutin",
                "grp:movie:character",
                "grp:movie:new_character",
                "grp:movie:story",
                "grp:movie:event",
                "grp:movie:p_skill",
                "grp:movie:view",
                "grp:movie:other_movie",
            ),
        )
        # Non-m/ movie target must land in other_movie even if basename starts with cutin_
        other_m_paths = {tree.get_node(l).target.raw_path for l in tree.get_children("grp:movie:other_movie")}
        self.assertEqual(other_m_paths, {"m/arcade_1001.usm", "other/cutin_999901.usm"})

    def test_stage1_g07_cdb_exclusion_on_facets_variants_and_50k_composite_budget(self) -> None:
        from src.intent_resolver import IntentResolver

        units = [
            UnitAliasRecord(unit_id=103601, unit_name="Kyouka", unit_name_jp="\u30ad\u30e7\u30a6\u30ab", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=122701, unit_name="Kyouka (Summer)", unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30b5\u30de\u30fc\uff09", kana="\u304d\u3087\u3046\u304b"),
        ]
        resolver = IntentResolver(alias_catalog=AliasCatalog(units=units), event_aliases_path=None)

        targets = [
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="masterdata_assetmanifest", raw_path="a/masterdata_master_0003.cdb", size=500, content_md5="a" * 32, pool_token="cdb1"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="masterdata_assetmanifest", raw_path="a/masterdata_master_0004.cdb.sig", size=64, content_md5="b" * 32, pool_token="cdb2"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_103661.unity3d", size=100, content_md5="c" * 32, pool_token="u1"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="spine2_assetmanifest", raw_path="a/spine_sdnormal_103661.unity3d", size=100, content_md5="d" * 32, pool_token="s1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_103601.usm", size=100, pool_token="mv1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/character_103661_000002.usm", size=100, pool_token="mv2"),
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)

        # G-07: CDB/sig NEVER matched under any facet chip or variant selection, even on literal "0003"/"masterdata"!
        for fkey in ("ub_video", "bond_story", "cg_still", "unit_icon", "spine", "voice", "event"):
            for q in ("", "0003", "masterdata", "kyouka"):
                res = tree.filter_tree(q, intent_resolver=resolver, facet_filter=fkey)
                for lid in res.visible_leaf_ids:
                    self.assertFalse(tree.get_node(lid).target.is_cdb_or_sig, msg=f"CDB leaked for {fkey}/{q}")

        res_var = tree.filter_tree("0003", intent_resolver=resolver, selected_variant_ids=frozenset({103601}))
        self.assertEqual(res_var.matched_leaf_count, 0)

        # Unfiltered literal "0003" with All chip still locates CDB for inspection/handoff isolation
        res_lit = tree.filter_tree("0003", intent_resolver=resolver)
        self.assertEqual(res_lit.matched_leaf_count, 1)

        # 50,000-entry composite AND filter performance check
        big_targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="spine2_assetmanifest",
                raw_path=f"a/spine_sdnormal_{200000 + idx:06d}.unity3d",
                size=100,
                content_md5="e" * 32,
                pool_token=f"p{idx}",
            )
            for idx in range(49_998)
        ]
        big_targets.extend(targets[3:5])
        big_tree = cet.CdnExplorerTree.from_targets(big_targets, truth_version=10071800)
        t0 = time.perf_counter()
        flt = big_tree.filter_tree("6* kyouka spine", intent_resolver=resolver)
        elapsed = time.perf_counter() - t0
        self.assertEqual(flt.matched_leaf_count, 1)
        self.assertLess(elapsed, 1.5, f"50k composite filter exceeded budget: {elapsed:.3f}s")

        # Re-populate scoped entry and scratch, then clear with filter_tree("").
        _ = tree.get_item_page(
            cet.ROOT_ALL_ID, visible_leaf_ids=flt_large.visible_leaf_ids, sort_key="name"
        )
        _ = tree.get_selection_stats(visible_leaf_ids=arbitrary)
        tree.filter_tree("")
        self.assertIsNone(tree._active_scope_key)
        self.assertEqual(tree._active_scope_total, {})
        self.assertEqual(tree._active_scope_checked, {})
        self.assertIsNone(tree._scratch_scope_key)
        self.assertEqual(tree._scratch_scope_total, {})
        self.assertEqual(tree._scratch_scope_checked, {})
        self.assertFalse(any(v[0] is not None for v in tree._page_order_cache.values()))
        self.assertTrue(any(v[0] is None for v in tree._page_order_cache.values()))

    def test_stage1_census_classification_still_event_and_eight_movie_groups(self) -> None:
        targets = [
            # CGs must land in still BEFORE storydata; subtitles stay in storydata_movie_
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_still_103600701.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token="st1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_spine_still_103600701.unity3d",
                size=110,
                content_md5="b" * 32,
                pool_token="st2",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_1036001.unity3d",
                size=120,
                content_md5="c" * 32,
                pool_token="sd1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_movie_210800901.unity3d",
                size=130,
                content_md5="d" * 32,
                pool_token="sm1",
            ),
            # Event Assets (event_) auto-subgroups + numeric misc + hatsune/shiori fallback
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_shiori_teaser_20001.unity3d",
                size=200,
                content_md5="e" * 32,
                pool_token="ev1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_hatsuneeffect.unity3d",
                size=210,
                content_md5="f" * 32,
                pool_token="ev2",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_abd.unity3d",
                size=220,
                content_md5="1" * 32,
                pool_token="ev3",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_acn_banner_logo.unity3d",
                size=230,
                content_md5="2" * 32,
                pool_token="ev4",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="event2_assetmanifest",
                raw_path="a/event_12345.unity3d",
                size=240,
                content_md5="3" * 32,
                pool_token="ev5",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="hatsune_assetmanifest",
                raw_path="a/hatsune_legacy_001.unity3d",
                size=250,
                content_md5="4" * 32,
                pool_token="ev6",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="shiori_assetmanifest",
                raw_path="a/shiori_legacy_001.unity3d",
                size=260,
                content_md5="5" * 32,
                pool_token="ev7",
            ),
            # 8 census-verified Movie (m/) groups + non-m/ fallback -> other_movie
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_103601.usm", size=10, pool_token="m1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/character_103631_000001.usm", size=11, pool_token="m2"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/new_character_3007101.usm", size=12, pool_token="m3"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/story_000044201.usm", size=13, pool_token="m4"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/story_extra_00001.usm", size=14, pool_token="m5"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/event_1000101.usm", size=15, pool_token="m6"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/p_skill_normal_1801001_1.usm", size=16, pool_token="m7"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/p_skill_shadow_1801001_1.usm", size=17, pool_token="m8"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/view_gacha_pickup_300072.usm", size=18, pool_token="m9"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/view_quest.usm", size=19, pool_token="m10"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/arcade_1001.usm", size=20, pool_token="m11"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="other/cutin_999901.usm", size=21, pool_token="m12"),
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)

        still_paths = {tree.get_node(l).target.raw_path for l in tree.get_children("grp:asset_bundles:still")}
        self.assertEqual(
            still_paths,
            {"a/storydata_still_103600701.unity3d", "a/storydata_spine_still_103600701.unity3d"},
        )
        story_paths = {tree.get_node(l).target.raw_path for l in tree.get_children("grp:asset_bundles:storydata")}
        self.assertEqual(story_paths, {"a/storydata_1036001.unity3d"})
        sub_paths = {tree.get_node(l).target.raw_path for l in tree.get_children("grp:asset_bundles:storydata_movie_")}
        self.assertEqual(sub_paths, {"a/storydata_movie_210800901.unity3d"})

        event_subs = tree.get_children("grp:asset_bundles:event")
        self.assertEqual(
            set(event_subs),
            {
                "sub:asset_bundles:event:shiori_teaser",
                "sub:asset_bundles:event:hatsune",
                "sub:asset_bundles:event:abd",
                "sub:asset_bundles:event:acn",
                "sub:asset_bundles:event:misc",
            },
        )
        # Honest raw_label for numeric/misc fallback (Tempering Lock 2)
        self.assertEqual(tree.get_node("sub:asset_bundles:event:misc").raw_label, "a/event_* (misc)")
        self.assertIn("grp:asset_bundles:hatsune", tree.get_children("root:asset_bundles"))
        self.assertIn("grp:asset_bundles:shiori", tree.get_children("root:asset_bundles"))

        movie_groups = tree.get_children("root:movie")
        self.assertEqual(
            movie_groups,
            (
                "grp:movie:cutin",
                "grp:movie:character",
                "grp:movie:new_character",
                "grp:movie:story",
                "grp:movie:event",
                "grp:movie:p_skill",
                "grp:movie:view",
                "grp:movie:other_movie",
            ),
        )
        # Non-m/ movie target must land in other_movie even if basename starts with cutin_
        other_m_paths = {tree.get_node(l).target.raw_path for l in tree.get_children("grp:movie:other_movie")}
        self.assertEqual(other_m_paths, {"m/arcade_1001.usm", "other/cutin_999901.usm"})

    def test_stage1_g07_cdb_exclusion_on_facets_variants_and_50k_composite_budget(self) -> None:
        from src.intent_resolver import IntentResolver

        units = [
            UnitAliasRecord(unit_id=103601, unit_name="Kyouka", unit_name_jp="\u30ad\u30e7\u30a6\u30ab", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=122701, unit_name="Kyouka (Summer)", unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30b5\u30de\u30fc\uff09", kana="\u304d\u3087\u3046\u304b"),
        ]
        resolver = IntentResolver(alias_catalog=AliasCatalog(units=units), event_aliases_path=None)

        targets = [
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="masterdata_assetmanifest", raw_path="a/masterdata_master_0003.cdb", size=500, content_md5="a" * 32, pool_token="cdb1"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="masterdata_assetmanifest", raw_path="a/masterdata_master_0004.cdb.sig", size=64, content_md5="b" * 32, pool_token="cdb2"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_103661.unity3d", size=100, content_md5="c" * 32, pool_token="u1"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="spine2_assetmanifest", raw_path="a/spine_sdnormal_103661.unity3d", size=100, content_md5="d" * 32, pool_token="s1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_103601.usm", size=100, pool_token="mv1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/character_103661_000002.usm", size=100, pool_token="mv2"),
        ]
        tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)

        # G-07: CDB/sig NEVER matched under any facet chip or variant selection, even on literal "0003"/"masterdata"!
        for fkey in ("ub_video", "bond_story", "cg_still", "unit_icon", "spine", "voice", "event"):
            for q in ("", "0003", "masterdata", "kyouka"):
                res = tree.filter_tree(q, intent_resolver=resolver, facet_filter=fkey)
                for lid in res.visible_leaf_ids:
                    self.assertFalse(tree.get_node(lid).target.is_cdb_or_sig, msg=f"CDB leaked for {fkey}/{q}")

        res_var = tree.filter_tree("0003", intent_resolver=resolver, selected_variant_ids=frozenset({103601}))
        self.assertEqual(res_var.matched_leaf_count, 0)

        # Unfiltered literal "0003" with All chip still locates CDB for inspection/handoff isolation
        res_lit = tree.filter_tree("0003", intent_resolver=resolver)
        self.assertEqual(res_lit.matched_leaf_count, 1)

        # 50,000-entry composite AND filter performance check
        big_targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="spine2_assetmanifest",
                raw_path=f"a/spine_sdnormal_{200000 + idx:06d}.unity3d",
                size=100,
                content_md5="e" * 32,
                pool_token=f"p{idx}",
            )
            for idx in range(49_998)
        ]
        big_targets.extend(targets[3:5])
        big_tree = cet.CdnExplorerTree.from_targets(big_targets, truth_version=10071800)
        t0 = time.perf_counter()
        flt = big_tree.filter_tree("6* kyouka spine", intent_resolver=resolver)
        elapsed = time.perf_counter() - t0
        self.assertEqual(flt.matched_leaf_count, 1)
        self.assertLess(elapsed, 1.5, f"50k composite filter exceeded budget: {elapsed:.3f}s")


if __name__ == "__main__":
    unittest.main()
