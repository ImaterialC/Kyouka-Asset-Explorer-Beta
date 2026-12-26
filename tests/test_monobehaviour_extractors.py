"""Regression and external-fixture acceptance tests for Wave 2A:
- NGUI UIAtlas Schema v1 JSON exporter
- Elements.SubtitleData Schema v1 JSON exporter
- Per-bundle derivative layout batching (DerivativeLayoutSession)
"""
from __future__ import annotations

import json
import multiprocessing
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.bundle_content_index import BundleContentProfile
from src.config import DownloadMode, RuntimeSettings
from src.derivative_layout import DERIVATIVE_LAYOUT_FILENAME
from src.monobehaviour_extractors import (
    extract_lipsyncothers_records,
    extract_monobehaviour_structures,
)


def _make_monoscript(
    class_name: str,
    namespace: str = "",
    assembly: str = "Assembly-CSharp",
) -> SimpleNamespace:
    return SimpleNamespace(
        m_ClassName=class_name,
        m_Namespace=namespace,
        m_AssemblyName=assembly,
    )


def _make_pptr(script_obj: SimpleNamespace | None) -> SimpleNamespace:
    return SimpleNamespace(
        deref_parse_as_object=lambda: script_obj,
        read=lambda: script_obj,
    )


class FakeUnityObject:
    def __init__(
        self,
        type_name: str,
        name: str,
        *,
        path_id: int = 1,
        container: str | None = None,
        assets_file: SimpleNamespace | None = None,
        script_name: str = "",
        script_namespace: str = "",
        script_assembly: str = "Assembly-CSharp",
        typetree: dict | None = None,
        has_typetree: bool = True,
        typetree_error: Exception | None = None,
        read_error: Exception | None = None,
        tex_width: int | None = None,
        tex_height: int | None = None,
    ) -> None:
        self.type = SimpleNamespace(name=type_name)
        self.path_id = path_id
        self.container = container
        self.assets_file = assets_file
        self.serialized_type = SimpleNamespace(node=[{"type": type_name}] if has_typetree else [])
        self.read_calls = 0
        self._typetree = typetree
        self._typetree_error = typetree_error
        self._read_error = read_error

        m_script = (
            _make_pptr(_make_monoscript(script_name, script_namespace, script_assembly))
            if script_name
            else None
        )
        image_obj = SimpleNamespace(
            size=(tex_width or 64, tex_height or 64),
            save=lambda path, **_kw: Path(path).write_bytes(b"PNGDATA"),
        )
        self._data = SimpleNamespace(
            m_Name=name,
            m_Script=m_script,
            m_Width=tex_width,
            m_Height=tex_height,
            m_ScriptBytes=b"",
            image=image_obj,
        )

    def peek_name(self) -> str:
        return self._data.m_Name

    def read(self, check_read: bool = True):
        self.read_calls += 1
        if self._read_error is not None:
            raise self._read_error
        return self._data

    def read_typetree(self) -> dict:
        if self._typetree_error is not None:
            raise self._typetree_error
        if self._typetree is None:
            raise RuntimeError("No typetree configured")
        return self._typetree


class FakeUnityEnvironment:
    def __init__(self, objects: list[FakeUnityObject]) -> None:
        self.objects = objects


def _sprite(name: str, x: int, y: int, w: int, h: int, **extra: int) -> dict:
    return {
        "name": name,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "borderLeft": extra.get("borderLeft", 1),
        "borderRight": extra.get("borderRight", 2),
        "borderTop": extra.get("borderTop", 3),
        "borderBottom": extra.get("borderBottom", 4),
        "paddingLeft": extra.get("paddingLeft", 5),
        "paddingRight": extra.get("paddingRight", 6),
        "paddingTop": extra.get("paddingTop", 7),
        "paddingBottom": extra.get("paddingBottom", 8),
    }


def _mp_preclaim_worker(
    root_str: str,
    source_identity: str,
    payload_bytes: bytes,
    barrier: Any,
    result_queue: Any,
) -> None:
    from src.derivative_layout import DerivativeClaimRequest, DerivativeLayoutSession

    root = Path(root_str)
    barrier.wait(timeout=15.0)
    with DerivativeLayoutSession(root) as session:
        claimed = session.preclaim_batch(
            [
                DerivativeClaimRequest(
                    base_dir=root,
                    rel_dir=Path("."),
                    filename="Banner.png",
                    source_identity=source_identity,
                )
            ]
        )
        target = claimed[source_identity]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload_bytes)
    result_queue.put((source_identity, str(target)))


class MonoBehaviourExtractorTests(unittest.TestCase):
    def test_lipsyncothers_records_preserve_verbatim_lines_and_sibling_fields(self) -> None:
        tree = {
            "recordList": [
                {
                    "voice_id": "141300101",
                    "lines": "First line\\nSecond line",
                    "time": "0.5",
                    "is_enable": 1,
                    "face": [{"Time": 0.25, "Skin": "smile"}],
                },
                {"voice_id": "141300102", "lines": "", "time": "1.0", "is_enable": 0, "face": []},
                {"voice_id": "141300103", "lines": "\u3053\u3093\u306b\u3061\u306f", "is_enable": False},
            ]
        }

        result = extract_lipsyncothers_records(tree)

        self.assertTrue(result.valid_shape)
        self.assertEqual([record["index"] for record in result.records], [0, 1, 2])
        self.assertEqual(result.records[0]["lines"], "First line\\nSecond line")
        self.assertEqual(result.records[0]["voice_id"], "141300101")
        self.assertEqual(result.records[0]["face"], [{"Time": 0.25, "Skin": "smile"}])
        self.assertEqual(result.records[1]["lines"], "")
        self.assertEqual(result.disabled_record_count, 2)
        self.assertEqual(result.japanese_record_count, 1)
        self.assertFalse(result.records[2]["is_enable"])

    def test_lipsyncothers_invalid_shape_is_reported(self) -> None:
        self.assertFalse(extract_lipsyncothers_records({"recordList": "bad"}).valid_shape)
        self.assertFalse(extract_lipsyncothers_records({}).valid_shape)

    def test_uiatlas_schema_v1_uv_math_dedup_flatten_prefix_and_skip_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "a" / "atlasngui" / "assetbundle" / "atlasngui_sample.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake-bundle")

            sprites_unsorted = [
                _sprite("zeta_btn", 100, 200, 50, 40),
                _sprite("alpha_icon", 0, 0, 128, 64, borderLeft=0, borderRight=0),
            ]
            # Two identical UIAtlas objects (one with additive material) -> must deduplicate to 1 JSON.
            tex = FakeUnityObject(
                "Texture2D",
                "SampleAtlas",
                path_id=10,
                container="assets/_elementsresources/resources/atlasngui/sample/sampleatlas.png",
                assets_file=SimpleNamespace(name="CAB-sample"),
                tex_width=1024,
                tex_height=512,
            )
            mat_main = FakeUnityObject(
                "Material",
                "SampleAtlas",
                path_id=20,
                container="assets/_elementsresources/resources/atlasngui/sample/sampleatlas.mat",
                assets_file=SimpleNamespace(name="CAB-sample"),
                typetree={
                    "m_Name": "SampleAtlas",
                    "m_SavedProperties": {
                        "m_TexEnvs": [
                            ("_MainTex", {"m_Texture": {"m_FileID": 0, "m_PathID": 10}})
                        ]
                    },
                },
            )
            mat_add = FakeUnityObject(
                "Material",
                "SampleAtlas_Additive",
                path_id=21,
                container="assets/_elementsresources/resources/atlasngui/sample/sampleatlas_additive.mat",
                assets_file=SimpleNamespace(name="CAB-sample"),
                typetree={
                    "m_Name": "SampleAtlas_Additive",
                    "m_SavedProperties": {
                        "m_TexEnvs": [
                            ("_MainTex", {"m_Texture": {"m_FileID": 0, "m_PathID": 10}})
                        ]
                    },
                },
            )
            atlas1 = FakeUnityObject(
                "MonoBehaviour",
                "",
                path_id=30,
                assets_file=SimpleNamespace(name="CAB-sample"),
                script_name="UIAtlas",
                typetree={
                    "m_Name": "",
                    "material": {"m_FileID": 0, "m_PathID": 21},
                    "mPixelSize": 1.0,
                    "mSprites": sprites_unsorted,
                },
            )
            atlas2 = FakeUnityObject(
                "MonoBehaviour",
                "",
                path_id=31,
                assets_file=SimpleNamespace(name="CAB-sample"),
                script_name="UIAtlas",
                typetree={
                    "m_Name": "",
                    "material": {"m_FileID": 0, "m_PathID": 20},
                    "mPixelSize": 1.0,
                    "mSprites": list(sprites_unsorted),
                },
            )

            ab = AssetBundle("a/atlasngui_sample.unity3d", "tok", 11, base_dir=root)
            ab._local_override = bundle_path
            env = FakeUnityEnvironment([tex, mat_main, mat_add, atlas1, atlas2])

            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_images=True,
                convert_text=False,
                flatten_extracted_output=True,
                prefix_extracted_filenames=True,
            )

            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex, sk, errs = ab.extract_matching(settings=settings)

            self.assertEqual((ex, sk, errs), (2, 0, []))
            atlas_files = list(root.glob("*.atlas.json"))
            self.assertEqual([p.name for p in atlas_files], ["atlasngui_sample__SampleAtlas.atlas.json"])
            self.assertTrue((root / "atlasngui_sample__SampleAtlas.png").is_file())

            payload = json.loads(atlas_files[0].read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(payload["source_type"], "NGUI.UIAtlas")
            self.assertEqual(payload["atlas"], "SampleAtlas")
            self.assertEqual(payload["source_bundle"], "atlasngui_sample.unity3d")
            self.assertEqual(payload["texture_name"], "SampleAtlas")
            self.assertEqual(payload["texture_width"], 1024)
            self.assertEqual(payload["texture_height"], 512)
            self.assertEqual(payload["pixel_size"], 1.0)
            self.assertEqual(payload["sprite_count"], 2)
            self.assertEqual(payload["coordinate_origin"], "top_left_pixels")
            self.assertEqual(payload["derived_uv_origin"], "unity_bottom_left")
            self.assertNotIn("material", payload)
            self.assertNotIn("instanceID", atlas_files[0].read_text(encoding="utf-8"))

            # Sorted deterministically by name: alpha_icon then zeta_btn
            self.assertEqual([s["name"] for s in payload["sprites"]], ["alpha_icon", "zeta_btn"])
            alpha = payload["sprites"][0]
            self.assertEqual(alpha["x"], 0)
            self.assertEqual(alpha["y"], 0)
            self.assertEqual(alpha["width"], 128)
            self.assertEqual(alpha["height"], 64)
            self.assertEqual(alpha["borderLeft"], 0)
            self.assertEqual(alpha["paddingBottom"], 8)
            self.assertEqual(
                alpha["derived_uv"],
                {
                    "u": 0.0,
                    "v": (512 - 0 - 64) / 512,
                    "w": 128 / 1024,
                    "h": 64 / 512,
                },
            )
            zeta = payload["sprites"][1]
            self.assertEqual(
                zeta["derived_uv"],
                {
                    "u": 100 / 1024,
                    "v": (512 - 200 - 40) / 512,
                    "w": 50 / 1024,
                    "h": 40 / 512,
                },
            )

            # Skip rerun is idempotent and performs zero Texture2D.read() calls
            tex.read_calls = 0
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex2, sk2, errs2 = ab.extract_matching(settings=settings)
            self.assertEqual((ex2, sk2, errs2), (0, 2, []))
            self.assertEqual(tex.read_calls, 0)

            # Overwrite rerun re-extracts both
            settings_ow = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.REDOWNLOAD.value,
                enable_convert=True,
                convert_images=True,
                flatten_extracted_output=True,
                prefix_extracted_filenames=True,
            )
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex3, sk3, errs3 = ab.extract_matching(settings=settings_ow)
            self.assertEqual((ex3, sk3, errs3), (2, 0, []))

    def test_genuinely_different_uiatlas_with_same_name_disambiguates_deterministically(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "a" / "atlasngui" / "assetbundle" / "multi.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake")

            tex = FakeUnityObject(
                "Texture2D",
                "SharedAtlas",
                path_id=10,
                # Use the bundle directory for both atlas outputs so their names collide.
                assets_file=SimpleNamespace(name="CAB-1"),
                tex_width=256,
                tex_height=256,
            )
            a1 = FakeUnityObject(
                "MonoBehaviour",
                "SharedAtlas",
                path_id=20,
                assets_file=SimpleNamespace(name="CAB-1"),
                script_name="UIAtlas",
                typetree={"m_Name": "SharedAtlas", "mPixelSize": 1.0, "mSprites": [_sprite("one", 0, 0, 10, 10)]},
            )
            a2 = FakeUnityObject(
                "MonoBehaviour",
                "SharedAtlas",
                path_id=21,
                assets_file=SimpleNamespace(name="CAB-2"),
                script_name="UIAtlas",
                typetree={"m_Name": "SharedAtlas", "mPixelSize": 1.0, "mSprites": [_sprite("two", 10, 10, 20, 20)]},
            )

            ab = AssetBundle("a/multi.unity3d", "tok", 4, base_dir=root)
            ab._local_override = bundle_path
            settings = RuntimeSettings(output_dir=str(root), enable_convert=True, convert_images=True)
            env = FakeUnityEnvironment([tex, a1, a2])

            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex, sk, errs = ab.extract_matching(settings=settings)

            self.assertEqual((ex, sk, errs), (3, 0, []))
            jsons = sorted(root.rglob("*.atlas.json"))
            self.assertEqual(len(jsons), 2)
            self.assertEqual(
                {p.name for p in jsons},
                {"SharedAtlas.atlas.json", "SharedAtlas__CAB-2_3.atlas.json"},
            )

            tex.read_calls = 0
            settings_skip = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_images=True,
            )
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex2, sk2, errs2 = ab.extract_matching(settings=settings_skip)
            self.assertEqual((ex2, sk2, errs2), (0, 3, []))
            self.assertEqual(tex.read_calls, 0)

    def test_stripped_or_throwing_typetree_does_not_fail_texture2d_extraction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "a" / "atlasngui" / "assetbundle" / "broken_tt.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake")

            tex = FakeUnityObject(
                "Texture2D",
                "SafeTex",
                path_id=10,
                container="assets/_elementsresources/resources/atlasngui/safe/safetex.png",
                tex_width=512,
                tex_height=512,
            )
            stripped_atlas = FakeUnityObject(
                "MonoBehaviour",
                "SafeTex",
                path_id=20,
                script_name="UIAtlas",
                has_typetree=False,
            )
            throwing_atlas = FakeUnityObject(
                "MonoBehaviour",
                "SafeTex",
                path_id=21,
                script_name="UIAtlas",
                has_typetree=True,
                typetree_error=RuntimeError("corrupt node"),
            )

            ab = AssetBundle("a/broken_tt.unity3d", "tok", 4, base_dir=root)
            ab._local_override = bundle_path
            settings = RuntimeSettings(output_dir=str(root), enable_convert=True, convert_images=True)
            logs: list[tuple[str, str]] = []
            env = FakeUnityEnvironment([tex, stripped_atlas, throwing_atlas])
            from src.raw_cleanup import capture_outputs

            with capture_outputs() as outputs, patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex, sk, errs = ab.extract_matching(
                    settings=settings,
                    on_log=lambda lvl, msg: logs.append((lvl, msg)),
                )

            self.assertEqual(ex, 1)
            self.assertEqual(sk, 0)
            self.assertEqual(errs, [])
            self.assertEqual(outputs, [])
            self.assertTrue((root / "a" / "atlasngui" / "safe" / "SafeTex.png").is_file())
            self.assertEqual(list(root.rglob("*.atlas.json")), [])
            warn_msgs = [msg for lvl, msg in logs if lvl == "warn"]
            self.assertEqual(len(warn_msgs), 2)
            self.assertTrue(all(len(msg) <= 300 for msg in warn_msgs))

    def test_atlas_ignores_foreign_material_and_same_named_texture(self) -> None:
        other = SimpleNamespace(name="CAB-B")
        atlas = FakeUnityObject(
            "MonoBehaviour", "OrphanAtlas", path_id=50, script_name="UIAtlas",
            assets_file=SimpleNamespace(name="CAB-A"),
            typetree={
                "m_Name": "OrphanAtlas", "material": {"m_FileID": 0, "m_PathID": 20},
                "mSprites": [_sprite("btn", 10, 20, 30, 40)],
            },
        )
        material = FakeUnityObject(
            "Material", "Other", path_id=20, assets_file=other,
            typetree={"m_SavedProperties": {"m_TexEnvs": [
                ("_MainTex", {"m_Texture": {"m_FileID": 0, "m_PathID": 10}})
            ]}},
        )
        texture = FakeUnityObject(
            "Texture2D", "OrphanAtlas", path_id=10, assets_file=other, tex_width=64, tex_height=64,
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            result = extract_monobehaviour_structures(
                env=FakeUnityEnvironment([atlas, material, texture]), bundle_name="atlas.unity3d",
                bundle_path=root / "atlas.unity3d", bundle_raw_path="a/atlas.unity3d", base_dir=root,
                settings=RuntimeSettings(output_dir=str(root), enable_convert=True, convert_images=True),
            )
            self.assertEqual(result, (1, 0, []))
            payload = json.loads(next(root.rglob("*.atlas.json")).read_text(encoding="utf-8"))
            self.assertIsNone(payload["texture_name"])
            self.assertEqual(material.read_calls, 0)

    def test_missing_texture_dimensions_emits_null_dims_and_derived_uv(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "a" / "atlasngui" / "assetbundle" / "no_tex.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake")

            atlas = FakeUnityObject(
                "MonoBehaviour",
                "OrphanAtlas",
                path_id=50,
                script_name="UIAtlas",
                typetree={
                    "m_Name": "OrphanAtlas",
                    "mPixelSize": 2.0,
                    "mSprites": [_sprite("btn", 10, 20, 30, 40)],
                },
            )
            ab = AssetBundle("a/no_tex.unity3d", "tok", 4, base_dir=root)
            ab._local_override = bundle_path
            settings = RuntimeSettings(output_dir=str(root), enable_convert=True, convert_images=True)
            logs: list[tuple[str, str]] = []
            env = FakeUnityEnvironment([atlas])

            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex, sk, errs = ab.extract_matching(
                    settings=settings,
                    on_log=lambda lvl, msg: logs.append((lvl, msg)),
                )

            self.assertEqual((ex, sk, errs), (1, 0, []))
            out = list(root.rglob("*.atlas.json"))[0]
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertIsNone(payload["texture_name"])
            self.assertIsNone(payload["texture_width"])
            self.assertIsNone(payload["texture_height"])
            self.assertEqual(payload["pixel_size"], 2.0)
            self.assertIsNone(payload["sprites"][0]["derived_uv"])
            self.assertTrue(any(lvl == "warn" for lvl, _ in logs))

    def test_elements_subtitledata_extraction_gating_flatten_prefix_and_skip_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "a" / "storydata" / "assetbundle" / "storydata_movie_999.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake")

            sub_obj = FakeUnityObject(
                "MonoBehaviour",
                "movie_999",
                path_id=77,
                container="assets/_elementsresources/resources/storydata/subtitle/movie_999.asset",
                script_name="SubtitleData",
                script_namespace="Elements",
                typetree={
                    "m_Name": "movie_999",
                    "recordList": [
                        {"startTime": 1.25, "endTime": 3.5, "text": "Opening line"},
                        {"startTime": 4.0, "endTime": 6.75, "text": "Second line"},
                    ],
                },
            )
            ab = AssetBundle("a/storydata_movie_999.unity3d", "tok", 4, base_dir=root)
            ab._local_override = bundle_path
            env = FakeUnityEnvironment([sub_obj])

            # Gated off by IMAGES_ONLY profile
            s_img_only = RuntimeSettings(
                output_dir=str(root),
                enable_convert=True,
                convert_storydata=True,
                convert_text=True,
            )
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex0, sk0, errs0 = ab.extract_matching(
                    settings=s_img_only,
                    content_profile=BundleContentProfile.IMAGES_ONLY.value,
                )
            self.assertEqual((ex0, sk0, errs0), (0, 1, []))

            # Gated off when both convert_storydata and convert_text are False
            s_off = RuntimeSettings(
                output_dir=str(root),
                enable_convert=True,
                convert_images=True,
                convert_storydata=False,
                convert_text=False,
            )
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex_off, sk_off, errs_off = ab.extract_matching(settings=s_off)
            self.assertEqual((ex_off, sk_off, errs_off), (0, 1, []))

            # Enabled via convert_text=True (with convert_storydata=False) and canonical container path
            s_text = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_storydata=False,
                convert_text=True,
            )
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex1, sk1, errs1 = ab.extract_matching(settings=s_text)
            self.assertEqual((ex1, sk1, errs1), (1, 0, []))
            canonical = root / "a" / "storydata" / "subtitle" / "movie_999.subtitle.json"
            self.assertTrue(canonical.is_file())
            data = json.loads(canonical.read_text(encoding="utf-8"))
            self.assertEqual(data["schema_version"], 1)
            self.assertEqual(data["source_type"], "Elements.SubtitleData")
            self.assertEqual(data["name"], "movie_999")
            self.assertEqual(data["source_bundle"], "storydata_movie_999.unity3d")
            self.assertEqual(data["record_count"], 2)
            self.assertEqual(
                data["records"],
                [
                    {"index": 0, "startTime": 1.25, "endTime": 3.5, "text": "Opening line"},
                    {"index": 1, "startTime": 4.0, "endTime": 6.75, "text": "Second line"},
                ],
            )

            # Flatten + prefix + Skip/Overwrite
            s_flat = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_storydata=True,
                convert_text=False,
                flatten_extracted_output=True,
                prefix_extracted_filenames=True,
            )
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex2, sk2, errs2 = ab.extract_matching(
                    settings=s_flat,
                    content_profile=BundleContentProfile.STORY_ONLY.value,
                )
            self.assertEqual((ex2, sk2, errs2), (1, 0, []))
            flat_file = root / "storydata_movie_999__movie_999.subtitle.json"
            self.assertTrue(flat_file.is_file())

            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex3, sk3, errs3 = ab.extract_matching(settings=s_flat)
            self.assertEqual((ex3, sk3, errs3), (0, 1, []))

            s_flat_ow = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.REDOWNLOAD.value,
                enable_convert=True,
                convert_storydata=True,
                flatten_extracted_output=True,
                prefix_extracted_filenames=True,
            )
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex4, sk4, errs4 = ab.extract_matching(settings=s_flat_ow)
            self.assertEqual((ex4, sk4, errs4), (1, 0, []))

    def test_per_bundle_layout_batching_writes_registry_once_for_20_objects(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            b1_path = root / "a" / "unit" / "assetbundle" / "batch_bundle_1.unity3d"
            b2_path = root / "a" / "unit" / "assetbundle" / "batch_bundle_2.unity3d"
            b1_path.parent.mkdir(parents=True)
            b1_path.write_bytes(b"b1")
            b2_path.write_bytes(b"b2")

            # 20 objects in one bundle, including 2 intra-bundle name collisions ("shared_item")
            objs1 = [
                FakeUnityObject(
                    "Texture2D",
                    "shared_item" if i in (0, 1) else f"item_{i:02d}",
                    path_id=100 + i,
                    container=f"assets/_elementsresources/resources/a/unit/item_{i:02d}.png",
                    assets_file=SimpleNamespace(name=f"CAB-{i // 10}"),
                )
                for i in range(20)
            ]
            # Second bundle has a cross-bundle collision on "item_05"
            objs2 = [
                FakeUnityObject(
                    "Texture2D",
                    "item_05",
                    path_id=999,
                    container="assets/_elementsresources/resources/a/unit/item_05.png",
                    assets_file=SimpleNamespace(name="CAB-other"),
                )
            ]

            ab1 = AssetBundle("a/batch_bundle_1.unity3d", "h1", 2, base_dir=root)
            ab2 = AssetBundle("a/batch_bundle_2.unity3d", "h2", 2, base_dir=root)
            ab1._local_override = b1_path
            ab2._local_override = b2_path

            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_images=True,
                flatten_extracted_output=True,
                prefix_extracted_filenames=False,
            )

            import src.derivative_layout as dl

            with (
                patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: FakeUnityEnvironment(objs1))),
                patch("src.derivative_layout._write_claims_atomic", wraps=dl._write_claims_atomic) as write_spy,
            ):
                ex1, sk1, er1 = ab1.extract_matching(settings=settings)
                self.assertEqual(write_spy.call_count, 1)

            self.assertEqual((ex1, sk1, er1), (20, 0, []))
            self.assertEqual(len(list(root.glob("*.png"))), 20)
            registry = json.loads((root / DERIVATIVE_LAYOUT_FILENAME).read_text(encoding="utf-8"))
            self.assertEqual(len(registry["claims"]), 20)

            # Second bundle extracts 1 colliding object -> writes registry once, produces 21st file
            with (
                patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: FakeUnityEnvironment(objs2))),
                patch("src.derivative_layout._write_claims_atomic", wraps=dl._write_claims_atomic) as write_spy2,
            ):
                ex2, sk2, er2 = ab2.extract_matching(settings=settings)
                self.assertEqual(write_spy2.call_count, 1)

            self.assertEqual((ex2, sk2, er2), (1, 0, []))
            self.assertEqual(len(list(root.glob("*.png"))), 21)

            # Rerun bundle 1 in Skip mode -> 0 extracted, 20 skipped, 0 registry writes!
            with (
                patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: FakeUnityEnvironment(objs1))),
                patch("src.derivative_layout._write_claims_atomic", wraps=dl._write_claims_atomic) as write_spy3,
            ):
                ex3, sk3, er3 = ab1.extract_matching(settings=settings)
                self.assertEqual(write_spy3.call_count, 0)

            self.assertEqual((ex3, sk3, er3), (0, 20, []))

    def test_layout_session_flush_merges_concurrent_external_claims_without_clobbering(self) -> None:
        from src.derivative_layout import (
            DerivativeLayoutSession,
            _read_claims,
            _write_claims_atomic,
            resolve_and_claim_derivative_path,
        )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            state_path = root / DERIVATIVE_LAYOUT_FILENAME
            with DerivativeLayoutSession(root) as session:
                p1 = resolve_and_claim_derivative_path(
                    root,
                    Path("."),
                    "one.png",
                    source_identity="bundle|a/b1.unity3d|1|1|Texture2D",
                    session=session,
                )
                self.assertEqual(p1.name, "one.png")
                # Simulate another worker committing an unrelated claim before our flush.
                _write_claims_atomic(
                    state_path,
                    {"external.png": "bundle|a/other.unity3d|1|9|Texture2D"},
                )

            merged = _read_claims(state_path)
            self.assertEqual(merged["one.png"], "bundle|a/b1.unity3d|1|1|Texture2D")
            self.assertEqual(merged["external.png"], "bundle|a/other.unity3d|1|9|Texture2D")

    def test_over_budget_monobehaviours_warn_and_skip_without_breaking_textures(self) -> None:
        from src.monobehaviour_extractors import MAX_ATLAS_SPRITES, MAX_SUBTITLE_RECORDS

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "a" / "atlasngui" / "assetbundle" / "oversized.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake")

            tex = FakeUnityObject(
                "Texture2D",
                "StillWorks",
                path_id=1,
                container="assets/_elementsresources/resources/atlasngui/ok/stillworks.png",
                tex_width=64,
                tex_height=64,
            )
            big_atlas = FakeUnityObject(
                "MonoBehaviour",
                "TooManySprites",
                path_id=2,
                script_name="UIAtlas",
                typetree={"m_Name": "TooManySprites", "mSprites": [{}] * (MAX_ATLAS_SPRITES + 1)},
            )
            big_sub = FakeUnityObject(
                "MonoBehaviour",
                "TooManyLines",
                path_id=3,
                script_name="SubtitleData",
                script_namespace="Elements",
                typetree={"m_Name": "TooManyLines", "recordList": [{}] * (MAX_SUBTITLE_RECORDS + 1)},
            )
            ab = AssetBundle("a/oversized.unity3d", "tok", 4, base_dir=root)
            ab._local_override = bundle_path
            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=True,
                convert_images=True,
                convert_text=True,
                convert_storydata=True,
            )
            logs: list[tuple[str, str]] = []
            env = FakeUnityEnvironment([tex, big_atlas, big_sub])

            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex, sk, errs = ab.extract_matching(
                    settings=settings,
                    on_log=lambda lvl, msg: logs.append((lvl, msg)),
                )

            self.assertEqual((ex, sk, errs), (1, 0, []))
            self.assertTrue((root / "a" / "atlasngui" / "ok" / "StillWorks.png").is_file())
            self.assertEqual(list(root.rglob("*.atlas.json")), [])
            self.assertEqual(list(root.rglob("*.subtitle.json")), [])
            warn_msgs = [msg for lvl, msg in logs if lvl == "warn"]
            self.assertEqual(len(warn_msgs), 2)
            self.assertTrue(all(len(msg) <= 300 for msg in warn_msgs))

    def test_zero_eager_texture2d_reads_on_skip_and_non_uiatlas_bundles(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Case 1: 5 Texture2D objects + 0 MonoBehaviours in Skip mode (already on disk)
            b1_path = root / "a" / "unit" / "assetbundle" / "tex_only.unity3d"
            b1_path.parent.mkdir(parents=True)
            b1_path.write_bytes(b"fake")
            tex_dir = root / "a" / "unit" / "tex"
            tex_dir.mkdir(parents=True)

            tex_objs = []
            for i in range(5):
                name = f"tex_{i}"
                (tex_dir / f"{name}.png").write_bytes(b"EXISTING")
                tex_objs.append(
                    FakeUnityObject(
                        "Texture2D",
                        name,
                        path_id=10 + i,
                        container=f"assets/_elementsresources/resources/unit/tex/{name}.png",
                        tex_width=64,
                        tex_height=64,
                    )
                )

            ab1 = AssetBundle("a/tex_only.unity3d", "tok1", 4, base_dir=root)
            ab1._local_override = b1_path
            s_skip = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_images=True,
                convert_text=True,
                convert_storydata=True,
            )
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: FakeUnityEnvironment(tex_objs))):
                ex1, sk1, er1 = ab1.extract_matching(settings=s_skip)

            self.assertEqual((ex1, sk1, er1), (0, 5, []))
            self.assertTrue(all(obj.read_calls == 0 for obj in tex_objs))

            # Case 2: 1 Texture2D (existing on disk in Skip mode) + 1 SubtitleData MonoBehaviour
            b2_path = root / "a" / "storydata" / "assetbundle" / "sub_and_tex.unity3d"
            b2_path.parent.mkdir(parents=True)
            b2_path.write_bytes(b"fake2")
            (tex_dir / "bg_tex.png").write_bytes(b"EXISTING_BG")
            bg_tex = FakeUnityObject(
                "Texture2D",
                "bg_tex",
                path_id=50,
                container="assets/_elementsresources/resources/unit/tex/bg_tex.png",
                tex_width=128,
                tex_height=128,
            )
            sub_mb = FakeUnityObject(
                "MonoBehaviour",
                "movie_lazy_test",
                path_id=51,
                container="assets/_elementsresources/resources/storydata/subtitle/movie_lazy_test.asset",
                script_name="SubtitleData",
                script_namespace="Elements",
                typetree={
                    "m_Name": "movie_lazy_test",
                    "recordList": [{"startTime": 0.5, "endTime": 1.5, "text": "Line"}],
                },
            )
            ab2 = AssetBundle("a/sub_and_tex.unity3d", "tok2", 5, base_dir=root)
            ab2._local_override = b2_path
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: FakeUnityEnvironment([bg_tex, sub_mb]))):
                ex2, sk2, er2 = ab2.extract_matching(settings=s_skip)

            self.assertEqual((ex2, sk2, er2), (1, 1, []))
            self.assertEqual(bg_tex.read_calls, 0)

    def test_preclaim_commits_registry_before_first_derivative_file_write(self) -> None:
        import src.derivative_layout as dl
        from src.files.bundle_file import BundleFile

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            b_path = root / "a" / "unit" / "assetbundle" / "preclaim_20.unity3d"
            b_path.parent.mkdir(parents=True)
            b_path.write_bytes(b"fake")

            objs = [
                FakeUnityObject(
                    "Texture2D",
                    f"Banner_{i:02d}" if i > 0 else "Banner",
                    path_id=200 + i,
                    container=f"assets/_elementsresources/resources/a/unit/banner_{i:02d}.png",
                    assets_file=SimpleNamespace(name="CAB-preclaim"),
                )
                for i in range(20)
            ]
            ab = AssetBundle("a/preclaim_20.unity3d", "tokp", 4, base_dir=root)
            ab._local_override = b_path
            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_images=True,
                flatten_extracted_output=True,
                prefix_extracted_filenames=False,
            )

            events: list[str] = []
            orig_write = dl._write_claims_atomic
            orig_extract_image = BundleFile._extract_image

            def tracked_write(state_path: Path, claims: dict[str, str]) -> None:
                events.append(f"write_claims:{len(claims)}")
                orig_write(state_path, claims)

            def tracked_extract_image(bfile_self: BundleFile, target_path: Path) -> None:
                events.append(f"write_file:{target_path.name}")
                orig_extract_image(bfile_self, target_path)

            with (
                patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: FakeUnityEnvironment(objs))),
                patch("src.derivative_layout._write_claims_atomic", side_effect=tracked_write),
                patch.object(BundleFile, "_extract_image", autospec=True, side_effect=tracked_extract_image),
            ):
                ex, sk, errs = ab.extract_matching(settings=settings)

            self.assertEqual((ex, sk, errs), (20, 0, []))
            claim_events = [e for e in events if e.startswith("write_claims:")]
            file_events = [e for e in events if e.startswith("write_file:")]
            self.assertEqual(claim_events, ["write_claims:20"])
            self.assertEqual(len(file_events), 20)
            self.assertEqual(events[0], "write_claims:20")

    def test_invalid_windows_reserved_uiatlas_records_error_without_blocking_sibling_subtitle(self) -> None:
        for use_flatten, download_mode in (
            (False, DownloadMode.SKIP.value),
            (True, DownloadMode.REDOWNLOAD.value),
        ):
            with self.subTest(flatten=use_flatten, download_mode=download_mode):
                with tempfile.TemporaryDirectory() as td:
                    root = Path(td)
                    bundle_path = root / "a" / "mixed" / "assetbundle" / "reserved_and_sub.unity3d"
                    bundle_path.parent.mkdir(parents=True)
                    bundle_path.write_bytes(b"fake")

                    con_atlas = FakeUnityObject(
                        "MonoBehaviour",
                        "CON",
                        path_id=101,
                        script_name="UIAtlas",
                        typetree={
                            "m_Name": "CON",
                            "mPixelSize": 1.0,
                            "mSprites": [_sprite("btn", 0, 0, 16, 16)],
                        },
                    )
                    valid_sub = FakeUnityObject(
                        "MonoBehaviour",
                        "valid_sub",
                        path_id=102,
                        container="assets/_elementsresources/resources/storydata/subtitle/valid_sub.asset",
                        script_name="SubtitleData",
                        script_namespace="Elements",
                        typetree={
                            "m_Name": "valid_sub",
                            "recordList": [
                                {"startTime": 0.5, "endTime": 2.0, "text": "Sibling line"}
                            ],
                        },
                    )
                    ab = AssetBundle("a/reserved_and_sub.unity3d", "tokc", 4, base_dir=root)
                    ab._local_override = bundle_path
                    settings = RuntimeSettings(
                        output_dir=str(root),
                        download_mode=download_mode,
                        enable_convert=True,
                        convert_images=True,
                        convert_storydata=True,
                        convert_text=True,
                        flatten_extracted_output=use_flatten,
                        prefix_extracted_filenames=False,
                    )
                    env = FakeUnityEnvironment([con_atlas, valid_sub])

                    with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                        ex, sk, errs = ab.extract_matching(settings=settings)

                    self.assertEqual(ex, 1)
                    self.assertEqual(sk, 0)
                    self.assertEqual(len(errs), 1)
                    self.assertIn("CON.atlas.json", errs[0])

                    sub_files = list(root.rglob("*.subtitle.json"))
                    self.assertEqual(len(sub_files), 1)
                    payload = json.loads(sub_files[0].read_text(encoding="utf-8"))
                    self.assertEqual(payload["source_type"], "Elements.SubtitleData")
                    self.assertEqual(payload["name"], "valid_sub")
                    self.assertEqual(payload["record_count"], 1)
                    self.assertEqual(payload["records"][0]["text"], "Sibling line")

    def test_competing_processes_preclaim_batch_no_clobber(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ctx = multiprocessing.get_context("spawn")
            barrier = ctx.Barrier(2)
            result_queue = ctx.Queue()

            id_1 = "bundle|a/b1.unity3d|CAB-1:1|10|Texture2D"
            id_2 = "bundle|a/b2.unity3d|CAB-2:1|20|Texture2D"
            bytes_1 = b"PNG_WORKER_ONE_PAYLOAD"
            bytes_2 = b"PNG_WORKER_TWO_PAYLOAD"

            p1 = ctx.Process(
                target=_mp_preclaim_worker,
                args=(str(root), id_1, bytes_1, barrier, result_queue),
            )
            p2 = ctx.Process(
                target=_mp_preclaim_worker,
                args=(str(root), id_2, bytes_2, barrier, result_queue),
            )
            p1.start()
            p2.start()
            p1.join(timeout=30.0)
            p2.join(timeout=30.0)
            if p1.is_alive():
                p1.terminate()
                self.fail("Worker process 1 timed out")
            if p2.is_alive():
                p2.terminate()
                self.fail("Worker process 2 timed out")

            self.assertEqual(p1.exitcode, 0)
            self.assertEqual(p2.exitcode, 0)

            results = dict(result_queue.get(timeout=5.0) for _ in range(2))
            path_1 = Path(results[id_1])
            path_2 = Path(results[id_2])

            self.assertNotEqual(path_1.as_posix().casefold(), path_2.as_posix().casefold())
            names = {path_1.name, path_2.name}
            self.assertIn("Banner.png", names)
            other_names = names - {"Banner.png"}
            self.assertEqual(len(other_names), 1)
            self.assertRegex(next(iter(other_names)), r"^Banner__[0-9a-f]{8}\.png$")

            self.assertTrue(path_1.is_file())
            self.assertTrue(path_2.is_file())
            self.assertEqual(path_1.read_bytes(), bytes_1)
            self.assertEqual(path_2.read_bytes(), bytes_2)

            registry = json.loads((root / DERIVATIVE_LAYOUT_FILENAME).read_text(encoding="utf-8"))
            claims = registry["claims"]
            self.assertEqual(len(claims), 2)
            self.assertEqual(claims[path_1.name.casefold()], id_1)
            self.assertEqual(claims[path_2.name.casefold()], id_2)


_ATLASCOMMON_BUNDLE = Path(r"D:\CDN\a\atlasngui\assetbundle\atlasngui_atlascommon.unity3d")
_ATLASCOMMON_REF_JSON = Path(r"D:\Kyouka-Reference\AtlasCommon.json")
_ATLASCOMMON_REF_PNG = Path(r"D:\Kyouka-Reference\AtlasCommon.png")
_MOVIE_SUBTITLE_BUNDLE = Path(r"D:\Kyouka-Reference\sample\movie_210800901.unity3d")


class ExternalFixtureMonoBehaviourAcceptanceTests(unittest.TestCase):
    @unittest.skipUnless(
        _ATLASCOMMON_BUNDLE.is_file() and _ATLASCOMMON_REF_JSON.is_file(),
        "Local AtlasCommon external fixtures are absent.",
    )
    def test_real_atlascommon_bundle_matches_reference_628_sprites_and_uv(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ab = AssetBundle.from_local(_ATLASCOMMON_BUNDLE, base_dir=root)
            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_images=True,
                convert_text=True,
            )
            ex, sk, errs = ab.extract_matching(settings=settings)
            self.assertEqual((ex, sk, errs), (2, 0, []))

            atlas_files = list(root.rglob("*.atlas.json"))
            self.assertEqual(len(atlas_files), 1)
            extracted_atlas = json.loads(atlas_files[0].read_text(encoding="utf-8"))
            ref_atlas = json.loads(_ATLASCOMMON_REF_JSON.read_text(encoding="utf-8"))

            self.assertEqual(extracted_atlas["schema_version"], 1)
            self.assertEqual(extracted_atlas["source_type"], "NGUI.UIAtlas")
            self.assertEqual(extracted_atlas["atlas"], "AtlasCommon")
            self.assertEqual(extracted_atlas["texture_name"], "AtlasCommon")
            self.assertEqual(extracted_atlas["texture_width"], 2048)
            self.assertEqual(extracted_atlas["texture_height"], 2048)
            self.assertEqual(extracted_atlas["sprite_count"], 628)
            self.assertEqual(len(extracted_atlas["sprites"]), 628)

            ref_by_name = sorted(ref_atlas["mSprites"], key=lambda s: (s["name"], s["x"], s["y"]))
            self.assertEqual(len(ref_by_name), 628)
            pixel_keys = (
                "name",
                "x",
                "y",
                "width",
                "height",
                "borderLeft",
                "borderRight",
                "borderTop",
                "borderBottom",
                "paddingLeft",
                "paddingRight",
                "paddingTop",
                "paddingBottom",
            )
            for got, expected in zip(extracted_atlas["sprites"], ref_by_name):
                for key in pixel_keys:
                    self.assertEqual(got[key], expected[key], msg=f"Mismatch on {expected['name']}.{key}")
                uv = got["derived_uv"]
                self.assertIsNotNone(uv)
                self.assertAlmostEqual(uv["u"] * 2048.0, got["x"], places=6)
                self.assertAlmostEqual(uv["w"] * 2048.0, got["width"], places=6)
                self.assertAlmostEqual(uv["h"] * 2048.0, got["height"], places=6)
                self.assertAlmostEqual(2048.0 - (uv["v"] + uv["h"]) * 2048.0, got["y"], places=6)

            extracted_png = root / "a" / "atlasngui" / "common" / "AtlasCommon.png"
            self.assertTrue(extracted_png.is_file())
            if _ATLASCOMMON_REF_PNG.is_file():
                from PIL import Image

                with Image.open(extracted_png) as got_im, Image.open(_ATLASCOMMON_REF_PNG) as ref_im:
                    self.assertEqual(got_im.size, (2048, 2048))
                    self.assertEqual(ref_im.size, (2048, 2048))
                    sample = extracted_atlas["sprites"][0]
                    box = (
                        sample["x"],
                        sample["y"],
                        sample["x"] + sample["width"],
                        sample["y"] + sample["height"],
                    )
                    got_crop = got_im.crop(box)
                    ref_crop = ref_im.crop(box)
                    self.assertEqual(got_crop.size, (sample["width"], sample["height"]))
                    self.assertEqual(got_crop.tobytes(), ref_crop.tobytes())

    @unittest.skipUnless(
        _MOVIE_SUBTITLE_BUNDLE.is_file(),
        "Local movie_210800901 external fixture is absent.",
    )
    def test_real_movie_210800901_subtitledata_extraction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ab = AssetBundle.from_local(_MOVIE_SUBTITLE_BUNDLE, base_dir=root)
            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_storydata=True,
                convert_text=True,
            )
            ex, sk, errs = ab.extract_matching(settings=settings)
            self.assertEqual((ex, sk, errs), (1, 0, []))

            sub_files = list(root.rglob("*.subtitle.json"))
            self.assertEqual(len(sub_files), 1)
            payload = json.loads(sub_files[0].read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(payload["source_type"], "Elements.SubtitleData")
            self.assertEqual(payload["name"], "movie_210800901")
            self.assertEqual(payload["record_count"], 31)
            self.assertEqual(len(payload["records"]), 31)
            for idx, rec in enumerate(payload["records"]):
                self.assertEqual(rec["index"], idx)
                self.assertIsInstance(rec["startTime"], float)
                self.assertIsInstance(rec["endTime"], float)
                self.assertLessEqual(rec["startTime"], rec["endTime"])
                self.assertIsInstance(rec["text"], str)
                self.assertTrue(len(rec["text"]) > 0)


if __name__ == "__main__":
    unittest.main()
