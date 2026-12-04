"""网表重建与拓扑比对工具。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set

from .models import Design, Net, PointKey


class UnionFind:
    """按点坐标键归并连通关系。"""

    def __init__(self) -> None:
        self.parent: Dict[PointKey, PointKey] = {}

    def add(self, key: PointKey) -> None:
        self.parent.setdefault(key, key)

    def find(self, key: PointKey) -> PointKey:
        self.add(key)
        root = key
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[key] != key:
            parent = self.parent[key]
            self.parent[key] = root
            key = parent
        return root

    def union(self, a: PointKey, b: PointKey) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # 固定顺序，保证结果稳定可复现
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


@dataclass
class RebuiltNetlist:
    nets: List[Net] = field(default_factory=list)
    uf: UnionFind = field(default_factory=UnionFind)

    def nets_for_pin(self, designator: str, pin_number: str) -> List[Net]:
        needle = f"{designator}.{pin_number}".lower()
        return [net for net in self.nets if needle in net.topology()]


def build_netlist(design: Design) -> RebuiltNetlist:
    """用几何连通性重建网表。

    同一条 WIRE 内部的所有点先合并；坐标相同的点跨图元合并。
    """
    uf = UnionFind()

    for wire in design.wires:
        for point in wire.points:
            uf.add(point.key)
        for i in range(1, len(wire.points)):
            uf.union(wire.points[0].key, wire.points[i].key)

    for component in design.components:
        for pin in component.pins:
            uf.add(pin.point.key)

    for label in design.labels:
        uf.add(label.point.key)

    for power in design.powers:
        uf.add(power.point.key)

    groups: Dict[PointKey, Net] = {}

    def group_for(key: PointKey) -> Net:
        root = uf.find(key)
        if root not in groups:
            groups[root] = Net(name="")
        return groups[root]

    for wire in design.wires:
        if not wire.points:
            continue
        net = group_for(wire.points[0].key)
        net.wires.append(wire)
        if wire.net:
            net.name = net.name or wire.net

    for component in design.components:
        for pin in component.pins:
            group_for(pin.point.key).pins.append(pin)

    for label in design.labels:
        net = group_for(label.point.key)
        net.labels.append(label)
        if label.name:
            net.name = net.name or label.name

    for power in design.powers:
        net = group_for(power.point.key)
        net.powers.append(power)
        if power.net:
            net.power_names.append(power.net)
            net.name = net.name or power.net

    nets = [net for net in groups.values() if net.pins or net.labels or net.powers]
    nets.sort(key=lambda n: (n.name, min((p.ref for p in n.pins), default="")))
    return RebuiltNetlist(nets=nets, uf=uf)


def parse_protell2_netlist(text: str) -> List[Set[str]]:
    """解析 Protel2 网表，提取每个网络的引脚成员集合。

    Protel2 中 ``[ ... ]`` 是元件声明块，``( ... )`` 才是网络块。
    实测嘉立导出的 Protel2 文本同时包含两种块，必须区分，否则会把
    “Supplier Footprint: ChipFET1206-8”误识别为网络成员。
    """
    members: List[Set[str]] = []
    in_component = False
    current: Optional[Set[str]] = None
    first_line_of_net = False

    # 官方 Protel2 成员行形如 "Q1-1 SI5902BDC-T1-GE3-S1 Passive"，
    # 只需取首个 REF-PIN 标记。
    ref_pattern = re.compile(r"^([A-Za-z0-9_]+)\s*[-.]\s*([A-Za-z0-9_]+)")

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("["):
            in_component = True
            current = None
            continue
        if in_component:
            if line == "]":
                in_component = False
            continue

        if line.startswith("("):
            current = set()
            first_line_of_net = True
            continue
        if line == ")":
            if current:
                members.append(current)
            current = None
            first_line_of_net = False
            continue

        if current is None:
            # 兼容 NETNAME: U1-1 R1-2 形式
            if ":" in line:
                _, tail = line.split(":", 1)
                refs = re.findall(r"[A-Za-z0-9_]+[-.][A-Za-z0-9_]+", tail)
                if refs:
                    members.append({ref.lower().replace(".", "-") for ref in refs})
            continue

        if first_line_of_net:
            first_line_of_net = False
            continue

        if line == "*":
            continue

        match = ref_pattern.match(line)
        if match:
            current.add(f"{match.group(1)}-{match.group(2)}".lower())

    if current:
        members.append(current)

    return members


def topology_signatures(members: Iterable[Set[str]]) -> Set[frozenset]:
    return {frozenset(member) for member in members if member}
