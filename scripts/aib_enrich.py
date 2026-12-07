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
    ap.add_argument("--task-id", type=int, required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sample-normal", type=int, default=40, help="成功样本抽样数（拉请求明细）")
    a = ap.parse_args()

    import aib_collect as ac
    import aib_sample as sm
    s = ac.load_session(a.state)
    if not s:
        sys.exit("[FATAL] 会话无效，需有效 --state")

    run = a.run
    uids = json.load(open(f"{run}/uids_all.json", encoding="utf-8"))
    agent = json.load(open(f"{run}/agent_data.json", encoding="utf-8"))
    task = next(t for t in agent["tasks"] if t["id"] == a.task_id)
    rng = agent.get("range", {})
    import datetime as _dt
    CST = _dt.timezone(_dt.timedelta(hours=8))
    b = int(_dt.datetime.strptime(rng["begin"], "%Y-%m-%d").replace(tzinfo=CST).timestamp() * 1000)
    e = int((_dt.datetime.strptime(rng["end"], "%Y-%m-%d") + _dt.timedelta(days=1)).replace(tzinfo=CST).timestamp() * 1000) - 1
    steps_n = task.get("step_count") or 17

    # ── 1. 设备/城市维度（散点表）──────────────────────
    cond = json.loads(json.dumps(sm.SCATTER_COND))
    cond["beginTime"], cond["endTime"] = b, e
    cond["tableField"] = {"currentPageIndex": 1, "sizePerPage": 1000}
    cond["tasks"] = [{"allStepIndexList": list(range(steps_n)), "keyStepIndexList": [],
                      "stepIndexList": [], "taskID": a.task_id}]
    j = ac.post_json(s, "report-data/scatter/task/table-json-table/single-1",
                     form={"jsonCondition": json.dumps(cond, ensure_ascii=False)})
    rows = (j.get("data") or {}).get("tableRow", [])
    log(f"散点表 {len(rows)} 行")
    dev_fields = {"hdModel": "机型", "city": "城市", "isp": "运营商", "connect": "网络", "os": "系统版本"}
    devices = {}
    for k, label in dev_fields.items():
        c = Counter(r.get(k) or "未知" for r in rows)
        devices[k] = {"label": label, "total": len(rows),
                      "items": [{"name": n, "count": v, "pct": round(v / len(rows) * 100, 1) if rows else 0}
                                for n, v in c.most_common()]}
    # 设备-城市矩阵
    matrix = Counter((r.get("hdModel") or "?", r.get("city") or "?") for r in rows)

    # ── 2. 请求级错误明细（waterfall 聚合）────────────────
    samples = uids.get("samples", [])
    fails = [x for x in samples if x.get("status") in ("timeout", "crash_fail")]
    oks = [x for x in samples if x.get("status") in ("normal", "process_error")]
    # 等距抽样成功样本
    n_ok = min(a.sample_normal, len(oks))
    step = max(1, len(oks) // n_ok) if n_ok else 1
    picked = fails + oks[::step][:n_ok]
    log(f"拉取 waterfall：失败 {len(fails)} + 成功抽样 {len(picked)-len(fails)}")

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
    buckets = task.get("buckets", [])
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

    out = {"task_id": a.task_id, "range": rng, "devices": devices,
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
