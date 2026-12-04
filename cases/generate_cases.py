#!/usr/bin/env python3
"""生成三个 SchemaGuard 测试工程（含反向用例）。

夹具按嘉立创EDA V3 的“行记录”语法构造：

    { "type": "TYPE", "id": "UUID", "ticket": 1 }||{ "key": "value" }|

使用最小图元方言覆盖规则验证所需的 COMPONENT / PIN / WIRE / NETLABEL /
NO_CONNECT / POWER / ATTR / INSTANCE 记录。它们不是编辑器保存的完整工程，
但能被 L1 静态解析器处理，用于确定性回归测试。

运行：

    python cases/generate_cases.py

输出：

    cases/tc1-dangling-pin/case.eprj3
    cases/tc1-dangling-pin/case-fixed.eprj3
    cases/tc2-power-short/case.eprj3
    cases/tc2-power-short/case-fixed.eprj3
    cases/tc3-bom-and-label/case.eprj3
    cases/tc3-bom-and-label/case-fixed.eprj3
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path


def rec(record_type: str, inner: dict, record_id: str | None = None, ticket: int = 1) -> str:
    outer = {"type": record_type, "ticket": ticket}
    if record_id is not None:
        outer["id"] = record_id
    return (
        json.dumps(outer, separators=(",", ":"), ensure_ascii=False)
        + "||"
        + json.dumps(inner, separators=(",", ":"), ensure_ascii=False)
        + "|"
    )


def dochead(doc_type: str, uuid: str, client: str = "1") -> str:
    return (
        '{"type":"DOCHEAD"}||'
        + json.dumps({"docType": doc_type, "uuid": uuid, "client": client}, separators=(",", ":"))
        + "|"
    )


def attr(parent: str, key: str, value: str, attr_id: str, ticket: int = 1) -> str:
    return rec(
        "ATTR",
        {
            "parentId": parent,
            "key": key,
            "value": value,
            "keyVisible": False,
            "valueVisible": False,
        },
        attr_id,
        ticket,
    )


def write_eprj3(path: Path, lines: list[str], description: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    project_json = {
        "schemaVersion": "3.0-fixture",
        "name": path.parent.name,
        "description": description,
        "documents": ["sch/sheet1.esch2"],
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("project.json", json.dumps(project_json, ensure_ascii=False, indent=2))
        archive.writestr("sch/sheet1.esch2", "\n".join(lines) + "\n")
    print(f"生成 {path}")


# ---------------------------------------------------------------------------
# TC1：悬空引脚（R01）
# ---------------------------------------------------------------------------

def tc1_lines(fixed: bool) -> list[str]:
    sym = "sym-mcu8"
    page = "page-tc1"
    lines = [dochead("SYMBOL", sym, "1"), rec("META", {"name": "MCU8"})]

    for key in ("Designator", "Symbol", "Device", "SupplierId", "LCSC"):
        lines.append(attr("", key, "", f"{sym}-attr-{key}"))

    pin_names = [f"P1.{i}" for i in range(8)]
    pin_positions = [(0, 0), (0, 10), (0, 20), (0, 30), (40, 30), (40, 20), (40, 10), (40, 0)]
    for index, (name, (px, py)) in enumerate(zip(pin_names, pin_positions), start=1):
        pin_id = f"pin-{index}"
        lines.append(rec("PIN", {"electric": 0, "positionX": px, "positionY": py, "rotation": 0}, pin_id))
        lines.append(attr(pin_id, "NUMBER", str(index), f"{pin_id}-num"))
        lines.append(attr(pin_id, "NAME", name, f"{pin_id}-name"))

    lines.append(dochead("SCH_PAGE", page, "1"))
    lines.append(rec("META", {"name": "Sheet1"}))

    component = "u1"
    lines.append(rec("COMPONENT", {"positionX": 100, "positionY": 100, "rotation": 0}, component))
    lines.append(attr(component, "Designator", "U1", "u1-des"))
    lines.append(attr(component, "Symbol", sym, "u1-sym"))
    lines.append(attr(component, "Device", "dev-mcu8", "u1-dev"))
    lines.append(attr(component, "SupplierId", "C12345", "u1-lcsc"))

    # 最终一致性演示：旧记录 ticket=1 后被 ticket=2 覆盖，
    # 解析器必须采用高 ticket 的完整连线。
    lines.append(
        rec(
            "WIRE",
            {"dots": [[100, 100, 100, 110]], "strokeColor": None},
            "wire-sig",
            ticket=1,
        )
    )
    lines.append(attr("wire-sig", "NET", "OLD", "wire-sig-net-old", ticket=1))
    lines.append(
        rec(
            "WIRE",
            {
                "dots": [
                    [100, 100, 100, 110, 100, 120, 140, 120, 140, 110, 140, 100, 140, 130]
                ]
            },
            "wire-sig",
            ticket=2,
        )
    )
    lines.append(attr("wire-sig", "NET", "SIG", "wire-sig-net", ticket=2))

    if fixed:
        # 反向用例：给 P1.3 补 NO_CONNECT 后 R01 应消失
        lines.append(rec("NO_CONNECT", {"pinRef": "U1.P1.3"}, "nc-p13"))

    return lines


# ---------------------------------------------------------------------------
# TC2：电源与地短路（R02）
# ---------------------------------------------------------------------------

def tc2_lines(fixed: bool) -> list[str]:
    page = "page-tc2"
    lines = [dochead("SCH_PAGE", page, "1"), rec("META", {"name": "Sheet1"})]

    lines.append(rec("POWER", {"positionX": 100, "positionY": 100, "net": "VCC"}, "pw-vcc"))
    lines.append(rec("POWER", {"positionX": 100, "positionY": 200, "net": "GND"}, "pw-gnd"))

    if not fixed:
        # 反向用例中移除这根短接线，两个电源网络应各自独立
        lines.append(
            rec("WIRE", {"dots": [[100, 100, 100, 200]]}, "wire-short")
        )
        lines.append(attr("wire-short", "NET", "SHORT", "wire-short-net"))

    return lines


# ---------------------------------------------------------------------------
# TC3：缺立创编号 + 悬空网络标签（R07 / R05）
# ---------------------------------------------------------------------------

def tc3_lines(fixed: bool) -> list[str]:
    sym = "sym-r"
    page = "page-tc3"
    lines = [dochead("SYMBOL", sym, "1"), rec("META", {"name": "R"})]

    for key in ("Designator", "Symbol", "Device", "SupplierId", "LCSC"):
        lines.append(attr("", key, "", f"{sym}-attr-{key}"))

    for index, (px, py) in enumerate([(0, 0), (10, 0)], start=1):
        pin_id = f"r-pin-{index}"
        lines.append(rec("PIN", {"electric": 0, "positionX": px, "positionY": py}, pin_id))
        lines.append(attr(pin_id, "NUMBER", str(index), f"{pin_id}-num"))
        lines.append(attr(pin_id, "NAME", str(index), f"{pin_id}-name"))

    lines.append(dochead("SCH_PAGE", page, "1"))
    lines.append(rec("META", {"name": "Sheet1"}))

    for designator, y in (("R1", 100), ("R2", 200)):
        cid = f"c-{designator.lower()}"
        lines.append(rec("COMPONENT", {"positionX": 100, "positionY": y, "rotation": 0}, cid))
        lines.append(attr(cid, "Designator", designator, f"{cid}-des"))
        lines.append(attr(cid, "Symbol", sym, f"{cid}-sym"))
        lines.append(attr(cid, "Device", "dev-r", f"{cid}-dev"))
        if fixed:
            lines.append(attr(cid, "SupplierId", "C25804", f"{cid}-lcsc"))

        wire_id = f"wire-{designator.lower()}"
        lines.append(rec("WIRE", {"dots": [[100, y, 110, y]]}, wire_id))
        lines.append(attr(wire_id, "NET", f"N{designator[-1]}", f"{wire_id}-net"))

    label_x, label_y = (100, 100) if fixed else (300, 300)
    lines.append(rec("NETLABEL", {"positionX": label_x, "positionY": label_y, "name": "LED_ANODE"}, "label-led"))

    return lines


def main() -> None:
    root = Path(__file__).resolve().parent

    specs = [
        ("tc1-dangling-pin", tc1_lines, "TC1：8 引脚 MCU，P1.3 悬空"),
        ("tc2-power-short", tc2_lines, "TC2：VCC 与 GND 被导线短接"),
        ("tc3-bom-and-label", tc3_lines, "TC3：缺立创编号 + 悬空网络标签"),
    ]

    for folder, builder, description in specs:
        directory = root / folder
        write_eprj3(directory / "case.eprj3", builder(fixed=False), description + "（问题版）")
        write_eprj3(directory / "case-fixed.eprj3", builder(fixed=True), description + "（修复版）")

    print("三个测试工程及反向用例生成完毕。")


if __name__ == "__main__":
    main()
