#!/usr/bin/env python3
"""把 aib_export 产出的 agent_data.json 归一成 build_report.py 期望的 summary.json 同构格式。

agent_data.json 字段紧凑（points{...}/availability{...}/buckets[]{total,succ...}），
build_report.py 用 summary 风格字段（pointTotal/availabilityWeighted/buckets[]{pointTotal...}）。
本模块做双向兼容，让两个技能都能直接吃采集产物。

用法：
  python3 normalize_data.py --input agent_data.json --out summary_normalized.json
也可作为库：from normalize_data import normalize(data) -> summary
"""
import argparse
import json
import os
import sys


def normalize(data):
    """agent_data.json -> summary.json 同构"""
    if "tasks" not in data:
        raise ValueError("输入缺少 tasks 字段")
    rng = data.get("range", {})
    out = {
        "range": {"begin": rng.get("begin", ""), "end": rng.get("end", "")},
        "generatedAt": data.get("generated_at", ""),
        "tasks": [],
        "steps": [],
        "alarms": data.get("alarms", []),
        "durationStats": data.get("duration_stats", {}),
        "口径说明": data.get("definitions", {}),
        # 透传失败分析（build_report 用它出失败分析页）
        "failure_analysis": data.get("failure_analysis"),
        "sample_status_summary": data.get("sample_status_summary", {}),
        "samples": data.get("samples", []),
    }
    for t in data.get("tasks", []):
        pts = t.get("points", {}) or {}
        av = t.get("availability", {}) or {}
        d = dict(t)
        d["pointTotal"] = pts.get("total", 0)
        d["pointSucc"] = pts.get("succ", 0)
        d["pointErr"] = pts.get("err", 0)
        d["pointTimeout"] = pts.get("timeout", 0)
        d["availabilityWeighted"] = av.get("weighted", 0)
        d["availabilityAvg"] = av.get("avg", 0)
        d["availabilityMin"] = av.get("min", 0)
        d["stepCount"] = t.get("step_count", 0)
        d["buckets"] = []
        for b in t.get("buckets", []):
            bb = dict(b)
            bb["pointTotal"] = b.get("total", 0)
            bb["pointSucc"] = b.get("succ", 0)
            bb["pointErr"] = b.get("err", 0)
            bb["ut"] = b.get("ut", 0)
            bb["launch"] = b.get("launch", 0)
            bb["cpu"] = b.get("cpu", 0)
            bb["mem"] = b.get("mem", 0)
            bb["flr"] = b.get("flr", 0)
            d["buckets"].append(bb)
        out["tasks"].append(d)

    for s in data.get("steps", []):
        ss = dict(s)
        ss["stepName"] = s.get("name", "")
        ss["stepNo"] = s.get("no", 0)
        ss["keyStep"] = s.get("key", False)
        ss["pointTotal"] = s.get("points", 0)
        ss["availabilityWeighted"] = s.get("availability", 0)
        ss["utAvg"] = s.get("ut_avg", 0)
        ss["utMax"] = s.get("ut_max", 0)
        ss["errRate"] = s.get("err_rate", 0)
        out["steps"].append(ss)
    return out


def is_agent_data(data):
    """判断输入是否 agent_data 格式（有 points 嵌套 vs 直接 pointTotal）"""
    t = (data.get("tasks") or [{}])[0]
    return "points" in t or "availability" in t or "schema_version" in data


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)
    result = normalize(data) if is_agent_data(data) else data
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"normalized -> {args.out}")


if __name__ == "__main__":
    main()
