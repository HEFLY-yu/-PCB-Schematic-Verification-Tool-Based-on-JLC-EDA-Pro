# Changelog

All notable changes to SchemaGuard are documented here.

## 0.1.0 - 2026-12-04

### Added
- L1 `.eprj3` / `.esch2` 静态解析器：DOCHEAD 分段、最终一致性还原、真实 V3 行记录适配。
- L2 确定性规则引擎：R01–R10，FATAL/ERROR/WARN 分级，带定位与修复建议。
- L3 `lceda-pro` CLI 桥接：`doctor → open → invoke → session close`，调用 `sch_Drc.check()`、`getNetlistFile()`、`getBomFile()`。
- L4 报告输出：`report.json`、`report.md`、`apply_report.json`。
- 自动修复闭环：`schemaguard apply`，支持 R01（No-Connect）与 R07（立创编号）。
- 3 个静态测试工程 + 3 个反向用例；15 项自动化测试，覆盖全部 10 条规则。
- L3 冒烟脚本 `tools/l3_smoke.py`。
- GitHub Actions CI、MIT LICENSE、中文 README、4 分 22 秒演示视频。
- `scripts/verify_all.py` 本地一键验证入口。

### Changed
- CLI 信封解析改为解开 `value` 并检查内层 `ok/error`。
- `invoke --code-file` 脚本改为 async 函数体顶层 `return`。
- PinId 修复为 `<componentId>-<symbolPinId>`，同名引脚按 `Issue.primitiveId` 精确定位。
- Protel2 解析区分元件块 `[...]` 与网络块 `(...)`，忽略非 REF-PIN 令牌。

### Fixed
- 非 `.eprj3` 后缀目录导致 CLI 空上下文的假阳性。
- 真实工程中 No-Connect 属性（`ATTR key=NO_CONNECT`）未被识别的问题。
- 官方 DRC/网表/BOM 诊断信息未进入报告的问题。
