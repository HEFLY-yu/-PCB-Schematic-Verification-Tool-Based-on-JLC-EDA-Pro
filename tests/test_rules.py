"""R03/R04/R06/R08/R09 的单元级规则测试。

这些规则不需要完整 .eprj3 夹具，直接构造 L1 中间模型即可验证判定逻辑。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from schemaguard.models import Component, Design, InstanceOverride, NoConnect, Pin, Point, Wire  # noqa: E402
from schemaguard.netlist import build_netlist  # noqa: E402
from schemaguard.rules import (  # noqa: E402
    RuleContext,
    rule_r03_output_output,
    rule_r04_duplicate_designator,
    rule_r06_single_ended_net,
    rule_r08_noconnect_conflict,
    rule_r09_property_override,
)


def make_component(designator: str, x: float, y: float, pin_id: str = "p1") -> Component:
    component = Component(id=f"c-{designator}", designator=designator, x=x, y=y, page_id="page1")
    component.pins.append(
        Pin(
            id=pin_id,
            number="1",
            name="IO",
            electric=0,
            x=x,
            y=y,
            component_id=component.id,
            designator=designator,
            primitive_id=f"{component.id}:{pin_id}",
        )
    )
    return component


def context(design: Design) -> RuleContext:
    return RuleContext(design=design, netlist=build_netlist(design))


class RemainingRuleTests(unittest.TestCase):
    def test_r03_output_output(self) -> None:
        design = Design()
        first = make_component("U1", 100, 100)
        second = make_component("U2", 200, 100)
        first.pins[0].electric = 2
        second.pins[0].electric = 2
        design.components = [first, second]
        design.wires = [Wire(id="w1", points=[Point(100, 100), Point(200, 100)], net="BUS")]

        issues = rule_r03_output_output(context(design))
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].ruleId, "R03")
        self.assertEqual(issues[0].level, "FATAL")

    def test_r04_duplicate_designator(self) -> None:
        design = Design()
        design.components = [make_component("R1", 100, 100), make_component("R1", 200, 100)]
        issues = rule_r04_duplicate_designator(context(design))
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].ruleId, "R04")
        self.assertEqual(issues[0].level, "ERROR")

    def test_r06_single_ended_net(self) -> None:
        design = Design()
        component = make_component("U1", 100, 100)
        design.components = [component]
        design.wires = [Wire(id="w1", points=[Point(100, 100), Point(150, 100)], net="LONE")]

        issues = rule_r06_single_ended_net(context(design))
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].ruleId, "R06")
        self.assertEqual(issues[0].level, "WARN")

    def test_r08_noconnect_conflict(self) -> None:
        design = Design()
        component = make_component("U1", 100, 100)
        design.components = [component]
        design.wires = [Wire(id="w1", points=[Point(100, 100), Point(150, 100)], net="NET")]
        design.no_connects = [NoConnect(id="nc1", pin_ref="U1.1")]

        issues = rule_r08_noconnect_conflict(context(design))
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].ruleId, "R08")
        self.assertEqual(issues[0].level, "WARN")

    def test_r09_unknown_property_key(self) -> None:
        design = Design()
        design.symbol_attr_keys = {"sym1": {"Designator", "SupplierId"}}
        design.instances = [InstanceOverride(id="inst1", key="BogusKey", value="x")]
        issues = rule_r09_property_override(context(design))
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].ruleId, "R09")
        self.assertEqual(issues[0].level, "WARN")

        design.instances = [InstanceOverride(id="inst2", key="Designator", value="U1")]
        self.assertEqual(rule_r09_property_override(context(design)), [])


if __name__ == "__main__":
    unittest.main()
