# -*- coding: utf-8 -*-
"""交付校验：结构、越界、原生对象、绑定文本/表格/图表与嵌入工作簿。"""
import io
import json
import os
import zipfile
from collections import Counter

from lxml import etree
from openpyxl import load_workbook
from pptx import Presentation

from .binding import find_shape, iter_shapes
from .common import load_data, num, save_json

NS = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}


def _points(parent, path):
    pts = []
    for pt in parent.xpath(path, namespaces=NS):
        try:
            idx = int(pt.get("idx"))
        except Exception:
            idx = len(pts)
        val = pt.xpath("./c:v/text()", namespaces=NS)
        pts.append((idx, val[0] if val else ""))
    return [v for _, v in sorted(pts)]


def chart_spec(chart):
    root = etree.fromstring(chart.part.blob)
    series = []
    for ser in root.xpath(".//c:ser", namespaces=NS):
        name = ser.xpath("./c:tx//c:v/text()", namespaces=NS)
        values = [num(v) for v in _points(ser, "./c:val//c:pt")]
        series.append({"name": name[0] if name else "", "values": values})
    categories = []
    if series:
        first = root.xpath(".//c:ser", namespaces=NS)[0]
        categories = _points(first, "./c:cat//c:pt")
    return {"categories": categories, "series": series}


def _compare_chart(expected, actual):
    if len(expected.get("series") or []) != len(actual.get("series") or []):
        return False, "系列数量不同"
    for exp, act in zip(expected["series"], actual["series"]):
        if exp["values"] != act["values"]:
            if len(exp["values"]) != len(act["values"]) or any(
                    abs(a - b) > 1e-7 for a, b in zip(exp["values"], act["values"])):
                return False, f"系列 {exp['name']} 数值不同"
    # 分类轴在部分图表类型里可能使用数字缓存，只比较数量与文本非空。
    if expected.get("categories") and len(expected["categories"]) != len(actual.get("categories") or []):
        return False, "分类数量不同"
    return True, ""


def validate_pptx(path, binding_report_path="", out_path=""):
    path = os.path.abspath(path)
    prs = Presentation(path)
    issues = []
    counts = Counter()
    fonts = Counter()
    for si, slide in enumerate(prs.slides, 1):
        if not slide.shapes:
            issues.append({"level": "warning", "code": "EMPTY_SLIDE", "slide": si})
        for shape in iter_shapes(slide.shapes):
            counts["shapes"] += 1
            try:
                if shape.left < -prs.slide_width * 0.01 or shape.top < -prs.slide_height * 0.01 \
                        or shape.left + shape.width > prs.slide_width * 1.01 \
                        or shape.top + shape.height > prs.slide_height * 1.01:
                    issues.append({"level": "error", "code": "OUT_OF_CANVAS", "slide": si,
                                   "shape": shape.name})
            except Exception:
                pass
            try:
                if shape.has_text_frame:
                    for p in shape.text_frame.paragraphs:
                        for r in p.runs:
                            if r.font.name:
                                fonts[r.font.name] += len(r.text or "")
                if shape.has_table:
                    counts["tables"] += 1
                if shape.has_chart:
                    counts["charts"] += 1
                if shape.shape_type == 13:
                    counts["pictures"] += 1
            except Exception:
                pass
    zip_ok = True
    embedded = []
    try:
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            if bad:
                zip_ok = False
                issues.append({"level": "error", "code": "ZIP_CRC", "message": bad})
            for name in z.namelist():
                if name.startswith("ppt/embeddings/") and name.lower().endswith((".xlsx", ".xlsm")):
                    raw = z.read(name)
                    wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
                    numeric = 0
                    numeric_values = []
                    for ws in wb.worksheets:
                        for row in ws.iter_rows():
                            for c in row:
                                if isinstance(c.value, (int, float)):
                                    numeric += 1
                                    numeric_values.append(float(c.value))
                    embedded.append({"name": name, "numeric_cells": numeric, "values": numeric_values})
    except Exception as exc:
        zip_ok = False
        issues.append({"level": "error", "code": "ZIP_OPEN", "message": str(exc)})
    binding_checks = []
    if binding_report_path:
        report = load_data(binding_report_path)
        for rec in report.get("records") or []:
            if rec.get("status") != "bound":
                continue
            try:
                shape = find_shape(prs.slides[int(rec["slide"]) - 1], rec["shape"])
                if rec["type"] == "text":
                    ok = shape.text == rec.get("new")
                    binding_checks.append({"slot_id": rec["slot_id"], "type": "text", "ok": ok})
                elif rec["type"] == "table":
                    for c in rec.get("cells") or []:
                        actual = shape.table.cell(int(c["row"]) - 1, int(c["col"]) - 1).text
                        binding_checks.append({"slot_id": rec["slot_id"], "type": "table",
                                               "cell": [c["row"], c["col"]], "ok": actual == c["new"]})
                elif rec["type"] == "chart":
                    actual = chart_spec(shape.chart)
                    ok, message = _compare_chart(rec["expected"], actual)
                    flat_numeric = []
                    for wb in embedded:
                        flat_numeric.extend(wb.get("values") or [])
                    expected_values = [v for s in (rec["expected"].get("series") or []) for v in s.get("values") or []]
                    if flat_numeric:
                        missing = [v for v in expected_values if not any(abs(v - w) < 1e-7 for w in flat_numeric)]
                        if missing:
                            ok = False
                            message = (message + " 嵌入工作簿缺值:" + str(missing[:5])).strip()
                    binding_checks.append({"slot_id": rec["slot_id"], "type": "chart", "ok": ok,
                                           "message": message, "actual": actual})
            except Exception as exc:
                binding_checks.append({"slot_id": rec["slot_id"], "ok": False, "message": str(exc)})
        for check in binding_checks:
            if not check.get("ok"):
                issues.append({"level": "error", "code": "BINDING_MISMATCH", **check})
    result = {
        "schema_version": "studio.delivery-validation.v1", "pptx": path,
        "slides": len(prs.slides), "canvas": [round(prs.slide_width / 9525), round(prs.slide_height / 9525)],
        "counts": dict(counts), "fonts": fonts.most_common(10), "zip_ok": zip_ok,
        "embedded_workbooks": embedded, "binding_checks": binding_checks,
        "issues": issues, "visual_status": "not_rendered",
        "passed": not any(i.get("level") == "error" for i in issues),
    }
    if out_path:
        save_json(result, out_path)
    return result
