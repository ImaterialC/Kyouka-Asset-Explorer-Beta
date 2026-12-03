from __future__ import annotations

import struct
import unittest

from src.story_deserializer import CommandId, deserialize_story, deserialize_story_raw


class StoryDeserializerTruncationTests(unittest.TestCase):
    def test_truncated_positive_argument_length_raises_instead_of_dropping_command(self) -> None:
        # Command 6 is PRINT. The argument declares five bytes but only two remain.
        sample = struct.pack(">H", CommandId.PRINT.value)
        sample += struct.pack(">l", 5)
        sample += b"hi"

        with self.assertRaisesRegex(
            ValueError,
            r"Truncated Story command 6 argument.*declared 5 byte\(s\), only 2 remain",
        ):
            deserialize_story_raw(sample)

        with self.assertRaises(ValueError):
            deserialize_story(sample)

    def test_complete_argument_and_zero_length_terminator_remain_valid(self) -> None:
        sample = struct.pack(">H", CommandId.PRINT.value)
        sample += struct.pack(">l", 3)
        sample += b"abc"
        sample += struct.pack(">l", 0)

        self.assertEqual(
            deserialize_story_raw(sample),
            [(CommandId.PRINT, ["abc"])],
        )


if __name__ == "__main__":
    unittest.main()
