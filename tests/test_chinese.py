import unittest

from repometer.render import render


class ChineseOutput(unittest.TestCase):
    def setUp(self):
        self.report = dict(ok=False, current=dict(bytes=15, files=2, excluded=1, symlinks=0, submodules=0),
                           checks=[dict(actual=2, limit=1, metric="max_files", ok=False, path=None)],
                           comparison=None, largest=[dict(path="Largest files.txt", bytes=12)])

    def test_count_and_literal_path(self):
        output = render(self.report, "markdown", lang="zh")
        self.assertIn("超出 1 个", output)
        self.assertIn("Largest files.txt", output)
        self.assertIn("| 字节 | 路径 |", output)

    def test_growth(self):
        self.report["comparison"] = dict(net_bytes=-2, growth_bytes=1, saved_bytes=3,
                                         added_files=1, removed_files=2, largest_growth=[], largest_savings=[])
        self.assertIn("净变化：-2 B", render(self.report, lang="zh-CN"))

    def test_wire_format(self):
        for fmt in ("json", "github", "sarif"):
            self.assertEqual(render(self.report, fmt), render(self.report, fmt, lang="zh"))
