#!/usr/bin/env python3
"""听云 AIB 报告 · 技能一：查询 / 下载 / 整理平台数据

用户输入：账号密码 + （任务名 | 任务ID | 应用名）+ 时间范围。
产出：一份详细数据报告 data_report.md（对话可读）+ summary.json（下游唯一数据源）+ 原始 JSON。

子命令：
  list        列出应用及其下任务（供用户确认选哪个），产出 task_list.json
  fetch       采集指定任务/应用的指定时间范围数据 -> summary.json + data_report.md
  import-xlsx 平台导出的 xlsx 明细聚合（网络错误等）
  read-deck   成品 PPT 回读，抽数值锚点与视觉规格

零硬编码路径：所有输入输出走参数。依赖 requests / openpyxl / python-pptx。
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))


def log(msg):
    print(f"[aib_data] {msg}", file=sys.stderr)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    log(f"written {path}")


# ───────────────────────── list ─────────────────────────
def cmd_list(args):
    """列出应用及其下任务（不采集），产出 task_list.json，供用户确认选择"""
    collect = os.path.join(HERE, "aib_collect.py")
    run_dir = os.path.abspath(args.out)
    os.makedirs(run_dir, exist_ok=True)
    cmd = [sys.executable, collect, "--list-only", "--out", run_dir]
    if args.username:
        cmd += ["--username", args.username]
    if args.password:
        cmd += ["--password", args.password]
    if args.state:
        cmd += ["--state", args.state]
    for name in args.app_name:
        cmd += ["--app-name", name]
    for name in args.task_name:
        cmd += ["--task-name", name]
    if not getattr(args, "no_probe", False):
        cmd += ["--probe-data", "--probe-days", str(getattr(args, "probe_days", 180))]
    log("list: " + " ".join(cmd))
    subprocess.run(cmd, check=True)
    lpath = os.path.join(run_dir, "task_list.json")
    if os.path.isfile(lpath):
        d = load_json(lpath)
        # 同时把清单打印到 stdout，便于对话直接读取
        pr = d.get("data_probe_range") or {}
        print("\n===== 应用 / 任务清单 =====")
        print(f"平台任务总数：{d.get('total_tasks_on_platform', '?')}"
              + (f"　数据探测窗口：{pr.get('begin')} ～ {pr.get('end')}" if pr else ""))
        osname = {1: "iOS", 2: "Android"}
        for ap_ in d.get("apps", []):
            ts = ap_["tasks"]
            nd = [t for t in ts if t.get("has_data")]
            print(f"\n[{ap_['app_id']}] {ap_['app_name']}  "
                  f"({len(ts)} 个任务，{len(nd)} 个有数据)" if pr else
                  f"\n[{ap_['app_id']}] {ap_['app_name']}  ({len(ts)} 个任务)")
            for t in ts:
                has = t.get("has_data")
                mark = ("有数据 " + str(t.get("point_total", 0)) + " 点"
                        + (f"　{t.get('first_date')}~{t.get('last_date')}" if t.get("first_date") else "")
                        if has else ("无数据" if pr else ""))
                print(f"    {t['id']}\t{t['name']}\t{osname.get(t['os'], t['os'])}"
                      f"\t{t['steps']} 步\t{mark}")
        if pr:
            print("\n选择规则：只选「有数据」的任务；多选用 --task-id 重复传入。")
        print(f"\n完整清单 -> {lpath}")
    return lpath


# ───────────────────────── fetch ─────────────────────────
def cmd_fetch(args):
    """采集指定任务/应用 + 时间范围，产出 summary.json + data_report.md"""
    collect = os.path.join(HERE, "aib_collect.py")
    analyze = os.path.join(HERE, "aib_analyze.py")
    run_dir = os.path.abspath(args.out)
    data_dir = os.path.join(run_dir, "data")
    os.makedirs(data_dir, exist_ok=True)

    cmd = [sys.executable, collect,
           "--begin", args.begin, "--end", args.end, "--out", run_dir]
    if args.username:
        cmd += ["--username", args.username]
    if args.password:
        cmd += ["--password", args.password]
    if args.state:
        cmd += ["--state", args.state]
    for tid in args.task_id:
        cmd += ["--task-id", str(tid)]
    for name in args.task_name:
        cmd += ["--task-name", name]
    for name in args.app_name:
        cmd += ["--app-name", name]
    if args.all:
        cmd += ["--all"]
    log("fetch: " + " ".join(cmd))
    subprocess.run(cmd, check=True)

    summary_path = args.summary or os.path.join(run_dir, "summary.json")
    cmd2 = [sys.executable, analyze,
            "--data", run_dir, "--begin", args.begin, "--end", args.end,
            "--out", summary_path]
    log("analyze: " + " ".join(cmd2))
    subprocess.run(cmd2, check=True)

    # 生成详细数据报告（对话可读）
    summary = load_json(summary_path)
    report_path = os.path.join(run_dir, "data_report.md")
    generate_data_report(summary, data_dir, args.begin, args.end, report_path)

    # ── 采集样本 uid（散点图），供用户下钻与报告引用 ──
    sample_script = os.path.join(HERE, "aib_sample.py")
    uid_files = []
    if os.path.isfile(sample_script):
        for t in summary.get("tasks", []):
            tid = t.get("id")
            if not tid or int(_num(t.get("pointTotal"))) == 0:
                continue
            uid_path = os.path.join(run_dir, f"uids_{tid}.json")
            cmd3 = [sys.executable, sample_script, "uids",
                    "--task-id", str(tid), "--begin", args.begin, "--end", args.end,
                    "--steps", str(t.get("stepCount") or 17),
                    "--out", uid_path]
            state_path = args.state or os.path.join(run_dir, "state.json")
            cmd3 += ["--state", state_path]
            if args.username:
                cmd3 += ["--username", args.username]
            if args.password:
                cmd3 += ["--password", args.password]
            try:
                log(f"uids task {tid}")
                subprocess.run(cmd3, check=True, stdout=subprocess.DEVNULL)
                if os.path.isfile(uid_path):
                    uid_files.append(uid_path)
            except Exception as e:
                log(f"uids task {tid} 失败（跳过样本清单）：{e}")
    # 合并多任务 uid 清单
    uids_merged = None
    if uid_files:
        uids_merged = {"task_id": "multi", "total_samples": 0,
                       "status_summary": {}, "samples": []}
        for f in uid_files:
            d = load_json(f)
            try:
                tid = int(os.path.basename(f).replace("uids_", "").replace(".json", ""))
            except ValueError:
                tid = d.get("task_id")
            uids_merged["total_samples"] += d.get("total_samples", 0)
            for k, v in d.get("status_summary", {}).items():
                uids_merged["status_summary"][k] = uids_merged["status_summary"].get(k, 0) + v
            for sm_ in d.get("samples", []):
                sm_["task_id"] = tid
            uids_merged["samples"].extend(d.get("samples", []))
        uids_merged["task_ids"] = sorted({x.get("task_id") for x in uids_merged["samples"]
                                          if x.get("task_id") is not None})
        save_json(uids_merged, os.path.join(run_dir, "uids_all.json"))

    # ── 失败单样本分类分析（有失败样本才做）：先基线再逐类分析 ──
    analysis_path = None
    failure_script = os.path.join(HERE, "aib_failure_analysis.py")
    if uids_merged and uids_merged.get("status_summary", {}).get("timeout", 0) + \
            uids_merged.get("status_summary", {}).get("crash_fail", 0) > 0:
        if os.path.isfile(failure_script):
            analysis_path = os.path.join(run_dir, "failure_analysis.json")
            state_path = args.state or os.path.join(run_dir, "state.json")
            cmd5 = [sys.executable, failure_script, "analyze",
                    "--uids", os.path.join(run_dir, "uids_all.json"),
                    "--state", state_path,
                    "--begin", args.begin, "--end", args.end,
                    "--out", analysis_path]
            if args.username:
                cmd5 += ["--username", args.username]
            if args.password:
                cmd5 += ["--password", args.password]
            try:
                log("failure analysis: " + " ".join(cmd5))
                subprocess.run(cmd5, check=True, stdout=subprocess.DEVNULL)
            except Exception as e:
                log(f"失败分析跳过：{e}")
                analysis_path = None

    # ── 双产物导出：用户可读 Excel + agent 数据（含失败分析）──
    excel_path = os.path.join(run_dir, "采集数据_用户可读.xlsx")
    agent_data_path = os.path.join(run_dir, "agent_data.json")
    export_script = os.path.join(HERE, "aib_export.py")
    if os.path.isfile(export_script):
        cmd4 = [sys.executable, export_script,
                "--summary", summary_path,
                "--begin", args.begin, "--end", args.end,
                "--excel", excel_path, "--agent-data", agent_data_path]
        if uids_merged:
            cmd4 += ["--uids", os.path.join(run_dir, "uids_all.json")]
        if analysis_path:
            cmd4 += ["--failure", analysis_path]
        log("export: " + " ".join(cmd4))
        subprocess.run(cmd4, check=True)

    # ── 报告增强采集（依赖 agent_data.json，必须在导出之后）──
    # 任务范围 = 本次实际采到数据的任务；多任务时一次传入，enrich 内部合并
    enrich_script = os.path.join(HERE, "aib_enrich.py")
    enrich_ids = [int(t["id"]) for t in summary.get("tasks", [])
                  if t.get("id") and int(_num(t.get("pointTotal"))) > 0]
    enrich_path = os.path.join(run_dir, "enrich.json")
    if enrich_ids and os.path.isfile(enrich_script):
        cmd_e = [sys.executable, enrich_script, "--run", run_dir,
                 "--state", args.state or os.path.join(run_dir, "state.json"),
                 "--out", enrich_path]
        for tid in enrich_ids:
            cmd_e += ["--task-id", str(tid)]
        try:
            log("enrich: " + " ".join(cmd_e))
            subprocess.run(cmd_e, check=True, stdout=subprocess.DEVNULL)
        except Exception as e:
            log(f"enrich 跳过：{e}")

    # 把关键数字摘要打到 stdout，对话可直接读到
    print_brief(summary, data_dir)
    print(f"\n详细数据报告 -> {report_path}")
    print(f"汇总数据（唯一数据源） -> {summary_path}")
    print(f"用户可读 Excel -> {excel_path}")
    print(f"Agent 数据（出报告用，含失败分析） -> {agent_data_path}")
    if analysis_path:
        print(f"失败单样本分析 -> {analysis_path}")
    if os.path.isfile(enrich_path):
        print(f"增强数据（设备/请求错误/性能） -> {enrich_path}")
    return summary_path


# ───────────────────────── 详细数据报告 ─────────────────────────
def _num(v, default=0.0):
    try:
        return float(v)
    except (ValueError, TypeError):
        return default


def read_network_rows(data_dir, task_id=None):
    """读 trend_network_*.json 的 tableRow；指定 task_id 时只读该文件"""
    import glob
    if not data_dir or not os.path.isdir(data_dir):
        return []
    if task_id is not None:
        paths = [os.path.join(data_dir, f"trend_network_{task_id}.json")]
    else:
        paths = sorted(glob.glob(os.path.join(data_dir, "trend_network_*.json")))
    rows = []
    for p in paths:
        if not os.path.isfile(p):
            continue
        try:
            d = load_json(p)
            rs = (d.get("data") or {}).get("tableRow", []) if isinstance(d, dict) else []
            rows.extend(rs)
        except Exception:
            pass
    return rows


def count_key_steps(data_dir, task_id=None):
    """数关键业务步骤：优先 task_detail.json 的 steps[].text，回退 tasks.json 的 steps[].keyStep。
    两者可能都不在（采集只写部分文件），返回 None 让调用方回退 summary 的 keyStep。"""
    import re
    # 优先 task_detail.json
    p = os.path.join(data_dir, "task_detail.json")
    if os.path.isfile(p):
        try:
            d = load_json(p)
            steps = ((d.get("data") or {}).get("steps", [])) if isinstance(d.get("data"), dict) else []
            n = sum(1 for s in steps if re.search(r"keyStep\s*:\s*true", s.get("text", "") or ""))
            if n:
                return n
        except Exception:
            pass
    # 回退 tasks.json（按 task_id 精确取该任务）
    tp = os.path.join(data_dir, "tasks.json")
    if os.path.isfile(tp):
        try:
            tasks = load_json(tp)
            if task_id is not None:
                tasks = [t for t in tasks if t.get("id") == task_id]
            for t in tasks:
                n = sum(1 for s in (t.get("steps") or []) if s.get("keyStep") is True)
                if n:
                    return n
        except Exception:
            pass
    return None


def generate_data_report(summary, data_dir, begin, end, out):
    """把 summary.json + 原始 JSON 展开成一份详细数据报告（Markdown）"""
    lines = []
    add = lines.append
    rng = summary.get("range", {})
    add(f"# 听云 AIB 平台数据详报")
    add(f"\n- 查询周期：{begin} ～ {end}")
    add(f"- 生成时间：{summary.get('generatedAt', '')}")
    add(f"- 任务数：{len(summary.get('tasks', []))}")

    def fmt(v, n=2):
        return f"{_num(v):.{n}f}"

    for t in summary.get("tasks", []):
        add(f"\n## 任务：{t.get('name', '—')}（ID {t.get('id', '—')}，{t.get('osName', '—')}）")
        add(f"\n### 总体可用性")
        pts_report = int(_num(t.get("pointTotal")))
        if pts_report == 0:
            add("- **该周期平台无采样数据**（0 个时段），无法计算可用性")
        else:
            add(f"- 加权可用性（主口径 Σ成功/Σ总）：**{fmt(t.get('availabilityWeighted'))}%**")
            add(f"- 算术平均可用性（仅对照）：{fmt(t.get('availabilityAvg'))}%")
            add(f"- 最低单点可用性：{fmt(t.get('availabilityMin'))}%")
        add(f"- 探测点次：总 {int(_num(t.get('pointTotal')))} / "
            f"成功 {int(_num(t.get('pointSucc')))} / "
            f"失败 {int(_num(t.get('pointErr')))} / "
            f"超时 {int(_num(t.get('pointTimeout')))}")
        add(f"- 业务步骤：{t.get('stepCount', '—')}（覆盖 {t.get('stepsCovered', '—')}）")

        buckets = t.get("buckets", [])
        add(f"\n### 分时段明细（{len(buckets)} 个时段）")
        add("| 时段 | 可用性 | 点次(总/成功/失败) | 耗时ms | 启动ms | CPU% | 内存MB | 丢帧% |")
        add("|---|---|---|---|---|---|---|---|")
        for b in buckets:
            add(f"| {b.get('period','')} | {fmt(b.get('availability'))}% | "
                f"{int(_num(b.get('pointTotal')))}/{int(_num(b.get('pointSucc')))}/"
                f"{int(_num(b.get('pointErr')))} | {int(_num(b.get('ut')))} | "
                f"{fmt(b.get('launch'),1)} | {fmt(b.get('cpu'))} | "
                f"{fmt(b.get('mem'),1)} | {fmt(b.get('flr'))} |")

        monthly = t.get("monthly", {}) or {}
        if monthly:
            add(f"\n### 按月汇总")
            add("| 月份 | 加权可用性 | 点次 |")
            add("|---|---|---|")
            for k, v in sorted(monthly.items()):
                if isinstance(v, dict):
                    add(f"| {k} | {fmt(v.get('availabilityWeighted'))}% | "
                        f"{int(_num(v.get('pointTotal')))} |")
                else:
                    add(f"| {k} | {v} |")

        # ── 网络数据（从 trend_network_*.json 读取）──
        net_rows = read_network_rows(data_dir, t.get("id"))
        add(f"\n### 网络数据（{len(net_rows)} 个时段）")
        if net_rows:
            tot_req = sum(_num(r.get("requestCount")) for r in net_rows)
            tot_err = sum(_num(r.get("requestErrCount")) for r in net_rows)
            add(f"- 请求总数：**{int(tot_req)}**　错误总数：**{int(tot_err)}**　"
                f"错误率：{fmt(tot_err / tot_req * 100 if tot_req else 0, 3)}%")
            add("| 时段 | DNS ms | 建连 ms | SSL ms | 首包 ms | 响应 ms | 请求数 | 错误数 | 错误率% |")
            add("|---|---|---|---|---|---|---|---|---|")
            for r in net_rows:
                add(f"| {r.get('period','')} | {fmt(r.get('dnsTime'))} | "
                    f"{fmt(r.get('connectTime'))} | {fmt(r.get('sslTime'))} | "
                    f"{fmt(r.get('firstPacketTime'))} | {fmt(r.get('responseTime'))} | "
                    f"{int(_num(r.get('requestCount')))} | {int(_num(r.get('requestErrCount')))} | "
                    f"{fmt(r.get('requestErrPercent'))} |")
            # 分段汇总
            add("\n网络分段汇总（全周期均值 / 最小 / 最大，ms）：")
            add("| 指标 | 均值 | 最小 | 最大 |")
            add("|---|---|---|---|")
            for key, label in [("dnsTime", "DNS 解析"), ("connectTime", "TCP 建连"),
                               ("sslTime", "SSL 握手"), ("firstPacketTime", "首包时间"),
                               ("responseTime", "响应时间")]:
                vals = [_num(r.get(key)) for r in net_rows if r.get(key) not in (None, "")]
                if vals:
                    add(f"| {label} | {fmt(sum(vals)/len(vals))} | {fmt(min(vals))} | {fmt(max(vals))} |")
        else:
            add("- 该周期平台无网络采样数据")

    steps = summary.get("steps", [])
    add(f"\n## 步骤级数据（{len(steps)} 个步骤，keyStep=true 为关键业务）")
    add("| 步骤 | 关键 | 点次 | 可用性 | 失败/超时 | 平均耗时ms | 最大ms | 错误率 |")
    add("|---|---|---|---|---|---|---|---|")
    for s in steps:
        add(f"| {s.get('stepName','—')} | {'是' if s.get('keyStep') else '否'} | "
            f"{int(_num(s.get('pointTotal')))} | {fmt(s.get('availabilityWeighted'))}% | "
            f"{int(_num(s.get('pointErr')))}/{int(_num(s.get('pointTimeout')))} | "
            f"{fmt(s.get('utAvg'),1)} | {fmt(s.get('utMax'),1)} | {fmt(s.get('errRate'))}% |")

    alarms = summary.get("alarms", [])
    add(f"\n## 警报（共 {len(alarms)} 条）")
    if alarms:
        for a in alarms[:50]:
            add(f"- {a.get('name','—')} | 级别 {a.get('alarmLevel','—')} | "
                f"{a.get('time','')} | {a.get('content','')[:80]}")
    else:
        add("- 无警报记录")

    ds = summary.get("durationStats", {}) or {}
    add(f"\n## 告警持续时长统计")
    add(f"- 均值 {fmt(ds.get('avg'),1)} / P50 {fmt(ds.get('p50'),1)} / "
        f"P90 {fmt(ds.get('p90'),1)} / 最大 {fmt(ds.get('max'),1)} / 最小 {fmt(ds.get('min'),1)} 分钟")
    add(f"- >60min：{int(_num(ds.get('gt60min')))} 条；>120min：{int(_num(ds.get('gt120min')))} 条")

    kou = summary.get("口径说明", {}) or {}
    add(f"\n## 口径说明")
    for k, v in kou.items():
        add(f"- **{k}**：{v}")

    # 采集完备性：检查原始 JSON 是否有 0 行项
    add(f"\n## 采集完备性")
    if os.path.isdir(data_dir):
        import glob
        for f in sorted(glob.glob(os.path.join(data_dir, "trend_*.json"))):
            try:
                d = load_json(f)
                rows = (d.get("data") or {}).get("tableRow", []) if isinstance(d, dict) else []
                flag = "OK" if rows else "⚠️ 0 行（需确认平台无此数据并显式标注）"
                add(f"- {os.path.basename(f)}：{len(rows)} 行 {flag}")
            except Exception:
                add(f"- {os.path.basename(f)}：读取失败")

    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    log(f"data report -> {out}")


def print_brief(summary, data_dir=None):
    """把关键数字打到 stdout，便于对话直接读取"""
    tasks = summary.get("tasks", [])
    print("\n===== 数据摘要（对话可读）=====")
    for t in tasks:
        pts = int(_num(t.get("pointTotal")))
        av = t.get("availabilityWeighted")
        av_txt = f"{av}%" if av is not None and pts > 0 else "无数据（该周期平台无采样）"
        key_from_detail = count_key_steps(data_dir, t.get("id")) if data_dir else None
        key_count = key_from_detail if key_from_detail is not None else \
            sum(1 for s in summary.get("steps", []) if s.get("keyStep"))
        print(f"任务：{t.get('name','—')}（ID {t.get('id','—')}）")
        print(f"  加权可用性：{av_txt}　"
              f"探测 {pts} 次　"
              f"成功 {int(_num(t.get('pointSucc')))}　"
              f"失败 {int(_num(t.get('pointErr')))}　超时 {int(_num(t.get('pointTimeout')))}")
        print(f"  本任务关键业务 {key_count} 项"
              + ("（直读任务定义）" if key_from_detail is not None else ""))


# ───────────────────────── import-xlsx ─────────────────────────
def cmd_import_xlsx(args):
    """解析平台导出的 xlsx 明细，按 kind 聚合"""
    try:
        import openpyxl
    except ImportError:
        sys.exit("[FATAL] 需要 openpyxl：pip install openpyxl")

    kind = args.kind
    if kind != "network_errors":
        sys.exit(f"[FATAL] 暂支持 kind=network_errors，收到 {kind!r}")

    rows = []
    for path in args.files:
        if not os.path.isfile(path):
            log(f"skip missing: {path}")
            continue
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.active
        head = [c.value for c in ws[1]]
        for r in ws.iter_rows(min_row=2, values_only=True):
            if r[0] is None:
                continue
            d = dict(zip(head, r))
            d["_source"] = os.path.basename(path)
            rows.append(d)

    # 聚合（键名按平台导出固定 15 列，缺列容错）
    def g(d, *names):
        for n in names:
            if n in d and d[n] not in (None, ""):
                return d[n]
        return None

    def count(d):
        try:
            return int(g(d, "错误数量", "count") or 1)
        except (ValueError, TypeError):
            return 1

    by_url, by_code, by_date, by_access = Counter(), Counter(), Counter(), Counter()
    total = 0
    for d in rows:
        n = count(d)
        total += n
        url = str(g(d, "错误URL", "url") or "(unknown)")
        by_url[url] += n
        by_code[str(g(d, "错误码", "code") or "(unknown)")] += n
        t = str(g(d, "发生时间", "time") or "")
        by_date[t[:10]] += n
        by_access[str(g(d, "接入方式", "access") or "(unknown)")] += n

    result = {
        "kind": kind,
        "sources": [os.path.basename(p) for p in args.files],
        "total_errors": total,
        "record_rows": len(rows),
        "by_url": dict(by_url.most_common()),
        "by_code": dict(by_code.most_common()),
        "by_date": dict(sorted(by_date.items())),
        "by_access": dict(by_access.most_common()),
        "records": rows,
    }
    save_json(result, args.out)
    log(f"aggregated {len(rows)} rows / {total} errors")
    return result


# ───────────────────────── read-deck ─────────────────────────
def cmd_read_deck(args):
    """读成品 deck：文本锚点 + 视觉规格（配色/字号/坐标）"""
    try:
        from pptx import Presentation
    except ImportError:
        sys.exit("[FATAL] 需要 python-pptx：pip install python-pptx")

    prs = Presentation(args.deck)
    Emu = 914400  # EMU per inch

    def flat(slide):
        stack = list(slide.shapes)
        while stack:
            sh = stack.pop(0)
            yield sh
            if sh.shape_type == 6:
                stack.extend(sh.shapes)

    slides = []
    colors = Counter()
    for i, slide in enumerate(prs.slides, 1):
        items = []
        for sh in flat(slide):
            if not sh.has_text_frame or not sh.text_frame.text.strip():
                continue
            texts = [p.text for p in sh.text_frame.paragraphs if p.text.strip()]
            runs = [r for p in sh.text_frame.paragraphs for r in p.runs]
            pts = sorted({round(r.font.size.pt, 1) for r in runs if r.font.size})
            cols = []
            for r in runs:
                try:
                    if r.font.color and r.font.color.rgb:
                        cols.append(str(r.font.color.rgb))
                except (AttributeError, TypeError):
                    pass
            colors.update(cols)
            items.append({
                "shape_id": sh.shape_id,
                "name": sh.name,
                "text": "\n".join(texts),
                "left_in": round(sh.left / Emu, 3),
                "top_in": round(sh.top / Emu, 3),
                "width_in": round(sh.width / Emu, 3),
                "height_in": round(sh.height / Emu, 3),
                "font_pts": pts,
                "colors": sorted(set(cols)),
            })
        slides.append({"page": i, "shapes": items})

    profile = {
        "deck": os.path.abspath(args.deck),
        "slide_width_in": round(prs.slide_width / Emu, 3),
        "slide_height_in": round(prs.slide_height / Emu, 3),
        "slide_count": len(slides),
        "color_frequency": dict(colors.most_common()),
        "slides": slides,
    }
    save_json(profile, args.out)
    log(f"read {len(slides)} slides -> {args.out}")
    return profile


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p0 = sub.add_parser("list", help="列出应用及其下任务（先确认再采集）")
    p0.add_argument("--username", default=os.environ.get("AIB_USERNAME", ""))
    p0.add_argument("--password", default=os.environ.get("AIB_PASSWORD", ""))
    p0.add_argument("--state", default="")
    p0.add_argument("--app-name", action="append", default=[])
    p0.add_argument("--task-name", action="append", default=[])
    p0.add_argument("--no-probe", action="store_true", help="不探测数据可用性（快，但清单不含有无数据）")
    p0.add_argument("--probe-days", type=int, default=180, help="数据探测回溯天数，默认 180")
    p0.add_argument("--out", required=True)
    p0.set_defaults(func=cmd_list)

    p1 = sub.add_parser("fetch", help="采集 + 分析 + 详细数据报告")
    p1.add_argument("--username", default=os.environ.get("AIB_USERNAME", ""))
    p1.add_argument("--password", default=os.environ.get("AIB_PASSWORD", ""))
    p1.add_argument("--state", default="")
    p1.add_argument("--task-id", action="append", type=int, default=[])
    p1.add_argument("--task-name", action="append", default=[])
    p1.add_argument("--app-name", action="append", default=[])
    p1.add_argument("--all", action="store_true")
    p1.add_argument("--begin", required=True)
    p1.add_argument("--end", required=True)
    p1.add_argument("--out", required=True)
    p1.add_argument("--summary", default="")
    p1.set_defaults(func=cmd_fetch)

    p2 = sub.add_parser("import-xlsx", help="导出 xlsx 明细聚合")
    p2.add_argument("--files", nargs="+", required=True)
    p2.add_argument("--kind", default="network_errors")
    p2.add_argument("--out", required=True)
    p2.set_defaults(func=cmd_import_xlsx)

    p3 = sub.add_parser("read-deck", help="成品 deck 回读")
    p3.add_argument("--deck", required=True)
    p3.add_argument("--out", required=True)
    p3.set_defaults(func=cmd_read_deck)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
