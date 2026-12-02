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


if __name__ == "__main__":
    unittest.main()
