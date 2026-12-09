"""Headless regression tests for src/intent_resolver.py & AND-intersected search."""
from __future__ import annotations

import ast
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from src import cdn_explorer_tree as cet
from src.alias_catalog import AliasCatalog, MAX_RESOLVED_UNIT_IDS, UnitAliasRecord
from src.intent_resolver import IntentResolver
from src.mdb import MDB
from src.metadata_catalog import MetadataCatalog


def _create_synthetic_master_db(
    db_path: Path,
    *,
    derived_mode: bool = False,
) -> None:
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, unit_name TEXT, kana TEXT)"
        )
        cur.executemany(
            "INSERT INTO unit_data VALUES (?, ?, ?)",
            [
                (103601, "\u30ad\u30e7\u30a6\u30ab", "\u304d\u3087\u3046\u304b"),
                (109701, "\u30ad\u30e7\u30a6\u30ab\uff08\u30cf\u30ed\u30a6\u30a3\u30f3\uff09", "\u304d\u3087\u3046\u304b"),
                (120601, "\u30ad\u30e7\u30a6\u30ab\uff08\u30b9\u30d7\u30ea\u30f3\u30b0\uff09", "\u304d\u3087\u3046\u304b"),
                (122701, "\u30ad\u30e7\u30a6\u30ab\uff08\u30b5\u30de\u30fc\uff09", "\u304d\u3087\u3046\u304b"),
                (101001, "\u30cf\u30c4\u30cd", "\u306f\u3064\u306d"),
                (113001, "\u30cf\u30c4\u30cd\uff08\u30b5\u30de\u30fc\uff09", "\u306f\u3064\u306d"),
                (103801, "\u30b7\u30aa\u30ea", "\u3057\u304a\u308a"),
                (112601, "\u30b7\u30aa\u30ea\uff08\u30de\u30b8\u30ab\u30eb\uff09", "\u3057\u304a\u308a"),
                # Non-playable enemy & special IDs must be excluded from playable variants
                (100000, "\u30e6\u30a6\u30ad", "\u3086\u3046\u304d"),
                (300101, "Goblin", ""),
            ],
        )

        # Skill tables for Metadata "ub" non-regression check
        cur.execute("CREATE TABLE unit_skill_data (unit_id INTEGER PRIMARY KEY, union_burst INTEGER)")
        cur.execute("CREATE TABLE skill_data (skill_id INTEGER PRIMARY KEY, name TEXT, description TEXT)")
        cur.execute("INSERT INTO unit_skill_data VALUES (103601, 1036001)")
        cur.execute("INSERT INTO skill_data VALUES (1036001, 'Cosmo Blue Flash', 'Magic damage')")

        # story_detail: includes 1xxxxxx Bond Stories (with req_id and req_id==0 group fallback) + non-1xxxxxx
        cur.execute(
            "CREATE TABLE story_detail (story_id INTEGER PRIMARY KEY, story_group_id INTEGER, requirement_id INTEGER, title TEXT)"
        )
        cur.executemany(
            "INSERT INTO story_detail VALUES (?, ?, ?, ?)",
            [
                (1036001, 1036, 103601, "Bond 1"),
                (1036007, 1036, 103601, "Bond 7"),
                (1036012, 1036, 0, "Bond 12 via group fallback"),
                (1227001, 1227, 122701, "Summer Bond 1"),
                (1038001, 1038, 103801, "Shiori Bond 1"),
                # Main story 2xxxxxx must NEVER leak into Bond Stories
                (2001001, 2001, 103601, "Main Story"),
            ],
        )

        # still table: derived mode has only unit_id_1; full mode has unit_id_1..10
        if derived_mode:
            cur.execute(
                "CREATE TABLE still (still_id INTEGER PRIMARY KEY, story_id INTEGER, my_page_flag INTEGER, unit_id_1 INTEGER)"
            )
            cur.executemany(
                "INSERT INTO still VALUES (?, ?, ?, ?)",
                [
                    (103600701, 1036007, 1, 103601),
                    (122700101, 1227001, 1, 122701),
                    (103800101, 1038001, 1, 103801),
                    # 5xxxxxxxx event guest CG featuring Kyouka must NOT leak into Bond CG
                    (500100401, 5001004, 0, 103601),
                ],
            )
        else:
            cur.execute(
                "CREATE TABLE still (still_id INTEGER PRIMARY KEY, story_id INTEGER, my_page_flag INTEGER, unit_id_1 INTEGER, unit_id_2 INTEGER)"
            )
            cur.executemany(
                "INSERT INTO still VALUES (?, ?, ?, ?, ?)",
                [
                    (103600701, 1036007, 1, 103601, 0),
                    (122700101, 1227001, 1, 0, 122701),
                    (103800101, 1038001, 1, 103801, 0),
                    (500100401, 5001004, 0, 103601, 0),
                ],
            )

        # Event tables
        cur.execute(
            "CREATE TABLE event_story_detail (story_id INTEGER PRIMARY KEY, story_group_id INTEGER, title TEXT, sub_title TEXT)"
        )
        cur.executemany(
            "INSERT INTO event_story_detail VALUES (?, ?, ?, ?)",
            [
                (5001001, 5001, "Hatsune Present", "Ep 1"),
                (5001004, 5001, "Hatsune Present", "Ep 4"),
            ],
        )
        cur.execute(
            "CREATE TABLE seven_story_data (story_id INTEGER PRIMARY KEY, event_id INTEGER, title TEXT, sub_title TEXT)"
        )
        cur.execute(
            "INSERT INTO seven_story_data VALUES (5055001, 10055, 'Little Adventure', 'Prologue')"
        )
        if not derived_mode:
            cur.execute(
                "CREATE TABLE hatsune_schedule (event_id INTEGER PRIMARY KEY, original_event_id INTEGER, series_event_id INTEGER)"
            )
            cur.execute("INSERT INTO hatsune_schedule VALUES (10001, 10001, 0)")
            cur.execute(
                "CREATE TABLE shiori_event_list (event_id INTEGER PRIMARY KEY, original_event_id INTEGER)"
            )
            cur.execute("INSERT INTO shiori_event_list VALUES (20001, 10001)")
        conn.commit()
    finally:
        conn.close()


def _rich_cdn_targets() -> list[cet.ExplorerTarget]:
    return [
        # Kyouka 1036 art / spine / voice / video / story / still
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_103611.unity3d", size=100, content_md5="1" * 32, pool_token="k1"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_103661.unity3d", size=100, content_md5="2" * 32, pool_token="k2"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="icon2_assetmanifest", raw_path="a/icon_unit_plate_103661.unity3d", size=100, content_md5="3" * 32, pool_token="k3"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="icon2_assetmanifest", raw_path="a/icon_equipment_103601.unity3d", size=100, content_md5="4" * 32, pool_token="k4"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="icon2_assetmanifest", raw_path="a/icon_skill_1036.unity3d", size=100, content_md5="5" * 32, pool_token="k5"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="spine2_assetmanifest", raw_path="a/spine_sdnormal_103631.unity3d", size=100, content_md5="6" * 32, pool_token="k6"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="spine2_assetmanifest", raw_path="a/spine_sdnormal_103661.unity3d", size=100, content_md5="7" * 32, pool_token="k7"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="spine2_assetmanifest", raw_path="a/spine_sdnormal_109761.unity3d", size=100, content_md5="8" * 32, pool_token="k8"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_1036001.unity3d", size=100, content_md5="9" * 32, pool_token="k9"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_1036012.unity3d", size=100, content_md5="a" * 32, pool_token="k10"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_still_103600701.unity3d", size=100, content_md5="b" * 32, pool_token="k11"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_still_122700101.unity3d", size=100, content_md5="c" * 32, pool_token="k12"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_spine_still_122700101.unity3d", size=100, content_md5="d" * 32, pool_token="k13"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_still_500100401.unity3d", size=100, content_md5="e" * 32, pool_token="k14"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_5001001.unity3d", size=100, content_md5="f" * 32, pool_token="k15"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_movie_210800901.unity3d", size=100, content_md5="1" * 32, pool_token="k16"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="event2_assetmanifest", raw_path="a/event_shiori_teaser_20001.unity3d", size=100, content_md5="2" * 32, pool_token="k17"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="event2_assetmanifest", raw_path="a/event_hatsuneeffect.unity3d", size=100, content_md5="3" * 32, pool_token="k18"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="event2_assetmanifest", raw_path="a/event_abd.unity3d", size=100, content_md5="4" * 32, pool_token="k19"),
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_still_103800101.unity3d", size=100, content_md5="5" * 32, pool_token="k20"),
        # Sound
        cet.ExplorerTarget.create(root_key="sound", manifest_name="soundmanifest", raw_path="v/vo_cmn_1036.acb", size=100, pool_token="v1"),
        cet.ExplorerTarget.create(root_key="sound", manifest_name="soundmanifest", raw_path="v/vo_cmn_103661.awb", size=100, pool_token="v2"),
        cet.ExplorerTarget.create(root_key="sound", manifest_name="soundmanifest", raw_path="v/vo_btl_103661.acb", size=100, pool_token="v3"),
        cet.ExplorerTarget.create(root_key="sound", manifest_name="soundmanifest", raw_path="v/t/vo_adv_1036001.acb", size=100, pool_token="v4"),
        cet.ExplorerTarget.create(root_key="sound", manifest_name="soundmanifest", raw_path="v/t/vo_adv_5001001.acb", size=100, pool_token="v5"),
        # Movie
        cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_103601.usm", size=100, pool_token="m1"),
        cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/character_103631_000001.usm", size=100, pool_token="m2"),
        cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/character_103661_000002.usm", size=100, pool_token="m3"),
        cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_101001.usm", size=100, pool_token="m4"),
        cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/event_1000101.usm", size=100, pool_token="m5"),
        cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/new_character_3007101.usm", size=100, pool_token="m6"),
        # CDB (G-07)
        cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="masterdata_assetmanifest", raw_path="a/masterdata_master_0003.cdb", size=500, content_md5="9" * 32, pool_token="cdb1"),
    ]


class IntentResolverTests(unittest.TestCase):
    def test_module_hygiene_zero_tkinter_unitypy_pil_or_gui(self) -> None:
        source_path = Path("src/intent_resolver.py")
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        forbidden = {"tkinter", "UnityPy", "PIL", "gui"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".", 1)[0], forbidden)
            elif isinstance(node, ast.ImportFrom):
                mod = str(node.module or "")
                self.assertNotIn(mod.split(".", 1)[0], forbidden)
                self.assertNotIn("gui", mod.split("."))

    def test_ub_vs_skill_separation_and_metadata_skill_non_regression(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "master.db"
            _create_synthetic_master_db(db_path)
            catalog = AliasCatalog.from_sqlite(db_path, user_path=Path(tmp) / "user_aliases.json")
            resolver = IntentResolver(alias_catalog=catalog, sqlite_path=db_path, event_aliases_path=None)
            tree = cet.CdnExplorerTree.from_targets(_rich_cdn_targets())

            # Explorer: "ub" targets m/cutin_ & m/character_, NOT icon_skill_
            for q in ("ub", "union burst", "unionburst"):
                flt = tree.filter_tree(q, intent_resolver=resolver)
                paths = {tree.get_node(l).target.raw_path for l in flt.visible_leaf_ids}
                self.assertIn("m/cutin_103601.usm", paths)
                self.assertIn("m/character_103631_000001.usm", paths)
                self.assertNotIn("a/icon_skill_1036.unity3d", paths)
                self.assertNotIn("m/new_character_3007101.usm", paths)

            # Explorer: "skill" targets icon_skill_, NOT cutin_
            flt_skill = tree.filter_tree("skill", intent_resolver=resolver)
            skill_paths = {tree.get_node(l).target.raw_path for l in flt_skill.visible_leaf_ids}
            self.assertIn("a/icon_skill_1036.unity3d", skill_paths)
            self.assertNotIn("m/cutin_103601.usm", skill_paths)

            # Metadata: "ub" still suggests skill_data / Unit skills
            mdb = MDB(db_path)
            try:
                mc = MetadataCatalog(mdb, alias_catalog=catalog)
                ub_res = mc.get_alias_catalog().resolve("ub")
                self.assertIn("skill_data", ub_res.suggested_tables)
                self.assertIn("Unit skills", ub_res.suggested_categories)
            finally:
                mdb.close()

    def test_order_insensitive_who_x_what_and_rarity_6_precisions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "master.db"
            _create_synthetic_master_db(db_path)
            catalog = AliasCatalog.from_sqlite(db_path, user_path=Path(tmp) / "user_aliases.json")
            resolver = IntentResolver(alias_catalog=catalog, sqlite_path=db_path, event_aliases_path=None)
            tree = cet.CdnExplorerTree.from_targets(_rich_cdn_targets())

            # Order-insensitive: kyouka ub == ub kyouka
            p1 = {tree.get_node(l).target.raw_path for l in tree.filter_tree("kyouka ub", intent_resolver=resolver).visible_leaf_ids}
            p2 = {tree.get_node(l).target.raw_path for l in tree.filter_tree("ub kyouka", intent_resolver=resolver).visible_leaf_ids}
            self.assertEqual(p1, p2)
            self.assertEqual(p1, {"m/cutin_103601.usm", "m/character_103631_000001.usm", "m/character_103661_000002.usm"})

            # Order-insensitive: s.kyouka cg == cg s.kyouka (Candidate Bond CGs only, no 5xxxxxxxx event CG)
            c1 = {tree.get_node(l).target.raw_path for l in tree.filter_tree("s.kyouka cg", intent_resolver=resolver).visible_leaf_ids}
            c2 = {tree.get_node(l).target.raw_path for l in tree.filter_tree("cg s.kyouka", intent_resolver=resolver).visible_leaf_ids}
            self.assertEqual(c1, c2)
            self.assertEqual(c1, {"a/storydata_still_122700101.unity3d", "a/storydata_spine_still_122700101.unity3d"})

            # 6* kyouka spine == spine 6* kyouka (only 61, NOT 31)
            s1 = {tree.get_node(l).target.raw_path for l in tree.filter_tree("6* kyouka spine", intent_resolver=resolver).visible_leaf_ids}
            s2 = {tree.get_node(l).target.raw_path for l in tree.filter_tree("spine 6* kyouka", intent_resolver=resolver).visible_leaf_ids}
            self.assertEqual(s1, s2)
            self.assertEqual(s1, {"a/spine_sdnormal_103661.unity3d", "a/spine_sdnormal_109761.unity3d"})

            # 6* hw.kyouka spine extracts rarity BEFORE AliasCatalog (Tempering Lock 4)
            hw6 = {tree.get_node(l).target.raw_path for l in tree.filter_tree("6* hw.kyouka spine", intent_resolver=resolver).visible_leaf_ids}
            self.assertEqual(hw6, {"a/spine_sdnormal_109761.unity3d"})

            # 6* kyouka ub keeps cutin_103601 AND character_103661 (excludes character_103631)
            ub6 = {tree.get_node(l).target.raw_path for l in tree.filter_tree("6* kyouka ub", intent_resolver=resolver).visible_leaf_ids}
            self.assertEqual(ub6, {"m/cutin_103601.usm", "m/character_103661_000002.usm"})

            # 6* kyouka voice excludes vo_cmn_1036 (4d) and vo_adv_1036001
            v6 = {tree.get_node(l).target.raw_path for l in tree.filter_tree("6* kyouka voice", intent_resolver=resolver).visible_leaf_ids}
            self.assertEqual(v6, {"v/vo_cmn_103661.awb", "v/vo_btl_103661.acb"})

            # kyouka voice (non-6*) includes 4-digit vo_cmn_1036.acb, 61, and vo_adv_1036001
            v_all = {tree.get_node(l).target.raw_path for l in tree.filter_tree("kyouka voice", intent_resolver=resolver).visible_leaf_ids}
            self.assertEqual(v_all, {"v/vo_cmn_1036.acb", "v/vo_cmn_103661.awb", "v/vo_btl_103661.acb", "v/t/vo_adv_1036001.acb"})

            # kyouka story includes req_id=103601 (1036001), req_id=0 group fallback (1036012), vo_adv_1036001
            # and strictly EXCLUDES storydata_still_, storydata_movie_, and 5001001
            st_res = tree.filter_tree("kyouka story", intent_resolver=resolver)
            st_paths = {tree.get_node(l).target.raw_path for l in st_res.visible_leaf_ids}
            self.assertEqual(st_paths, {"a/storydata_1036001.unity3d", "a/storydata_1036012.unity3d", "v/t/vo_adv_1036001.acb"})
            self.assertIn("Candidate", st_res.alias_banner_text)

            # kyouka cg excludes 500100401 event guest CG!
            cg_paths = {tree.get_node(l).target.raw_path for l in tree.filter_tree("kyouka cg", intent_resolver=resolver).visible_leaf_ids}
            self.assertNotIn("a/storydata_still_500100401.unity3d", cg_paths)
            self.assertIn("a/storydata_still_103600701.unity3d", cg_paths)

            # unit_icon excludes icon_equipment_ and icon_skill_
            ui_paths = {tree.get_node(l).target.raw_path for l in tree.filter_tree("kyouka unit", intent_resolver=resolver).visible_leaf_ids}
            self.assertEqual(ui_paths, {"a/unit_icon_unit_103611.unity3d", "a/unit_icon_unit_103661.unity3d", "a/icon_unit_plate_103661.unity3d"})

            # Chip-only Bond Story restricts strictly to 1xxxxxx (excludes 5001001 and stills)
            bs_only = {tree.get_node(l).target.raw_path for l in tree.filter_tree("", intent_resolver=resolver, facet_filter="bond_story").visible_leaf_ids}
            self.assertEqual(bs_only, {"a/storydata_1036001.unity3d", "a/storydata_1036012.unity3d", "v/t/vo_adv_1036001.acb"})

    def test_hatsune_shiori_collision_and_variant_chip_disambiguation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "master.db"
            _create_synthetic_master_db(db_path)
            catalog = AliasCatalog.from_sqlite(db_path, user_path=Path(tmp) / "user_aliases.json")
            resolver = IntentResolver(alias_catalog=catalog, sqlite_path=db_path, event_aliases_path=None)
            tree = cet.CdnExplorerTree.from_targets(_rich_cdn_targets())

            # Rule 1: Character wins when paired with character facet
            h_ub = tree.filter_tree("hatsune ub", intent_resolver=resolver)
            h_ub_paths = {tree.get_node(l).target.raw_path for l in h_ub.visible_leaf_ids}
            self.assertEqual(h_ub_paths, {"m/cutin_101001.usm"})
            self.assertEqual(h_ub.intent_resolution.collision_kind, "char_vs_event")
            self.assertTrue(h_ub.intent_resolution.disambiguation_note)

            s_cg = tree.filter_tree("shiori cg", intent_resolver=resolver)
            s_cg_paths = {tree.get_node(l).target.raw_path for l in s_cg.visible_leaf_ids}
            self.assertEqual(s_cg_paths, {"a/storydata_still_103800101.unity3d"})

            # Rule 2: Event wins when paired with event facet
            s_ev = tree.filter_tree("shiori event", intent_resolver=resolver)
            s_ev_paths = {tree.get_node(l).target.raw_path for l in s_ev.visible_leaf_ids}
            self.assertEqual(s_ev_paths, {"a/event_shiori_teaser_20001.unity3d"})

            # Rule 3: Bare "hatsune" dual mode -> selecting a Variant chip transitions to Rule 1 (zero event leakage!)
            h_bare = tree.filter_tree("hatsune", intent_resolver=resolver)
            h_bare_paths = {tree.get_node(l).target.raw_path for l in h_bare.visible_leaf_ids}
            self.assertIn("m/cutin_101001.usm", h_bare_paths)
            self.assertIn("a/event_hatsuneeffect.unity3d", h_bare_paths)

            h_var = tree.filter_tree("hatsune", intent_resolver=resolver, selected_variant_ids=frozenset({101001}))
            h_var_paths = {tree.get_node(l).target.raw_path for l in h_var.visible_leaf_ids}
            self.assertEqual(h_var_paths, {"m/cutin_101001.usm"})

    def test_variant_enumeration_does_not_inflate_resolved_unit_ids_and_literal_x_what(self) -> None:
        # 15 playable variants for one character -> resolved_unit_ids stays capped at 12,
        # while IntentResolver enumerates all 15 and surfaces truncation transparently.
        units = [
            UnitAliasRecord(
                unit_id=100101 + idx * 100,
                unit_name=f"Pecorine (Var{idx})",
                unit_name_jp=f"\u30da\u30b3\u30ea\u30fc\u30cc\uff08V{idx}\uff09",
                kana="\u307a\u3053\u308a\u30fc\u306c",
            )
            for idx in range(15)
        ]
        catalog = AliasCatalog(units=units)
        resolver = IntentResolver(alias_catalog=catalog, event_aliases_path=None)
        intent = resolver.resolve_intent("pecorine")

        self.assertEqual(len(intent.alias_resolution.resolved_unit_ids), MAX_RESOLVED_UNIT_IDS)
        self.assertEqual(intent.total_variant_count, 15)
        self.assertTrue(intent.unit_ids_truncated)
        self.assertEqual(len(intent.active_variant_ids), 15)
        # No synthetic 11/12/31/61 IDs inflated into resolved_unit_ids
        for uid in intent.alias_resolution.resolved_unit_ids:
            self.assertTrue(str(uid).endswith("01"))

        # Mode 1b: Literal x What AND (unknown token + facet chip)
        tree = cet.CdnExplorerTree.from_targets(_rich_cdn_targets())
        lit_what = tree.filter_tree("1036", intent_resolver=resolver, facet_filter="spine")
        lit_paths = {tree.get_node(l).target.raw_path for l in lit_what.visible_leaf_ids}
        self.assertEqual(lit_paths, {"a/spine_sdnormal_103631.unity3d", "a/spine_sdnormal_103661.unity3d"})

        # Underscore stem must NEVER split on '_' (Tempering Lock 4)
        stem_res = tree.filter_tree("vo_cmn_103661", intent_resolver=resolver)
        stem_paths = {tree.get_node(l).target.raw_path for l in stem_res.visible_leaf_ids}
        self.assertEqual(stem_paths, {"v/vo_cmn_103661.awb"})

    def test_event_registry_derived_db_notice_and_user_slug_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            derived_path = Path(tmp) / "master_cdb_derived.db"
            _create_synthetic_master_db(derived_path, derived_mode=True)
            user_path = Path(tmp) / "user_aliases.json"
            user_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "characters": {},
                        "variants": {},
                        "features": {},
                        "events": {
                            "abd_custom": {
                                "aliases": ["abd event"],
                                "event_ids": [10099],
                                "story_group_ids": [5001],
                                "cdn_slugs": ["abd"],
                                "notes": "user event slug",
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            catalog = AliasCatalog.from_sqlite(derived_path, user_path=user_path)
            resolver = IntentResolver(alias_catalog=catalog, sqlite_path=derived_path, event_aliases_path=None)
            tree = cet.CdnExplorerTree.from_targets(_rich_cdn_targets())

            # Derived DB honestly notes missing hatsune_schedule & shiori_event_list
            self.assertTrue(any("hatsune_schedule" in n for n in resolver.db_table_notices))

            # User event slug resolves strictly delimiter-bounded a/event_abd. + story_group 5001
            ev_res = tree.filter_tree("abd event", intent_resolver=resolver)
            ev_paths = {tree.get_node(l).target.raw_path for l in ev_res.visible_leaf_ids}
            self.assertEqual(ev_paths, {"a/event_abd.unity3d", "a/storydata_5001001.unity3d"})
            self.assertEqual(ev_res.intent_resolution.matched_events[0].source, "user_aliases")
            self.assertEqual(ev_res.intent_resolution.matched_events[0].evidence, "Candidate")

            # Character + Event chip conflict shows clear notice and 0 matches
            conflict = tree.filter_tree("kyouka", intent_resolver=resolver, facet_filter="event")
            self.assertEqual(conflict.matched_leaf_count, 0)
            self.assertTrue(conflict.intent_resolution.is_character_plus_event_conflict)
            self.assertIn("Event chip", conflict.alias_banner_text)

    def test_polish_jp_variant_enumeration_anti_flood_shiori_join_and_collision_fixes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "master.db"
            _create_synthetic_master_db(db_path)
            # Add extra English & JP event titles to exercise short-ASCII guard and JP facet triggers.
            conn = sqlite3.connect(db_path)
            try:
                conn.execute(
                    "INSERT INTO event_story_detail VALUES (5002001, 5002, 'Grand Spring Adventure', 'Prologue')"
                )
                conn.execute(
                    "INSERT INTO event_story_detail VALUES (5003001, 5003, '\u30cf\u30c4\u30cd\u306e\u30d7\u30ec\u30bc\u30f3\u30c8', '\u7b2c1\u8a71')"
                )
                conn.execute(
                    "INSERT INTO still VALUES (500300101, 5003001, 0, 101001, 0)"
                )
                conn.execute("INSERT INTO hatsune_schedule VALUES (10088, 10088, 0)")
                conn.commit()
            finally:
                conn.close()

            catalog = AliasCatalog.from_sqlite(db_path, user_path=Path(tmp) / "user_aliases.json")
            resolver = IntentResolver(alias_catalog=catalog, sqlite_path=db_path, event_aliases_path=None)

            # 1. Real JP DB variant enumeration: s.kyouka, hw.kyouka, 6* hw.kyouka spine, & direct Kana/JP
            bare = resolver.resolve_intent("kyouka")
            sk = resolver.resolve_intent("s.kyouka")
            hw = resolver.resolve_intent("hw.kyouka")
            hw6 = resolver.resolve_intent("6* hw.kyouka spine")
            self.assertEqual(bare.total_variant_count, 4)
            self.assertEqual(sk.total_variant_count, 4)
            self.assertEqual(hw.total_variant_count, 4)
            self.assertEqual(hw6.total_variant_count, 4)
            self.assertEqual(sk.canonical_who_key, bare.canonical_who_key)
            self.assertEqual(hw.canonical_who_key, bare.canonical_who_key)
            self.assertEqual(hw6.canonical_who_key, bare.canonical_who_key)
            self.assertEqual(sk.active_variant_ids, (122701,))
            self.assertEqual(hw.active_variant_ids, (109701,))
            self.assertEqual(hw6.active_variant_ids, (109701,))
            # No story_detail / still evidence_notes when rarity_hint == 6
            self.assertEqual(hw6.patterns.evidence_notes, ())
            self.assertEqual(hw6.candidate_evidence_label, "")

            # Direct Kana/JP base queries in enumerate_character_variants
            recs_hira, names_hira, _ = catalog.enumerate_character_variants("\u304d\u3087\u3046\u304b")
            recs_kata, names_kata, _ = catalog.enumerate_character_variants("\u30ad\u30e7\u30a6\u30ab")
            self.assertEqual([r.unit_id for r in recs_hira], [103601, 109701, 120601, 122701])
            self.assertEqual([r.unit_id for r in recs_kata], [103601, 109701, 120601, 122701])
            self.assertEqual(names_hira, ["\u30ad\u30e7\u30a6\u30ab"])
            self.assertEqual(names_kata, ["\u30ad\u30e7\u30a6\u30ab"])

            # 2. Anti-flood: no-DB character, non-playable Yuuki (100000), hatsune_schedule-only event
            targets = list(_rich_cdn_targets()) + [
                cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_5003001.unity3d", size=100, content_md5="1" * 32, pool_token="jp_ev_sd"),
                cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="storydata2_assetmanifest", raw_path="a/storydata_still_500300101.unity3d", size=100, content_md5="2" * 32, pool_token="jp_ev_st"),
                cet.ExplorerTarget.create(root_key="sound", manifest_name="soundmanifest", raw_path="v/vo_room_103601.acb", size=100, pool_token="gh_chibi"),
            ]
            tree = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)

            no_db_resolver = IntentResolver(
                alias_catalog=AliasCatalog(units=[]),
                sqlite_path=None,
                event_aliases_path=None,
            )
            nodb_res = tree.filter_tree("kyouka ub", intent_resolver=no_db_resolver)
            self.assertEqual(nodb_res.matched_leaf_count, 0)
            self.assertTrue(nodb_res.intent_resolution.db_notice)
            self.assertIn("Master DB not loaded", nodb_res.alias_banner_text)

            yuuki_res = tree.filter_tree("yuuki ub", intent_resolver=resolver)
            self.assertEqual(yuuki_res.matched_leaf_count, 0)
            self.assertIn("100100-199999", yuuki_res.intent_resolution.db_notice)

            sched_only_res = tree.filter_tree("10088", intent_resolver=resolver, facet_filter="event")
            self.assertEqual(sched_only_res.matched_leaf_count, 0)
            self.assertEqual(sched_only_res.intent_resolution.patterns.event_movie_ids, frozenset({"10088"}))

            # 3. shiori_event_list joined to grouped_event_stories (5000 + orig_id % 1000 == 5001) + m/event_<id> + vo_adv
            shiori_ev = tree.filter_tree("20001", intent_resolver=resolver, facet_filter="event")
            shiori_paths = {tree.get_node(l).target.raw_path for l in shiori_ev.visible_leaf_ids}
            self.assertIn("a/event_shiori_teaser_20001.unity3d", shiori_paths)
            self.assertIn("a/storydata_5001001.unity3d", shiori_paths)
            self.assertIn("a/storydata_still_500100401.unity3d", shiori_paths)
            self.assertIn("m/event_1000101.usm", shiori_paths)
            self.assertIn("v/t/vo_adv_5001001.acb", shiori_paths)

            # Event Registry lookup under cg_still & voice intersects with active facet
            ev_cg = tree.filter_tree("Hatsune Present cg", intent_resolver=resolver)
            self.assertEqual(
                {tree.get_node(l).target.raw_path for l in ev_cg.visible_leaf_ids},
                {"a/storydata_still_500100401.unity3d"},
            )
            ev_vo = tree.filter_tree("Hatsune Present voice", intent_resolver=resolver)
            self.assertEqual(
                {tree.get_node(l).target.raw_path for l in ev_vo.visible_leaf_ids},
                {"v/t/vo_adv_5001001.acb"},
            )

            # 4. hatsune event Rule 2 excludes a/event_abd.unity3d (never blanket a/event_)
            h_ev = tree.filter_tree("hatsune event", intent_resolver=resolver)
            h_ev_paths = {tree.get_node(l).target.raw_path for l in h_ev.visible_leaf_ids}
            self.assertIn("a/event_hatsuneeffect.unity3d", h_ev_paths)
            self.assertNotIn("a/event_abd.unity3d", h_ev_paths)
            self.assertIn("a/storydata_still_5", catalog.packaged_payload["features"]["event"]["cdn_prefixes"])

            # 5. Short ASCII "an" / "rin" + Event chip hit Character+Event conflict (no English title false match)
            for short_char in ("an", "rin"):
                c_res = tree.filter_tree(short_char, intent_resolver=resolver, facet_filter="event")
                self.assertEqual(c_res.matched_leaf_count, 0, msg=f"{short_char} false-matched event")
                self.assertTrue(c_res.intent_resolution.is_character_plus_event_conflict)

            # 6. Leading/trailing ASCII facet triggers on Japanese queries
            jp_ev1 = tree.filter_tree("\u30cf\u30c4\u30cd\u306e\u30d7\u30ec\u30bc\u30f3\u30c8 event", intent_resolver=resolver)
            jp_ev2 = tree.filter_tree("event \u30cf\u30c4\u30cd\u306e\u30d7\u30ec\u30bc\u30f3\u30c8", intent_resolver=resolver)
            jp_cg = tree.filter_tree("\u30cf\u30c4\u30cd\u306e\u30d7\u30ec\u30bc\u30f3\u30c8 cg", intent_resolver=resolver)
            self.assertEqual(
                {tree.get_node(l).target.raw_path for l in jp_ev1.visible_leaf_ids},
                {"a/storydata_5003001.unity3d", "a/storydata_still_500300101.unity3d"},
            )
            self.assertEqual(jp_ev1.visible_leaf_ids, jp_ev2.visible_leaf_ids)
            self.assertEqual(
                {tree.get_node(l).target.raw_path for l in jp_cg.visible_leaf_ids},
                {"a/storydata_still_500300101.unity3d"},
            )

            # 7. "chibi" preserves guildhouse parity; "sd" triggers spine
            chibi_intent = resolver.resolve_intent("chibi")
            self.assertEqual(chibi_intent.effective_facet, "all")
            self.assertIsNotNone(chibi_intent.alias_resolution)
            self.assertIn("vo_room_", chibi_intent.alias_resolution.cdn_prefixes)
            sd_intent = resolver.resolve_intent("kyouka sd")
            self.assertEqual(sd_intent.effective_facet, "spine")

    def test_events_truncated_appends_table_notice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "many_events.db"
            conn = sqlite3.connect(db_path)
            try:
                conn.execute(
                    "CREATE TABLE hatsune_schedule (event_id INTEGER PRIMARY KEY, original_event_id INTEGER, series_event_id INTEGER)"
                )
                conn.executemany(
                    "INSERT INTO hatsune_schedule VALUES (?, ?, 0)",
                    [(10001 + i, 10001 + i) for i in range(520)],
                )
                conn.commit()
            finally:
                conn.close()
            resolver = IntentResolver(
                alias_catalog=AliasCatalog(units=[]),
                sqlite_path=db_path,
                event_aliases_path=None,
            )
            self.assertEqual(len(resolver.get_all_event_entries()), 500)
            self.assertTrue(
                any("truncated" in n.casefold() for n in resolver.db_table_notices)
            )


if __name__ == "__main__":
    unittest.main()
