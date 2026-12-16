"""Regression tests for Issue #150 Part 1: Spine .skel handling and derivative-only flatten/prefix."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.asset_inventory import AssetInventory
from src.bundle_content_index import (
    INDEX_FORMAT_VERSION,
    BundleContentIndex,
    BundleContentProfile,
    BundleContentSummary,
    classify_text_asset_name,
)
from src.config import DownloadMode, ManifestType, RuntimeSettings
from src.dataminer import Dataminer
from src.delta_update import build_manifest_targets
from src.derivative_layout import (
    DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS,
    MAX_TEMP_OVERHEAD,
    WINDOWS_MAX_PATH,
    _layout_transaction_lock,
    enforce_windows_path_ceiling,
    sniff_skel_payload_extension,
)
from src.downloader import RobustDownloader
from src.files.bundle_file import BundleFile
from src.files.movie_file import MovieFile
from src.files.sound_file import SoundFile
from src.manifests.asset_manifest import Manifest
from src.preset_store import load_user_presets


class FakeUnityObject:
    def __init__(
        self,
        type_name: str,
        name: str,
        *,
        script: bytes | str = b"",
        path_id: int = 1,
        container: str | None = None,
        assets_file: Any = None,
    ) -> None:
        self.type = SimpleNamespace(name=type_name)
        self.path_id = path_id
        self.container = container
        self.assets_file = assets_file
        self.read_calls = 0
        raw_script = (
            script
            if isinstance(script, bytes)
            else script.encode("utf-8", errors="surrogateescape")
        )
        self._data = SimpleNamespace(
            m_Name=name,
            m_Script=raw_script,
            image=SimpleNamespace(save=lambda path, **_kw: Path(path).write_bytes(b"PNGDATA")),
        )

    def peek_name(self):
        return self._data.m_Name

    def read(self, check_read=True):
        self.read_calls += 1
        return self._data


class FakeUnityEnvironment:
    def __init__(self, objects) -> None:
        self.objects = objects


class SpineSkelAndFlattenTests(unittest.TestCase):
    def test_classifier_handles_cysp_skel_atlas_and_storydata_precedence(self) -> None:
        self.assertEqual(
            classify_text_asset_name("100101_CHARA_BASE.cysp", "spine_100101.unity3d"),
            BundleContentProfile.SPINE_ONLY.value,
        )
        self.assertEqual(
            classify_text_asset_name("hero.skel", "storydata_1001001.unity3d"),
            BundleContentProfile.SPINE_ONLY.value,
        )
        self.assertEqual(
            classify_text_asset_name("hero.skel.bytes", "storydata_1001001.unity3d"),
            BundleContentProfile.SPINE_ONLY.value,
        )
        # Loose substring ".cysp" in middle must no longer misclassify backups as Spine
        self.assertEqual(
            classify_text_asset_name("foo.cysp_backup", "misc_bundle.unity3d"),
            BundleContentProfile.TEXT_ONLY.value,
        )
        # .atlas / .atlas.txt stay text even inside a storydata bundle
        self.assertEqual(
            classify_text_asset_name("hero.atlas", "storydata_1001001.unity3d"),
            BundleContentProfile.TEXT_ONLY.value,
        )
        self.assertEqual(
            classify_text_asset_name("hero.atlas.txt", "storydata_1001001.unity3d"),
            BundleContentProfile.TEXT_ONLY.value,
        )
        self.assertEqual(
            classify_text_asset_name("storydata_1001001", "storydata_1001001.unity3d"),
            BundleContentProfile.STORY_ONLY.value,
        )
        self.assertEqual(
            BundleContentProfile.label(BundleContentProfile.SPINE_ONLY.value),
            "Spine (.cysp/.skel)",
        )

    def test_index_format_version_4_invalidates_stale_v3_cache(self) -> None:
        self.assertEqual(INDEX_FORMAT_VERSION, 6)
        with tempfile.TemporaryDirectory() as td:
            cache_path = Path(td) / ".kyouka_bundle_content_index.json"
            key = BundleContentIndex._key(
                "pool123",
                "a/spine_100101.unity3d",
                manifest_content_md5="0123456789abcdef0123456789abcdef",
            )
            cache_path.write_text(
                json.dumps(
                    {
                        "format_version": 3,
                        "bundles": {
                            key: {
                                "hash": "pool123",
                                "size": 100,
                                "path": "a/spine_100101.unity3d",
                                "name": "spine_100101.unity3d",
                                "manifest_content_md5": "0123456789abcdef0123456789abcdef",
                                "local_sha256": "",
                                "content": {"story_assets": 1, "text_assets": 0, "spine_assets": 0, "image_assets": 0},
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            idx = BundleContentIndex(cache_path)
            self.assertIsNone(
                idx.lookup(
                    "pool123",
                    100,
                    "a/spine_100101.unity3d",
                    manifest_content_md5="0123456789abcdef0123456789abcdef",
                )
            )

    def test_bounded_64_byte_skel_sniff_and_byte_exact_extraction(self) -> None:
        # 1. Valid Spine binary header (8-byte hash + length-prefixed "3.8.99")
        bin_skel = b"\x11\x22\x33\x44\x55\x66\x77\x88\x073.8.99\x00\x80\xff" + (b"\xfe" * 2048)
        ext, warn = sniff_skel_payload_extension(bin_skel)
        self.assertEqual(ext, ".skel")
        self.assertIsNone(warn)

        # 2. Valid JSON skeleton object
        json_skel = b'{\n  "skeleton": {"spine": "3.8.99"},\n  "bones": []\n}'
        ext_j, warn_j = sniff_skel_payload_extension(json_skel)
        self.assertEqual(ext_j, ".json")
        self.assertIsNone(warn_j)

        # 3. Unknown/ambiguous text payload -> .txt with warning, bytes untouched
        ambig = b"plain text notes without spine header"
        ext_a, warn_a = sniff_skel_payload_extension(ambig)
        self.assertEqual(ext_a, ".txt")
        self.assertIsNotNone(warn_a)

        # 4. End-to-end BundleFile extraction: .skel.bytes stripped, surrogateescape byte-exact, transitional union gate
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "a" / "spine" / "assetbundle" / "storydata_spine.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"bundle")

            # Raw bytes with invalid UTF-8 sequences decoded via surrogateescape (matching UnityPy)
            raw_binary = b"\x01\x02\x03\x04\x05\x06\x07\x08\x063.8.99\x80\x81\xff\x00\xfe"
            surrogate_str = raw_binary.decode("utf-8", errors="surrogateescape")

            obj_skel_bytes = FakeUnityObject(
                "TextAsset",
                "hero.skel.bytes",
                script=surrogate_str,
                path_id=10,
                container="assets/_elementsresources/resources/spine/hero.skel.bytes",
            )
            obj_skel_json = FakeUnityObject(
                "TextAsset",
                "boss.skel",
                script=json_skel,
                path_id=11,
                container="assets/_elementsresources/resources/spine/boss.skel",
            )
            obj_skel_ambig = FakeUnityObject(
                "TextAsset",
                "unknown.skel",
                script=ambig,
                path_id=12,
                container="assets/_elementsresources/resources/spine/unknown.skel",
            )
            obj_atlas = FakeUnityObject(
                "TextAsset",
                "hero.atlas",
                script=b"hero.png\nsize: 64,64\n",
                path_id=13,
                container="assets/_elementsresources/resources/spine/hero.atlas",
            )
            obj_cysp = FakeUnityObject(
                "TextAsset",
                "100101_CHARA_BASE.cysp",
                script=b"cysp\x00\x00\x00\x00",
                path_id=14,
                container="assets/_elementsresources/resources/spine/100101_CHARA_BASE.cysp",
            )

            # Transitional union gating: legacy preset has convert_text=True, convert_spine=False
            legacy_settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=True,
                convert_text=True,
                convert_spine=False,
                convert_storydata=False,
                convert_images=False,
            )
            bundle = AssetBundle.from_local(bundle_path, base_dir=root)
            env = FakeUnityEnvironment([obj_skel_bytes, obj_skel_json, obj_skel_ambig, obj_atlas, obj_cysp])
            logs: list[tuple[str, str]] = []
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                extracted, skipped, errors = bundle.extract_matching(
                    settings=legacy_settings,
                    on_log=lambda lvl, msg: logs.append((lvl, msg)),
                )
            self.assertEqual(errors, [])
            self.assertEqual(extracted, 4)  # hero.skel, boss.json, unknown.txt, hero.atlas.txt
            self.assertEqual(skipped, 1)  # .cysp stays gated by convert_spine=False

            self.assertEqual((root / "a" / "spine" / "hero.skel").read_bytes(), raw_binary)
            self.assertEqual((root / "a" / "spine" / "boss.json").read_bytes(), json_skel)
            self.assertEqual((root / "a" / "spine" / "unknown.txt").read_bytes(), ambig)
            self.assertEqual((root / "a" / "spine" / "hero.atlas.txt").read_bytes(), b"hero.png\nsize: 64,64\n")
            self.assertFalse((root / "a" / "spine" / "hero.skel.txt").exists())
            self.assertFalse((root / "a" / "spine" / "100101_CHARA_BASE.cysp").exists())
            self.assertTrue(any(lvl == "warn" and "unknown.skel" in msg for lvl, msg in logs))

    def test_legacy_preset_store_defaults_flatten_and_prefix_false(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            presets_file = Path(td) / "user_presets.json"
            presets_file.write_text(
                json.dumps(
                    [
                        {
                            "id": "legacy1",
                            "name": "Legacy 1.0.98",
                            "cdn_path_filter": "a/",
                            "manifest_filter": "story",
                            "convert_text": True,
                        }
                    ]
                ),
                encoding="utf-8",
            )
            loaded = load_user_presets(presets_file)
            self.assertEqual(len(loaded), 1)
            self.assertFalse(loaded[0]["flatten_extracted_output"])
            self.assertFalse(loaded[0]["prefix_extracted_filenames"])

    def test_flatten_prefix_derivative_only_collisions_case_idempotence_and_invariants(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Bundle 1 & Bundle 2 in different CDN paths, plus duplicate/case-only collisions inside Bundle 1
            b1_path = root / "a" / "unit" / "assetbundle" / "unit_alpha.unity3d"
            b2_path = root / "a" / "icon" / "assetbundle" / "icon_beta.unity3d"
            b1_path.parent.mkdir(parents=True)
            b2_path.parent.mkdir(parents=True)
            b1_bytes = b"raw-bundle-one"
            b2_bytes = b"raw-bundle-two"
            b1_path.write_bytes(b1_bytes)
            b2_path.write_bytes(b2_bytes)

            b1_objs = [
                FakeUnityObject("Texture2D", "Banner", path_id=101, container="assets/_elementsresources/resources/a/unit/Banner"),
                FakeUnityObject("Texture2D", "banner", path_id=102, container="assets/_elementsresources/resources/a/unit/banner"),
            ]
            b2_objs = [
                FakeUnityObject("Texture2D", "Banner", path_id=201, container="assets/_elementsresources/resources/a/icon/Banner"),
            ]

            settings_flat_only = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_images=True,
                flatten_extracted_output=True,
                prefix_extracted_filenames=False,
            )

            ab1 = AssetBundle("a/unit_alpha.unity3d", "tok1", len(b1_bytes), base_dir=root)
            ab2 = AssetBundle("a/icon_beta.unity3d", "tok2", len(b2_bytes), base_dir=root)
            # HARD INVARIANT: raw AssetBundle.path remains canonical!
            self.assertTrue(ab1.path.samefile(b1_path))
            self.assertTrue(ab2.path.samefile(b2_path))

            # HARD INVARIANT: Delta ManifestTarget.local_path remains canonical!
            manifest = Manifest("unit2_assetmanifest", "mhash", 10071800, ManifestType.ASSET, base_dir=root)
            manifest._files = [ab1]
            delta_targets = build_manifest_targets([manifest])
            self.assertEqual(delta_targets[0].local_path, "a/unit/assetbundle/unit_alpha.unity3d")

            # HARD INVARIANT: AssetInventory raw bundle identity remains canonical!
            inv = AssetInventory(root / ".kyouka_asset_inventory.sqlite3")
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda p: FakeUnityEnvironment(b1_objs if "alpha" in p else b2_objs))):
                _summary1, recs1 = ab1.inspect_bundle_details()
            inv.index_bundle(
                truth_version=10071800,
                manifest_name="unit2_assetmanifest",
                raw_path=ab1.raw_path,
                original_name=ab1.original_name,
                pool_token=ab1.hash,
                expected_size=len(b1_bytes),
                local_path=ab1.path,
                objects=recs1,
                manifest_content_md5=ab1.content_md5,
                expected_local_sha256=hashlib.sha256(b1_bytes).hexdigest(),
            )
            with closing(sqlite3.connect(inv.path)) as conn:
                row = conn.execute("SELECT raw_path, local_path FROM bundles").fetchone()
            self.assertEqual(row[0], "a/unit_alpha.unity3d")
            self.assertTrue(Path(row[1]).samefile(b1_path))

            # Run 1 extraction with Flatten ON -> all 3 distinct files exist in root without overwriting each other!
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda p: FakeUnityEnvironment(b1_objs if "alpha" in p else b2_objs))):
                ex1, sk1, er1 = ab1.extract_matching(settings=settings_flat_only)
                ex2, sk2, er2 = ab2.extract_matching(settings=settings_flat_only)
            self.assertEqual((ex1, sk1, er1), (2, 0, []))
            self.assertEqual((ex2, sk2, er2), (1, 0, []))
            pngs_run1 = sorted(p.name for p in root.glob("*.png"))
            self.assertEqual(len(pngs_run1), 3)
            self.assertEqual(len({n.casefold() for n in pngs_run1}), 3)

            # Run 2 (rerun idempotence + Skip mode): 0 re-extracted, 0 extra collision files!
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda p: FakeUnityEnvironment(b1_objs if "alpha" in p else b2_objs))):
                ex1_r2, sk1_r2, er1_r2 = ab1.extract_matching(settings=settings_flat_only)
                ex2_r2, sk2_r2, er2_r2 = ab2.extract_matching(settings=settings_flat_only)
            self.assertEqual((ex1_r2, sk1_r2, er1_r2), (0, 2, []))
            self.assertEqual((ex2_r2, sk2_r2, er2_r2), (0, 1, []))
            self.assertEqual(sorted(p.name for p in root.glob("*.png")), pngs_run1)

            # Prefix + Flatten mode writes <bundle_stem>__<filename>
            settings_flat_prefix = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_images=True,
                flatten_extracted_output=True,
                prefix_extracted_filenames=True,
            )
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda p: FakeUnityEnvironment([b2_objs[0]]))):
                ex_p, sk_p, er_p = ab2.extract_matching(settings=settings_flat_prefix)
            self.assertEqual((ex_p, sk_p, er_p), (1, 0, []))
            self.assertTrue((root / "icon_beta__Banner.png").is_file())

            # Two-run skip revalidation on Downloader keeps 0 re-downloaded!
            dl = RobustDownloader(settings_flat_only)
            try:
                self.assertEqual(
                    dl.download("https://cdn.invalid/unused", ab1.path, expected_size=len(b1_bytes)),
                    "skipped",
                )
            finally:
                dl.close()
            self.assertEqual(b1_path.read_bytes(), b1_bytes)
            self.assertEqual(b2_path.read_bytes(), b2_bytes)

    def test_windows_reserved_names_and_260_char_ceiling(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            parent = SimpleNamespace(
                path=root / "a" / "assetbundle" / "b.unity3d",
                name="b.unity3d",
                raw_path="a/b.unity3d",
                base_dir=root,
            )
            settings_flat = RuntimeSettings(
                output_dir=str(root),
                enable_convert=True,
                convert_text=True,
                flatten_extracted_output=True,
            )
            for reserved in ("CON", "AUX", "NUL", "COM1", "LPT9"):
                obj = FakeUnityObject("TextAsset", reserved, script=b"hi", path_id=50)
                bf = BundleFile(parent, obj)
                with self.subTest(reserved=reserved):
                    with self.assertRaisesRegex(ValueError, "reserved device names"):
                        bf.resolve_target_path(settings=settings_flat, claim=False)

            # Near-260-char target directory + long filename must truncate safely below 259 including temp overhead
            deep_dir = root / ("d" * 120)
            deep_dir.mkdir(parents=True)
            long_name = ("very_long_asset_name_" * 6) + ".json"
            safe = enforce_windows_path_ceiling(
                deep_dir,
                long_name,
                source_identity="bundle|a/long.unity3d|99|TextAsset",
            )
            full_len = len(str((deep_dir / safe).resolve()))
            self.assertLessEqual(full_len + MAX_TEMP_OVERHEAD, WINDOWS_MAX_PATH)
            self.assertTrue(safe.endswith(".json"))

    def test_sound_and_movie_flatten_prefix_and_two_run_skip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            awb_path = root / "v" / "vo_navi" / "awb" / "vo_navi.awb"
            usm_path = root / "m" / "movie_01" / "usm" / "movie_01.usm"
            awb_path.parent.mkdir(parents=True)
            usm_path.parent.mkdir(parents=True)
            awb_path.write_bytes(b"AWB")
            usm_path.write_bytes(b"USM")

            fake_vgm = root / "vgmstream-cli.exe"
            fake_usm = root / "UsmToolkit.exe"
            fake_vgm.write_bytes(b"exe")
            fake_usm.write_bytes(b"exe")

            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_audio=True,
                convert_video=True,
                vgmstream_path=str(fake_vgm),
                usmtoolkit_path=str(fake_usm),
                flatten_extracted_output=True,
                prefix_extracted_filenames=True,
            )

            sf = SoundFile("v/vo_navi/awb/vo_navi.awb", "h1", 3, base_dir=root, raw_path="v/vo_navi.awb")
            mf = MovieFile("m/movie_01/usm/movie_01.usm", "h2", 3, base_dir=root, raw_path="m/movie_01.usm")
            self.assertEqual(sf.path, awb_path)
            self.assertEqual(mf.path, usm_path)

            def fake_run_proc(cmd, **_kw):
                cmd_str = " ".join(cmd)
                if "vgmstream" in cmd_str:
                    out_pat = Path(cmd[-1])
                    (out_pat.parent / "vo_navi;1.wav").write_bytes(b"WAVDATA")
                else:
                    out_dir = Path(cmd[cmd.index("-o") + 1])
                    (out_dir / "movie_01.mp4").write_bytes(b"MP4DATA")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with (
                patch("src.files.sound_file.run_external_process", side_effect=fake_run_proc),
                patch("src.files.movie_file.run_external_process", side_effect=fake_run_proc),
            ):
                self.assertEqual(sf.convert(settings=settings), "converted")
                self.assertEqual(mf.convert(settings=settings), "converted")
                self.assertTrue((root / "vo_navi__vo_navi.wav").is_file())
                self.assertTrue((root / "movie_01__movie_01.mp4").is_file())

                # Run 2 Skip mode -> skips without invoking external tools again!
                with (
                    patch("src.files.sound_file.run_external_process", side_effect=AssertionError("should skip")),
                    patch("src.files.movie_file.run_external_process", side_effect=AssertionError("should skip")),
                ):
                    self.assertEqual(sf.convert(settings=settings), "skipped")
                    self.assertEqual(mf.convert(settings=settings), "skipped")

    def test_two_bundles_with_same_skel_name_both_extract_when_flattened(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            b1_path = root / "a" / "unit" / "assetbundle" / "u1.unity3d"
            b2_path = root / "a" / "icon" / "assetbundle" / "u2.unity3d"
            b1_path.parent.mkdir(parents=True)
            b2_path.parent.mkdir(parents=True)
            b1_path.write_bytes(b"bundle1")
            b2_path.write_bytes(b"bundle2")

            skel1 = b"\x01\x02\x03\x04\x05\x06\x07\x08\x063.8.99\x00one"
            skel2 = b"\x01\x02\x03\x04\x05\x06\x07\x08\x063.8.99\x00two"
            obj1 = FakeUnityObject(
                "TextAsset",
                "hero.skel",
                script=skel1,
                path_id=10,
                container="assets/_elementsresources/resources/spine/u1/hero.skel",
            )
            obj2 = FakeUnityObject(
                "TextAsset",
                "hero.skel",
                script=skel2,
                path_id=10,
                container="assets/_elementsresources/resources/spine/u2/hero.skel",
            )

            ab1 = AssetBundle("a/unit/u1.unity3d", "t1", 7, base_dir=root)
            ab2 = AssetBundle("a/icon/u2.unity3d", "t2", 7, base_dir=root)
            ab1._local_override = b1_path
            ab2._local_override = b2_path

            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_spine=True,
                flatten_extracted_output=True,
                prefix_extracted_filenames=False,
            )

            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda p: FakeUnityEnvironment([obj1] if Path(p).name == "u1.unity3d" else [obj2])),
            ):
                ex1, sk1, er1 = ab1.extract_matching(settings=settings)
                ex2, sk2, er2 = ab2.extract_matching(settings=settings)

            self.assertEqual((ex1, sk1, er1), (1, 0, []))
            self.assertEqual((ex2, sk2, er2), (1, 0, []))
            skels = sorted(root.glob("*.skel"))
            self.assertEqual(len(skels), 2)
            self.assertTrue((root / "hero.skel").is_file())
            self.assertEqual((root / "hero.skel").read_bytes(), skel1)
            disambig = [p for p in skels if p.name != "hero.skel"]
            self.assertEqual(len(disambig), 1)
            self.assertTrue(disambig[0].name.startswith("hero__"))
            self.assertEqual(disambig[0].read_bytes(), skel2)

            # Rerun in Skip mode skips both cleanly without creating duplicates
            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda p: FakeUnityEnvironment([obj1] if Path(p).name == "u1.unity3d" else [obj2])),
            ):
                self.assertEqual(ab1.extract_matching(settings=settings), (0, 1, []))
                self.assertEqual(ab2.extract_matching(settings=settings), (0, 1, []))
            self.assertEqual(sorted(p.name for p in root.glob("*.skel")), [p.name for p in skels])

    def test_flattened_same_stem_awb_files_from_different_dirs_both_convert_and_skip_on_rerun(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            awb1 = root / "v" / "dir1" / "awb" / "vo_1001.awb"
            awb2 = root / "v" / "dir2" / "awb" / "vo_1001.awb"
            awb1.parent.mkdir(parents=True)
            awb2.parent.mkdir(parents=True)
            awb1.write_bytes(b"AWB1")
            awb2.write_bytes(b"AWB2")

            fake_vgm = root / "vgmstream-cli.exe"
            fake_vgm.write_bytes(b"exe")

            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_audio=True,
                vgmstream_path=str(fake_vgm),
                flatten_extracted_output=True,
                prefix_extracted_filenames=False,
            )

            sf1 = SoundFile("v/dir1/awb/vo_1001.awb", "h1", 4, base_dir=root, raw_path="v/dir1/vo_1001.awb")
            sf2 = SoundFile("v/dir2/awb/vo_1001.awb", "h2", 4, base_dir=root, raw_path="v/dir2/vo_1001.awb")

            def fake_run_proc(cmd, **_kw):
                out_pat = Path(cmd[-1])
                src_awb = Path(cmd[3])
                tag = b"WAV_ONE" if "dir1" in str(src_awb) else b"WAV_TWO"
                (out_pat.parent / "vo_1001;1.wav").write_bytes(tag)
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch("src.files.sound_file.run_external_process", side_effect=fake_run_proc):
                self.assertEqual(sf1.convert(settings=settings), "converted")
                self.assertEqual(sf2.convert(settings=settings), "converted")

            wavs = sorted(root.glob("*.wav"))
            self.assertEqual(len(wavs), 2)
            self.assertTrue((root / "vo_1001.wav").is_file())
            self.assertEqual((root / "vo_1001.wav").read_bytes(), b"WAV_ONE")
            disambig = [p for p in wavs if p.name != "vo_1001.wav"]
            self.assertEqual(len(disambig), 1)
            self.assertTrue(disambig[0].name.startswith("vo_1001__"))
            self.assertEqual(disambig[0].read_bytes(), b"WAV_TWO")

            # Run 2 Skip mode skips both without invoking vgmstream again
            with patch(
                "src.files.sound_file.run_external_process",
                side_effect=AssertionError("should skip"),
            ):
                self.assertEqual(sf1.convert(settings=settings), "skipped")
                self.assertEqual(sf2.convert(settings=settings), "skipped")

    def test_layout_transaction_lock_times_out_on_contention(self) -> None:
        import multiprocessing

        self.assertGreaterEqual(DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS, 5.0)
        with tempfile.TemporaryDirectory() as td:
            state_path = Path(td) / ".kyouka_derivative_layout.json"
            ctx = multiprocessing.get_context("spawn")
            acquired = ctx.Event()
            release = ctx.Event()
            proc = ctx.Process(
                target=_hold_layout_lock_for_test,
                args=(str(state_path), acquired, release),
            )
            proc.start()
            try:
                self.assertTrue(acquired.wait(timeout=10.0))
                with self.assertRaises(TimeoutError):
                    with _layout_transaction_lock(state_path, timeout=0.1):
                        pass
            finally:
                release.set()
                proc.join(timeout=10.0)

    def test_same_named_same_type_same_path_id_objects_in_one_bundle_flatten_and_rerun(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "a" / "unit" / "assetbundle" / "multi_sf.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"multi-sf-bundle")

            obj_sf1 = FakeUnityObject(
                "TextAsset",
                "shared_note",
                script=b"from-sf-one",
                path_id=42,
                container="assets/_elementsresources/resources/a/unit/shared_note.txt",
                assets_file=SimpleNamespace(name="CAB-sf-alpha"),
            )
            obj_sf2 = FakeUnityObject(
                "TextAsset",
                "shared_note",
                script=b"from-sf-two",
                path_id=42,
                container="assets/_elementsresources/resources/a/unit/shared_note.txt",
                assets_file=SimpleNamespace(name="CAB-sf-beta"),
            )

            ab = AssetBundle("a/multi_sf.unity3d", "tok_msf", 15, base_dir=root)
            ab._local_override = bundle_path

            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP.value,
                enable_convert=True,
                convert_text=True,
                flatten_extracted_output=True,
                prefix_extracted_filenames=False,
            )

            env = FakeUnityEnvironment([obj_sf1, obj_sf2])
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex1, sk1, er1 = ab.extract_matching(settings=settings)

            self.assertEqual((ex1, sk1, er1), (2, 0, []))
            txts = sorted(root.glob("*.txt"))
            self.assertEqual(len(txts), 2)
            self.assertEqual({p.read_bytes() for p in txts}, {b"from-sf-one", b"from-sf-two"})
            self.assertTrue((root / "shared_note.txt").is_file())
            disambig = [p for p in txts if p.name != "shared_note.txt"]
            self.assertEqual(len(disambig), 1)
            self.assertTrue(disambig[0].name.startswith("shared_note__"))

            # Rerun in Skip mode -> 0 extracted, 2 skipped, no extra collision files
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: env)):
                ex2, sk2, er2 = ab.extract_matching(settings=settings)

            self.assertEqual((ex2, sk2, er2), (0, 2, []))
            self.assertEqual(sorted(p.name for p in root.glob("*.txt")), [p.name for p in txts])


def _hold_layout_lock_for_test(state_path_str: str, acquired, release) -> None:
    with _layout_transaction_lock(Path(state_path_str), timeout=5.0):
        acquired.set()
        release.wait(timeout=15.0)


if __name__ == "__main__":
    unittest.main()
