# -*- coding: utf-8 -*-
"""PowerPoint 原生组件：文本、表格、图表、证据与状态页。"""
import os

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Emu, Pt

DEFAULT_THEME = {
    "name": "tingyun-blue", "canvas": [1280, 720],
    "colors": {"primary": "#123A6B", "accent": "#2F6FB2", "dark": "#18324B",
               "light": "#F2F6FA", "pale": "#F8FAFC", "line": "#D7E0EA",
               "text": "#263442", "muted": "#6C7A89", "good": "#1E8449",
               "bad": "#C0392B", "warn": "#B9770E", "white": "#FFFFFF"},
    "fonts": {"title": "Microsoft YaHei", "body": "Microsoft YaHei", "number": "Arial"},
    "background_image": "", "logo": "",
}

CHART_TYPES = {
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "stacked": XL_CHART_TYPE.COLUMN_STACKED,
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "bar": XL_CHART_TYPE.BAR_CLUSTERED,
}


def rgb(value, fallback="#000000"):
    s = str(value or fallback).lstrip("#")
    if len(s) != 6:
        s = fallback.lstrip("#")
    return RGBColor.from_string(s.upper())


class NativeDeck:
    def __init__(self, theme=None, title="", org="北京基调听云网络股份有限公司", cycle=""):
        self.theme = dict(DEFAULT_THEME)
        if theme:
            for k, v in theme.items():
                if isinstance(v, dict) and k in self.theme:
                    self.theme[k] = {**self.theme[k], **v}
                else:
                    self.theme[k] = v
        self.title_text = title
        self.org = org
        self.cycle = cycle
        self.prs = Presentation()
        canvas = self.theme.get("canvas") or [1280, 720]
        self.prs.slide_width = Emu(int(canvas[0] * 9525))
        self.prs.slide_height = Emu(int(canvas[1] * 9525))
        self.blank = self.prs.slide_layouts[6]
        self.provenance = []

    @property
    def c(self):
        return self.theme["colors"]

    def x(self, value):
        return Emu(int(self.prs.slide_width * value / 1280))

    def y(self, value):
        return Emu(int(self.prs.slide_height * value / 720))

    def _new_slide(self, bg=None):
        slide = self.prs.slides.add_slide(self.blank)
        rect = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, self.prs.slide_width, self.prs.slide_height)
        rect.fill.solid()
        rect.fill.fore_color.rgb = rgb(bg or self.c.get("white", "#FFFFFF"))
        rect.line.fill.background()
        # 背景矩形沉到最底层
        sp = rect._element
        sp.getparent().remove(sp)
        slide.shapes._spTree.insert(2, sp)
        return slide

    def text(self, slide, x, y, w, h, text, size=12, color=None, bold=False,
             align=PP_ALIGN.LEFT, font=None, name=""):
        box = slide.shapes.add_textbox(self.x(x), self.y(y), self.x(w), self.y(h))
        if name:
            box.name = name
        tf = box.text_frame
        tf.clear()
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Emu(0)
        tf.margin_top = tf.margin_bottom = Emu(0)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = align
        run = p.add_run()
        run.text = str(text)
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.name = font or self.theme["fonts"]["body"]
        run.font.color.rgb = rgb(color or self.c["text"])
        return box

    def rect(self, slide, x, y, w, h, fill, line=None, radius=False):
        typ = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
        shape = slide.shapes.add_shape(typ, self.x(x), self.y(y), self.x(w), self.y(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = rgb(fill)
        if line:
            shape.line.color.rgb = rgb(line)
            shape.line.width = Pt(0.7)
        else:
            shape.line.fill.background()
        return shape

    def footer(self, slide, source=""):
        n = len(self.prs.slides)
        if self.cycle:
            self.text(slide, 54, 688, 780, 18, "数据周期：" + self.cycle, 8.5, self.c["muted"])
        if source:
            self.text(slide, 54, 664, 1080, 18, "来源：" + source[:170], 7.5, self.c["muted"], name="metric-source")
            self.provenance.append({"slide": n, "source": source})
        self.text(slide, 1180, 684, 48, 20, f"{n:02d}", 9, self.c["muted"], align=PP_ALIGN.RIGHT,
                  name="page-number")

    def cover(self, title, subtitle=""):
        slide = self._new_slide(self.c["primary"])
        bg = self.theme.get("background_image")
        if bg and os.path.isfile(bg):
            slide.shapes.add_picture(bg, 0, 0, self.prs.slide_width, self.prs.slide_height)
        self.text(slide, 86, 252, 1080, 110, title, 32, self.c["white"], True,
                  font=self.theme["fonts"]["title"], name="cover-title")
        if subtitle:
            self.text(slide, 88, 374, 1000, 42, subtitle, 14, self.c["white"])
        self.text(slide, 88, 628, 850, 28, self.org, 11, self.c["white"])
        self.text(slide, 830, 620, 390, 42, self.cycle, 9.5, self.c["white"], align=PP_ALIGN.RIGHT)
        return slide

    def section(self, number, title, subtitle=""):
        slide = self._new_slide(self.c["pale"])
        self.text(slide, 74, 140, 180, 100, str(number), 54, self.c["accent"], True,
                  font=self.theme["fonts"]["number"])
        self.text(slide, 76, 262, 1000, 76, title, 30, self.c["dark"], True,
                  font=self.theme["fonts"]["title"])
        if subtitle:
            self.text(slide, 78, 354, 1000, 70, subtitle, 14, self.c["muted"])
        self.footer(slide)
        return slide

    def content(self, title, source=""):
        slide = self._new_slide()
        self.rect(slide, 52, 48, 6, 44, self.c["accent"])
        self.text(slide, 74, 42, 1130, 58, title, 23, self.c["dark"], True,
                  font=self.theme["fonts"]["title"], name="slide-title")
        self.footer(slide, source)
        return slide

    def kpi_slide(self, title, kpis, findings=None, source=""):
        slide = self.content(title, source)
        n = max(1, len(kpis))
        gap = 16
        width = (1176 - gap * (n - 1)) / n
        for i, kpi in enumerate(kpis[:4]):
            x = 52 + i * (width + gap)
            self.rect(slide, x, 124, width, 130, self.c["light"], self.c["line"], True)
            self.text(slide, x + 20, 142, width - 40, 24, kpi.get("label", ""), 11, self.c["muted"])
            self.text(slide, x + 20, 176, width - 40, 48, kpi.get("value", "—"), 27,
                      kpi.get("color") or self.c["dark"], True, font=self.theme["fonts"]["number"],
                      name=kpi.get("slot", ""))
            self.text(slide, x + 20, 224, width - 40, 20, kpi.get("sub", ""), 9, self.c["muted"])
        if findings:
            self.text(slide, 54, 284, 600, 30, "关键发现", 15, self.c["dark"], True)
            y = 326
            for i, item in enumerate(findings[:4], 1):
                if isinstance(item, (tuple, list)):
                    heading, body = item[0], item[1]
                else:
                    heading, body = str(item), ""
                self.rect(slide, 54, y, 1170, 66, self.c["pale"], self.c["line"])
                self.text(slide, 72, y + 12, 42, 30, f"{i:02d}", 13, self.c["accent"], True)
                self.text(slide, 124, y + 8, 1030, 24, heading, 12.5, self.c["dark"], True)
                self.text(slide, 124, y + 34, 1050, 22, body[:120], 10, self.c["text"])
                y += 76
        return slide

    def chart_slide(self, title, chart_spec, kind="column", unit="", source="", note=""):
        slide = self.content(title, source)
        categories = [str(x) for x in chart_spec.get("categories") or []]
        series = chart_spec.get("series") or []
        if not categories or not series:
            self.text(slide, 86, 180, 1100, 60, "本期无可用图表数据", 20, self.c["muted"])
            self.text(slide, 86, 252, 1080, 50, "状态与原因见指标清单，不以 0 代替缺失数据。", 12, self.c["muted"])
            return slide
        cd = CategoryChartData()
        cd.categories = categories
        for s in series:
            raw_values = s.get("values") or []
            if any(v is None for v in raw_values):
                raise ValueError("图表含空值；请先按指标状态清理，禁止静默补零")
            values = [float(v) for v in raw_values]
            if len(values) != len(categories):
                raise ValueError("图表分类与系列长度不一致")
            cd.add_series(str(s.get("name") or "系列"), values)
        frame = slide.shapes.add_chart(CHART_TYPES.get(kind, XL_CHART_TYPE.COLUMN_CLUSTERED),
                                       self.x(64), self.y(126), self.x(1148), self.y(450), cd)
        frame.name = "native-chart"
        chart = frame.chart
        chart.has_legend = len(series) > 1
        if chart.has_legend:
            chart.legend.position = XL_LEGEND_POSITION.BOTTOM
            chart.legend.include_in_layout = False
        chart.has_title = False
        try:
            chart.value_axis.has_major_gridlines = True
            chart.value_axis.tick_labels.font.size = Pt(9)
            chart.category_axis.tick_labels.font.size = Pt(9)
        except Exception:
            pass
        if unit:
            self.text(slide, 1110, 110, 100, 22, unit, 10, self.c["muted"], align=PP_ALIGN.RIGHT)
        if note:
            self.text(slide, 76, 598, 1120, 42, note, 10, self.c["muted"])
        return slide

    def table_slide(self, title, headers, rows, source="", note="", page_size=12, col_widths=None):
        rows = list(rows)
        pages = [rows[i:i + page_size] for i in range(0, len(rows), page_size)] or [[]]
        slides = []
        for pi, page_rows in enumerate(pages, 1):
            suffix = f"（{pi}/{len(pages)}）" if len(pages) > 1 else ""
            slide = self.content(title + suffix, source)
            shape = slide.shapes.add_table(len(page_rows) + 1, len(headers), self.x(54), self.y(126),
                                           self.x(1170), self.y(min(492, 44 * (len(page_rows) + 1))))
            shape.name = "native-table"
            table = shape.table
            if col_widths:
                total = sum(col_widths)
                table_width = shape.width
                for i, cw in enumerate(col_widths):
                    table.columns[i].width = Emu(int(table_width * cw / total))
            for r in range(len(page_rows) + 1):
                table.rows[r].height = self.y(36 if r else 40)
            for c, header in enumerate(headers):
                cell = table.cell(0, c)
                cell.fill.solid(); cell.fill.fore_color.rgb = rgb(self.c["primary"])
                cell.text = str(header)
                for p in cell.text_frame.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(10); run.font.bold = True
                        run.font.name = self.theme["fonts"]["body"]
                        run.font.color.rgb = rgb(self.c["white"])
            for r, row in enumerate(page_rows, 1):
                for c, value in enumerate(row):
                    cell = table.cell(r, c)
                    cell.fill.solid(); cell.fill.fore_color.rgb = rgb(self.c["pale"] if r % 2 else self.c["white"])
                    cell.text = "—" if value is None else str(value)
                    cell.margin_left = cell.margin_right = self.x(6)
                    for p in cell.text_frame.paragraphs:
                        for run in p.runs:
                            run.font.size = Pt(8.5 if len(page_rows) > 9 else 9.5)
                            run.font.name = self.theme["fonts"]["body"]
                            run.font.color.rgb = rgb(self.c["text"])
            if note:
                self.text(slide, 60, 628, 1130, 24, note, 9, self.c["muted"])
            slides.append(slide)
        return slides

    def bullets_slide(self, title, items, source="", footer_note=""):
        slide = self.content(title, source)
        y = 138
        items = list(items)[:6]
        step = min(92, 450 / max(1, len(items)))
        for i, item in enumerate(items, 1):
            if isinstance(item, (tuple, list)):
                heading, body = item[0], item[1]
            else:
                heading, body = str(item), ""
            self.text(slide, 66, y, 44, 34, f"{i:02d}", 14, self.c["accent"], True)
            self.text(slide, 122, y, 1060, 30, heading, 14, self.c["dark"], True)
            self.text(slide, 122, y + 36, 1060, 48, body[:260], 11, self.c["text"])
            y += step
        if footer_note:
            self.text(slide, 64, 628, 1140, 26, footer_note, 9, self.c["muted"])
        return slide

    def status_slide(self, title, status, message, source=""):
        slide = self.content(title, source)
        self.rect(slide, 96, 174, 1080, 280, self.c["light"], self.c["line"], True)
        self.text(slide, 130, 218, 1000, 48, status, 24, self.c["warn"], True)
        self.text(slide, 130, 292, 1000, 100, message, 14, self.c["text"])
        return slide

    def evidence_slide(self, title, issue, image_path="", source=""):
        slide = self.content(title, source)
        if image_path and os.path.isfile(image_path):
            slide.shapes.add_picture(image_path, self.x(60), self.y(132), width=self.x(360), height=self.y(430))
        else:
            self.rect(slide, 60, 132, 360, 430, self.c["pale"], self.c["line"])
            self.text(slide, 110, 310, 260, 40, "无截图 / 证据见外链", 13, self.c["muted"], align=PP_ALIGN.CENTER)
        details = [
            ("问题", issue.get("title", "")),
            ("次数", issue.get("count", 0)),
            ("任务", issue.get("task_name", "")),
            ("业务步骤", issue.get("step", "")),
            ("版本", issue.get("version") or "未标注"),
            ("归因", issue.get("root_cause") or "待确认"),
            ("状态", issue.get("status") or "待处理"),
        ]
        y = 142
        for label, value in details:
            self.text(slide, 456, y, 112, 26, label, 10, self.c["muted"])
            self.text(slide, 574, y, 630, 40, str(value)[:110], 11, self.c["text"], label in {"问题", "归因"})
            y += 52
        if issue.get("sample_url"):
            self.text(slide, 456, 526, 740, 56, "样本链接：" + issue["sample_url"], 8, self.c["accent"])
        return slide

    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.prs.save(path)
        return path
