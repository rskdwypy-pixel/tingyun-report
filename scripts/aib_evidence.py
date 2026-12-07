#!/usr/bin/env python3
"""听云 AIB 报告 · 单样本证据采集与综合分析（六类证据交叉验证）

证据源（全部来自 scatter-sample-* 接口与 report-data/image|video）：
  1. 截图   error-collect 各错误组的 imgUrl → 下载 JPEG（失败步骤现场）
  2. 视频   task-collect.video.videoUrl → 下载 mp4（nbfs3 协议，经 report-data/video 取）
  3. 步骤日志 performance-series.taskLog（脚本执行流水：OCR 结果 / 未找到文本 / 步骤失败原因）
            + step-logs.taskLogs / appLogs
  4. ping   performance-series.pingSeries（逐秒延迟）+ performanceInfo.networkPing（延迟/丢包/公网IP）
  5. 性能   performance-series.cpu/mem/fps/lfps/traffic/whiteScreen 序列
  6. 网络   network-waterfall.timelines.all.children[]（请求级：URL/HTTP码/各段耗时）

用法：
  python3 aib_evidence.py --state <state.json> --uid <taskUID> --st <ms> --out <evidence_dir>
产出 <evidence_dir>/evidence.json + screenshot.jpg + video.mp4（可下载时）

综合分析纪律（写进 evidence.analysis）：
  - 以 taskLog 的脚本失败原话为第一证据（它是脚本判定失败的真实原因）
  - ping/网络数据用于"排除/确认网络因素"，不替代脚本原因
  - 性能序列取失败步骤窗口内的均值/峰值，说明当时设备状态
  - 截图/视频路径写进结论供报告引用
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CST = timezone(timedelta(hours=8))
PAD = 1800000


def log(m):
    print(f"[evidence] {m}", file=sys.stderr)


def f(x):
    try:
        return float(x)
    except (ValueError, TypeError):
        return 0.0


def ts(ms):
    return datetime.fromtimestamp(ms / 1000, CST).strftime("%H:%M:%S")


def window_stats(series, b, e):
    """取 [b,e] 毫秒窗口内的序列统计；series 的 k 是纳秒"""
    vals = [f(v.get("v")) for v in series if v.get("v") is not None and b * 1e6 <= v.get("k", 0) <= e * 1e6]
    if not vals:
        return None
    return {"n": len(vals), "min": round(min(vals), 1), "avg": round(sum(vals) / len(vals), 1),
            "max": round(max(vals), 1)}


def analyze(ev):
    """六类证据交叉分析 → 结构化结论"""
    A = {}
    log_lines = ev.get("task_log") or []
    steps = ev.get("steps") or []

    # ① 脚本失败原因（第一证据）
    fail_reasons = [l for l in log_lines if ("失败" in l or "未找到" in l or "catch" in l or "error" in l.lower())]
    A["script_failure"] = fail_reasons[:5]
    # 提取"未找到文本：xxx"
    expect, expect_kind = None, None
    for l in fail_reasons:
        if "未找到文本" in l:
            expect = l.split("未找到文本")[-1].strip("：: "); expect_kind = "文本"; break
        if "未找到path" in l or "未找到路径" in l:
            expect = l.split("未找到path")[-1].split("未找到路径")[-1].strip("：: ")[:50]; expect_kind = "控件路径"; break
    A["expected_text"] = expect
    A["expected_kind"] = expect_kind

    # ② 失败步骤
    failed = [s for s in steps if int(s.get("status") or 0) != 0]
    A["failed_steps"] = [{"index": s.get("stepIndex"), "name": s.get("title"),
                          "cost_ms": s.get("timeConsume"),
                          "begin": s.get("beginTime"), "end": s.get("endTime")} for s in failed]

    # ③ OCR 现场：每条 @OCR结果 的内容内嵌在同一条 log 里（"a",\n "b" 形式）
    import re as _re
    ocr_blocks = []
    for l in log_lines:
        if "@OCR结果" in l:
            items = _re.findall(r'"([^"]+)"', l)
            ocr_blocks.append({"tag": l.split("：")[0], "items": items})
    # 失败前最后一个 OCR 块（失败时屏幕）
    last_ocr = None
    for i, l in enumerate(log_lines):
        if "步骤执行失败" in l or "catch>>" in l:
            for j in range(i, -1, -1):
                if "@OCR结果" in log_lines[j]:
                    last_ocr = next((b for b in ocr_blocks if b["tag"] in log_lines[j]), None)
                    break
            if last_ocr:
                break
    A["screen_at_failure"] = (last_ocr or (ocr_blocks[-1] if ocr_blocks else {})).get("items", [])[:14]

    # ④ 网络：排除/确认
    net = ev.get("network") or {}
    ping = ev.get("ping") or {}
    bad_reqs = [r for r in net.get("requests", []) if str(r.get("httpCode")) not in ("200", "204", "304") or r.get("errorCount")]
    A["network"] = {
        "ping_avg_ms": ping.get("avg"), "ping_max_ms": ping.get("max"), "packet_loss_pct": ping.get("loss"),
        "public_ip": ping.get("ip"),
        "bad_requests": len(bad_reqs),
        "bad_detail": [{"url": r["url"][:90], "http": r.get("httpCode"), "resp_ms": r.get("responseTime")} for r in bad_reqs[:6]],
        "verdict": ("网络稳定（ping 均值 %.0f ms、丢包 %s%%），排除网络因素" % (ping.get("avg") or 0, ping.get("loss") or 0))
                   if (ping.get("avg") or 99) < 100 and (ping.get("loss") or 0) < 1
                   else "网络存在波动（ping 均值 %.0f ms、丢包 %s%%）" % (ping.get("avg") or 0, ping.get("loss") or 0),
    }

    # ⑤ 性能：失败步骤窗口内的设备状态
    perf = {}
    ps = ev.get("perf_series") or {}
    if failed:
        b, e = failed[0].get("beginTime"), failed[0].get("endTime")
        if b and e:
            for k, lab in (("cpuSeries", "cpu"), ("memSeries", "mem"), ("fpsSeries", "fps"),
                           ("lfpsSeries", "lfps"), ("whiteScreenSeries", "white")):
                st_ = window_stats(ps.get(k) or [], b, e)
                if st_:
                    perf[lab] = st_
    A["perf_in_failed_step"] = perf
    notes = []
    if perf.get("cpu") and (perf["cpu"]["avg"] > 30 or perf["cpu"]["max"] > 60):
        notes.append(f"CPU 均值 {perf['cpu']['avg']:.0f}%、峰值 {perf['cpu']['max']:.0f}%，负载偏高")
    if perf.get("fps") and (perf["fps"]["avg"] < 50 or perf["fps"]["min"] < 30):
        notes.append(f"帧率均值 {perf['fps']['avg']:.0f}、最低 {perf['fps']['min']:.0f}，页面卡顿明显")
    if perf.get("mem") and perf["mem"]["avg"] > 600:
        notes.append(f"内存均值 {perf['mem']['avg']:.0f} MB，占用偏高")
    if notes:
        A["perf_note"] = "失败步骤期间" + "；".join(notes) + "，可能影响页面响应"
        A["perf_flag"] = True
    elif perf:
        A["perf_note"] = "失败步骤期间 CPU / 帧率处于正常水平，设备状态不是失败诱因"
        A["perf_flag"] = False
    else:
        A["perf_note"] = "无失败步骤窗口内的性能采样"
        A["perf_flag"] = False

    # ⑥ 综合结论（一段话，报告直接引用）
    fsl = A.get("failed_steps") or []
    fs = fsl[0]["name"] if fsl else "—"
    cost = fsl[0]["cost_ms"] if fsl else 0
    kind = A.get("expected_kind")
    if kind == "文本" and not expect:
        cause = f"脚本在步骤「{fs}」执行 {cost:,} ms 后未找到预期文本（脚本日志未记录目标文本），判定步骤失败"
    elif expect and kind == "文本":
        cause = f"脚本在步骤「{fs}」等待预期文本「{expect}」超时（{cost:,} ms）未出现，判定步骤失败"
    elif expect and kind == "控件路径":
        cause = f"脚本在步骤「{fs}」未找到预期控件（{expect}），判定步骤失败"
    elif expect:
        cause = f"脚本在步骤「{fs}」未找到「{expect}」，判定步骤失败"
    elif fail_reasons:
        cause = f"脚本在步骤「{fs}」失败：{fail_reasons[0][:60]}"
    else:
        cause = f"步骤「{fs}」执行失败"
    screen = "、".join(A["screen_at_failure"][:6])
    screen_part = (f"失败时屏幕 OCR 识别到：{screen}" + (" 等" if len(A["screen_at_failure"]) > 6 else "")
                   + "，说明页面未进入预期状态。") if screen else "脚本未记录失败时的屏幕 OCR，需查看截图 / 视频确认现场。"
    A["conclusion"] = f"{cause}。{A['network']['verdict']}。{screen_part}{A.get('perf_note', '')}。"
    return A


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    ap.add_argument("--uid", required=True)
    ap.add_argument("--st", type=int, required=True)
    ap.add_argument("--out", required=True, help="证据目录（写 evidence.json + 图片/视频）")
    a = ap.parse_args()

    import aib_collect as ac
    s = ac.load_session(a.state)
    if not s:
        sys.exit("[FATAL] 会话无效，需有效 --state")
    os.makedirs(a.out, exist_ok=True)
    body = {"taskUID": a.uid, "st": a.st - PAD, "et": a.st + PAD}
    ev = {"uid": a.uid, "st": a.st, "time": ts(a.st)}

    def post(api):
        j = ac.post_json(s, "aib-report-data/" + api, body=body)
        return j.get("data") if isinstance(j, dict) else None

    task = post("scatter-sample-task-collect") or {}
    err = post("scatter-sample-error-collect") or {}
    steps = post("scatter-sample-step-collect") or []
    logs = post("scatter-sample-step-logs") or {}
    perf = (post("scatter-sample-performance-series") or {}).get("performance") or {}
    wf = ((post("scatter-sample-network-waterfall") or {}).get("timelines") or {}).get("all", {}) or {}

    ev.update({
        "app": task.get("appName"), "ver": task.get("appVersion"), "device": task.get("hdModel"),
        "steps": steps,
        "task_log": [e.get("v") for e in (perf.get("taskLog") or []) if e.get("v")],
        "step_logs": {"taskLogs": logs.get("taskLogs") or [], "appLogs": (logs.get("appLogs") or "")[:3000]},
        "perf_series": {k: perf.get(k) for k in ("cpuSeries", "memSeries", "fpsSeries", "lfpsSeries",
                                                  "whiteScreenSeries", "pingSeries", "uploadTrafficSeries",
                                                  "downloadTrafficSeries")},
    })
    # ping 汇总
    ping_vals = [f(e["v"]) for e in (perf.get("pingSeries") or []) if e.get("v") is not None and e["v"] >= 0]
    np_ = next((x for x in (task.get("performanceInfo") or {}).get("networkPing") or []), {})
    ev["ping"] = {"avg": round(sum(ping_vals) / len(ping_vals), 1) if ping_vals else None,
                  "max": round(max(ping_vals), 1) if ping_vals else None,
                  "loss": np_.get("packetLoss"), "ip": np_.get("publicIP")}
    # 网络请求级
    reqs = []
    for c in (wf.get("children") or []) if isinstance(wf, dict) else []:
        v = c.get("values") or {}
        reqs.append({"url": c.get("url", ""), "httpCode": v.get("httpCode"), "errorCount": v.get("errorCount", 0),
                     "responseTime": v.get("responseTime"), "dns": v.get("dnsTime"), "ssl": v.get("sslTime"),
                     "connect": v.get("connectTime"), "firstPacket": v.get("firstPacketTime"),
                     "bytes": v.get("bytesReceived")})
    ev["network"] = {"requests": reqs, "total": len(reqs)}

    # 截图 / 视频
    img_urls = []
    for k in ("timeout", "breakDown", "crash", "customError", "stepLongTime", "whiteScreen"):
        for v in (err.get(k) or []):
            u = v.get("imgUrl")
            if u and u not in img_urls:
                img_urls.append(u)
    ev["screenshots"] = []
    for i, u in enumerate(img_urls[:3]):
        try:
            r = s.get(u, timeout=60)
            if r.status_code == 200 and len(r.content) > 1000:
                p = os.path.join(a.out, f"screenshot_{i+1}.jpg")
                open(p, "wb").write(r.content)
                ev["screenshots"].append({"path": p, "bytes": len(r.content), "src": u[:120]})
        except Exception as e:
            log(f"截图 {i+1} 下载失败：{e}")
    vid = (task.get("video") or {}).get("videoUrl")
    ev["video"] = None
    if vid:
        try:
            r = s.get(f"https://wukong1.tingyun.com/appops/report-data/video?path={vid}&taskUID={a.uid}",
                      timeout=120, stream=True)
            if r.status_code == 200:
                p = os.path.join(a.out, "video.mp4")
                n = 0
                with open(p, "wb") as fh:
                    for chunk in r.iter_content(65536):
                        fh.write(chunk); n += len(chunk)
                        if n > 30_000_000:
                            break
                ev["video"] = {"path": p, "bytes": n}
        except Exception as e:
            log(f"视频下载失败：{e}")

    ev["analysis"] = analyze(ev)
    json.dump(ev, open(os.path.join(a.out, "evidence.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    log(f"written {a.out}/evidence.json")
    A = ev["analysis"]
    print("\n===== 单样本综合分析 =====")
    print(f"样本 {a.uid[:16]}… @ {ev['time']}  设备 {ev.get('device')}")
    print(f"失败步骤：{[x['name'] for x in A['failed_steps']]}")
    print(f"脚本原因：{A['script_failure'][:2]}")
    print(f"网络判定：{A['network']['verdict']}")
    print(f"性能说明：{A.get('perf_note')}")
    print(f"截图 {len(ev['screenshots'])} 张，视频 {'有' if ev['video'] else '无'}")
    print(f"\n结论：{A['conclusion']}")


if __name__ == "__main__":
    main()
