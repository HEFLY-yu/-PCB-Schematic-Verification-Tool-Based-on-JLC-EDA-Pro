"""L4：JSON / Markdown 报告输出。"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

from .cli_bridge import CliResult
from .models import Design, Issue
from .netlist import RebuiltNetlist


def _summary(issues: Iterable[Issue]) -> dict:
    counter = Counter(issue.level for issue in issues)
    return {
        "FATAL": counter.get("FATAL", 0),
        "ERROR": counter.get("ERROR", 0),
        "WARN": counter.get("WARN", 0),
        "INFO": counter.get("INFO", 0),
        "total": sum(counter.values()),
    }


def build_report(
    design: Design,
    stats: dict,
    netlist: RebuiltNetlist,
    issues: list[Issue],
    cli: Optional[CliResult] = None,
) -> dict:
    violations = cli.violations if cli else None
    if isinstance(violations, list):
        violation_count = len(violations)
        violation_preview = violations[:20]
    elif violations is None:
        violation_count = None
        violation_preview = []
    else:
        violation_count = 1
        violation_preview = [violations]

    cli_dict = {
        "available": cli.available if cli else False,
        "skipped": cli.skipped if cli else True,
        "skippedReason": cli.skipped_reason if cli else "未执行",
        "error": cli.error if cli else "",
        "sessionId": cli.session_id if cli else "",
        "doctorConnected": cli.doctor_connected if cli else None,
        "violationsCount": violation_count,
        "violations": violation_preview,
        "netlistPreview": cli.netlist_text[:800] if cli else "",
        "bomPreview": cli.bom_text[:400] if cli else "",
    }
    return {
        "tool": "SchemaGuard",
        "version": "0.1.0",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": stats.get("project", ""),
        "name": design.name,
        "stats": stats,
        "summary": _summary(issues),
        "issues": [issue.to_dict() for issue in issues],
        "netlist": [
            {
                "name": net.name,
                "powerNames": net.power_names,
                "pins": sorted(net.topology()),
            }
            for net in netlist.nets
        ],
        "cli": cli_dict,
        "warnings": design.warnings,
    }


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    issues = report["issues"]
    cli = report["cli"]

    lines = [
        f"# SchemaGuard 检查报告：{report['name']}",
        "",
        f"- 工程：`{report['project']}`",
        f"- 生成时间：{report['generatedAt']}",
        f"- 结果：**FATAL {summary['FATAL']} / ERROR {summary['ERROR']} / WARN {summary['WARN']}**（共 {summary['total']} 条）",
        f"- CLI 交叉验证：{'跳过' if cli.get('skipped') else '已执行'}"
        + (f"（{cli['skippedReason']}）" if cli.get("skippedReason") else ""),
    ]

    if not cli.get("skipped") and not cli.get("error"):
        lines += [
            f"- 官方 DRC 违规数：{cli.get('violationsCount')}",
            f"- 官方网表预览：`{(cli.get('netlistPreview') or '').splitlines()[:1]}`",
        ]
    elif cli.get("error"):
        lines.append(f"- CLI 诊断：{cli['error']}")

    lines += ["", "## 问题清单", ""]

    if not issues:
        lines.append("未发现问题。")
    else:
        rows = []
        for issue in issues:
            location = ""
            if issue.get("x") is not None and issue.get("y") is not None:
                location = f"({issue['x']}, {issue['y']})"
            rows.append(
                [
                    issue["ruleId"],
                    issue["level"],
                    issue["message"],
                    issue.get("designator") or "-",
                    issue.get("pin") or "-",
                    location or "-",
                    issue.get("primitiveId") or "-",
                    issue.get("suggestion") or "-",
                ]
            )
        lines.append(
            _markdown_table(
                ["规则", "级别", "问题", "位号", "引脚", "坐标", "图元ID", "修复建议"],
                rows,
            )
        )

    lines += ["", "## 重建网表", ""]
    nets = report.get("netlist", [])
    if not nets:
        lines.append("未重建出有效网络。")
    else:
        lines.append(
            _markdown_table(
                ["网络名", "电源符号", "成员"],
                [
                    [
                        net["name"] or "(未命名)",
                        ", ".join(net.get("powerNames", [])) or "-",
                        ", ".join(net["pins"]) or "-",
                    ]
                    for net in nets
                ],
            )
        )

    if report.get("warnings"):
        lines += ["", "## 解析警告", ""] + [f"- {warning}" for warning in report["warnings"]]

    lines.append("")
    return "\n".join(lines)


def write_reports(output_dir: str | Path, report: dict) -> dict:
    directory = Path(output_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "report.json"
    md_path = directory / "report.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return {"json": str(json_path), "markdown": str(md_path)}
