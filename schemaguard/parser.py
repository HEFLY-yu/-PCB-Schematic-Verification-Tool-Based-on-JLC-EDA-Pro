"""L1：.eprj3 / .esch2 静态解析层。

实现要点（对齐嘉立创EDA V3 文件格式）：
- 每条记录形如 ``{outer}||{inner}|``；外层含 type/id/ticket，内层为原子数据。
- 内层为空字符串表示删除记录。
- DOCHEAD 标识文档分段，携带 docType/uuid/client。
- 最终一致性：按 (doc_uuid, type, id) 取 ticket 最大者；ticket 相同取 client 较小者。

当前实现对夹具方言与官方核心记录保持兼容，符号库/多 PART/层次图等完整语义待补齐。
"""

from __future__ import annotations

import json
import math
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .models import (
    Component,
    Design,
    InstanceOverride,
    NetLabel,
    NoConnect,
    Pin,
    Point,
    PowerSymbol,
    SymbolPinTemplate,
    Wire,
)


@dataclass
class RawRecord:
    doc_uuid: str
    doc_type: str
    client: str
    type: str
    id: Optional[str]
    ticket: int
    data: Optional[dict]
    deleted: bool
    seq: int


@dataclass
class ParseResult:
    design: Design
    stats: dict


def _as_number(value, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _record_key(record: RawRecord) -> Tuple[str, str, str]:
    return (record.doc_uuid, record.type, record.id or "")


def _json_line(outer: dict, inner: str) -> str:
    return json.dumps(outer, separators=(",", ":"), ensure_ascii=False) + "||" + inner + "|"


def parse_text(text: str, source: str = "<memory>") -> List[RawRecord]:
    """把一份 .esch2 日志文本解析为原始记录列表。"""
    records: List[RawRecord] = []
    current_uuid = f"{source}:default"
    current_type = "UNKNOWN"
    current_client = "~"
    seq = 0

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("//"):
            continue
        parts = line.split("||", 1)
        if len(parts) != 2:
            continue
        outer_text, inner_text = parts
        if inner_text.endswith("|"):
            inner_text = inner_text[:-1]
        try:
            outer = json.loads(outer_text)
        except json.JSONDecodeError:
            continue
        if not isinstance(outer, dict):
            continue

        rec_type = str(outer.get("type", "")).upper()
        if rec_type == "DOCHEAD":
            try:
                head = json.loads(inner_text) if inner_text.strip() else {}
            except json.JSONDecodeError:
                head = {}
            current_uuid = str(head.get("uuid") or f"{source}:doc{lineno}")
            current_type = str(head.get("docType", "UNKNOWN")).upper()
            current_client = str(head.get("client", "~"))
            continue

        deleted = inner_text.strip() == ""
        data: Optional[dict] = None
        if not deleted:
            try:
                parsed = json.loads(inner_text)
                data = parsed if isinstance(parsed, dict) else {"value": parsed}
            except json.JSONDecodeError:
                data = None
                deleted = True

        records.append(
            RawRecord(
                doc_uuid=current_uuid,
                doc_type=current_type,
                client=current_client,
                type=rec_type,
                id=(str(outer["id"]) if outer.get("id") is not None else None),
                ticket=int(_as_number(outer.get("ticket", 0))),
                data=data,
                deleted=deleted,
                seq=seq,
            )
        )
        seq += 1

    return records


def resolve_records(records: Iterable[RawRecord]) -> List[RawRecord]:
    """按官方最终一致性规则选出每个键的最终记录。"""
    winners: Dict[Tuple[str, str, str], RawRecord] = {}
    for record in records:
        key = _record_key(record)
        current = winners.get(key)
        if current is None:
            winners[key] = record
            continue
        if record.ticket > current.ticket:
            winners[key] = record
        elif record.ticket == current.ticket and record.client < current.client:
            winners[key] = record
        elif record.ticket == current.ticket and record.client == current.client and record.seq > current.seq:
            winners[key] = record
    return [record for record in winners.values() if not record.deleted and record.data is not None]


def _attrs_by_parent(records: Iterable[RawRecord]) -> Dict[str, Dict[str, str]]:
    result: Dict[str, Dict[str, str]] = {}
    for record in records:
        if record.type != "ATTR" or record.data is None:
            continue
        parent = str(record.data.get("parentId") or "")
        key = str(record.data.get("key") or "")
        if not key:
            continue
        value = record.data.get("value", "")
        result.setdefault(parent, {})[key] = "" if value is None else str(value)
    return result


def _first_attr(attrs: Dict[str, str], *keys: str) -> str:
    for key in keys:
        value = attrs.get(key, "")
        if value:
            return value
    return ""


_ELECTRIC_MAP = {
    "undefined": 0,
    "unknown": 0,
    "input": 1,
    "output": 2,
    "bidirectional": 3,
    "bi": 3,
    "passive": 0,
    "power": 0,
    "open collector": 2,
    "open emitter": 1,
    "3-state": 2,
}


def _electric_value(data: dict, attrs: Dict[str, str]) -> int:
    if data.get("electric") is not None:
        return int(_as_number(data.get("electric")))
    text = _first_attr(attrs, "Pin Type", "Electric", "electric").strip().lower()
    if text.isdigit():
        return int(text)
    return _ELECTRIC_MAP.get(text, 0)


def _pin_field(data: dict, key: str) -> str:
    value = data.get(key, "")
    return "" if value is None else str(value)


def _transform_pin(px: float, py: float, component: Component) -> Point:
    """按文档约定：绕原点逆时针旋转，再平移到元件位置。镜像变换暂未实现。"""
    angle = math.radians(component.rotation or 0.0)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    rx = px * cos_a - py * sin_a
    ry = px * sin_a + py * cos_a
    return Point(component.x + rx, component.y + ry)


def build_design(records: Iterable[RawRecord], name: str = "untitled") -> Design:
    """把最终记录集重建为 Design 中间模型。"""
    resolved = list(records)
    design = Design(name=name)

    symbol_records = [r for r in resolved if r.doc_type == "SYMBOL"]
    device_records = [r for r in resolved if r.doc_type == "DEVICE"]
    page_records = [r for r in resolved if r.doc_type == "SCH_PAGE"]

    # ---- 符号库：PIN 模板 + 符号属性键 ----
    symbol_attrs = _attrs_by_parent(symbol_records)
    symbol_supplier: Dict[str, str] = {}
    for symbol_doc in {r.doc_uuid for r in symbol_records}:
        design.symbol_attr_keys[symbol_doc] = set()

    for record in symbol_records:
        if record.type != "META" or record.data is None:
            continue
        attributes = record.data.get("attributes")
        if not isinstance(attributes, dict):
            continue
        normalized = {
            str(key): ("" if value is None else str(value))
            for key, value in attributes.items()
        }
        symbol_supplier[record.doc_uuid] = _first_attr(
            normalized, "Supplier Part", "SupplierId", "LCSC", "Supplier"
        )

    device_supplier: Dict[str, str] = {}
    for record in device_records:
        if record.type != "META" or record.data is None:
            continue
        attributes = record.data.get("attributes")
        if not isinstance(attributes, dict):
            continue
        normalized = {
            str(key): ("" if value is None else str(value))
            for key, value in attributes.items()
        }
        device_supplier[record.doc_uuid] = _first_attr(
            normalized, "Supplier Part", "SupplierId", "LCSC", "Supplier"
        )

    for record in symbol_records:
        if record.type == "ATTR" and record.data is not None:
            key = str(record.data.get("key") or "")
            parent = str(record.data.get("parentId") or "")
            if key and not parent:
                design.symbol_attr_keys.setdefault(record.doc_uuid, set()).add(key)

    for record in symbol_records:
        if record.type != "PIN" or record.data is None:
            continue
        pin_attrs = symbol_attrs.get(record.id or "", {})
        design.symbol_pins.append(
            SymbolPinTemplate(
                id=record.id or "",
                symbol_id=record.doc_uuid,
                number=_first_attr(pin_attrs, "Pin Number", "NUMBER", "Number", "number")
                or _pin_field(record.data, "number"),
                name=_first_attr(pin_attrs, "Pin Name", "NAME", "Name", "name")
                or _pin_field(record.data, "name"),
                electric=_electric_value(record.data, pin_attrs),
                x=_as_number(record.data.get("positionX", record.data.get("x"))),
                y=_as_number(record.data.get("positionY", record.data.get("y"))),
            )
        )

    # ---- 原理图页 ----
    page_attrs = _attrs_by_parent(page_records)
    wire_by_id: Dict[str, Wire] = {}
    for record in page_records:
        if record.type == "DOCHEAD":
            if record.doc_uuid not in design.pages:
                design.pages.append(record.doc_uuid)

    for record in page_records:
        data = record.data or {}
        rid = record.id or ""
        page_id = record.doc_uuid

        if record.type == "COMPONENT":
            attrs = page_attrs.get(rid, {})
            component = Component(
                id=rid,
                designator=_first_attr(attrs, "Designator", "Ref", "Reference"),
                symbol_id=_first_attr(attrs, "Symbol", "symbolId") or str(data.get("symbolId", "")),
                device_id=_first_attr(attrs, "Device", "deviceId"),
                supplier_id=(
                    _first_attr(attrs, "SupplierId", "supplierId", "LCSC", "lcsc", "CNumber", "Supplier Part")
                    or device_supplier.get(_first_attr(attrs, "Device", "deviceId"), "")
                    or symbol_supplier.get(_first_attr(attrs, "Symbol", "symbolId"), "")
                ),
                x=_as_number(data.get("positionX", data.get("x"))),
                y=_as_number(data.get("positionY", data.get("y"))),
                rotation=_as_number(data.get("rotation")),
                page_id=page_id,
                attrs=dict(attrs),
            )
            if data.get("isMirror"):
                design.warnings.append(f"{component.designator or rid}: 镜像元件的引脚坐标尚未精确变换")

            for template in design.symbol_pins:
                if template.symbol_id != component.symbol_id:
                    continue
                point = _transform_pin(template.x, template.y, component)
                pin_attrs = page_attrs.get(f"{rid}{template.id}", {})
                number = _first_attr(pin_attrs, "Pin Number", "NUMBER", "Number", "number") or template.number
                pin_name = _first_attr(pin_attrs, "Pin Name", "NAME", "Name", "name") or template.name
                component.pins.append(
                    Pin(
                        id=template.id,
                        number=number,
                        name=pin_name,
                        electric=template.electric,
                        x=point.x,
                        y=point.y,
                        component_id=component.id,
                        designator=component.designator,
                        primitive_id=f"{rid}:{template.id}",
                    )
                )
            design.components.append(component)

        elif record.type == "WIRE":
            points: List[Point] = []
            for segment in data.get("dots", []) or []:
                if not isinstance(segment, list):
                    continue
                coords = [_as_number(v) for v in segment]
                for i in range(0, len(coords) - 1, 2):
                    points.append(Point(coords[i], coords[i + 1]))
            attrs = page_attrs.get(rid, {})
            wire = Wire(
                id=rid,
                points=points,
                net=_first_attr(attrs, "NET", "Net") or str(data.get("net", "")),
                page_id=page_id,
            )
            wire_by_id[rid] = wire
            design.wires.append(wire)

        elif record.type == "LINE":
            # 官方 V3：WIRE 是连通组，LINE.lineGroup 指向该组并携带真实几何。
            group_id = str(data.get("lineGroup") or "")
            if not group_id:
                continue
            wire = wire_by_id.get(group_id)
            if wire is None:
                wire = Wire(id=group_id, points=[], page_id=page_id)
                wire_by_id[group_id] = wire
                design.wires.append(wire)
            wire.points.append(Point(_as_number(data.get("startX", data.get("x1"))), _as_number(data.get("startY", data.get("y1")))))
            wire.points.append(Point(_as_number(data.get("endX", data.get("x2"))), _as_number(data.get("endY", data.get("y2")))))

        elif record.type in {"NETLABEL", "NET_LABEL", "NETFLAG_LABEL"}:
            attrs = page_attrs.get(rid, {})
            design.labels.append(
                NetLabel(
                    id=rid,
                    name=_first_attr(attrs, "NET", "Name", "Value")
                    or str(data.get("name") or data.get("net") or data.get("value") or ""),
                    x=_as_number(data.get("positionX", data.get("x"))),
                    y=_as_number(data.get("positionY", data.get("y"))),
                    page_id=page_id,
                )
            )

        elif record.type == "TEXT":
            attrs = page_attrs.get(rid, {})
            net_name = _first_attr(attrs, "NET", "Net")
            if net_name:
                design.labels.append(
                    NetLabel(
                        id=rid,
                        name=net_name,
                        x=_as_number(data.get("positionX", data.get("x"))),
                        y=_as_number(data.get("positionY", data.get("y"))),
                        page_id=page_id,
                    )
                )

        elif record.type in {"NO_CONNECT", "NOCONNECT"}:
            design.no_connects.append(
                NoConnect(
                    id=rid,
                    pin_ref=str(
                        data.get("pinRef")
                        or data.get("pin")
                        or data.get("ref")
                        or data.get("parentId")
                        or ""
                    ),
                    page_id=page_id,
                )
            )

        elif record.type == "ATTR":
            # 真实 V3 中 No-Connect 是引脚属性：
            # ATTR { key: "NO_CONNECT", value: "yes", parentId: "<componentId>-<symbolPinId>" }
            key = str(data.get("key") or "")
            value = str(data.get("value") or "")
            parent = str(data.get("parentId") or "")
            if key.upper() == "NO_CONNECT" and value.lower() in {"yes", "true", "1"} and parent:
                if "-" in parent:
                    component_id, pin_id = parent.rsplit("-", 1)
                    pin_ref = f"{component_id}:{pin_id}"
                else:
                    pin_ref = parent
                design.no_connects.append(
                    NoConnect(id=rid, pin_ref=pin_ref, page_id=page_id)
                )

        elif record.type in {"POWER", "NETFLAG", "POWER_SYMBOL"}:
            attrs = page_attrs.get(rid, {})
            design.powers.append(
                PowerSymbol(
                    id=rid,
                    net=_first_attr(attrs, "NET", "Net", "Name")
                    or str(data.get("net") or data.get("name") or ""),
                    x=_as_number(data.get("positionX", data.get("x"))),
                    y=_as_number(data.get("positionY", data.get("y"))),
                    page_id=page_id,
                )
            )

        elif record.type in {"INSTANCE", "INSTANCE_OVERRIDE"}:
            attrs = page_attrs.get(rid, {})
            key = str(data.get("key") or attrs.get("key", ""))
            if key:
                design.instances.append(
                    InstanceOverride(
                        id=rid,
                        key=key,
                        value=str(data.get("value") or attrs.get("value", "")),
                        page_id=page_id,
                    )
                )

    return design


def _read_esch2_from_zip(path: Path) -> Tuple[List[str], List[str]]:
    texts: List[str] = []
    names: List[str] = []
    with zipfile.ZipFile(path) as archive:
        for member in archive.namelist():
            if member.lower().endswith(".esch2") or ("/sch/" in member.lower() and member.lower().endswith(".txt")):
                names.append(member)
                texts.append(archive.read(member).decode("utf-8", errors="replace"))
    return texts, names


def parse_project(path: str | Path) -> ParseResult:
    """解析一个 .eprj3 工程、.esch2 文件或包含它们的目录。"""
    original = Path(path).expanduser()
    target = original

    source_names: List[str] = []
    texts: List[str] = []

    if original.is_dir():
        # 嘉立创 EDA V3 的 .eprj3 工程是目录，原理图日志散落在 sch/**/*.esch2。
        esch2_files = sorted(original.rglob("*.esch2"))
        if esch2_files:
            for item in esch2_files:
                texts.append(item.read_text(encoding="utf-8", errors="replace"))
                source_names.append(str(item.relative_to(original)).replace("\\", "/"))
        else:
            candidates = sorted(original.rglob("*.eprj3"))
            if not candidates:
                raise FileNotFoundError(f"目录下未找到 .eprj3 或 .esch2 文件: {original}")
            target = candidates[0]

    if not texts:
        if not target.exists():
            raise FileNotFoundError(f"工程不存在: {target}")

        if target.suffix.lower() == ".eprj3":
            texts, source_names = _read_esch2_from_zip(target)
        elif target.suffix.lower() == ".esch2":
            texts = [target.read_text(encoding="utf-8", errors="replace")]
            source_names = [target.name]
        else:
            texts = [target.read_text(encoding="utf-8", errors="replace")]
            source_names = [target.name]

    if not texts:
        raise ValueError(f"工程内未找到 .esch2 原理图日志: {target}")

    raw: List[RawRecord] = []
    for source, text in zip(source_names, texts):
        raw.extend(parse_text(text, source=source))

    resolved = resolve_records(raw)
    design = build_design(resolved, name=target.stem)
    stats = {
        "project": str(target),
        "sources": source_names,
        "rawRecords": len(raw),
        "resolvedRecords": len(resolved),
        "components": len(design.components),
        "wires": len(design.wires),
        "labels": len(design.labels),
        "powers": len(design.powers),
    }
    return ParseResult(design=design, stats=stats)
