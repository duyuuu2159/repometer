"""Strict parsers shared by command-line options and JSON budget profiles."""

from __future__ import annotations

import argparse
import re


def size(value: str) -> int:
    match = re.fullmatch(r"([0-9]{1,24})([kmgt]i?b|b)?", value.lower())
    if not match:
        raise argparse.ArgumentTypeError(
            "expected bytes or an integer with KB, KiB, MB, MiB, GB, GiB, TB or TiB"
        )
    suffix = match.group(2) or "b"
    multiplier = 1024 if "i" in suffix else 1000
    return int(match.group(1)) * multiplier ** "bkmgt".index(suffix[0])


def count(value: str) -> int:
    if not re.fullmatch(r"[0-9]{1,18}", value):
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return int(value)
