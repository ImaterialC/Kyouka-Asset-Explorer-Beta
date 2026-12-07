"""Headless unit tests for src/cdn_explorer_tree.py (Wave 4C, Issue #146 Stage 3)."""
from __future__ import annotations

import ast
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

        movie_leaf = tree.get_children("grp:movie:movie")[0]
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
        movie_leaf = tree.get_children("grp:movie:movie")[0]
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


if __name__ == "__main__":
    unittest.main()
