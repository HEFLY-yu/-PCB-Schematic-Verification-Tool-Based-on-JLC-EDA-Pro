#!/usr/bin/env python3
"""生成 SchemaGuard 3–5 分钟演示视频（无旁白，屏幕文字版）。

依赖：
- Pillow（已安装）
- ffmpeg（通过环境变量 FFMPEG 指定，或自动探测常见路径）

运行：
    python tools/build_demo_video.py

输出：
    docs/demo.mp4
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "demo.mp4"

WIDTH, HEIGHT = 1280, 720
FPS = 24
SECONDS_PER_FRAME = 1

FONT_PATH = Path("C:/Windows/Fonts/msyh.ttc")
ACCENT = (46, 194, 140)
WARN = (255, 183, 77)
DANGER = (255, 99, 99)
TEXT = (240, 244, 248)
MUTED = (160, 174, 190)
BG = (18, 24, 33)
PANEL = (27, 35, 47)


def font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if FONT_PATH.exists():
        return ImageFont.truetype(str(FONT_PATH), size=size)
    return ImageFont.load_default()


def find_ffmpeg() -> str:
    env = os.environ.get("FFMPEG")
    if env and Path(env).exists():
        return env
    found = shutil.which("ffmpeg")
    if found:
        return found
    candidates = [
        Path(r"D:\KeyShot2025\1\bin\ffmpeg.exe"),
        Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError("未找到 ffmpeg，请通过 FFMPEG 环境变量指定路径")


def draw_wrapped(draw: ImageDraw.ImageDraw, xy, text: str, fill, fnt, spacing: int = 10) -> None:
    x, y = xy
    line_height = fnt.size + spacing
    for raw_line in text.split("\n"):
        line = ""
        for char in raw_line:
            test = line + char
            if draw.textlength(test, font=fnt) > WIDTH - 160 and line:
                draw.text((x, y), line, font=fnt, fill=fill)
                y += line_height
                line = char
            else:
                line = test
        if line:
            draw.text((x, y), line, font=fnt, fill=fill)
        y += line_height


def render_frame(slide: dict, elapsed: int, total: int, index: int, count: int) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)

    draw.rectangle((0, 0, WIDTH, 6), fill=ACCENT)
    draw.text((60, 34), "SchemaGuard", font=font(24), fill=ACCENT)
    draw.text((WIDTH - 260, 34), f"{index + 1:02d} / {count:02d}", font=font(20), fill=MUTED)

    title_font = font(46)
    body_font = font(27)
    draw.text((60, 90), slide["title"], font=title_font, fill=TEXT)

    panel_y = 170
    draw.rounded_rectangle(
        (60, panel_y, WIDTH - 60, HEIGHT - 110),
        radius=18,
        fill=PANEL,
        outline=(55, 68, 84),
        width=2,
    )
    draw_wrapped(draw, (95, panel_y + 36), slide["body"], TEXT, body_font, spacing=14)

    if "highlight" in slide:
        draw.rounded_rectangle(
            (95, HEIGHT - 165, WIDTH - 95, HEIGHT - 125),
            radius=10,
            fill=(35, 52, 63),
        )
        draw.text(
            (115, HEIGHT - 158),
            slide["highlight"],
            font=font(22),
            fill=slide.get("highlight_color", ACCENT),
        )

    progress = (elapsed + 1) / total
    draw.rectangle((60, HEIGHT - 62, WIDTH - 60, HEIGHT - 54), fill=(55, 68, 84))
    draw.rectangle((60, HEIGHT - 62, 60 + int((WIDTH - 120) * progress), HEIGHT - 54), fill=ACCENT)
    draw.text((60, HEIGHT - 45), "SchemaGuard · 确定性原理图网表校验与闭环修复", font=font(18), fill=MUTED)

    return image


def main() -> int:
    slides = [
        {
            "title": "SchemaGuard：给 AI 生成的原理图装一个质检员",
            "body": (
                "不依赖大模型的确定性 CLI 工具\n"
                "解析 .eprj3 → 重建网表 → 10 条规则 → 官方 CLI 互证 → 自动修复复验\n"
                "Python 标准库实现，结果确定、可复现、可入 CI"
            ),
            "highlight": "目标：把“人工核对网表”变成可量化、可定位、可证明的自动检查",
            "duration": 22,
        },
        {
            "title": "为什么需要它",
            "body": (
                "官方 Known Issues 明确指出：\n"
                "  AI 生成的原理图需要人工检查；请人工核对网表是否正确。\n\n"
                "现状痛点：\n"
                "  · 网表可能连错，只能靠人眼逐根核对\n"
                "  · 官方 DRC 不覆盖电源短路等语义错误\n"
                "  · 报错后不知道改哪里、改哪根线"
            ),
            "highlight": "靶心：官方点名的痛点 = 评审看得见的真实价值",
            "highlight_color": WARN,
            "duration": 24,
        },
        {
            "title": "四层架构",
            "body": (
                "L4  报告 / 修复：JSON + Markdown + apply 自动回写\n"
                "L3  CLI 互证：sch_Drc.check + getNetlistFile + getBomFile\n"
                "L2  规则引擎：R01–R10，FATAL / ERROR / WARN + 定位\n"
                "L1  静态解析：DOCHEAD 分段 + 最终一致性还原 + 网表重建"
            ),
            "highlight": "关键创新：静态重建网表与官方 Protel2 网表互证（R10）",
            "duration": 22,
        },
        {
            "title": "10 条确定性规则",
            "body": (
                "FATAL  R01 悬空引脚 · R02 电源地短路 · R03 输出输出直连 · R10 网表漂移\n"
                "ERROR  R04 重复位号 · R05 网络标签悬空\n"
                "WARN   R06 单端网络 · R07 缺立创编号 · R08 NO_CONNECT 矛盾 · R09 属性覆盖异常\n\n"
                "每条问题输出：ruleId / level / message / designator / pin / (x,y) / primitiveId / suggestion"
            ),
            "highlight": "纯规则引擎，无模型调用成本；同一输入永远得到同一输出",
            "duration": 25,
        },
        {
            "title": "TC1：悬空引脚检测",
            "body": (
                "构造：8 引脚 MCU，P1.3 未接线且未标记 NO_CONNECT\n"
                "命令：python -m schemaguard check cases/tc1-dangling-pin/case.eprj3 --no-cli\n"
                "预期：1 条 FATAL R01\n"
                "      designator=U1, pin=P1.3, (x,y)=(100,130), primitiveId=u1:pin-4"
            ),
            "highlight": "反向用例：补 NO_CONNECT 后重跑 → R01 消失，证明不是硬编码",
            "duration": 25,
        },
        {
            "title": "TC2：电源与地短路",
            "body": (
                "构造：VCC 与 GND 两个电源符号被一根 WIRE 直接连通\n"
                "命令：python -m schemaguard check cases/tc2-power-short/case.eprj3 --no-cli\n"
                "预期：1 条 FATAL R02，明确指出 VCC 与 GND 被短接\n\n"
                "价值：这是官方 DRC 可能不报的语义级错误，由静态规则补齐"
            ),
            "highlight": "反向用例：断开导线后重跑 → 报告归零",
            "highlight_color": WARN,
            "duration": 22,
        },
        {
            "title": "TC3：缺立创编号 + 悬空网络标签",
            "body": (
                "构造：R1/R2 有位号但无立创编号；NETLABEL 'LED_ANODE' 放在空白处\n"
                "命令：python -m schemaguard check cases/tc3-bom-and-label/case.eprj3 --no-cli\n"
                "预期：2 条 WARN R07 + 1 条 ERROR R05\n"
                "交叉核对：getBomFile() 输出确认这些料确实缺编号"
            ),
            "highlight": "三个测试工程均含反向用例，共 15 项自动化测试全部通过",
            "duration": 23,
        },
        {
            "title": "真实工程 L3 互证",
            "body": (
                "lceda-pro CLI 真实调用链：\n"
                "  doctor → open --headless → invoke(verify.js) → session close\n\n"
                "取回数据：\n"
                "  · sch_Drc.check() 真实违规明细（CHECKFLOATPIN 命中 6 个引脚）\n"
                "  · getNetlistFile('Protel2') → 网络成员 {q1-1, q1-2}\n"
                "  · getBomFile('csv') → BOM 数据"
            ),
            "highlight": "R10：静态 SIG 网络 {q1-1,q1-2} 与官方网表一致 → 未误报",
            "duration": 25,
        },
        {
            "title": "检测 → 修复 → 复验闭环",
            "body": (
                "命令：python -m schemaguard apply <真实工程>\n\n"
                "实测：\n"
                "  修复前：FATAL=6（6 条 R01，DRC CHECKFLOATPIN 同样命中 6 个引脚）\n"
                "  执行：6 条 setNoConnect，6 applied / 0 failed\n"
                "  修复后：FATAL=0，ERROR=0，WARN=0\n\n"
                "apply_report.json 保留每项 API 返回值与前后对比"
            ),
            "highlight": "用前后对比证明“真的修好了”，而不是只给建议",
            "duration": 26,
        },
        {
            "title": "工程化交付",
            "body": (
                "仓库：中文 README · MIT LICENSE · CHANGELOG · GitHub Actions CI\n"
                "测试：15 项自动化测试，覆盖 10 条规则与修复闭环\n"
                "脚本：scripts/verify_all.py 本地一键验证\n"
                "冒烟：tools/l3_smoke.py 真实工程 L3 + 修复闭环复现\n\n"
                "静态测试不依赖嘉立创客户端，可直接入 CI；L3 冒烟需本地安装客户端"
            ),
            "highlight": "本视频：3–5 分钟，无露脸，全部画面由代码生成",
            "duration": 23,
        },
        {
            "title": "总结",
            "body": (
                "① 解析 .eprj3 行记录，最终一致性还原，重建网表\n"
                "② 真实调用 lceda-pro 获取 DRC / 网表 / BOM\n"
                "③ 10 条规则，FATAL/ERROR/WARN 分级，带完整定位\n"
                "④ 自动修复并复验归零，闭环可量化\n\n"
                "差异化：双引擎互证 + 语义规则 + 确定性 + 闭环修复"
            ),
            "highlight": "SchemaGuard — 可复现、可入 CI、可量化收益的原理图质检员",
            "duration": 25,
        },
    ]

    total_seconds = sum(s["duration"] for s in slides)
    print(f"视频时长：{total_seconds}s（{total_seconds // 60}m{total_seconds % 60}s）")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = find_ffmpeg()

    with tempfile.TemporaryDirectory(prefix="schemaguard_frames_") as tmp:
        frame_dir = Path(tmp)
        frame_no = 0
        for index, slide in enumerate(slides):
            for second in range(slide["duration"]):
                frame = render_frame(slide, second, slide["duration"], index, len(slides))
                frame.save(frame_dir / f"{frame_no:05d}.png")
                frame_no += 1

        command = [
            ffmpeg,
            "-y",
            "-framerate",
            str(SECONDS_PER_FRAME),
            "-i",
            str(frame_dir / "%05d.png"),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(FPS),
            "-movflags",
            "+faststart",
            str(OUTPUT),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)

    print(f"生成完成：{OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
