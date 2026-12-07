#!/usr/bin/env python3
"""听云 AIB 报告 · 单样本分析技能

两步：
  uids   按任务ID + 时间范围，从散点图拿所有样本及其状态色/uid/
         按状态过滤（timeout=黄色 / crash=红色 / error / process-error=紫色 / normal）
  detail 按 uid 读单样本完整内容（概览/错误分析/步骤/网络瀑布/性能序列），
         并自动做超时/失败归因，输出 Markdown 报告

状态色（用户 2026-12-07 确认）：
  #5ad8a6 绿 = 正常（无过程错误）
  #9270CA/#945FB9 紫 = 正常但有过程错误（网络错误/卡顿/白屏）
  #F6BD16 黄 = 超时（某步骤失败导致任务超时）
  #E8684A/#C0392B 红 = 崩溃或失败

用法：
  python3 aib_sample.py uids --task-id 8439 --begin 2026-12-05 --end 2026-12-07 \
      --state <state.json> --out uids.json [--status timeout]
  python3 aib_sample.py detail --uid <taskUID> --st <毫秒时间戳> \
      --state <state.json> --out detail.md
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CST = timezone(timedelta(hours=8))

# 状态色 → 含义
STATUS_MAP = {
    "#5AD8A6": "normal",       # 绿：正常无过程错误
    "#9270CA": "process_error",  # 紫：正常有过程错误
    "#945FB9": "process_error",  # 紫：另一色值
    "#F6BD16": "timeout",      # 黄：超时
    "#E8684A": "crash_fail",   # 红：崩溃/失败（文档值）
    "#E86452": "crash_fail",   # 红：崩溃（平台实测值，errName=崩溃(白屏,网络错误)）
    "#C0392B": "crash_fail",
}

# 散点图 cond 基模板（用户 2026-12-07 提供，实测可用）
SCATTER_COND = {
    "beginTime": 0, "beginTimestamp": 0,
    "charts": [
        {"intl": "", "key": "trend", "link": "report-data/trend", "title": "折线图"},
        {"intl": "", "key": "dimension", "link": "report-data/dimension", "title": "条形图"},
        {"intl": "", "key": "map", "link": "report-data/map", "title": "地图"},
        {"intl": "", "key": "scatter", "link": "report-data/scatter", "title": "散点图"},
    ],
    "currentChart": "scatter", "currentDimension": "", "currentIndicator": "ut",
    "currentMenu": "2-1", "cycle": 0,
    "dimensionFilter": {"cityIDs": [], "connectIDs": [], "deviceIDs": [],
                        "hdModelsIDs": [], "ispIDs": [], "osVersionsIDs": []},
    "endTime": 0, "endTimestamp": 0,
    "errorFilter": {"customErrors": [], "errorCodes": [], "processCodes": []},
    "relativeTime": 1440, "reportSort": "desc",
    "tableField": {"currentPageIndex": 1, "sizePerPage": 200},
    "tasks": [], "timeCount": 1440, "timeGranularity": 0,
    "timeGranularityMode": 0, "timeMode": 0, "timeTick": 60, "top": -1,
}


def log(msg):
    print(f"[aib_sample] {msg}", file=sys.stderr)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def get_session(args):
    sys.path.insert(0, HERE)
    import aib_collect as ac
    state = args.state or os.path.join(os.path.abspath(args.out), "state.json")
    s = ac.load_session(state)
    if not s:
        if not (args.username and args.password):
            sys.exit("[FATAL] 会话无效，需 --username/--password 或有效 --state")
        s = ac.login_cas(args.username, args.password, state)
    return s, ac


def ts_ms(date_str, end_of_day=False):
    dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=CST)
    if end_of_day:
        dt = dt + timedelta(days=1) - timedelta(milliseconds=1)
    return int(dt.timestamp() * 1000)


# ───────────── uids ─────────────
def cmd_uids(args):
    s, ac = get_session(args)
    cond = json.loads(json.dumps(SCATTER_COND))
    cond["beginTime"] = ts_ms(args.begin)
    cond["endTime"] = ts_ms(args.end, end_of_day=True)
    steps = list(range(args.steps))
    cond["tasks"] = [{"allStepIndexList": steps, "keyStepIndexList": steps,
                      "stepIndexList": [], "taskID": args.task_id}]
    # 散点图（拿 uid + 状态色）；表格（拿每个样本的 st/errName 等）
    chart = ac.post_json(s, "report-data/scatter/task/chart-json-original/single-1",
                         form={"jsonCondition": json.dumps(cond, ensure_ascii=False)})
    table = ac.post_json(s, "report-data/scatter/task/table-json-table/single-1",
                         form={"jsonCondition": json.dumps(cond, ensure_ascii=False)})

    samples = []
    for color, pts in (chart.get("data") or {}).items():
        for p in pts:
            ts, ut, uid = p[0], p[1], p[2]
            samples.append({
                "taskUID": uid, "st": ts, "ut": ut,
                "status": STATUS_MAP.get(color.upper(), "unknown"),
                "color": color,
                "time": datetime.fromtimestamp(ts / 1000, CST).strftime("%Y-%m-%d %H:%M:%S"),
                "sample_url": (f"https://wukong1.tingyun.com/aib-web#/single-sample2/"
                               f"{uid}/{int(ts)-1800000}/{int(ts)+1800000}/1"),
            })
    samples.sort(key=lambda x: x["st"])
    # 表格行按 uid 补充状态字段
    trows = {r.get("taskUID"): r for r in (table.get("data") or {}).get("tableRow", [])}
    for sm in samples:
        r = trows.get(sm["taskUID"], {})
        sm["errName"] = r.get("errName", "")
        sm["statusReason"] = r.get("statusReason", "")
        sm["availability"] = r.get("availability", "")
        sm["networkErrorRate"] = r.get("networkErrorRate", "")

    if args.status:
        samples = [x for x in samples if x["status"] == args.status]

    out = {
        "task_id": args.task_id, "begin": args.begin, "end": args.end,
        "total_samples": len(samples),
        "status_summary": {},
        "samples": samples,
    }
    for sm in samples:
        out["status_summary"][sm["status"]] = out["status_summary"].get(sm["status"], 0) + 1
    save_json(out, args.out)

    print(f"\n===== 任务 {args.task_id} 样本清单（{args.begin}~{args.end}）=====")
    print(f"共 {len(samples)} 个样本，状态分布：{out['status_summary']}")
    for sm in samples[:30]:
        print(f"  [{sm['status']:<14}] {sm['time']}  ut={int(sm['ut'])}ms  uid={sm['taskUID'][:16]}...")
    if len(samples) > 30:
        print(f"  ... 其余 {len(samples)-30} 个见 {args.out}")
    print(f"\n完整清单 -> {args.out}")
    return out


# ───────────── detail ─────────────
def cmd_detail(args):
    s, ac = get_session(args)
    uid = args.uid
    st = args.st
    if not st:
        sys.exit("[FATAL] 需 --st（样本毫秒时间戳）；从 uids 子命令的输出里取")
    pad = 1800000  # ±30 分钟（平台单样本 URL 规则）
    apis = {
        "task": "scatter-sample-task-collect",
        "error": "scatter-sample-error-collect",
        "step": "scatter-sample-step-collect",
        "network": "scatter-sample-network-all",
        "waterfall": "scatter-sample-network-waterfall",
        "performance": "scatter-sample-performance-series",
    }
    details = {}
    body = {"taskUID": uid, "st": st - pad, "et": st + pad}
    for key, api in apis.items():
        j = ac.post_json(s, "aib-report-data/" + api, body=body)
        details[key] = j.get("data") if isinstance(j, dict) else None
        log(f"{api}: {type(details[key]).__name__}")

    # 原始数据落盘
    raw = os.path.splitext(args.out)[0] + "_raw.json"
    save_json(details, raw)

    report = analyze_sample(details, uid, st)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(report)
    print(report)
    print(f"\n原始详情 -> {raw}")
    print(f"归因报告 -> {args.out}")
    return report


def fmt(v, n=1):
    try:
        return f"{float(v):.{n}f}"
    except (ValueError, TypeError):
        return str(v or "—")


def analyze_sample(details, uid, st):
    """把单样本各维度数据整理成超时/失败归因报告"""
    L = []
    add = L.append
    task = details.get("task") or {}
    err = details.get("error") or {}
    steps = details.get("step") or {}

    add("# 单样本分析报告")
    add("")
    add(f"- 样本 UID：`{uid}`")
    add(f"- 单样本链接：https://wukong1.tingyun.com/aib-web#/single-sample2/{uid}/{st-1800000}/{st+1800000}/1")
    add(f"- 发生时间：{datetime.fromtimestamp(st/1000, CST).strftime('%Y-%m-%d %H:%M:%S')}")
    add(f"- 任务：{task.get('taskName','—')}（taskID {task.get('taskID','—')}，脚本 {task.get('scriptName','—')}）")
    add(f"- 应用：{task.get('appName','—')} {task.get('appVersion','—')}（{task.get('appBundleID','—')}）")
    add(f"- 设备：{task.get('hdModel','—')} · iOS {task.get('os','') or '—'} · 节点组 {task.get('groupID','—')}")
    ts_status = task.get('taskStatus')
    status_txt = {0: '成功', 1: '失败'}.get(ts_status, str(ts_status))
    add(f"- 任务状态：{status_txt}（taskStatus={ts_status}）")
    add(f"- 耗时：{fmt(task.get('et',0)-task.get('st',0),0) if task.get('et') else '—'} ms（脚本内数据）")
    add("")

    # 错误分析
    add("## 错误定位")
    add("")
    if not err:
        add("- 错误采集数据为空")
    else:
        # 超时
        for key, label in [("timeout", "超时"), ("breakDown", "中断"),
                           ("customError", "自定义错误"), ("anr", "ANR"),
                           ("whiteScreen", "白屏")]:
            vals = err.get(key) or []
            if not vals:
                continue
            add(f"### {label}（{len(vals)} 项）")
            for v in vals:
                ea = v.get("errorAnalysis") or {}
                add(f"- 步骤 {v.get('stepIndex')}「{v.get('stepName','—')}」"
                    + (f"，value={v.get('value')}" if v.get("value") else ""))
                if ea.get("description"):
                    add(f"  - 平台诊断：{ea['description']}")
                for ne in (ea.get("networkError") or [])[:5]:
                    add(f"  - 网络错误：{ne.get('requestUrl','')} → HTTP {ne.get('httpCode')} "
                        f"响应 {ne.get('responseTime')}ms")
        # 请求错误
        reqerr = err.get("requestError") or []
        if reqerr:
            add(f"### 请求错误（{len(reqerr)} 项）")
            for v in reqerr:
                for ne in ((v.get("errorAnalysis") or {}).get("networkError") or []):
                    add(f"- 步骤「{v.get('stepName','—')}」：{ne.get('requestUrl','')} "
                        f"→ HTTP {ne.get('httpCode')}，响应 {ne.get('responseTime')}ms，"
                        f"DNS {ne.get('dnsTime')} / 建连 {ne.get('connectTime')} / SSL {ne.get('sslTime')} / 首包 {ne.get('firstPacketTime')}ms")
        # 慢请求 / 长步骤 / 大流量
        for key, label in [("slowRequest", "慢请求"), ("stepLongTime", "耗时长的步骤"),
                           ("stepBigTraffic", "大流量步骤"), ("slowDNS", "慢 DNS"),
                           ("slowTCP", "慢建连"), ("slowSSL", "慢 SSL")]:
            vals = err.get(key) or []
            if not vals:
                continue
            add(f"### {label}（{len(vals)} 项）")
            for v in vals:
                add(f"- 步骤 {v.get('stepIndex')}「{v.get('stepName','—')}」"
                    + (f"，value={v.get('value')}" if v.get("value") else ""))
                ea = v.get("errorAnalysis") or {}
                for nr in (ea.get("networkSlow") or ea.get("networkTrafficTop") or [])[:5]:
                    add(f"  - {nr.get('requestUrl','')} → 响应 {nr.get('responseTime')}ms "
                        f"(首包 {nr.get('firstPacketTime')}ms, HTTP {nr.get('httpCode')})")
        add("")

    # 步骤级
    add("## 步骤执行")
    add("")
    if isinstance(steps, list):
        for s in steps:
            nm = s.get('stepName') or s.get('name') or s.get('title') or '—'
            add(f"- 步骤 {s.get('stepIndex')}「{nm}」："
                f"耗时 {fmt(s.get('ut') or s.get('stepUt'),0)}ms，状态 {s.get('status','—')}")
    elif isinstance(steps, dict):
        for k, v in list(steps.items())[:20]:
            add(f"- {k}: {str(v)[:120]}")
    add("")

    # 网络瀑布摘要
    wf = details.get("waterfall") or {}
    if wf:
        add("## 网络瀑布图")
        add("")
        if isinstance(wf, dict):
            add(f"- 瀑布数据键：{list(wf.keys())[:10]}")
            # 尝试提取请求列表
            for k, v in wf.items():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    add(f"- {k}：{len(v)} 条请求记录")
                    for r in v[:8]:
                        add(f"  - {r.get('url') or r.get('requestUrl','')} "
                            f"响应 {r.get('responseTime') or r.get('duration','')}ms "
                            f"HTTP {r.get('httpCode') or r.get('status','')}")
                    break
        add("")

    add("## 归因结论")
    add("")
    # 基于已有信息给结构化结论，不做主观臆断
    to_vals = (err.get("timeout") or [])
    if to_vals:
        v = to_vals[0]
        ea = v.get("errorAnalysis") or {}
        desc = ea.get("description", "")
        if desc:
            add(f"1. 平台诊断：{desc}")
        add(f"2. 超时发生在步骤 {v.get('stepIndex')}「{v.get('stepName','—')}」，"
            "由步骤等待判定元素超时触发，任务整体判失败。")
        if not (ea.get("networkSlow") or ea.get("networkError")):
            add("3. 该步骤未捕获到慢请求或网络错误 → 超时主因不是网络传输，"
                "更可能是页面状态/元素未达预期（脚本判定等待超时）。")
        else:
            add("3. 该步骤捕获到慢请求/网络错误 → 超时与网络环节相关，见上方明细。")
    reqerr = err.get("requestError") or []
    if reqerr:
        ne = ((reqerr[0].get("errorAnalysis") or {}).get("networkError") or [{}])[0]
        url = ne.get("requestUrl", "")
        note = "（容器内健康检查地址，通常不影响业务判定）" if "127.0.0.1" in url else ""
        add(f"4. 存在请求错误：{url} HTTP {ne.get('httpCode')} {note}".rstrip())
    add("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def auth(p):
        p.add_argument("--username", default=os.environ.get("AIB_USERNAME", ""))
        p.add_argument("--password", default=os.environ.get("AIB_PASSWORD", ""))
        p.add_argument("--state", default="")

    p1 = sub.add_parser("uids", help="按任务+时间列出样本uid与状态")
    auth(p1)
    p1.add_argument("--task-id", type=int, required=True)
    p1.add_argument("--begin", required=True)
    p1.add_argument("--end", required=True)
    p1.add_argument("--steps", type=int, default=17)
    p1.add_argument("--status", choices=["normal", "process_error", "timeout", "crash_fail"],
                    help="只输出指定状态")
    p1.add_argument("--out", required=True)
    p1.set_defaults(func=cmd_uids)

    p2 = sub.add_parser("detail", help="按uid读单样本并自动归因")
    auth(p2)
    p2.add_argument("--uid", required=True)
    p2.add_argument("--st", type=int, required=True, help="样本毫秒时间戳")
    p2.add_argument("--out", required=True)
    p2.set_defaults(func=cmd_detail)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
