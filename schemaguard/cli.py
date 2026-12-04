"""SchemaGuard 命令行入口。"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .cli_bridge import CliResult, official_members_from_cli, run_lceda_apply, run_lceda_check
from .fixes import build_fix_plan
from .netlist import build_netlist
from .parser import parse_project
from .report import build_report, write_reports
from .rules import RuleContext, run_rules


def run_check(
    project: str | Path,
    use_cli: bool = True,
    output_dir: str | Path | None = None,
    verify_js: Path | None = None,
    timeout: int = 180,
) -> tuple[dict, dict]:
    """执行完整检查链并返回 (report, paths)。"""
    parsed = parse_project(project)
    netlist = build_netlist(parsed.design)

    cli_result = CliResult(skipped=True, skipped_reason="按参数要求跳过 CLI 交叉验证")
    if use_cli:
        cli_result = run_lceda_check(parsed.stats["project"], verify_js=verify_js, timeout=timeout)

    official_members = None
    if not cli_result.skipped and not cli_result.error:
        official_members = official_members_from_cli(cli_result)

    issues = run_rules(
        RuleContext(
            design=parsed.design,
            netlist=netlist,
            official_members=official_members,
            cli_report=cli_result.__dict__,
        )
    )

    report = build_report(parsed.design, parsed.stats, netlist, issues, cli_result)

    target = Path(project).expanduser()
    if output_dir is None:
        output_dir = target if target.is_dir() else target.parent
    paths = write_reports(output_dir, report)
    return report, paths


def run_apply(
    project: str | Path,
    supplier_id: str | None = None,
    rules: set[str] | None = None,
    use_cli: bool = True,
    output_dir: str | Path | None = None,
    timeout: int = 180,
) -> dict:
    """检测 → 生成修复项 → 回写 → 复验的闭环。"""
    target = Path(project).expanduser()
    before_report, _ = run_check(target, use_cli=False, output_dir=output_dir, timeout=timeout)

    parsed = parse_project(target)
    netlist = build_netlist(parsed.design)
    issues = run_rules(RuleContext(design=parsed.design, netlist=netlist))
    fixes = build_fix_plan(parsed.design, issues, supplier_id=supplier_id, rules=rules)

    apply_result = CliResult(skipped=True, skipped_reason="dry-run：未调用 lceda-pro")
    after_report = before_report
    if fixes and use_cli:
        apply_result = run_lceda_apply(target, fixes, timeout=timeout)
        if not apply_result.skipped and not apply_result.error:
            after_report, _ = run_check(target, use_cli=True, output_dir=output_dir, timeout=timeout)

    summary = {
        "tool": "SchemaGuard",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": str(target),
        "fixes": fixes,
        "dryRun": not use_cli,
        "cli": {
            "skipped": apply_result.skipped,
            "skippedReason": apply_result.skipped_reason,
            "error": apply_result.error,
            "result": apply_result.payload,
        },
        "before": before_report["summary"],
        "after": after_report["summary"],
        "beforeIssues": [issue["ruleId"] for issue in before_report["issues"]],
        "afterIssues": [issue["ruleId"] for issue in after_report["issues"]],
    }

    out_dir = Path(output_dir).expanduser() if output_dir else (target if target.is_dir() else target.parent)
    out_dir.mkdir(parents=True, exist_ok=True)
    apply_path = out_dir / "apply_report.json"
    apply_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    summary["applyReport"] = str(apply_path)
    return summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="schemaguard", description="原理图网表校验与自动纠错助手")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="检查一个 .eprj3 工程")
    check.add_argument("project", help="工程路径、.esch2 文件或目录")
    check.add_argument("--no-cli", action="store_true", help="跳过 lceda-pro CLI 交叉验证")
    check.add_argument("--output", help="报告输出目录，默认与工程同级")
    check.add_argument("--verify-js", help="自定义 verify.js 路径")
    check.add_argument("--timeout", type=int, default=180, help="CLI 超时秒数")

    apply = sub.add_parser("apply", help="自动修复可修复的问题并复验")
    apply.add_argument("project", help="真实 .eprj3 文件夹工程路径")
    apply.add_argument("--rules", default="R01,R07", help="允许修复的规则，逗号分隔（默认 R01,R07）")
    apply.add_argument("--supplier-id", help="修复 R07 时写入的立创编号，如 C25804")
    apply.add_argument("--no-cli", action="store_true", help="仅生成修复计划，不回写")
    apply.add_argument("--output", help="报告输出目录")
    apply.add_argument("--timeout", type=int, default=180, help="CLI 超时秒数")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "check":
        report, paths = run_check(
            args.project,
            use_cli=not args.no_cli,
            output_dir=args.output,
            verify_js=Path(args.verify_js) if args.verify_js else None,
            timeout=args.timeout,
        )
        summary = report["summary"]
        print(
            f"[SchemaGuard] {report['name']}: "
            f"FATAL={summary['FATAL']} ERROR={summary['ERROR']} WARN={summary['WARN']}"
        )
        for issue in report["issues"]:
            location = (
                f" @({issue['x']},{issue['y']})" if issue.get("x") is not None and issue.get("y") is not None else ""
            )
            print(f"  {issue['level']:<5} {issue['ruleId']} {issue['message']}{location}")
        print(f"[SchemaGuard] 报告：{paths['json']} | {paths['markdown']}")
        return 1 if summary["FATAL"] or summary["ERROR"] else 0

    if args.command == "apply":
        allowed = {item.strip() for item in args.rules.split(",") if item.strip()}
        summary = run_apply(
            args.project,
            supplier_id=args.supplier_id,
            rules=allowed,
            use_cli=not args.no_cli,
            output_dir=args.output,
            timeout=args.timeout,
        )
        print(
            f"[SchemaGuard] 修复项 {len(summary['fixes'])} 条；"
            f"修复前 {summary['before']} → 修复后 {summary['after']}"
        )
        for fix in summary["fixes"]:
            print(f"  {fix['ruleId']} {fix['action']} {fix.get('designator', '')} {fix.get('pin', '')}")
        if summary["cli"].get("error"):
            print(f"[SchemaGuard] CLI 错误：{summary['cli']['error']}")
        print(f"[SchemaGuard] 修复报告：{summary['applyReport']}")
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
