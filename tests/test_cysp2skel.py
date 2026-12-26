from __future__ import annotations

import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from src.cysp2skel import (
    Cysp2Skel,
    _read_cysp_animation_count,
    _read_cysp_animation_table,
    _read_varint,
)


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


def _write_cysp(path: Path, animation_count: int, payload: bytes = b"payload") -> None:
    """Write the minimal header/animation-table layout consumed by Cysp2Skel."""
    remaining = animation_count
    encoded = bytearray()
    while remaining >= 0x80:
        encoded.append((remaining & 0x7F) | 0x80)
        remaining >>= 7
    encoded.append(remaining)

    payload_offset = (animation_count + 1) * 32
    header = bytes(12) + bytes(encoded)
    if len(header) > payload_offset:
        raise ValueError("Test fixture header does not fit before payload.")
    path.write_bytes(header + bytes(payload_offset - len(header)) + payload)


def _make_skeleton_fixture(
    root: Path, *, base_count: int, common_count: int, unit_count: int
) -> None:
    _write_cysp(root / "000000_CHARA_BASE.cysp", 0, b"base")
    _write_cysp(root / "000000_DEAR.cysp", base_count, b"dear")
    _write_cysp(root / "01_COMMON_BATTLE.cysp", common_count, b"common")
    _write_cysp(root / "100101_BATTLE.cysp", unit_count, b"unit")


class CyspAnimationCountTests(unittest.TestCase):
    def test_base_part_cannot_escape_root(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "cysp"
            root.mkdir()
            _write_cysp(root / "000000_CHARA_BASE.cysp", 0)
            outside = Path(td) / "outside.cysp"
            _write_cysp(outside, 1)
            try:
                (root / "000000_DEAR.cysp").symlink_to(outside)
            except OSError as exc:
                self.skipTest(str(exc))
            with self.assertRaisesRegex(ValueError, "outside"):
                Cysp2Skel(root, object()).get_default_base()

    def test_file_and_aggregate_caps_include_cached_base(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _make_skeleton_fixture(root, base_count=0, common_count=0, unit_count=0)
            converter = Cysp2Skel(root, object())
            with patch("src.cysp2skel.MAX_CYSP_FILE_BYTES", 35), self.assertRaisesRegex(
                ValueError, "byte limit"
            ):
                converter.get_default_base()
            converter.get_default_base()
            units = {"100101": {"motion_type": "1", "prefab_id": "100101"}}
            with patch.object(Cysp2Skel, "_unit_class_data", units), patch(
                "src.cysp2skel.MAX_CYSP_TOTAL_BYTES", 145
            ), self.assertRaisesRegex(ValueError, "byte limit"):
                converter.get_skeleton_buffer(100101)

    def test_base_animation_count_accepts_the_one_byte_maximum(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_cysp(root / "000000_CHARA_BASE.cysp", 0, b"base")
            _write_cysp(root / "000000_DEAR.cysp", 255, b"dear")

            converter = Cysp2Skel(root, object())
            base = converter._get_base("000000")
            data = base.read()

            self.assertEqual(
                data[converter._current_animation_count_index],
                255,
            )

    def test_base_animation_count_rejects_256_instead_of_wrapping(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_cysp(root / "000000_CHARA_BASE.cysp", 0, b"base")
            _write_cysp(root / "000000_DEAR.cysp", 256, b"dear")

            converter = Cysp2Skel(root, object())
            with self.assertRaisesRegex(ValueError, r"256.*0 through 255"):
                converter._get_base("000000")

    def test_combined_unit_animation_count_accepts_255(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _make_skeleton_fixture(
                root,
                base_count=200,
                common_count=30,
                unit_count=25,
            )
            converter = Cysp2Skel(root, object())
            unit_data = {
                "100101": {
                    "motion_type": "1",
                    "prefab_id": "100101",
                    "prefab_id_battle": "100101",
                }
            }

            with patch.object(Cysp2Skel, "_unit_class_data", unit_data):
                result = converter.get_skeleton_buffer(100101)

            self.assertIsNotNone(result)
            assert result is not None
            data = result.read()
            self.assertEqual(
                data[converter._current_animation_count_index],
                255,
            )

    def test_combined_unit_animation_count_rejects_256_instead_of_wrapping(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _make_skeleton_fixture(
                root,
                base_count=200,
                common_count=30,
                unit_count=26,
            )
            converter = Cysp2Skel(root, object())
            unit_data = {
                "100101": {
                    "motion_type": "1",
                    "prefab_id": "100101",
                    "prefab_id_battle": "100101",
                }
            }

            with patch.object(
                Cysp2Skel, "_unit_class_data", unit_data
            ), self.assertRaisesRegex(ValueError, r"256.*0 through 255"):
                converter.get_skeleton_buffer(100101)



class CyspVarintValidationTests(unittest.TestCase):
    def test_truncated_varints_raise_a_clear_value_error(self) -> None:
        for payload in (b"", bytes((0x80,)), bytes((0x80, 0x80, 0x80, 0x80))):
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, "Unexpected end of CYSP data"):
                    _read_varint(BytesIO(payload))

    def test_varint_rejects_a_sixth_byte_continuation(self) -> None:
        with self.assertRaisesRegex(ValueError, "five-byte limit"):
            _read_varint(BytesIO(bytes((0x80,) * 5)))

    def test_varint_rejects_values_outside_the_32_bit_range(self) -> None:
        with self.assertRaisesRegex(ValueError, "32-bit range"):
            _read_varint(BytesIO(bytes((0x80, 0x80, 0x80, 0x80, 0x10))))

    def test_cysp_count_rejects_a_negative_decoded_varint(self) -> None:
        invalid_negative_one = bytes((0xFF, 0xFF, 0xFF, 0xFF, 0x0F))
        with self.assertRaisesRegex(ValueError, "negative animation count"):
            _read_cysp_animation_count(
                BytesIO(invalid_negative_one),
                source="negative.cysp",
            )

    def test_truncated_animation_table_is_rejected_with_source_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "truncated_table.cysp"
            # Count 2 declares three 32-byte animation records (96 bytes),
            # but the file ends before the required table offset.
            source.write_bytes(bytes(12) + bytes((2,)) + bytes(15))
            with source.open("rb") as stream:
                stream.seek(12)
                with self.assertRaisesRegex(
                    ValueError,
                    r"Invalid animation table in truncated_table[.]cysp: count 2",
                ):
                    _read_cysp_animation_table(stream, source=source.name)

    def test_truncated_cysp_count_error_identifies_the_source_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "000000_CHARA_BASE.cysp"
            source.write_bytes(bytes(12) + bytes((0x80,)))

            converter = Cysp2Skel(root, object())
            with self.assertRaisesRegex(
                ValueError,
                r"Invalid animation count in 000000_CHARA_BASE[.]cysp",
            ):
                converter._get_base("000000")


class CyspInputPathSafetyTests(unittest.TestCase):
    def test_master_db_prefab_path_components_are_rejected(self) -> None:
        invalid_ids = ("../outside", r"..\\outside", "/absolute", "C:\\outside", "")
        for identifier in invalid_ids:
            with self.subTest(identifier=identifier), tempfile.TemporaryDirectory() as temp_dir:
                converter = Cysp2Skel(temp_dir, object())
                with patch.object(
                    Cysp2Skel,
                    "_unit_class_data",
                    {
                        "100101": {
                            "motion_type": "1",
                            "prefab_id": identifier,
                            "prefab_id_battle": "100101",
                        }
                    },
                ):
                    result = converter.get_skeleton_buffer(100101)
                self.assertIsNone(result)
                self.assertIn("prefab_id", converter.last_error)
                self.assertFalse((Path(temp_dir) / "000000_CHARA_BASE.cysp").exists())

    def test_master_db_motion_type_path_components_are_rejected(self) -> None:
        invalid_types = ("../outside", r"..\\outside", "/absolute", "C:\\outside", "")
        for identifier in invalid_types:
            with self.subTest(identifier=identifier), tempfile.TemporaryDirectory() as temp_dir:
                converter = Cysp2Skel(temp_dir, object())
                with patch.object(
                    Cysp2Skel,
                    "_unit_class_data",
                    {
                        "100101": {
                            "motion_type": identifier,
                            "prefab_id": "100101",
                            "prefab_id_battle": "100101",
                        }
                    },
                ):
                    result = converter.get_skeleton_buffer(100101)
                self.assertIsNone(result)
                self.assertIn("motion_type", converter.last_error)
                self.assertFalse((Path(temp_dir) / "000000_CHARA_BASE.cysp").exists())

    def test_cysp_input_symlink_cannot_escape_asset_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "assets"
            outside = Path(temp_dir) / "outside"
            root.mkdir()
            outside.mkdir()
            _write_cysp(root / "000000_CHARA_BASE.cysp", 0, b"base")
            target = outside / "01_COMMON_BATTLE.cysp"
            _write_cysp(target, 0, b"outside")
            link = root / "01_COMMON_BATTLE.cysp"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"Symlink creation is unavailable: {exc}")

            converter = Cysp2Skel(root, object())
            with patch.object(
                Cysp2Skel,
                "_unit_class_data",
                {
                    "100101": {
                        "motion_type": "1",
                        "prefab_id": "100101",
                        "prefab_id_battle": "100101",
                    }
                },
            ):
                result = converter.get_skeleton_buffer(100101)

            self.assertIsNone(result)
            self.assertIn("outside the CYSP asset directory", converter.last_error)


if __name__ == "__main__":
    unittest.main()
