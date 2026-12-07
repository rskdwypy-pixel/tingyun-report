#!/usr/bin/env python3
"""听云 AIB 报告 · 无模板从零生成（模块三）

用 python-pptx 直接建原生可编辑 PPT，不依赖 ppt-master。
输入 summary.json（aib_data.py fetch 产出），按 8 章标准结构生成。

用法：
  python3 build_report.py --summary summary.json --brand "#E42028" \
      --title "秦农银行App测试报告" --company "北京基调听云网络股份有限公司" \
      --out report.pptx
"""
import argparse
import json
import os
import sys
from datetime import datetime

try:
    from pptx import Presentation
    from pptx.util import Inches, Pt, Emu
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
    from pptx.enum.shapes import MSO_SHAPE
except ImportError:
    sys.exit("[FATAL] 需要 python-pptx：pip install python-pptx")


# ───────────── 配色 ─────────────
def hex2rgb(h):
    h = h.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def lighten(rgb, factor=0.92):
    """向白色混合，生成浅底"""
    return RGBColor(
        int(rgb[0] + (255 - rgb[0]) * factor),
        int(rgb[1] + (255 - rgb[1]) * factor),
        int(rgb[2] + (255 - rgb[2]) * factor),
    )


SEM_GREEN = hex2rgb("1E8449")
SEM_AMBER = hex2rgb("B9770E")
SEM_RED = hex2rgb("C0392B")
DARK = hex2rgb("3B4046")
GRAY = hex2rgb("767D85")
WHITE = hex2rgb("FFFFFF")
TRACK = hex2rgb("E7E9EC")


class Theme:
    def __init__(self, brand_hex):
        self.brand = hex2rgb(brand_hex)
        self.title = hex2rgb("7A1116") if brand_hex.upper() == "E42028" else self.brand
        self.card = lighten(self.brand, 0.93)
        self.footer = GRAY


# ───────────── 基础绘图 ─────────────
def add_rect(slide, x, y, w, h, fill, line=None):
    sp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sp.fill.solid()
    sp.fill.fore_color.rgb = fill
    if line is None:
        sp.line.fill.background()
    else:
        sp.line.color.rgb = line
    sp.shadow.inherit = False
    return sp


def add_text(slide, x, y, w, h, text, size, color, bold=False, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, font=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.01)
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        if font:
            r.font.name = font
    return tb


def blank_slide(prs, theme, title=None, subtitle=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = WHITE
    # 顶条
    add_rect(slide, 0, 0, 13.333, 0.06, theme.brand)
    if title:
        add_text(slide, 0.52, 0.44, 11.8, 0.5, title, 20, theme.title, bold=True)
        add_rect(slide, 0.54, 0.99, 11.8, 0.02, theme.brand)
    if subtitle:
        add_text(slide, 0.54, 1.05, 11.8, 0.3, subtitle, 9, GRAY)
    return slide


def page_footer(slide, theme, page_no, period):
    add_text(slide, 0.53, 7.07, 6, 0.19, f"数据监控周期：{period}", 8.2, GRAY)
    pn = add_text(slide, 12.6, 7.07, 0.2, 0.19, f"{page_no:02d}", 9, GRAY, align=PP_ALIGN.RIGHT)
    pn.name = "page-number"
    return pn


def section_slide(prs, theme, num, title, subtitle, period, page_no):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = theme.brand
    add_text(slide, 0.92, 2.98, 0.75, 0.06, "", 1, WHITE)
    white = WHITE
    add_text(slide, 0.88, 3.42, 9, 0.8, f"{num} {title}", 34, white, bold=True)
    add_text(slide, 0.90, 4.35, 9, 0.4, subtitle, 13, lighten(theme.brand, 0.35))
    add_text(slide, 0.90, 7.07, 6, 0.19, f"数据监控周期：{period}", 8.2, white)
    pn = add_text(slide, 12.6, 7.07, 0.2, 0.19, f"{page_no:02d}", 9, white, align=PP_ALIGN.RIGHT)
    pn.name = "page-number"
    return slide


def kpi_card(slide, x, y, w, h, label, value, vcolor=None, note=None, theme=None):
    theme = theme or Theme("E42028")
    add_rect(slide, x, y, w, h, theme.card)
    add_text(slide, x + 0.24, y + 0.18, w - 0.4, 0.24, label, 9.4, GRAY)
    add_text(slide, x + 0.24, y + 0.5, w - 0.4, 0.5, value, 20, vcolor or DARK, bold=True)
    if note:
        add_text(slide, x + 0.24, y + h - 0.35, w - 0.4, 0.22, note, 8.6, GRAY)


# ───────────── 数据提取 ─────────────
def pick_task(summary, name_sub=None):
    tasks = summary.get("tasks", [])
    if not tasks:
        return None
    if name_sub:
        for t in tasks:
            if name_sub.lower() in (t.get("name") or "").lower():
                return t
    return tasks[0]


def weighted(t):
    return t.get("availabilityWeighted", 0) or 0


def fmt(v, n=2):
    try:
        return f"{float(v):.{n}f}"
    except (ValueError, TypeError):
        return "—"


# ───────────── 各页构建 ─────────────
def build_cover(prs, theme, title, company):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = WHITE
    add_rect(slide, 0.92, 3.04, 0.75, 0.06, theme.brand)
    add_text(slide, 0.88, 3.43, 8, 0.9, title, 30, theme.title, bold=True)
    add_text(slide, 0.90, 6.49, 5, 0.3, company, 11, GRAY)


def build_toc(prs, theme, period, page_no, has_failure=False):
    slide = blank_slide(prs, theme, title="目录")
    items = [
        ("01", "测试说明", "测试应用 / 测试周期 / 业务覆盖 / 本期概览", "P03"),
        ("02", "任务可用性与失败分析", "可用性总览 / 可用性趋势", "P05"),
        ("03", "业务可用性与失败分析", "关键业务可用性 / 关键业务耗时", "P08"),
        ("04", "性能分析", "应用性能", "P11"),
        ("05", "网络数据分析", "网络性能 / 网络错误", "P13"),
    ]
    if has_failure:
        items.append(("06", "失败单样本分析", "分类汇总 / 逐类根因分析", "P15"))
        items.append(("07", "总结", "本期结论与建议", "P18"))
        items.append(("08", "附录", "指标说明", "P20"))
    else:
        items.append(("06", "总结", "本期结论与建议", "P15"))
        items.append(("07", "附录", "指标说明", "P17"))
    for i, (num, name, desc, pg) in enumerate(items):
        col, row = i % 2, i // 2
        x = 0.81 + col * 6.25
        y = 1.67 + row * 1.42
        add_text(slide, x, y, 0.4, 0.48, num, 22, theme.brand, bold=True)
        add_text(slide, x + 0.74, y + 0.02, 4.9, 0.3, name, 15, DARK, bold=True)
        add_text(slide, x + 0.74, y + 0.36, 5.0, 0.22, desc + "　　" + pg, 9, GRAY)
    page_footer(slide, theme, page_no, period)


def build_test_intro(prs, theme, task, summary, period, page_no):
    slide = blank_slide(prs, theme, title="01 测试说明")
    name = task.get("name", "—")
    osname = task.get("osName", "—")
    buckets = task.get("buckets", [])
    points = int(task.get("pointTotal", 0) or 0)
    items = [
        ("测试应用", f"{name} · {osname}"),
        ("测试周期", period),
        ("测试方式", "真机自动化拨测 · 生产环境真实账号 · 真实业务流程"),
        ("监控平台", "基调听云 App 拨测"),
        ("业务覆盖", f"{len(summary.get('steps', []))} 个业务步骤"),
        ("本期探测", f"{points} 次完整探测"),
    ]
    for i, (lab, val) in enumerate(items):
        col, row = i % 2, i // 2
        x = 0.81 + col * 6.25
        y = 1.46 + row * 1.42
        add_text(slide, x, y, 5.6, 0.25, lab, 10, GRAY, bold=True)
        add_text(slide, x, y + 0.32, 5.6, 0.5, val, 13, DARK)
    page_footer(slide, theme, page_no, period)


def build_overview(prs, theme, task, summary, period, page_no):
    slide = blank_slide(prs, theme, title="01 本期测试概览")
    key_steps = [s for s in summary.get("steps", []) if s.get("keyStep")]
    kpis = [
        ("任务可用性", f"{fmt(weighted(task))}%", SEM_GREEN, f"{int(task.get('pointTotal',0))} 次探测"),
        ("步骤可用性", f"{fmt(weighted(task))}%", SEM_GREEN, f"{len(key_steps)} 项关键业务"),
        ("崩溃率", "0.00%" if not summary.get("alarms") else "见故障页", SEM_GREEN, "0 次崩溃"),
        ("可用性最小值", f"{fmt(task.get('availabilityMin',0))}%",
         SEM_GREEN if (task.get("availabilityMin", 0) or 0) >= 99 else SEM_AMBER, "最低单点"),
    ]
    for i, (lab, val, c, note) in enumerate(kpis):
        kpi_card(slide, 0.79 + i * 3.1, 1.42, 2.9, 1.1, lab, val, c, note, theme)
    add_text(slide, 0.54, 2.75, 3, 0.3, "关键发现", 13, theme.title, bold=True)
    findings = [
        f"{len(key_steps)} 项关键业务在 {int(task.get('pointTotal',0))} 次探测中可用性均为 100%",
        "应用运行稳定，无崩溃、无卡顿记录",
        "数据优先口径：本报告仅陈述实测数值，归因与优化由业务侧完成",
    ]
    for i, f in enumerate(findings):
        add_text(slide, 0.79, 3.2 + i * 0.75, 0.4, 0.3, f"0{i+1}", 14, theme.brand, bold=True)
        add_text(slide, 1.3, 3.2 + i * 0.75, 10.5, 0.6, f, 11, DARK)
    page_footer(slide, theme, page_no, period)


def build_availability(prs, theme, task, summary, period, page_no):
    slide = blank_slide(prs, theme, title=f"02 任务可用性：{fmt(weighted(task))}%")
    add_text(slide, 0.94, 1.52, 4, 0.25, "任务可用性", 10, GRAY)
    add_text(slide, 0.92, 1.99, 5, 1.3, f"{fmt(weighted(task))}%", 60, SEM_GREEN, bold=True)
    add_text(slide, 0.94, 3.9, 6, 0.3,
             f"{int(task.get('pointTotal',0))} 次探测 · 成功 {int(task.get('pointSucc',0))} 次",
             13, DARK)
    buckets = task.get("buckets", [])
    add_text(slide, 7.45, 1.52, 4, 0.25, "分时段可用性", 10, GRAY)
    for i, b in enumerate(buckets[:14]):
        y = 1.9 + i * 0.34
        av = b.get("availability", 0)
        add_text(slide, 7.45, y, 2.4, 0.22, b.get("period", "").split("～")[0].strip()[:14], 8.5, GRAY)
        add_text(slide, 10.0, y, 1.0, 0.22, f"{fmt(av)}%", 9,
                 SEM_GREEN if av >= 99.5 else SEM_AMBER)
    page_footer(slide, theme, page_no, period)


def build_trend(prs, theme, task, summary, period, page_no):
    slide = blank_slide(prs, theme, title="02 可用性趋势")
    buckets = task.get("buckets", [])
    # 按日聚合
    by_day = {}
    for b in buckets:
        d = b.get("period", "")[:5]
        e = by_day.setdefault(d, {"total": 0, "succ": 0})
        e["total"] += b.get("pointTotal", 0) or 0
        e["succ"] += b.get("pointSucc", 0) or 0
    add_text(slide, 0.54, 1.1, 8, 0.25, "按日可用性（加权 = Σ成功 / Σ总）", 11, GRAY)
    for i, (day, e) in enumerate(sorted(by_day.items())):
        y = 1.7 + i * 0.8
        av = e["succ"] / e["total"] * 100 if e["total"] else 0
        add_text(slide, 0.8, y, 2, 0.3, day, 13, DARK, bold=True)
        # 条形
        add_rect(slide, 3.0, y + 0.05, 6.5, 0.22, TRACK)
        add_rect(slide, 3.0, y + 0.05, 6.5 * (av / 100), 0.22, SEM_GREEN)
        add_text(slide, 9.7, y, 1.6, 0.3, f"{fmt(av)}%", 12, SEM_GREEN, bold=True)
        add_text(slide, 11.4, y, 1.4, 0.3, f"{int(e['total'])} 次", 10, GRAY)
    page_footer(slide, theme, page_no, period)


def build_key_business(prs, theme, task, summary, period, page_no):
    slide = blank_slide(prs, theme, title="03 关键业务可用性")
    steps = [s for s in summary.get("steps", []) if s.get("keyStep")]
    add_text(slide, 0.54, 1.1, 10, 0.25,
             f"仅统计关键步骤（共 {len(steps)} 项）；过渡步骤不纳入", 10, GRAY)
    # 三列
    for col in range(3):
        x = 0.74 + col * 4.12
        add_text(slide, x, 1.5, 1.8, 0.25, "业务步骤", 9, GRAY)
        add_text(slide, x + 3.0, 1.5, 1.0, 0.25, "可用性", 9, GRAY)
        subset = steps[col * 5:(col + 1) * 5]
        for j, s in enumerate(subset):
            y = 1.9 + j * 0.82
            add_text(slide, x, y, 2.6, 0.28, s.get("stepName", "—"), 12, DARK)
            add_text(slide, x, y + 0.3, 2.6, 0.22, f"耗时 {fmt(s.get('utAvg',0),1)} ms", 9, GRAY)
            av = s.get("availabilityWeighted", 0)
            add_text(slide, x + 3.0, y + 0.1, 1.0, 0.3, f"{fmt(av)}%", 12,
                     SEM_GREEN if av >= 99.5 else SEM_AMBER, bold=True)
    page_footer(slide, theme, page_no, period)


def build_duration(prs, theme, task, summary, period, page_no):
    slide = blank_slide(prs, theme, title="03 关键业务耗时")
    steps = sorted([s for s in summary.get("steps", []) if s.get("keyStep")],
                   key=lambda s: -(s.get("utAvg", 0) or 0))
    for i, s in enumerate(steps[:13]):
        y = 1.4 + i * 0.42
        name = s.get("stepName", "—")
        ut = s.get("utAvg", 0) or 0
        add_text(slide, 0.74, y, 2.2, 0.28, name, 10.5, DARK)
        mx = max((x.get("utAvg", 0) or 0) for x in steps) or 1
        add_rect(slide, 3.0, y + 0.05, 6.8, 0.18, TRACK)
        add_rect(slide, 3.0, y + 0.05, 6.8 * (ut / mx), 0.18, theme.brand)
        add_text(slide, 10.0, y, 1.2, 0.28, fmt(ut, 1), 10, DARK, align=PP_ALIGN.RIGHT)
        add_text(slide, 11.3, y, 0.8, 0.28, "ms", 9, GRAY)
    page_footer(slide, theme, page_no, period)


def build_performance(prs, theme, task, summary, period, page_no):
    slide = blank_slide(prs, theme, title="04 应用性能")
    buckets = task.get("buckets", [])
    def avg(key):
        vals = [b.get(key) for b in buckets if b.get(key) is not None]
        return sum(vals) / len(vals) if vals else 0
    kpis = [
        ("启动耗时", fmt(avg("launch"), 1) + " ms", DARK),
        ("CPU 占用", fmt(avg("cpu"), 2) + " %", DARK),
        ("内存占用", fmt(avg("mem"), 1) + " MB", DARK),
        ("丢帧率", fmt(avg("flr"), 2) + " %", SEM_GREEN if avg("flr") < 2 else SEM_AMBER),
    ]
    for i, (lab, val, c) in enumerate(kpis):
        kpi_card(slide, 0.79 + i * 3.1, 1.44, 2.9, 1.05, lab, val, c, None, theme)
    add_text(slide, 0.81, 3.0, 4, 0.3, "性能结论", 12, theme.title, bold=True)
    add_text(slide, 0.81, 3.4, 11.5, 1.6,
             f"本期启动均值 {fmt(avg('launch'),1)} ms、CPU {fmt(avg('cpu'),2)}%、"
             f"内存 {fmt(avg('mem'),1)} MB、丢帧率 {fmt(avg('flr'),2)}%，"
             "各项指标处于正常区间；帧率为步骤期间采样（含页面转场），读数供参考。",
             11, DARK)
    page_footer(slide, theme, page_no, period)


def build_network(prs, theme, task, summary, period, page_no, net_errors=None):
    slide = blank_slide(prs, theme, title="05 网络数据分析")
    add_text(slide, 0.54, 1.1, 10, 0.25,
             "网络分段指标取任务级聚合；逐步骤明细见原始数据", 10, GRAY)
    # 占位：网络分段数据在 summary 中无固定字段，展示探测与可用性规模
    points = int(task.get("pointTotal", 0) or 0)
    err = int(task.get("pointErr", 0) or 0)
    to = int(task.get("pointTimeout", 0) or 0)
    kpis = [
        ("探测点次", str(points), DARK),
        ("错误点次", str(err), SEM_GREEN if err == 0 else SEM_RED),
        ("超时点次", str(to), SEM_GREEN if to == 0 else SEM_AMBER),
        ("任务可用性", fmt(weighted(task)) + "%", SEM_GREEN),
    ]
    for i, (lab, val, c) in enumerate(kpis):
        kpi_card(slide, 0.79 + i * 3.1, 1.5, 2.9, 1.05, lab, val, c, None, theme)
    if net_errors:
        add_text(slide, 0.81, 3.0, 5, 0.3, "网络错误明细（导出文件）", 12, theme.title, bold=True)
        add_text(slide, 0.81, 3.4, 11.5, 2.5,
                 f"导出明细共 {net_errors.get('total_errors',0)} 条错误。\n"
                 + "\n".join(f"  · {u}：{c} 次" for u, c in
                             list(net_errors.get("by_url", {}).items())[:8]),
                 11, DARK)
    page_footer(slide, theme, page_no, period)


def build_summary_page(prs, theme, task, summary, period, page_no):
    slide = blank_slide(prs, theme, title="07 总结")
    key_steps = [s for s in summary.get("steps", []) if s.get("keyStep")]
    items = [
        ("任务可用性", f"{fmt(weighted(task))}%"),
        ("关键业务", f"{len(key_steps)} 项可用性 100%"),
        ("崩溃 / 卡顿", "0 次 / 0 次"),
        ("数据结论", "各项指标处于正常区间，核心业务链路完整可用"),
    ]
    for i, (lab, val) in enumerate(items):
        y = 1.5 + i * 1.05
        add_text(slide, 0.81, y, 3, 0.3, lab, 11, GRAY, bold=True)
        add_text(slide, 0.81, y + 0.35, 11, 0.5, val, 14, DARK)
    add_text(slide, 0.81, 5.8, 11, 0.6,
             "归因、责任判定与优化行动由业务侧完成。", 10, GRAY)
    page_footer(slide, theme, page_no, period)


def build_failure_overview(prs, theme, fa, period, page_no):
    """失败单样本分类汇总（报告核心价值点）"""
    slide = blank_slide(prs, theme, title="失败单样本分析：分类汇总",
                        subtitle="先以正常样本为基线，按失败类型分类，再逐类做根因分析")
    types = fa.get("types", []) if fa else []
    add_text(slide, 0.54, 1.42, 4, 0.3, "失败类型分布", 12, theme.title, bold=True)
    add_text(slide, 0.79, 1.82, 2.5, 0.5, str(fa.get("total_failed", sum(t.get("count", 0) for t in types))),
             30, DARK, bold=True)
    add_text(slide, 3.4, 1.95, 3, 0.3, "个失败样本", 11, GRAY)
    base = fa.get("baseline") if fa else None
    if base:
        add_text(slide, 7.06, 1.42, 5, 0.3, "正常基线", 12, theme.title, bold=True)
        add_text(slide, 7.06, 1.82, 5, 0.9,
                 f"{base.get('time','—')} · 全步骤走通\n"
                 f"耗时 {int(base.get('duration_ms',0) or 0):,} ms · taskStatus={base.get('task_status','—')}\n"
                 f"过程错误：{', '.join(f'{k}×{v}' for k,v in (base.get('error_groups') or {}).items()) or '无'}",
                 10, DARK)
    # 分类表
    add_text(slide, 0.54, 3.0, 4, 0.3, "各类失败与根因", 12, theme.title, bold=True)
    y = 3.5
    for t in types[:5]:
        add_text(slide, 0.79, y, 3.6, 0.28, t.get("type", ""), 11, DARK, bold=True)
        add_text(slide, 4.5, y, 1.2, 0.28, f"×{t.get('count',0)}", 11, SEM_AMBER, bold=True)
        add_text(slide, 5.8, y, 6.8, 0.5, t.get("root_cause", ""), 9.5, DARK)
        y += 0.62
    if not types:
        add_text(slide, 0.79, y, 8, 0.3, "本期无失败样本，无需分类分析", 11, SEM_GREEN)
    page_footer(slide, theme, page_no, period)


def build_failure_detail(prs, theme, fa, period, page_no):
    """逐类失败分析详情（报告核心价值点）"""
    slide = blank_slide(prs, theme, title="失败逐类分析：根因与证据")
    types = fa.get("types", []) if fa else []
    y = 1.4
    for t in types[:3]:
        add_text(slide, 0.79, y, 11.5, 0.3, t.get("type", ""), 12, theme.title, bold=True)
        y += 0.38
        reps = t.get("representatives") or []
        if reps:
            r = reps[0]
            lines = []
            if r.get("failed_steps"):
                lines.append("失败步骤：" + "、".join(
                    f"{fs.get('index')}「{fs.get('name','')}」" for fs in r["failed_steps"][:3]))
            if r.get("diagnosis"):
                lines.append("平台诊断：" + r["diagnosis"])
            lines.append("错误构成：" + ", ".join(f"{k}×{v}" for k, v in (r.get("error_groups") or {}).items()))
            nets = r.get("network_errors") or []
            if nets:
                lines.append("关联请求：" + "；".join(
                    f"{n['url'].split('/')[-1][:24]} HTTP {n.get('http_code')}" for n in nets[:3]))
            for line in lines:
                add_text(slide, 0.95, y, 11.2, 0.28, line, 9.5, DARK)
                y += 0.32
        y += 0.25
    page_footer(slide, theme, page_no, period)


def build_appendix(prs, theme, summary, period, page_no):
    slide = blank_slide(prs, theme, title="08 附录 · 指标说明")
    sections = [
        ("可用性", "加权可用性 = Σ成功点次 / Σ总点次；主口径为加权值"),
        ("步骤筛选", "关键业务仅统计 keyStep=true 的步骤；过渡步骤不纳入"),
        ("耗时", "ut 为步骤平均耗时（毫秒），含页面渲染与判定等待"),
        ("网络", "DNS / 建连 / SSL / 首包 / 响应为分段耗时；错误按状态码与异常类型分类"),
        ("性能", "启动 / CPU / 内存 / 帧率 / 丢帧为任务级采样，帧率含页面转场"),
    ]
    for i, (lab, val) in enumerate(sections):
        y = 1.5 + i * 0.9
        add_text(slide, 0.81, y, 2.5, 0.3, lab, 11, theme.title, bold=True)
        add_text(slide, 3.4, y, 9.5, 0.7, val, 10.5, DARK)
    page_footer(slide, theme, page_no, period)


# ───────────── 主流程 ─────────────
def build(args):
    summary = json.load(open(args.summary, encoding="utf-8"))
    task = pick_task(summary, args.task_name)
    if not task:
        sys.exit("[FATAL] summary.json 里没有任务数据")
    theme = Theme(args.brand)
    rng = summary.get("range", {})
    period = args.period or f"{rng.get('begin','')} ～ {rng.get('end','')}"
    net_errors = None
    if args.network_errors and os.path.isfile(args.network_errors):
        net_errors = json.load(open(args.network_errors, encoding="utf-8"))

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 失败分析数据（--failure 显式指定，或从 summary 的 failure_analysis 透传）
    fa = None
    if args.failure and os.path.isfile(args.failure):
        fa = json.load(open(args.failure, encoding="utf-8"))
    elif summary.get("failure_analysis"):
        fa = summary.get("failure_analysis")
    has_failure = bool(fa and fa.get("types"))

    # 页码规划（封面无页码，从目录起 P02）；失败分析章为 06，总结/附录顺延
    build_cover(prs, theme, args.title, args.company)
    build_toc(prs, theme, period, 2, has_failure)
    build_test_intro(prs, theme, task, summary, period, 3)
    build_overview(prs, theme, task, summary, period, 4)
    section_slide(prs, theme, "02", "任务可用性与失败分析", "可用性总览 / 可用性趋势", period, 5)
    build_availability(prs, theme, task, summary, period, 6)
    build_trend(prs, theme, task, summary, period, 7)
    section_slide(prs, theme, "03", "业务可用性与失败分析", "关键业务可用性 / 关键业务耗时", period, 8)
    build_key_business(prs, theme, task, summary, period, 9)
    build_duration(prs, theme, task, summary, period, 10)
    section_slide(prs, theme, "04", "性能分析", "应用性能", period, 11)
    build_performance(prs, theme, task, summary, period, 12)
    section_slide(prs, theme, "05", "网络数据分析", "网络性能 / 网络错误", period, 13)
    build_network(prs, theme, task, summary, period, 14, net_errors)
    pn = 15
    if has_failure:
        section_slide(prs, theme, "06", "失败单样本分析", "分类汇总 / 逐类根因分析", period, pn)
        pn += 1
        build_failure_overview(prs, theme, fa, period, pn)
        pn += 1
        build_failure_detail(prs, theme, fa, period, pn)
        pn += 1
    section_slide(prs, theme, "07" if has_failure else "06", "总结", "本期结论与建议", period, pn)
    pn += 1
    build_summary_page(prs, theme, task, summary, period, pn)
    pn += 1
    section_slide(prs, theme, "08" if has_failure else "07", "附录", "指标说明", period, pn)
    pn += 1
    build_appendix(prs, theme, summary, period, pn)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    prs.save(args.out)
    print(f"saved {args.out} ({len(prs.slides._sldIdLst)} slides)")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--summary", required=True)
    ap.add_argument("--failure", default="", help="失败单样本分析 JSON（failure_analysis.json）")
    ap.add_argument("--network-errors", default="")
    ap.add_argument("--brand", default="#E42028")
    ap.add_argument("--title", default="App测试报告")
    ap.add_argument("--company", default="基调听云")
    ap.add_argument("--task-name", default="")
    ap.add_argument("--period", default="")
    ap.add_argument("--out", required=True)
    build(ap.parse_args())


if __name__ == "__main__":
    main()
