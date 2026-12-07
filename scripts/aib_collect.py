#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""听云 AIB 数据采集 —— 听云测试报告 skill 采集阶段。

纯 HTTP 标准 CAS 登录（方式A，零验证码，无锁定风险；与 MCP server.js 同一套已实测逻辑）
→ 按任务名/应用名筛选 → 四类趋势 + 步骤级 + 概览 + 警报 → data/*.json
依赖：requests。口径与坑位来源：《听云AIB平台数据接口全量清单_REA逆向.md》
与《听云AIB报告_AI执行方案.md》。
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

BASE = "https://wukong1.tingyun.com/appops"
CAS = "https://account.tingyun.com/cas"
SERVICE = ("https://wukong1.tingyun.com/appops/j_acegi_cas_security_check.do"
           "?loginView=casLoginTingyun")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36")
CST = timezone(timedelta(hours=8))
MENU = {"task": "2-1", "step": "2-2", "error": "2-3", "network": "2-5"}

# 浏览器抓包的 proven jsonCondition 基模板（来源 .workbuddy/mcp/tingyun-aib/trend_template.json）
COND_TEMPLATE = {
    "beginTime": 0, "endTime": 0, "beginTimestamp": 0, "endTimestamp": 0,
    "currentChart": "trend", "currentDimension": "summary",
    "currentIndicator": "availability", "currentMenu": "2-1",
    "cycle": 0, "relativeTime": 1440, "reportSort": "desc",
    "dimensionFilter": {"cityIDs": [], "connectIDs": [], "deviceIDs": [],
                        "hdModelsIDs": [], "ispIDs": [], "osVersionsIDs": []},
    "errorFilter": {"customErrors": [], "errorCodes": [], "processCodes": []},
    "tableField": {"currentPageIndex": 1, "sizePerPage": 50, "total": 0, "totalPages": 0},
    "tasks": [], "timeCount": 0, "timeGranularity": 0,
    "timeGranularityMode": 0, "timeMode": 0, "timeTick": 60, "top": -1,
}


def log(msg):
    print(msg, flush=True)


def ts_ms(date_str, end_of_day=False):
    dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=CST)
    if end_of_day:
        dt = dt + timedelta(days=1) - timedelta(milliseconds=1)
    return int(dt.timestamp() * 1000)


def pwd_hashes(password):
    """登录页 JS 的变换规则：password = sha3_512(hex_md5(明文))，abcValue = sha3_512(明文)。"""
    md5hex = hashlib.md5(password.encode("utf-8")).hexdigest()
    return (hashlib.sha3_512(md5hex.encode("utf-8")).hexdigest(),
            hashlib.sha3_512(password.encode("utf-8")).hexdigest())


def save_session(session, state_path):
    cookies = [{"name": c.name, "value": c.value, "domain": c.domain or "", "path": c.path or "/"}
               for c in session.cookies]
    json.dump({"cookies": cookies, "savedAt": datetime.now().isoformat()},
              open(state_path, "w"), ensure_ascii=False, indent=1)


def load_session(state_path):
    if not os.path.exists(state_path):
        return None
    try:
        import requests
        d = json.load(open(state_path))
        s = requests.Session()
        s.headers["User-Agent"] = UA
        for c in d.get("cookies", []):
            s.cookies.set(c["name"], c["value"], domain=c.get("domain") or "",
                          path=c.get("path") or "/")
        return s if session_alive(s)[0] else None
    except Exception as e:
        log(f"[state] 会话恢复失败（{e}），走新登录")
        return None


def session_alive(s):
    try:
        r = s.get(f"{BASE}/user/info", params={"t": int(time.time() * 1000)},
                  allow_redirects=True, timeout=30)
        j = r.json()
        return (isinstance(j, dict) and bool(j.get("code"))), j
    except Exception:
        return False, None


def login_cas(username, password, state_path):
    """标准 CAS 登录（方式A）。返回带 CASTGC + 应用会话的 requests.Session。"""
    import requests
    s = load_session(state_path)
    if s:
        log("[login] 已有有效会话，直接复用")
        return s
    if not (username and password):
        sys.exit("[FATAL] 需要账密（--username/--password 或 AIB_USERNAME/AIB_PASSWORD）")
    s = requests.Session()
    s.headers["User-Agent"] = UA
    pwd_hash, abc = pwd_hashes(password)
    login_url = f"{CAS}/login?service={quote(SERVICE, safe='')}"

    # 1. 登录页取 lt / execution
    html = s.get(login_url, timeout=30).text
    m_lt = re.search(r'name="lt"\s+value="([^"]+)"', html)
    m_exec = re.search(r'name="execution"\s+value="([^"]+)"', html)
    if not (m_lt and m_exec):
        sys.exit("[FATAL] CAS 登录页解析失败（未找到 lt/execution）")

    # 2. 多因子预检：data=0 = 仅账密；data 缺失时按 MCP 同款策略继续（由 CASTGC 判定成败）
    chk = s.post(f"{CAS}/multifactor/checkUserAndPassword",
                 data={"username": username, "password": pwd_hash, "abcValue": abc},
                 timeout=30)
    try:
        chk_json = chk.json()
        chk_data = chk_json.get("data")
    except Exception:
        chk_json, chk_data = {}, None
    if not isinstance(chk_json, dict) or not chk.text.strip():
        log(f"[login] 预检响应异常（HTTP {chk.status_code}，前 120 字: {chk.text[:120]!r}），继续尝试登录")
    elif chk_data is not None and str(chk_data) != "0":
        sys.exit(f"[FATAL] 账号 {username} 已开启多因子（data={chk_data}），"
                 f"标准登录需要短信验证码；请改用管理员代理登录（方式B）")

    # 3. 提交登录表单，跟随整条重定向链（CAS → ST → 应用会话）
    s.post(login_url,
           data={"username": username, "password": pwd_hash, "abcValue": abc,
                 "lt": m_lt.group(1), "execution": m_exec.group(1),
                 "_eventId": "submit", "multifactorLogin": ""},
           headers={"Origin": "https://account.tingyun.com", "Referer": login_url},
           allow_redirects=True, timeout=60)
    names = {c.name for c in s.cookies}
    if "CASTGC" not in names:
        sys.exit(f"[FATAL] CAS 登录失败（未获得 CASTGC）：账密不正确或被限流（同会话 2 次即触发）")

    ok, info = session_alive(s)
    if not ok:
        sys.exit("[FATAL] 登录后 user/info 不通（应用会话未建立）")
    log(f"[login] 登录成功 user={info.get('code')}")
    save_session(s, state_path)
    return s


def post_json(s, path, body=None, form=None):
    sep = "&" if "?" in path else "?"
    url = f"{BASE}/{path}{sep}t={int(time.time() * 1000)}"
    try:
        if form is not None:
            r = s.post(url, data=form, timeout=60)
        elif body is not None:
            r = s.post(url, data=json.dumps(body),
                       headers={"content-type": "application/json"}, timeout=60)
        else:
            r = s.post(url, timeout=60)
        return r.json()
    except Exception as e:
        return {"_error": str(e)}


def fetch_with_retry(s, cond, kind, tries=3):
    """trend 请求：偶发空返回是假阴性，重试取首个非空。"""
    path = f"report-data/trend/{kind}/table-json-original/single-1"
    last = {}
    for attempt in range(1, tries + 1):
        last = post_json(s, path, form={"jsonCondition": json.dumps(cond, ensure_ascii=False)})
        rows = last.get("data", {}).get("tableRow", []) if isinstance(last, dict) else []
        if rows:
            return last, rows, attempt
        log(f"    retry {attempt}/{tries}: empty")
        time.sleep(1)
    return last, [], tries


def main():
    ap = argparse.ArgumentParser(description="听云 AIB 数据采集")
    ap.add_argument("--username", default=os.environ.get("AIB_USERNAME", ""))
    ap.add_argument("--password", default=os.environ.get("AIB_PASSWORD", ""))
    ap.add_argument("--state", default="", help="会话 JSON 路径（缺省 <out>/state.json，格式同 MCP session.json）")
    ap.add_argument("--task-name", action="append", default=[], help="任务名子串匹配，可多次")
    ap.add_argument("--task-id", action="append", type=int, default=[], help="任务 ID 精确匹配，可多次")
    ap.add_argument("--app-name", action="append", default=[], help="应用名子串匹配，可多次")
    ap.add_argument("--all", action="store_true", help="采集全部任务（慎用，平台任务上千）")
    ap.add_argument("--begin", default="", help="开始日期 YYYY-MM-DD（--list-only 可省略）")
    ap.add_argument("--end", default="", help="结束日期 YYYY-MM-DD（--list-only 可省略）")
    ap.add_argument("--out", required=True, help="数据输出目录")
    ap.add_argument("--list-only", action="store_true",
                    help="只列出应用与任务（供用户确认），不采集")
    args = ap.parse_args()

    if not args.list_only and not (args.all or args.task_name or args.task_id or args.app_name):
        sys.exit("[FATAL] 必须给 --task-id / --task-name / --app-name / --all 之一")

    os.makedirs(args.out, exist_ok=True)
    data = os.path.join(args.out, "data")
    os.makedirs(data, exist_ok=True)
    state_path = args.state or os.path.join(args.out, "state.json")

    s = login_cas(args.username, args.password, state_path)

    # ── 任务清单 ──────────────────────────────────────────────
    tasks_j = post_json(s, "task/simple/find", body={})
    tlist = tasks_j if isinstance(tasks_j, list) else tasks_j.get("data", []) or []
    json.dump(tlist, open(f"{data}/tasks.json", "w"), ensure_ascii=False, indent=1)
    log(f"[tasks] 平台共 {len(tlist)} 个任务")

    # 应用名映射（app/list 必须带 frUrl，# → %23）——始终拉取，供 --list-only 与应用筛选使用
    app_map = {}
    fr = quote("https://wukong1.tingyun.com/aib-web#/layout-container/app-manager", safe="")
    apps_j = post_json(s, f"app/list/1/500?frUrl={fr}", body={})
    rows = (apps_j.get("data") or {}) if isinstance(apps_j, dict) else {}
    if isinstance(rows, dict):
        rows = rows.get("currentPageList") or rows.get("resultList") or rows.get("list") or []
    for a in rows:
        if isinstance(a, dict):
            app_map[a.get("id")] = a.get("appName") or a.get("name") or ""
    log(f"[apps] 拉到 {len(app_map)} 个应用名")
    json.dump(app_map, open(f"{data}/app_map.json", "w"), ensure_ascii=False, indent=1)

    # ── --list-only：列出应用与任务，供用户确认 ───────────────
    if args.list_only:
        kw = [k.lower() for k in (args.app_name + args.task_name)]
        out = []
        # 按应用分组
        by_app = {}
        for t in tlist:
            aid = t.get("appID")
            by_app.setdefault(aid, []).append(t)
        for aid, ts in by_app.items():
            aname = app_map.get(aid, "") or f"(appID={aid})"
            if kw and not any(k in aname.lower() or any(k in (x.get("name") or "").lower() for x in ts)
                              for k in kw):
                continue
            out.append({
                "app_id": aid, "app_name": aname, "task_count": len(ts),
                "tasks": [{"id": t.get("id"), "name": t.get("name"),
                           "os": t.get("appOsType"), "steps": len(t.get("steps") or [])}
                          for t in ts],
            })
        listing = {"apps": out, "total_tasks_on_platform": len(tlist)}
        lpath = os.path.join(args.out, "task_list.json")
        json.dump(listing, open(lpath, "w"), ensure_ascii=False, indent=1)
        for ap_ in out:
            log(f"\n应用 [{ap_['app_id']}] {ap_['app_name']} — {ap_['task_count']} 个任务")
            for t in ap_["tasks"]:
                log(f"    task {t['id']}: {t['name']} (os={t['os']}, {t['steps']} 步)")
        log(f"\n[DONE] 任务清单 -> {lpath}")
        return

    BEGIN = ts_ms(args.begin)
    END = ts_ms(args.end, end_of_day=True)

    # ── 筛选 ──────────────────────────────────────────────────
    def match(t):
        if args.all:
            return True
        if t.get("id") in args.task_id:
            return True
        name = (t.get("name") or "").lower()
        if any(k.lower() in name for k in args.task_name):
            return True
        if args.app_name:
            aname = app_map.get(t.get("appID"), "").lower()
            if any(k.lower() in aname for k in args.app_name):
                return True
        return False

    selected = [t for t in tlist if match(t)]
    log(f"[select] 命中 {len(selected)} 个任务: "
        f"{[(t.get('id'), t.get('name'), t.get('appOsType')) for t in selected][:20]}")
    if not selected:
        sys.exit("[FATAL] 筛选后 0 个任务：换关键词或用 --all 查全量")

    # ── 平台总览 ──────────────────────────────────────────────
    cond = json.loads(json.dumps(COND_TEMPLATE))
    cond.update({"beginTime": BEGIN, "endTime": END, "timeMode": 0,
                 "currentMenu": "2-1", "currentIndicator": "", "tasks": []})
    ov = post_json(s, "report-data/overview/overview/table-json-original/single-1",
                   form={"jsonCondition": json.dumps(cond, ensure_ascii=False)})
    json.dump(ov, open(f"{data}/overview.json", "w"), ensure_ascii=False, indent=1)
    ov_rows = len((ov.get("data") or {}).get("tableRow", [])) if isinstance(ov, dict) else "?"
    log(f"[overview] rows={ov_rows}")

    # ── 四类趋势 + 步骤级 ─────────────────────────────────────
    for t in selected:
        tid = t["id"]
        steps = t.get("steps") or []
        all_idx = sorted({int(x["stepIndex"]) for x in steps})
        key_idx = sorted({int(x["stepIndex"]) for x in steps if x.get("keyStep")})
        log(f"[task {tid}] {t.get('name')} os={t.get('appOsType')} steps={all_idx} key={key_idx}")

        for kind in MENU:
            c = json.loads(json.dumps(COND_TEMPLATE))
            c.update({"beginTime": BEGIN, "endTime": END, "timeMode": 0,
                      "currentMenu": MENU[kind],
                      "tasks": [{"allStepIndexList": all_idx, "keyStepIndexList": key_idx,
                                 "stepIndexList": [], "taskID": tid}]})
            j, rows, tries = fetch_with_retry(s, c, kind)
            json.dump(j, open(f"{data}/trend_{kind}_{tid}.json", "w"), ensure_ascii=False)
            log(f"  {kind}: rows={len(rows)} tries={tries}")

        # 步骤级：stepIndexList 每次只传一个
        c_base = json.loads(json.dumps(COND_TEMPLATE))
        c_base.update({"beginTime": BEGIN, "endTime": END, "timeMode": 0,
                       "currentMenu": "2-2"})
        step_rows = []
        for idx in all_idx:
            c = json.loads(json.dumps(c_base))
            c["tasks"] = [{"allStepIndexList": all_idx, "keyStepIndexList": key_idx,
                           "stepIndexList": [idx], "taskID": tid}]
            j, rows, tries = fetch_with_retry(s, c, "step")
            step_rows += rows
            time.sleep(0.3)
        json.dump(step_rows, open(f"{data}/steps_{tid}.json", "w"), ensure_ascii=False)
        log(f"  steps: total_rows={len(step_rows)}")

    # ── 警报（只用 alarmV2；alarmStatic 本环境恒空）────────────
    cfg = post_json(s, "alarmV2/list", body={"page": 1, "pageSize": 200,
                                             "indicator": None, "name": None, "category": None})
    json.dump(cfg, open(f"{data}/alarm_v2_list.json", "w"), ensure_ascii=False, indent=1)
    n_cfg = len((cfg.get("data") or {}).get("resultList", []) or []) if isinstance(cfg, dict) else "?"
    log(f"[alarm] 配置 {n_cfg} 条")

    logs, page_n = [], 1
    while True:
        body = {"page": page_n, "pageSize": 100, "name": None, "category": None,
                "alarmLevel": None,
                "beginTime": f"{args.begin} 00:00:00",
                "endTime": datetime.fromtimestamp(END / 1000, CST).strftime("%Y-%m-%d %H:%M:%S")}
        j = post_json(s, "alarmV2/log-list", body=body)
        d = (j.get("data") or {}) if isinstance(j, dict) else {}
        res = d.get("resultList", []) or []
        logs += res
        tp = d.get("totalPages", 1) or 1
        log(f"  alarmV2 logs {page_n}/{tp} got {len(res)}")
        if page_n >= (tp or 1):
            break
        page_n += 1
        time.sleep(0.3)
    json.dump(logs, open(f"{data}/alarm_v2_logs.json", "w"), ensure_ascii=False, indent=1)
    log(f"[alarm] 日志合计 {len(logs)} 条")

    # ── 采集完备性一览 ────────────────────────────────────────
    log("\n===== 采集完备性（0 行项必须查明原因，不得静默）=====")
    for t in selected:
        for kind in MENU:
            f = f"{data}/trend_{kind}_{t['id']}.json"
            j = json.load(open(f))
            rows = (j.get("data") or {}).get("tableRow", []) if isinstance(j, dict) else []
            flag = "OK" if rows else "⚠️ 0 行（重试后仍空：确认平台无此数据并显式标注）"
            log(f"  task={t['id']} {kind}: {len(rows)} rows  {flag}")
    log(f"\n[DONE] 数据落盘 {data}")


if __name__ == "__main__":
    main()
