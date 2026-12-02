from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.asset_bundle import AssetBundle
from src.files.bundle_file import BundleFile
from src.files.movie_file import MovieFile
from src.files.sound_file import SoundFile
from src.path_safety import resolve_output_path


class OutputPathSafetyTests(unittest.TestCase):
    def test_resolves_safe_manifest_relative_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(
                resolve_output_path(root, "a/storydata/assetbundle/story.unity3d"),
                root / "a" / "storydata" / "assetbundle" / "story.unity3d",
            )
            self.assertEqual(
                resolve_output_path(root, Path("v/awb/voice.awb")),
                root / "v" / "awb" / "voice.awb",
            )

    def test_rejects_parent_traversal_absolute_and_windows_drive_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for untrusted in (
                "../outside/file.awb",
                "a/../../outside/file.unity3d",
                "/tmp/outside/file.usm",
                "C:/outside/file.awb",
                "//server/share/file.awb",
            ):
                with self.subTest(path=untrusted):
                    with self.assertRaises(ValueError):
                        resolve_output_path(root, untrusted)

    def test_rejects_symlink_escape_when_platform_allows_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "output"
            outside = Path(temp) / "outside"
            root.mkdir()
            outside.mkdir()
            link = root / "redirect"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are not available on this runner.")
            with self.assertRaises(ValueError):
                resolve_output_path(root, "redirect/escaped.txt")

    def test_manifest_file_paths_reject_traversal_but_local_overrides_remain_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            items = (
                AssetBundle("../escape.unity3d", "token", base_dir=root),
                SoundFile("../escape.awb", "token", base_dir=root),
                MovieFile("../escape.usm", "token", base_dir=root),
            )
            for item in items:
                with self.subTest(kind=type(item).__name__):
                    with self.assertRaises(ValueError):
                        _ = item.path

            local_file = root.parent / "explicit-local-input.awb"
            self.assertEqual(SoundFile.from_local(local_file).path, local_file)

    def test_unity_container_path_cannot_escape_output_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            parent = SimpleNamespace(
                path=root / "a" / "assetbundle" / "bundle.unity3d",
                name="bundle.unity3d",
                base_dir=root,
            )

            class UntrustedContainerObject:
                type = SimpleNamespace(name="TextAsset")
                path_id = 42
                container = "assets/_elementsresources/resources/../../../../outside/label"

                @staticmethod
                def read():
                    return SimpleNamespace(m_Name="label", m_Script=b"text")

            # BundleFile construction is intentionally lazy: reject the
            # untrusted container when its output path is actually requested.
            bundle_file = BundleFile(parent, UntrustedContainerObject())
            with self.assertRaises(ValueError):
                _ = bundle_file.path



    def test_rejects_windows_reserved_device_names_in_any_component(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for untrusted in (
                "CON",
                "a/NUL.txt",
                "aux/file.bin",
                "com1.log",
                "LPT9",
                "a/conin$/input.txt",
                "conout$.txt",
                "COM¹.dat",
                "lpt³.log",
            ):
                with self.subTest(path=untrusted):
                    with self.assertRaises(ValueError):
                        resolve_output_path(root, untrusted)

    def test_rejects_windows_invalid_characters_and_trailing_dot_or_space(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            invalid_paths = (
                "a/file.",
                "a/file ",
                "a/folder /file.txt",
                "a/file.txt:alternate-stream",
                "a/bad?name.txt",
                "a/bad:name.txt",
                "a/bad<name>.txt",
                "a/bad" + chr(1) + "name.txt",
            )
            for untrusted in invalid_paths:
                with self.subTest(path=untrusted):
                    with self.assertRaises(ValueError):
                        resolve_output_path(root, untrusted)

    def test_bundle_without_container_validates_internal_output_filename(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            parent = SimpleNamespace(
                path=root / "a" / "assetbundle" / "bundle.unity3d",
                name="bundle.unity3d",
                base_dir=root,
            )

            class UncontainedNameObject:
                type = SimpleNamespace(name="TextAsset")
                path_id = 7

                @staticmethod
                def read():
                    return SimpleNamespace(m_Name="CON", m_Script=b"text")

            bundle_file = BundleFile(parent, UncontainedNameObject())
            with self.assertRaisesRegex(ValueError, "reserved device names"):
                _ = bundle_file.path

    def test_bundle_without_container_keeps_a_safe_fallback_filename(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            parent = SimpleNamespace(
                path=root / "a" / "assetbundle" / "bundle.unity3d",
                name="bundle.unity3d",
                base_dir=root,
            )

            class SafeNameObject:
                type = SimpleNamespace(name="TextAsset")
                path_id = 8

                @staticmethod
                def read():
                    return SimpleNamespace(m_Name="story_label", m_Script=b"text")

            bundle_file = BundleFile(parent, SafeNameObject())
            self.assertEqual(bundle_file.path, root / "a" / "story_label.txt")


    def test_keeps_non_reserved_similar_names_valid(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for safe_path in (
                "a/conductor.txt",
                "a/com10.txt",
                "a/lpt0.txt",
                "a/.hidden",
            ):
                with self.subTest(path=safe_path):
                    self.assertEqual(
                        resolve_output_path(root, safe_path),
                        root.joinpath(*safe_path.split("/")),
                    )


if __name__ == "__main__":
    unittest.main()
