"""L2：确定性规则引擎（R01–R10）。"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable, List, Optional, Set

from .models import Design, Issue, LEVEL_ORDER, Net, Pin
from .netlist import RebuiltNetlist, topology_signatures


def _normalize_ref(ref: str) -> str:
    return ref.strip().lower().replace(".", "-")


@dataclass
class RuleContext:
    design: Design
    netlist: RebuiltNetlist
    official_members: Optional[List[Set[str]]] = None
    cli_report: Optional[dict] = None


def _net_has_external_connection(net: Net) -> bool:
    return bool(net.wires or net.labels or net.powers) or len(net.pins) > 1


def _pin_location(pin: Pin) -> tuple:
    return pin.x, pin.y, pin.primitive_id


def _pin_label(pin: Pin) -> str:
    """优先展示引脚名（如 P1.3），便于与数据手册/报告对照。"""
    return pin.name or pin.number


def _issue_for_pin(rule_id: str, level: str, message: str, pin: Pin, suggestion: str) -> Issue:
    x, y, primitive = _pin_location(pin)
    return Issue(
        ruleId=rule_id,
        level=level,
        message=message,
        designator=pin.designator,
        pin=_pin_label(pin),
        x=x,
        y=y,
        primitiveId=primitive,
        suggestion=suggestion,
    )


def rule_r01_dangling_pin(ctx: RuleContext) -> List[Issue]:
    """R01 悬空引脚：未接线且未标记 NO_CONNECT。"""
    issues: List[Issue] = []
    no_connect_pins = {
        id(ctx.design.pin_by_ref(nc.pin_ref))
        for nc in ctx.design.no_connects
        if ctx.design.pin_by_ref(nc.pin_ref) is not None
    }

    for component in ctx.design.components:
        for pin in component.pins:
            net = next(
                (n for n in ctx.netlist.nets if any(p is pin for p in n.pins)),
                None,
            )
            connected = net is not None and _net_has_external_connection(net)
            if not connected and id(pin) not in no_connect_pins:
                issues.append(
                    _issue_for_pin(
                        "R01",
                        "FATAL",
                        f"引脚 {_pin_label(pin)} 悬空：未接线且未标记 NO_CONNECT",
                        pin,
                        "为该引脚接线，或添加 NO_CONNECT 标记",
                    )
                )
    return issues


def rule_r02_power_short(ctx: RuleContext) -> List[Issue]:
    """R02 电源/地短路：不同网络名的电源符号被同一网络连通。"""
    issues: List[Issue] = []
    for net in ctx.netlist.nets:
        names = sorted({name for name in net.power_names if name})
        if len(names) < 2:
            continue
        first = net.powers[0] if net.powers else None
        issues.append(
            Issue(
                ruleId="R02",
                level="FATAL",
                message=f"电源网络短路：{names[0]} 与 {names[1]} 被同一网络连通",
                designator="",
                pin="",
                x=first.x if first else None,
                y=first.y if first else None,
                primitiveId=first.id if first else "",
                suggestion="断开短接线，或检查电源符号的网络名是否误标",
            )
        )
    return issues


def rule_r03_output_output(ctx: RuleContext) -> List[Issue]:
    """R03 输出-输出直连：依据引脚 electric=2（OUTPUT）判定。"""
    issues: List[Issue] = []
    for net in ctx.netlist.nets:
        outputs = [pin for pin in net.pins if pin.electric == 2]
        if len(outputs) < 2 or len({pin.component_id for pin in outputs}) < 2:
            continue
        first, second = outputs[0], outputs[1]
        issues.append(
            _issue_for_pin(
                "R03",
                "FATAL",
                f"输出引脚直连：{first.ref} 与 {second.ref} 均为 OUTPUT",
                first,
                "在两个输出之间加入缓冲/分压，或改接为输入引脚",
            )
        )
    return issues


def rule_r04_duplicate_designator(ctx: RuleContext) -> List[Issue]:
    """R04 重复位号：同页或跨页位号冲突。"""
    issues: List[Issue] = []
    groups: dict = {}
    for component in ctx.design.components:
        if component.designator:
            groups.setdefault(component.designator, []).append(component)
    for designator, components in sorted(groups.items()):
        if len(components) < 2:
            continue
        pages = sorted({c.page_id for c in components})
        for component in components[1:]:
            issues.append(
                Issue(
                    ruleId="R04",
                    level="ERROR",
                    message=(
                        f"位号 {designator} 重复出现 {len(components)} 次"
                        + (f"（跨页：{', '.join(pages)}）" if len(pages) > 1 else "")
                    ),
                    designator=designator,
                    x=component.x,
                    y=component.y,
                    primitiveId=component.id,
                    suggestion="为其中一个元件分配新的唯一位号",
                )
            )
    return issues


def rule_r05_dangling_label(ctx: RuleContext) -> List[Issue]:
    """R05 网络标签悬空：NETLABEL 未落在任何 WIRE 上。"""
    issues: List[Issue] = []
    for net in ctx.netlist.nets:
        if net.wires or not net.labels:
            continue
        for label in net.labels:
            issues.append(
                Issue(
                    ruleId="R05",
                    level="ERROR",
                    message=f"网络标签 {label.name} 悬空：未落在任何导线上",
                    x=label.x,
                    y=label.y,
                    primitiveId=label.id,
                    suggestion="把标签移动到导线端点或导线经过的位置",
                )
            )
    return issues


def rule_r06_single_ended_net(ctx: RuleContext) -> List[Issue]:
    """R06 单端网络：网络仅一个连接点，疑似漏连。"""
    issues: List[Issue] = []
    for net in ctx.netlist.nets:
        if len(net.pins) != 1 or net.powers or net.labels or not net.wires:
            continue
        pin = net.pins[0]
        issues.append(
            _issue_for_pin(
                "R06",
                "WARN",
                f"网络 {net.name or '未命名'} 仅连接 {pin.ref} 一个引脚，疑似漏连",
                pin,
                "确认是否还应连接其他引脚、网络标签或电源符号",
            )
        )
    return issues


def rule_r07_missing_lcsc(ctx: RuleContext) -> List[Issue]:
    """R07 缺立创编号：元件无 supplierId / LCSC C 号。"""
    issues: List[Issue] = []
    for component in ctx.design.components:
        if component.designator and not component.supplier_id:
            issues.append(
                Issue(
                    ruleId="R07",
                    level="WARN",
                    message=f"元件 {component.designator} 缺少立创编号（supplierId / LCSC）",
                    designator=component.designator,
                    x=component.x,
                    y=component.y,
                    primitiveId=component.id,
                    suggestion="在元件属性中补充 SupplierId 或 LCSC C 号",
                )
            )
    return issues


def rule_r08_noconnect_conflict(ctx: RuleContext) -> List[Issue]:
    """R08 NO_CONNECT 矛盾：被标记不连接的引脚实际已接线。"""
    issues: List[Issue] = []
    for marker in ctx.design.no_connects:
        pin = ctx.design.pin_by_ref(marker.pin_ref)
        if pin is None:
            continue
        net = next((n for n in ctx.netlist.nets if any(p is pin for p in n.pins)), None)
        if net is not None and _net_has_external_connection(net):
            x, y, primitive = _pin_location(pin)
            issues.append(
                Issue(
                    ruleId="R08",
                    level="WARN",
                    message=f"引脚 {pin.ref} 已标记 NO_CONNECT，但实际已连接到网络",
                    designator=pin.designator,
                    pin=_pin_label(pin),
                    x=x,
                    y=y,
                    primitiveId=primitive or marker.id,
                    suggestion="删除 NO_CONNECT 标记，或移除该引脚的连线",
                )
            )
    return issues


def rule_r09_property_override(ctx: RuleContext) -> List[Issue]:
    """R09 属性覆盖异常：INSTANCE 引用了库中不存在的属性键。"""
    known: Set[str] = set()
    for keys in ctx.design.symbol_attr_keys.values():
        known |= set(keys)
    if not known:
        return []

    issues: List[Issue] = []
    for override in ctx.design.instances:
        if override.key not in known:
            issues.append(
                Issue(
                    ruleId="R09",
                    level="WARN",
                    message=f"属性覆盖键 {override.key} 在符号库中不存在",
                    x=None,
                    y=None,
                    primitiveId=override.id,
                    suggestion="检查拼写，或在符号库中新增该属性键",
                )
            )
    return issues


def rule_r10_netlist_mismatch(ctx: RuleContext) -> List[Issue]:
    """R10 网表不一致：静态网表与官方 Protel2 网表拓扑不一致。"""
    if ctx.official_members is None:
        return []

    static_members = []
    for net in ctx.netlist.nets:
        members = {_normalize_ref(ref) for ref in net.topology()}
        # 单引脚“网络”是悬空引脚的产物，官方网表不会导出；由 R01 负责报告。
        if len(members) >= 2:
            static_members.append(members)

    static_sigs = topology_signatures(static_members)
    official_sigs = topology_signatures(ctx.official_members)
    if static_sigs == official_sigs:
        return []

    missing = sorted({ref for sig in official_sigs - static_sigs for ref in sig})
    extra = sorted({ref for sig in static_sigs - official_sigs for ref in sig})
    detail = []
    if missing:
        detail.append(f"官方有而静态缺失：{', '.join(missing[:8])}")
    if extra:
        detail.append(f"静态有而官方缺失：{', '.join(extra[:8])}")

    return [
        Issue(
            ruleId="R10",
            level="FATAL",
            message="网表漂移：静态重建拓扑与官方导出网表不一致（" + "；".join(detail) + "）",
            suggestion="重新保存原理图，检查符号引脚编号与导线连接，然后复验",
        )
    ]


ALL_RULES = [
    rule_r01_dangling_pin,
    rule_r02_power_short,
    rule_r03_output_output,
    rule_r04_duplicate_designator,
    rule_r05_dangling_label,
    rule_r06_single_ended_net,
    rule_r07_missing_lcsc,
    rule_r08_noconnect_conflict,
    rule_r09_property_override,
    rule_r10_netlist_mismatch,
]


def run_rules(ctx: RuleContext) -> List[Issue]:
    issues: List[Issue] = []
    for rule in ALL_RULES:
        issues.extend(rule(ctx))
    issues.sort(key=lambda issue: (LEVEL_ORDER.get(issue.level, 9), issue.ruleId, issue.designator, issue.pin))
    return issues
