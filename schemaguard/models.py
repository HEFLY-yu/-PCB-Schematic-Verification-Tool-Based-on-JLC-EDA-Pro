"""SchemaGuard 中间模型。

这些结构体是 L1 静态解析层的产物，也是 L2 规则引擎的输入。
坐标单位与嘉立创EDA V3 格式一致：0.01 inch。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


PointKey = Tuple[float, float]


@dataclass(frozen=True)
class Point:
    x: float
    y: float

    @property
    def key(self) -> PointKey:
        """用于几何归并的量化坐标键。"""
        return (round(float(self.x), 3), round(float(self.y), 3))


@dataclass
class Pin:
    """元件引脚实例。"""

    id: str
    number: str
    name: str
    electric: int
    x: float
    y: float
    component_id: str = ""
    designator: str = ""
    primitive_id: str = ""

    @property
    def ref(self) -> str:
        return f"{self.designator or self.component_id}.{self.number or self.name}"

    @property
    def point(self) -> Point:
        return Point(self.x, self.y)


@dataclass
class Component:
    """原理图元件实例。"""

    id: str
    designator: str = ""
    symbol_id: str = ""
    device_id: str = ""
    supplier_id: str = ""
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0
    page_id: str = ""
    attrs: Dict[str, str] = field(default_factory=dict)
    pins: List[Pin] = field(default_factory=list)


@dataclass
class Wire:
    id: str
    points: List[Point]
    net: str = ""
    page_id: str = ""


@dataclass
class NetLabel:
    id: str
    name: str
    x: float
    y: float
    page_id: str = ""

    @property
    def point(self) -> Point:
        return Point(self.x, self.y)


@dataclass
class NoConnect:
    """NO_CONNECT 标记。pin_ref 支持 U1.3 / U1.P1.3 / component-id:pin-id。"""

    id: str
    pin_ref: str
    page_id: str = ""


@dataclass
class PowerSymbol:
    id: str
    net: str
    x: float
    y: float
    page_id: str = ""

    @property
    def point(self) -> Point:
        return Point(self.x, self.y)


@dataclass
class InstanceOverride:
    """INSTANCE 文档中的属性覆盖记录（R09 使用）。"""

    id: str
    key: str
    value: str
    page_id: str = ""


@dataclass
class SymbolPinTemplate:
    """符号库中的引脚模板。"""

    id: str
    symbol_id: str
    number: str
    name: str
    electric: int
    x: float
    y: float


@dataclass
class Design:
    """一张或多张原理图页重建后的完整中间模型。"""

    name: str = "untitled"
    components: List[Component] = field(default_factory=list)
    wires: List[Wire] = field(default_factory=list)
    labels: List[NetLabel] = field(default_factory=list)
    no_connects: List[NoConnect] = field(default_factory=list)
    powers: List[PowerSymbol] = field(default_factory=list)
    instances: List[InstanceOverride] = field(default_factory=list)
    symbol_pins: List[SymbolPinTemplate] = field(default_factory=list)
    symbol_attr_keys: Dict[str, set] = field(default_factory=dict)
    pages: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def pin_by_ref(self, ref: str) -> Optional[Pin]:
        """按多种常见写法查找引脚。"""
        normalized = ref.strip().lower()

        def norm(value: str) -> str:
            return value.strip().lower()

        for component in self.components:
            for pin in component.pins:
                candidates = {
                    norm(pin.ref),
                    norm(f"{component.designator}.{pin.number}"),
                    norm(f"{component.designator}.{pin.name}"),
                    norm(f"{component.id}:{pin.id}"),
                    norm(f"{component.id}.{pin.id}"),
                }
                if normalized in candidates:
                    return pin
        return None


LEVEL_ORDER = {"FATAL": 0, "ERROR": 1, "WARN": 2, "INFO": 3}


@dataclass
class Issue:
    ruleId: str
    level: str
    message: str
    designator: str = ""
    pin: str = ""
    x: Optional[float] = None
    y: Optional[float] = None
    primitiveId: str = ""
    suggestion: str = ""

    def to_dict(self) -> dict:
        return {
            "ruleId": self.ruleId,
            "level": self.level,
            "message": self.message,
            "designator": self.designator,
            "pin": self.pin,
            "x": self.x,
            "y": self.y,
            "primitiveId": self.primitiveId,
            "suggestion": self.suggestion,
        }


@dataclass
class Net:
    """重建后的网络。"""

    name: str
    pins: List[Pin] = field(default_factory=list)
    wires: List[Wire] = field(default_factory=list)
    labels: List[NetLabel] = field(default_factory=list)
    powers: List[PowerSymbol] = field(default_factory=list)
    power_names: List[str] = field(default_factory=list)

    def topology(self) -> set:
        """用于 R10 比对的拓扑成员集合，忽略网络名。"""
        return {pin.ref.lower() for pin in self.pins}
