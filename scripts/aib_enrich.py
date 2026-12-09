#!/usr/bin/env python3
"""听云 AIB 报告 · 采集增强（为报告补充三类数据）

  enrich --run <采集目录> --task-id <tid> --state <state.json> --out <enrich.json>

产出 enrich.json：
  devices   样本级设备/城市/运营商/网络/系统版本分布（来自散点表 table-json-table）
  req_errors 请求级错误明细（按 URL × HTTP 码聚合，来自各样本 network-waterfall）
             拉取策略：全部失败样本 + 等距抽样的成功样本（默认 40 个，覆盖全周期）
  perf      性能分片异常（launch/cpu/mem/flr 按片识别离群，附 P50/P90/最大与异常片）
"""
import argparse
import json
OK_, WARN_, BAD_ = "ok", "warn", "bad"
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def log(m):
    print(f"[enrich] {m}", file=sys.stderr)


def f(x):
    try:
        return float(x)
    except (ValueError, TypeError):
        return 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--task-id", action="append", type=int, required=True,
                    help="任务 ID，可多次（多任务合并报告）")
    ap.add_argument("--state", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sample-normal", type=int, default=40, help="成功样本抽样数（拉请求明细）")
    ap.add_argument("--fail-sample-cap", type=int, default=150,
                    help="失败样本抽样上限（多任务合并时失败可达上千，全量拉 waterfall 太慢）")
    a = ap.parse_args()

    import aib_collect as ac
    import aib_sample as sm
    s = ac.load_session(a.state)
    if not s:
        sys.exit("[FATAL] 会话无效，需有效 --state")

    run = a.run
    uids = json.load(open(f"{run}/uids_all.json", encoding="utf-8"))
    agent = json.load(open(f"{run}/agent_data.json", encoding="utf-8"))
    task_ids = list(dict.fromkeys(a.task_id))
    tasks = [t for t in agent["tasks"] if t["id"] in task_ids]
    if not tasks:
        sys.exit(f"[FATAL] agent_data 里没有任务 {task_ids}")
    rng = agent.get("range", {})
    import datetime as _dt
    CST = _dt.timezone(_dt.timedelta(hours=8))
    b = int(_dt.datetime.strptime(rng["begin"], "%Y-%m-%d").replace(tzinfo=CST).timestamp() * 1000)
    e = int((_dt.datetime.strptime(rng["end"], "%Y-%m-%d") + _dt.timedelta(days=1)).replace(tzinfo=CST).timestamp() * 1000) - 1

    # ── 1. 设备/城市维度（散点表，多任务合并计数）──────────
    dev_fields = {"hdModel": "机型", "city": "城市", "isp": "运营商", "connect": "网络", "os": "系统版本"}
    dev_counters = {k: Counter() for k in dev_fields}
    rows_all = 0
    raw_rows = []
    sample_coverage = []
    matrix = Counter()
    for task in tasks:
        steps_n = task.get("step_count") or 17
        cond = json.loads(json.dumps(sm.SCATTER_COND))
        cond["beginTime"], cond["endTime"] = b, e
        cond["tableField"] = {"currentPageIndex": 1, "sizePerPage": 1000}
        cond["tasks"] = [{"allStepIndexList": list(range(steps_n)), "keyStepIndexList": [],
                          "stepIndexList": [], "taskID": task["id"]}]
        j = ac.post_json(s, "report-data/scatter/task/table-json-table/single-1",
                         form={"jsonCondition": json.dumps(cond, ensure_ascii=False)})
        rows = (j.get("data") or {}).get("tableRow", [])
        log(f"散点表 task {task['id']} {len(rows)} 行")
        expected = int((task.get("points") or {}).get("total") or task.get("pointTotal") or 0)
        coverage_status = ("NO_SAMPLE" if not rows else
                           ("TRUNCATED" if expected and len(rows) < expected else "OK_WITH_DATA"))
        sample_coverage.append({"task_id": task["id"], "expected": expected, "observed": len(rows),
                                "ratio": round(len(rows) / expected, 4) if expected else None,
                                "status": coverage_status,
                                "note": "散点接口覆盖不等于趋势报表全量；单任务可能存在 2000 样本上限"})
        rows_all += len(rows)
        raw_rows.extend(rows)
        for k in dev_fields:
            dev_counters[k].update(r.get(k) or "未知" for r in rows)
        matrix.update((r.get("hdModel") or "?", r.get("city") or "?") for r in rows)
    devices = {}
    for k, label in dev_fields.items():
        c = dev_counters[k]
        devices[k] = {"label": label, "total": rows_all,
                      "items": [{"name": n, "count": v, "pct": round(v / rows_all * 100, 1) if rows_all else 0}
                                for n, v in c.most_common()]}

    # ── 1b. 按运营商/机型/城市/系统聚合可用性与耗时 ─────────
    dimensions = {}
    for field, label in (("isp", "运营商"), ("hdModel", "机型"),
                         ("city", "城市"), ("os", "系统版本")):
        groups = defaultdict(list)
        for row in raw_rows:
            groups[row.get(field) or "未知"].append(row)
        items = []
        for name, rows_ in groups.items():
            total = len(rows_)
            succ = sum(1 for r in rows_ if str(r.get("status")) == "0")
            ut_vals = [f(r.get("utOverview") or r.get("ut")) for r in rows_
                       if f(r.get("utOverview") or r.get("ut")) > 0]
            items.append({"name": name, "total": total, "succ": succ,
                          "availability": round(succ / total * 100, 2) if total else None,
                          "ut": round(sum(ut_vals) / len(ut_vals), 2) if ut_vals else None})
        dimensions[field] = {"label": label, "total": len(raw_rows),
                             "items": sorted(items, key=lambda x: -x["total"])}
        log(f"维度 {label}: {len(items)} 组")

    # ── 2. 请求级错误明细（waterfall 聚合）────────────────
    samples = [x for x in uids.get("samples", [])
               if x.get("task_id") is None or x.get("task_id") in task_ids]
    fails = [x for x in samples if x.get("status") in ("timeout", "crash_fail")]
    oks = [x for x in samples if x.get("status") in ("normal", "process_error")]
    # 等距抽样成功样本
    n_ok = min(a.sample_normal, len(oks))
    step = max(1, len(oks) // n_ok) if n_ok else 1
    if len(fails) > a.fail_sample_cap:
        f_step = max(1, len(fails) // a.fail_sample_cap)
        fails_pick = fails[::f_step][:a.fail_sample_cap]
        log(f"失败样本 {len(fails)} 个，等距抽样 {len(fails_pick)} 个扫 waterfall")
    else:
        fails_pick = fails
    picked = fails_pick + oks[::step][:n_ok]
    log(f"拉取 waterfall：失败 {len(fails_pick)}（共 {len(fails)}）+ 成功抽样 {len(picked)-len(fails_pick)}")

    url_err = defaultdict(lambda: {"count": 0, "http": Counter(), "resp": [], "err_type": Counter()})
    http_total = Counter()
    req_scanned = 0
    pad = 1800000
    for x in picked:
        try:
            jj = ac.post_json(s, "aib-report-data/scatter-sample-network-waterfall",
                              body={"taskUID": x["taskUID"], "st": x["st"] - pad, "et": x["st"] + pad})
            wf = ((jj.get("data") or {}).get("timelines") or {}).get("all", {}) if isinstance(jj, dict) else {}
            for c in wf.get("children", []) if isinstance(wf, dict) else []:
                v = c.get("values", {}) or {}
                req_scanned += 1
                hc = str(v.get("httpCode"))
                http_total[hc] += 1
                if v.get("errorCount", 0) or v.get("networkErrorCount", 0) or v.get("httpErrorCount", 0) \
                        or hc not in ("200", "204", "304", "0"):
                    u = url_err[c["url"]]
                    n = int(v.get("errorCount", 0) or v.get("networkErrorCount", 0) or 1)
                    u["count"] += n
                    u["http"][hc] += n
                    u["err_type"][int(v.get("errorType", 0) or 0)] += n
                    if v.get("responseTime"):
                        u["resp"].append(v["responseTime"])
        except Exception as ex:
            log(f"样本 {x['taskUID'][:10]} waterfall 失败：{ex}")
    total_err = sum(u["count"] for u in url_err.values())
    req_errors = {
        "scanned_samples": len(picked), "scanned_requests": req_scanned,
        "http_code_dist": dict(http_total.most_common()),
        "total_errors": total_err,
        "by_http": dict(sum((u["http"] for u in url_err.values()), Counter()).most_common()),
        "urls": sorted([{
            "url": url, "count": u["count"], "pct": round(u["count"] / total_err * 100, 1) if total_err else 0,
            "http": dict(u["http"].most_common()),
            "avg_resp_ms": round(sum(u["resp"]) / len(u["resp"]), 0) if u["resp"] else None,
        } for url, u in url_err.items()], key=lambda x: -x["count"]),
    }
    log(f"请求扫描 {req_scanned}，错误 {total_err}，涉及 URL {len(url_err)}")

    # ── 3. 性能分片异常 ───────────────────────────────
    buckets = [bkt for task in tasks for bkt in (task.get("buckets") or [])]
    def pct(vals, p):
        if not vals:
            return None
        vs = sorted(vals)
        return vs[min(len(vs) - 1, int(len(vs) * p))]

    perf = {}
    for key, label, unit, higher_bad in [("launch", "启动耗时", "ms", True), ("cpu", "CPU 占用", "%", True),
                                          ("mem", "内存占用", "MB", True), ("flr", "丢帧率", "%", True),
                                          ("availability", "可用性", "%", False)]:
        vals = [b[key] for b in buckets if b.get(key) is not None]
        if not vals:
            continue
        p50, p90, mx, mn = pct(vals, .5), pct(vals, .9), max(vals), min(vals)
        avg = sum(vals) / len(vals)
        # 异常判定：偏离中位数 > 50%（高坏指标）或 < 中位数 70%（可用性）
        outliers = []
        for b in buckets:
            v = b.get(key)
            if v is None:
                continue
            if higher_bad and p50 and v > p50 * 1.5 and v > avg * 1.3:
                outliers.append({"period": b["period"], "value": round(v, 2)})
            elif not higher_bad and p50 and v < 95:
                outliers.append({"period": b["period"], "value": round(v, 2)})
        # 水平评级（移动 App 通用经验基线；仅作评价参考）
        grade = None
        if key == "launch":
            grade = ("优", OK_) if avg < 1000 else (("正常", OK_) if avg < 2000 else ("偏慢", WARN_))
        elif key == "cpu":
            grade = ("低", OK_) if avg < 10 else (("中", WARN_) if avg < 25 else ("高", BAD_))
        elif key == "mem":
            grade = ("低", OK_) if avg < 300 else (("中", WARN_) if avg < 600 else ("高", BAD_))
        elif key == "flr":
            grade = ("低", OK_) if avg < 5 else (("中", WARN_) if avg < 10 else ("高", BAD_))
        perf[key] = {"label": label, "unit": unit, "avg": round(avg, 2), "p50": round(p50, 2) if p50 else None,
                     "p90": round(p90, 2) if p90 else None, "max": round(mx, 2), "min": round(mn, 2),
                     "outliers": outliers, "has_anomaly": bool(outliers),
                     "grade": grade[0] if grade else None,
                     "needs_analysis": bool(outliers) or (grade is not None and grade[1] != "ok")}

    out = {"task_id": task_ids[0] if len(task_ids) == 1 else "multi",
           "task_ids": task_ids, "range": rng, "devices": devices,
           "sample_coverage": sample_coverage, "dimensions": dimensions,
           "device_city_matrix": [{"device": d, "city": c, "count": n} for (d, c), n in matrix.most_common(20)],
           "req_errors": req_errors, "perf": perf}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    log(f"written {a.out}")
    print(f"设备分布: " + "; ".join(f"{v['label']} {len(v['items'])} 种" for v in devices.values()))
    print(f"请求错误: {total_err} 次 / {len(url_err)} 个 URL")
    print(f"性能异常: " + ", ".join(f"{v['label']}×{len(v['outliers'])}" for v in perf.values() if v["has_anomaly"]) or "无")


if __name__ == "__main__":
    main()
