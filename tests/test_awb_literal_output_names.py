"""Regression coverage for literal AWB output filenames."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.config import RuntimeSettings
from src.files.sound_file import SoundFile


class SoundFileLiteralNameTests(unittest.TestCase):
    def _settings_and_tool(self, root: Path) -> tuple[RuntimeSettings, Path]:
        tool = root / "vgmstream-cli.exe"
        tool.write_bytes(b"tool")
        settings = RuntimeSettings(enable_convert=True, convert_audio=True)
        return settings, tool

    def test_bracketed_awb_name_discovers_and_renames_all_subsongs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "voice[1].awb"
            raw.write_bytes(b"raw-awb")
            settings, tool = self._settings_and_tool(root)
            sound = SoundFile.from_local(raw)

            def fake_vgmstream(cmd, **_kwargs):
                staging_dir = Path(cmd[-1]).parent
                (staging_dir / "voice[1];1.wav").write_bytes(b"track-one")
                (staging_dir / "voice[1];2.wav").write_bytes(b"track-two")
                (staging_dir / "voice[1];3.wav").write_bytes(b"track-three")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with (
                patch.object(settings, "resolve_vgmstream_path", return_value=tool),
                patch("src.files.sound_file.run_external_process", side_effect=fake_vgmstream),
            ):
                result = sound.convert(settings=settings)

            self.assertEqual(result, "converted")
            self.assertEqual((root / "voice[1].wav").read_bytes(), b"track-one")
            self.assertEqual((root / "voice[1]_1.wav").read_bytes(), b"track-two")
            self.assertEqual((root / "voice[1]_2.wav").read_bytes(), b"track-three")
            self.assertFalse((root / "voice[1];1.wav").exists())
            self.assertFalse((root / "voice[1];2.wav").exists())
            self.assertFalse((root / "voice[1];3.wav").exists())
            self.assertEqual(raw.read_bytes(), b"raw-awb")

    def test_bracketed_awb_name_skips_when_later_subsong_already_exists(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "voice[1].awb"
            raw.write_bytes(b"raw-awb")
            existing = root / "voice[1]_2.wav"
            existing.write_bytes(b"track-three")
            settings, tool = self._settings_and_tool(root)
            sound = SoundFile.from_local(raw)

            with (
                patch.object(settings, "resolve_vgmstream_path", return_value=tool),
                patch("src.files.sound_file.run_external_process") as run,
            ):
                result = sound.convert(settings=settings)

            self.assertEqual(result, "skipped")
            run.assert_not_called()
            self.assertEqual(existing.read_bytes(), b"track-three")


if __name__ == "__main__":
    unittest.main()
