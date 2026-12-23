"""Accounting, deterministic output and exact budget boundaries."""

from __future__ import annotations

import argparse
import json
import random
import unittest

from repometer import Budgets, analyze
from repometer.cli import count, size
from repometer.git import Snapshot
from repometer.render import render, safe_line


class Units(unittest.TestCase):
    def test_exact_units(self):
        cases = {
            "0": 0, "12B": 12, "1KiB": 1024, "5KB": 5000,
            "4mib": 4 * 1024**2, "8GB": 8 * 1000**3, "9TIB": 9 * 1024**4,
        }
        for token, value in cases.items():
            with self.subTest(token=token):
                self.assertEqual(size(token), value)

    def test_ambiguous_values_rejected(self):
        for token in ("-1", "1K", "3 GiB", "1.5MB", "NaN", "1e9", "", "Ⅳ", "2\n"):
            with self.subTest(token=token), self.assertRaises(argparse.ArgumentTypeError):
                size(token)
        self.assertEqual(count("0"), 0)
        with self.assertRaises(argparse.ArgumentTypeError):
            count("1KB")


class Accounting(unittest.TestCase):
    def test_boundaries_are_inclusive(self):
        result = analyze(
            Snapshot({"a": 10, "b": 2}), Snapshot({"a": 8}),
            budgets=Budgets(max_total=12, max_file=10, max_files=2, max_growth=4, max_file_growth=2),
        )
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["checks"]), 5)
        self.assertEqual([c["actual"] for c in result["checks"]], [12, 10, 2, 4, 2])

    def test_deleted_file_cannot_mask_per_path_growth(self):
        result = analyze(
            Snapshot({"new": 80}), Snapshot({"old": 100}),
            budgets=Budgets(max_growth=0, max_file_growth=79), top=0,
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["checks"][1]["path"], "new")
        self.assertTrue(result["checks"][0]["ok"])
        self.assertEqual(result["comparison"]["net_bytes"], -20)
        self.assertEqual(result["largest"], [])
        self.assertEqual(result["comparison"]["largest_growth"], [])

    def test_ties_are_sorted_by_path(self):
        snapshot = Snapshot({"z": 2, "b": 3, "a": 3, "c": 3})
        report = analyze(snapshot, budgets=Budgets(max_file=1), top=2)
        self.assertEqual(report["checks"][0]["path"], "a")
        self.assertEqual([item["path"] for item in report["largest"]], ["a", "b"])

    def test_empty_files_are_counted_even_when_growth_is_zero(self):
        report = analyze(
            Snapshot({"new": 0}), Snapshot({"old": 0}),
            budgets=Budgets(max_files=0, max_file_growth=0),
        )
        self.assertFalse(report["ok"])
        self.assertEqual(report["comparison"]["added_files"], 1)
        self.assertEqual(report["comparison"]["removed_files"], 1)
        self.assertEqual(report["comparison"]["largest_growth"], [])
        self.assertIsNone(report["checks"][1]["path"])

    def test_empty_trees_pass_zero_budgets(self):
        report = analyze(Snapshot({}), Snapshot({}), budgets=Budgets(0, 0, 0, 0, 0))
        self.assertTrue(report["ok"])
        self.assertEqual(report["current"]["bytes"], 0)
        self.assertEqual(report["comparison"]["largest_savings"], [])

    def test_invalid_budgets_and_missing_baseline(self):
        for bad in (-1, 1.1, True):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                Budgets(max_file=bad)
        with self.assertRaises(ValueError):
            analyze(Snapshot({}), top=-1)
        with self.assertRaises(ValueError):
            analyze(Snapshot({}), budgets=Budgets(max_file_growth=0))

    def test_random_snapshots_preserve_accounting_identities(self):
        rng = random.Random(2026)
        for _ in range(250):
            sources = [
                Snapshot({str(i): rng.randint(0, 256) for i in range(40) if rng.random() < 0.6})
                for _ in range(2)
            ]
            report = analyze(*sources, top=100)
            delta = report["comparison"]
            self.assertEqual(delta["growth_bytes"] - delta["saved_bytes"], delta["net_bytes"])
            self.assertEqual(
                sum(item["bytes"] for item in delta["largest_growth"]),
                delta["growth_bytes"],
            )
            self.assertEqual(
                delta["added_files"] - delta["removed_files"],
                report["current"]["files"] - delta["base"]["files"],
            )
            self.assertEqual(
                sum(item["bytes"] for item in report["largest"]),
                report["current"]["bytes"],
            )


class Rendering(unittest.TestCase):
    def test_sarif_reports_failed_checks_with_file_locations(self):
        report = analyze(
            Snapshot({"dist/big.bin": 12}),
            budgets=Budgets(max_file=10),
        )
        sarif = json.loads(render(report, "sarif"))
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(sarif["runs"][0]["results"][0]["ruleId"], "max_file")
        self.assertEqual(
            sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"],
            "dist/big.bin",
        )

    def test_sarif_is_empty_when_budgets_pass(self):
        report = analyze(Snapshot({"a": 1}), budgets=Budgets(max_file=1))
        sarif = json.loads(render(report, "sarif"))
        self.assertEqual(sarif["runs"][0]["results"], [])

    def test_json_is_lossless_and_permutation_stable(self):
        files = {"\udc80|foo": 1000, "雪 ❄": 9, "line\nbreak": 1}
        first = analyze(Snapshot(files))
        other = analyze(Snapshot(dict(reversed(list(files.items())))))
        self.assertEqual(render(first, "json"), render(other, "json"))
        self.assertEqual(json.loads(render(first, "json")), first)

    def test_text_sanitizes_control_sequences(self):
        raw = "a\tb\nc\\file\x1b[0m\u202e"
        escaped = safe_line(raw)
        self.assertTrue(escaped.isprintable())
        self.assertEqual(escaped, r"a\tb\nc\\file\x1b[0m\u202e")
        self.assertIn(escaped, render(analyze(Snapshot({raw: 5}))))

    def test_markdown_escapes_path_markup(self):
        name = "a|b<script>[x](https://example.test)\n"
        report = analyze(Snapshot({name: 500}), budgets=Budgets(max_file=1))
        doc = render(report, "markdown")
        self.assertNotIn("<script>", doc)
        self.assertNotIn("[x]", doc)
        self.assertIn("a&#124;b", doc)
        self.assertIn("OVER BUDGET", doc)
        self.assertEqual(doc.splitlines()[-1].count("|"), 3)

    def test_github_annotations_escape_untrusted_path_properties(self):
        name = "bad,path:100%\n::warning::"
        report = analyze(Snapshot({name: 5}), budgets=Budgets(max_file=4))
        output = render(report, "github")
        self.assertTrue(output.startswith("::error title=RepoMeter max_file,file="))
        self.assertIn(r"bad%2Cpath%3A100%25\n%3A%3Awarning%3A%3A", output)
        self.assertIn("max_file exceeded: actual 5 B, limit 4 B", output)
        self.assertNotIn("\n::warning::", output)

    def test_github_format_reports_pass_and_missing_budgets(self):
        empty = render(analyze(Snapshot({})), "github")
        passed = render(analyze(Snapshot({"a": 5}), budgets=Budgets(max_file=5)), "github")
        self.assertEqual(
            empty,
            "::notice title=RepoMeter::Measurement complete; no budgets configured.",
        )
        self.assertEqual(
            passed,
            "::notice title=RepoMeter::PASS: All 1 configured size budgets passed.",
        )
