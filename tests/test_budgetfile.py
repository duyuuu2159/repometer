"""Shared JSON budget profiles are strict, portable and overrideable."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from repometer.budgetfile import load_budget_file
from repometer.report import Budgets


class BudgetFile(unittest.TestCase):
    def write(self, text: str) -> Path:
        root = Path(self.temp.name)
        path = root / "limits.json"
        path.write_text(text, encoding="utf-8")
        return path

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_units_and_byte_counts(self):
        path = self.write(
            '{"max_total":"10MiB","max_file":2048,"max_files":12,'
            '"max_growth":"2KB","max_file_growth":"1KiB"}'
        )
        self.assertEqual(
            load_budget_file(path),
            Budgets(max_total=10 * 1024**2, max_file=2048, max_files=12,
                    max_growth=2000, max_file_growth=1024),
        )

    def test_unknown_empty_duplicate_and_non_object_configs_fail_closed(self):
        invalid = (
            "{}",
            "[]",
            '{"max-total":"2MiB"}',
            '{"max_total":"2MiB","max_total":"3MiB"}',
        )
        for text in invalid:
            with self.subTest(text=text), self.assertRaises(ValueError):
                load_budget_file(self.write(text))

    def test_invalid_field_values_fail_closed(self):
        for text in (
            '{"max_files":true}',
            '{"max_files":1.5}',
            '{"max_files":-1}',
            '{"max_total":true}',
            '{"max_total":-1}',
            '{"max_total":"1.5MiB"}',
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                load_budget_file(self.write(text))

    def test_missing_and_invalid_utf8_are_errors(self):
        with self.assertRaisesRegex(ValueError, "cannot read"):
            load_budget_file(Path(self.temp.name) / "missing.json")
        path = Path(self.temp.name) / "invalid.json"
        path.write_bytes(b'{"max_total":"\xff"}')
        with self.assertRaisesRegex(ValueError, "cannot read"):
            load_budget_file(path)
