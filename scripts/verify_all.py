#!/usr/bin/env python3
"""本地一键验证：生成夹具 → 运行测试 → 静态检查三个案例。

用法：
    python scripts/verify_all.py

可选 L3 冒烟（需本机安装 lceda-pro 与真实 .eprj3 工程）：
    python scripts/verify_all.py --l3 <真实工程路径>
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(command: list[str]) -> int:
    print("+", " ".join(command))
    result = subprocess.run(command, cwd=ROOT, check=False)
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="SchemaGuard 本地验证")
    parser.add_argument("--l3", help="真实 .eprj3 文件夹工程路径，提供时运行 L3 冒烟")
    args = parser.parse_args()

    steps = [
        [sys.executable, "cases/generate_cases.py"],
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
    ]

    for case in ("tc1-dangling-pin", "tc2-power-short", "tc3-bom-and-label"):
        # check 在发现 FATAL/ERROR 时返回 1，这是预期行为。
        steps.append(
            [sys.executable, "-m", "schemaguard", "check", f"cases/{case}/case.eprj3", "--no-cli"]
        )

    for case in ("tc1-dangling-pin", "tc2-power-short", "tc3-bom-and-label"):
        steps.append(
            [sys.executable, "-m", "schemaguard", "check", f"cases/{case}/case-fixed.eprj3", "--no-cli"]
        )

    for command in steps:
        code = run(command)
        expected = 1 if "case.eprj3" in " ".join(command) and "--no-cli" in command else 0
        if code != expected:
            print(f"FAILED: {command} -> exit {code}, expected {expected}")
            return 1

    if args.l3:
        code = run([sys.executable, "tools/l3_smoke.py", args.l3])
        if code != 0:
            return code

    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
