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


def _workflow_data(value: str) -> str:
    """Escape GitHub workflow-command message data."""
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _workflow_property(value: str) -> str:
    """Escape GitHub workflow-command property values, including separators."""
    return _workflow_data(value).replace(":", "%3A").replace(",", "%2C")


def _github(report: dict) -> str:
    checks = report["checks"]
    failed = [check for check in checks if not check["ok"]]
    if failed:
        lines = []
        for check in failed:
            metric = check["metric"]
            title = _workflow_property(f"RepoMeter {metric}")
            properties = f"title={title}"
            if check["path"] is not None:
                properties += f",file={_workflow_property(safe_line(check['path']))}"
            unit = "" if metric == "max_files" else " B"
            message = (
                f"{metric} exceeded: actual {check['actual']:,}{unit}, "
                f"limit {check['limit']:,}{unit}"
            )
            lines.append(f"::error {properties}::{_workflow_data(message)}")
        return "\n".join(lines)
    if not checks:
        return "::notice title=RepoMeter::Measurement complete; no budgets configured."
    return f"::notice title=RepoMeter::PASS: All {len(checks)} configured size budgets passed."


def render(report: dict, fmt: str = "text", *, lang: str = "en") -> str:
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
    if fmt == "github":
        return _github(report)
    md = fmt == "markdown"
    zh = lang in ("zh", "zh-CN")
    quote = _code if md else safe_line
    current = report["current"]
    checks = report["checks"]
    title = "RepoMeter"
    if checks:
        status = ("通过" if report["ok"] else "超出预算") if zh else ("PASS" if report["ok"] else "OVER BUDGET")
        title += " / " + status
    lines = [
        ("## " if md else "") + title,
        "",
        (f"{current['files']:,} 个普通文件，共 {current['bytes']:,} B" if zh else
         f"{current['bytes']:,} B across {current['files']:,} regular files"),
        "",
        (f"已跳过：排除项 {current['excluded']}，符号链接 {current['symlinks']}，子模块 {current['submodules']}" if zh else
         f"Skipped: {current['excluded']} excluded, {current['symlinks']} symlinks, "
         f"{current['submodules']} submodules"),
    ]
    comparison = report["comparison"]
    if comparison is not None:
        lines.extend(
            [
                "",
                ("净变化：" if zh else "Net: ") + f"{comparison['net_bytes']:+,} B "
                f"(+{comparison['growth_bytes']:,} B / -{comparison['saved_bytes']:,} B); " +
                (f"新增 {comparison['added_files']} 个文件，删除 {comparison['removed_files']} 个文件" if zh else
                 f"{comparison['added_files']} added, {comparison['removed_files']} removed"),
            ]
        )
    if checks:
        lines.append("")
        labels = {"max_total": "总大小", "max_file": "单文件大小", "max_files": "文件数",
                  "max_growth": "净增长", "max_file_growth": "单文件增长"}
        for check in checks:
            status = "PASS" if check["ok"] else "FAIL"
            unit = "" if check["metric"] == "max_files" else " B"
            path = " @ " + quote(check["path"]) if check["path"] is not None else ""
            if zh:
                status = "通过" if check["ok"] else "超限"
                key = check["metric"]
                unit = unit or " 个"
                extra = "" if check["ok"] else f"，超出 {check['actual'] - check['limit']:,}{unit}"
                lines.append(f"- {status} {labels.get(key, key)} ({key})：{check['actual']:,}{unit}"
                             f"（上限 {check['limit']:,}{unit}{extra}）{path}")
                continue
            lines.append(
                f"- {status} {check['metric']}: {check['actual']:,}{unit} "
                f"(limit {check['limit']:,}{unit}){path}"
            )

    def ranking(label: str, rows: list[dict]) -> None:
        if not rows:
            return
        lines.extend(["", ("### " if md else "") + label])
        if md:
            lines.extend(["", "| 字节 | 路径 |" if zh else "| Bytes | Path |", "| ---: | :--- |"])
        for row in rows:
            amount = f"{row['bytes']:,}"
            name = quote(row["path"])
            lines.append(f"| {amount} | {name} |" if md else f"{amount:>14} B  {name}")

    ranking("体积最大的文件" if zh else "Largest files", report["largest"])
    if comparison is not None:
        ranking("增长最多的文件" if zh else "Largest increases", comparison["largest_growth"])
        ranking("节省最多的文件" if zh else "Largest savings", comparison["largest_savings"])
    return "\n".join(lines)
