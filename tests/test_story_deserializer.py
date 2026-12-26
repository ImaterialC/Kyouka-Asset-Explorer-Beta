from __future__ import annotations

import base64
import struct
import unittest
from unittest.mock import patch

import src.story_deserializer as story
from src.story_deserializer import CommandId, deserialize_story, deserialize_story_raw


class StoryDeserializerTruncationTests(unittest.TestCase):
    def test_streaming_argument_and_field_caps_stop_before_excess_decodes(self) -> None:
        arg = struct.pack(">i", 4) + b"eA=="
        opcode = struct.pack(">H", CommandId.PRINT.value)
        one = opcode + arg + bytes(4)
        many = opcode + arg * 5000 + bytes(4)
        for data, limits, calls, reason in (
            (many, {"max_arguments_per_command": 64}, 64, "max_arguments"),
            (one + many, {"max_total_arguments": 3}, 3, "max_arguments"),
            (many, {"max_fields": 1}, 2, "max_fields"),
        ):
            with patch.object(story, "_decode_story_argument_strict",
                              wraps=story._decode_story_argument_strict) as decode:
                result = story.extract_story_command_texts(
                    data, collect_commands=False, include_non_japanese=True, **limits
                )
            self.assertEqual(decode.call_count, calls)
            self.assertEqual(result.truncation_reasons, (reason,))
            self.assertFalse(result.total_commands_exact)
            self.assertFalse(result.commands)
        exact = story.extract_story_command_texts(
            one, max_arguments_per_command=1, max_total_arguments=1, max_fields=1,
            include_non_japanese=True, collect_commands=False,
        )
        self.assertFalse(exact.truncated)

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

    def test_zero_argument_known_and_unknown_commands_are_preserved(self) -> None:
        sample = (
            struct.pack(">H", CommandId.BUSTUP.value)
            + struct.pack(">i", 0)
            + struct.pack(">H", 65001)
            + struct.pack(">i", 0)
        )
        commands = deserialize_story_raw(sample)
        self.assertEqual(commands, [(CommandId.BUSTUP, []), (CommandId(65001), [])])
        self.assertEqual(commands[1][0].name, "UNKNOWN_65001")

    def test_command_id_without_terminator_is_not_misclassified_as_zero_argument(self) -> None:
        self.assertEqual(
            deserialize_story_raw(struct.pack(">H", CommandId.BUSTUP.value)),
            [],
        )


class UnknownStoryCommandIdTests(unittest.TestCase):
    def test_unknown_numeric_ids_are_preserved_and_named(self) -> None:
        for numeric_id in (111, 112, 65535):
            with self.subTest(numeric_id=numeric_id):
                encoded = base64.b64encode(b"payload")
                sample = (
                    struct.pack(">H", numeric_id)
                    + struct.pack(">i", len(encoded))
                    + encoded
                    + struct.pack(">i", 0)
                )
                command_id, arguments = deserialize_story_raw(sample)[0]
                self.assertEqual(command_id.value, numeric_id)
                self.assertEqual(command_id.name, f"UNKNOWN_{numeric_id}")
                self.assertEqual(arguments, ["payload"])
                self.assertIs(command_id, deserialize_story_raw(sample)[0][0])

    def test_unknown_command_does_not_break_high_level_story_parsing(self) -> None:
        encoded = base64.b64encode(b"future")
        sample = (
            struct.pack(">H", 65000)
            + struct.pack(">i", len(encoded))
            + encoded
            + struct.pack(">i", 0)
        )
        self.assertEqual(deserialize_story(sample), {0: {}})


class StoryPrintAggregationTests(unittest.TestCase):
    @staticmethod
    def _encode_command(command_id: CommandId, *arguments: str) -> bytes:
        parts = [struct.pack(">H", command_id.value)]
        for argument in arguments:
            encoded = base64.b64encode(argument.encode("utf-8"))
            parts.append(struct.pack(">l", len(encoded)))
            parts.append(encoded)
        parts.append(struct.pack(">l", 0))
        return b"".join(parts)

    def test_fragmented_print_text_preserves_order_and_name(self) -> None:
        fragments = ("First ", "second ", "third.")
        sample = b"".join(
            self._encode_command(CommandId.PRINT, "Narrator", fragment)
            for fragment in fragments
        )

        result = deserialize_story(sample)

        self.assertEqual(
            result,
            {0: {"print": {"name": "Narrator", "text": "".join(fragments)}}},
        )

    def test_print_fragments_remain_separate_between_bustup_blocks(self) -> None:
        sample = b"".join(
            (
                self._encode_command(CommandId.PRINT, "Hero", "Hello "),
                self._encode_command(CommandId.PRINT, "Hero", "there."),
                self._encode_command(CommandId.BUSTUP, "unused"),
                self._encode_command(CommandId.PRINT, "Enemy", "Stop!"),
            )
        )

        result = deserialize_story(sample)

        self.assertEqual(
            result[0]["print"],
            {"name": "Hero", "text": "Hello there."},
        )
        self.assertEqual(
            result[1]["print"],
            {"name": "Enemy", "text": "Stop!"},
        )

    def test_many_small_print_fragments_keep_exact_output(self) -> None:
        fragment_count = 10_000
        sample = b"".join(
            self._encode_command(CommandId.PRINT, "Narrator", "a")
            for _ in range(fragment_count)
        )

        result = deserialize_story(sample)

        self.assertEqual(
            result[0]["print"]["text"],
            "a" * fragment_count,
        )



if __name__ == "__main__":
    unittest.main()
