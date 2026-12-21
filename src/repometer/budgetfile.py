"""Load a small, versionable JSON budget profile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .report import Budgets
from .units import count, size


_SIZE_FIELDS = frozenset({"max_total", "max_file", "max_growth", "max_file_growth"})
_COUNT_FIELDS = frozenset({"max_files"})
_FIELDS = _SIZE_FIELDS | _COUNT_FIELDS


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate budget field: {key}")
        result[key] = value
    return result


def load_budget_file(path: Path) -> Budgets:
    """Read nonnegative limits from UTF-8 JSON, rejecting typos and coercions."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read budget JSON {path}: {exc}") from exc
    except ValueError as exc:
        raise ValueError(f"invalid budget JSON {path}: {exc}") from exc

    if type(data) is not dict:
        raise ValueError("budget JSON must contain one object")
    if not data:
        raise ValueError("budget JSON must define at least one limit")
    unknown = sorted(set(data) - _FIELDS)
    if unknown:
        raise ValueError("unknown budget field(s): " + ", ".join(unknown))

    values: dict[str, int] = {}
    for field, raw in data.items():
        try:
            if field in _SIZE_FIELDS:
                if type(raw) is int:
                    parsed = size(str(raw))
                elif type(raw) is str:
                    parsed = size(raw)
                else:
                    raise ValueError("must be an integer byte count or a size string")
            else:
                if type(raw) is not int:
                    raise ValueError("must be a nonnegative JSON integer")
                parsed = count(str(raw))
        except (argparse.ArgumentTypeError, ValueError) as exc:
            raise ValueError(f"{field}: {exc}") from exc
        values[field] = parsed
    return Budgets(**values)
