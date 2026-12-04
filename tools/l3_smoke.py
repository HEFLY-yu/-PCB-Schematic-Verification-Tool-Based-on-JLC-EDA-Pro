#!/usr/bin/env python3
"""可重复运行的 L3 冒烟测试。

用法：
    python tools/l3_smoke.py <真实.eprj3文件夹工程> [--apply] [--supplier-id Cxxxxx]

输出：
- CLI 是否可用、DRC 违规数、官方网表网络成员
- R01/R10 等规则结果摘要
- 可选：执行自动修复并输出修复前后对比
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from schemaguard.cli import run_apply, run_check  # noqa: E402
from schemaguard.cli_bridge import run_lceda_check, official_members_from_cli  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="SchemaGuard L3 冒烟测试")
    parser.add_argument("project", help="以 .eprj3 结尾的真实文件夹工程")
    parser.add_argument("--apply", action="store_true", help="同时执行自动修复闭环")
    parser.add_argument("--supplier-id", help="修复 R07 时写入的立创编号")
    parser.add_argument("--timeout", type=int, default=240)
    args = parser.parse_args()

    project = Path(args.project).expanduser()
    cli = run_lceda_check(project, timeout=args.timeout)
    report, paths = run_check(project, use_cli=True, timeout=args.timeout)

    result = {
        "project": str(project),
        "cli": {
            "available": cli.available,
            "skipped": cli.skipped,
            "error": cli.error,
            "doctorConnected": cli.doctor_connected,
            "drcViolations": cli.violations if isinstance(cli.violations, list) else None,
            "officialNetMembers": [
                sorted(member) for member in (official_members_from_cli(cli) or [])
            ],
        },
        "summary": report["summary"],
        "issues": [issue["ruleId"] for issue in report["issues"]],
        "reports": paths,
    }

    if args.apply:
        result["apply"] = run_apply(
            project,
            supplier_id=args.supplier_id,
            use_cli=True,
            timeout=args.timeout,
        )

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
