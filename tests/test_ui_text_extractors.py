"""Fast synthetic unit tests for UI prefab text component extraction (.uitext.json)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import src.monobehaviour_extractors as mbe
from src.config import RuntimeSettings
from src.monobehaviour_extractors import (
    MAX_UITEXT_HIERARCHY_DEPTH,
    UITEXT_SCHEMA_VERSION,
    UnityHierarchyResolver,
    classify_ui_text_component,
    extract_monobehaviour_structures,
    extract_ui_component_texts,
)
from src.parser_lab import run_parser_lab
from src.unity_text_export import export_unity_bundle_texts


def _pptr(path_id: int, file_id: int = 0) -> SimpleNamespace:
    return SimpleNamespace(m_FileID=file_id, m_PathID=path_id)


def _make_script(name: str, namespace: str = "", assembly: str = "Assembly-CSharp.dll"):
    script = SimpleNamespace(
        m_ClassName=name,
        m_Namespace=namespace,
        m_AssemblyName=assembly,
    )
    return SimpleNamespace(
        m_FileID=0,
        m_PathID=5000,
        deref_parse_as_object=lambda: script,
    )


def _make_go(sf_name: str, path_id: int, name: str, tf_path_id: int | None = None):
    data = SimpleNamespace(
        m_Name=name,
        m_Transform=_pptr(tf_path_id) if tf_path_id else None,
        m_Component=[],
    )
    return SimpleNamespace(
        type=SimpleNamespace(name="GameObject"),
        assets_file=SimpleNamespace(name=sf_name),
        path_id=path_id,
        container="",
        read=lambda: data,
    )


def _make_tf(sf_name: str, path_id: int, go_path_id: int, father_tf_id: int = 0):
    data = SimpleNamespace(
        m_GameObject=_pptr(go_path_id),
        m_Father=_pptr(father_tf_id),
    )
    return SimpleNamespace(
        type=SimpleNamespace(name="RectTransform"),
        assets_file=SimpleNamespace(name=sf_name),
        path_id=path_id,
        container="",
        read=lambda: data,
    )


def _make_mb(
    sf_name: str,
    path_id: int,
    *,
    script_name: str,
    script_namespace: str = "",
    script_assembly: str = "Assembly-CSharp.dll",
    go_path_id: int = 0,
    tree: dict[str, object] | None = None,
    has_embedded_tree: bool = True,
):
    script_ref = _make_script(script_name, script_namespace, script_assembly)
    go_ref = _pptr(go_path_id) if go_path_id else _pptr(0)
    header = SimpleNamespace(
        m_Name=str((tree or {}).get("m_Name", "")),
        m_GameObject=go_ref,
        m_Script=script_ref,
    )
    nodes = (
        [
            {"m_Level": 0, "m_Type": "MonoBehaviour", "m_Name": "Base"},
            {"m_Level": 1, "m_Type": "PPtr<GameObject>", "m_Name": "m_GameObject"},
            {"m_Level": 1, "m_Type": "UInt8", "m_Name": "m_Enabled"},
            {"m_Level": 1, "m_Type": "PPtr<MonoScript>", "m_Name": "m_Script"},
            {"m_Level": 1, "m_Type": "string", "m_Name": "m_Name"},
            {"m_Level": 1, "m_Type": "string", "m_Name": "custom"},
        ]
        if has_embedded_tree
        else None
    )
    full_tree = {
        "m_GameObject": {"m_FileID": 0, "m_PathID": go_path_id},
        "m_Enabled": 1,
        "m_Script": {"m_FileID": 0, "m_PathID": 5000},
        "m_Name": str((tree or {}).get("m_Name", "")),
        **(tree or {}),
    }
    return SimpleNamespace(
        type=SimpleNamespace(name="MonoBehaviour"),
        assets_file=SimpleNamespace(name=sf_name),
        path_id=path_id,
        container="",
        serialized_type=SimpleNamespace(node=nodes),
        parse_monobehaviour_head=lambda: header,
        read=lambda check_read=False: header,
        read_typetree=lambda nodes=None, check_read=True: full_tree,
    )


class UiTextClassifierAndExtractorTests(unittest.TestCase):
    def test_supported_components_and_unknown_rejection(self) -> None:
        expected = [
            ("UILabel", "", "UILabel"),
            ("CustomUILabel", "Elements", "CustomUILabel"),
            ("UIInput", "", "UIInput"),
            ("TextMeshPro", "TMPro", "TextMeshPro"),
            ("TextMeshProUGUI", "TMPro", "TextMeshProUGUI"),
            ("TMP_Text", "TMPro", "TMP_Text"),
            ("TMP_InputField", "TMPro", "TMP_InputField"),
            ("Text", "UnityEngine.UI", "UnityEngine.UI.Text"),
            ("InputField", "UnityEngine.UI", "UnityEngine.UI.InputField"),
            ("Dropdown", "UnityEngine.UI", "UnityEngine.UI.Dropdown"),
        ]
        for sname, sns, canon in expected:
            self.assertEqual(classify_ui_text_component(sname, sns), canon)

        # Bare "Text" without UnityEngine.UI namespace must NOT match.
        self.assertIsNone(classify_ui_text_component("Text", ""))
        self.assertIsNone(classify_ui_text_component("UnknownDialogueData", "Elements"))

    def test_extract_ui_component_texts_all_variants(self) -> None:
        self.assertEqual(
            extract_ui_component_texts("UILabel", {"mText": "\u958b\u59cb"}).fields,
            (("mText", "\u958b\u59cb"),),
        )
        self.assertEqual(
            extract_ui_component_texts(
                "UIInput", {"mValue": "\u5165\u529b", "mDefaultText": "\u540d\u524d"}
            ).fields,
            (("mValue", "\u5165\u529b"), ("mDefaultText", "\u540d\u524d")),
        )
        self.assertEqual(
            extract_ui_component_texts("TextMeshProUGUI", {"m_text": "\u6c7a\u5b9a"}).fields,
            (("m_text", "\u6c7a\u5b9a"),),
        )
        self.assertEqual(
            extract_ui_component_texts("TMP_InputField", {"m_Text": "\u691c\u7d22"}).fields,
            (("m_Text", "\u691c\u7d22"),),
        )
        self.assertEqual(
            extract_ui_component_texts(
                "UnityEngine.UI.Dropdown",
                {"m_Options": {"m_Options": [{"m_Text": "\u9078\u629e\u80a2A"}, {"m_Text": "\u9078\u629e\u80a2B"}]}},
            ).fields,
            (
                ("m_Options.m_Options[0].m_Text", "\u9078\u629e\u80a2A"),
                ("m_Options.m_Options[1].m_Text", "\u9078\u629e\u80a2B"),
            ),
        )


class UnityHierarchyResolverTests(unittest.TestCase):
    def test_serialized_file_scoping_cycle_safety_and_depth_cap_64(self) -> None:
        # Same path_id=10 in CAB-A vs CAB-B must stay strictly isolated.
        objs = [
            _make_go("CAB-A", 10, "RootA", 100),
            _make_tf("CAB-A", 100, 10, 0),
            _make_go("CAB-A", 20, "ChildA", 200),
            _make_tf("CAB-A", 200, 20, 100),
            _make_go("CAB-B", 10, "RootB", 100),
            _make_tf("CAB-B", 100, 10, 0),
        ]
        resolver = UnityHierarchyResolver(objs)
        res_a = resolver.resolve_component_hierarchy("CAB-A", SimpleNamespace(m_GameObject=_pptr(20)))
        self.assertEqual(res_a.path, "RootA/ChildA")
        res_b = resolver.resolve_component_hierarchy("CAB-B", SimpleNamespace(m_GameObject=_pptr(10)))
        self.assertEqual(res_b.path, "RootB")

        # Cycle detection: 1 -> 2 -> 1
        cycle_objs = [
            _make_go("CAB-C", 1, "Node1", 11),
            _make_tf("CAB-C", 11, 1, 12),
            _make_go("CAB-C", 2, "Node2", 12),
            _make_tf("CAB-C", 12, 2, 11),
        ]
        cycle_res = UnityHierarchyResolver(cycle_objs).resolve_component_hierarchy(
            "CAB-C", SimpleNamespace(m_GameObject=_pptr(1))
        )
        self.assertTrue(cycle_res.cycle_detected)
        self.assertEqual(cycle_res.path, "Node2/Node1")

        # Depth cap 64 on a 70-node chain
        deep_objs = []
        for idx in range(1, 71):
            father = (1000 + idx - 1) if idx > 1 else 0
            deep_objs.append(_make_go("CAB-D", idx, f"N{idx}", 1000 + idx))
            deep_objs.append(_make_tf("CAB-D", 1000 + idx, idx, father))
        deep_res = UnityHierarchyResolver(deep_objs).resolve_component_hierarchy(
            "CAB-D", SimpleNamespace(m_GameObject=_pptr(70))
        )
        self.assertTrue(deep_res.depth_truncated)
        self.assertEqual(len(deep_res.path.split("/")), MAX_UITEXT_HIERARCHY_DEPTH)


class UiTextExtractionAndExportWiringTests(unittest.TestCase):
    def _build_prefab_objects(self):
        return [
            _make_go("CAB-UI", 1, "DialogRoot", 101),
            _make_tf("CAB-UI", 101, 1, 0),
            _make_go("CAB-UI", 2, "OkBtn", 102),
            _make_tf("CAB-UI", 102, 2, 101),
            _make_go("CAB-UI", 3, "Label", 103),
            _make_tf("CAB-UI", 103, 3, 102),
            _make_go("CAB-UI", 4, "CancelBtn", 104),
            _make_tf("CAB-UI", 104, 4, 101),
            _make_go("CAB-UI", 5, "Label", 105),
            _make_tf("CAB-UI", 105, 5, 104),
            _make_mb(
                "CAB-UI",
                201,
                script_name="CustomUILabel",
                script_namespace="Elements",
                go_path_id=3,
                tree={"m_Name": "Label", "mText": "\u306f\u3044"},
            ),
            _make_mb(
                "CAB-UI",
                202,
                script_name="TextMeshProUGUI",
                script_namespace="TMPro",
                go_path_id=5,
                tree={"m_Name": "Label", "m_text": "\u3044\u3044\u3048"},
            ),
            # Unknown JP-bearing MonoBehaviour must remain generic, NOT .uitext.json
            _make_mb(
                "CAB-UI",
                203,
                script_name="CustomDialogueHolder",
                script_namespace="Elements",
                go_path_id=1,
                tree={"m_Name": "Holder", "customTitle": "\u672a\u77e5\u30b9\u30af\u30ea\u30d7\u30c8"},
            ),
        ]

    def test_extract_monobehaviour_structures_emits_uitext_json_v1_with_full_path_identity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_root = Path(td)
            bundle_path = out_root / "prefab_dialog.unity3d"
            bundle_path.write_bytes(b"fake-bundle")
            env = SimpleNamespace(objects=self._build_prefab_objects())
            settings = RuntimeSettings(
                output_dir=str(out_root),
                enable_convert=True,
                convert_text=True,
            )
            extracted, skipped, errors = extract_monobehaviour_structures(
                env=env,
                bundle_name="prefab_dialog.unity3d",
                bundle_path=bundle_path,
                bundle_raw_path="a/prefab_dialog.unity3d",
                base_dir=out_root,
                settings=settings,
            )
            self.assertEqual(errors, [])
            self.assertEqual(skipped, 0)
            self.assertEqual(extracted, 1)

            uitext_file = out_root / "DialogRoot.uitext.json"
            self.assertTrue(uitext_file.is_file())
            data = json.loads(uitext_file.read_text(encoding="utf-8"))
            self.assertEqual(data["schema_version"], UITEXT_SCHEMA_VERSION)
            self.assertEqual(data["record_count"], 2)
            paths = {rec["hierarchy_path"]: rec for rec in data["records"]}
            self.assertIn("DialogRoot/OkBtn/Label", paths)
            self.assertIn("DialogRoot/CancelBtn/Label", paths)
            self.assertEqual(paths["DialogRoot/OkBtn/Label"]["text"], "\u306f\u3044")
            self.assertEqual(paths["DialogRoot/CancelBtn/Label"]["text"], "\u3044\u3044\u3048")
            self.assertNotEqual(
                paths["DialogRoot/OkBtn/Label"]["identity"],
                paths["DialogRoot/CancelBtn/Label"]["identity"],
            )

    def test_export_unity_bundle_texts_and_parser_lab_wire_uitext_and_keep_unknown_generic(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "sample_ui.unity3d"
            bundle_path.write_bytes(b"UnityFS-fake")
            export_dir = root / "out_export"

            fake_unitypy = SimpleNamespace(
                __version__="1.25.0",
                load=lambda _p: SimpleNamespace(
                    version="2022.3.10f1",
                    files={"CAB-UI": object()},
                    objects=self._build_prefab_objects(),
                ),
            )
            with (
                patch("src.unity_text_export._get_unitypy", return_value=fake_unitypy),
                patch("src.parser_lab._get_unitypy", return_value=fake_unitypy),
            ):
                cov = export_unity_bundle_texts(
                    bundle_path,
                    export_dir,
                    export_format="json",
                )
                self.assertEqual(cov["outcome"], "complete")
                self.assertEqual(cov["category_counts"]["uitext"], 2)
                self.assertEqual(cov["category_counts"]["monobehaviour"], 1)
                exported_rows = json.loads(
                    (export_dir / "unity_jp_text.json").read_text(encoding="utf-8")
                )
                ui_rows = [r for r in exported_rows if r["source_table"] == "unity_uitext"]
                self.assertEqual(len(ui_rows), 2)
                self.assertEqual(
                    {r["field_path"] for r in ui_rows},
                    {"DialogRoot/OkBtn/Label::mText", "DialogRoot/CancelBtn/Label::m_text"},
                )

                lab_report = run_parser_lab(bundle_path)
                self.assertEqual(lab_report.outcome, "complete")
                self.assertEqual(lab_report.ui_text_component_count, 2)
                self.assertEqual(
                    {item["hierarchy_path"] for item in lab_report.ui_text_components},
                    {"DialogRoot/OkBtn/Label", "DialogRoot/CancelBtn/Label"},
                )
                self.assertEqual(lab_report.japanese_text_field_count, 3)

    def test_default_mode_stripped_uilabel_skips_silently_without_warnings_or_veto(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_root = Path(td)
            bundle_path = out_root / "stripped_ui.unity3d"
            bundle_path.write_bytes(b"fake-bundle")
            stripped_label = _make_mb(
                "CAB-UI",
                201,
                script_name="UILabel",
                script_namespace="",
                go_path_id=0,
                tree={"m_Name": "Label", "mText": "\u306f\u3044"},
                has_embedded_tree=False,
            )
            env = SimpleNamespace(objects=[stripped_label], typetree_generator=None)
            settings = RuntimeSettings(
                output_dir=str(out_root),
                enable_convert=True,
                convert_text=True,
            )
            logs: list[tuple[str, str]] = []
            with patch("src.monobehaviour_extractors.veto_cleanup") as mock_veto:
                extracted, skipped, errors = extract_monobehaviour_structures(
                    env=env,
                    bundle_name="stripped_ui.unity3d",
                    bundle_path=bundle_path,
                    bundle_raw_path="a/stripped_ui.unity3d",
                    base_dir=out_root,
                    settings=settings,
                    on_log=lambda lvl, msg: logs.append((lvl, msg)),
                )
            self.assertEqual((extracted, skipped, errors), (0, 0, []))
            self.assertEqual([item for item in logs if item[0] == "warn"], [])
            mock_veto.assert_not_called()

    def test_unattached_ui_components_stay_separate_and_negative_path_id_sorts_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_root = Path(td)
            bundle_path = out_root / "unattached_ui.unity3d"
            bundle_path.write_bytes(b"fake-bundle")
            objs = [
                _make_go("CAB-UI", 1, "AttachedRoot", 101),
                _make_tf("CAB-UI", 101, 1, 0),
                _make_mb(
                    "CAB-UI",
                    10,
                    script_name="UILabel",
                    go_path_id=1,
                    tree={"m_Name": "AttachedLabel", "mText": "\u6dfb\u4ed8"},
                ),
                _make_mb(
                    "CAB-UI",
                    -1,
                    script_name="UILabel",
                    go_path_id=0,
                    tree={"m_Name": "LooseAlpha", "mText": "\u5358\u4f53A"},
                ),
                _make_mb(
                    "CAB-UI",
                    20,
                    script_name="UILabel",
                    go_path_id=0,
                    tree={"m_Name": "LooseBeta", "mText": "\u5358\u4f53B"},
                ),
            ]
            env = SimpleNamespace(objects=objs)
            settings = RuntimeSettings(
                output_dir=str(out_root),
                enable_convert=True,
                convert_text=True,
            )
            extracted, skipped, errors = extract_monobehaviour_structures(
                env=env,
                bundle_name="unattached_ui.unity3d",
                bundle_path=bundle_path,
                bundle_raw_path="a/unattached_ui.unity3d",
                base_dir=out_root,
                settings=settings,
            )
            self.assertEqual((extracted, skipped, errors), (3, 0, []))
            self.assertTrue((out_root / "AttachedRoot.uitext.json").is_file())
            self.assertTrue((out_root / "LooseAlpha.uitext.json").is_file())
            self.assertTrue((out_root / "LooseBeta.uitext.json").is_file())
            alpha = json.loads((out_root / "LooseAlpha.uitext.json").read_text(encoding="utf-8"))
            beta = json.loads((out_root / "LooseBeta.uitext.json").read_text(encoding="utf-8"))
            self.assertEqual(alpha["record_count"], 1)
            self.assertEqual(beta["record_count"], 1)

    def test_bundle_ui_budget_propagates_truncated_and_veto_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_root = Path(td)
            bundle_path = out_root / "budget_ui.unity3d"
            bundle_path.write_bytes(b"fake-bundle")
            objs = [
                _make_go("CAB-UI", 1, "DialogRoot", 101),
                _make_tf("CAB-UI", 101, 1, 0),
                _make_mb(
                    "CAB-UI",
                    10,
                    script_name="UILabel",
                    go_path_id=1,
                    tree={"m_Name": "L1", "mText": "\u3042\u3044\u3046"},
                ),
                _make_mb(
                    "CAB-UI",
                    11,
                    script_name="UILabel",
                    go_path_id=1,
                    tree={"m_Name": "L2", "mText": "\u3048\u304a"},
                ),
            ]
            env = SimpleNamespace(objects=objs)
            settings = RuntimeSettings(
                output_dir=str(out_root),
                enable_convert=True,
                convert_text=True,
            )
            with (
                patch.object(mbe, "MAX_UITEXT_BUNDLE_RECORDS", 1),
                patch("src.monobehaviour_extractors.veto_cleanup") as mock_veto,
            ):
                extracted, _skipped, errors = extract_monobehaviour_structures(
                    env=env,
                    bundle_name="budget_ui.unity3d",
                    bundle_path=bundle_path,
                    bundle_raw_path="a/budget_ui.unity3d",
                    base_dir=out_root,
                    settings=settings,
                )
            self.assertEqual(errors, [])
            self.assertEqual(extracted, 1)
            mock_veto.assert_called()
            data = json.loads((out_root / "DialogRoot.uitext.json").read_text(encoding="utf-8"))
            self.assertTrue(data["truncated"])
            self.assertEqual(data["record_count"], 1)
            self.assertIn("max_uitext_records", data["truncation_reasons"])


if __name__ == "__main__":
    unittest.main()
