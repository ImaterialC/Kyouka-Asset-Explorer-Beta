"""Fast synthetic unit tests for opt-in TypeTree provider, migrations, CLI, worker, and Settings UI."""
from __future__ import annotations

import importlib.util
import io
import json
import os
import sqlite3
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import Mock, patch

import src.typetree_provider as ttp
from src.asset_inventory import (
    INVENTORY_SCHEMA_VERSION,
    AssetInventory,
    UnityObjectRecord,
    UnityTextField,
)
from src.bundle_content_index import (
    INDEX_FORMAT_VERSION,
    BundleContentIndex,
    BundleContentSummary,
)
from src.cli import _build_arg_parser, main as cli_main
from src.config import RuntimeSettings
from src.dataminer import (
    DatamineCallbacks,
    Dataminer,
    _StreamingStagePool,
    _inspect_bundle_content_worker,
)
from src.gui import KyoukaAssetExplorerApp
from src.preset_capabilities import (
    PresetCapabilityKind,
    capability_profile_for_kind,
    sanitize_settings_for_capability,
)
from src.typetree_provider import (
    DISABLED_TYPETREE_PROVIDER,
    TypeTreeProviderError,
    clear_typetree_caches,
    load_typetree_provider,
    preflight_typetree_path,
)
from src.unity_text import (
    TypeTreeAlignmentError,
    has_game_specific_typetree,
    read_monobehaviour_typetree_checked,
)


def _sample_nodes(extra_field: str = "mText") -> list[dict[str, object]]:
    return [
        {"m_Level": 0, "m_Type": "MonoBehaviour", "m_Name": "Base"},
        {"m_Level": 1, "m_Type": "PPtr<GameObject>", "m_Name": "m_GameObject"},
        {"m_Level": 1, "m_Type": "UInt8", "m_Name": "m_Enabled"},
        {"m_Level": 1, "m_Type": "PPtr<MonoScript>", "m_Name": "m_Script"},
        {"m_Level": 1, "m_Type": "string", "m_Name": "m_Name"},
        {"m_Level": 1, "m_Type": "string", "m_Name": extra_field},
    ]


class TypeTreeProviderTests(unittest.TestCase):
    def test_empty_path_returns_disabled_provider_with_empty_fingerprint(self) -> None:
        for val in ("", "   ", None):
            prov = load_typetree_provider(val)
            self.assertEqual(prov, DISABLED_TYPETREE_PROVIDER)
            self.assertFalse(prov.active)
            self.assertEqual(prov.mode, "none")
            self.assertEqual(prov.status, "disabled")
            self.assertEqual(prov.typetree_fingerprint, "")

    def test_json_provider_loads_canonical_formats_and_normalizes_assembly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            json_path = Path(td) / "types.json"
            json_path.write_text(
                json.dumps(
                    {
                        "definitions": [
                            {
                                "assembly": "Assembly-CSharp",
                                "fullname": "Elements.CustomUILabel",
                                "nodes": _sample_nodes("mText"),
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            prov = load_typetree_provider(json_path, strict=True)
            self.assertTrue(prov.active)
            self.assertEqual(prov.mode, "json")
            self.assertEqual(prov.status, "ready")
            self.assertEqual(prov.definition_count, 1)
            self.assertTrue(prov.typetree_fingerprint.startswith("json:"))

            gen = prov.create_generator()
            self.assertIsNotNone(gen)
            assert gen is not None
            # Empty assembly must remain fail-closed.
            self.assertIsNone(gen.get_nodes_up("", "Elements.CustomUILabel"))
            # Lookup works with or without .dll suffix.
            self.assertIsNotNone(gen.get_nodes_up("Assembly-CSharp.dll", "Elements.CustomUILabel"))
            self.assertIsNotNone(gen.get_nodes_up("Assembly-CSharp", "Elements.CustomUILabel"))

    def test_same_stamp_provider_rewrite_refreshes_definitions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "types.json"
            data = json.dumps({"definitions": [{
                "assembly": "Assembly-CSharp", "fullname": "Elements.Label",
                "nodes": _sample_nodes("old"),
            }]}).encode()
            path.write_bytes(data)
            before = load_typetree_provider(path, strict=True)
            self.assertIs(before, load_typetree_provider(path, strict=True))
            stamp = path.stat()
            path.write_bytes(data.replace(b'"old"', b'"new"'))
            os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            after = load_typetree_provider(path, strict=True)
            self.assertNotEqual(before.typetree_fingerprint, after.typetree_fingerprint)
            self.assertEqual(next(iter(after._json_definitions.values()))[-1]["m_Name"], "new")

    def test_json_provider_rejects_duplicate_definitions_and_invalid_nodes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dup_path = Path(td) / "dup.json"
            dup_path.write_text(
                json.dumps(
                    [
                        {
                            "assembly": "Assembly-CSharp.dll",
                            "fullname": "Foo.Bar",
                            "nodes": _sample_nodes("a"),
                        },
                        {
                            "assembly": "Assembly-CSharp",
                            "fullname": "Foo.Bar",
                            "nodes": _sample_nodes("b"),
                        },
                    ]
                ),
                encoding="utf-8",
            )
            with self.assertRaises(TypeTreeProviderError):
                load_typetree_provider(dup_path, strict=True)

            bad_nodes_path = Path(td) / "bad_nodes.json"
            bad_nodes_path.write_text(
                json.dumps(
                    {
                        "assembly": "Assembly-CSharp.dll",
                        "fullname": "Foo.Baz",
                        "nodes": [{"m_Level": 0, "m_Type": "MonoBehaviour"}],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(TypeTreeProviderError):
                load_typetree_provider(bad_nodes_path, strict=True)

            empty_asm_path = Path(td) / "empty_asm.json"
            empty_asm_path.write_text(
                json.dumps(
                    {
                        "assembly": "",
                        "fullname": "Foo.Baz",
                        "nodes": _sample_nodes(),
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(TypeTreeProviderError):
                load_typetree_provider(empty_asm_path, strict=True)

    def test_json_provider_enforces_caps_and_symlink_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            small = root / "ok.json"
            small.write_text(
                json.dumps(
                    {
                        "assembly": "A.dll",
                        "fullname": "T",
                        "nodes": _sample_nodes(),
                    }
                ),
                encoding="utf-8",
            )
            with patch.object(ttp, "MAX_TYPETREE_FILE_BYTES", 10):
                with self.assertRaises(TypeTreeProviderError):
                    load_typetree_provider(small, strict=True)

            with patch.object(ttp, "MAX_TYPETREE_NODES_PER_TYPE", 2):
                with self.assertRaises(TypeTreeProviderError):
                    load_typetree_provider(small, strict=True)

            with patch.object(ttp, "_is_reparse_or_symlink", side_effect=lambda p: p == small):
                prov = load_typetree_provider(small, strict=False)
                self.assertEqual(prov.status, "error")
                self.assertFalse(prov.active)
                self.assertIn("Symlink", prov.error)

    def test_dummydll_unavailable_dependency_reports_truthfully_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dll_dir = Path(td) / "DummyDll"
            dll_dir.mkdir()
            (dll_dir / "Assembly-CSharp.dll").write_bytes(b"MZ-fake-dll")
            sub = dll_dir / "nested"
            sub.mkdir()
            (sub / "Ignored.dll").write_bytes(b"MZ-nested")

            with patch.object(
                ttp,
                "_detect_unitypy_capabilities",
                return_value={
                    "unitypy_installed": True,
                    "unitypy_version": "1.25.0",
                    "fallback_unity_version": "6000.0.58f2",
                    "has_env_typetree_generator": True,
                    "has_typetree_generator_cls": True,
                    "has_get_nodes_up": True,
                    "has_load_dll": True,
                    "has_typetree_node_from_list": True,
                    "has_typetree_generator_api": False,
                },
            ):
                prov = load_typetree_provider(dll_dir, strict=False)
                self.assertEqual(prov.mode, "dummydll")
                self.assertEqual(prov.status, "unavailable_dependency")
                self.assertFalse(prov.active)
                self.assertEqual(prov.file_count, 1)
                self.assertTrue(prov.typetree_fingerprint.startswith("dummydll:"))
                self.assertTrue(prov.warnings)
                self.assertIn("TypeTreeGeneratorAPI", prov.warnings[0])
                self.assertIsNone(prov.create_generator())

    def test_dummydll_loads_non_recursive_dlls_via_per_file_load_dll(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dll_dir = Path(td) / "DummyDll"
            dll_dir.mkdir()
            (dll_dir / "A.dll").write_bytes(b"DLL-A")
            (dll_dir / "B.dll").write_bytes(b"DLL-B")
            nested = dll_dir / "sub"
            nested.mkdir()
            (nested / "C.dll").write_bytes(b"DLL-C")

            loaded_bytes: list[bytes] = []

            class FakeTypeTreeGenerator:
                def __init__(self, unity_version: str) -> None:
                    self.unity_version = unity_version

                def load_dll(self, raw: bytes) -> None:
                    loaded_bytes.append(raw)

                def get_nodes_up(self, assembly: str, fullname: str):
                    if assembly == "A.dll" and fullname == "Ns.Cls":
                        return _sample_nodes("mText")
                    return None

            with (
                patch.object(
                    ttp,
                    "_detect_unitypy_capabilities",
                    return_value={
                        "unitypy_installed": True,
                        "unitypy_version": "1.25.0",
                        "fallback_unity_version": "6000.0.58f2",
                        "has_env_typetree_generator": True,
                        "has_typetree_generator_cls": True,
                        "has_get_nodes_up": True,
                        "has_load_dll": True,
                        "has_typetree_node_from_list": True,
                        "has_typetree_generator_api": True,
                    },
                ),
                patch(
                    "UnityPy.helpers.TypeTreeGenerator.TypeTreeGenerator",
                    FakeTypeTreeGenerator,
                ),
            ):
                prov = load_typetree_provider(dll_dir, strict=False)
                self.assertEqual(prov.status, "ready")
                self.assertTrue(prov.active)
                self.assertEqual(prov.file_count, 2)
                gen = prov.create_generator("2022.3.10f1")
                self.assertIsNotNone(gen)
                self.assertEqual(loaded_bytes, [b"DLL-A", b"DLL-B"])
                self.assertIsNone(gen.get_nodes_up("", "Ns.Cls"))
                self.assertIsNotNone(gen.get_nodes_up("A.dll", "Ns.Cls"))

    def test_dummydll_digest_mutation_rejection_per_dll_isolation_case_lookup_and_reuse(self) -> None:
        clear_typetree_caches()
        with tempfile.TemporaryDirectory() as td:
            dll_dir = Path(td) / "DummyDll"
            dll_dir.mkdir()
            dll_a = dll_dir / "Assembly-CSharp.dll"
            dll_b = dll_dir / "Corrupt.dll"
            dll_a.write_bytes(b"DLL-GOOD-A")
            dll_b.write_bytes(b"DLL-CORRUPT-B")

            load_calls: list[bytes] = []
            init_count = 0

            class SelectiveGenerator:
                def __init__(self, unity_version: str) -> None:
                    nonlocal init_count
                    init_count += 1
                    self.unity_version = unity_version
                    self.queried_assemblies: list[str] = []

                def load_dll(self, raw: bytes) -> None:
                    load_calls.append(raw)
                    if raw == b"DLL-CORRUPT-B":
                        raise RuntimeError("corrupt PE header")

                def get_nodes_up(self, assembly: str, fullname: str):
                    self.queried_assemblies.append(assembly)
                    # Case-sensitive exact assembly name (no .dll suffix or lowercase)
                    if assembly == "Assembly-CSharp" and fullname == "Elements.Label":
                        return _sample_nodes("mText")
                    return None

            caps = {
                "unitypy_installed": True,
                "unitypy_version": "1.25.0",
                "fallback_unity_version": "6000.0.58f2",
                "has_env_typetree_generator": True,
                "has_typetree_generator_cls": True,
                "has_get_nodes_up": True,
                "has_load_dll": True,
                "has_typetree_node_from_list": True,
                "has_typetree_generator_api": True,
            }
            with (
                patch.object(ttp, "_detect_unitypy_capabilities", return_value=caps),
                patch(
                    "UnityPy.helpers.TypeTreeGenerator.TypeTreeGenerator",
                    SelectiveGenerator,
                ),
            ):
                prov = load_typetree_provider(dll_dir, strict=False)
                self.assertEqual(prov.status, "ready")

                # 1) Generator reuse across bundles + per-DLL failure isolation + case-preserving lookup
                env1 = SimpleNamespace(assets=[SimpleNamespace(unity_version="2022.3.10f1")])
                env2 = SimpleNamespace(assets=[SimpleNamespace(unity_version="2022.3.10f1")])
                warnings1: list[str] = []
                gen1 = prov.attach_to_environment(env1, warnings_out=warnings1)
                gen2 = prov.attach_to_environment(env2)
                self.assertIsNotNone(gen1)
                self.assertIs(gen1, gen2)
                self.assertEqual(init_count, 1)
                self.assertEqual(len(load_calls), 2)
                self.assertTrue(any("Corrupt.dll" in w for w in warnings1))

                assert gen1 is not None
                self.assertIsNotNone(gen1.get_nodes_up("Assembly-CSharp.dll", "Elements.Label"))
                self.assertIsNone(gen1.get_nodes_up("assembly-csharp.dll", "Elements.Label"))

                # 2) Digest-mutation rejection on reopen in create_generator()
                dll_a.write_bytes(b"DLL-MUTATED-AFTER-FINGERPRINT")
                with self.assertRaises(TypeTreeProviderError):
                    prov.create_generator("2022.3.10f1")

    def test_preflight_typetree_path_does_zero_reads_and_zero_unitypy_imports(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            json_file = root / "types.json"
            json_file.write_text("NOT_EVEN_READ_BY_PREFLIGHT", encoding="utf-8")
            dll_dir = root / "DummyDll"
            dll_dir.mkdir()
            (dll_dir / "A.dll").write_bytes(b"MZ")

            saved_unitypy = sys.modules.pop("UnityPy", None)
            try:
                with (
                    patch("pathlib.Path.open", side_effect=AssertionError("preflight must not open files")),
                    patch("os.open", side_effect=AssertionError("preflight must not os.open files")),
                    patch.object(
                        importlib.util,
                        "find_spec",
                        side_effect=lambda name: object() if name in {"UnityPy", "TypeTreeGeneratorAPI"} else None,
                    ),
                ):
                    res_json = preflight_typetree_path(json_file)
                    self.assertEqual(res_json.mode, "json")
                    self.assertEqual(res_json.status, "ready")

                    res_dll = preflight_typetree_path(dll_dir)
                    self.assertEqual(res_dll.mode, "dummydll")
                    self.assertEqual(res_dll.status, "ready")

                    self.assertNotIn("UnityPy", sys.modules)
            finally:
                if saved_unitypy is not None:
                    sys.modules["UnityPy"] = saved_unitypy


class UnityTextAlignmentAndNodeCheckTests(unittest.TestCase):
    def test_unitypy_typetreenode_m_children_generic_header_rejected(self) -> None:
        from UnityPy.helpers.TypeTreeNode import TypeTreeNode

        generic_node = TypeTreeNode.from_list(
            [
                {"m_Level": 0, "m_Type": "MonoBehaviour", "m_Name": "Base"},
                {"m_Level": 1, "m_Type": "PPtr<GameObject>", "m_Name": "m_GameObject"},
                {"m_Level": 1, "m_Type": "UInt8", "m_Name": "m_Enabled"},
                {"m_Level": 1, "m_Type": "PPtr<MonoScript>", "m_Name": "m_Script"},
                {"m_Level": 1, "m_Type": "string", "m_Name": "m_Name"},
            ]
        )
        env = SimpleNamespace(
            typetree_generator=SimpleNamespace(get_nodes_up=lambda _a, _f: generic_node)
        )
        obj = SimpleNamespace(serialized_type=SimpleNamespace(node=None))
        self.assertFalse(
            has_game_specific_typetree(
                obj,
                env,
                script_name="Foo",
                script_namespace="",
                script_assembly="Assembly-CSharp.dll",
            )
        )

    def test_generated_monobehaviour_rejects_m_script_misalignment(self) -> None:
        generated_nodes = _sample_nodes("mText")
        env = SimpleNamespace(
            typetree_generator=SimpleNamespace(get_nodes_up=lambda _a, _f: generated_nodes)
        )
        base_data = SimpleNamespace(
            m_GameObject=SimpleNamespace(m_FileID=0, m_PathID=10),
            m_Script=SimpleNamespace(m_FileID=0, m_PathID=99),
            m_Name="LabelObj",
        )
        misaligned_obj = SimpleNamespace(
            serialized_type=SimpleNamespace(node=None),
            read_typetree=lambda nodes=None, check_read=True: {
                "m_GameObject": {"m_FileID": 0, "m_PathID": 10},
                "m_Enabled": 1,
                "m_Script": {"m_FileID": 0, "m_PathID": 12345},
                "m_Name": "LabelObj",
                "mText": "bad",
            },
        )
        with self.assertRaises(TypeTreeAlignmentError):
            read_monobehaviour_typetree_checked(
                misaligned_obj,
                env,
                base_data=base_data,
                script_name="UILabel",
                script_namespace="",
                script_assembly="Assembly-CSharp.dll",
            )


class CacheFreshnessAndMigrationTests(unittest.TestCase):
    def test_asset_inventory_v7_to_v8_single_transaction_migration_and_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "inv.sqlite3"
            bundle_file = Path(td) / "a.unity3d"
            bundle_file.write_bytes(b"bundle-content-v8")

            conn = sqlite3.connect(db_path)
            try:
                conn.executescript(
                    """
                    CREATE TABLE bundles (
                        bundle_id INTEGER PRIMARY KEY,
                        truth_version INTEGER NOT NULL DEFAULT 0,
                        manifest_name TEXT NOT NULL DEFAULT '',
                        raw_path TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        pool_token TEXT NOT NULL DEFAULT '',
                        manifest_content_md5 TEXT NOT NULL DEFAULT '',
                        expected_size INTEGER NOT NULL DEFAULT 0,
                        actual_size INTEGER NOT NULL DEFAULT 0,
                        local_md5 TEXT NOT NULL DEFAULT '',
                        local_sha256 TEXT NOT NULL DEFAULT '',
                        local_path TEXT NOT NULL,
                        indexed_at TEXT NOT NULL,
                        text_scan_version INTEGER NOT NULL DEFAULT 0,
                        text_scan_status TEXT NOT NULL DEFAULT 'complete',
                        text_bounds_profile TEXT NOT NULL DEFAULT 'preview',
                        UNIQUE (truth_version, manifest_name, raw_path, pool_token)
                    );
                    CREATE TABLE unity_objects (
                        object_id INTEGER PRIMARY KEY,
                        bundle_id INTEGER NOT NULL REFERENCES bundles(bundle_id) ON DELETE CASCADE,
                        object_index INTEGER NOT NULL,
                        path_id INTEGER NOT NULL,
                        object_type TEXT NOT NULL,
                        object_name TEXT NOT NULL DEFAULT '',
                        container TEXT NOT NULL DEFAULT '',
                        name_error TEXT NOT NULL DEFAULT '',
                        script_name TEXT NOT NULL DEFAULT '',
                        script_namespace TEXT NOT NULL DEFAULT '',
                        script_assembly TEXT NOT NULL DEFAULT '',
                        content_parser TEXT NOT NULL DEFAULT '',
                        content_parse_status TEXT NOT NULL DEFAULT '',
                        content_parse_error TEXT NOT NULL DEFAULT '',
                        text_truncated INTEGER NOT NULL DEFAULT 0,
                        text_truncation_reason TEXT NOT NULL DEFAULT '',
                        payload_kind TEXT NOT NULL DEFAULT '',
                        UNIQUE (bundle_id, object_index)
                    );
                    CREATE TABLE unity_object_texts (
                        text_id INTEGER PRIMARY KEY,
                        object_id INTEGER NOT NULL REFERENCES unity_objects(object_id) ON DELETE CASCADE,
                        field_path TEXT NOT NULL,
                        source_text TEXT NOT NULL,
                        UNIQUE (object_id, field_path, source_text)
                    );
                    INSERT INTO bundles (
                        bundle_id, truth_version, manifest_name, raw_path, original_name,
                        pool_token, expected_size, local_path, indexed_at, text_scan_version
                    ) VALUES (
                        1, 100, 'm', 'a/a.unity3d', 'a.unity3d', 'tok', 17, 'a.unity3d', '2026-01-01T00:00:00+00:00', 3
                    );
                    PRAGMA user_version = 7;
                    """
                )
                conn.commit()
            finally:
                conn.close()

            inv = AssetInventory(db_path)
            check = sqlite3.connect(db_path)
            try:
                self.assertEqual(
                    check.execute("PRAGMA user_version").fetchone()[0],
                    INVENTORY_SCHEMA_VERSION,
                )
                cols = {r[1] for r in check.execute("PRAGMA table_info(bundles)")}
                self.assertIn("typetree_fingerprint", cols)
            finally:
                check.close()

            # Migrated v7 row has empty fingerprint: matches disabled (''), misses active provider.
            self.assertTrue(
                inv.has_current_text_scan(
                    truth_version=100,
                    manifest_name="m",
                    raw_path="a/a.unity3d",
                    pool_token="tok",
                    expected_size=17,
                    typetree_fingerprint="",
                )
            )
            self.assertFalse(
                inv.has_current_text_scan(
                    truth_version=100,
                    manifest_name="m",
                    raw_path="a/a.unity3d",
                    pool_token="tok",
                    expected_size=17,
                    typetree_fingerprint="json:abc",
                )
            )

            # Indexing with fp1 invalidates when changed to fp2 or cleared to ''.
            inv.index_bundle(
                truth_version=100,
                manifest_name="m",
                raw_path="a/a.unity3d",
                original_name="a.unity3d",
                pool_token="tok",
                expected_size=17,
                local_path=bundle_file,
                objects=[
                    UnityObjectRecord(
                        path_id=1,
                        object_type="TextAsset",
                        object_name="t",
                        japanese_texts=(UnityTextField("m_Script", "\u30c6\u30b9\u30c8"),),
                    )
                ],
                typetree_fingerprint="json:fp1",
            )
            self.assertTrue(
                inv.has_current_text_scan(
                    truth_version=100,
                    manifest_name="m",
                    raw_path="a/a.unity3d",
                    pool_token="tok",
                    expected_size=17,
                    typetree_fingerprint="json:fp1",
                )
            )
            self.assertFalse(
                inv.has_current_text_scan(
                    truth_version=100,
                    manifest_name="m",
                    raw_path="a/a.unity3d",
                    pool_token="tok",
                    expected_size=17,
                    typetree_fingerprint="json:fp2",
                )
            )
            self.assertFalse(
                inv.has_current_text_scan(
                    truth_version=100,
                    manifest_name="m",
                    raw_path="a/a.unity3d",
                    pool_token="tok",
                    expected_size=17,
                    typetree_fingerprint="",
                )
            )

    def test_bundle_content_index_v5_invalidation_and_fingerprint_scoping(self) -> None:
        self.assertEqual(INDEX_FORMAT_VERSION, 6)
        with tempfile.TemporaryDirectory() as td:
            idx_path = Path(td) / ".kyouka_bundle_index.json"
            idx_path.write_text(
                json.dumps(
                    {
                        "format_version": 5,
                        "bundles": {
                            "sha:p|path:a/x.unity3d|manifest-md5:" + "a" * 32: {
                                "hash": "p",
                                "size": 100,
                                "path": "a/x.unity3d",
                                "name": "x.unity3d",
                                "manifest_content_md5": "a" * 32,
                                "local_sha256": "",
                                "content": {"image_assets": 1, "scan_status": "complete"},
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            idx = BundleContentIndex(idx_path)
            self.assertEqual(idx.indexed_bundles, 0)

            summary = BundleContentSummary(text_assets=1, scan_status="complete")
            idx.store(
                "p",
                100,
                "a/x.unity3d",
                "x.unity3d",
                summary,
                manifest_content_md5="a" * 32,
                typetree_fingerprint="json:fp1",
            )
            reloaded = BundleContentIndex(idx_path)
            self.assertIsNotNone(
                reloaded.lookup(
                    "p",
                    100,
                    "a/x.unity3d",
                    manifest_content_md5="a" * 32,
                    typetree_fingerprint="json:fp1",
                )
            )
            self.assertIsNone(
                reloaded.lookup(
                    "p",
                    100,
                    "a/x.unity3d",
                    manifest_content_md5="a" * 32,
                    typetree_fingerprint="json:fp2",
                )
            )
            self.assertIsNone(
                reloaded.lookup(
                    "p",
                    100,
                    "a/x.unity3d",
                    manifest_content_md5="a" * 32,
                    typetree_fingerprint="",
                )
            )


class ConfigWorkerCliAndSettingsUiTests(unittest.TestCase):
    def test_config_sanitizes_and_persists_typetree_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "kyouka_config.json"
            s = RuntimeSettings(typetree_path="D:/schemas/types.json")
            s.save(cfg_path)
            loaded = RuntimeSettings.load(cfg_path)
            self.assertEqual(loaded.typetree_path, "D:/schemas/types.json")

            cfg_path.write_text(
                json.dumps({"typetree_path": 12345, "download_mode": "skip"}),
                encoding="utf-8",
            )
            sanitized = RuntimeSettings.load(cfg_path)
            self.assertEqual(sanitized.typetree_path, "")

    def test_inspect_worker_legacy_7_tuple_and_8_tuple_plus_pool_registration(self) -> None:
        observed: list[object] = []

        def fake_inspect(self, *, typetree_path=None, cancel_event=None):
            observed.append(typetree_path)
            return BundleContentSummary(text_assets=1), []

        with patch("src.asset_bundle.AssetBundle.inspect_bundle_details", fake_inspect):
            _inspect_bundle_content_worker(("a.unity3d", ".", "a/a.unity3d", "h", 10, "m", 100))
            _inspect_bundle_content_worker(
                ("a.unity3d", ".", "a/a.unity3d", "h", 10, "m", 100, "C:/tt.json")
            )
        self.assertEqual(observed, ["", "C:/tt.json"])

        submitted_calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
        pool = _StreamingStagePool(
            _inspect_bundle_content_worker,
            max_workers=1,
            pass_cancel_event=True,
        )
        fake_executor = SimpleNamespace(
            submit=lambda *args, **kwargs: submitted_calls.append((args, kwargs)) or SimpleNamespace()
        )
        pool._pool = fake_executor
        pool.submit(("a.unity3d", ".", "a/a.unity3d", "h", 10, "m", 100, ""))
        self.assertEqual(len(submitted_calls), 1)
        args, kwargs = submitted_calls[0]
        self.assertEqual(args[0].__name__, "_run_thread_convert_worker")
        self.assertIs(kwargs.get("acquire_unitypy_lock"), True)

    def test_cli_accepts_typetree_path_for_allowed_modes_and_rejects_others(self) -> None:
        parser = _build_arg_parser()
        parsed = parser.parse_args(
            ["--validate-sample", "a.unity3d", "--typetree-path", "tt.json"]
        )
        self.assertEqual(parsed.typetree_path, "tt.json")

        with patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit):
            cli_main(["--explain", "storydata_1001", "--typetree-path", "tt.json"])

    def test_settings_save_clear_reset_and_explorer_preservation_headless(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root_dir = Path(td)
            json_tt = root_dir / "types.json"
            json_tt.write_text(
                json.dumps(
                    {
                        "assembly": "Assembly-CSharp.dll",
                        "fullname": "Elements.CustomUILabel",
                        "nodes": _sample_nodes("mText"),
                    }
                ),
                encoding="utf-8",
            )
            cfg_file = root_dir / "kyouka_config.json"

            class FakeVar:
                def __init__(self, value: object) -> None:
                    self._value = value

                def get(self) -> object:
                    return self._value

                def set(self, value: object) -> None:
                    self._value = value

            app = object.__new__(KyoukaAssetExplorerApp)
            app.settings = RuntimeSettings(output_dir=str(root_dir))
            app._auto_detected_codec_paths = {}
            app._dm_lock = __import__("threading").Lock()
            app._dm = None
            app._startup_truth_version = None
            app._append_log = Mock()
            app._clear_raw_consent = Mock()
            app._sync_truth_version_label = Mock()
            app._invalidate_download_preview = Mock()
            app._render_download_workspace = Mock()
            app._invalidate_explorer_alias_cache = Mock()
            app._refresh_tool_badges = Mock()
            app._refresh_master_db_status = Mock()
            app._sync_settings_to_widgets = Mock()
            app._explorer_tab_widgets = SimpleNamespace(reset_tree=Mock())
            app._last_preview = object()
            app._last_preview_key = ("old",)

            app.set_output_dir = FakeVar(str(root_dir))
            app.set_vgm_path = FakeVar("")
            app.set_usm_path = FakeVar("")
            app.set_typetree_path = FakeVar(str(json_tt))
            app.set_workers = FakeVar(4)
            app.set_convert_workers = FakeVar(1)
            app.set_conn_timeout = FakeVar(15)
            app.set_read_timeout = FakeVar(45)
            app.set_retries = FakeVar(4)
            app.set_conv_timeout = FakeVar(180)
            app.set_version = FakeVar("auto")
            app.set_master_db_source = FakeVar("Official Direct CDN (0003.cdb)")
            app.set_master_db_custom_url = FakeVar("")
            app.set_mode = FakeVar("skip")
            app.set_img_fmt = FakeVar(".png")
            app.set_enable_conv = FakeVar(False)
            app.set_conv_img = FakeVar(True)
            app.set_conv_story = FakeVar(True)
            app.set_conv_text = FakeVar(True)
            app.set_conv_spine = FakeVar(False)
            app.set_conv_audio = FakeVar(False)
            app.set_conv_video = FakeVar(False)
            app.set_minimize_to_tray_on_close = FakeVar(False)
            app.set_bring_to_front_on_finish = FakeVar(False)

            with (
                patch("src.config.SETTINGS_PATH", cfg_file),
                patch("src.gui.SETTINGS_PATH", cfg_file),
                patch("src.gui.messagebox.showinfo"),
                patch("src.gui.DatabaseUpdater.for_settings"),
                patch("src.gui.preflight_typetree_path", wraps=preflight_typetree_path) as mock_preflight,
            ):
                KyoukaAssetExplorerApp._save_settings_from_tab(app)
                mock_preflight.assert_called_once()
                self.assertEqual(app.settings.typetree_path, str(json_tt))
                self.assertEqual(RuntimeSettings.load(cfg_file).typetree_path, str(json_tt))
                app._invalidate_download_preview.assert_called_once()
                app._render_download_workspace.assert_called_once()
                # Changing typetree_path must NOT wipe the loaded CDN Explorer tree.
                app._explorer_tab_widgets.reset_tree.assert_not_called()

                # Reset to Defaults clears typetree_path and invalidates preview without wiping Explorer when output_dir/version unchanged.
                app._invalidate_download_preview.reset_mock()
                app._render_download_workspace.reset_mock()
                app.settings = RuntimeSettings(output_dir=str(RuntimeSettings().resolve_output_dir()), typetree_path=str(json_tt))
                KyoukaAssetExplorerApp._reset_settings_to_default(app)
                self.assertEqual(app.settings.typetree_path, "")
                app._invalidate_download_preview.assert_called_once()
                app._render_download_workspace.assert_called_once()
                app._explorer_tab_widgets.reset_tree.assert_not_called()

            # Capability sanitization clears typetree_path for CDB, SOUND, MOVIE.
            for kind in (PresetCapabilityKind.CDB, PresetCapabilityKind.SOUND, PresetCapabilityKind.MOVIE):
                sanitized = sanitize_settings_for_capability(
                    RuntimeSettings(typetree_path=str(json_tt)),
                    capability_profile_for_kind(kind),
                )
                self.assertEqual(sanitized.typetree_path, "")

    def test_dataminer_lazy_provider_gating_skips_typetree_when_all_or_media_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root_dir = Path(td)
            settings = RuntimeSettings(
                output_dir=str(root_dir),
                asset_content_profile="all",
                typetree_path=str(root_dir / "types.json"),
            )
            dm = Dataminer(settings=settings, version=100)
            with (
                patch("src.dataminer.load_typetree_provider", side_effect=AssertionError("must stay lazy")) as mock_load,
                patch.object(Dataminer, "get_manifests", return_value=[]),
            ):
                preview = dm.preview_targets(manifest_filter="manifest_assetmanifest", settings=settings)
                self.assertEqual(preview.total_files, 0)
                mock_load.assert_not_called()

                summary = dm._run_pipeline(
                    bundles=[],
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=1,
                    callbacks=DatamineCallbacks(),
                )
                self.assertEqual(summary.total_targets, 0)
                mock_load.assert_not_called()

    def test_settings_ui_typetree_row_tooltips_save_clear_and_980x680_scaling_2(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root_dir = Path(td)
            json_tt = root_dir / "types.json"
            json_tt.write_text(
                json.dumps(
                    {
                        "assembly": "Assembly-CSharp.dll",
                        "fullname": "Elements.CustomUILabel",
                        "nodes": _sample_nodes("mText"),
                    }
                ),
                encoding="utf-8",
            )
            cfg_file = root_dir / "kyouka_config.json"

            try:
                root = tk.Tk()
            except tk.TclError as exc:
                self.skipTest(f"Tk unavailable on headless host: {exc}")
                return
            original_scaling = root.tk.call("tk", "scaling")
            try:
                root.tk.call("tk", "scaling", 2.0)
                root.geometry("980x680+9000+9000")
                app = object.__new__(KyoukaAssetExplorerApp)
                app.root = root
                app.settings = RuntimeSettings(output_dir=str(root_dir))
                app._explicit_widget_tooltips = {}
                app._settings_tab_widgets = []
                app._register_widget_tooltip = lambda w, t: app._explicit_widget_tooltips.setdefault(w, t)
                app._append_log = Mock()
                app._busy = False
                app._dm_lock = __import__("threading").Lock()
                app._dm = None
                app._startup_truth_version = None
                app._clear_raw_consent = Mock()
                app._sync_truth_version_label = Mock()
                app._invalidate_download_preview = Mock()
                app._render_download_workspace = Mock()
                app._invalidate_explorer_alias_cache = Mock()
                app._refresh_tool_badges = Mock()
                app._refresh_master_db_status = Mock()
                app._refresh_cdb_default_path_hints = Mock()
                app._update_download_action_summary = Mock()
                app._update_quick_conv_state = Mock()
                app.asset_content_profile_var = SimpleNamespace(set=lambda _v: None)
                app.skip_unindexed_content_var = SimpleNamespace(set=lambda _v: None)
                app.quick_mode_combo = SimpleNamespace(current=lambda _v: None)
                app.quick_enable_conv_var = SimpleNamespace(set=lambda _v: None)
                app.quick_conv_img = SimpleNamespace(set=lambda _v: None)
                app.quick_conv_story = SimpleNamespace(set=lambda _v: None)
                app.quick_conv_text = SimpleNamespace(set=lambda _v: None)
                app.quick_conv_spine = SimpleNamespace(set=lambda _v: None)
                app.quick_conv_audio = SimpleNamespace(set=lambda _v: None)
                app.quick_conv_video = SimpleNamespace(set=lambda _v: None)

                app.notebook = ttk.Notebook(root)
                app.notebook.pack(fill="both", expand=True)
                KyoukaAssetExplorerApp._build_tab_settings(app)
                root.update()

                self.assertEqual(app.typetree_label.cget("text"), "TypeTree / DummyDll:")
                for widget in (
                    app.typetree_label,
                    app.set_typetree_entry,
                    app.btn_browse_typetree_file,
                    app.btn_browse_typetree_folder,
                    app.btn_clear_typetree,
                ):
                    self.assertIn(widget, app._explicit_widget_tooltips)
                    self.assertTrue(app._explicit_widget_tooltips[widget])
                    self.assertIn(widget, app._settings_tab_widgets)
                    self.assertNotIn("v1.0.120", app._explicit_widget_tooltips[widget])

                # Fit check inside 980x680 at tk scaling 2.0 (both typetree buttons and Save button)
                clear_right = (
                    app.btn_clear_typetree.winfo_rootx()
                    - root.winfo_rootx()
                    + app.btn_clear_typetree.winfo_width()
                )
                clear_bottom = (
                    app.btn_clear_typetree.winfo_rooty()
                    - root.winfo_rooty()
                    + app.btn_clear_typetree.winfo_height()
                )
                save_bottom = (
                    app.btn_save_settings.winfo_rooty()
                    - root.winfo_rooty()
                    + app.btn_save_settings.winfo_height()
                )
                self.assertLessEqual(clear_right, 980)
                self.assertLessEqual(clear_bottom, 680)
                self.assertLessEqual(save_bottom, 680)

                with patch("src.gui.filedialog.askopenfilename", return_value=str(json_tt)):
                    KyoukaAssetExplorerApp._browse_typetree_file(app)
                self.assertEqual(app.set_typetree_path.get(), str(json_tt))

                with (
                    patch("src.config.SETTINGS_PATH", cfg_file),
                    patch("src.gui.SETTINGS_PATH", cfg_file),
                    patch("src.gui.messagebox.showinfo"),
                    patch("src.gui.DatabaseUpdater.for_settings"),
                ):
                    KyoukaAssetExplorerApp._save_settings_from_tab(app)
                self.assertEqual(app.settings.typetree_path, str(json_tt))
                self.assertEqual(RuntimeSettings.load(cfg_file).typetree_path, str(json_tt))

                KyoukaAssetExplorerApp._clear_typetree_path(app)
                self.assertEqual(app.set_typetree_path.get(), "")
            finally:
                try:
                    root.tk.call("tk", "scaling", original_scaling)
                except tk.TclError:
                    pass
                root.destroy()


if __name__ == "__main__":
    unittest.main()
