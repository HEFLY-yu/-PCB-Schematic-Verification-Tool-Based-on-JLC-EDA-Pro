"""L3：lceda-pro CLI 交叉验证桥接层。

当前实现给出完整调用链与容错降级；由于官方 CLI 的返回字段结构需在真实客户端实测，
这里对返回 JSON 做宽松解析，任何异常都会转为 ``error`` 而不阻断静态检查。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .netlist import parse_protell2_netlist


@dataclass
class CliResult:
    available: bool = False
    skipped: bool = False
    skipped_reason: str = ""
    doctor: str = ""
    session_id: str = ""
    raw: str = ""
    payload: dict = field(default_factory=dict)
    error: str = ""

    @property
    def netlist_text(self) -> str:
        return str(self.payload.get("netlist", ""))

    @property
    def bom_text(self) -> str:
        return str(self.payload.get("bom", ""))

    @property
    def violations(self):
        return self.payload.get("violations")

    @property
    def doctor_connected(self) -> Optional[bool]:
        payload = _extract_json(self.doctor) or {}
        value = payload.get("value")
        if isinstance(value, dict) and "connected" in value:
            return bool(value["connected"])
        return None


def _run(args: list[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _extract_json(text: str) -> Optional[dict]:
    text = (text or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return None
    return None


def _extract_session_id(text: str) -> str:
    payload = _extract_json(text) or {}
    containers = [payload]
    for key in ("value", "data", "result"):
        nested = payload.get(key)
        if isinstance(nested, dict):
            containers.append(nested)
    for container in containers:
        for key in ("sessionId", "session_id", "session"):
            value = container.get(key)
            if value:
                return str(value)
    match = re.search(r"session(?:Id|_id)?\s*[:=]\s*([A-Za-z0-9_-]+)", text, re.IGNORECASE)
    return match.group(1) if match else ""


def _find_executable() -> Optional[str]:
    """优先用 PATH，其次检查 Windows 常见安装位置。"""
    found = shutil.which("lceda-pro")
    if found:
        return found
    candidates = [
        Path(os.environ.get("LCEDA_PRO", "")) if os.environ.get("LCEDA_PRO") else None,
        Path(r"C:\Program Files\lceda-pro\lceda-pro.exe"),
        Path(r"C:\Program Files (x86)\lceda-pro\lceda-pro.exe"),
        Path(r"D:\lceda-pro\lceda-pro.exe"),
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return str(candidate)
    return None


def _cli_project_path(path: Path) -> Path:
    """V3 文件夹工程必须以 ``*.eprj3`` 目录路径传给 open。

    实测：传目录内的清单文件虽能打开会话，但 getCurrentProjectInfo() 为空，
    画布 API 会失效；传不带 .eprj3 后缀的目录会被 CLI 拒绝。这里显式报错，
    避免让用户得到一个“CLI 看似成功但数据为空”的假阳性结果。
    """
    if path.is_dir() and path.name.lower().endswith(".eprj3"):
        return path
    if path.is_dir():
        manifests = sorted(path.glob("*.eprj3"))
        if manifests:
            suggested = manifests[0].stem + ".eprj3"
            raise ValueError(
                "L3 需要以 .eprj3 结尾的文件夹工程路径。"
                f"当前目录 '{path.name}' 缺少该后缀；请将目录重命名为 '{suggested}' "
                "或在 packages 中使用编辑器创建的工程。"
            )
    return path


def _invoke_script(
    project_path: str | Path,
    code_file: Path,
    args: Optional[dict] = None,
    timeout: int = 180,
    skipped_reason: str = "未找到 lceda-pro，跳过 CLI 调用",
) -> CliResult:
    """打开工程、执行 JS、关闭会话的通用调用链。"""
    result = CliResult()
    executable = _find_executable()
    if not executable:
        result.skipped = True
        result.skipped_reason = skipped_reason
        return result

    result.available = True
    session_id = ""
    try:
        project = _cli_project_path(Path(project_path).resolve())
        doctor = _run([executable, "doctor"], timeout=min(timeout, 60))
        result.doctor = (doctor.stdout or "") + (doctor.stderr or "")

        opened = _run(
            [executable, "open", "--path", str(project), "--headless", "true"],
            timeout=timeout,
        )
        open_output = (opened.stdout or "") + (opened.stderr or "")
        session_id = _extract_session_id(open_output)
        result.session_id = session_id
        if not session_id:
            raise RuntimeError(f"无法从 open 输出解析 sessionId：{open_output[:500]}")

        if not code_file.exists():
            raise FileNotFoundError(f"脚本不存在：{code_file}")

        command = [
            executable,
            "invoke",
            "--session",
            session_id,
            "--code-file",
            str(code_file),
        ]
        if args is not None:
            command += ["--args", json.dumps(args, ensure_ascii=False)]

        invoked = _run(command, timeout=timeout)
        raw = (invoked.stdout or "") + (invoked.stderr or "")
        result.raw = raw
        payload = _extract_json(raw) or {}
        # CLI 信封：{"ok": true, "value": <invoke 返回值>}；必须解开 value。
        for key in ("value", "result", "data"):
            nested = payload.get(key)
            if isinstance(nested, dict):
                payload = nested
                break
        result.payload = payload
        if not payload:
            result.error = "invoke 未返回可解析的 JSON"
        elif payload.get("ok") is False:
            result.error = f"invoke 业务失败：{payload.get('error')}"
    except Exception as exc:  # noqa: BLE001 - 桥接层必须降级而非阻断
        result.error = f"{type(exc).__name__}: {exc}"
    finally:
        if session_id:
            try:
                _run(
                    [executable, "session", "close", "--session", session_id, "--destroy"],
                    timeout=min(timeout, 60),
                )
            except Exception:  # noqa: BLE001
                pass

    return result


def run_lceda_check(project_path: str | Path, verify_js: Optional[Path] = None, timeout: int = 180) -> CliResult:
    """打开工程并调用官方 API；未安装 lceda-pro 时返回 skipped。"""
    tools_dir = Path(__file__).resolve().parent.parent / "tools"
    return _invoke_script(
        project_path,
        verify_js or tools_dir / "verify.js",
        timeout=timeout,
        skipped_reason="未找到 lceda-pro，跳过 CLI 交叉验证",
    )


def run_lceda_apply(project_path: str | Path, fixes: list[dict], timeout: int = 180) -> CliResult:
    """执行自动修复脚本；未安装 lceda-pro 时返回 skipped。"""
    tools_dir = Path(__file__).resolve().parent.parent / "tools"
    return _invoke_script(
        project_path,
        tools_dir / "apply_fixes.js",
        args={"fixes": fixes},
        timeout=timeout,
        skipped_reason="未找到 lceda-pro，跳过自动修复",
    )


def official_members_from_cli(result: CliResult) -> Optional[list]:
    """从 CLI 返回中提取官方网表的网络成员集合。"""
    text = result.netlist_text
    if not text:
        return None
    members = parse_protell2_netlist(text)
    return members or None
