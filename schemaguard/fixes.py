"""把规则问题转换为可执行的 L4 修复项。"""

from __future__ import annotations

from typing import Iterable, Optional

from .models import Design, Issue


def _find_pin(design: Design, designator: str, label: str, primitive_id: str = ""):
    # 优先用 Issue 携带的复合图元 ID 精确定位，避免同名引脚（如 D1/D2）混淆。
    if primitive_id and ":" in primitive_id:
        component_id, pin_id = primitive_id.split(":", 1)
        for component in design.components:
            if component.id != component_id:
                continue
            for pin in component.pins:
                if pin.id == pin_id:
                    return component, pin
    for component in design.components:
        if component.designator != designator:
            continue
        for pin in component.pins:
            if label in (pin.name, pin.number, pin.ref):
                return component, pin
    return None, None


def _find_component(design: Design, designator: str):
    for component in design.components:
        if component.designator == designator:
            return component
    return None


def build_fix_plan(
    design: Design,
    issues: Iterable[Issue],
    supplier_id: Optional[str] = None,
    rules: Optional[set[str]] = None,
) -> list[dict]:
    """生成 apply_fixes.js 可消费的修复项列表。"""
    fixes: list[dict] = []
    for issue in issues:
        if rules is not None and issue.ruleId not in rules:
            continue

        if issue.ruleId == "R01":
            component, pin = _find_pin(design, issue.designator, issue.pin, issue.primitiveId)
            if component is None or pin is None:
                continue
            fixes.append(
                {
                    "ruleId": "R01",
                    "action": "setNoConnect",
                    "primitiveId": component.id,
                    # 官方 setNoConnect 要求 pinId 包含器件图元 ID，形如 <componentId>-<symbolPinId>。
                    "pinId": f"{component.id}-{pin.id}",
                    "pageId": component.page_id,
                    "designator": component.designator,
                    "pin": pin.name or pin.number,
                }
            )

        elif issue.ruleId == "R07" and supplier_id:
            component = _find_component(design, issue.designator)
            if component is None:
                continue
            fixes.append(
                {
                    "ruleId": "R07",
                    "action": "setSupplierId",
                    "primitiveId": component.id,
                    "pageId": component.page_id,
                    "designator": component.designator,
                    "supplierId": supplier_id,
                }
            )

    return fixes
