from __future__ import annotations

import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from src.cysp2skel import Cysp2Skel


class CyspDefaultBaseCacheTests(unittest.TestCase):
    def test_default_base_cache_is_scoped_to_each_output_directory_instance(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first_dir = root / "output-a"
            second_dir = root / "output-b"
            first_dir.mkdir()
            second_dir.mkdir()
            first = Cysp2Skel(first_dir, object())
            second = Cysp2Skel(second_dir, object())
            calls: list[Cysp2Skel] = []

            def fake_get_base(instance: Cysp2Skel, _str_id: str) -> BytesIO:
                calls.append(instance)
                if instance is first:
                    instance._current_base_animation_count = 3
                    instance._current_animation_count_index = 7
                    return BytesIO(b"default-base-a")
                instance._current_base_animation_count = 9
                instance._current_animation_count_index = 11
                return BytesIO(b"default-base-b")

            with patch.object(
                Cysp2Skel,
                "_get_base",
                autospec=True,
                side_effect=fake_get_base,
            ):
                first_base = first.get_default_base()
                self.assertEqual(first_base.read(), b"default-base-a")

                # Reusing the same instance rewinds and reuses its own cached buffer.
                first_base_again = first.get_default_base()
                self.assertIs(first_base_again, first_base)
                self.assertEqual(first_base_again.read(), b"default-base-a")

                # A new output directory must not inherit the first instance's bytes.
                second_base = second.get_default_base()
                self.assertIsNot(second_base, first_base)
                self.assertEqual(second_base.read(), b"default-base-b")

                self.assertEqual(first._current_base_animation_count, 3)
                self.assertEqual(first._current_animation_count_index, 7)
                self.assertEqual(second._current_base_animation_count, 9)
                self.assertEqual(second._current_animation_count_index, 11)

            self.assertEqual(calls, [first, second])


if __name__ == "__main__":
    unittest.main()
