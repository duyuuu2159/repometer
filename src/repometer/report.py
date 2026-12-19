"""Pure accounting. A path is charged once even when two paths share a Git blob."""

from __future__ import annotations

from dataclasses import dataclass, fields
from heapq import nsmallest

from .git import Snapshot


@dataclass(frozen=True)
class Budgets:
    max_total: int | None = None
    max_file: int | None = None
    max_files: int | None = None
    max_growth: int | None = None
    max_file_growth: int | None = None

    def __post_init__(self) -> None:
        for field in fields(self):
            limit = getattr(self, field.name)
            if limit is not None and (type(limit) is not int or limit < 0):
                raise ValueError(f"{field.name} must be a nonnegative integer")


def _summary(snapshot: Snapshot) -> dict:
    return {
        "bytes": sum(snapshot.files.values()),
        "files": len(snapshot.files),
        "excluded": snapshot.excluded,
        "symlinks": snapshot.symlinks,
        "submodules": snapshot.submodules,
    }


def _top(values: dict[str, int], count: int) -> list[dict]:
    ranked = nsmallest(count, values.items(), key=lambda item: (-item[1], item[0]))
    return [{"path": path, "bytes": size} for path, size in ranked]


def analyze(
    current: Snapshot,
    base: Snapshot | None = None,
    *,
    budgets: Budgets = Budgets(),
    top: int = 10,
) -> dict:
    """Evaluate every eligible path. The top limit affects only displayed rankings."""
    if type(top) is not int or top < 0:
        raise ValueError("top must be a nonnegative integer")
    if base is None and (budgets.max_growth is not None or budgets.max_file_growth is not None):
        raise ValueError("growth budgets require --against REV")

    summary = _summary(current)
    checks = []

    def check(metric: str, limit: int | None, actual: int, path: str | None = None) -> None:
        if limit is not None:
            checks.append(
                {
                    "metric": metric,
                    "limit": limit,
                    "actual": actual,
                    "path": path,
                    "ok": actual <= limit,
                }
            )

    def check_worst(metric: str, limit: int | None, values: dict[str, int]) -> None:
        if limit is not None:
            worst = min(values, key=lambda name: (-values[name], name), default=None)
            check(metric, limit, values[worst] if worst is not None else 0, worst)

    check("max_total", budgets.max_total, summary["bytes"])
    check_worst("max_file", budgets.max_file, current.files)
    check("max_files", budgets.max_files, summary["files"])
    comparison = None
    if base is not None:
        before = _summary(base)
        net = summary["bytes"] - before["bytes"]
        growth = {}
        savings = {}
        for name, size in current.files.items():
            change = size - base.files.get(name, 0)
            if change > 0:
                growth[name] = change
            elif change < 0:
                savings[name] = -change
        for name, size in base.files.items():
            if name not in current.files and size:
                savings[name] = size
        check("max_growth", budgets.max_growth, net)
        check_worst("max_file_growth", budgets.max_file_growth, growth)
        comparison = {
            "base": before,
            "net_bytes": net,
            "added_files": sum(name not in base.files for name in current.files),
            "removed_files": sum(name not in current.files for name in base.files),
            "growth_bytes": sum(growth.values()),
            "saved_bytes": sum(savings.values()),
            "largest_growth": _top(growth, top),
            "largest_savings": _top(savings, top),
        }
    return {
        "schema": 1,
        "current": summary,
        "comparison": comparison,
        "largest": _top(current.files, top),
        "checks": checks,
        "ok": all(c["ok"] for c in checks),
    }
