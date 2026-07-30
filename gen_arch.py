#!/usr/bin/env python3
"""Generate the repository architecture diagrams as editable SVG and PNG."""

from pathlib import Path
import json
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)

FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif'
BG = "#F7F8FA"
PAPER = "#FFFFFF"
INK = "#18212F"
MUTED = "#687386"
LINE = "#D9DEE7"
CLAUDE = "#D97757"
CODEX = "#16865C"
BLUE = "#3578E5"
AMBER = "#B7791F"


def text(x, y, value, size=24, color=INK, weight=500, anchor="start"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{value}</text>'
    )


def box(x, y, w, h, title, subtitle="", accent=BLUE, title_size=24):
    parts = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" '
        f'fill="{PAPER}" stroke="{LINE}" stroke-width="2"/>',
        f'<rect x="{x}" y="{y}" width="7" height="{h}" rx="3.5" fill="{accent}"/>',
        text(x + 28, y + 42, title, title_size, INK, 700),
    ]
    if subtitle:
        parts.append(text(x + 28, y + 74, subtitle, 17, MUTED, 500))
    return "".join(parts)


def arrow(x1, y1, x2, y2, color=BLUE, dashed=False):
    dash = ' stroke-dasharray="8 8"' if dashed else ""
    return (
        f'<path d="M{x1} {y1} L{x2} {y2}" fill="none" stroke="{color}" '
        f'stroke-width="3"{dash} marker-end="url(#arrow)"/>'
    )


def svg_shell(width, height, content):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<defs>
  <marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">
    <path d="M0,0 L0,6 L9,3 z" fill="context-stroke"/>
  </marker>
</defs>
<rect width="{width}" height="{height}" fill="{BG}"/>
<g font-family='{FONT}' letter-spacing="0">{content}</g>
</svg>'''


def architecture_svg():
    w, h = 1600, 1000
    p = [
        text(90, 84, "One Vault, Two Runtimes", 48, INK, 800),
        text(90, 124, "Claude Code + Codex 持久记忆架构", 23, MUTED, 500),
        text(1510, 85, "LOCAL-FIRST · MARKDOWN", 16, BLUE, 700, "end"),
        f'<line x1="90" y1="158" x2="1510" y2="158" stroke="{LINE}" stroke-width="2"/>',
        # Lane headers
        f'<rect x="90" y="190" width="665" height="52" rx="8" fill="#FFF3EE"/>',
        text(118, 224, "CLAUDE CODE", 18, CLAUDE, 800),
        text(730, 224, "事件驱动 Event-driven", 16, CLAUDE, 600, "end"),
        f'<rect x="845" y="190" width="665" height="52" rx="8" fill="#EAF7F1"/>',
        text(873, 224, "CODEX", 18, CODEX, 800),
        text(1485, 224, "定时 + 补扫 Scheduled + Backfill", 16, CODEX, 600, "end"),
        # Claude flow
        box(90, 272, 665, 94, "会话 Sessions", "~/.claude/projects/*.jsonl", CLAUDE),
        arrow(422, 366, 422, 407, CLAUDE),
        box(90, 410, 665, 112, "SessionEnd / SessionStart", "后台触发 · 漏扫补偿 · 防递归", CLAUDE),
        arrow(422, 522, 422, 563, CLAUDE),
        box(90, 566, 665, 112, "Haiku 三角色提炼", "Archivist · Distiller · Observer", CLAUDE),
        arrow(422, 678, 422, 719, CLAUDE),
        box(90, 722, 665, 104, "Claude Vault", "~/.claude/memory-vault", CLAUDE),
        # Codex flow
        box(845, 272, 665, 94, "会话 Sessions", "~/.codex/sessions/**/*.jsonl", CODEX),
        arrow(1177, 366, 1177, 407, CODEX),
        box(845, 410, 665, 112, "每日 02:10 + SessionStart", "最多 8 条 / 补扫 2 条 · 闲置 ≥ 60 分钟", CODEX),
        arrow(1177, 522, 1177, 563, CODEX),
        box(845, 566, 665, 112, "Ephemeral Codex 提炼", "codex exec --ephemeral · hooks disabled", CODEX),
        arrow(1177, 678, 1177, 719, CODEX),
        box(845, 722, 665, 104, "Codex Vault", "~/.codex/memory-vault", CODEX),
        # Merge layer
        arrow(422, 826, 660, 874, BLUE),
        arrow(1177, 826, 940, 874, BLUE),
        f'<rect x="90" y="870" width="1420" height="82" rx="12" fill="#EEF4FF" stroke="{BLUE}" stroke-width="2"/>',
        text(120, 905, "统一记忆结构", 23, BLUE, 800),
        text(120, 936, "Daily · Projects · Knowledge · Preferences · Resume · Weekly", 17, INK, 600),
        text(1480, 921, "Native Memories + memory-vault-recall", 16, MUTED, 600, "end"),
    ]
    return svg_shell(w, h, "".join(p))


def pipeline_svg():
    w, h = 1600, 920
    p = [
        text(90, 82, "Codex Daily Memory Pipeline", 46, INK, 800),
        text(90, 122, "把原始对话变成可读、可检索、可持续更新的个人记忆", 22, MUTED, 500),
        text(1510, 83, "BOUNDED · IDEMPOTENT · INSPECTABLE", 16, CODEX, 700, "end"),
        f'<line x1="90" y1="156" x2="1510" y2="156" stroke="{LINE}" stroke-width="2"/>',
    ]

    stages = [
        ("01", "捕获", "Capture", "Codex 原生 JSONL", "消息 · 时间 · 工作目录"),
        ("02", "筛选", "Select", "近 30 天 · 闲置 ≥ 60 分钟", "每日最多 8 条"),
        ("03", "去噪", "Clean", "保留用户 / 助手内容", "过滤工具与环境噪声"),
        ("04", "提炼", "Distill", "三角色结构化判断", "ephemeral Codex"),
        ("05", "分流", "Route", "六维 Markdown Vault", "索引同步更新"),
        ("06", "召回", "Recall", "原生 Memories + Skill", "跨 Claude / Codex 检索"),
    ]
    x0, y, bw, bh, gap = 90, 235, 218, 250, 22
    for i, (num, cn, en, line1, line2) in enumerate(stages):
        x = x0 + i * (bw + gap)
        accent = CODEX if i < 4 else (AMBER if i == 4 else BLUE)
        p.extend([
            f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="12" fill="{PAPER}" stroke="{LINE}" stroke-width="2"/>',
            text(x + 24, y + 42, num, 16, accent, 800),
            text(x + 24, y + 92, cn, 31, INK, 800),
            text(x + 24, y + 122, en, 17, accent, 700),
            f'<line x1="{x + 24}" y1="{y + 148}" x2="{x + bw - 24}" y2="{y + 148}" stroke="{LINE}"/>',
            text(x + 24, y + 188, line1, 16, INK, 600),
            text(x + 24, y + 220, line2, 15, MUTED, 500),
        ])
        if i < len(stages) - 1:
            p.append(arrow(x + bw, y + 125, x + bw + gap - 5, y + 125, accent))

    p.extend([
        text(90, 563, "可靠性护栏", 25, INK, 800),
        text(90, 594, "Reliability safeguards", 16, MUTED, 600),
    ])
    safeguards = [
        ("幂等去重", "session_id + fingerprint", CODEX),
        ("防止递归", "hooks disabled", CLAUDE),
        ("错峰处理", "02:10 daily schedule", BLUE),
        ("启动补扫", "max 2 missed sessions", AMBER),
        ("可查日志", ".state/distill.log", CODEX),
    ]
    sx, sy, sw, sh, sg = 90, 628, 268, 118, 20
    for i, (title, subtitle, color) in enumerate(safeguards):
        x = sx + i * (sw + sg)
        p.extend([
            f'<rect x="{x}" y="{sy}" width="{sw}" height="{sh}" rx="10" fill="{PAPER}" stroke="{LINE}" stroke-width="2"/>',
            f'<circle cx="{x + 28}" cy="{sy + 34}" r="7" fill="{color}"/>',
            text(x + 48, sy + 42, title, 20, INK, 700),
            text(x + 24, sy + 82, subtitle, 15, MUTED, 600),
        ])
    p.extend([
        f'<rect x="90" y="800" width="1420" height="64" rx="10" fill="#EEF4FF"/>',
        text(118, 840, "结果", 18, BLUE, 800),
        text(190, 840, "不是保存全部聊天，而是持续沉淀“发生了什么、学到了什么、以后该怎么做”。", 20, INK, 600),
        text(1482, 840, "Raw sessions → durable context", 16, BLUE, 700, "end"),
    ])
    return svg_shell(w, h, "".join(p))


def render_png(svg_path, png_path):
    sharp_entry = "/Users/mindset/node_modules/.pnpm/sharp@0.35.3/node_modules/sharp"
    js = f"""
const sharp = require({json.dumps(sharp_entry)});
sharp({json.dumps(str(svg_path))}, {{ density: 240 }})
  .png()
  .toFile({json.dumps(str(png_path))})
  .then(() => process.stdout.write('rendered'))
  .catch((error) => {{ console.error(error); process.exit(1); }});
"""
    with tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False) as handle:
        handle.write(js)
        script = Path(handle.name)
    try:
        subprocess.run(["node", str(script)], check=True)
    finally:
        script.unlink(missing_ok=True)


def main():
    outputs = [
        ("architecture", architecture_svg()),
        ("codex-daily-pipeline", pipeline_svg()),
    ]
    for name, source in outputs:
        svg_path = ASSETS / f"{name}.svg"
        png_path = ASSETS / f"{name}.png"
        svg_path.write_text(source, encoding="utf-8")
        render_png(svg_path, png_path)
        print(f"generated: {svg_path}")
        print(f"generated: {png_path}")


if __name__ == "__main__":
    main()
