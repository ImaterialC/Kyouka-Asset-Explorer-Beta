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
            "source_text": '「こんにちは、世界」\n次の行です。',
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
        entry["source_text"] = "一行目\n二行目\t補足"
        stream = io.StringIO(newline="")

        count = write_translation_entries_table([entry], stream, delimiter="\t")
        rows = list(csv.DictReader(io.StringIO(stream.getvalue(), newline=""), delimiter="\t"))

        self.assertEqual(count, 1)
        self.assertEqual(rows[0]["source_text"], entry["source_text"])
        self.assertEqual(json.loads(rows[0]["context_json"]), entry["context"])

    def test_formula_and_control_prefixes_are_sanitized_for_csv_and_tsv(self) -> None:
        dangerous_values = (
            "=1+1",
            "+SUM(A1:A2)",
            "-2+3",
            "@SUM(A1:A2)",
            "  =HYPERLINK(\"https://example.invalid\",\"click\")",
            "\t=cmd|'/C calc'!A0",
            "\r\n=1+1",
            "\ufeff=1+1",
            "＝1+1",
            "＋1+1",
            "－1+1",
            "＠SUM(1,1)",
            "\tordinary text",
            "\rordinary text",
            "\nordinary text",
            "\x00ordinary text",
            " \tordinary text",
        )
        for delimiter in (",", "\t"):
            with self.subTest(delimiter=repr(delimiter)):
                entries = []
                for index, value in enumerate(dangerous_values):
                    entry = self._entry()
                    entry["entry_id"] = f"formula-{index}"
                    entry["source_text"] = value
                    entries.append(entry)
                stream = io.StringIO(newline="")

                count = write_translation_entries_table(entries, stream, delimiter=delimiter)

                rows = list(
                    csv.DictReader(
                        io.StringIO(stream.getvalue(), newline=""),
                        delimiter=delimiter,
                    )
                )
                self.assertEqual(count, len(dangerous_values))
                self.assertEqual(len(rows), len(dangerous_values))
                for original, row in zip(dangerous_values, rows):
                    self.assertEqual(row["source_text"], "'" + original)
                # Sanitizing the export must not alter caller-owned translation data.
                self.assertEqual(
                    [entry["source_text"] for entry in entries],
                    list(dangerous_values),
                )

    def test_formula_cells_are_sanitized_across_scalar_fields_but_json_context_is_preserved(self) -> None:
        entry = self._entry()
        entry["record_title"] = "=malicious-title"
        entry["field_path"] = "＝formula-field"
        entry["translation"] = "\tmalicious-translation"
        entry["record_key"] = -123
        entry["context"]["formula_note"] = "=keep-json-value"
        original = json.loads(json.dumps(entry, ensure_ascii=False))
        stream = io.StringIO(newline="")

        write_translation_entries_table([entry], stream)
        row = next(csv.DictReader(io.StringIO(stream.getvalue(), newline="")))

        self.assertEqual(row["record_title"], "'=malicious-title")
        self.assertEqual(row["field_path"], "'＝formula-field")
        self.assertEqual(row["translation"], "'\tmalicious-translation")
        self.assertEqual(row["record_key"], "-123")
        self.assertEqual(json.loads(row["context_json"]), original["context"])
        self.assertEqual(entry, original)

    def test_every_scalar_export_column_is_sanitized_and_source_is_unchanged(self) -> None:
        entry = {
            field: "=1+1"
            for field in TRANSLATION_TABLE_FIELDS
            if field != "context_json"
        }
        entry["context"] = {"formula_note": "=1+1"}
        original = json.loads(json.dumps(entry, ensure_ascii=False))
        stream = io.StringIO(newline="")

        write_translation_entries_table([entry], stream)

        row = next(csv.DictReader(io.StringIO(stream.getvalue(), newline="")))
        for field in TRANSLATION_TABLE_FIELDS:
            if field == "context_json":
                self.assertEqual(json.loads(row[field]), entry["context"])
            else:
                self.assertEqual(row[field], "'=1+1")
        self.assertEqual(entry, original)

    def test_csv_quoting_prevents_formula_cell_breakout(self) -> None:
        dangerous_values = (
            '=1+1";=1+1',
            '=1+1",=1+1',
            '\t=1+1";@SUM(1,1)',
        )
        for delimiter in (",", "\t"):
            with self.subTest(delimiter=repr(delimiter)):
                entries = []
                for index, value in enumerate(dangerous_values):
                    entry = self._entry()
                    entry["entry_id"] = f"breakout-{index}"
                    entry["source_text"] = value
                    entries.append(entry)
                stream = io.StringIO(newline="")

                write_translation_entries_table(entries, stream, delimiter=delimiter)

                rows = list(
                    csv.reader(
                        io.StringIO(stream.getvalue(), newline=""),
                        delimiter=delimiter,
                    )
                )
                self.assertEqual(len(rows[0]), len(TRANSLATION_TABLE_FIELDS))
                self.assertEqual(len(rows), len(dangerous_values) + 1)
                for original, row in zip(dangerous_values, rows[1:]):
                    self.assertEqual(len(row), len(TRANSLATION_TABLE_FIELDS))
                    self.assertEqual(row[7], "'" + original)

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
