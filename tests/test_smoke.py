"""SchemaGuard 冒烟测试：三个案例 + 反向用例 + 最终一致性 + R10。"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from schemaguard.cli import run_check  # noqa: E402
from schemaguard.fixes import build_fix_plan  # noqa: E402
from schemaguard.netlist import build_netlist  # noqa: E402
from schemaguard.parser import parse_project  # noqa: E402
from schemaguard.rules import RuleContext, rule_r10_netlist_mismatch, run_rules  # noqa: E402


def issue_ids(report: dict) -> list[str]:
    return [issue["ruleId"] for issue in report["issues"]]


class SchemaGuardSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        subprocess.run(
            [sys.executable, "cases/generate_cases.py"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )

    def check(self, case: str, filename: str = "case.eprj3") -> dict:
        report, _ = run_check(ROOT / "cases" / case / filename, use_cli=False)
        return report

    def test_tc1_dangling_pin(self) -> None:
        report = self.check("tc1-dangling-pin")
        self.assertEqual(issue_ids(report), ["R01"])
        issue = report["issues"][0]
        self.assertEqual(issue["designator"], "U1")
        self.assertEqual(issue["pin"], "P1.3")
        self.assertEqual((issue["x"], issue["y"]), (100.0, 130.0))
        self.assertIn("NO_CONNECT", issue["suggestion"])

    def test_tc1_fixed(self) -> None:
        self.assertEqual(issue_ids(self.check("tc1-dangling-pin", "case-fixed.eprj3")), [])

    def test_tc2_power_short(self) -> None:
        report = self.check("tc2-power-short")
        self.assertEqual(issue_ids(report), ["R02"])
        message = report["issues"][0]["message"]
        self.assertIn("VCC", message)
        self.assertIn("GND", message)

    def test_tc2_fixed(self) -> None:
        self.assertEqual(issue_ids(self.check("tc2-power-short", "case-fixed.eprj3")), [])

    def test_tc3_bom_and_label(self) -> None:
        report = self.check("tc3-bom-and-label")
        self.assertEqual(issue_ids(report), ["R05", "R07", "R07"])
        labels = [issue["message"] for issue in report["issues"]]
        self.assertTrue(any("LED_ANODE" in text for text in labels))
        self.assertEqual(sum("R1" in text or "R2" in text for text in labels), 2)

    def test_tc3_fixed(self) -> None:
        self.assertEqual(issue_ids(self.check("tc3-bom-and-label", "case-fixed.eprj3")), [])

    def test_final_consistency_prefers_higher_ticket(self) -> None:
        parsed = parse_project(ROOT / "cases" / "tc1-dangling-pin" / "case.eprj3")
        netlist = build_netlist(parsed.design)
        names = {net.name for net in netlist.nets}
        self.assertIn("SIG", names)
        self.assertNotIn("OLD", names)

    def test_r10_netlist_mismatch(self) -> None:
        parsed = parse_project(ROOT / "cases" / "tc1-dangling-pin" / "case.eprj3")
        netlist = build_netlist(parsed.design)
        static_members = [
            {pin.ref.lower().replace(".", "-") for pin in net.pins}
            for net in netlist.nets
            if len(net.pins) >= 2
        ]

        mismatch = rule_r10_netlist_mismatch(
            RuleContext(parsed.design, netlist, official_members=[{"u1-1", "u1-2"}])
        )
        self.assertEqual(len(mismatch), 1)
        self.assertEqual(mismatch[0].ruleId, "R10")
        self.assertEqual(mismatch[0].level, "FATAL")

        match = rule_r10_netlist_mismatch(
            RuleContext(parsed.design, netlist, official_members=static_members)
        )
        self.assertEqual(match, [])

    def test_fix_plan_for_r01(self) -> None:
        parsed = parse_project(ROOT / "cases" / "tc1-dangling-pin" / "case.eprj3")
        netlist = build_netlist(parsed.design)
        issues = run_rules(RuleContext(parsed.design, netlist))
        fixes = build_fix_plan(parsed.design, issues)
        self.assertEqual(len(fixes), 1)
        self.assertEqual(fixes[0]["ruleId"], "R01")
        self.assertEqual(fixes[0]["action"], "setNoConnect")
        self.assertEqual(fixes[0]["primitiveId"], "u1")
        self.assertEqual(fixes[0]["pinId"], "u1-pin-4")

    def test_fix_plan_for_r07_requires_supplier_id(self) -> None:
        parsed = parse_project(ROOT / "cases" / "tc3-bom-and-label" / "case.eprj3")
        netlist = build_netlist(parsed.design)
        issues = run_rules(RuleContext(parsed.design, netlist))
        self.assertEqual(build_fix_plan(parsed.design, issues), [])
        fixes = build_fix_plan(parsed.design, issues, supplier_id="C25804")
        self.assertEqual(len(fixes), 2)
        self.assertTrue(all(fix["action"] == "setSupplierId" for fix in fixes))


if __name__ == "__main__":
    unittest.main()
