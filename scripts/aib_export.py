#!/usr/bin/env python3
"""听云 AIB 报告 · 采集数据双产物导出

采集完成后导出的两份产物：
  1. Excel（用户可读）：多 sheet 工作簿
  2. Agent 数据（JSON）：给后续出报告的 agent 使用的结构化数据

用法：
  python3 aib_export.py --summary <summary.json> [--uids <uids.json>]
      --begin 2026-12-05 --end 2026-12-07 \
      --excel <out.xlsx> --agent-data <agent_data.json>

也可作为库：`from aib_export import export_all(summary, uids, begin, end, excel, agent_data)`
"""
import argparse
import json
import os
import sys
from datetime import datetime

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    sys.exit("[FATAL] 需要 openpyxl：pip install openpyxl")


def log(msg):
    print(f"[aib_export] {msg}", file=sys.stderr)


def _num(v, default=0.0):
    try:
        return float(v)
    except (ValueError, TypeError):
        return default


def load_json(path):
    if not path or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ───────────── 样式 ─────────────
BRAND = "E42028"
HEADER_FILL = PatternFill("solid", fgColor=BRAND)
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(bold=True, size=14, color="7A1116")
GREEN_FILL = PatternFill("solid", fgColor="E8F5E9")
YELLOW_FILL = PatternFill("solid", fgColor="FFF8E1")
RED_FILL = PatternFill("solid", fgColor="FFEBEE")
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def style_header(ws, row=1, ncols=None):
    ncols = ncols or ws.max_column
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[row].height = 24


def autosize(ws, maxw=48):
    for col in ws.columns:
        letter = get_column_letter(col[0].column)
        width = 0
        for cell in col:
            v = str(cell.value or "")
            # 中文按 2 字宽估算
            w = sum(2 if ord(ch) > 127 else 1 for ch in v)
            width = max(width, w)
        ws.column_dimensions[letter].width = min(max(width + 2, 10), maxw)


def freeze(ws, cell="A2"):
    ws.freeze_panes = cell


# ───────────── Excel ─────────────
def build_excel(summary, uids, begin, end, path, failure=None):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    tasks = summary.get("tasks", [])
    steps = summary.get("steps", [])

    # Sheet 1: 说明
    ws = wb.create_sheet("报告说明")
    ws["A1"] = "听云 AIB 平台数据采集结果"
    ws["A1"].font = TITLE_FONT
    info = [
        ("查询周期", f"{begin} ～ {end}"),
        ("生成时间", summary.get("generatedAt", "")),
        ("任务数", len(tasks)),
        ("步骤数", len(steps)),
        ("单样本数", (uids or {}).get("total_samples", 0)),
        ("可用性口径", "加权可用性 = Σ成功点次 / Σ总点次（主口径）"),
        ("数据层级", "任务总览 → 分时段明细 → 步骤明细 → 单样本清单（可按 uid 下钻）"),
    ]
    r = 3
    for k, v in info:
        ws.cell(row=r, column=1, value=k).font = Font(bold=True)
        ws.cell(row=r, column=2, value=v)
        r += 1
    ws["A12"] = "状态色说明（散点图）"
    ws["A12"].font = Font(bold=True, color="7A1116")
    colors = [
        ("绿 #5AD8A6", "正常，无过程错误"),
        ("紫 #945FB9/#9270CA", "任务成功，但存在过程错误（网络错误/卡顿/白屏）"),
        ("黄 #F6BD16", "超时，某步骤失败导致任务超时"),
        ("红 #E8684A", "崩溃或失败"),
    ]
    r = 13
    for k, v in colors:
        ws.cell(row=r, column=1, value=k)
        ws.cell(row=r, column=2, value=v)
        r += 1
    autosize(ws)

    # Sheet 2: 任务总览
    ws = wb.create_sheet("任务总览")
    head = ["任务ID", "任务名称", "系统", "探测点次", "成功", "失败", "超时",
            "加权可用性%", "算术均值%", "最低单点%", "步骤数", "关键业务数"]
    ws.append(head)
    for t in tasks:
        key_cnt = sum(1 for s in steps if s.get("taskId") == t.get("id") and s.get("keyStep"))
        ws.append([
            t.get("id"), t.get("name"), t.get("osName"),
            int(_num(t.get("pointTotal"))), int(_num(t.get("pointSucc"))),
            int(_num(t.get("pointErr"))), int(_num(t.get("pointTimeout"))),
            round(_num(t.get("availabilityWeighted")), 2),
            round(_num(t.get("availabilityAvg")), 2),
            round(_num(t.get("availabilityMin")), 2),
            t.get("stepCount"), key_cnt,
        ])
    style_header(ws)
    autosize(ws)
    freeze(ws)

    # Sheet 3: 分时段明细
    ws = wb.create_sheet("分时段明细")
    head = ["任务ID", "任务名称", "时段", "可用性%", "总点次", "成功", "失败", "超时",
            "耗时ms", "启动ms", "CPU%", "内存MB", "丢帧%"]
    ws.append(head)
    for t in tasks:
        for b in t.get("buckets", []):
            ws.append([
                t.get("id"), t.get("name"), b.get("period"),
                round(_num(b.get("availability")), 2),
                int(_num(b.get("pointTotal"))), int(_num(b.get("pointSucc"))),
                int(_num(b.get("pointErr"))), int(_num(b.get("pointTimeout"))),
                int(_num(b.get("ut"))), round(_num(b.get("launch")), 1),
                round(_num(b.get("cpu")), 2), round(_num(b.get("mem")), 1),
                round(_num(b.get("flr")), 2),
            ])
    style_header(ws)
    autosize(ws)
    freeze(ws)
    # 可用性着色：低于 100 黄，低于 95 红
    for row in ws.iter_rows(min_row=2, min_col=4, max_col=4):
        for cell in row:
            v = _num(cell.value)
            if v >= 100:
                cell.fill = GREEN_FILL
            elif v >= 95:
                cell.fill = YELLOW_FILL
            else:
                cell.fill = RED_FILL

    # Sheet 4: 步骤明细
    ws = wb.create_sheet("步骤明细")
    head = ["任务ID", "步骤号", "步骤名称", "是否关键", "点次", "可用性%", "失败", "超时",
            "平均耗时ms", "最大耗时ms", "错误率%"]
    ws.append(head)
    for s in steps:
        ws.append([
            s.get("taskId"), s.get("stepNo"), s.get("stepName"),
            "是" if s.get("keyStep") else "否",
            int(_num(s.get("pointTotal"))), round(_num(s.get("availabilityWeighted")), 2),
            int(_num(s.get("pointErr"))), int(_num(s.get("pointTimeout"))),
            round(_num(s.get("utAvg")), 1), round(_num(s.get("utMax")), 1),
            round(_num(s.get("errRate")), 3),
        ])
    style_header(ws)
    autosize(ws)
    freeze(ws)

    # Sheet 5: 单样本清单
    ws = wb.create_sheet("单样本清单")
    head = ["任务ID", "状态", "状态色", "发生时间", "耗时ms", "错误名称", "状态原因",
            "可用性%", "网络错误率%", "taskUID", "单样本链接"]
    ws.append(head)
    samples = (uids or {}).get("samples", [])
    for sm in samples:
        ws.append([
            (uids or {}).get("task_id"), sm.get("status"), sm.get("color"),
            sm.get("time"), int(_num(sm.get("ut"))),
            sm.get("errName", ""), sm.get("statusReason", ""),
            sm.get("availability", ""), sm.get("networkErrorRate", ""),
            sm.get("taskUID"), sm.get("sample_url"),
        ])
    style_header(ws)
    autosize(ws)
    freeze(ws)
    # 状态着色
    color_fill = {"timeout": YELLOW_FILL, "crash_fail": RED_FILL,
                  "process_error": PatternFill("solid", fgColor="F3E5F5"),
                  "normal": GREEN_FILL}
    for row in ws.iter_rows(min_row=2, min_col=2, max_col=2):
        for cell in row:
            if cell.value in color_fill:
                cell.fill = color_fill[cell.value]

    # Sheet 6: 口径说明
    ws = wb.create_sheet("口径说明")
    ws["A1"] = "指标口径"
    ws["A1"].font = TITLE_FONT
    kou = summary.get("口径说明", {}) or {}
    r = 3
    for k, v in kou.items():
        ws.cell(row=r, column=1, value=k).font = Font(bold=True)
        ws.cell(row=r, column=2, value=v)
        r += 1
    autosize(ws)

    # Sheet 7/8: 失败单样本分析（若提供了 failure_analysis）
    if failure:
        # Sheet 7: 失败分类汇总
        ws = wb.create_sheet("失败分类汇总")
        head = ["失败类型", "样本数", "失败步骤", "根因摘要", "发生时间", "代表样本UID", "单样本链接"]
        ws.append(head)
        for t in failure.get("types", []):
            reps = t.get("representatives") or []
            rep = reps[0] if reps else {}
            fs = rep.get("failed_steps") or []
            fs_txt = "、".join(f"{x.get('index')}:{x.get('name','')}" for x in fs[:3])
            times = "、".join(s.get("time", "") for s in t.get("samples", [])[:4])
            sm = t.get("samples") or []
            ws.append([
                t.get("type"), t.get("count"), fs_txt, t.get("root_cause"),
                times, rep.get("uid", ""), rep.get("sample_url", ""),
            ])
        style_header(ws)
        autosize(ws)
        freeze(ws)

        # Sheet 8: 失败逐类分析（Markdown 段落，逐类一块）
        ws = wb.create_sheet("失败逐类分析")
        ws["A1"] = "失败单样本逐类分析（报告核心价值点）"
        ws["A1"].font = TITLE_FONT
        r = 3
        if failure.get("overall"):
            ws.cell(row=r, column=1, value="总体分析").font = Font(bold=True, color="7A1116")
            r += 1
            for line in failure["overall"].splitlines():
                if line.strip():
                    ws.cell(row=r, column=1, value=line.strip())
                    r += 1
            r += 1
        for t in failure.get("types", []):
            ws.cell(row=r, column=1, value=t.get("type", "")).font = Font(bold=True, color="7A1116")
            r += 1
            for line in (t.get("analysis") or "").splitlines():
                if line.strip():
                    ws.cell(row=r, column=1, value=line.strip())
                    r += 1
            r += 1
        ws.column_dimensions["A"].width = 120

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    wb.save(path)
    log(f"excel -> {path} ({len(wb.sheetnames)} sheets)")
    return path


# ───────────── Agent 数据 ─────────────
def build_agent_data(summary, uids, begin, end, path, failure=None):
    """给 agent 出报告用的紧凑结构化数据：任务/时段/步骤/样本索引"""
    tasks_out = []
    for t in summary.get("tasks", []):
        tasks_out.append({
            "id": t.get("id"), "name": t.get("name"), "os": t.get("osName"),
            "points": {
                "total": int(_num(t.get("pointTotal"))),
                "succ": int(_num(t.get("pointSucc"))),
                "err": int(_num(t.get("pointErr"))),
                "timeout": int(_num(t.get("pointTimeout"))),
            },
            "availability": {
                "weighted": round(_num(t.get("availabilityWeighted")), 2),
                "avg": round(_num(t.get("availabilityAvg")), 2),
                "min": round(_num(t.get("availabilityMin")), 2),
            },
            "step_count": t.get("stepCount"),
            "buckets": [
                {
                    "period": b.get("period"),
                    "availability": round(_num(b.get("availability")), 2),
                    "total": int(_num(b.get("pointTotal"))),
                    "succ": int(_num(b.get("pointSucc"))),
                    "err": int(_num(b.get("pointErr"))),
                    "ut": int(_num(b.get("ut"))),
                    "launch": round(_num(b.get("launch")), 1),
                    "cpu": round(_num(b.get("cpu")), 2),
                    "mem": round(_num(b.get("mem")), 1),
                    "flr": round(_num(b.get("flr")), 2),
                }
                for b in t.get("buckets", [])
            ],
        })

    steps_out = [
        {
            "task_id": s.get("taskId"), "no": s.get("stepNo"),
            "name": s.get("stepName"), "key": bool(s.get("keyStep")),
            "points": int(_num(s.get("pointTotal"))),
            "availability": round(_num(s.get("availabilityWeighted")), 2),
            "ut_avg": round(_num(s.get("utAvg")), 1),
            "ut_max": round(_num(s.get("utMax")), 1),
            "err_rate": round(_num(s.get("errRate")), 3),
        }
        for s in summary.get("steps", [])
    ]

    samples_out = []
    for sm in (uids or {}).get("samples", []):
        samples_out.append({
            "task_uid": sm.get("taskUID"),
            "task_id": sm.get("task_id") or (uids or {}).get("task_id"),
            "status": sm.get("status"), "color": sm.get("color"),
            "st": sm.get("st"), "ut": int(_num(sm.get("ut"))),
            "time": sm.get("time"), "err_name": sm.get("errName", ""),
            "status_reason": sm.get("statusReason", ""),
            "sample_url": sm.get("sample_url"),
            "detail_cli": f"aib_sample.py detail --uid {sm.get('taskUID')} --st {sm.get('st')}",
        })

    data = {
        "schema_version": "1.0",
        "range": {"begin": begin, "end": end},
        "generated_at": summary.get("generatedAt", ""),
        "tasks": tasks_out,
        "steps": steps_out,
        "samples": samples_out,
        "sample_status_summary": (uids or {}).get("status_summary", {}),
        "alarms": summary.get("alarms", []),
        "duration_stats": summary.get("durationStats", {}),
        "definitions": summary.get("口径说明", {}),
        "failure_analysis": failure,  # 失败单样本分类汇总与逐类分析（报告核心价值点）
        "usage": {
            "build_report": "build_report.py --summary <本文件> ...",
            "drill_sample": "aib_sample.py detail --uid <samples[].task_uid> --st <samples[].st>",
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log(f"agent data -> {path}")
    return path


def export_all(summary, uids, begin, end, excel_path, agent_data_path, failure=None):
    """同时导出两份产物（供 aib_data.fetch 末尾调用）"""
    build_excel(summary, uids, begin, end, excel_path, failure)
    build_agent_data(summary, uids, begin, end, agent_data_path, failure)
    return excel_path, agent_data_path


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--summary", required=True, help="summary.json 路径")
    ap.add_argument("--uids", default="", help="单样本 uid 清单（uids.json），可选")
    ap.add_argument("--begin", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--excel", required=True, help="用户可读 Excel 输出路径")
    ap.add_argument("--agent-data", required=True, help="agent 数据 JSON 输出路径")
    ap.add_argument("--failure", default="", help="失败单样本分析 JSON（failure_analysis.json），可选")
    args = ap.parse_args()

    summary = load_json(args.summary)
    if not summary:
        sys.exit(f"[FATAL] summary.json 不存在：{args.summary}")
    uids = load_json(args.uids)
    failure = load_json(args.failure)
    export_all(summary, uids, args.begin, args.end, args.excel, args.agent_data, failure)
    print(f"Excel: {args.excel}")
    print(f"Agent数据: {args.agent_data}")


if __name__ == "__main__":
    main()
