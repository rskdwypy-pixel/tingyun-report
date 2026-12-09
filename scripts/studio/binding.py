# -*- coding: utf-8 -*-
"""PowerPoint 语义绑定：文本、表格、原生图表与嵌入工作簿同步更新。"""
import argparse
import copy
import os
import sys

from pptx import Presentation
from pptx.chart.data import CategoryChartData

from .common import deep_get, fmt_value, load_data, num, save_json, sha256_file


def lookup(data, ref):
    """支持普通 a.b.c，也支持 metrics 下含点的 metric_id。"""
    if ref in (None, ""):
        return data
    parts = str(ref).split(".")
    cur = data
    idx = 0
    while idx < len(parts):
        if isinstance(cur, list) and parts[idx].isdigit():
            i = int(parts[idx])
            if not 0 <= i < len(cur):
                return None
            cur = cur[i]
            idx += 1
            continue
        if not isinstance(cur, dict):
            return None
        found = False
        for end in range(len(parts), idx, -1):
            key = ".".join(parts[idx:end])
            if key in cur:
                cur = cur[key]
                idx = end
                found = True
                break
        if not found:
            return None
    return cur


def iter_shapes(shapes):
    for shape in shapes:
        yield shape
        try:
            if shape.shape_type == 6:
                yield from iter_shapes(shape.shapes)
        except Exception:
            pass


def find_shape(slide, selector):
    for shape in iter_shapes(slide.shapes):
        if str(selector) in {shape.name, str(shape.shape_id)}:
            return shape
    raise KeyError(f"找不到形状 {selector}")


def set_text_preserve(shape, text):
    tf = shape.text_frame
    first = None
    for p in tf.paragraphs:
        for run in p.runs:
            if first is None:
                first = run
            run.text = ""
    if first is None:
        p = tf.paragraphs[0]
        first = p.add_run()
    first.text = str(text)


def cell_text(cell):
    return cell.text


def set_cell_preserve(cell, text):
    tf = cell.text_frame
    first = None
    for p in tf.paragraphs:
        for run in p.runs:
            if first is None:
                first = run
            run.text = ""
    if first is None:
        first = tf.paragraphs[0].add_run()
    first.text = str(text)


def resolve_value(slot, data):
    if "literal" in slot:
        return slot["literal"], "literal"
    ref = slot.get("value")
    value = lookup(data, ref)
    if isinstance(value, dict) and "value" in value:
        value = value.get("value")
    return value, ref


class BindingEngine:
    def __init__(self, template, data, slots):
        self.template = os.path.abspath(template)
        self.prs = Presentation(template)
        self.data = data
        self.slots = slots
        self.records = []
        self.errors = []

    def _record(self, slot, status, **kwargs):
        rec = {"slot_id": slot.get("id") or slot.get("name") or "unnamed",
               "type": slot.get("type"), "slide": slot.get("slide"),
               "shape": slot.get("shape"), "status": status}
        rec.update(kwargs)
        self.records.append(rec)
        if status == "error":
            self.errors.append(rec)

    def _slide(self, slot):
        n = int(slot.get("slide") or 0)
        if not 1 <= n <= len(self.prs.slides):
            raise IndexError(f"页码 {n} 超出 1..{len(self.prs.slides)}")
        return self.prs.slides[n - 1]

    def apply_slot(self, slot, dry_run=False):
        try:
            slide = self._slide(slot)
            shape = find_shape(slide, slot.get("shape"))
            typ = slot.get("type")
            if typ == "text":
                value, source = resolve_value(slot, self.data)
                if value is None and not slot.get("optional", False):
                    raise ValueError(f"数据引用为空: {source}")
                new = fmt_value(value, slot.get("format", ""))
                old = shape.text
                if not dry_run:
                    set_text_preserve(shape, new)
                self._record(slot, "bound", source=source, old=old, new=new)
            elif typ == "table":
                if not shape.has_table:
                    raise TypeError("目标形状不是表格")
                changes = []
                for c in slot.get("cells") or []:
                    row, col = int(c["row"]) - 1, int(c["col"]) - 1
                    cell = shape.table.cell(row, col)
                    value, source = resolve_value(c, self.data)
                    if value is None and not c.get("optional", slot.get("optional", False)):
                        raise ValueError(f"数据引用为空: {source}")
                    new = fmt_value(value, c.get("format", slot.get("format", "")))
                    old = cell_text(cell)
                    if not dry_run:
                        set_cell_preserve(cell, new)
                    changes.append({"row": row + 1, "col": col + 1, "source": source,
                                    "old": old, "new": new})
                self._record(slot, "bound", cells=changes)
            elif typ == "chart":
                if not shape.has_chart:
                    raise TypeError("目标形状不是图表")
                ref = slot.get("data")
                spec = lookup(self.data, ref)
                if not isinstance(spec, dict):
                    raise ValueError(f"图表数据不存在: {ref}")
                categories = spec.get("categories") or []
                series = spec.get("series") or []
                if not categories or not series:
                    raise ValueError("图表需要 categories 与 series")
                cd = CategoryChartData()
                cd.categories = [str(x) for x in categories]
                for s in series:
                    values = s.get("values") or []
                    if len(values) != len(categories):
                        raise ValueError(f"系列 {s.get('name')} 与分类数量不一致")
                    if any(v is None for v in values) and not slot.get("null_to_zero", False):
                        raise ValueError("图表含空值；如确认补零，请显式设置 null_to_zero=true")
                    cd.add_series(str(s.get("name") or "系列"),
                                  [num(v) for v in values])
                if not dry_run:
                    # replace_data 同时更新 chart XML 与嵌入工作簿。
                    shape.chart.replace_data(cd)
                self._record(slot, "bound", source=ref,
                             categories=len(categories), series=len(series),
                             null_to_zero=bool(slot.get("null_to_zero", False)),
                             expected={"categories": [str(x) for x in categories],
                                       "series": [{"name": str(s.get("name") or "系列"),
                                                   "values": [num(v) for v in s.get("values") or []]}
                                                  for s in series]})
            else:
                raise ValueError("不支持的 slot type: " + str(typ))
        except Exception as exc:
            self._record(slot, "error", message=str(exc))

    def run(self, out="", dry_run=False, strict=True, report_path=""):
        for slot in self.slots:
            self.apply_slot(slot, dry_run=dry_run)
        if strict and self.errors:
            raise RuntimeError("语义绑定失败：" + "; ".join(
                f"{r['slot_id']}: {r.get('message')}" for r in self.errors))
        if out and not dry_run:
            if os.path.abspath(out) == self.template:
                raise ValueError("输出路径必须不同于模板原件")
            os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
            self.prs.save(out)
        report = {
            "schema_version": "studio.binding-report.v1",
            "template": self.template, "template_sha256": sha256_file(self.template),
            "output": os.path.abspath(out) if out and not dry_run else "",
            "dry_run": dry_run, "strict": strict,
            "slot_count": len(self.slots), "error_count": len(self.errors),
            "records": self.records,
        }
        if report_path:
            save_json(report, report_path)
        return report


def bind_template(template, spec, data, out="", dry_run=False, strict=True, report_path=""):
    if isinstance(spec, str):
        spec = load_data(spec)
    if isinstance(data, str):
        data = load_data(data)
    engine = BindingEngine(template, data, spec.get("slots") or [])
    return engine.run(out=out, dry_run=dry_run, strict=strict, report_path=report_path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="听云报告 Studio · 语义模板绑定")
    ap.add_argument("--template", required=True)
    ap.add_argument("--spec", required=True, help="含 slots 的 JSON/YAML")
    ap.add_argument("--data", required=True, help="指标与图表数据 JSON")
    ap.add_argument("--out", default="")
    ap.add_argument("--report", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args(argv)
    report = bind_template(args.template, args.spec, args.data, out=args.out,
                           dry_run=args.dry_run, strict=not args.allow_partial,
                           report_path=args.report)
    print(f"slots={report['slot_count']} errors={report['error_count']} dry_run={report['dry_run']}")
    if args.out and not args.dry_run:
        print("output:", args.out)
    if args.report:
        print("report:", args.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
