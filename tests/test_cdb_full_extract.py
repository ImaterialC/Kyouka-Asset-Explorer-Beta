#!/usr/bin/env python3
"""Unit and integration tests for M-04B schema-agnostic CDB JP extraction (src/cdb_full_extract.py).

All synthetic Japanese strings use \\uXXXX escapes so this test file contains
zero raw Japanese characters and can be included in the zero-JP source scan.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import src.cdb_anchor_map as cam
import src.cdb_full_extract as cfe
from src.coneshell_v3 import CdbError, ReadLimits
from src.translation_export import contains_japanese_text


def _obf(salt: str, name: str) -> str:
    return hashlib.sha256(f"{salt}:{name}".encode("utf-8")).hexdigest()


def _assert_decoded_json_has_zero_jp(test_case: unittest.TestCase, obj: object, path: str = "$") -> None:
    if isinstance(obj, str):
        test_case.assertFalse(
            contains_japanese_text(obj),
            msg=f"Unexpected JP text in decoded JSON at {path}: {obj!r}",
        )
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _assert_decoded_json_has_zero_jp(test_case, k, f"{path}.<key>")
            _assert_decoded_json_has_zero_jp(test_case, v, f"{path}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _assert_decoded_json_has_zero_jp(test_case, item, f"{path}[{idx}]")


class TestCdbFullExtractUnit(unittest.TestCase):
    """Focused unit tests for canonical cell typing, SQLite affinities, and helpers."""

    def test_open_readonly_sqlite_operational_error_closes_connection_without_name_error(self) -> None:
        class FailingConnection:
            closed = False

            def set_progress_handler(self, _callback, _steps):
                pass

            def execute(self, sql):
                if sql == "PRAGMA query_only = ON":
                    raise sqlite3.OperationalError("simulated pragma failure")

            def close(self):
                self.closed = True

        with tempfile.TemporaryDirectory() as td:
            sqlite_path = Path(td) / "readonly.sqlite"
            init_conn = sqlite3.connect(sqlite_path)
            try:
                init_conn.execute('CREATE TABLE "t" ("id" INTEGER PRIMARY KEY)')
                init_conn.commit()
            finally:
                init_conn.close()

            connection = FailingConnection()
            with patch.object(cfe.sqlite3, "connect", return_value=connection):
                with self.assertRaises(sqlite3.OperationalError):
                    cfe._open_readonly_sqlite(sqlite_path, ReadLimits())
            self.assertTrue(connection.closed)

            sqlite_path = Path(td) / "sort.sqlite"
            sort_conn = sqlite3.connect(sqlite_path)
            try:
                db = sort_conn
                db.execute("CREATE TABLE left_rows (value INTEGER)")
                db.execute("CREATE TABLE right_rows (value INTEGER)")
                rows = [(1,), (2,), (3,), (4,), (5,)]
                db.executemany("INSERT INTO left_rows VALUES (?)", rows)
                db.executemany("INSERT INTO right_rows VALUES (?)", rows)
                ordered_cols = ("value",)
                with patch.object(cfe, "MAX_IN_MEMORY_SORT_ROWS", 2):
                    self.assertTrue(
                        cfe._sorted_tables_equal(
                            db,
                            "left_rows",
                            ordered_cols,
                            "right_rows",
                            ordered_cols,
                            len(rows),
                        )
                    )
            finally:
                sort_conn.close()

    def test_sqlite_five_rule_affinity_and_type_exact_canonical_cells(self) -> None:
        self.assertEqual(cfe._normalize_sqlite_affinity("BIGINT"), "INTEGER")
        self.assertEqual(cfe._normalize_sqlite_affinity("VARCHAR(64)"), "TEXT")
        self.assertEqual(cfe._normalize_sqlite_affinity(""), "BLOB")
        self.assertEqual(cfe._normalize_sqlite_affinity("BLOB"), "BLOB")
        self.assertEqual(cfe._normalize_sqlite_affinity("DOUBLE PRECISION"), "REAL")
        self.assertEqual(cfe._normalize_sqlite_affinity("DECIMAL(10,2)"), "NUMERIC")

        # 0, 0.0, -0.0, 1, 1.0, NaN, None, "", b"" must all be distinct canonical keys.
        vals = [None, 0, 0.0, -0.0, 1, 1.0, float("nan"), "", b"", "0", "1"]
        keys = [cfe._canonical_cell(v) for v in vals]
        self.assertEqual(len(set(keys)), len(vals))
        encoded = [cfe._encode_canonical_cell(v) for v in vals]
        self.assertEqual(len(set(encoded)), len(vals))
        # Bit-identical NaNs compare equal via canonical key.
        self.assertEqual(cfe._canonical_cell(float("nan")), cfe._canonical_cell(float("nan")))

    def test_collision_free_pk_tokens_for_blob_float_null_and_delimiters(self) -> None:
        tok_a, _ = cfe._format_pk_tokens(("k1", "k2"), ("a:b|c", "d"))
        tok_b, _ = cfe._format_pk_tokens(("k1", "k2"), ("a", "b|c:d"))
        self.assertNotEqual(tok_a, tok_b)

        tok_neg0, _ = cfe._format_pk_tokens(("k",), (-0.0,))
        tok_pos0, _ = cfe._format_pk_tokens(("k",), (0.0,))
        tok_int0, _ = cfe._format_pk_tokens(("k",), (0,))
        tok_nan, _ = cfe._format_pk_tokens(("k",), (float("nan"),))
        tok_blob, _ = cfe._format_pk_tokens(("k",), (b"\x00\xff",))
        tok_null, _ = cfe._format_pk_tokens(("k",), (None,))
        self.assertEqual(len({tok_neg0, tok_pos0, tok_int0, tok_nan, tok_blob, tok_null}), 6)


class TestCdbFullExtractIntegration(unittest.TestCase):
    """End-to-end synthetic SQLite tests covering dedup, Stage 1-4, staging, and zero-JP."""

    def test_per_clique_classification_multi_clique_bucket_quad_singleton_divergent_unexpected(self) -> None:
        jp_a = "\u3053\u3093\u306b\u3061\u306f"  # konnichiwa
        jp_b = "\u3042\u308a\u304c\u3068\u3046"  # arigatou
        jp_q = "\u304a\u306f\u3088\u3046"        # ohayou
        jp_s = "\u3055\u3088\u3046\u306a\u3089"  # sayounara
        jp_u = "\u7279\u5225\u30c6\u30ad\u30b9\u30c8"  # special text
        jp_tbl_name = "custom_\u65e5\u672c\u8a9e_tbl"

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "synthetic_cliques.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                # Two DISTINCT healthy twin pairs sharing the exact same structural bucket:
                # (row_count=2, col_count=2, pk_arity=1, (INTEGER, TEXT), (INTEGER,))
                for salt in ("s1", "s2"):
                    t1 = "v1_" + _obf(salt, "pair_a")
                    c_id, c_txt = _obf(salt, "id"), _obf(salt, "txt")
                    if salt == "s1":
                        conn.execute(f'CREATE TABLE "{t1}" ("{c_id}" INTEGER PRIMARY KEY, "{c_txt}" TEXT)')
                    else:
                        # Permuted column order on twin!
                        conn.execute(f'CREATE TABLE "{t1}" ("{c_txt}" TEXT, "{c_id}" INTEGER PRIMARY KEY)')
                    conn.executemany(
                        f'INSERT INTO "{t1}" ("{c_id}", "{c_txt}") VALUES (?, ?)',
                        [(1, jp_a), (2, jp_a + "2")],
                    )

                    t2 = "v1_" + _obf(salt, "pair_b")
                    conn.execute(f'CREATE TABLE "{t2}" ("{c_id}" INTEGER PRIMARY KEY, "{c_txt}" TEXT)')
                    conn.executemany(
                        f'INSERT INTO "{t2}" ("{c_id}", "{c_txt}") VALUES (?, ?)',
                        [(1, jp_b), (2, jp_b + "2")],
                    )

                # One lone divergent peer in the SAME structural bucket as pair_a & pair_b
                t_div = "v1_" + _obf("div", "lone_peer")
                conn.execute(f'CREATE TABLE "{t_div}" ("k" INTEGER PRIMARY KEY, "v" TEXT)')
                conn.executemany(
                    f'INSERT INTO "{t_div}" ("k", "v") VALUES (?, ?)',
                    [(10, jp_a + "X"), (20, jp_b + "Y")],
                )

                # Multi-identical group of 4 tables (different row_count=3 so separate bucket)
                for salt in ("q1", "q2", "q3", "q4"):
                    tq = "v1_" + _obf(salt, "quad")
                    conn.execute(f'CREATE TABLE "{tq}" ("k" INTEGER PRIMARY KEY, "v" TEXT)')
                    conn.executemany(
                        f'INSERT INTO "{tq}" ("k", "v") VALUES (?, ?)',
                        [(1, jp_q), (2, jp_q), (3, jp_q + "3")],
                    )

                # Singleton (unique structural bucket: row_count=1, col_count=3)
                t_sing = "v1_" + _obf("sing", "only")
                conn.execute(f'CREATE TABLE "{t_sing}" ("k" INTEGER PRIMARY KEY, "n" INTEGER, "v" TEXT)')
                conn.execute(f'INSERT INTO "{t_sing}" VALUES (1, 99, ?)', (jp_s,))

                # Empty table (tests SUM() -> NULL guard)
                t_empty = "v1_" + _obf("empty", "zero")
                conn.execute(f'CREATE TABLE "{t_empty}" ("k" INTEGER PRIMARY KEY, "v" TEXT)')

                # Unexpected-name table with JP in its table name + a VIEW
                conn.execute(f'CREATE TABLE "{jp_tbl_name}" ("id" INTEGER PRIMARY KEY, "body" TEXT)')
                conn.execute(f'INSERT INTO "{jp_tbl_name}" VALUES (1, ?)', (jp_u,))
                conn.execute(f'CREATE VIEW "v_test_view" AS SELECT * FROM "{t_sing}"')

                conn.commit()
            finally:
                conn.close()

            out_dir = tmp / "out_full"
            report = cam.export_cdb_nonstory_texts(
                db_path,
                out_dir,
                export_format="all",
                export_scope="full_jp",
            )
            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(report["exit_code"], 0)
            self.assertEqual(report["anchor_resolution"]["status"], "skipped_by_scope")

            cov_path = out_dir / cfe.COVERAGE_FILENAME
            self.assertTrue(cov_path.is_file())
            cov = json.loads(cov_path.read_text(encoding="utf-8"))
            prov = json.loads((out_dir / cam.PROVENANCE_FILENAME).read_text(encoding="utf-8"))

            # Strict zero-JP verification on decoded JSON (catches raw UTF-8 and \uXXXX escapes).
            _assert_decoded_json_has_zero_jp(self, cov)
            _assert_decoded_json_has_zero_jp(self, prov)

            by_cls = cov["deduplication"]["by_classification"]
            # Both pair_a and pair_b MUST stay verified_pair (4 physical tables total)!
            self.assertEqual(by_cls["verified_pair"], 4)
            self.assertEqual(by_cls["multi_identical"], 4)
            self.assertEqual(by_cls["singleton"], 1)
            self.assertEqual(by_cls["divergent_bucket_peer"], 1)
            self.assertEqual(by_cls["unexpected_name"], 1)
            self.assertEqual(cov["inventory"]["empty_table_count"], 1)
            self.assertEqual(cov["inventory"]["skipped_views"], ["v_test_view"])

            # Total cells exported: pair_a(2) + pair_b(2) + div(2) + quad(3) + sing(1) + unexp(1) = 11
            self.assertEqual(cov["exported_volume"]["jp_cells_exported"], 11)
            self.assertEqual(report["exported_row_counts"]["total_exported_entries"], 11)

            json_rows = json.loads((out_dir / "all_jp.json").read_text(encoding="utf-8"))
            self.assertEqual(len(json_rows), 11)
            self.assertEqual(len({r["entry_id"] for r in json_rows}), 11)

    def test_stage3_swapped_composite_pk_null_pk_pkless_aliases_and_permutation_cap(self) -> None:
        jp1 = "\u30c6\u30b9\u30c8\u4e00"  # test 1
        jp2 = "\u30c6\u30b9\u30c8\u4e8c"  # test 2
        self.assertNotEqual(cfe._canonical_cell(0.0), cfe._canonical_cell(-0.0))

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "edge_pks.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                # 1) Swapped composite-PK physical PRAGMA ordinals: (a, b) vs (b, a)
                t_c1 = "v1_" + _obf("cpk1", "t")
                t_c2 = "v1_" + _obf("cpk2", "t")
                conn.execute(
                    f'CREATE TABLE "{t_c1}" ("a" INTEGER, "b" INTEGER, "txt" TEXT, PRIMARY KEY ("a", "b"))'
                )
                conn.execute(
                    f'CREATE TABLE "{t_c2}" ("x" INTEGER, "y" INTEGER, "z" TEXT, PRIMARY KEY ("y", "x"))'
                )
                conn.executemany(f'INSERT INTO "{t_c1}" VALUES (?, ?, ?)', [(1, 10, jp1), (2, 20, jp2)])
                conn.executemany(f'INSERT INTO "{t_c2}" VALUES (?, ?, ?)', [(1, 10, jp1), (2, 20, jp2)])

                # 2) Nullable non-INTEGER PRIMARY KEY fallback + distinct INTEGER/REAL values.
                # An untyped PK preserves both NULLs and SQLite's distinct runtime types;
                # REAL affinity would normalize -0.0 to +0.0 on disk.
                t_n1 = "v1_" + _obf("npk1", "t")
                t_n2 = "v1_" + _obf("npk2", "t")
                conn.execute(f'CREATE TABLE "{t_n1}" ("k" PRIMARY KEY, "txt" TEXT)')
                conn.execute(f'CREATE TABLE "{t_n2}" ("k" PRIMARY KEY, "txt" TEXT)')
                conn.executemany(f'INSERT INTO "{t_n1}" VALUES (?, ?)', [(None, jp1), (1, jp2)])
                conn.executemany(f'INSERT INTO "{t_n2}" VALUES (?, ?)', [(None, jp1), (1.0, jp2)])

                # 3) PK-less table shadowing ALL 3 rowid aliases (_rowid_, rowid, oid)
                t_shadow = "v1_" + _obf("shadow", "t")
                conn.execute(
                    f'CREATE TABLE "{t_shadow}" ("_rowid_" INTEGER, "rowid" INTEGER, "oid" INTEGER, "txt" TEXT)'
                )
                conn.execute(f'INSERT INTO "{t_shadow}" VALUES (1, 2, 3, ?)', (jp1,))

                # 4) Global permutation cap exceeded (> 64): 5 non-uniform identical-multiset cols on PK-less twins (5! = 120 > 64)
                for salt in ("amb1", "amb2"):
                    ta = "v1_" + _obf(salt, "amb")
                    conn.execute(
                        f'CREATE TABLE "{ta}" ("c1" INTEGER, "c2" INTEGER, "c3" INTEGER, '
                        f'"c4" INTEGER, "c5" INTEGER, "txt" TEXT)'
                    )
                    rows = [
                        (1, 2, 3, 4, 5, jp1),
                        (2, 3, 4, 5, 1, jp1),
                        (3, 4, 5, 1, 2, jp1),
                        (4, 5, 1, 2, 3, jp1),
                        (5, 1, 2, 3, 4, jp1),
                    ]
                    conn.executemany(f'INSERT INTO "{ta}" VALUES (?, ?, ?, ?, ?, ?)', rows)

                conn.commit()
            finally:
                conn.close()

            out_dir = tmp / "out_edges"
            report = cam.export_cdb_nonstory_texts(
                db_path,
                out_dir,
                export_format="json",
                export_scope="full_jp",
            )
            self.assertEqual(report["outcome"], "complete")
            cov = json.loads((out_dir / cfe.COVERAGE_FILENAME).read_text(encoding="utf-8"))
            by_cls = cov["deduplication"]["by_classification"]
            # Swapped composite PK verified as pair!
            self.assertEqual(by_cls["verified_pair"], 2)
            # INTEGER 1 vs REAL 1.0 with NULL PK MUST NOT merge (2 divergent_bucket_peer tables)!
            self.assertEqual(by_cls["divergent_bucket_peer"], 2)
            # 5! = 120 > 64 -> 2 ambiguous_bucket_peer tables exported without merging!
            self.assertEqual(by_cls["ambiguous_bucket_peer"], 2)
            # Shadowed rowid singleton exported cleanly with row#1 key!
            self.assertEqual(by_cls["singleton"], 1)

            rows = json.loads((out_dir / "all_jp.json").read_text(encoding="utf-8"))
            shadow_rows = [r for r in rows if r["obfuscated_table"] == t_shadow]
            self.assertEqual(len(shadow_rows), 1)
            self.assertEqual(shadow_rows[0]["record_key"], "row#1")

    def test_embedded_nul_non_text_affinity_blob_exclusion_and_glob_false_positive_filtering(self) -> None:
        jp_word = "\u65e5\u672c\u8a9e"  # nihongo
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "nul_and_types.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                t1 = "v1_" + _obf("nt", "t")
                conn.execute(
                    f'CREATE TABLE "{t1}" ('
                    '"id" INTEGER PRIMARY KEY, '
                    '"int_col" INTEGER, '
                    '"blob_col" BLOB, '
                    '"nul_col" TEXT, '
                    '"dakuten_only" TEXT, '
                    '"formula_col" TEXT)'
                )
                conn.execute(
                    f'INSERT INTO "{t1}" VALUES (?, ?, ?, ?, ?, ?)',
                    (
                        1,
                        jp_word,                     # runtime TEXT JP in INTEGER affinity col!
                        jp_word.encode("utf-8"),     # BLOB bytes -> MUST NOT be decoded!
                        "abc\x00" + jp_word,         # embedded NUL before JP -> MUST be caught!
                        "\uff9e\uff9f",              # matches GLOB but NOT contains_japanese_text()!
                        "=SUM(1,2)" + jp_word,       # formula prefix -> hardened in CSV, raw in JSON!
                    ),
                )
                conn.commit()
            finally:
                conn.close()

            out_dir = tmp / "out_nul"
            report = cam.export_cdb_nonstory_texts(
                db_path,
                out_dir,
                export_format="all",
                export_scope="full_jp",
            )
            self.assertEqual(report["outcome"], "complete")
            cov = json.loads((out_dir / cfe.COVERAGE_FILENAME).read_text(encoding="utf-8"))
            self.assertEqual(cov["inventory"]["non_text_affinity_jp_columns"], 1)
            self.assertEqual(cov["exported_volume"]["jp_columns_exported"], 3)
            self.assertEqual(cov["exported_volume"]["jp_cells_exported"], 3)

            json_rows = json.loads((out_dir / "all_jp.json").read_text(encoding="utf-8"))
            fields = {r["field"]: r["source_text"] for r in json_rows}
            self.assertEqual(set(fields.keys()), {"int_col", "nul_col", "formula_col"})
            self.assertEqual(fields["nul_col"], "abc\x00" + jp_word)
            self.assertEqual(fields["formula_col"], "=SUM(1,2)" + jp_word)

            with (out_dir / "all_jp.csv").open("r", encoding="utf-8-sig", newline="") as fh:
                csv_rows = {r["field"]: r["source_text"] for r in csv.DictReader(fh)}
            self.assertEqual(csv_rows["formula_col"], "'=SUM(1,2)" + jp_word)

    def test_tier1_plus_residual_subtraction_unit_data_semantics_and_unified_staging_rollback(self) -> None:
        jp_t1 = "\u30c6\u30a3\u30a2\u4e00"       # tier 1
        jp_res = "\u6b8b\u308a\u30c6\u30ad\u30b9\u30c8"  # residual text
        jp_unit = "\u30e6\u30cb\u30c3\u30c8\u540d"       # unit name
        jp_unmapped = "\u672a\u30de\u30c3\u30d7"         # unmapped

        spec_t1 = cam.TableAnchorSpec(
            logical_name="unit_comments",
            category="homescreen",
            min_cols=4,
            min_int_cols=2,
            min_text_cols=2,
            pk_arity=1,
            key_column="id",
            primary_anchor_key="id",
            primary_anchor_text="description",
            unit_id_column="unit_id",
            export_fields=("description",),
            column_anchors={
                ("id", "description"): (
                    cam.AnchorDigestPair(1, cam.anchor_digest(1, jp_t1 + "1")),
                    cam.AnchorDigestPair(2, cam.anchor_digest(2, jp_t1 + "2")),
                ),
                ("unit_id", "description"): (
                    cam.AnchorDigestPair(1001, cam.anchor_digest(1001, jp_t1 + "1")),
                    cam.AnchorDigestPair(1002, cam.anchor_digest(1002, jp_t1 + "2")),
                ),
            },
        )
        spec_unit = cam.TableAnchorSpec(
            logical_name="unit_data",
            category="enrichment",
            min_cols=2,
            min_int_cols=1,
            min_text_cols=1,
            pk_arity=1,
            key_column="unit_id",
            primary_anchor_key="unit_id",
            primary_anchor_text="unit_name",
            unit_id_column="unit_id",
            export_fields=(),
            optional=True,
            column_anchors={
                ("unit_id", "unit_name"): (
                    cam.AnchorDigestPair(1001, cam.anchor_digest(1001, jp_unit + "1")),
                    cam.AnchorDigestPair(1002, cam.anchor_digest(1002, jp_unit + "2")),
                ),
            },
        )

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "tier1_plus_res.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                for salt in ("a", "b"):
                    t_hc = "v1_" + _obf(salt, "unit_comments")
                    conn.execute(
                        f'CREATE TABLE "{t_hc}" ("k" INTEGER PRIMARY KEY, "uid" INTEGER, '
                        '"desc_c" TEXT, "extra_jp" TEXT)'
                    )
                    conn.executemany(
                        f'INSERT INTO "{t_hc}" VALUES (?, ?, ?, ?)',
                        [(1, 1001, jp_t1 + "1", jp_res + "1"), (2, 1002, jp_t1 + "2", jp_res + "2")],
                    )

                    t_ud = "v1_" + _obf(salt, "unit_data")
                    conn.execute(f'CREATE TABLE "{t_ud}" ("uid" INTEGER PRIMARY KEY, "uname" TEXT)')
                    conn.executemany(
                        f'INSERT INTO "{t_ud}" VALUES (?, ?)',
                        [(1001, jp_unit + "1"), (1002, jp_unit + "2")],
                    )

                    t_un = "v1_" + _obf(salt, "unmapped")
                    conn.execute(f'CREATE TABLE "{t_un}" ("k" INTEGER PRIMARY KEY, "v" TEXT)')
                    conn.execute(f'INSERT INTO "{t_un}" VALUES (1, ?)', (jp_unmapped,))
                conn.commit()
            finally:
                conn.close()

            # 1) Normal tier1_plus_residual run: zero overlap, zero gap, unit_data tagged tier1_residual_column
            out_dir = tmp / "out_res"
            report = cam.export_cdb_nonstory_texts(
                db_path,
                out_dir,
                categories=("homescreen",),
                export_format="json",
                export_scope="tier1_plus_residual",
                anchor_specs=(spec_t1, spec_unit),
            )
            self.assertEqual(report["outcome"], "complete")
            t1_rows = json.loads((out_dir / "homescreen.json").read_text(encoding="utf-8"))
            res_rows = json.loads((out_dir / "unmapped_jp.json").read_text(encoding="utf-8"))
            self.assertEqual(len(t1_rows), 2)
            # Residual: unit_comments.extra_jp (2) + unit_data.unit_name (2) + unmapped (1) = 5
            self.assertEqual(len(res_rows), 5)
            self.assertEqual(report["exported_row_counts"]["tier1_exported_entries"], 2)
            self.assertEqual(report["exported_row_counts"]["full_jp_exported_entries"], 5)
            self.assertEqual(report["exported_row_counts"]["total_exported_entries"], 7)

            unit_res = [r for r in res_rows if r["source_table"] == "unit_data"]
            self.assertEqual(len(unit_res), 2)
            self.assertTrue(all(r["scope"] == "tier1_residual_column" for r in unit_res))

            # 2) Unified staging rollback: failure in Tier 2 must promote ZERO Tier 1 / Tier 2 / coverage files!
            fail_dir = tmp / "out_fail"
            with patch.object(cam, "stage_cdb_jp_texts", side_effect=CdbError("full_jp_export", "injected boom")):
                fail_report = cam.export_cdb_nonstory_texts(
                    db_path,
                    fail_dir,
                    categories=("homescreen",),
                    export_format="csv",
                    export_scope="tier1_plus_residual",
                    anchor_specs=(spec_t1, spec_unit),
                )
            self.assertEqual(fail_report["outcome"], "failed")
            self.assertEqual(fail_report["first_failed_stage"], "full_jp_export")
            self.assertFalse((fail_dir / "homescreen.csv").exists())
            self.assertFalse((fail_dir / "unmapped_jp.csv").exists())
            self.assertFalse((fail_dir / cfe.COVERAGE_FILENAME).exists())
            # Failure provenance is preserved honestly.
            self.assertTrue((fail_dir / cam.PROVENANCE_FILENAME).is_file())

    def test_full_jp_rejects_categories_and_empty_db_emits_valid_empty_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "no_jp.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                conn.execute('CREATE TABLE "v1_abc" ("k" INTEGER PRIMARY KEY, "v" TEXT)')
                conn.execute('INSERT INTO "v1_abc" VALUES (1, "ascii_only")')
                conn.commit()
            finally:
                conn.close()

            # Reject non-empty categories with full_jp in Python API
            bad_report = cam.export_cdb_nonstory_texts(
                db_path,
                tmp / "bad",
                categories=("homescreen",),
                export_scope="full_jp",
            )
            self.assertEqual(bad_report["outcome"], "failed")
            self.assertEqual(bad_report["first_failed_stage"], "export_config")

            # Valid empty full_jp run emits valid CSV/TSV headers + empty JSON array + coverage JSON
            empty_dir = tmp / "empty_out"
            ok_report = cam.export_cdb_nonstory_texts(
                db_path,
                empty_dir,
                export_format="all",
                export_scope="full_jp",
            )
            self.assertEqual(ok_report["outcome"], "complete")
            self.assertEqual(ok_report["exported_row_counts"]["total_exported_entries"], 0)
            self.assertEqual(json.loads((empty_dir / "all_jp.json").read_text(encoding="utf-8")), [])
            with (empty_dir / "all_jp.csv").open("r", encoding="utf-8-sig", newline="") as fh:
                reader = csv.reader(fh)
                header = next(reader)
                self.assertEqual(tuple(header), cfe.CDB_FULL_EXPORT_FIELDS)
                self.assertEqual(list(reader), [])
            self.assertTrue((empty_dir / cfe.COVERAGE_FILENAME).is_file())

    def test_real_0003_cdb_m04b_census_parity_when_local_fixture_present(self) -> None:
        env_path = os.environ.get("KYOUKA_CDB_SAMPLE_PATH", "").strip()
        candidates = []
        if env_path:
            candidates.append(Path(env_path))
        repo_root = Path(__file__).resolve().parents[1]
        candidates.append(repo_root.parent / "Kyouka-Reference" / "sample" / "masterdata_master_0003.cdb")
        cdb_path = next((p for p in candidates if p.is_file()), None)
        if cdb_path is None:
            self.skipTest("Local retail masterdata_master_0003.cdb fixture not present.")

        before_sha = hashlib.sha256(cdb_path.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "retail_m04b"
            report = cam.export_cdb_nonstory_texts(
                cdb_path,
                out_dir,
                export_format="csv",
                export_scope="tier1_plus_residual",
                skip_signature=True,
                limits=ReadLimits(),
            )
            self.assertEqual(report["outcome"], "partial")
            self.assertEqual(report["exit_code"], 2)
            cov = json.loads((out_dir / cfe.COVERAGE_FILENAME).read_text(encoding="utf-8"))
            prov = json.loads((out_dir / cam.PROVENANCE_FILENAME).read_text(encoding="utf-8"))
            _assert_decoded_json_has_zero_jp(self, cov)
            _assert_decoded_json_has_zero_jp(self, prov)

            # Exact retail 10071800 census parity
            self.assertEqual(cov["deduplication"]["canonical_exported_tables"], 345)
            self.assertEqual(cov["exported_volume"]["jp_columns_exported"], 490)
            self.assertEqual(cov["exported_volume"]["jp_cells_exported"], 147348)
            self.assertEqual(cov["exported_volume"]["unique_jp_strings_by_sha256"], 52099)
            self.assertEqual(len(cov["deduplication"]["multi_identical_groups"]), 2)
            self.assertEqual(hashlib.sha256(cdb_path.read_bytes()).hexdigest(), before_sha)

    def test_japanese_text_glob_boundary_matrix_and_u3040_export(self) -> None:
        from src.translation_export import JAPANESE_TEXT_GLOB

        boundary_cps = (
            0x3040,
            0x3041,
            0x30FF,
            0x3400,
            0x4DBF,
            0x4E00,
            0x9FFF,
            0xF900,
            0xFAFF,
            0x20000,
            0x2FA1F,
            0xFF66,
            0xFF9D,
        )
        conn = sqlite3.connect(":memory:")
        try:
            for cp in boundary_cps:
                ch = chr(cp)
                self.assertTrue(contains_japanese_text(ch), msg=f"U+{cp:04X}")
                matched = conn.execute(
                    "SELECT ?1 GLOB ?2", (f"prefix_{ch}_suffix", JAPANESE_TEXT_GLOB)
                ).fetchone()[0]
                self.assertEqual(matched, 1, msg=f"GLOB missed U+{cp:04X}")
        finally:
            conn.close()

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "u3040.sqlite"
            c = sqlite3.connect(db_path)
            try:
                c.execute('CREATE TABLE "v1_u3040" ("id" INTEGER PRIMARY KEY, "txt" TEXT)')
                c.execute('INSERT INTO "v1_u3040" VALUES (1, ?)', (chr(0x3040),))
                c.commit()
            finally:
                c.close()

            out_dir = tmp / "out"
            report = cam.export_cdb_nonstory_texts(
                db_path, out_dir, export_format="json", export_scope="full_jp"
            )
            self.assertEqual(report["outcome"], "complete")
            rows = json.loads((out_dir / "all_jp.json").read_text(encoding="utf-8"))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["source_text"], chr(0x3040))

    def test_duplicate_null_pks_and_colon_identifiers_produce_unique_entry_ids(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "null_and_colon.sqlite"
            c = sqlite3.connect(db_path)
            try:
                c.execute('CREATE TABLE "v1_null_single" ("k" TEXT PRIMARY KEY, "txt" TEXT)')
                c.execute('INSERT INTO "v1_null_single" VALUES (NULL, ?)', ("\u3042",))
                c.execute('INSERT INTO "v1_null_single" VALUES (NULL, ?)', ("\u3044",))

                c.execute(
                    'CREATE TABLE "v1_null_comp" ("a" TEXT, "b" TEXT, "txt" TEXT, PRIMARY KEY ("a", "b"))'
                )
                c.execute('INSERT INTO "v1_null_comp" VALUES (NULL, "x", ?)', ("\u3046",))
                c.execute('INSERT INTO "v1_null_comp" VALUES (NULL, "x", ?)', ("\u3048",))

                c.execute('CREATE TABLE "v1_t:1" ("id" INTEGER PRIMARY KEY, "c" TEXT)')
                c.execute('INSERT INTO "v1_t:1" VALUES (1, ?)', ("\u304a",))
                c.execute('CREATE TABLE "v1_t" ("id" INTEGER PRIMARY KEY, "1:c" TEXT)')
                c.execute('INSERT INTO "v1_t" VALUES (1, ?)', ("\u304b",))
                c.commit()
            finally:
                c.close()

            out_dir = tmp / "out"
            report = cam.export_cdb_nonstory_texts(
                db_path, out_dir, export_format="json", export_scope="full_jp"
            )
            self.assertEqual(report["outcome"], "complete")
            rows = json.loads((out_dir / "all_jp.json").read_text(encoding="utf-8"))
            self.assertEqual(len(rows), 6)
            entry_ids = [r["entry_id"] for r in rows]
            self.assertEqual(len(set(entry_ids)), 6)

    def test_mid_loop_promotion_failure_rollback_overwrite_false_and_true(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "promo.sqlite"
            c = sqlite3.connect(db_path)
            try:
                c.execute('CREATE TABLE "v1_p" ("id" INTEGER PRIMARY KEY, "txt" TEXT)')
                c.execute('INSERT INTO "v1_p" VALUES (1, ?)', ("\u3042",))
                c.commit()
            finally:
                c.close()

            real_promote = cam._atomic_promote

            def _fail_on_second(*args, **kwargs):
                if _fail_on_second.calls == 1:
                    raise OSError("simulated mid-loop promotion failure")
                _fail_on_second.calls += 1
                return real_promote(*args, **kwargs)

            # overwrite=False: newly created files must be unlinked, coverage_report_path absent
            out_false = tmp / "out_false"
            _fail_on_second.calls = 0
            with patch.object(cam, "_atomic_promote", side_effect=_fail_on_second):
                rep_false = cam.export_cdb_nonstory_texts(
                    db_path, out_false, export_format="all", export_scope="full_jp", overwrite=False
                )
            self.assertEqual(rep_false["outcome"], "failed")
            self.assertNotIn("coverage_report_path", rep_false)
            self.assertNotIn("full_jp_extract", rep_false)
            self.assertEqual([p.name for p in out_false.iterdir()], [cam.PROVENANCE_FILENAME])

            # overwrite=True: pre-existing files must be restored byte-for-byte
            out_true = tmp / "out_true"
            out_true.mkdir()
            sentinels = {
                "all_jp.csv": b"OLD_CSV_BYTES",
                "all_jp.tsv": b"OLD_TSV_BYTES",
                "all_jp.json": b'{"old": true}\n',
                cfe.COVERAGE_FILENAME: b'{"old_cov": true}\n',
            }
            for name, payload in sentinels.items():
                (out_true / name).write_bytes(payload)

            _fail_on_second.calls = 0
            with patch.object(cam, "_atomic_promote", side_effect=_fail_on_second):
                rep_true = cam.export_cdb_nonstory_texts(
                    db_path, out_true, export_format="all", export_scope="full_jp", overwrite=True
                )
            self.assertEqual(rep_true["outcome"], "failed")
            self.assertNotIn("coverage_report_path", rep_true)
            self.assertNotIn("full_jp_extract", rep_true)
            for name, payload in sentinels.items():
                self.assertEqual((out_true / name).read_bytes(), payload)

    def test_permutation_cap_24_direct_stage3_pk_check_and_non_int_pk_twins(self) -> None:
        self.assertEqual(cfe.MAX_TOTAL_COLUMN_PERMUTATIONS, 24)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "dedup_edge.sqlite"
            c = sqlite3.connect(db_path)
            try:
                # 3! * 3! = 36 > 24 -> ambiguous_bucket_peer
                for tname in ("v1_perm_a", "v1_perm_b"):
                    c.execute(
                        f'CREATE TABLE "{tname}" ("a1" TEXT, "a2" TEXT, "a3" TEXT, '
                        '"b1" TEXT, "b2" TEXT, "b3" TEXT)'
                    )
                    # Same multiset within a* and within b*, distinct per row so not uniform
                    c.execute(f'INSERT INTO "{tname}" VALUES (?, ?, ?, ?, ?, ?)', ("\u3042", "\u3044", "\u3046", "x", "y", "z"))
                    c.execute(f'INSERT INTO "{tname}" VALUES (?, ?, ?, ?, ?, ?)', ("\u3044", "\u3046", "\u3042", "y", "z", "x"))
                    c.execute(f'INSERT INTO "{tname}" VALUES (?, ?, ?, ?, ?, ?)', ("\u3046", "\u3042", "\u3044", "z", "x", "y"))

                # Non-integer (TEXT) PK twins -> verified_pair via sorted fallback
                for tname in ("v1_txtpk_a", "v1_txtpk_b"):
                    c.execute(f'CREATE TABLE "{tname}" ("k" TEXT PRIMARY KEY, "txt" TEXT)')
                    c.execute(f'INSERT INTO "{tname}" VALUES ("k1", ?)', ("\u3042",))
                    c.execute(f'INSERT INTO "{tname}" VALUES ("k2", ?)', ("\u3044",))

                # Distinct integer PKs with identical non-PK values -> _streaming_pk_tables_equal must return False
                c.execute('CREATE TABLE "v1_pkdiff_a" ("id" INTEGER PRIMARY KEY, "txt" TEXT)')
                c.execute('INSERT INTO "v1_pkdiff_a" VALUES (1, ?)', ("\u3042",))
                c.execute('CREATE TABLE "v1_pkdiff_b" ("id" INTEGER PRIMARY KEY, "txt" TEXT)')
                c.execute('INSERT INTO "v1_pkdiff_b" VALUES (2, ?)', ("\u3042",))
                c.commit()

                self.assertFalse(
                    cfe._streaming_pk_tables_equal(
                        c, "v1_pkdiff_a", ("id", "txt"), ("id",),
                        "v1_pkdiff_b", ("id", "txt"), ("id",),
                    )
                )
            finally:
                c.close()

            limits = ReadLimits()
            disc = cfe.discover_jp_tables(db_path, limits)
            dedup = cfe.deduplicate_jp_tables(db_path, disc, limits)
            by_canon = {g.canonical_table.table_name: g for g in dedup.groups}
            self.assertEqual(by_canon["v1_perm_a"].twin_status, "ambiguous_bucket_peer")
            self.assertEqual(by_canon["v1_perm_b"].twin_status, "ambiguous_bucket_peer")
            self.assertEqual(by_canon["v1_txtpk_a"].twin_status, "verified_pair")
            self.assertEqual(by_canon["v1_txtpk_a"].twin_tables, ("v1_txtpk_a", "v1_txtpk_b"))

    def test_shadowed_rowid_external_merge_sort_spill(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "shadow_rowid.sqlite"
            c = sqlite3.connect(db_path)
            try:
                c.execute('CREATE TABLE "v1_sr" ("_rowid_" TEXT, "rowid" TEXT, "oid" TEXT, "txt" TEXT)')
                for idx in range(5):
                    c.execute(
                        'INSERT INTO "v1_sr" VALUES (?, ?, ?, ?)',
                        (f"r{5 - idx}", "x", "y", f"\u3042_{5 - idx}"),
                    )
                c.commit()
            finally:
                c.close()

            out_dir = tmp / "out"
            with patch.object(cfe, "MAX_IN_MEMORY_SORT_ROWS", 2):
                report = cam.export_cdb_nonstory_texts(
                    db_path, out_dir, export_format="json", export_scope="full_jp"
                )
            self.assertEqual(report["outcome"], "complete")
            rows = json.loads((out_dir / "all_jp.json").read_text(encoding="utf-8"))
            self.assertEqual([r["record_key"] for r in rows], ["row#1", "row#2", "row#3", "row#4", "row#5"])

    def test_virtual_and_shadow_tables_skipped_while_check_ddl_table_exported(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "virtual_shadow.sqlite"
            c = sqlite3.connect(db_path)
            try:
                c.execute(
                    'CREATE TABLE "v1_real" ("id" INTEGER PRIMARY KEY, '
                    '"CREATE VIRTUAL TABLE" TEXT CHECK ("CREATE VIRTUAL TABLE" != \'CREATE VIRTUAL TABLE\'))'
                )
                c.execute('INSERT INTO "v1_real" VALUES (1, ?)', ("\u3042",))
                try:
                    c.execute('CREATE VIRTUAL TABLE "v1_fts" USING fts5(txt)')
                    c.execute('INSERT INTO "v1_fts" VALUES (?)', ("\u3044",))
                    has_fts5 = True
                except sqlite3.OperationalError:
                    has_fts5 = False
                c.commit()
            finally:
                c.close()

            out_dir = tmp / "out"
            report = cam.export_cdb_nonstory_texts(
                db_path, out_dir, export_format="json", export_scope="full_jp"
            )
            self.assertEqual(report["outcome"], "complete")
            cov = json.loads((out_dir / cfe.COVERAGE_FILENAME).read_text(encoding="utf-8"))
            rows = json.loads((out_dir / "all_jp.json").read_text(encoding="utf-8"))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["obfuscated_table"], "v1_real")
            if has_fts5:
                self.assertIn("v1_fts", cov["inventory"]["skipped_virtual_tables"])
                self.assertTrue(
                    any(name.startswith("v1_fts_") for name in cov["inventory"]["skipped_shadow_tables"])
                )

    def test_unique_string_cap_saturation_and_at_least_metric(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "cap.sqlite"
            c = sqlite3.connect(db_path)
            try:
                c.execute('CREATE TABLE "v1_cap" ("id" INTEGER PRIMARY KEY, "txt" TEXT)')
                c.execute('INSERT INTO "v1_cap" VALUES (1, ?)', ("\u3042",))
                c.execute('INSERT INTO "v1_cap" VALUES (2, ?)', ("\u3044",))
                c.execute('INSERT INTO "v1_cap" VALUES (3, ?)', ("\u3042",))
                c.execute('INSERT INTO "v1_cap" VALUES (4, ?)', ("\u3044",))
                c.commit()
            finally:
                c.close()

            out_exact = tmp / "out_exact"
            with patch.object(cfe, "MAX_TRACKED_UNIQUE_STRINGS", 2):
                rep_exact = cam.export_cdb_nonstory_texts(
                    db_path, out_exact, export_format="json", export_scope="full_jp"
                )
            self.assertEqual(rep_exact["outcome"], "complete")
            cov_exact = json.loads((out_exact / cfe.COVERAGE_FILENAME).read_text(encoding="utf-8"))
            self.assertFalse(cov_exact["exported_volume"]["unique_strings_capped"])
            self.assertEqual(cov_exact["exported_volume"]["unique_jp_strings_by_sha256"], 2)
            self.assertEqual(cov_exact["exported_volume"]["unique_jp_strings_at_least"], 2)

            c = sqlite3.connect(db_path)
            try:
                c.execute('INSERT INTO "v1_cap" VALUES (5, ?)', ("\u3046",))
                c.commit()
            finally:
                c.close()

            out_over = tmp / "out_over"
            with patch.object(cfe, "MAX_TRACKED_UNIQUE_STRINGS", 2):
                rep_over = cam.export_cdb_nonstory_texts(
                    db_path, out_over, export_format="json", export_scope="full_jp"
                )
            self.assertEqual(rep_over["outcome"], "complete")
            cov_over = json.loads((out_over / cfe.COVERAGE_FILENAME).read_text(encoding="utf-8"))
            self.assertTrue(cov_over["exported_volume"]["unique_strings_capped"])
            self.assertEqual(cov_over["exported_volume"]["unique_jp_strings_by_sha256"], 2)
            self.assertEqual(cov_over["exported_volume"]["unique_jp_strings_at_least"], 2)

    def test_tier1_subtraction_symmetry_with_distinct_twin_column_names(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "sub_sym.sqlite"
            c = sqlite3.connect(db_path)
            try:
                c.execute('CREATE TABLE "v1_aaa" ("id" INTEGER PRIMARY KEY, "t1_a" TEXT, "res_a" TEXT)')
                c.execute('INSERT INTO "v1_aaa" VALUES (1, ?, ?)', ("\u3042", "\u3044"))
                c.execute('CREATE TABLE "v1_bbb" ("id" INTEGER PRIMARY KEY, "t1_b" TEXT, "res_b" TEXT)')
                c.execute('INSERT INTO "v1_bbb" VALUES (1, ?, ?)', ("\u3042", "\u3044"))
                c.commit()
            finally:
                c.close()

            disc = cfe.discover_jp_tables(
                db_path,
                ReadLimits(),
                excluded_table_columns={"v1_aaa": {"t1_a"}, "v1_bbb": {"t1_b"}},
                tier1_logical_by_phys={"v1_aaa": "logical_tbl", "v1_bbb": "logical_tbl"},
            )
            dedup = cfe.deduplicate_jp_tables(db_path, disc, ReadLimits())
            self.assertEqual(len(dedup.groups), 1)
            grp = dedup.groups[0]
            self.assertEqual(grp.canonical_table.table_name, "v1_aaa")
            self.assertEqual(grp.canonical_table.remaining_jp_cols, ("res_a",))
            self.assertEqual(grp.twin_status, "verified_pair")


if __name__ == "__main__":
    unittest.main()
