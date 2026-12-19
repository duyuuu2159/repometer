"""Command-line interface. Exits 0 for pass, 1 for budget failure, 2 for errors."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from . import __version__
from .git import RepositoryError, read_snapshots
from .render import render, safe_line
from .report import Budgets, analyze


def size(value: str) -> int:
    match = re.fullmatch(r"([0-9]{1,24})([kmgt]i?b|b)?", value.lower())
    if not match:
        raise argparse.ArgumentTypeError("expected bytes or an integer with KB, KiB, MB, MiB, GB, GiB, TB or TiB")
    suffix = match.group(2) or "b"
    multiplier = 1024 if "i" in suffix else 1000
    return int(match.group(1)) * multiplier ** "bkmgt".index(suffix[0])


def count(value: str) -> int:
    if not re.fullmatch(r"[0-9]{1,18}", value):
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return int(value)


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
    cli.add_argument("--top", type=count, default=10, metavar="N", help="rows per ranking (default 10; 0 hides)")
    cli.add_argument(
        "--format", choices=("text", "json", "markdown", "sarif"), default="text",
        help="sarif emits failed budget checks for code-scanning and CI annotations",
    )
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
    if args.against is None and (args.max_growth is not None or args.max_file_growth is not None):
        cli.error("growth budgets require --against REV")
    try:
        current, base = read_snapshots(
            args.path, source=args.source, against=args.against, exclude=args.exclude
        )
        budgets = Budgets(
            max_total=args.max_total,
            max_file=args.max_file,
            max_files=args.max_files,
            max_growth=args.max_growth,
            max_file_growth=args.max_file_growth,
        )
        report = analyze(current, base, budgets=budgets, top=args.top)
    except (RepositoryError, ValueError) as exc:
        print("repometer: " + safe_line(str(exc)), file=sys.stderr)
        return 2
    print(render(report, args.format))
    return 0 if report["ok"] else 1
