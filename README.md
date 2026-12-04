# SchemaGuard

> 原理图网表校验与自动纠错助手 —— 嘉立创EDA「AI驱动硬件开发—工具生态热身赛」立项方案代码骨架

**一句话定位**：给 AI 生成的原理图装一个“质检员”。读取 `.eprj3` 工程，重建网表，用确定性规则 + 官方 CLI 数据交叉验证，揪出悬空引脚、电源地短路、重复位号、缺立创编号等高频错误，并输出可定位、可解释、可自动修复的整改清单。

> 当前仓库状态：**可运行的骨架版本**。L1 静态解析、L2 规则引擎、L4 报告输出已实现；L3 CLI 交叉验证提供桥接层与脚本模板，需在本地安装嘉立创EDA专业版 V4.1.70+ 后实测校准。测试工程为按官方 V3 行记录格式构造的**最小化夹具方言**，用于驱动规则引擎，不等同于编辑器保存的完整工程。

---

## 为什么需要它

官方教程在“已知问题”中明确指出：

> AI 生成的原理图需要人工检查。请人工核对网表是否正确；每次生成的网表和 BOM 可能不一样。

SchemaGuard 把这个人工核对动作变成可重复、可量化、可定位的自动检查：

| 现状痛点 | SchemaGuard 的做法 |
|---|---|
| AI 画的网表可能连错，只能靠人眼逐根核对 | 自动重建网表，逐条校验连接关系 |
| 官方 DRC 查不出的语义错误（如两个电源网络被短接） | 补充语义级规则，输出可解释报告 |
| 报错后不知道改哪里、改哪根线 | 每个问题定位到位号、引脚、坐标、图元 ID |
| 修完无法证明“真的对了” | 修复后重跑 + 网表前后对比，闭环验收 |

---

## 功能特性（规则表）

| 编号 | 规则 | 级别 | 说明 |
|---|---|---|---|
| R01 | 悬空引脚 | FATAL | 引脚既未接线，也无 NO_CONNECT 标记 |
| R02 | 电源/地短路 | FATAL | 不同网络名的电源符号被同一网络连通 |
| R03 | 输出-输出直连 | FATAL | 依据器件库引脚电气类型判定冲突 |
| R04 | 重复位号 | ERROR | 同页/跨页位号冲突 |
| R05 | 网络标签悬空 | ERROR | NETLABEL 未落在任何 WIRE 上 |
| R06 | 单端网络 | WARN | 网络仅一个连接点，疑似漏连 |
| R07 | 缺立创编号 | WARN | 元件无 supplierId / LCSC C 号 |
| R08 | NO_CONNECT 矛盾 | WARN | 被标记不连接的引脚实际已接线 |
| R09 | 属性覆盖异常 | WARN | INSTANCE 引用了库中不存在的属性键 |
| R10 | 网表不一致 | FATAL | L2 重建网表与 L3 官方网表拓扑不一致 |

每条问题输出：

```json
{
  "ruleId": "R01",
  "level": "FATAL",
  "message": "引脚 P1.3 悬空：未接线且未标记 NO_CONNECT",
  "designator": "U1",
  "pin": "P1.3",
  "x": 100,
  "y": 130,
  "primitiveId": "p4",
  "suggestion": "为该引脚接线，或添加 NO_CONNECT 标记"
}
```

---

## 工作原理（四层架构）

```
┌─ L4 输出与修复层 ────────────────────────────────┐
│ JSON 报告 / Markdown 报告 / 可选回写 .eprj3        │
└───────────────────┬──────────────────────────────┘
┌───────────────────▼──────────────────────────────┐
│ L3 CLI 交叉验证层（关键创新）                        │
│ invoke → sch_Drc.check() + sch_ManufactureData    │
│         .getNetlistFile() → 与 L2 静态结果比对        │
└───────────────────┬──────────────────────────────┘
┌───────────────────▼──────────────────────────────┐
│ L2 规则引擎层                                      │
│ 确定性规则集（FATAL/ERROR/WARN） + 定位信息           │
└───────────────────┬──────────────────────────────┘
┌───────────────────▼──────────────────────────────┐
│ L1 .eprj3 静态解析层                                │
│ 行记录 {outer}||{inner}| → 最终一致性还原 → SCH AST  │
└──────────────────────────────────────────────────┘
```

- **L1**：按官方 V3 格式拆分 `||`，以 `(doc_uuid, type, id)` 为键，按最大 `ticket`、最小 `client` 做最终一致性还原；内层为空字符串视为删除记录。
- **L2**：基于坐标系做几何连通性归并（并查集），重建网表后执行 R01–R09；R10 在拿到官方网表后做拓扑成员集合比对。
- **L3**：通过 `lceda-pro doctor / open / invoke / session close` 调用官方 API，不依赖预设结果。
- **L4**：输出 `report.json` 与 `report.md`，包含问题表格、定位信息与修复建议。

---

## 环境要求

- Python ≥ 3.11（仅使用标准库）
- 可选：嘉立创EDA专业版客户端（含 `lceda-pro` CLI），用于 L3 交叉验证
  - 桥接层优先从 `PATH` 查找，其次自动探测 `C:\Program Files\lceda-pro\lceda-pro.exe` 与 `D:\lceda-pro\lceda-pro.exe`；也可用 `LCEDA_PRO` 环境变量指定完整路径
- 无需 Node.js 即可运行规则引擎；`npx schemaguard check` 是赛事方案中的目标命令，当前骨架等价命令为 `python -m schemaguard check`

---

## 快速开始

```bash
# 1. 生成三个测试工程（含反向用例）
python cases/generate_cases.py

# 2. 静态检查（不依赖嘉立创EDA客户端）
python -m schemaguard check cases/tc1-dangling-pin/case.eprj3 --no-cli

# 3. 查看报告
cat cases/tc1-dangling-pin/report.json
cat cases/tc1-dangling-pin/report.md
```

带官方 CLI 交叉验证（使用**真实的文件夹化 `.eprj3` 工程**）：

```bash
python -m schemaguard check "C:/Users/ASUS/Documents/LCEDA-Pro/projects/schemaguard_smoke.eprj3"

# 自动修复（R01 补 NO_CONNECT；R07 需指定立创编号），随后自动复验
python -m schemaguard apply "C:/Users/ASUS/Documents/LCEDA-Pro/projects/schemaguard_smoke.eprj3"

# 仅生成修复计划，不回写
python -m schemaguard apply "<工程>" --no-cli --supplier-id C25804

# 可重复运行的 L3 冒烟测试（含官方 DRC/网表与修复闭环）
python tools/l3_smoke.py "C:/Users/ASUS/Documents/LCEDA-Pro/projects/schemaguard_smoke.eprj3" --apply
```

CLI 桥接层会自动执行 `doctor → open → invoke → session close`，并将官方网表交给 R10 比对。若本机没有 `lceda-pro`，会自动降级为静态检查并在报告中标注 `cli.skipped`。

> 注意：`cases/` 下的 `.eprj3` 是为静态规则测试构造的 ZIP 夹具，缺少合法 `SCH_PAGE` 文档头，官方 DRC 会返回 `doctype(-1) not support check sch drc`。**L3 测试必须使用编辑器创建的真实文件夹工程**。

---

## L3 实测记录（2026-12-04，Windows）

本机 `lceda-pro` 位于 `D:\lceda-pro\lceda-pro.exe`，未加入 `PATH`；桥接层已加入自动探测。实测发现并修复了四个关键问题：

1. `invoke --code-file` 期望 **async 函数体**，顶层 `return` 即为返回值；用 IIFE 包裹会得到 `value: null`。`tools/verify.js` 已改为顶层 `return`。
2. CLI 返回信封为 `{"ok": true, "value": <invoke 返回值>}`，必须解开 `value`；顶层 `ok` 仅表示脚本执行完毕，不代表业务成功。桥接层现在会读取内层 `ok/error`。
3. `lceda-pro open --path` 必须传**以 `.eprj3` 结尾的文件夹路径**：传内部清单文件虽能打开会话，但 `getCurrentProjectInfo()` 为空；传普通目录会被 CLI 拒绝。
4. `open` 返回后工程树异步刷新，`verify.js` 已加入图页轮询（最多 5 秒），否则画布 API 报“未在工程中找到原理图图页”。

同步适配了真实 V3 格式与夹具方言的差异：

- `COMPONENT`/`PIN` 使用 `x`/`y` 而非 `positionX`/`positionY`；
- 真实导线由 `WIRE` 组 + `LINE(lineGroup)` 构成，解析器已按 `lineGroup` 归并几何；
- 引脚属性键为 `Pin Name` / `Pin Number` / `Pin Type`；
- 立创编号来自 `DEVICE` 文档 `META.attributes["Supplier Part"]`；
- Protel2 中 `[...]` 是元件声明块、`(...)` 才是网络块，且成员行形如 `Q1-1 SI5902BDC-T1-GE3-S1 Passive`，解析器已按首令牌提取。
- No-Connect 在真实工程中不是独立图元，而是 `ATTR { key: "NO_CONNECT", value: "yes", parentId: "<componentId>-<symbolPinId>" }`，解析器已支持。
- `setNoConnect` 要求 `pinId` 形如 `<componentId>-<symbolPinId>`；同名引脚（如 D1/D2）必须依据 `Issue.primitiveId` 精确定位，不能只按引脚名匹配。

**实测结果**：使用由 `lceda-pro` 创建的真实工程，放置系统库器件 Q1（8 引脚），并用 `sch_PrimitiveWire.create` 连接 S1–G1 后运行完整检查：

- CLI：`available=true`、`skipped=false`、`error=""`
- 官方 DRC 返回真实违规明细：`CHECKFLOATPIN` 命中 6 个引脚、`OBJECTOUTSIDESHEET` 警告 2 项；报告现已收录 DRC 数量与明细
- 官方 Protel2 网表解析出网络成员 `{q1-1, q1-2}`，与静态重建的 `SIG` 网络一致 → **R10 未误报**
- 静态规则报告 6 条 FATAL R01，与 DRC 的 `CHECKFLOATPIN` 相互印证

**自动修复闭环实测**：对未修复副本执行 `schemaguard apply`：

- 生成 6 条 `setNoConnect` 修复项，全部执行成功（6 applied / 0 failed）
- 修复前 `FATAL=6` → 修复后 `FATAL=0`
- 修复报告写入 `apply_report.json`，包含每条修复项的 API 返回值
- 10 项回归测试全部通过

---

## 测试案例

| 案例 | 构造 | 预期命中 | 反向用例 |
|---|---|---|---|
| TC1 `cases/tc1-dangling-pin` | 8 引脚 MCU，P1.3 未接线、未标记 NO_CONNECT | 1×FATAL R01，`designator=U1`, `pin=P1.3` | `case-fixed.eprj3` 补 NO_CONNECT → R01 消失 |
| TC2 `cases/tc2-power-short` | VCC 与 GND 电源符号被一根 WIRE 直连 | 1×FATAL R02，明确指出 VCC 与 GND 被短接 | `case-fixed.eprj3` 断开导线 → 归零 |
| TC3 `cases/tc3-bom-and-label` | 两个电阻缺立创编号；NETLABEL `LED_ANODE` 悬空 | 2×WARN R07 + 1×ERROR R05 | `case-fixed.eprj3` 补编号并接回标签 → 归零 |

一键运行：

```bash
python cases/generate_cases.py
python -m schemaguard check cases/tc1-dangling-pin/case.eprj3 --no-cli
python -m schemaguard check cases/tc2-power-short/case.eprj3 --no-cli
python -m schemaguard check cases/tc3-bom-and-label/case.eprj3 --no-cli
python -m unittest discover -s tests -v
```

本地一键验证（生成夹具 + 15 项测试 + 六个案例检查）：

```bash
python scripts/verify_all.py
```

CI：`.github/workflows/ci.yml` 在 Python 3.11/3.12/3.13 上运行静态测试；L3 冒烟保留为 `workflow_dispatch` 手动任务，供有本地客户端的环境使用。

---

## 演示视频

[下载 / 观看 4 分 22 秒演示视频](docs/demo.mp4)

视频由 `tools/build_demo_video.py` 以代码生成，覆盖痛点、四层架构、10 条规则、TC1–TC3、R10 互证、修复闭环与工程化交付，无需露脸。重新生成：

```bash
python tools/build_demo_video.py
```

---

## 目标验收表（对齐立项方案第四节）

| 编号 | 验收项 | 骨架状态 |
|---|---|---|
| A1 | 能读取真实 `.eprj3` 工程并完成最终一致性还原 | 已在真实文件夹工程中实测通过 |
| A2 | 至少 3 个可运行测试案例 | 已生成 TC1–TC3 + 反向用例，15 项测试覆盖全部 10 条规则 |
| A3 | 每条规则带定位信息与修复建议 | 已实现 |
| A4 | 官方 CLI 真实接入 | 已在 Windows 本机实测：`doctor/open/invoke/session close` 全链路成功 |
| A5 | 网表交叉验证（R10） | 已用真实 Protel2 网表验证：一致时不误报，不一致时按单元测试报 FATAL |
| A6 | 机器可读 + 人可读报告 | 已实现 `report.json` / `report.md` / `apply_report.json`，含官方 DRC 明细 |
| A7 | README / 使用文档完整 | 本文即初稿 |
| A8 | 演示视频 3–5 分钟 | 已生成 4 分 22 秒演示视频：`docs/demo.mp4` |
| A9 | 连续开发记录 | 已维护 `CHANGELOG.md` |
| A10 | 闭环修复：检测 → 修复 → 复验 | 已在真实工程实测：6 条 R01 修复后归零 |

---

## 演示视频大纲（3–5 分钟，无需露脸）

1. 0:00–0:30 痛点：官方 Known Issues 引用 + AI 生成原理图的网表风险
2. 0:30–1:10 架构：四层图，强调 L3 双引擎交叉验证
3. 1:10–2:20 TC1 现场运行：定位 U1.P1.3，展示修复前后对比
4. 2:20–3:10 TC2 电源短路：官方 DRC 可能不报，语义规则命中
5. 3:10–4:00 TC3 BOM 与标签：R07/R05 交叉核对
6. 4:00–4:40 规则扩展方式与社区贡献入口
7. 4:40–5:00 总结与仓库地址

---

## 已知限制与后续计划

- 夹具方言只覆盖规则验证所需的最小图元集；真实工程的多 PART、层次图、总线、镜像元件精确坐标仍需继续补全。
- `NO_CONNECT`、`NETLABEL`、`POWER` 在夹具中使用简化记录类型；真实工程中应映射为官方网络标识/属性组合，当前 L1 对这些类型的真实格式覆盖有限。
- R09 目前基于 INSTANCE 与 SYMBOL 属性键比对做骨架实现，真实场景需结合 `dmt_Project` 完整元数据。
- L3 已在单个真实工程上实测；不同客户端版本/网络模式下 `invoke` 返回字段仍建议用 `lceda-pro doc api` 复核。
- `apply` 当前支持 R01（补 No-Connect）与 R07（补立创编号，需 `--supplier-id`）；R05 悬空标签等其余规则仅给出建议，尚未实现回写。
- 自动修复会直接修改真实工程，建议提交前先备份；`apply_report.json` 保留了修复前后的对比与每项 API 返回值。

## License

MIT — 详见 [LICENSE](LICENSE)。
