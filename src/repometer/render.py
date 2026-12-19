"""Human-readable and machine-friendly renderers for schema 1."""

from __future__ import annotations

import json


def safe_line(value: str) -> str:
    """Keep each path on one line, including control marks and non-UTF-8 Git bytes."""
    return "".join(
        ch if ch.isprintable() and ch != "\\" else ch.encode("unicode_escape").decode("ascii")
        for ch in value
    )


def _code(value: str) -> str:
    # Escape Markdown metacharacters as well as HTML and table delimiters.
    escaped = "".join(
        ch if ch.isalnum() or ch in " ./-_" else f"&#{ord(ch)};" for ch in safe_line(value)
    )
    return f"<code>{escaped}</code>"


def render(report: dict, fmt: str = "text") -> str:
    if fmt == "json":
        return json.dumps(report, sort_keys=True, indent=2, ensure_ascii=True)
    if fmt == "sarif":
        results = []
        for check in report.get("checks", []):
            if check["ok"]:
                continue
            path = check.get("path")
            result = {
                "ruleId": check["metric"],
                "level": "error",
                "message": {"text": (
                    f"{check['metric']} is {check['actual']} but the inclusive limit is {check['limit']}"
                )},
            }
            if path is not None:
                result["locations"] = [{"physicalLocation": {"artifactLocation": {"uri": path}}}]
            results.append(result)
        payload = {
            "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
            "version": "2.1.0",
            "runs": [{
                "tool": {"driver": {
                    "name": "RepoMeter", "informationUri": "https://github.com/duyuuu2159/repometer",
                    "rules": [{"id": c["metric"], "shortDescription": {"text": c["metric"]}}
                              for c in report.get("checks", [])],
                }},
                "results": results,
            }],
        }
        return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True)
    md = fmt == "markdown"
    quote = _code if md else safe_line
    current = report["current"]
    checks = report["checks"]
    title = "RepoMeter"
    if checks:
        title += " / " + ("PASS" if report["ok"] else "OVER BUDGET")
    lines = [
        ("## " if md else "") + title,
        "",
        f"{current['bytes']:,} B across {current['files']:,} regular files",
        "",
        f"Skipped: {current['excluded']} excluded, {current['symlinks']} symlinks, "
        f"{current['submodules']} submodules",
    ]
    comparison = report["comparison"]
    if comparison is not None:
        lines.extend(
            [
                "",
                f"Net: {comparison['net_bytes']:+,} B "
                f"(+{comparison['growth_bytes']:,} B / -{comparison['saved_bytes']:,} B); "
                f"{comparison['added_files']} added, {comparison['removed_files']} removed",
            ]
        )
    if checks:
        lines.append("")
        for check in checks:
            status = "PASS" if check["ok"] else "FAIL"
            unit = "" if check["metric"] == "max_files" else " B"
            path = " @ " + quote(check["path"]) if check["path"] is not None else ""
            lines.append(
                f"- {status} {check['metric']}: {check['actual']:,}{unit} "
                f"(limit {check['limit']:,}{unit}){path}"
            )

    def ranking(label: str, rows: list[dict]) -> None:
        if not rows:
            return
        lines.extend(["", ("### " if md else "") + label])
        if md:
            lines.extend(["", "| Bytes | Path |", "| ---: | :--- |"])
        for row in rows:
            amount = f"{row['bytes']:,}"
            name = quote(row["path"])
            lines.append(f"| {amount} | {name} |" if md else f"{amount:>14} B  {name}")

    ranking("Largest files", report["largest"])
    if comparison is not None:
        ranking("Largest increases", comparison["largest_growth"])
        ranking("Largest savings", comparison["largest_savings"])
    return "\n".join(lines)
