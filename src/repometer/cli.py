"""Command-line interface. Exits 0 for pass, 1 for budget failure, 2 for errors."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .budgetfile import load_budget_file
from .git import RepositoryError, read_snapshots
from .render import render, safe_line
from .report import Budgets, analyze
from .units import count, size


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="repometer",
        description="Measure Git's staged regular files or a committed tree, not the working directory.",
        epilog="Byte units: 1KB = 1000; 1KiB = 1024. Exit status: 0 pass, 1 over budget, 2 error.",
        allow_abbrev=False,
    )
    cli.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    cli.add_argument("path", nargs="?", type=Path, default=Path("."), help="directory inside a Git repository")
    cli.add_argument("--source", metavar="REV", help="measure a revision instead of the staged index")
    cli.add_argument("--against", metavar="REV", help="compare with a base revision")
    cli.add_argument(
        "--exclude", action="append", default=[], metavar="GLOB",
        help="skip matching repo-relative paths on both sides; repeatable, * crosses /",
    )
    cli.add_argument(
        "--budget-file", type=Path, metavar="JSON",
        help="load shared limits from a UTF-8 JSON object; explicit limit flags override it",
    )
    cli.add_argument("--top", type=count, default=10, metavar="N", help="rows per ranking (default 10; 0 hides)")
    cli.add_argument(
        "--format", choices=("text", "json", "markdown", "github", "sarif"), default="text",
        help="render text, JSON, Markdown, GitHub Actions annotations or SARIF 2.1.0",
    )
    cli.add_argument("--lang", choices=("en", "zh", "zh-CN"), default="en",
                     help="text / Markdown language; 中文报告：--lang zh")
    group = cli.add_argument_group("inclusive budgets")
    group.add_argument("--max-total", type=size, metavar="SIZE", help="all regular files combined")
    group.add_argument("--max-file", type=size, metavar="SIZE", help="any one regular file")
    group.add_argument("--max-files", type=count, metavar="N", help="regular file count")
    group.add_argument("--max-growth", type=size, metavar="SIZE", help="net increase vs --against")
    group.add_argument("--max-file-growth", type=size, metavar="SIZE", help="any per-path increase vs --against")
    return cli


def main(argv: list[str] | None = None) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    try:
        budgets = load_budget_file(args.budget_file) if args.budget_file else Budgets()
        limits = {
            field: getattr(budgets, field)
            for field in ("max_total", "max_file", "max_files", "max_growth", "max_file_growth")
        }
        for field in limits:
            override = getattr(args, field)
            if override is not None:
                limits[field] = override
        budgets = Budgets(**limits)
        requires_base = budgets.max_growth is not None or budgets.max_file_growth is not None
        if args.against is None and requires_base:
            raise ValueError("growth budgets require --against REV")
        current, base = read_snapshots(
            args.path, source=args.source, against=args.against, exclude=args.exclude
        )
        report = analyze(current, base, budgets=budgets, top=args.top)
    except (RepositoryError, ValueError) as exc:
        print("repometer: " + safe_line(str(exc)), file=sys.stderr)
        return 2
    print(render(report, args.format, lang=args.lang))
    return 0 if report["ok"] else 1
