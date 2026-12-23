"""Exercise the real Git CLI, isolated from developer identity and settings."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from repometer import RepositoryError, read_snapshots
from repometer.cli import main


class GitIntegration(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name) / "repo with spaces"
        self.root.mkdir()
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        clean_env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        isolated = patch.dict(os.environ, clean_env, clear=True)
        isolated.start()
        self.addCleanup(isolated.stop)
        self.git("init", "-q")
        self.git("config", "user.name", "Test Robot")
        self.git("config", "user.email", "tests@example.invalid")
        self.git("config", "core.autocrlf", "false")

    def git(self, *args: str, data: bytes = b"") -> str:
        return subprocess.run(
            ["git", *args], input=data, capture_output=True, check=True, cwd=self.root
        ).stdout.decode().strip()

    def add(self, name: str, data: bytes) -> None:
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
        self.git("add", "--", name)

    def cli(self, *args: str) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            try:
                status = main([str(self.root), *args])
            except SystemExit as exc:
                status = exc.code
        return status, out.getvalue(), err.getvalue()

    def test_index_ignores_unstaged_and_untracked_data(self):
        self.add("a.bin", b"\x00\x01")
        (self.root / "a.bin").write_bytes(b"unstaged")
        (self.root / "untracked").write_bytes(b"extra")
        index = self.root / ".git" / "index"
        before = index.read_bytes()
        snapshot, base = read_snapshots(self.root)
        self.assertEqual(snapshot.files, {"a.bin": 2})
        self.assertIsNone(base)
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual((self.root / "a.bin").read_bytes(), b"unstaged")

    def test_paths_are_repo_relative_from_any_subdirectory(self):
        self.add("root.txt", b"same")
        self.add("冬/with spaces.txt", b"same")
        self.add("冬/foo", b"")
        self.git("commit", "-qm", "initial")
        current, base = read_snapshots(self.root / "冬", against="HEAD")
        self.assertEqual(current.files, {"root.txt": 4, "冬/with spaces.txt": 4, "冬/foo": 0})
        self.assertEqual(current, base)
        self.assertEqual(self.cli("--max-total", "7")[0], 1)

    def test_two_commits_ignore_staged_changes_and_respect_exclusions(self):
        self.add("a", b"old")
        self.add("vendor/cache/a", b"xyz")
        self.git("commit", "-qm", "before")
        self.add("a", b"newer")
        self.add("vendor/cache/b", b"ignored")
        self.git("commit", "-qm", "after")
        self.add("a", b"not committed")
        current, base = read_snapshots(
            self.root, source="HEAD", against="HEAD~1", exclude=["vendor/*"]
        )
        self.assertEqual(current.files, {"a": 5})
        self.assertEqual(base.files, {"a": 3})
        self.assertEqual((current.excluded, base.excluded), (2, 1))

    def test_special_entries_are_not_followed(self):
        self.add("regular", b"abc")
        self.git("commit", "-qm", "base")
        link = self.git("hash-object", "-w", "--stdin", data=b"../outside")
        commit = self.git("rev-parse", "HEAD")
        self.git("update-index", "--add", "--cacheinfo", f"120000,{link},link")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{commit},submodule")
        snapshot, _ = read_snapshots(self.root)
        self.assertEqual(snapshot.files, {"regular": 3})
        self.assertEqual((snapshot.symlinks, snapshot.submodules), (1, 1))

    def test_index_conflicts_fail_even_for_excluded_paths(self):
        blob = self.git("hash-object", "-w", "--stdin", data=b"conflicted")
        data = f"100644 {blob} 2\tconflict\n100644 {blob} 3\tconflict\n".encode()
        self.git("update-index", "--index-info", data=data)
        status, out, err = self.cli("--exclude", "conflict", "--format", "json")
        self.assertEqual((status, out), (2, ""))
        self.assertIn("merge conflict", err)

    def test_cli_json_and_markdown_on_budget_failure(self):
        self.add("a", b"12345")
        self.git("commit", "-qm", "initial")
        self.add("b", b"1234")
        status, out, err = self.cli(
            "--against", "HEAD", "--max-growth", "3", "--format", "json", "--top", "0"
        )
        self.assertEqual((status, err), (1, ""))
        self.assertEqual(json.loads(out)["comparison"]["net_bytes"], 4)
        status, out, err = self.cli("--max-files", "1", "--format", "markdown")
        self.assertEqual((status, err), (1, ""))
        self.assertIn("## RepoMeter / OVER BUDGET", out)
        self.assertEqual(self.cli("--max-total", "9")[0], 0)

    def test_budget_file_and_explicit_cli_override(self):
        self.add("a.bin", b"12345")
        config = self.root.parent / "limits.json"
        config.write_text('{"max_total":"5B","max_file":"5B","max_files":1}', encoding="utf-8")
        status, out, err = self.cli("--budget-file", str(config), "--format", "json")
        self.assertEqual((status, err), (0, ""))
        self.assertTrue(json.loads(out)["ok"])
        status, out, err = self.cli(
            "--budget-file", str(config), "--max-total", "4B", "--format", "json"
        )
        self.assertEqual((status, err), (1, ""))
        checks = json.loads(out)["checks"]
        self.assertEqual(checks[0]["limit"], 4)
        self.assertFalse(checks[0]["ok"])

    def test_budget_file_growth_limits_require_a_base(self):
        self.add("a.bin", b"123")
        self.git("commit", "-qm", "base")
        self.add("b.bin", b"1234")
        config = self.root.parent / "growth.json"
        config.write_text('{"max_growth":"4B","max_file_growth":"4B"}', encoding="utf-8")
        self.assertEqual(self.cli("--budget-file", str(config))[0], 2)
        status, out, err = self.cli(
            "--budget-file", str(config), "--against", "HEAD", "--format", "json"
        )
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(json.loads(out)["comparison"]["net_bytes"], 4)

    def test_github_format_emits_annotation_and_preserves_failure_exit(self):
        self.add("bad,path-100-percent", b"12345")
        status, out, err = self.cli("--max-file", "4B", "--format", "github")
        self.assertEqual((status, err), (1, ""))
        self.assertIn("::error title=RepoMeter max_file,file=bad%2Cpath-100-percent", out)
        self.assertIn("max_file exceeded: actual 5 B, limit 4 B", out)

    def test_bad_budget_file_fails_before_measurement(self):
        config = self.root.parent / "bad.json"
        config.write_text('{"max_total":"oops"}', encoding="utf-8")
        status, out, err = self.cli("--budget-file", str(config))
        self.assertEqual((status, out), (2, ""))
        self.assertIn("max_total", err)

    def test_budget_file_agrees_across_languages_and_output_formats(self):
        self.add("dist/large.bin", b"12345")
        config = self.root.parent / "budget.json"
        config.write_text('{"max_file":4}', encoding="utf-8")
        for fmt in ("text", "markdown", "json", "sarif", "github"):
            with self.subTest(fmt=fmt):
                args = ("--budget-file", str(config), "--format", fmt)
                status, out, err = self.cli(*args, "--lang", "zh-CN")
                self.assertEqual((status, err), (1, ""))
                self.assertIn("dist/large.bin", out)
                if fmt in ("text", "markdown"):
                    self.assertIn("超出 1 B", out)
                else:
                    self.assertEqual(self.cli(*args, "--lang", "en"), (status, out, err))
                passed, valid, err = self.cli(*args, "--max-file", "5B", "--lang", "zh")
                self.assertEqual((passed, err), (0, ""))
                if fmt == "sarif":
                    failed = json.loads(out)["runs"][0]["results"]
                    self.assertEqual([result["ruleId"] for result in failed], ["max_file"])
                    self.assertEqual(json.loads(valid)["runs"][0]["results"], [])

    def test_empty_index_and_missing_revision(self):
        self.assertEqual(self.cli("--max-total", "0B")[0], 0)
        status, out, err = self.cli("--against", "HEAD")
        self.assertEqual((status, out), (2, ""))
        self.assertIn("rev-parse", err)

    def test_cli_flags_require_complete_valid_input(self):
        for args in (
            ["--max-growth", "0"], ["--max-file-growth", "1KB"],
            ["--top", "-1"], ["--max-total", "1.1MB"], ["--source=--help"],
        ):
            with self.subTest(args=args):
                status, out, err = self.cli(*args)
                self.assertEqual((status, out), (2, ""))
                self.assertTrue(err)

    def test_non_repository_is_not_a_passing_empty_repo(self):
        with self.assertRaises(RepositoryError):
            read_snapshots(self.root.parent)


class GitProtocol(unittest.TestCase):
    @patch("repometer.git._git")
    def test_unusual_bytes_and_duplicate_blobs(self, git):
        git.side_effect = [
            b"100755 abc 0\tline\nbreak\0" + b"100644 abc 0\t\xff\tname\0",
            b"abc blob 23\n",
        ]
        snapshot, _ = read_snapshots()
        self.assertEqual(snapshot.files, {"line\nbreak": 23, "\udcff\tname": 23})
        self.assertEqual(git.call_args.kwargs["data"], b"abc\n")

    @patch("repometer.git._git")
    def test_missing_or_incomplete_objects_fail_closed(self, git):
        for result in (b"", b"abc missing\n", b"def blob 42\n", b"abc tree 2\n"):
            git.side_effect = [b"100644 abc 0\ta\0", result]
            with self.subTest(result=result), self.assertRaises(RepositoryError):
                read_snapshots()

    @patch("repometer.git.subprocess.run", side_effect=FileNotFoundError("Git not installed"))
    def test_missing_executable_is_reported(self, run):
        with self.assertRaisesRegex(RepositoryError, "cannot run Git"):
            read_snapshots()
