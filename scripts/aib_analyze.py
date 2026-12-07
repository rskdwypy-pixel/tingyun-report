#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""听云 AIB 数据分析 —— 口径统一 → summary.json（PPT/HTML 唯一数据源）。

口径铁律（来自《听云AIB报告_AI执行方案.md》§4，全部实测踩坑沉淀）：
- 加权可用性 = ΣpointSucc / ΣpointTotal × 100%，禁止时间片 availability 算术平均冒充加权值
- 数值字段在接口里是字符串：统一 float() + None 过滤
- 月度键 = period[:2]（不是 [:5]）
- 警报三层互斥归类（内部 / 客户邮件 / 高频），加总必须 == 100%
"""
import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime

OS_NAME = {1: "iOS", 2: "Android"}


def log(msg):
    print(msg, flush=True)


def num(v, default=0.0):
    if v is None:
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def rows_of(path):
    if not os.path.exists(path):
        return []
    j = json.load(open(path))
    return (j.get("data") or {}).get("tableRow", []) if isinstance(j, dict) else []


def task_meta(data):
    tlist = json.load(open(f"{data}/tasks.json"))
    return {t["id"]: t for t in tlist} if isinstance(tlist, list) else {}


def analyze_task_trend(data, tid):
    """trend/{kind}_{tid}.json → 任务级 buckets / monthly / 汇总指标。"""
    rows = rows_of(f"{data}/trend_task_{tid}.json")
    buckets, monthly = [], {}
    sum_total = sum_err = sum_timeout = sum_succ = 0.0
    ut_sum = ut_n = 0
    avail_list = []
    for r in rows:
        pt, pe = num(r.get("pointTotal")), num(r.get("pointErr"))
        pto, ps = num(r.get("pointTimeout")), num(r.get("pointSucc"), None)
        if ps is None:
            ps = pt - pe
        ut = num(r.get("ut"))
        avail = (ps / pt * 100) if pt else None
        bucket = {"period": r.get("period"), "availability": round(avail, 2) if avail is not None else None,
                  "pointTotal": pt, "pointErr": pe, "pointTimeout": pto,
                  "pointSucc": ps}
        if ut:
            bucket["ut"] = ut
            ut_sum += ut
            ut_n += 1
        for extra in ("launch", "jank", "flr", "cpu", "mem", "traffic"):
            if r.get(extra) not in (None, ""):
                bucket[extra] = num(r.get(extra))
        buckets.append(bucket)
        sum_total += pt
        sum_err += pe
        sum_timeout += pto
        sum_succ += ps
        if avail is not None:
            avail_list.append(avail)
        mk = (r.get("period") or "")[:2]  # ⚠️ period[:2]，[:5] 会得到 "08-1"
        m = monthly.setdefault(mk, {"pointTotal": 0.0, "pointErr": 0.0, "pointTimeout": 0.0})
        m["pointTotal"] += pt
        m["pointErr"] += pe
        m["pointTimeout"] += pto
    for mk, m in monthly.items():
        m["availWeighted"] = round((1 - m["pointErr"] / m["pointTotal"]) * 100, 2) if m["pointTotal"] else None
        # 月内 time-slice availability 算术均值（仅作对照，报告主口径用 availWeighted）
        m_avail = [b["availability"] for b in buckets
                   if b["availability"] is not None and b["period"][:2] == mk]
        m["availAvg"] = round(sum(m_avail) / len(m_avail), 2) if m_avail else None
        m_ut = [b["ut"] for b in buckets if b.get("ut") and b["period"][:2] == mk]
        m["utAvg"] = round(sum(m_ut) / len(m_ut), 1) if m_ut else None
    return {
        "buckets": buckets,
        "monthly": monthly,
        "pointTotal": sum_total, "pointSucc": sum_succ,
        "pointErr": sum_err, "pointTimeout": sum_timeout,
        "availabilityWeighted": round(sum_succ / sum_total * 100, 2) if sum_total else None,
        "availabilityAvg": round(sum(avail_list) / len(avail_list), 2) if avail_list else None,
        "availabilityMin": round(min(avail_list), 2) if avail_list else None,
        "utAvg": round(ut_sum / ut_n, 1) if ut_n else None,
    }


def analyze_steps(data, tid, tmeta):
    rows = json.load(open(f"{data}/steps_{tid}.json")) if os.path.exists(f"{data}/steps_{tid}.json") else []
    if not isinstance(rows, list):
        return []
    agg = defaultdict(lambda: {"pointTotal": 0.0, "pointErr": 0.0, "pointTimeout": 0.0,
                               "ut": [], "avail": []})
    for r in rows:
        # 真实行结构：step="2. 下滑"（带序号）/ stepName="下滑"（纯名）/ stepIndex=1 / _keyStep
        raw_step = str(r.get("step") or "")
        raw_name = str(r.get("stepName") or "")
        source = raw_step or raw_name
        m = re.match(r"\s*(\d+)\s*[.、]\s*(.*)", source)
        if m:
            step_no, name = int(m.group(1)), (raw_name or m.group(2))
        elif r.get("stepIndex") is not None:
            step_no, name = int(r["stepIndex"]) + 1, raw_name
        else:
            step_no, name = None, raw_name
        key = step_no if step_no is not None else name
        key_step = bool(r.get("_keyStep") or r.get("keyStep"))
        a = agg[key]
        a["keyStep"] = a.get("keyStep") or key_step
        a["name"] = name
        pt, pe = num(r.get("pointTotal")), num(r.get("pointErr"))
        pto = num(r.get("pointTimeout"))
        ps = pt - pe
        a["pointTotal"] += pt
        a["pointErr"] += pe
        a["pointTimeout"] += pto
        if pt:
            a["avail"].append(ps / pt * 100)
        if r.get("ut") not in (None, ""):
            a["ut"].append(num(r.get("ut")))
    out = []
    for key, a in sorted(agg.items(), key=lambda kv: (kv[0] is None, kv[0])):
        weighted = (1 - a["pointErr"] / a["pointTotal"]) * 100 if a["pointTotal"] else None
        ut = a["ut"]
        out.append({
            "taskId": tid, "taskName": tmeta.get(tid, {}).get("name"),
            "osName": OS_NAME.get(tmeta.get(tid, {}).get("appOsType")),
            "stepNo": key if isinstance(key, int) else None,
            "stepName": a.get("name") or "",
            "keyStep": a.get("keyStep", False),
            "pointTotal": round(a["pointTotal"], 1), "pointErr": round(a["pointErr"], 1),
            "pointTimeout": round(a["pointTimeout"], 1),
            "availabilityWeighted": round(weighted, 2) if weighted is not None else None,
            "availabilityAvg": round(sum(a["avail"]) / len(a["avail"]), 2) if a["avail"] else None,
            "availabilityMin": round(min(a["avail"]), 2) if a["avail"] else None,
            "utAvg": round(sum(ut) / len(ut), 1) if ut else None,
            "utMax": round(max(ut), 1) if ut else None,
            "errRate": round(a["pointErr"] / a["pointTotal"] * 100, 2) if a["pointTotal"] else None,
        })
    return out


def classify_alarm(cfg):
    """警报三层互斥归类（§4.2）：加总必须 == 配置数。"""
    notify = cfg.get("notify") or []
    recipients = " ".join(str(n.get("recipients") or "") for n in notify)
    type_list = set()
    for n in notify:
        type_list |= set(n.get("typeList") or [])
    if 2 in type_list and recipients.strip():      # 含短信且有客户邮箱 → 高频
        return "高频告警"
    if recipients.strip():                          # 有客户邮箱 → 客户邮件
        return "客户邮件告警"
    return "内部告警"                                # recipients 空 → 内部


def analyze_alarms(data, begin, end):
    cfg_j = json.load(open(f"{data}/alarm_v2_list.json")) if os.path.exists(f"{data}/alarm_v2_list.json") else {}
    cfgs = (cfg_j.get("data") or {}).get("resultList", []) if isinstance(cfg_j, dict) else []
    logs = json.load(open(f"{data}/alarm_v2_logs.json")) if os.path.exists(f"{data}/alarm_v2_logs.json") else []
    if not isinstance(logs, list):
        logs = []

    # 日志行字段自适应（不同版本字段名有差异，未知键打印出来而不是猜）
    def pick(row, *names):
        for n in names:
            if row.get(n) not in (None, ""):
                return row[n]
        return None

    if logs:
        log(f"[alarm-log] 实际字段: {sorted(logs[0].keys())}")

    per_cfg = defaultdict(lambda: {"count": 0, "durs": [], "first": None, "last": None,
                                   "byMonth": defaultdict(int), "byStep": defaultdict(int)})
    day_count = defaultdict(int)
    all_durs = []
    for r in logs:
        aid = pick(r, "alarmId", "alarmID", "id", "watcherId")
        ctime = pick(r, "ctime", "beginTime", "startTime", "createTime", "time")
        dur = pick(r, "duration", "dur", "lastMinutes")
        step = pick(r, "stepIndex", "step", "stepName")
        when = None
        if isinstance(ctime, (int, float)) and ctime > 10 ** 12:
            when = datetime.fromtimestamp(ctime / 1000)
        elif isinstance(ctime, str) and len(ctime) >= 10:
            try:
                when = datetime.fromisoformat(ctime[:19].replace("/", "-"))
            except ValueError:
                when = None
        e = per_cfg[aid]
        e["count"] += 1
        if dur is not None:
            d = num(dur)
            e["durs"].append(d)
            all_durs.append(d)
        if when:
            e["first"] = min(e["first"] or when, when)
            e["last"] = max(e["last"] or when, when)
            e["byMonth"][when.strftime("%m")] += 1
            day_count[when.strftime("%Y-%m-%d")] += 1
        if step is not None:
            e["byStep"][str(step)] += 1

    alarms = []
    for c in cfgs:
        aid = pick(c, "alarmId", "alarmID", "id")
        e = per_cfg.get(aid, {"count": 0, "durs": [], "first": None, "last": None,
                              "byMonth": {}, "byStep": {}})
        durs = e.get("durs", [])
        notify = c.get("notify") or []
        alarms.append({
            "alarmId": aid,
            "name": c.get("name"),
            "indicator": c.get("indicator"),
            "taskId": c.get("taskId"),
            "osType": c.get("osType"),
            "osName": OS_NAME.get(c.get("osType")),
            "steps": c.get("steps"),
            "threshold": c.get("threshold") if c.get("threshold") is not None else c.get("thresholdValue"),
            "category": classify_alarm(c),
            "notifier": " ".join(str(n.get("notifier") or "") for n in notify),
            "recipients": " ".join(str(n.get("recipients") or "") for n in notify),
            "channels": sorted({str(x) for n in notify for x in (n.get("typeList") or [])}),
            "count": e.get("count", 0),
            "first": e["first"].strftime("%Y-%m-%d %H:%M") if e.get("first") else None,
            "last": e["last"].strftime("%Y-%m-%d %H:%M") if e.get("last") else None,
            "durAvg": round(sum(durs) / len(durs), 1) if durs else None,
            "durMax": round(max(durs), 1) if durs else None,
            "byMonth": dict(e.get("byMonth", {})),
            "byStep": dict(e.get("byStep", {})),
        })

    # durationStats 用日志粒度逐条统计（433 条 duration 的真实分布）
    all_durs = sorted(all_durs)

    def pct(arr, p):
        if not arr:
            return None
        k = max(0, min(len(arr) - 1, int(round(p / 100 * (len(arr) - 1)))))
        return arr[k]

    summary = {
        "alarms": alarms,
        "alarmCategoryTotals": {},
        "durationStats": {
            "avg": round(sum(all_durs) / len(all_durs), 1) if all_durs else None,
            "p50": pct(all_durs, 50), "p90": pct(all_durs, 90),
            "max": max(all_durs) if all_durs else None, "min": min(all_durs) if all_durs else None,
            "gt60min": sum(1 for d in all_durs if d >= 60),
            "gt120min": sum(1 for d in all_durs if d >= 120),
        },
        "topAlarmDays": sorted(day_count.items(), key=lambda kv: -kv[1])[:10],
        "logTotal": len(logs),
    }
    cat = defaultdict(int)
    for a in alarms:
        cat[a["category"]] += 1
    summary["alarmCategoryTotals"] = dict(cat)
    trigger = defaultdict(int)
    for a in alarms:
        trigger[a["category"]] += a["count"] or 0
    summary["alarmCategoryTriggers"] = dict(trigger)
    return summary


def main():
    ap = argparse.ArgumentParser(description="听云 AIB 数据分析（口径统一）")
    ap.add_argument("--data", required=True, help="aib_collect.py 的输出目录（含 data/）")
    ap.add_argument("--begin", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--out", default="", help="summary.json 输出路径，缺省 <data>/../summary.json")
    args = ap.parse_args()

    data = os.path.join(args.data, "data") if os.path.isdir(os.path.join(args.data, "data")) else args.data
    out = args.out or os.path.join(os.path.dirname(data.rstrip("/")) or ".", "summary.json")

    tmeta = task_meta(data)
    tasks, steps_all = [], []
    for tid in sorted(tmeta):
        trend_files = [k for k in ("task", "step", "error", "network")
                       if os.path.exists(f"{data}/trend_{k}_{tid}.json")]
        if not trend_files:
            continue
        a = analyze_task_trend(data, tid)
        t = tmeta[tid]
        tasks.append({
            "id": tid, "name": t.get("name"),
            "osType": t.get("appOsType"), "osName": OS_NAME.get(t.get("appOsType")),
            "appId": t.get("appID"), "scriptId": t.get("scriptId"),
            "status": t.get("status"), "expire": t.get("expire"),
            **a,
            "stepCount": len({s.get("stepIndex") for s in (t.get("steps") or [])}),
            "stepsCovered": [k for k in trend_files],
        })
        steps_all += analyze_steps(data, tid, tmeta)
        row_total = (sum(b["pointTotal"] for b in a["buckets"]))
        log(f"[task {tid}] {t.get('name')} buckets={len(a['buckets'])} "
            f"pointTotal={row_total:.0f} weighted={a['availabilityWeighted']}")

    alarm_summary = analyze_alarms(data, args.begin, args.end)

    # 平台级月度
    months = {}
    for t in tasks:
        for mk, m in (t.get("monthly") or {}).items():
            d = months.setdefault(mk, {"pointTotal": 0.0, "pointErr": 0.0, "pointTimeout": 0.0})
            for k in ("pointTotal", "pointErr", "pointTimeout"):
                d[k] += m.get(k, 0.0)
    for mk, d in months.items():
        d["availWeighted"] = round((1 - d["pointErr"] / d["pointTotal"]) * 100, 2) if d["pointTotal"] else None

    summary = {
        "range": {"begin": args.begin, "end": args.end},
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tasks": tasks,
        "steps": steps_all,
        "months": months,
        **alarm_summary,
        "口径说明": {
            "availabilityWeighted": "ΣpointSucc/ΣpointTotal（加权，主口径）",
            "availabilityAvg": "时间片 availability 算术均值（仅对照）",
            "monthlyKey": "period[:2]",
            "alarm三层": "互斥归类：高频(短信+客户邮箱) / 客户邮件 / 内部",
            "零值注意": "未纳入警报配置的步骤告警数为 0 属配置覆盖，不代表无失败",
        },
    }
    json.dump(summary, open(out, "w"), ensure_ascii=False, indent=1)

    # ── 硬校验输出 ──────────────────────────────────────────
    log("\n===== 口径硬校验 =====")
    total_pt = sum(t["pointTotal"] for t in tasks)
    total_err = sum(t["pointErr"] for t in tasks)
    total_timeout = sum(t["pointTimeout"] for t in tasks)
    fail_note = "失败全部为超时" if total_err and total_err == total_timeout else (
        f"其中超时 {total_timeout:.0f} 次，其余 {total_err - total_timeout:.0f} 次为崩溃/其他失败"
        if total_err > total_timeout else "无失败")
    log(f"  监测总点数 = {total_pt:.0f}  失败 = {total_err:.0f}  超时 = {total_timeout:.0f}"
        f"  （{fail_note}）")
    for t in tasks:
        m_pt = sum(m["pointTotal"] for m in (t["monthly"] or {}).values())
        b_pt = sum(b["pointTotal"] for b in t["buckets"])
        log(f"  task={t['id']}: monthly合计 {m_pt:.0f} vs buckets合计 {b_pt:.0f}"
            f"{'  ✅' if abs(m_pt - b_pt) < 1 else '  ⚠️ 不一致'}")
    cats = alarm_summary.get("alarmCategoryTotals", {})
    trig = alarm_summary.get("alarmCategoryTriggers", {})
    n_cfg = len(alarm_summary.get("alarms", []))
    log(f"  警报三层(配置): {cats} 合计={sum(cats.values())} vs 配置数={n_cfg}"
        f"{'  ✅' if sum(cats.values()) == n_cfg else '  ⚠️ 互斥归类不闭合'}")
    log(f"  警报触发量: {trig} 合计={sum(trig.values())} vs 日志总数={alarm_summary.get('logTotal')}"
        f"{'  ✅' if sum(trig.values()) == alarm_summary.get('logTotal') else '  ⚠️ 触发量与日志数不一致（检查日志字段映射）'}")
    log(f"\n[DONE] summary.json → {out}")


if __name__ == "__main__":
    main()
