#!/usr/bin/env python3
"""听云 AIB 报告 · 技能二：根据用户给定报告模板完成 PPT

原则：模板是骨架，保留其所有版式/图形/截图/配色；只替换数据文本槽、覆盖封面标题，
必要时追加失败分析页。绝不重新生成整份 deck。

用法：
  python3 build_from_template.py --template <模板.pptx> \
      --summary <agent_data.json|summary.json 或 normalize 后的 summary> \
      [--title "陕西信合App测试报告"] [--company "北京基调听云网络股份有限公司"] \
      [--out <输出.pptx>]

数据槽替换规则（基于模板文本特征，找不到就跳过并告警，不破坏模板）：
  封面：含"测试报告"/公司名的文本 → --title/--company
  数据页：模板里的占位数字（如"99.9%"/"100%"/具体数值）→ 采集数据对应指标
  追加：若采集数据含 failure_analysis 且模板无失败章 → 复制模板的一个正文版式页追加失败分析
"""
import argparse
import json
import os
import re
import shutil
import sys

try:
    from pptx import Presentation
    from pptx.util import Emu, Pt
    from pptx.dml.color import RGBColor
except ImportError:
    sys.exit("[FATAL] 需要 python-pptx：pip install python-pptx")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def log(msg):
    print(f"[from_template] {msg}", file=sys.stderr)


def flat(slide):
    stack = list(slide.shapes)
    while stack:
        sh = stack.pop(0)
        yield sh
        if sh.shape_type == 6:
            stack.extend(sh.shapes)


def set_text_safe(shape, new):
    """多 run 文本框：runs[0] 设新文本，其余清空（保留首 run 格式）"""
    tf = shape.text_frame
    for pi, p in enumerate(tf.paragraphs):
        for ri, r in enumerate(p.runs):
            r.text = new if (pi == 0 and ri == 0) else ""


def collect_slide_texts(slide):
    return [(sh,) for sh in flat(slide) if sh.has_text_frame and sh.text_frame.text.strip()]


def find_shapes(slide, predicate):
    return [sh for sh in flat(slide) if sh.has_text_frame and predicate(sh.text_frame.text)]


def numeric_metrics(data):
    """从采集/归一数据里抽核心指标，供填充模板"""
    tasks = data.get("tasks", [])
    if not tasks:
        return {}
    if len(tasks) > 1:
        # 多任务：Σ点次 + 加权可用性重算，分片合并后取均值
        def _i(x):
            try:
                return int(float(x))
            except (TypeError, ValueError):
                return 0
        tot = sum(_i((t_.get("points") or {}).get("total")) for t_ in tasks)
        suc = sum(_i((t_.get("points") or {}).get("succ")) for t_ in tasks)
        t = {
            "points": {"total": tot, "succ": suc,
                       "err": sum(_i((t_.get("points") or {}).get("err")) for t_ in tasks),
                       "timeout": sum(_i((t_.get("points") or {}).get("timeout")) for t_ in tasks)},
            "availability": {"weighted": round(suc / tot * 100, 2) if tot else 0},
            "buckets": [b for t_ in tasks for b in (t_.get("buckets") or [])],
        }
    else:
        t = tasks[0]
    pts = t.get("points", {}) or {}
    av = t.get("availability", {}) or {}
    def g(*keys):
        for k in keys:
            if k in t and t[k] is not None:
                return t[k]
        return None
    # 归一化字段兼容
    def avf(*keys):
        for k in keys:
            if k in av and av[k] is not None:
                return av[k]
        for k in keys:
            if k in t and t[k] is not None:
                return t[k]
        return None
    m = {
        "availability": avf("weighted", "availabilityWeighted"),
        "points": pts.get("total") or g("pointTotal"),
        "succ": pts.get("succ") or g("pointSucc"),
        "fail": pts.get("err") or g("pointErr"),
        "timeout": pts.get("timeout") or g("pointTimeout"),
    }
    # 从 buckets 算性能/网络均值
    buckets = t.get("buckets", [])
    for key, out in [("launch", "launch"), ("cpu", "cpu"), ("mem", "mem"),
                     ("flr", "flr"), ("dnsTime", "dns"), ("connectTime", "connect"),
                     ("sslTime", "ssl"), ("firstPacketTime", "first_packet"),
                     ("responseTime", "response")]:
        vals = []
        for b in buckets:
            v = b.get(key)
            if v is None:
                continue
            try:
                vals.append(float(v))
            except (ValueError, TypeError):
                pass
        if vals:
            m[out] = sum(vals) / len(vals)
    return m


def fmt_metric(v, nd=2):
    try:
        f = float(v)
        return f"{f:.{nd}f}" if f != int(f) else str(int(f))
    except (ValueError, TypeError):
        return str(v)


def fill_template(prs, data, title, company, period=None):
    """就地填充模板文本槽，返回替换记录"""
    metrics = numeric_metrics(data)
    changes = []

    # 1) 封面：标题/公司
    cover = prs.slides[0]
    for sh in flat(cover):
        if not sh.has_text_frame:
            continue
        txt = sh.text_frame.text.strip()
        if title and ("测试报告" in txt or "分析报告" in txt or "监控报告" in txt):
            set_text_safe(sh, title)
            changes.append(("封面标题", txt[:20], title))
        elif company and ("基调" in txt or "网络股份" in txt or "有限公司" in txt) and len(txt) < 30:
            set_text_safe(sh, company)
            changes.append(("封面公司", txt[:20], company))
        elif period and re.match(r"^\d{4}年\d{1,2}月\d{1,2}日$", txt):
            set_text_safe(sh, period.replace(" ～ ", " - "))
            changes.append(("封面日期", txt, period))

    # 2) 数据页：按页标题里的关键词，替换该页中的纯数字/百分比文本
    #    只替换"看起来是数值"的短文本，不动说明性长文本
    # 只匹配带小数点或百分号的数值，且长度>2；排除纯整数（章节序号 01/02/11 等）
    num_re = re.compile(r"^\s*\d[\d,]*\.\d+\s*%?\s*$|^\s*\d[\d,]*\s*%\s*$")
    kw_map = [
        ("可用性", ["availability"]), ("成功率", ["availability"]),
        ("性能", ["cpu", "mem", "launch", "flr"]),
        ("网络", ["dns", "connect", "ssl", "first_packet", "response"]),
    ]
    for slide in prs.slides:
        all_text = " ".join(sh.text_frame.text for sh in flat(slide) if sh.has_text_frame)
        keys = None
        for kw, ks in kw_map:
            if kw in all_text:
                keys = ks
                break
        if not keys:
            continue
        for sh in flat(slide):
            if not sh.has_text_frame:
                continue
            txt = sh.text_frame.text.strip()
            if not num_re.match(txt):
                continue
            # 按槽顺序填：可用性页第一个数=availability，性能页依次 cpu/mem/launch/flr ...
            for k in keys:
                if k in metrics and metrics[k] is not None:
                    new = fmt_metric(metrics[k], 2 if k in ("availability", "cpu", "flr") else 1)
                    set_text_safe(sh, new)
                    changes.append(("数据槽", txt, new))
                    keys = [x for x in keys if x != k]  # 每个指标只填一次
                    break
            if not keys:
                break
    return changes, metrics


def add_page_number(slide, prs, accent):
    """新增页统一加页脚页码框（name=page-number），供 verify 识别"""
    n = len(prs.slides._sldIdLst)
    tb = slide.shapes.add_textbox(
        Emu(prs.slide_width - 457200), Emu(prs.slide_height - 320000),
        Emu(365760), Emu(200000))
    tb.name = "page-number"
    r = tb.text_frame.paragraphs[0].add_run()
    r.text = f"{n:02d}"
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x76, 0x7D, 0x85)


def template_accent(prs):
    """从模板正文页标题提取强调色与字号，供新增页复用"""
    for s in prs.slides:
        for sh in flat(s):
            if not sh.has_text_frame:
                continue
            for p in sh.text_frame.paragraphs:
                for r in p.runs:
                    if r.text.strip() and r.font.size and r.font.size.pt >= 16:
                        try:
                            col = r.font.color.rgb
                        except Exception:
                            col = RGBColor(0x1F, 0x4E, 0x79)
                        return col, r.font.size.pt
    return RGBColor(0x1F, 0x4E, 0x79), 20.0


def append_data_pages(prs, data, accent, title_pt):
    """模式 B：模板无数值槽时，按模板强调色新建数据页（可用性/性能/网络）"""
    from pptx.enum.shapes import MSO_SHAPE
    m = numeric_metrics(data)
    if not m:
        return 0
    def page(title, rows):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        tb = s.shapes.add_textbox(Emu(457200), Emu(365760),
                                  Emu(prs.slide_width - 914400), Emu(457200))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = title
        r.font.size = Pt(title_pt); r.font.bold = True; r.font.color.rgb = accent
        y = 914400
        for label, val in rows:
            if val is None:
                continue
            box = s.shapes.add_textbox(Emu(457200), Emu(y), Emu(prs.slide_width - 914400), Emu(320000))
            rr = box.text_frame.paragraphs[0].add_run()
            rr.text = f"{label}：{val}"
            rr.font.size = Pt(13); rr.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
            y += 330000
        add_page_number(s, prs, accent)
        return s
    av = m.get("availability")
    page("本期任务可用性", [
        ("加权可用性", f"{fmt_metric(av,2)}%" if av is not None else None),
        ("探测点次", m.get("points")), ("成功", m.get("succ")),
        ("失败", m.get("fail")), ("超时", m.get("timeout")),
    ])
    page("本期应用性能（全周期均值）", [
        ("启动耗时", f"{fmt_metric(m['launch'],1)} ms" if m.get("launch") else None),
        ("CPU 占用", f"{fmt_metric(m['cpu'],2)}%" if m.get("cpu") else None),
        ("内存占用", f"{fmt_metric(m['mem'],1)} MB" if m.get("mem") else None),
        ("丢帧率", f"{fmt_metric(m['flr'],2)}%" if m.get("flr") else None),
    ])
    page("本期网络性能（全周期均值）", [
        ("DNS 解析", f"{fmt_metric(m['dns'],1)} ms" if m.get("dns") else None),
        ("TCP 建连", f"{fmt_metric(m['connect'],1)} ms" if m.get("connect") else None),
        ("SSL 握手", f"{fmt_metric(m['ssl'],1)} ms" if m.get("ssl") else None),
        ("首包时间", f"{fmt_metric(m['first_packet'],1)} ms" if m.get("first_packet") else None),
        ("响应时间", f"{fmt_metric(m['response'],1)} ms" if m.get("response") else None),
    ])
    return 3


def append_failure_pages(prs, data, template_style_slide=None):
    """若采集数据有失败分析，追加失败分类汇总+逐类分析页（用模板正文页背景/配色）"""
    fa = data.get("failure_analysis")
    if not fa or not fa.get("types"):
        return 0
    # 复制一个正文页的背景色（取模板中间页）
    bg_rgb = None
    if template_style_slide is not None and template_style_slide.background.fill.type is not None:
        try:
            bg_rgb = template_style_slide.background.fill.fore_color.rgb
        except Exception:
            pass
    from pptx.enum.shapes import MSO_SHAPE
    accent_override, _ = template_accent(prs)
    def add_page(title_text, lines):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        if bg_rgb:
            s.background.fill.solid()
            s.background.fill.fore_color.rgb = bg_rgb
        else:
            s.background.fill.solid()
            s.background.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        tb = s.shapes.add_textbox(Emu(457200), Emu(365760), Emu(prs.slide_width - 914400), Emu(457200))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = title_text
        r.font.size = Pt(20); r.font.bold = True
        r.font.color.rgb = accent_override
        tb2 = s.shapes.add_textbox(Emu(457200), Emu(914400), Emu(prs.slide_width - 914400), Emu(prs.slide_height - 1200000))
        for i, line in enumerate(lines):
            p = tb2.text_frame.paragraphs[0] if i == 0 else tb2.text_frame.add_paragraph()
            rr = p.add_run(); rr.text = line; rr.font.size = Pt(11)
            rr.font.color.rgb = RGBColor(0x3B, 0x40, 0x46)
        add_page_number(s, prs, accent_override)
        return s
    add_page("失败单样本分析：分类汇总", [
        f"失败样本 {fa.get('total_failed', 0)} 个，分 {len(fa['types'])} 类",
        *[f"{t.get('type')} ×{t.get('count')}：{t.get('root_cause')}" for t in fa["types"]],
    ])
    lines = []
    for t in fa["types"]:
        lines.append(f"【{t.get('type')}】")
        lines.append(t.get("analysis", ""))
    add_page("失败逐类分析：根因与证据", lines[:14])
    return 2


def cmd_build(args):
    # 1) 复制模板（绝不原地改）
    shutil.copy2(args.template, args.out)
    prs = Presentation(args.out)
    log(f"模板 {len(prs.slides._sldIdLst)} 页 -> {args.out}")

    # 2) 读数据（agent_data.json 或 summary.json）
    with open(args.summary, encoding="utf-8") as f:
        data = json.load(f)
    # 若是 agent_data 格式，先归一（不落盘，内存转换）
    from normalize_data import is_agent_data, normalize
    if is_agent_data(data):
        data = normalize(data)

    # 3) 填充文本槽（含封面日期）
    rng = data.get("range", {}) or {}
    period = rng.get("begin", "") + " ～ " + rng.get("end", "") if rng.get("begin") else None
    changes, metrics = fill_template(prs, data, args.title, args.company, period)
    log(f"填充 {len(changes)} 处文本槽，核心指标：{ {k: round(v,2) if isinstance(v,float) else v for k,v in metrics.items()} }")

    # 3b) 模板无数值数据槽时，按模板视觉追加数据页
    accent, title_pt = template_accent(prs)
    data_slots = [c for c in changes if c[0] == "数据槽"]
    added_data = 0
    if len(data_slots) < 3:
        added_data = append_data_pages(prs, data, accent, title_pt)
        log(f"模板无数值槽，按模板视觉追加 {added_data} 页数据页")

    # 4) 追加失败分析页
    added = append_failure_pages(prs, data, prs.slides[min(2, len(prs.slides._sldIdLst)-1)])
    if added:
        log(f"追加 {added} 页失败分析")

    prs.save(args.out)
    print(f"\n完成：{args.out}（{len(prs.slides._sldIdLst)} 页）")
    print("\n替换记录：")
    for kind, old, new in changes[:30]:
        print(f"  [{kind}] {old!r} -> {new!r}")
    if len(changes) > 30:
        print(f"  ... 共 {len(changes)} 处")
    if added:
        print(f"  追加失败分析 {added} 页")
    return args.out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--template", required=True, help="用户给定的报告模板 PPTX")
    ap.add_argument("--summary", required=True, help="采集数据（agent_data.json 或 summary.json）")
    ap.add_argument("--title", default="", help="封面标题（可选，替换模板标题）")
    ap.add_argument("--company", default="", help="公司名（可选，替换模板公司名）")
    ap.add_argument("--out", required=True, help="输出 PPTX 路径")
    args = ap.parse_args()
    cmd_build(args)


if __name__ == "__main__":
    main()
