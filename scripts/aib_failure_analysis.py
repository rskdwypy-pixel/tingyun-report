#!/usr/bin/env python3
"""听云 AIB 报告 · 失败单样本分类汇总与逐类分析

流程（用户 2026-12-07 定）：
  1. 先读一个正常/成功样本作为基线（baseline）——建立"正常是什么样的"
  2. 对所有失败单样本按失败类型分类汇总
  3. 每一类抽取代表样本读详情，做具体失败分析（报告核心价值点）

子命令：
  analyze  --uids <uids_all.json> --state <state.json> --out <failure_analysis.json>
           [--baseline-uid ...] [--baseline-st ...] [--max-per-type 2]
  report   --analysis <failure_analysis.json> --out <failure_analysis.md>

产出 failure_analysis.json 结构（供 aib_export 写入 Excel 新 sheet 与 agent_data.json）：
  {
    "baseline": {...},           # 基线样本摘要（正常态）
    "summary": {type: count},    # 失败类型分类汇总
    "types": [                    # 每类一条
       {"type": "超时(白屏,网络错误)", "count": 2, "samples": [...],
        "representative": {...},  # 代表样本详情摘要
        "analysis": "...",        # 该类具体失败分析（Markdown 段落）
        "root_cause": "..."}      # 归因结论一句话
    ],
    "overall": "..."              # 全局结论
  }
"""
import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CST = timezone(timedelta(hours=8))


def log(msg):
    print(f"[failure_analysis] {msg}", file=sys.stderr)


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, p):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def get_session(state, username="", password=""):
    sys.path.insert(0, HERE)
    import aib_collect as ac
    s = ac.load_session(state)
    if not s:
        if not (username and password):
            sys.exit("[FATAL] 会话无效，需 --username/--password 或有效 --state")
        s = ac.login_cas(username, password, state)
    return s, ac


def fmt(v, n=1):
    try:
        return f"{float(v):.{n}f}"
    except (ValueError, TypeError):
        return str(v or "—")


def read_sample_details(s, ac, uid, st, pad=1800000):
    """读单样本 6 个接口的 data（与 aib_sample.py detail 一致）"""
    body = {"taskUID": uid, "st": st - pad, "et": st + pad}
    apis = {
        "task": "scatter-sample-task-collect",
        "error": "scatter-sample-error-collect",
        "step": "scatter-sample-step-collect",
        "network": "scatter-sample-network-all",
        "waterfall": "scatter-sample-network-waterfall",
        "performance": "scatter-sample-performance-series",
    }
    out = {}
    for k, api in apis.items():
        j = ac.post_json(s, "aib-report-data/" + api, body=body)
        out[k] = j.get("data") if isinstance(j, dict) else None
    return out


def sample_brief(details, uid, st):
    """把单样本压成结构化摘要（给 Excel/JSON 用）"""
    task = details.get("task") or {}
    err = details.get("error") or {}
    steps = details.get("step") or []

    # 失败步骤：steps 里 status 非 0 的
    failed_steps = []
    if isinstance(steps, list):
        for sp in steps:
            try:
                status = int(sp.get("status") or 0)
            except (ValueError, TypeError):
                status = 0
            if status != 0:
                failed_steps.append({"index": sp.get("stepIndex"),
                                     "name": sp.get("title") or sp.get("stepName") or sp.get("name") or "",
                                     "status": status,
                                     "time_consume_ms": sp.get("timeConsume")})

    # 错误组计数
    groups = {}
    for key in ("timeout", "breakDown", "crash", "customError", "anr", "whiteScreen",
                "requestError", "slowRequest", "stepLongTime", "stepBigTraffic",
                "slowDNS", "slowTCP", "slowSSL", "processError"):
        v = err.get(key) or []
        if v:
            groups[key] = len(v)

    # 平台诊断描述（取第一条 timeout/breakDown 的）
    diagnosis = ""
    for key in ("timeout", "breakDown", "crash"):
        for v in (err.get(key) or []):
            ea = v.get("errorAnalysis") or {}
            if ea.get("description"):
                diagnosis = ea["description"]
                break
        if diagnosis:
            break

    # 网络错误 URL（去重）
    net_errors = []
    seen = set()
    for key, vals in err.items():
        if not isinstance(vals, list):
            continue
        for v in vals:
            ea = v.get("errorAnalysis") or {}
            for ne in (ea.get("networkError") or []):
                url = ne.get("requestUrl", "")
                if url and url not in seen:
                    seen.add(url)
                    net_errors.append({"url": url, "http_code": ne.get("httpCode"),
                                       "response_ms": ne.get("responseTime")})

    return {
        "uid": uid, "st": st,
        "time": datetime.fromtimestamp(st / 1000, CST).strftime("%Y-%m-%d %H:%M:%S"),
        "task_name": task.get("taskName", ""),
        "app_version": task.get("appVersion", ""),
        "device": task.get("hdModel", ""),
        "task_status": task.get("taskStatus"),
        "duration_ms": int((task.get("et") or 0) - (task.get("st") or 0)),
        "failed_steps": failed_steps,
        "error_groups": groups,
        "diagnosis": diagnosis,
        "network_errors": net_errors[:12],
        "sample_url": (f"https://wukong1.tingyun.com/aib-web#/single-sample2/"
                       f"{uid}/{st-1800000}/{st+1800000}/1"),
    }


def cmd_analyze(args):
    uids = load_json(args.uids)
    s, ac = get_session(args.state, args.username, args.password)

    samples = uids.get("samples", [])
    fails = [x for x in samples if x.get("status") in ("timeout", "crash_fail")]
    oks = [x for x in samples if x.get("status") in ("normal", "process_error")]
    log(f"总样本 {len(samples)}，失败 {len(fails)}，成功 {len(oks)}")

    # 1) 基线：先读一个成功样本（默认取最近一个 process_error/normal）
    baseline = None
    if args.baseline_uid and args.baseline_st:
        b_uid, b_st = args.baseline_uid, args.baseline_st
    elif oks:
        # 基线优先 normal；没有则取 process_error 中耗时最短的（最干净的成功样本）
        normals = [x for x in oks if x.get("status") == "normal"]
        pool = normals or sorted(oks, key=lambda x: x.get("ut") or 0)
        b = pool[0]
        b_uid, b_st = b["taskUID"], b["st"]
    else:
        b_uid = b_st = None
    if b_uid:
        log(f"读取基线样本 {b_uid[:16]}... @ {b_st}")
        try:
            d = read_sample_details(s, ac, b_uid, b_st)
            baseline = sample_brief(d, b_uid, b_st)
            baseline["task_id"] = next((x.get("task_id") for x in samples
                                        if x.get("taskUID") == b_uid), None)
        except Exception as e:
            log(f"基线读取失败：{e}")

    # 2) 失败样本按类型分类（errName 优先，回退 status）
    by_type = defaultdict(list)
    for x in fails:
        typ = x.get("errName") or ("崩溃" if x["status"] == "crash_fail" else "超时")
        by_type[typ].append(x)
    log(f"失败类型：{ {k: len(v) for k, v in by_type.items()} }")

    results = []
    for typ, group in by_type.items():
        log(f"分析类型「{typ}」（{len(group)} 个）")
        reps = []
        # 每类取代表样本（最多 max-per-type 个，按时间分散取）
        step = max(1, len(group) // args.max_per_type)
        picked = group[::step][:args.max_per_type]
        for x in picked:
            try:
                d = read_sample_details(s, ac, x["taskUID"], x["st"])
                brief = sample_brief(d, x["taskUID"], x["st"])
                brief["task_id"] = x.get("task_id")
                reps.append(brief)
            except Exception as e:
                log(f"  样本 {x['taskUID'][:12]} 读取失败：{e}")
        results.append({
            "type": typ,
            "count": len(group),
            "samples": [{"uid": x["taskUID"], "st": x["st"], "time": x["time"],
                         "ut": x["ut"], "sample_url": x["sample_url"],
                         "task_id": x.get("task_id")} for x in group],
            "task_ids": sorted({x.get("task_id") for x in group
                                if x.get("task_id") is not None}),
            "representatives": reps,
            "analysis": build_type_analysis(typ, group, reps, baseline),
            "root_cause": extract_root_cause(typ, reps),
        })

    out = {
        "task_id": uids.get("task_id"),
        "task_ids": uids.get("task_ids") or sorted({x.get("task_id") for x in samples
                                                    if x.get("task_id") is not None}),
        "range": {"begin": args.begin, "end": args.end} if args.begin else {},
        "total_failed": len(fails),
        "summary": {k: len(v) for k, v in by_type.items()},
        "baseline": baseline,
        "types": results,
        "overall": build_overall(results, baseline, len(fails), len(samples)),
    }
    save_json(out, args.out)
    print(f"\n===== 失败单样本分类汇总 =====")
    print(f"失败 {len(fails)} 个，分 {len(by_type)} 类：{out['summary']}")
    if baseline:
        print(f"基线样本：{baseline['time']} {baseline['task_name']}（正常态参照）")
    for r in results:
        print(f"\n[{r['type']}] ×{r['count']}")
        print(f"  根因：{r['root_cause']}")
    print(f"\n完整分析 -> {args.out}")
    return out


def extract_root_cause(typ, reps):
    """从代表样本里提取一句话根因"""
    if not reps:
        return "未取到代表样本，无法归因"
    r = reps[0]
    parts = []
    if r.get("failed_steps"):
        fs = r["failed_steps"][0]
        parts.append(f"失败步骤「{fs['name'] or fs['index']}」")
    if r.get("diagnosis"):
        parts.append(r["diagnosis"].replace("监测设备在执行该步骤时的", ""))
    if r.get("network_errors"):
        codes = sorted({str(x.get("http_code")) for x in r["network_errors"]})
        parts.append("关联请求 HTTP " + "/".join(codes))
    return "；".join(parts) if parts else "见逐类分析"


def build_type_analysis(typ, group, reps, baseline):
    """生成某一失败类型的具体失败分析（Markdown 段落）"""
    L = []
    add = L.append
    add(f"#### {typ}（{len(group)} 个样本）")
    add("")
    add(f"- 发生时间：{', '.join(x['time'] for x in group[:5])}"
        + (f" 等 {len(group)} 次" if len(group) > 5 else ""))
    if not reps:
        add("- 未取到代表样本详情")
        return "\n".join(L)
    r = reps[0]
    add(f"- 代表样本耗时：{r['duration_ms']:,} ms（基线"
        + (f"{baseline['duration_ms']:,} ms" if baseline and baseline.get('duration_ms') else "—") + "）")
    if r.get("failed_steps"):
        names = "、".join(f"步骤 {fs['index']}「{fs['name']}」" for fs in r["failed_steps"][:3])
        add(f"- 失败步骤：{names}")
    if r.get("diagnosis"):
        add(f"- 平台诊断：{r['diagnosis']}")
    add(f"- 错误构成：{', '.join(f'{k}×{v}' for k, v in r.get('error_groups', {}).items())}")
    nets = r.get("network_errors", [])
    if nets:
        add("- 关联网络错误（去重）：")
        for ne in nets[:6]:
            add(f"  - `{ne['url']}` → HTTP {ne['http_code']}，响应 {ne['response_ms']}ms")
    # 基线对比
    if baseline:
        add(f"- 与基线对比：基线任务状态 {baseline.get('task_status')}、"
            f"错误构成 {', '.join(f'{k}×{v}' for k, v in baseline.get('error_groups', {}).items()) or '无'}；"
            "本类样本在此基础上叠加了失败步骤。")
    return "\n".join(L)


def build_overall(results, baseline, total_failed, total_samples):
    L = []
    add = L.append
    add("### 失败单样本总体分析")
    add("")
    add(f"- 全周期 {total_samples} 个样本，失败 {total_failed} 个，"
        f"分 {len(results)} 类：" + "、".join(f"{r['type']} {r['count']} 个" for r in results))
    if baseline:
        add(f"- 正常基线：步骤全部走通，任务状态 {baseline.get('task_status')}，"
            f"耗时 {baseline.get('duration_ms', 0):,} ms；"
            f"但仍存在过程错误 {', '.join(f'{k}×{v}' for k, v in baseline.get('error_groups', {}).items()) or '无'}，"
            "说明过程问题（白屏/静态资源 404）是本应用的普遍背景，并非失败的直接原因。")
    add("- 各类根因见下方逐类分析；报告价值点在于区分『普遍过程问题』与『直接导致失败的步骤』。")
    return "\n".join(L)


def cmd_report(args):
    a = load_json(args.analysis)
    L = ["# 失败单样本分析报告", "", a.get("overall", ""), ""]
    for r in a.get("types", []):
        L.append(r.get("analysis", ""))
        L.append("")
    txt = "\n".join(L)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(txt)
    print(txt)
    print(f"\n报告 -> {args.out}")
    return txt


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("analyze", help="分类汇总+逐类分析，产出 failure_analysis.json")
    p1.add_argument("--uids", required=True)
    p1.add_argument("--state", required=True)
    p1.add_argument("--username", default="")
    p1.add_argument("--password", default="")
    p1.add_argument("--baseline-uid", default="")
    p1.add_argument("--baseline-st", type=int, default=0)
    p1.add_argument("--max-per-type", type=int, default=2)
    p1.add_argument("--begin", default="")
    p1.add_argument("--end", default="")
    p1.add_argument("--out", required=True)
    p1.set_defaults(func=cmd_analyze)

    p2 = sub.add_parser("report", help="把分析 JSON 渲染成 Markdown 报告")
    p2.add_argument("--analysis", required=True)
    p2.add_argument("--out", required=True)
    p2.set_defaults(func=cmd_report)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
