from __future__ import annotations

import csv
import io
import json
import unittest

from src.translation_export import (
    TRANSLATION_TABLE_FIELDS,
    write_translation_entries_table,
)


class TranslationTableExportTests(unittest.TestCase):
    def _entry(self) -> dict:
        return {
            "entry_id": "stable-entry-id",
            "source_language": "ja",
            "target_language": "",
            "source_table": "unit_comments",
            "record_key": "id=12;unit_id=100101",
            "record_title": "ヒヨリ",
            "field_path": "description",
            "source_text": '「こんにちは、世界」\\n次の行です。',
            "translation": "",
            "context": {
                "unit_id": 100101,
                "unit_name": "Hiyori",
                "note": "引用符 \" と カンマ,",
            },
        }

    def test_csv_round_trip_preserves_japanese_and_nested_context(self) -> None:
        stream = io.StringIO(newline="")
        count = write_translation_entries_table([self._entry()], stream)

        rows = list(csv.DictReader(io.StringIO(stream.getvalue(), newline="")))

        self.assertEqual(count, 1)
        self.assertEqual(tuple(rows[0]), TRANSLATION_TABLE_FIELDS)
        self.assertEqual(rows[0]["source_text"], self._entry()["source_text"])
        self.assertEqual(rows[0]["translation"], "")
        self.assertEqual(rows[0]["record_key"], "id=12;unit_id=100101")
        self.assertEqual(
            json.loads(rows[0]["context_json"]),
            self._entry()["context"],
        )

    def test_tsv_round_trip_handles_tabs_and_embedded_newlines(self) -> None:
        entry = self._entry()
        entry["source_text"] = "一行目\\n二行目\\t補足"
        stream = io.StringIO(newline="")

        count = write_translation_entries_table([entry], stream, delimiter="\\t")
        rows = list(csv.DictReader(io.StringIO(stream.getvalue(), newline=""), delimiter="\\t"))

        self.assertEqual(count, 1)
        self.assertEqual(rows[0]["source_text"], entry["source_text"])
        self.assertEqual(json.loads(rows[0]["context_json"]), entry["context"])

    def test_writer_streams_entries_and_counts_them(self) -> None:
        stream = io.StringIO(newline="")
        entries = (self._entry() for _ in range(3))

        self.assertEqual(write_translation_entries_table(entries, stream), 3)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(stream.getvalue())))), 3)

    def test_rejects_unsupported_delimiters(self) -> None:
        with self.assertRaisesRegex(ValueError, "comma or tab"):
            write_translation_entries_table([], io.StringIO(), delimiter=";")


if __name__ == "__main__":
    unittest.main()
