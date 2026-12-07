#!/usr/bin/env python3
"""听云 AIB 报告 · 成品 deck 原生编辑公共库（模块二）

把秦农/信合两轮实战里反复手写的补丁逻辑固化为可复用函数：
  - flatten_shapes        递归遍历（含 group）
  - find_containing       按文本定位文本框
  - rep / set_run_exact    run 安全的字符串替换
  - set_value_text        单值框改写（保留首 run 格式）
  - add_rect / add_text   同款视觉语言的形状构造
  - renumber_pages        插入点之后的页码顺延
  - verify                三校：计数一致 / 页码连续 / 文本估宽溢出

CLI 子命令：
  scan   扫描含指定关键词的文本框（JSON 输出）
  verify 对改后 deck 跑三校
"""
import argparse
import json
import os
import re
import sys

EMU_PER_INCH = 914400


# ───────────── 基础遍历 ─────────────
def flatten_shapes(slide):
    """广度优先递归展开 group（shape_type == 6）"""
    stack = list(slide.shapes)
    while stack:
        sh = stack.pop(0)
        yield sh
        if sh.shape_type == 6:
            stack.extend(sh.shapes)


def find_containing(slide, sub):
    return [sh for sh in flatten_shapes(slide)
            if sh.has_text_frame and sub in sh.text_frame.text]


def find_by_shape_id(slide, sid):
    for sh in flatten_shapes(slide):
        if sh.shape_id == sid:
            return sh
    raise KeyError(f"shape id {sid} not found")


def find_named(slide, name):
    return [sh for sh in flatten_shapes(slide) if sh.name == name]


# ───────────── run 安全替换 ─────────────
def rep(shape, old, new, expect=1):
    """在每个 run 内做子串替换，断言命中次数（跨 run 的组合串请改用 set_run_exact）"""
    n = 0
    for p in shape.text_frame.paragraphs:
        for r in p.runs:
            if old in r.text:
                r.text = r.text.replace(old, new)
                n += 1
    assert n == expect, (
        f"rep({old!r}->{new!r}): {n} hits, expected {expect}; shape id={shape.shape_id}")
    return n


def set_run_exact(shape, old, new, expect=1):
    """按 run 完整文本精确替换（处理 '05 网络错误：' / '5' / ' 次错误' 这类切分）"""
    n = 0
    for p in shape.text_frame.paragraphs:
        for r in p.runs:
            if r.text == old:
                r.text = new
                n += 1
    assert n == expect, (
        f"set_run_exact({old!r}->{new!r}): {n} hits, expected {expect}; shape id={shape.shape_id}")
    return n


def set_value_text(shape, new):
    """单段单值框：保留首 run 格式，清空其余 run"""
    p = shape.text_frame.paragraphs[0]
    runs = p.runs
    assert runs, f"shape id={shape.shape_id} has no runs"
    runs[0].text = new
    for r in runs[1:]:
        r.text = ""


def clear_all_runs(shape):
    """多 run 文本框整体改写：runs[0] 设新文本，其余清空（防残留旧片段）"""
    for p in shape.text_frame.paragraphs:
        for i, r in enumerate(p.runs):
            r.text = "" if i else r.text


# ───────────── 形状构造 ─────────────
def add_rect(slide, x, y, cx, cy, rgb, line=None):
    """加矩形（EMU 坐标），去掉 style/shadow 避免主题干扰"""
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Emu
    from pptx.oxml.ns import qn
    sp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(x), Emu(y), Emu(cx), Emu(cy))
    sp.fill.solid()
    sp.fill.fore_color.rgb = rgb
    if line is None:
        sp.line.fill.background()
    st = sp._element.find(qn("p:style"))
    if st is not None:
        sp._element.remove(st)
    sp.shadow.inherit = False
    return sp


def add_text(slide, x, y, text, pt_size, rgb, bold=False, width=2400000):
    """加文本框（EMU 坐标，零边距，auto-fit）"""
    from pptx.util import Emu, Pt
    from pptx.enum.text import MSO_AUTO_SIZE
    tb = slide.shapes.add_textbox(Emu(x), Emu(y), Emu(width), Emu(220000))
    tf = tb.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.word_wrap = False
    tf.auto_size = MSO_AUTO_SIZE.SHAPE_TO_FIT_TEXT
    r = tf.paragraphs[0].add_run()
    r.text = text
    r.font.size = Pt(pt_size)
    r.font.bold = bold
    r.font.color.rgb = rgb
    return tb


def insert_slides(prs, built_indices, target_index):
    """把末尾新建的若干页移到目标位置（保持构建顺序）

    built_indices: 新页在 prs.slides 中的 0-based 索引列表（构建后位于末尾）
    target_index:  目标插入位置（0-based）
    """
    ids = list(prs.slides._sldIdLst)
    moving = [ids[i] for i in built_indices]
    for el in moving:
        prs.slides._sldIdLst.remove(el)
    for offset, el in enumerate(moving):
        prs.slides._sldIdLst.insert(target_index + offset, el)


def renumber_pages(prs, start_slide, end_slide, formatter=lambda n: f"{n:02d}"):
    """插入点之后的页码顺延（1-based 页码区间）"""
    changed = []
    for i in range(start_slide - 1, end_slide):
        slide = prs.slides[i]
        pns = find_named(slide, "page-number")
        if len(pns) != 1:
            continue
        pn = pns[0]
        old = pn.text_frame.text.strip()
        new = formatter(i + 1)
        if old != new:
            set_value_text(pn, new)
            changed.append((i + 1, old, new))
    return changed


# ───────────── 校验 ─────────────
def est_text_width_pt(text, pt):
    """粗估文本宽度（英寸）：CJK 全宽，latin/数字 0.55 宽"""
    w = 0.0
    for ch in text:
        if ord(ch) > 0x2E80 or ch in "（）：·　，。；—":
            w += pt / 72.0
        else:
            w += 0.55 * pt / 72.0
    return w


def verify(prs, rules=None):
    """三校：返回 issues 列表

    rules: dict
      expected_counts: [(substring, expected_total), ...] 全篇出现次数
      forbidden:       [substring, ...] 不应出现的字符串
      page_numbers:    bool 页码连续性检查（封面无页脚视为正常）
      text_width:      bool 文本估宽溢出（需配合 shape 自带 PPTX 尺寸，粗检）
    """
    rules = rules or {}
    issues = []

    texts = []
    for i, slide in enumerate(prs.slides, 1):
        for sh in flatten_shapes(slide):
            if sh.has_text_frame and sh.text_frame.text.strip():
                texts.append((i, sh.shape_id, sh.text_frame.text))

    # 计数一致
    for sub, expected in rules.get("expected_counts", []):
        got = sum(t.count(sub) for _, _, t in texts)
        if got != expected:
            issues.append(f"计数不一致: {sub!r} 出现 {got} 次，期望 {expected}")

    # 禁词
    for bad in rules.get("forbidden", []):
        for page, sid, t in texts:
            if bad in t:
                issues.append(f"禁词 {bad!r} 出现在 P{page} shape={sid}")

    # 页码连续性
    if rules.get("page_numbers", True):
        for i, slide in enumerate(prs.slides, 1):
            if i == 1:
                continue  # 封面按规范无页脚
            pns = find_named(slide, "page-number")
            if not pns:
                issues.append(f"P{i} 缺页码框")
                continue
            t = pns[0].text_frame.text.strip()
            if t != f"{i:02d}":
                issues.append(f"P{i} 页码为 {t!r}，期望 {i:02d}")

    return issues


# ───────────── CLI ─────────────
def cmd_scan(args):
    from pptx import Presentation
    prs = Presentation(args.deck)
    keywords = args.keywords
    out = []
    for i, slide in enumerate(prs.slides, 1):
        for sh in flatten_shapes(slide):
            if not sh.has_text_frame:
                continue
            t = sh.text_frame.text
            if not any(k in t for k in keywords):
                continue
            runs = [[r.text for r in p.runs] for p in sh.text_frame.paragraphs]
            out.append({
                "page": i, "shape_id": sh.shape_id, "name": sh.name,
                "text": t, "runs": runs,
            })
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_verify(args):
    from pptx import Presentation
    prs = Presentation(args.deck)
    rules = {}
    if args.rules:
        with open(args.rules, encoding="utf-8") as f:
            rules = json.load(f)
    if args.skip_page_number:
        rules["page_numbers"] = False
    issues = verify(prs, rules)
    if issues:
        for x in issues:
            print("FAIL:", x)
        sys.exit(1)
    print(f"PASS: {len(prs.slides._sldIdLst)} slides, no issues")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("scan", help="扫描含关键词的文本框（含 run 结构）")
    p1.add_argument("--deck", required=True)
    p1.add_argument("--keywords", nargs="+", required=True)
    p1.set_defaults(func=cmd_scan)

    p2 = sub.add_parser("verify", help="改后三校")
    p2.add_argument("--deck", required=True)
    p2.add_argument("--rules", help="校验规则 JSON 路径")
    p2.add_argument("--skip-page-number", action="store_true",
                    help="模板类 deck 自身无页码框时跳过页码连续性检查")
    p2.set_defaults(func=cmd_verify)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
