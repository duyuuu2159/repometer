"""Verify the install-free build independently of this checkout's import paths."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from repometer import __version__

ROOT = Path(__file__).resolve().parents[1]


class Release(unittest.TestCase):
    def test_zipapp_is_repeatable_and_self_contained(self):
        with tempfile.TemporaryDirectory() as temp:
            payloads = []
            for filename in ("first.pyz", "second.pyz"):
                app = Path(temp) / filename
                subprocess.run(
                    [sys.executable, ROOT / "tools" / "build_zipapp.py", app],
                    cwd=temp, capture_output=True, check=True,
                )
                payloads.append(app.read_bytes())
            self.assertEqual(*payloads)
            with zipfile.ZipFile(app) as archive:
                self.assertIsNone(archive.testzip())
                self.assertIn("LICENSE", archive.namelist())
            version = subprocess.run(
                [sys.executable, "-I", "-S", app, "--version"],
                cwd=temp, check=True, text=True, capture_output=True,
            )
            self.assertEqual(version.stdout.strip(), f"repometer {__version__}")
