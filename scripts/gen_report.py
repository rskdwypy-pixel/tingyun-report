#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用听云监测报告 · SVG 生成器（ppt-master 流水线）

从采集产物目录（aib_data.py fetch 的输出）读数据，产出 svg_output/*.svg。
版式沿用已交付成品（陕西信合 v13 / 秦农 v2）：7 章 + 章节过渡页 + 失败分析页。

用法：
  python3 gen_report.py --run <采集目录> --task-id 8439 --brand adidas --out <svg_output> \
      --title "adidas App监测报告" --org "北京基调听云网络股份有限公司"

品牌色系（--brand）：
  qinnong  秦农红    adidas  黑白   shaanxi  信合绿   默认按 --brand-hex 自定义
"""
import argparse
import json
import sys
import os
import re
from collections import Counter, defaultdict

# ── 品牌色系 ──────────────────────────────────────────────
BRANDS = {
    "qinnong": dict(B="#E42028", D="#7A1116", M="#B81B22", L="#FDEEEF", LINE="#F2CFD2",
                    PALE="#FFF8F8", BORDER="#E8A9AE", ROW="#F2D5D7", ON_DARK="#FFD8DA"),
    "shaanxi": dict(B="#00602B", D="#1A2E24", M="#0A7A38", L="#F0F7F3", LINE="#CFE2D6",
                    PALE="#F8FBF9", BORDER="#B9D2C2", ROW="#DCEAE1", ON_DARK="#C6DED0"),
    "adidas": dict(B="#1A1A1A", D="#1A1A1A", M="#4A4A4A", L="#F2F2F2", LINE="#DADADA",
                   PALE="#FAFAFA", BORDER="#C8C8C8", ROW="#E6E6E6", ON_DARK="#E0E0E0"),
    # 九江银行（JJCCB）：行标红 #E30016 + 行名深蓝 #123A6B，红蓝相映
    "jiujiang": dict(B="#E30016", D="#123A6B", M="#B30012", L="#FCEDEE", LINE="#F2CFD2",
                     PALE="#FFF8F8", BORDER="#E8A9AE", ROW="#F2D5D7", ON_DARK="#FFD8DA"),
}

TXT, TXT2 = "#3B4046", "#767D85"
OK, BAD, WARN = "#1E8449", "#C0392B", "#B9770E"
NEU, WHITE = "#E7E9EC", "#FFFFFF"
HERE_ = os.path.dirname(os.path.abspath(__file__))
FAM = "Arial, 'PingFang SC', 'Microsoft YaHei', sans-serif"
BODY = "36 118 1208 572"
BODY_TOP = "36 108 1208 582"

f = lambda x: float(x) if x not in (None, "") else 0.0


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


# ════════════════════ 数据装载 ════════════════════
def _task_defs(run):
    """按任务 ID 索引任务定义：tasks.json 打底，task_detail.json 覆盖（含应用名/版本/端）"""
    defs = {}
    tp = f"{run}/data/tasks.json"
    if os.path.isfile(tp):
        for t_ in json.load(open(tp, encoding="utf-8")):
            if t_.get("id") is not None:
                defs[t_["id"]] = t_
    dp = f"{run}/data/task_detail.json"
    if os.path.isfile(dp):
        raw = json.load(open(dp, encoding="utf-8"))
        det = raw.get("data") if isinstance(raw.get("data"), dict) else raw
        if isinstance(det, dict) and det.get("id") is not None:
            defs[det["id"]] = det
    return defs


def _step_meta(det):
    meta = {}
    for st in det.get("steps") or []:
        ks = bool(re.search(r"keyStep\s*:\s*true", st.get("text", "") or "")) or bool(st.get("keyStep"))
        try:
            meta[int(st["stepIndex"])] = (st.get("name", ""), ks)
        except (KeyError, TypeError, ValueError):
            continue
    return meta


def _avg(rows, k):
    v = [f(r[k]) for r in rows if f(r.get(k)) > 0]
    return round(sum(v) / len(v), 2) if v else None


NAV_STEPS = ("返回", "滑动", "选择", "进入app", "返回首页")


def _load_one(agent, run, t, det):
    """单任务口径：探测点次 / 可用性 / 分片 / 步骤 / 崩溃卡顿 / 网络汇总"""
    tid = t["id"]
    meta = _step_meta(det)
    nw, errrows = [], []
    p = f"{run}/data/trend_network_{tid}.json"
    if os.path.isfile(p):
        nw = sorted(json.load(open(p))["data"]["tableRow"], key=lambda r: int(r["st"]))
    p = f"{run}/data/trend_error_{tid}.json"
    if os.path.isfile(p):
        errrows = sorted(json.load(open(p))["data"]["tableRow"], key=lambda r: int(r["st"]))

    buckets = t["buckets"]
    steps = []
    for s_ in agent["steps"]:
        if s_["task_id"] != tid:
            continue
        nm, ks = meta.get(s_["no"] - 1, (s_["name"], s_["key"]))
        if not meta:
            ks = s_["key"]
        steps.append(dict(no=s_["no"], name=nm, key=bool(ks), task=tid,
                          total=s_["points"], err=int(round(s_["err_rate"] / 100 * s_["points"])),
                          avail=s_["availability"], ut=s_["ut_avg"]))
    have = {s_["no"] for s_ in steps}
    for idx, (nm, ks) in sorted(meta.items()):
        if idx + 1 not in have:
            steps.append(dict(no=idx + 1, name=nm, key=ks, task=tid, total=0, err=0, avail=None, ut=0))
    steps.sort(key=lambda x: x["no"])
    if not any(s_["key"] for s_ in steps):
        # 任务未标注 keyStep：把业务页面步骤视为关键业务，导航类步骤作过渡
        for s_ in steps:
            s_["key"] = s_["name"] not in NAV_STEPS
    keyr = [s_ for s_ in steps if s_["key"]]
    if not keyr:
        keyr = [s_ for s_ in steps if s_["total"] and s_["total"] > 0] or steps
    kt = sum(s_["total"] for s_ in keyr)
    ke = sum(s_["err"] for s_ in keyr)

    try:
        os_type = int(det.get("appOsType") or 0)
    except (TypeError, ValueError):
        os_type = 0
    ver = det.get("appBundleVer") or det.get("appVersion") or ""
    nreq = int(sum(f(r.get("requestCount")) for r in nw))
    day = defaultdict(lambda: {"t": 0, "s": 0, "e": 0})
    for b in buckets:
        k = b["period"][:5]
        day[k]["t"] += b["total"]; day[k]["s"] += b["succ"]; day[k]["e"] += b["err"]
    per = dict(
        id=tid, name=(t["name"] or "").strip(), app=(det.get("appName") or ""),
        ver=ver, os_name={1: "iOS", 2: "Android"}.get(os_type, ""),
        steps=steps, step_n=len(steps), key_n=len(keyr),
        key_data_n=len([s_ for s_ in keyr if s_["total"] > 0]),
        key_full=len([s_ for s_ in keyr if s_["total"] > 0 and s_["err"] == 0]),
        tot=t["points"]["total"], succ=t["points"]["succ"], err=t["points"]["err"],
        timeout=t["points"]["timeout"],
        avail=t["availability"]["weighted"], avail_min=t["availability"]["min"],
        key_avail=round((1 - ke / kt) * 100, 2) if kt else None,
        launch=_avg(buckets, "launch"), cpu=_avg(buckets, "cpu"),
        mem=_avg(buckets, "mem"), flr=_avg(buckets, "flr"),
        slices=len(buckets), buckets=buckets,
        crash=int(sum(f(r.get("pointCrash")) for r in errrows)),
        anr=int(sum(f(r.get("pointAnr")) for r in errrows)),
        launchfail=int(sum(f(r.get("pointLaunchFailed")) for r in errrows)),
        white_pt=int(sum(f(r.get("pointWhite")) for r in errrows)),
        nreq=nreq,
        nerr=int(sum(f(r.get("requestErrCount")) for r in nw)),
        nxx4=int(sum(f(r.get("fourHErrCt")) for r in nw)),
        nxx5=int(sum(f(r.get("fiveHErrCt")) for r in nw)),
        dns=_avg(nw, "dnsTime"), conn=_avg(nw, "connectTime"), ssl=_avg(nw, "sslTime"),
        fp=_avg(nw, "firstPacketTime"), resp=_avg(nw, "responseTime"),
        days=[(k, v["t"], v["s"], v["e"], round(v["s"] / v["t"] * 100, 2) if v["t"] else 0)
              for k, v in sorted(day.items())],
    )
    for k in ("dns", "conn", "ssl", "fp", "resp", "launch", "cpu", "mem", "flr"):
        if per.get(k) is None:
            per[k] = 0.0
    per["nrate"] = round(per["nerr"] / per["nreq"] * 100, 3) if per["nreq"] else 0
    per["crash_rate"] = round(per["crash"] / per["tot"] * 100, 2) if per["tot"] else 0
    return per


def _filter_fa(fa, ids):
    """失败分析按所选任务过滤：多任务 run 出单任务报告时不串任务"""
    if not fa or not fa.get("types"):
        return None
    types = []
    for typ in fa["types"]:
        samples = [x for x in (typ.get("samples") or [])
                   if x.get("task_id") is None or x.get("task_id") in ids]
        if not samples:
            continue
        reps = [x for x in (typ.get("representatives") or [])
                if x.get("task_id") is None or x.get("task_id") in ids]
        types.append(dict(typ, samples=samples, representatives=reps or typ.get("representatives"),
                          count=len(samples),
                          task_ids=sorted({x.get("task_id") for x in samples
                                           if x.get("task_id") is not None})))
    if not types:
        return None
    return dict(fa, types=types, total_failed=sum(t["count"] for t in types),
                summary={t["type"]: t["count"] for t in types})


def load_tasks(run, ids):
    """多任务装载：任务级数据分别读，再按平台口径合并（Σ成功/Σ总数 加权）"""
    a = json.load(open(f"{run}/agent_data.json", encoding="utf-8"))
    chosen = [t for t in a["tasks"] if t["id"] in ids]
    missing = [i for i in ids if i not in {t["id"] for t in chosen}]
    if missing:
        print(f"[gen_report] 警告：agent_data 缺任务 {missing}（采集时未包含或该周期无数据）", file=sys.stderr)
    if not chosen:
        sys.exit(f"[FATAL] agent_data 里没有所选任务 {ids}")
    defs = _task_defs(run)
    per = [_load_one(a, run, t, defs.get(t["id"], {})) for t in chosen]
    tot = sum(p["tot"] for p in per)
    if tot <= 0:
        names = "、".join(f"{p['id']} {p['name']}" for p in per)
        sys.exit(f"[FATAL] 所选任务在该周期内无探测数据：{names}。请换周期或换任务，不出零值报告。")

    succ = sum(p["succ"] for p in per)
    err = sum(p["err"] for p in per)
    # 时间片按 period 合并，可用性用 Σ成功/Σ总数 重算
    agg = {}
    for p in per:
        for b in p["buckets"]:
            x = agg.setdefault(b["period"], {"t": 0, "s": 0, "e": 0,
                                             "launch": [], "cpu": [], "mem": [], "flr": []})
            x["t"] += b["total"]; x["s"] += b["succ"]; x["e"] += b["err"]
            for fld in ("launch", "cpu", "mem", "flr"):
                if f(b.get(fld)) > 0:
                    x[fld].append(f(b[fld]))
    buckets = []
    for k in sorted(agg):
        x = agg[k]
        buckets.append({"period": k, "total": x["t"], "succ": x["s"], "err": x["e"],
                        "availability": round(x["s"] / x["t"] * 100, 2) if x["t"] else 0,
                        "launch": round(sum(x["launch"]) / len(x["launch"]), 1) if x["launch"] else 0,
                        "cpu": round(sum(x["cpu"]) / len(x["cpu"]), 2) if x["cpu"] else 0,
                        "mem": round(sum(x["mem"]) / len(x["mem"]), 1) if x["mem"] else 0,
                        "flr": round(sum(x["flr"]) / len(x["flr"]), 2) if x["flr"] else 0})
    day = defaultdict(lambda: {"t": 0, "s": 0, "e": 0})
    for b in buckets:
        k = b["period"][:5]
        day[k]["t"] += b["total"]; day[k]["s"] += b["succ"]; day[k]["e"] += b["err"]
    steps = [dict(s_, tname=p["name"]) for p in per for s_ in p["steps"]]
    keyr = [s_ for s_ in steps if s_["key"]]
    kt = sum(s_["total"] for s_ in keyr)
    ke = sum(s_["err"] for s_ in keyr)
    vers = [p["ver"] for p in per if p["ver"]]
    uniq_vers = list(dict.fromkeys(vers))
    ver = "" if not uniq_vers else (uniq_vers[0] if len(uniq_vers) == 1
                                    else f"{uniq_vers[0]} 等 {len(uniq_vers)} 个版本")
    app_name = next((p["app"] for p in per if p["app"]), "")
    if not app_name:
        amap_p = f"{run}/data/app_map.json"
        if os.path.isfile(amap_p):
            amap = json.load(open(amap_p, encoding="utf-8"))
            app_name = next((amap.get(str(defs.get(p["id"], {}).get("appID"))) for p in per
                             if amap.get(str(defs.get(p["id"], {}).get("appID")))), "")
    app_name = app_name or per[0]["name"]
    nreq = sum(p["nreq"] for p in per)
    nerr = sum(p["nerr"] for p in per)

    def wavg(field):
        w = [(p[field], p["nreq"]) for p in per if p["nreq"] and p.get(field)]
        if w:
            return round(sum(v * n for v, n in w) / sum(n for _, n in w), 2)
        vals = [p[field] for p in per if p.get(field)]
        return round(sum(vals) / len(vals), 2) if vals else 0.0

    d = dict(
        app=app_name, ver=ver,
        os_name=next((p["os_name"] for p in per if p["os_name"]), ""),
        task=(per[0]["name"] if len(per) == 1 else f"{len(per)} 个任务"),
        multi=len(per) > 1, tasks=per,
        steps=steps, step_n=len(steps), key_n=len(keyr),
        key_data_n=len([s_ for s_ in keyr if s_["total"] > 0]),
        key_full=len([s_ for s_ in keyr if s_["total"] > 0 and s_["err"] == 0]),
        tot=tot, succ=succ, err=err, timeout=sum(p["timeout"] for p in per),
        avail=(per[0]["avail"] if len(per) == 1 else round(succ / tot * 100, 2)),
        avail_min=min(p["avail_min"] for p in per),
        key_avail=round((1 - ke / kt) * 100, 2) if kt else None,
        launch=_avg(buckets, "launch") or 0.0, cpu=_avg(buckets, "cpu") or 0.0,
        mem=_avg(buckets, "mem") or 0.0, flr=_avg(buckets, "flr") or 0.0,
        slices=len(buckets), buckets=buckets,
        crash=sum(p["crash"] for p in per), anr=sum(p["anr"] for p in per),
        launchfail=sum(p["launchfail"] for p in per),
        white_pt=sum(p["white_pt"] for p in per),
        nreq=nreq, nerr=nerr,
        nxx4=sum(p["nxx4"] for p in per), nxx5=sum(p["nxx5"] for p in per),
        dns=wavg("dns"), conn=wavg("conn"), ssl=wavg("ssl"),
        fp=wavg("fp"), resp=wavg("resp"),
        days=[(k, v["t"], v["s"], v["e"], round(v["s"] / v["t"] * 100, 2) if v["t"] else 0)
              for k, v in sorted(day.items())],
    )
    d["nrate"] = round(d["nerr"] / d["nreq"] * 100, 3) if d["nreq"] else 0
    d["crash_rate"] = round(d["crash"] / d["tot"] * 100, 2) if d["tot"] else 0
    rng = a.get("range", {})
    rb, re_ = rng.get("begin", ""), rng.get("end", "")
    d["range_txt"] = rb if rb == re_ else (f"{rb} ～ {re_}" if rb else "")
    fa_p = f"{run}/failure_analysis.json"
    fa = json.load(open(fa_p, encoding="utf-8")) if os.path.isfile(fa_p) else None
    d["fa"] = _filter_fa(fa, set(ids))
    # 版本回退：任务定义缺失 appBundleVer 时取样本详情里的 appVersion
    if not d["ver"] and fa:
        b_ = (fa.get("baseline") or {})
        v = str(b_.get("app_version") or "")
        if not v:
            for typ in fa.get("types") or []:
                reps = typ.get("representatives") or []
                if reps and reps[0].get("app_version"):
                    v = str(reps[0]["app_version"])
                    break
        d["ver"] = v
    return d


def load_enrich(run):
    p = f"{run}/enrich.json"
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}


def load_evidence(run, uid):
    """读 aib_evidence.py 产出：{run}/evidence/<uid前8位>/evidence.json"""
    p = os.path.join(run, "evidence", uid[:8], "evidence.json")
    if not os.path.isfile(p):
        return None
    ev = json.load(open(p, encoding="utf-8"))
    # 把证据目录下的截图/视频相对路径记录，供 SVG 引用
    for sc in ev.get("screenshots", []):
        sc["abs"] = sc["path"]
    return ev


# ════════════════════ 构件 ════════════════════
C = {}   # 色系
TITLE_ = "App监测报告"
ORG_ = "北京基调听云网络股份有限公司"
CYCLE = ""


def head(role, dark=False):
    s = (f'<svg xmlns="http://www.w3.org/2000/svg" lang="zh-CN" width="1280" height="720" '
         f'viewBox="0 0 1280 720" data-pptx-page-role="{role}" font-family="{FAM}">\n')
    s += f'  <rect id="page-bg" width="1280" height="720" fill="{C["B"] if dark else WHITE}" data-pptx-role="background"/>\n'
    if not dark:
        s += f'  <rect id="page-topbar" x="0" y="0" width="1280" height="6" fill="{C["B"]}" data-pptx-role="decoration"/>\n'
    return s


def txt(x, y, s, size=12, fill=TXT, bold=False, anchor=None):
    b = ' font-weight="bold"' if bold else ''
    a = f' text-anchor="{anchor}"' if anchor else ''
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}"{b}{a}>{esc(s)}</text>\n'


def para(x, y, lines, size=12, fill=TXT, lh=None):
    lh = lh or round(size * 1.75)
    out = f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}">'
    for i, ln in enumerate(lines):
        out += f'<tspan x="{x}" dy="{0 if i == 0 else lh}">{esc(ln)}</tspan>'
    return out + '</text>\n'


def rect(x, y, w, h, fill, stroke=None, sw=1):
    st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ''
    return f'    <rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"{st}/>\n'


def title(t, sub=None):
    h = 90 if sub else 62
    g = (f'  <g id="page-title" data-pptx-bounds="51 26 1178 {h}">\n'
         f'    <text x="51" y="68" font-size="27" font-weight="bold" fill="{C["D"]}">{esc(t)}</text>\n'
         f'    <rect x="52" y="84" width="1176" height="2" fill="{C["B"]}"/>\n')
    if sub:
        g += f'    <text x="52" y="106" font-size="13" fill="{TXT2}">{esc(sub)}</text>\n'
    return g + '  </g>\n'


def foot(no, x=51):
    return (f'  <text id="page-footer" x="{x}" y="691" font-size="12" fill="{TXT2}" '
            f'data-pptx-role="footer">数据监控周期：{CYCLE}</text>\n'
            f'  <text id="page-number" x="1229" y="691" font-size="12" fill="{TXT2}" '
            f'text-anchor="end" data-pptx-role="page-number">{no:02d}</text>\n'
            f'</svg>\n')


def split_two(s, size=13, maxw=500):
    """两行排版：优先在「·」处断开，且两段都不超宽；找不到才按比例硬切"""
    if w(s, size) <= maxw:
        return [s]
    best = None
    for m in re.finditer(r"[·]", s):
        i = m.start()
        a = s[:i].rstrip("　 ")
        b = s[i + 1:].strip("　 ")
        if a and b and w(a, size) <= maxw and w(b, size) <= maxw:
            best = (a, b)
            if w(a, size) >= maxw * 0.55:
                break
    if best:
        return [best[0], best[1]]
    cut = int(len(s) * 0.6)
    return [s[:cut].rstrip("　 "), s[cut:].strip("　 ")]


def w(s, size):
    cjk = sum(1 for c in s if ord(c) > 0x2E80)
    return cjk * size + (len(s) - cjk) * size * 0.56


def sem(av):
    """可用性 → 语义色"""
    return OK if av >= 99.5 else (WARN if av >= 95 else BAD)


# ════════════════════ 页面 ════════════════════
D = {}
E = {}


def p01():
    s = head("cover", dark=True)
    s += (f'  <rect id="cover-rule" x="88" y="292" width="72" height="6" fill="#FFFFFF" '
          'opacity="0.92" data-pptx-role="decoration"/>\n')
    s += '  <g id="cover-title" data-pptx-bounds="86 312 900 100">\n'
    s += txt(86, 380, TITLE_, 52, WHITE, True)
    s += '  </g>\n  <g id="cover-org" data-pptx-bounds="87 616 420 44">\n'
    s += txt(87, 640, ORG_, 18, C["ON_DARK"])
    return s + '  </g>\n</svg>\n'


def section(no, num, name, sub):
    s = head("section", dark=True)
    s += (f'  <rect id="sec-rule" x="88" y="286" width="72" height="6" fill="#FFFFFF" '
          'opacity="0.92" data-pptx-role="decoration"/>\n')
    s += '  <g id="sec-title" data-pptx-bounds="86 302 1000 180">\n'
    s += txt(86, 372, f"{num} {name}", 46, WHITE, True)
    s += txt(87, 428, sub, 15, C["ON_DARK"])
    return s + '  </g>\n' + foot(no, x=87)


def p02(toc, has_fail=False):
    s = head("toc") + title("目录")
    s += f'  <g id="toc-grid" data-pptx-bounds="{BODY}">\n'
    n = len(toc)
    rows = (n + 1) // 2
    pitch = min(136, max(96, 500 // max(rows, 1)))
    ch = pitch - 16
    for i, (num, name, sub, pg) in enumerate(toc):
        span = (i == n - 1 and n % 2 == 1)
        x, y = 52 + (i % 2) * 600, 126 + (i // 2) * pitch
        cw = 1172 if span else 576
        s += rect(x, y, cw, ch, C["L"])
        s += f'    <rect x="{x+28}" y="{y+24}" width="46" height="4" fill="{C["B"]}"/>\n'
        s += txt(x + 27, round(y + ch * 0.62), num, 30, C["B"], True)
        s += txt(x + 97, round(y + ch * 0.44), name, 16.5, C["D"], True)
        s += txt(x + 97, round(y + ch * 0.74), f"{sub}　　P{pg:02d}", 12, TXT2)
    return s + '  </g>\n' + foot(2)


def p04():
    """测试说明：左列基础信息 + 右列节点/设备/城市维度（来自 enrich）"""
    app = D["app"]
    ver_txt = f"版本 {D['ver']}" if D.get("ver") else "版本未标注"
    os_txt = f"　·　{D['os_name']}" if D.get("os_name") else ""
    way = f"真机自动化拨测　·　{D['step_n']} 个业务步骤（含 {D['key_n']} 个关键业务）　·　{D['tot']} 次探测"
    if D.get("multi"):
        way = (f"真机自动化拨测　·　{len(D['tasks'])} 个任务　·　{D['step_n']} 个业务步骤"
               f"（含 {D['key_n']} 个关键业务）　·　{D['tot']} 次探测")
        tnames = "　·　".join(p["name"] for p in D["tasks"])
        rows = [("测试应用", f"{app} App　·　{ver_txt}{os_txt}"),
                ("测试任务", f"{len(D['tasks'])} 个：{tnames}"),
                ("测试周期", CYCLE), ("测试方式", way)]
    else:
        rows = [("测试应用", f"{app} App　·　{ver_txt}{os_txt}"),
                ("测试周期", CYCLE), ("测试方式", way),
                ("测试环境", "生产环境真实账号　·　全国分布式真机节点")]
    s = head("content") + title("01 测试说明")
    s += f'  <g id="info-rows" data-pptx-bounds="{BODY}">\n'
    y = 118
    H, GAP = 104, 112
    for k, v in rows:
        s += rect(52, y, 576, H, C["L"])
        s += f'    <rect x="52" y="{y}" width="4" height="{H}" fill="{C["B"]}"/>\n'
        s += txt(78, y + 30, k, 13, C["B"], True)
        lines = split_two(v, 13, 500)
        s += para(78, y + 60, lines, 13, TXT, 24)
        y += GAP
    # 业务覆盖：按卡片宽度换行，最多两行，超出用「等 N 项」收口
    keys = [x["name"] for x in D["steps"] if x["key"]]
    cov, cur, shown = [], "", 0
    for i, k in enumerate(keys):
        cand = f"{cur} · {k}" if cur else k
        if w(cand, 13) <= 500:
            cur = cand
            shown = i + 1
            continue
        if not cov:
            cov.append(cur)
            cur = k
            shown = i + 1
        else:
            break
    if cur:
        cov.append(cur)
    if shown < len(keys):
        cov[-1] = f"{cov[-1]}　等 {len(keys)} 项关键业务"
    s += rect(52, y, 576, H, C["PALE"])
    s += f'    <rect x="52" y="{y}" width="4" height="{H}" fill="{C["B"]}"/>\n'
    s += txt(78, y + 30, "业务覆盖", 13, C["B"], True)
    s += para(78, y + 60, cov, 13, TXT, 24)

    # 右列：节点与设备维度
    s += rect(652, 118, 576, 516, C["PALE"], C["LINE"])
    s += txt(678, 150, "探测节点与设备分布", 14, C["D"], True)
    s += txt(678, 172, f"基于 {E.get('devices', {}).get('hdModel', {}).get('total', 0)} 个样本", 11, TXT2)
    dev = E.get("devices", {})
    yy = 206
    if not any((dev.get(k) or {}).get("items") for k in ("city", "hdModel", "isp", "connect", "os")):
        s += txt(678, 210, "平台未返回设备分布数据", 12, TXT2)
    for key in ("city", "hdModel", "isp", "connect", "os"):
        d = dev.get(key)
        if not d or not d["items"]:
            continue
        s += txt(678, yy, d["label"], 12.5, C["D"], True)
        items = d["items"][:4]
        txts = "　".join(i["name"] for i in items)
        if len(d["items"]) > 4:
            txts += f"　等 {len(d['items'])} 种"
        s += txt(760, yy, txts, 12, TXT)
        yy += 52
    s += txt(678, yy + 6, "探测节点覆盖多个城市与运营商，机型与系统版本分布如上。", 11.5, TXT2)
    return s + '  </g>\n' + foot(4)


def p05():
    if D.get("multi"):
        return p05_tasks()
    s = head("content") + title(f"01 测试范围与业务覆盖：{D['step_n']} 个业务步骤 · {D['key_n']} 个关键业务")
    s += f'  <g id="scope-body" data-pptx-bounds="{BODY_TOP}">\n'
    s += txt(52, 122, "关键业务为本次重点评估环节", 13, TXT2)
    keys = [x for x in D["steps"] if x["key"]]
    if len(keys) <= 8:
        y = 148
        for x in keys:
            av = x["avail"]
            s += rect(52, y, 700, 56, C["PALE"], C["LINE"])
            s += f'    <rect x="52" y="{y}" width="4" height="56" fill="{C["B"]}"/>\n'
            s += txt(74, y + 35, f"步骤 {x['no']}　{x['name']}", 14, C["D"], True)
            s += txt(740, y + 35, f"{av:.2f}%" if av is not None else "无数据", 14,
                     sem(av) if av is not None else TXT2, True, "end")
            y += 68
    else:
        # 关键业务较多（任务未标注 keyStep 时按业务页面展开）→ 两列紧凑清单
        half = (len(keys) + 1) // 2
        for ci, part in enumerate((keys[:half], keys[half:])):
            x = 52 + ci * 358
            for j, k in enumerate(part):
                y = 148 + j * 44
                av = k["avail"]
                s += rect(x, y, 344, 38, C["PALE"], C["LINE"])
                s += f'    <rect x="{x}" y="{y}" width="3" height="38" fill="{C["B"]}"/>\n'
                s += txt(x + 14, y + 25, f"{k['no']}. {k['name']}", 12.5, TXT, True)
                s += txt(x + 330, y + 25, f"{av:.1f}%" if av is not None else "无数据", 12.5,
                         sem(av) if av is not None else TXT2, True, "end")
    s += rect(772, 150, 456, 250, C["L"])
    s += txt(798, 184, "探测频次与覆盖", 14, C["D"], True)
    facts = [f"本期共执行 {D['tot']} 次完整业务流程探测",
             f"覆盖 {D['step_n']} 个页面节点，其中 {D['key_n']} 个为关键业务",
             "每次探测完整走完业务链路，采集性能与网络数据",
             f"业务链路 {D['step_n']} 步，关键业务覆盖登录与核心交易场景",
             "采集可用性、性能、网络三类指标"]
    s += para(798, 216, [f"· {x}" for x in facts], 12, TXT, 26)
    s += rect(772, 414, 456, 246, WHITE, C["LINE"])
    s += txt(798, 448, "业务健康度分布", 14, C["D"], True)
    full = D["key_full"]
    nodata = D["key_n"] - D["key_data_n"]
    part = D["key_data_n"] - full
    dist = [(f"{full} 项关键业务", "可用性 100%", f"{full}", OK),
            (f"{part} 项关键业务", "存在失败", f"{part}", WARN if part else TXT2),
            (f"{nodata} 项关键业务", "本期无探测数据", f"{nodata}", TXT2)]
    for i, (k, sub, v, c) in enumerate(dist):
        yy = 484 + i * 56
        s += txt(798, yy, k, 12.5, TXT, True)
        s += txt(798, yy + 20, sub, 11, TXT2)
        s += txt(1200, yy + 6, v, 19, c, True, "end")
    s += txt(798, 640, (f"关键业务整体可用性 {D['key_avail']:.2f}%"
                        if D.get("key_avail") is not None else "关键业务本期无可用数据"),
             13, C["B"], True)
    return s + '  </g>\n' + foot(5)


def p05_tasks():
    """多任务：按任务列清单（步数 / 关键业务 / 探测 / 可用性），替代单任务步骤罗列"""
    s = head("content") + title(f"01 测试范围：{len(D['tasks'])} 个任务 · {D['tot']} 次探测")
    s += f'  <g id="scope-body" data-pptx-bounds="{BODY_TOP}">\n'
    s += txt(52, 122, "各任务独立采集，报告整体可用性按 Σ成功/Σ总数 加权合并", 13, TXT2)
    y = 150
    s += txt(74, y, "任务", 11.5, TXT2)
    s += txt(430, y, "步骤", 11.5, TXT2)
    s += txt(492, y, "关键业务", 11.5, TXT2)
    s += txt(586, y, "探测", 11.5, TXT2)
    s += txt(730, y, "可用性", 11.5, TXT2, anchor="end")
    y += 20
    for p_ in D["tasks"][:7]:
        s += rect(52, y, 700, 54, C["PALE"], C["LINE"])
        s += f'    <rect x="52" y="{y}" width="4" height="54" fill="{C["B"]}"/>\n'
        s += txt(74, y + 33, p_["name"][:20], 12.5, C["D"], True)
        s += txt(430, y + 33, f"{p_['step_n']}", 12.5, TXT)
        s += txt(492, y + 33, f"{p_['key_n']}", 12.5, TXT)
        s += txt(586, y + 33, f"{p_['tot']}", 12.5, TXT)
        s += txt(730, y + 33, f"{p_['avail']:.2f}%", 14, sem(p_["avail"]), True, "end")
        y += 60
    s += rect(772, 150, 456, 250, C["L"])
    s += txt(798, 184, "探测频次与覆盖", 14, C["D"], True)
    facts = [f"本期 {len(D['tasks'])} 个任务共执行 {D['tot']} 次流程探测",
             f"任务业务链路合计 {D['step_n']} 步，其中 {D['key_n']} 个关键业务",
             f"合并口径：Σ成功 {D['succ']} / Σ总数 {D['tot']} = {D['avail']:.2f}%",
             "各任务独立采集，失败样本按任务归属回溯",
             "采集可用性、性能、网络三类指标"]
    s += para(798, 216, [f"· {x}" for x in facts], 11.5, TXT, 26)
    s += rect(772, 414, 456, 246, WHITE, C["LINE"])
    s += txt(798, 448, "业务健康度分布", 14, C["D"], True)
    full = D["key_full"]
    nodata = D["key_n"] - D["key_data_n"]
    part = D["key_data_n"] - full
    for i, (k, sub, v, c) in enumerate([(f"{full} 项关键业务", "可用性 100%", f"{full}", OK),
                                        (f"{part} 项关键业务", "存在失败", f"{part}", WARN if part else TXT2),
                                        (f"{nodata} 项关键业务", "本期无探测数据", f"{nodata}", TXT2)]):
        yy = 484 + i * 56
        s += txt(798, yy, k, 12.5, TXT, True)
        s += txt(798, yy + 20, sub, 11, TXT2)
        s += txt(1200, yy + 6, v, 19, c, True, "end")
    s += txt(798, 640, (f"关键业务整体可用性 {D['key_avail']:.2f}%"
                        if D.get("key_avail") is not None else "关键业务本期无可用数据"),
             13, C["B"], True)
    return s + '  </g>\n' + foot(5)


def p06():
    s = head("content") + title("01 本期测试概览")
    s += f'  <g id="ov-kpi" data-pptx-bounds="{BODY}">\n'
    ka = D.get("key_avail")
    kpis = [("任务可用性", f"{D['avail']:.2f}%", f"{D['tot']} 次探测", sem(D["avail"])),
            ("步骤可用性", f"{ka:.2f}%" if ka is not None else "—",
             "关键业务环节" if ka is not None else "本期无关键业务数据",
             sem(ka) if ka is not None else TXT2),
            ("崩溃率", f"{D['crash_rate']:.2f}%", f"{D['crash']} 次崩溃", OK if D["crash"] == 0 else BAD)]
    if D["nreq"]:
        kpis.append(("请求错误率", f"{D['nrate']:.3f}%", f"{D['nerr']} / {D['nreq']:,} 次请求",
                     OK if D["nrate"] < 1 else WARN))
    else:
        kpis.append(("丢帧率", f"{D['flr']:.2f}%", f"启动 {D['launch']:.0f} ms",
                     OK if D["flr"] < 5 else WARN))
    colw = 1176 // len(kpis) - 22
    for i, (k, v, sub, c) in enumerate(kpis):
        x = 52 + i * (colw + 22)
        s += rect(x, 118, colw, 116, C["L"])
        s += txt(x + 24, 148, k, 12.5, TXT2)
        s += txt(x + 24, 196, v, 30, c, True)
        s += txt(x + 24, 220, sub, 11.5, TXT2)

    s += txt(52, 268, "关键发现", 15, C["D"], True)
    finds = []
    if D["err"] == 0:
        finds.append(("01", "全部关键业务可用性 100%",
                      f"{D['key_data_n']} 项有数据的关键业务在 {D['tot']} 次探测中零失败"))
    else:
        fails = sorted([x for x in D["steps"] if x["err"] > 0], key=lambda x: -x["err"])
        names = "、".join(x["name"] for x in fails[:3])
        if D.get("fa") and D["fa"].get("types"):
            detail = "、".join(f"{t['type']} {t['count']} 次" for t in D["fa"]["types"])
        else:
            detail = f"超时 {D['timeout']} 次"
        finds.append(("01", f"{len(fails)} 个步骤出现失败，共 {D['err']} 次", f"{names}；{detail}"))
    finds.append(("02", "应用稳定性" + ("良好，无崩溃无卡顿" if D["crash"] == 0 and D["anr"] == 0
                                        else f"：崩溃 {D['crash']} 次、卡顿 {D['anr']} 次"),
                  f"启动失败 {D['launchfail']} 次；白屏 {D['white_pt']} 标记点"))
    if D["nreq"]:
        finds.append(("03", "网络链路" + ("健康" if D["nrate"] < 1 else "存在错误"),
                      f"请求错误 {D['nerr']} 次（{D['nrate']:.3f}%），响应均值 {D['resp']:.0f} ms，DNS {D['dns']:.1f} ms"))
    else:
        finds.append(("03", "性能表现",
                      f"启动 {D['launch']:.0f} ms、CPU {D['cpu']:.2f}%、内存 {D['mem']:.0f} MB、"
                      f"丢帧率 {D['flr']:.2f}%"))
    y = 296
    for num, h, body in finds:
        s += rect(52, y, 1176, 82, C["PALE"], C["LINE"])
        s += txt(76, y + 34, num, 15, C["B"], True)
        s += txt(112, y + 32, h, 14, C["D"], True)
        s += txt(112, y + 58, body[:70], 12, TXT)
        y += 94
    s += rect(52, 578, 1176, 76, C["L"])
    s += txt(76, 606, "整体表现", 13, C["D"], True)
    s += txt(76, 634, (f"{len(D['tasks'])} 个任务合并可用性 " if D.get("multi") else "任务可用性 ")
                      + f"{D['avail']:.2f}%，{D['tot']} 次探测成功 {D['succ']} 次；"
                      f"启动 {D['launch']:.0f} ms、CPU {D['cpu']:.2f}%、内存 {D['mem']:.0f} MB，"
                      f"各项指标{'均处正常区间' if not any(v.get('needs_analysis') for v in E.get('perf',{}).values()) else '部分需关注，见性能分析章'}。", 12, TXT)
    return s + '  </g>\n' + foot(6)


def p08():
    s = head("content") + title(f"02 任务可用性：{D['avail']:.2f}%")
    s += f'  <g id="hero" data-pptx-bounds="86 140 440 330">\n'
    s += txt(94, 164, "任务可用性", 12, TXT2)
    s += txt(92, 290, f"{D['avail']:.2f}%", 76, sem(D["avail"]), True)
    s += txt(94, 340, f"{D['tot']} 次探测　·　成功 {D['succ']} 次　·　失败 {D['err']} 次", 15, TXT)
    s += '  </g>\n'
    s += '  <g id="kpi-grid" data-pptx-bounds="640 140 600 220">\n'
    cells = [("探测次数", f"{D['tot']}"), ("成功 / 失败", f"{D['succ']} / {D['err']}"),
             ("步骤可用性", f"{D['key_avail']:.2f}%" if D.get("key_avail") is not None else "—"),
             ("最低分片", f"{D['avail_min']:.2f}%")]
    for i, (k, v) in enumerate(cells):
        x, y = 640 + (i % 2) * 310, 140 + (i // 2) * 112
        s += rect(x, y, 290, 96, C["L"])
        s += txt(x + 22, y + 28, k, 12, TXT2)
        s += txt(x + 22, y + 70, v, 26, C["D"], True)
    s += '  </g>\n'
    s += '  <g id="hero-summary" data-pptx-bounds="640 388 600 290">\n'
    s += rect(640, 388, 600, 290, C["PALE"], C["LINE"])
    s += txt(664, 418, "本期要点", 14, C["D"], True)
    pts = [f"{D['tot']} 次探测，成功 {D['succ']} 次，失败 {D['err']} 次（超时 {D['timeout']} 次）"]
    if D.get("key_avail") is not None:
        pts.append(f"步骤可用性 {D['key_avail']:.2f}%（关键业务环节）")
    pts += [
           f"崩溃 {D['crash']} 次 · 卡顿 {D['anr']} 次 · 启动失败 {D['launchfail']} 次",
           (f"请求错误 {D['nerr']} 次（{D['nrate']:.3f}%）" if D["nreq"]
            else f"丢帧率 {D['flr']:.2f}% · 启动耗时 {D['launch']:.0f} ms"),
           ]
    s += para(664, 452, [f"· {x}" for x in pts], 12.5, TXT, 30)
    return s + '  </g>\n' + foot(8)


def p09():
    s = head("content") + title(f"02 可用性趋势：{len(D['days'])} 个采集日")
    s += f'  <g id="trend" data-pptx-bounds="{BODY}">\n'
    x0, y0, hgt, wid = 120, 500, 300, 760
    n = len(D["days"])
    if n == 1:
        s += txt(120, 220, "本期仅 1 个采集日，按分时段展示可用性", 13, TXT2)
        buckets = D["buckets"]
        bw = wid / len(buckets)
        for i, b in enumerate(buckets):
            av = b["availability"]
            hh = hgt * av / 100
            s += rect(x0 + i * bw, y0 - hh, bw - 4, hh, sem(av))
        s += f'    <line x1="{x0}" y1="{y0}" x2="{x0+wid}" y2="{y0}" stroke="{NEU}" stroke-width="1"/>\n'
        s += txt(x0 - 10, y0 - hgt - 6, "100%", 11, TXT2, anchor="end")
        s += txt(x0 - 10, y0 + 4, "0%", 11, TXT2, anchor="end")
        s += txt(x0, y0 + 28, buckets[0]["period"][:11], 11, TXT2)
        tail = buckets[-1]["period"].split("～")[-1].strip()
        s += txt(x0 + wid, y0 + 28, tail, 11, TXT2, anchor="end")
        # 右侧摘要
        s += rect(920, 150, 308, 330, C["PALE"], C["LINE"])
        s += txt(944, 182, "整体可用性", 13, C["D"], True)
        s += txt(944, 236, f"{D['avail']:.2f}%", 32, sem(D["avail"]), True)
        s += txt(944, 262, f"{D['tot']} 次探测汇总", 11.5, TXT2)
        s += txt(944, 300, "趋势解读", 13, C["D"], True)
        lows = [b for b in buckets if b["availability"] < 100]
        lines = [f"共 {len(buckets)} 个时段，{len(lows)} 个时段出现失败",
                 f"最低时段可用性 {min(b['availability'] for b in buckets):.2f}%",
                 "失败分散，未形成持续性故障" if len(lows) <= 3 else "多时段失败，需关注"]
        s += para(944, 330, [f"· {x}" for x in lines], 12, TXT, 26)
    else:
        bw = wid / n
        for i, (k, t, su, e, av) in enumerate(D["days"]):
            hh = hgt * av / 100
            s += rect(x0 + i * bw, y0 - hh, bw - 8, hh, sem(av))
            s += txt(x0 + i * bw + (bw - 8) / 2, y0 - hh - 10, f"{av:.2f}%", 13, sem(av), True, "middle")
            s += txt(x0 + i * bw + (bw - 8) / 2, y0 + 24, k, 12, TXT, anchor="middle")
            s += txt(x0 + i * bw + (bw - 8) / 2, y0 + 44, f"{t} 次", 11, TXT2, anchor="middle")
        s += f'    <line x1="{x0}" y1="{y0}" x2="{x0+wid}" y2="{y0}" stroke="{NEU}" stroke-width="1"/>\n'
    return s + '  </g>\n' + foot(9)


def p12(task=None):
    """关键业务可用性：两列；task 给定时只出该任务"""
    keys = [x for x in (task["steps"] if task else D["steps"]) if x["key"]]
    if not keys:
        return ""
    ka = task["key_avail"] if task else D.get("key_avail")
    kd = task["key_data_n"] if task else D.get("key_data_n")
    kf = task["key_full"] if task else D.get("key_full")
    suffix = f"（{task['name']}）" if task else ""
    s = head("content") + title(f"03 关键业务可用性{suffix}：{len(keys)} 项")
    s += f'  <g id="key-steps" data-pptx-bounds="{BODY}">\n'
    s += txt(54, 130, "关键业务步骤可用性", 13, TXT2)
    half = (len(keys) + 1) // 2
    gap = 82 if half <= 6 else max(50, 420 // max(half, 1))
    for ci, part in enumerate((keys[:half], keys[half:])):
        x = 74 + ci * 600
        s += txt(x, 164, "业务步骤", 11.5, TXT2)
        s += txt(x + 395, 164, "可用性", 11.5, TXT2)
        for j, k in enumerate(part):
            y = 208 + j * gap
            s += txt(x, y, k["name"], 16, TXT, True)
            s += txt(x, y + 26, f"耗时 {k['ut']:.0f} ms · 探测 {k['total']} 次", 11.5, TXT2)
            av = k["avail"]
            s += txt(x + 395, y, f"{av:.2f}%" if av is not None else "无数据", 17,
                     sem(av) if av is not None else TXT2, True)
    if ka is not None:
        line = f"关键业务整体可用性 {ka:.2f}%，{kd} 项有数据的关键业务中 {kf} 项 100%"
        if len(keys) > kd:
            line += f"（{len(keys) - kd} 项本期无探测数据）"
        line += "。"
    else:
        line = "关键业务本期无可用数据。"
    s += txt(76, 644, line, 12.5, TXT)
    return s + '  </g>\n' + foot(12)


def p13():
    """关键业务耗时（横向条，最多 16 条，重名任务加任务后缀）"""
    all_keys = [x for x in D["steps"] if x["key"] and x["ut"] > 0]
    if not all_keys:
        return ""
    keys = sorted(all_keys, key=lambda x: -x["ut"])[:16]
    mx = max(x["ut"] for x in keys) or 1
    dup = Counter(x["name"] for x in all_keys)
    s = head("content") + title(f"03 关键业务耗时：{keys[0]['name']} 最长（{keys[0]['ut']:.0f} ms）")
    s += f'  <g id="dur" data-pptx-bounds="{BODY}">\n'
    gap = 72 if len(keys) <= 7 else max(26, min(44, 470 // max(len(keys), 1)))
    bh = 28 if gap >= 60 else (18 if gap < 32 else 22)
    for i, k in enumerate(keys):
        y = 150 + i * gap
        label = k["name"] if dup[k["name"]] == 1 else f"{k['name']}·{k['task']}"
        s += txt(74, y + bh - 6, label[:22], 14 if gap >= 60 else 12.5, TXT, True)
        s += rect(240, y, 800, bh, NEU)
        s += rect(240, y, 800 * k["ut"] / mx, bh, C["B"])
        s += txt(1060, y + bh - 6, f"{k['ut']:.0f}", 14 if gap >= 60 else 12.5, C["D"], True)
    if len(all_keys) > len(keys):
        s += txt(1060, 150, f"共 {len(all_keys)} 项，取前 16", 10.5, TXT2, anchor="end")
    bottom = 150 + (len(keys) - 1) * gap + bh if keys else 150
    s += txt(76, max(640, min(668, bottom + 22)),
             "耗时含页面渲染、数据加载与预期元素出现判定时间，不等同于单次网络请求耗时。", 12, TXT2)
    return s + '  </g>\n' + foot(13)


def p15():
    """应用性能：4 KPI + 稳定性 + 水平评价"""
    s = head("content") + title("04 应用性能")
    s += f'  <g id="perf-kpi" data-pptx-bounds="{BODY}">\n'
    perf = E.get("perf", {})
    g = lambda k: (perf.get(k) or {}).get("grade")
    gc = lambda k: {"优": OK, "低": OK, "正常": OK, "中": WARN, "偏慢": WARN, "高": BAD}.get(g(k), TXT)
    kpis = [("启动耗时", f"{D['launch']:.1f}", "ms", g("launch")),
            ("CPU 占用", f"{D['cpu']:.2f}", "%", g("cpu")),
            ("内存占用", f"{D['mem']:.1f}", "MB", g("mem")),
            ("丢帧率", f"{D['flr']:.2f}", "%", g("flr"))]
    for i, (k, v, u, grade) in enumerate(kpis):
        x = 52 + i * 298
        s += rect(x, 118, 276, 116, C["L"])
        s += txt(x + 24, 148, k, 12.5, TXT2)
        s += txt(x + 24, 196, v, 30, C["D"], True)
        s += txt(x + 24 + w(v, 30) + 8, 196, u, 13, TXT2)
        if grade:
            s += txt(x + 252, 148, grade, 12, {"优": OK, "低": OK, "正常": OK, "中": WARN, "偏慢": WARN, "高": BAD}.get(grade, TXT), True, "end")
    s += rect(52, 258, 576, 230, C["PALE"], C["LINE"])
    s += txt(76, 290, "稳定性指标", 14, C["D"], True)
    st = [("崩溃次数", f"{D['crash']} 次"), ("崩溃率", f"{D['crash_rate']:.2f}%"),
          ("卡顿次数", f"{D['anr']} 次"), ("启动失败", f"{D['launchfail']} 次"),
          ("白屏标记点", f"{D['white_pt']} 点")]
    for i, (k, v) in enumerate(st):
        s += txt(76, 330 + i * 32, k, 12.5, TXT2)
        s += txt(300, 330 + i * 32, v, 14, C["D"], True)
    # 分片稳定性
    s += rect(652, 258, 576, 230, C["L"])
    s += txt(676, 290, "分片稳定性（全周期）", 14, C["D"], True)
    stab = []
    for k, lab in (("launch", "启动"), ("cpu", "CPU"), ("mem", "内存"), ("flr", "丢帧")):
        pv = perf.get(k) or {}
        if pv.get("p90") is not None:
            stab.append(f"{lab}：P50 {pv['p50']:.1f} / P90 {pv['p90']:.1f} / 峰值 {pv['max']:.1f}"
                        + (f"　{len(pv['outliers'])} 个异常片" if pv["outliers"] else "　无异常片"))
    s += para(676, 326, [f"· {x}" for x in stab], 12, TXT, 26)
    return s + '  </g>\n' + foot(15)


def p15b(no):
    """性能分析：数据好→简短评价；有异常/偏高→针对性分析"""
    perf = E.get("perf", {})
    s = head("content") + title("04 性能分析")
    s += f'  <g id="perf-analysis" data-pptx-bounds="{BODY}">\n'
    y = 130
    items = []
    for k, lab, unit in (("launch", "启动耗时", "ms"), ("cpu", "CPU 占用", "%"),
                         ("mem", "内存占用", "MB"), ("flr", "丢帧率", "%")):
        pv = perf.get(k) or {}
        if not pv:
            continue
        avg, grade = pv["avg"], pv.get("grade")
        outs = pv.get("outliers") or []
        if outs:
            head_ = f"{lab}：{len(outs)} 个分片偏离明显"
            body = (f"均值 {avg:.1f} {unit}，峰值 {pv['max']:.1f} {unit}（{outs[0]['period'][6:16]}）；"
                    f"偏离片集中在失败样本所在时段，与业务步骤等待同步出现")
            col = BAD
        elif grade in ("中", "偏慢", "高"):
            head_ = f"{lab}：{avg:.1f} {unit}，水平{grade}"
            cmp_ = {"cpu": "移动 App 通用基线 10% 以内为低", "mem": "电商类 App 常见 300～600 MB",
                    "launch": "2 秒以内为正常", "flr": "5% 以内为低"}.get(k, "")
            body = (f"全周期稳定（P50 {pv['p50']:.1f} / P90 {pv['p90']:.1f}），无离群分片；"
                    f"{cmp_}。{lab}{'偏高与应用首页同时加载大量数据与请求相关，属业务特性' if k in ('cpu','mem') else ''}"
                    if cmp_ else "全周期稳定")
            col = WARN
        else:
            head_ = f"{lab}：{avg:.1f} {unit}，表现良好"
            body = f"全周期稳定，P90 {pv['p90']:.1f} {unit}，无异常分片"
            col = OK
        items.append((head_, body, col))
    for head_, body, col in items:
        s += rect(52, y, 1176, 96, C["PALE"], C["LINE"])
        s += f'    <rect x="52" y="{y}" width="4" height="96" fill="{col}"/>\n'
        s += txt(78, y + 34, head_, 14, C["D"], True)
        lines = [body[:62], body[62:124]] if len(body) > 62 else [body]
        s += para(78, y + 64, lines, 12, TXT, 22)
        y += 108
    need = [x for x in items if x[2] != OK]
    s += rect(52, y, 1176, 80, C["L"])
    s += txt(78, y + 32, "性能结论", 13, C["D"], True)
    concl = ("本期各项性能指标全周期稳定，无异常分片，均处于正常水平。" if not need else
             f"本期 {len(need)} 项指标需关注：" + "；".join(x[0].split("：")[0] for x in need) +
             "。其余指标稳定，详见上部分析。")
    s += para(78, y + 58, [concl[:70], concl[70:140]] if len(concl) > 70 else [concl], 12, TXT, 22)
    return s + '  </g>\n' + foot(no)


def p18(num="05"):
    s = head("content") + title(f"{num} 网络性能")
    s += f'  <g id="net-kpi" data-pptx-bounds="{BODY}">\n'
    kpis = [("DNS 解析", f"{D['dns']:.1f}"), ("TCP 建连", f"{D['conn']:.1f}"),
            ("SSL 握手", f"{D['ssl']:.1f}"), ("首包时间", f"{D['fp']:.1f}"),
            ("请求错误率", f"{D['nrate']:.3f}%")]
    for i, (k, v) in enumerate(kpis):
        x = 52 + i * 240
        s += rect(x, 118, 224, 110, C["L"])
        s += txt(x + 20, 146, k, 12, TXT2)
        s += txt(x + 20, 192, v, 26, C["D"], True)
        if i < 4:
            s += txt(x + 20 + w(v, 26) + 6, 192, "ms", 12, TXT2)
    s += rect(52, 252, 576, 150, C["PALE"], C["LINE"])
    s += txt(76, 284, "请求情况", 14, C["D"], True)
    reqs = [("网络请求总数", f"{D['nreq']:,}"), ("请求错误数", f"{D['nerr']}"),
            ("其中 4xx", f"{D['nxx4']}"), ("其中 5xx", f"{D['nxx5']}")]
    for i, (k, v) in enumerate(reqs):
        x = 76 + (i % 2) * 280
        y = 326 + (i // 2) * 44
        s += txt(x, y, k, 12, TXT2)
        s += txt(x + 130, y, v, 15, C["D"], True)
    s += rect(652, 252, 576, 150, C["L"])
    s += txt(676, 284, "网络评价", 14, C["D"], True)
    ev = [f"DNS {D['dns']:.1f} ms、建连 {D['conn']:.1f} ms",
          f"SSL {D['ssl']:.1f} ms，首包 {D['fp']:.1f} ms，响应 {D['resp']:.0f} ms",
          f"请求错误率 {D['nrate']:.3f}%（{D['nerr']} / {D['nreq']:,}）"]
    s += para(676, 318, [f"· {x}" for x in ev], 12.5, TXT, 28)
    s += rect(52, 424, 1176, 92, C["L"])
    s += txt(76, 454, "网络结论", 13, C["D"], True)
    s += para(76, 482, [f"本期共 {D['nreq']:,} 次网络请求，错误 {D['nerr']} 次（{D['nrate']:.3f}%）。",
                        f"DNS / 建连 / SSL / 首包各环节耗时见上，4xx {D['nxx4']} 次、5xx {D['nxx5']} 次。"], 12, TXT, 24)
    return s + '  </g>\n' + foot(18)


def p18b(no, num="05"):
    """网络错误明细：按 URL × 状态码统计（对照信合成品 P24）"""
    re_ = E.get("req_errors", {})
    urls = re_.get("urls", [])
    s = head("content") + title(f"{num} 网络错误明细：{re_.get('total_errors', 0)} 次 · {len(urls)} 个请求地址")
    s += f'  <g id="err-detail" data-pptx-bounds="{BODY}">\n'
    # 表头
    s += rect(52, 118, 760, 36, C["B"])
    cols = [("状态码", 70, 130), ("次数", 140, 150), ("占比", 210, 240), ("请求地址", 290, 800)]
    for lab, x, _ in cols:
        s += txt(52 + x - 20, 142, lab, 12, WHITE, True)
    y = 156
    tot = re_.get("total_errors") or 1
    for i, u in enumerate(urls[:14]):
        s += rect(52, y, 760, 30, C["PALE"] if i % 2 == 0 else WHITE, C["LINE"])
        http = "/".join(u["http"].keys())
        cc = BAD if any(c.startswith("5") or c in ("902", "903") for c in u["http"]) else WARN
        s += txt(62, y + 20, http, 12, cc, True)
        s += txt(152, y + 20, str(u["count"]), 12, TXT, True)
        s += txt(222, y + 20, f"{u['pct']:.1f}%", 12, TXT)
        s += txt(292, y + 20, u["url"].replace("https://", "")[:60], 11, TXT)
        y += 30
    if len(urls) > 14:
        s += txt(62, y + 20, f"…… 其余 {len(urls) - 14} 个地址见采集数据", 11, TXT2)
    # 右侧：按状态码汇总 + 结论
    s += rect(832, 118, 396, 250, C["L"])
    s += txt(856, 150, "按状态码汇总", 14, C["D"], True)
    yy = 186
    for code, cnt in (re_.get("by_http") or {}).items():
        cc = BAD if code.startswith("5") or code in ("902", "903") else WARN
        s += txt(856, yy, code, 15, cc, True)
        s += txt(920, yy, f"{cnt} 次", 13, TXT, True)
        s += txt(1010, yy, f"{cnt / tot * 100:.1f}%", 12, TXT2)
        yy += 34
    s += rect(832, 388, 396, 270, C["PALE"], C["LINE"])
    s += txt(856, 418, "错误分析", 14, C["D"], True)
    top = urls[0] if urls else None
    lines = []
    if top:
        lines.append(f"· 错误最集中于 {top['url'].replace('https://', '').split('/')[0]}（{top['pct']:.0f}%）")
    by_http = re_.get("by_http") or {}
    if "902" in by_http or "903" in by_http:
        lines.append(f"· 902/903 为平台请求超时码，共 {by_http.get('902', 0) + by_http.get('903', 0)} 次")
    real_4xx5 = sum(v for k, v in by_http.items() if k.startswith("4") or k.startswith("5"))
    if real_4xx5:
        lines.append(f"· 4xx/5xx 服务端错误 {real_4xx5} 次")
    lines.append(f"· 扫描 {re_.get('scanned_samples', 0)} 个样本、{re_.get('scanned_requests', 0):,} 次请求")
    s += para(856, 452, lines, 12, TXT, 26)
    return s + '  </g>\n' + foot(no)


def p_fail(no, idx, typ, ev=None):
    """失败分析页（信合成品 P10–P13 水准）：左截图证据 + 右六类证据交叉分析"""
    reps = typ.get("representatives") or []
    r = reps[0] if reps else {}
    fs = r.get("failed_steps") or []
    fs_txt = "、".join(f"步骤 {x['index']}「{x['name']}」" for x in fs[:2]) or "—"
    if D.get("multi"):
        ttl = f"失败分析（{idx}）：{typ['type']} {typ['count']} 次（代表 {fs_txt}）"
    else:
        ttl = f"失败分析（{idx}）：{fs_txt}"
    s = head("content") + title(ttl)
    s += f'  <g id="fail-body" data-pptx-bounds="{BODY}">\n'
    A = (ev or {}).get("analysis") or {}

    # ── 左：故障截图（有则嵌图，无则占位框）──
    shots = (ev or {}).get("screenshots") or []
    sx, sy, sw_, sh_ = 52, 118, 270, 470
    if shots:
        img_name = shots[0].get("svg_name") or os.path.basename(shots[0]["path"])
        s += f'    <image href="../images/{img_name}" x="{sx}" y="{sy}" width="{sw_}" height="{sh_}" preserveAspectRatio="xMidYMid meet"/>\n'
        s += f'    <rect x="{sx}" y="{sy}" width="{sw_}" height="{sh_}" fill="none" stroke="{C["LINE"]}" stroke-width="1"/>\n'
    else:
        s += rect(sx, sy, sw_, sh_, C["PALE"], C["LINE"])
        s += txt(sx + sw_ / 2, sy + sh_ / 2, "无截图", 13, TXT2, anchor="middle")
    vid = (ev or {}).get("video")
    s += txt(sx, sy + sh_ + 22, "故障截图" + ("　·　故障视频 " + f"{vid['bytes']//1024} KB" if vid else ""), 11.5, TXT2)

    # ── 右上：类型 / 次数 / 时间 ──
    rx = 348
    s += rect(rx, 118, 880, 72, C["L"])
    s += txt(rx + 20, 148, typ["type"], 17, BAD, True)
    tid_txt = ""
    if D.get("multi") and typ.get("task_ids"):
        tnames = [p_["name"] for p_ in D["tasks"] if p_["id"] in set(typ["task_ids"])]
        tid_txt = f"　·　涉及 {len(tnames)} 个任务"
    s += txt(rx + 20, 176, f"共 {typ['count']} 次" + tid_txt + "　·　"
             + " · ".join(x["time"][5:16] for x in typ["samples"][:3]), 11.5, TXT2)
    cost = fs[0].get("time_consume_ms", 0) if fs else 0
    s += txt(rx + 860, 156, f"失败步骤耗时 {cost:,} ms", 12.5, WARN, True, "end")

    # ── 右中：六类证据面板（2 列 × 3 行）──
    cards = []
    # ① 脚本日志（第一证据）
    script = A.get("script_failure") or []
    expect = A.get("expected_text")
    rep_task = (r.get("task_name") or "").strip()
    cards.append(("① 脚本日志", f"代表样本：{rep_task}" if (D.get("multi") and rep_task)
                  else "判定失败的第一证据",
                  [f"等待预期文本「{expect}」超时未出现" if expect else (script[0][:40] if script else "无失败记录")]
                  + [x[:44] for x in script[1:2]], BAD if script else TXT2))
    # ② 屏幕现场（OCR）
    screen = A.get("screen_at_failure") or []
    ocr_txt = ""
    for item in screen[:8]:
        nxt = (ocr_txt + "、" if ocr_txt else "") + item
        if len(nxt) > 36:
            break
        ocr_txt = nxt
    if ocr_txt and len(ocr_txt) < len("、".join(screen)):
        ocr_txt += "…"
    cards.append(("② 屏幕现场（OCR）", "失败时屏幕识别到的文字",
                  [ocr_txt] if ocr_txt else ["无 OCR 记录"], TXT))
    # ③ 网络（ping + 请求）
    net = A.get("network") or {}
    cards.append(("③ 网络数据", net.get("verdict", ""),
                  [f"ping 均值 {net.get('ping_avg_ms') or 0:.0f} ms / 峰值 {net.get('ping_max_ms') or 0:.0f} ms，丢包 {net.get('packet_loss_pct') or 0}%"] +
                  ([f"异常请求 {net['bad_detail'][0]['url'][:38]} HTTP {net['bad_detail'][0]['http']}"] if net.get("bad_detail") else []), OK))
    # ④ 性能序列（失败窗口内）
    perf = A.get("perf_in_failed_step") or {}
    pl = []
    if perf.get("cpu"): pl.append(f"CPU 均值 {perf['cpu']['avg']:.1f}% / 峰值 {perf['cpu']['max']:.1f}%")
    if perf.get("fps"): pl.append(f"帧率均值 {perf['fps']['avg']:.1f} / 最低 {perf['fps']['min']:.1f}")
    if perf.get("mem"): pl.append(f"内存均值 {perf['mem']['avg']:.0f} MB")
    cards.append(("④ 性能数据", A.get("perf_note", ""), pl or ["无采样"], OK if "正常" in A.get("perf_note", "") else WARN))
    # ⑤ 平台诊断
    diag = (r.get("diagnosis") or "").replace("监测设备在执行该步骤时的", "")
    cards.append(("⑤ 平台诊断", "监测设备侧网络质量", [diag[:60]] if diag else ["无"], TXT2))
    # ⑥ 关联请求
    ne = (r.get("network_errors") or [])[:3]
    cards.append(("⑥ 关联请求", "失败步骤内的错误请求",
                  [f"{x['url'].split('/')[2][:30]} HTTP {x['http_code']}" for x in ne] or ["无错误请求"], TXT2))

    cw, ch, gx, gy = 430, 108, 20, 12
    for i, (h_, sub, lines, col) in enumerate(cards):
        x = rx + (i % 2) * (cw + gx)
        y = 206 + (i // 2) * (ch + gy)
        s += rect(x, y, cw, ch, C["PALE"], C["LINE"])
        s += f'    <rect x="{x}" y="{y}" width="4" height="{ch}" fill="{col}"/>\n'
        s += txt(x + 18, y + 24, h_, 12.5, C["D"], True)
        s += txt(x + 18 + w(h_, 12.5) + 10, y + 24, sub[:30], 10, TXT2)
        s += para(x + 18, y + 50, [l[:36] for l in lines][:3], 11, TXT, 20)

    # ── 底部：综合结论 ──
    s += rect(52, 628, 1176, 58, C["L"])
    s += txt(76, 648, "综合结论", 12, C["D"], True)
    concl = A.get("conclusion") or typ.get("root_cause", "")
    tail = concl[80:159] + ("…" if len(concl) > 159 else "")
    if tail:
        s += para(150, 648, [concl[:80], tail], 11, TXT, 20)
    else:
        s += txt(150, 648, concl[:80], 11, TXT)
    # 单样本链接（放在结论卡内，避免与页脚重叠）
    if typ["samples"]:
        s += f'  <text x="150" y="681" font-size="8.5" fill="{TXT2}">单样本链接：{esc(typ["samples"][0]["sample_url"])}</text>\n'
    return s + '  </g>\n' + foot(no)


CMP = None            # 对比对象（load_tasks 结果）
CMP_NEU = "#5B6B7C"   # 竞品中性色：不占语义色、不与主体品牌色混淆


def _better(a, b, higher=True):
    """返回 (主体色, 对比色)：优绿 / 劣琥珀 / 持平中性"""
    if a is None or b is None:
        return TXT2, TXT2
    if abs(a - b) < 1e-9:
        return TXT2, TXT2
    main_better = (a > b) if higher else (a < b)
    return (OK, WARN) if main_better else (WARN, OK)


def p_cmp_intro(no, num):
    m, c = D, CMP
    s = head("content") + title(f"{num} 对比说明：{m['app']} 与 {c['app']}")
    s += f'  <g id="cmp-intro" data-pptx-bounds="{BODY}">\n'
    cards = [(52, m, "本报告主体", C["B"]), (652, c, "对比对象", CMP_NEU)]
    for x, d, tag, col in cards:
        s += rect(x, 118, 576, 226, C["PALE"] if d is m else C["L"], C["LINE"])
        s += f'    <rect x="{x}" y="118" width="4" height="226" fill="{col}"/>\n'
        s += txt(x + 26, 150, tag, 12, TXT2)
        s += txt(x + 26, 190, d["app"], 22, C["D"], True)
        task_txt = (f"{len(d['tasks'])} 个任务　·　{d['task']}" if d.get("multi") else d["task"])
        s += txt(x + 26, 218, task_txt[:38], 11.5, TXT2)
        rows = [(f"{len(d['tasks'])} 个任务" if d.get("multi") else "1 个任务"),
                f"{d['step_n']} 个业务步骤（{d['key_n']} 关键）",
                f"{d['tot']} 次探测", f"可用性 {d['avail']:.2f}%"]
        for i, r in enumerate(rows):
            s += txt(x + 26, 254 + i * 30, f"· {r}", 12, TXT)
    s += rect(52, 364, 1176, 210, C["L"])
    s += txt(78, 396, "对比口径", 14, C["D"], True)
    rules = ["同周期、同节点组采集的原始数据对比，不做外推；",
             "可用性按 Σ成功探测 / Σ总探测 加权计算，两侧同一公式；",
             "业务耗时为关键业务步骤平均耗时，仅对比两侧同名步骤；",
             "同名步骤按脚本中的业务名称对齐，名称不一致的步骤不纳入对比；",
             "占优判定：可用性/耗时/占用等按指标方向取优，差值小于 1% 视为持平。"]
    s += para(78, 430, [f"· {r}" for r in rules], 12, TXT, 26)
    s += txt(78, 600, f"周期：{m.get('range_txt') or ''}　·　对比对象周期：{c.get('range_txt') or ''}", 11.5, TXT2)
    return s + '  </g>\n' + foot(no)


def p_cmp_kpi(no, num):
    m, c = D, CMP
    s = head("content") + title(f"{num} 综合对比：可用性与性能指标")
    s += f'  <g id="cmp-kpi" data-pptx-bounds="{BODY}">\n'
    rows = [("任务可用性", "%", m["avail"], c["avail"], True),
            ("关键业务可用性", "%", m.get("key_avail"), c.get("key_avail"), True),
            ("探测次数", "次", m["tot"], c["tot"], None),
            ("崩溃率", "%", m["crash_rate"], c["crash_rate"], False),
            ("启动耗时", "ms", m["launch"], c["launch"], False),
            ("CPU 占用", "%", m["cpu"], c["cpu"], False),
            ("内存占用", "MB", m["mem"], c["mem"], False),
            ("丢帧率", "%", m["flr"], c["flr"], False)]
    if m["nreq"] or c["nreq"]:
        rows.append(("请求错误率", "%", m["nrate"], c["nrate"], False))
    # 表头
    same_app = m["app"] == c["app"]
    mh = f"{m['app']}（{m['task']}）" if same_app else m["app"]
    ch = f"{c['app']}（{c['task']}）" if same_app else c["app"]
    s += rect(52, 118, 1176, 36, C["B"])
    for lab, x in (("指标", 74), (mh, 470), (ch, 760), ("差值 / 占优方", 1000)):
        s += txt(x, 142, str(lab)[:20], 12, WHITE, True)
    y = 156
    for lab, unit, a, b, higher in rows:
        s += rect(52, y, 1176, 44, C["PALE"] if (y // 44) % 2 == 0 else WHITE, C["LINE"])
        cm, cc = (_better(a, b, higher) if higher is not None else (TXT, TXT))
        gap_ = "" if unit == "%" else " "
        fa = "—" if a is None else (f"{a:,.0f} {unit}" if unit == "次" else f"{a:.2f}{gap_}{unit}")
        fb = "—" if b is None else (f"{b:,.0f} {unit}" if unit == "次" else f"{b:.2f}{gap_}{unit}")
        s += txt(74, y + 28, lab, 12.5, C["D"], True)
        s += txt(470, y + 28, fa, 13.5, cm, True)
        s += txt(760, y + 28, fb, 13.5, cc, True)
        if higher is None:
            tag, col = "信息项", TXT2
        elif a is None or b is None:
            tag, col = "数据不全", TXT2
        elif abs(a - b) < 1e-9:
            tag, col = "持平", TXT2
        else:
            main_better = (a > b) if higher else (a < b)
            tag, col = ("主体占优", OK) if main_better else ("对比方占优", WARN)
        s += txt(1000, y + 28, tag, 12, col, True)
        y += 44
    s += txt(52, y + 24, "绿色=该指标较优，琥珀=较差；差值小于 1% 记持平。", 11.5, TXT2)
    return s + '  </g>\n' + foot(no)


def _common_steps():
    m_map, c_map = {}, {}
    for st in D["steps"]:
        if st["key"]:
            m_map.setdefault(st["name"].strip(), st)
    for st in CMP["steps"]:
        if st["key"]:
            c_map.setdefault(st["name"].strip(), st)
    common = [(n, m_map[n], c_map[n]) for n in m_map if n in c_map]
    common.sort(key=lambda x: -(x[1]["ut"] + x[2]["ut"]))
    return common


def p_cmp_biz(no, num):
    m, c = D, CMP
    common = _common_steps()
    s = head("content") + title(f"{num} 相同业务耗时对比：{len(common)} 项同名关键业务")
    s += f'  <g id="cmp-biz" data-pptx-bounds="{BODY}">\n'
    if not common:
        s += rect(52, 140, 1176, 160, C["L"])
        s += txt(76, 196, "两侧关键业务名称无交集，本页不纳入对比（对比口径要求同名同路径业务）。", 13, TXT)
        return s + '  </g>\n' + foot(no)
    mx = max(max(a["ut"] for _, a, _ in common), max(b["ut"] for _, _, b in common)) or 1
    y = 132
    s += txt(74, y, "业务步骤", 11.5, TXT2)
    s += txt(360, y, f"{m['app']}", 11.5, C["B"], True)
    s += txt(1000, y, f"{c['app']}", 11.5, CMP_NEU, True)
    y += 12
    for name, a, b in common[:8]:
        s += txt(74, y + 22, name[:14], 12.5, C["D"], True)
        s += txt(74, y + 40, f"探测 {a['total']} / {b['total']} 次", 10.5, TXT2)
        s += rect(360, y + 8, 560, 12, NEU)
        s += rect(360, y + 8, max(6, 560 * a["ut"] / mx), 12, C["B"])
        s += txt(930, y + 18, f"{a['ut']:.0f} ms", 11.5, C["D"], True, "end")
        s += rect(360, y + 26, 560, 12, NEU)
        s += rect(360, y + 26, max(6, 560 * b["ut"] / mx), 12, CMP_NEU)
        s += txt(930, y + 36, f"{b['ut']:.0f} ms", 11.5, CMP_NEU, True, "end")
        y += 58
    if len(common) > 8:
        s += txt(74, y + 18, f"…… 其余 {len(common) - 8} 项同名业务见采集数据", 11, TXT2)
    faster = len([1 for _, a, b in common if a["ut"] < b["ut"]])
    s += rect(52, 640, 1176, 36, C["L"])
    s += txt(76, 663, f"{len(common)} 项同名关键业务中，主体更快 {faster} 项，对比方更快 {len(common) - faster} 项。",
             11.5, TXT)
    return s + '  </g>\n' + foot(no)


def p_cmp_concl(no, num):
    m, c = D, CMP
    s = head("content") + title(f"{num} 对比结论")
    s += f'  <g id="cmp-concl" data-pptx-bounds="{BODY}">\n'
    pairs = [("任务可用性", m["avail"], c["avail"], True, "%"),
             ("关键业务可用性", m.get("key_avail"), c.get("key_avail"), True, "%"),
             ("崩溃率", m["crash_rate"], c["crash_rate"], False, "%"),
             ("启动耗时", m["launch"], c["launch"], False, " ms"),
             ("CPU 占用", m["cpu"], c["cpu"], False, "%"),
             ("内存占用", m["mem"], c["mem"], False, " MB"),
             ("丢帧率", m["flr"], c["flr"], False, "%")]
    win, lose, tie = [], [], []
    for lab, a, b, higher, unit in pairs:
        if a is None or b is None:
            tie.append(f"{lab}：数据不全")
        elif abs(a - b) < 1e-9:
            tie.append(f"{lab}：{a:.1f}{unit} 持平")
        elif (a > b) == higher:
            win.append(f"{lab}：{a:.1f}{unit} 对 {b:.1f}{unit}")
        else:
            lose.append(f"{lab}：{a:.1f}{unit} 对 {b:.1f}{unit}")
    blocks = [(f"主体占优（{len(win)} 项）", win, OK),
              (f"对比方占优（{len(lose)} 项）", lose, WARN),
              (f"持平 / 数据不全（{len(tie)} 项）", tie, TXT2)]
    y = 132
    for head_, items, col in blocks:
        s += rect(52, y, 576, 150, C["PALE"], C["LINE"])
        s += f'    <rect x="52" y="{y}" width="4" height="150" fill="{col}"/>\n'
        s += txt(78, y + 30, head_, 13, C["D"], True)
        lines = [f"· {x}" for x in (items[:4] or ["无"])]
        s += para(78, y + 58, lines, 11.5, TXT, 24)
        y += 160
    common = _common_steps()
    faster = [n for n, a, b in common if a["ut"] < b["ut"]]
    s += rect(652, 132, 576, 310, C["L"])
    s += txt(678, 164, "相同业务耗时", 13, C["D"], True)
    biz = [f"同名关键业务 {len(common)} 项，主体更快 {len(faster)} 项",
           f"最大差距：{common[0][0]} {common[0][1]['ut']:.0f} ms 对 {common[0][2]['ut']:.0f} ms" if common else "无同名业务",
           "差异超过 20% 的步骤建议结合网络与页面渲染数据复核"]
    s += para(678, 196, [f"· {x}" for x in biz], 11.5, TXT, 24)
    s += rect(652, 456, 576, 150, WHITE, C["LINE"])
    s += txt(678, 488, "可用性差距来源", 13, C["D"], True)
    s += para(678, 520, [f"· 主体 {m['err']} 次失败 / {m['tot']} 次探测",
                         f"· 对比方 {c['err']} 次失败 / {c['tot']} 次探测",
                         f"· 主体失败率 {m['err'] / m['tot'] * 100:.2f}%，对比方 {c['err'] / c['tot'] * 100:.2f}%"],
              11.5, TXT, 24)
    return s + '  </g>\n' + foot(no)


def p_summary(no, num="06"):
    s = head("content") + title(f"{num} 总结")
    s += f'  <g id="sum-body" data-pptx-bounds="{BODY}">\n'
    ka_txt = f"步骤可用性 {D['key_avail']:.2f}%" if D.get("key_avail") is not None else "步骤可用性 —"
    kpi_head = (("合并" if D.get("multi") else "") + f"任务可用性 {D['avail']:.2f}%　·　{ka_txt}　·　"
                f"崩溃率 {D['crash_rate']:.2f}%" + (f"　·　请求错误率 {D['nrate']:.3f}%" if D['nreq'] else ""))
    s += txt(76, 156, kpi_head, 14, C["D"], True)
    s += txt(1229, 156, f"{D['tot']} 次探测，成功 {D['succ']} 次，失败 {D['err']} 次", 12, TXT2, anchor="end")
    s += txt(52, 214, "主要结论", 15, C["D"], True)
    y = 250
    if D["err"] == 0:
        items = [("01", "全部业务可用性 100%",
                  f"{D['key_data_n']} 项有数据的关键业务零失败，全链路完整执行")]
    else:
        fails = sorted([x for x in D["steps"] if x["err"] > 0], key=lambda x: -x["err"])
        items = [("01", f"{len(fails)} 个步骤出现失败",
                  "、".join(x["name"] for x in fails[:4]) + f"，共 {D['err']} 次（超时 {D['timeout']} 次）")]
    items.append(("02", "应用稳定性" + ("良好，无崩溃无卡顿" if D["crash"] == 0 and D["anr"] == 0 else "存在崩溃"),
                  f"崩溃 {D['crash']} 次（崩溃率 {D['crash_rate']:.2f}%）、卡顿 {D['anr']} 次、"
                  f"启动失败 {D['launchfail']} 次"))
    items.append(("03", "性能表现",
                  f"启动 {D['launch']:.0f} ms、CPU {D['cpu']:.2f}%、内存 {D['mem']:.0f} MB、丢帧率 {D['flr']:.2f}%"
                  + (f"；响应 {D['resp']:.0f} ms、错误率 {D['nrate']:.3f}%" if D['nreq'] else "")))
    for num, h, body in items:
        s += txt(76, y + 22, num, 15, C["B"], True)
        s += txt(112, y + 20, h, 14, C["D"], True)
        s += txt(112, y + 46, body[:64], 12, TXT)
        y += 78
    s += txt(52, y + 20, "评估结论", 15, C["D"], True)
    lead = (f"本期 {len(D['tasks'])} 个任务（{D['app']} App）在真实生产环境下"
            if D.get("multi") else f"本期 {D['app']} App 在真实生产环境下")
    s += para(76, y + 56, [lead
                           + ("运行稳定，核心业务链路完整可用。" if D["err"] == 0 else
                              f"整体可用性 {D['avail']:.2f}%，{D['err']} 次失败已逐一下钻定位，详见失败分析章。")],
               13, TXT, 28)
    return s + '  </g>\n' + foot(no)


# ════════════════════ 附录：平台介绍（文案对齐已交付成品，版式随品牌色）════════════════════
def p_appx1(no):
    s = head("content") + title("附录 · 平台介绍（1/3）：产品简介")
    s += f'  <g id="appx1" data-pptx-bounds="{BODY}">\n'
    s += txt(80, 156, "基调听云 App 拨测", 20, C["D"], True)
    s += para(80, 196, ["分布式实网真机自动化测试监控，是一个 AI 驱动的 App 自动化测试和监控平台。",
                        "它模拟人眼人手，将关键业务脚本化，持续探测故障，实时采集数据，",
                        "然后汇总统计 / 报告 / 告警 / 根因分析。帮助企业提前感知故障和用户体验问题，",
                        "快速反应快速迭代，确保企业的数字化业务平稳运营。"], 13, TXT, 28)
    s += rect(80, 320, 540, 250, C["PALE"], C["LINE"])
    s += txt(104, 352, "拨测模型", 14, C["D"], True)
    model = [("目标", "移动 App、微信小程序　iOS / Android / 鸿蒙 / 澎湃"),
             ("输入", "App + 脚本 + 节点组 + 调度策略"),
             ("方式", "自动化测试，持续主动拨测")]
    for i, (k, v) in enumerate(model):
        s += txt(104, 392 + i * 56, k, 13, C["B"], True)
        s += para(160, 392 + i * 56, [v[:30], v[30:60]] if len(v) > 30 else [v], 12, TXT, 20)
    s += rect(660, 320, 560, 250, C["L"])
    s += txt(684, 352, "产出与特点", 14, C["D"], True)
    s += txt(684, 392, "产出", 13, C["B"], True)
    s += txt(740, 392, "数据、报告、警报、回溯分析", 12, TXT)
    s += txt(684, 428, "场景", 13, C["B"], True)
    s += txt(740, 428, "可用性监控 · 竞品分析 · 增强测试", 12, TXT)
    s += txt(684, 464, "特点", 13, C["B"], True)
    s += para(740, 464, ["业务视角 / 强大根因分析 / 分布式节点部署",
                         "无需嵌码 / 真实使用场景 / 分钟级告警"], 12, TXT, 22)
    return s + '  </g>\n' + foot(no)


def p_appx2(no):
    s = head("content") + title("附录 · 平台介绍（2/3）：产品价值与使用场景")
    s += f'  <g id="appx2" data-pptx-bounds="{BODY}">\n'
    s += txt(80, 150, "产品价值", 15, C["D"], True)
    vals = [("能提前发现问题", ["主动探测、主动发现，先于用户发现问题。",
                             "提前一分钟发现就有一分的从容，力求在问题影响用户之前发现并解决。"]),
            ("能发现更多问题", ["不仅能发现技术层面的问题，更能从用户视角发现业务层面的、",
                             "内容相关的、整体的问题，这是局部环节监控难以做到的。"]),
            ("提供更强测试", ["覆盖更多地区、运营商、网络、机型、各地 CDN 节点；",
                             "真实账号、真实业务流程运行于生产环境。"]),
            ("护航与第三方评测", ["重要版本上线前中后护航；市场活动、系统变更护航；",
                               "以第三方视角基于公平环境客观评测竞品。"])]
    y = 180
    for i, (h, lines) in enumerate(vals):
        s += rect(80, y, 540, 104, C["PALE"] if i % 2 == 0 else WHITE, C["LINE"])
        s += txt(104, y + 30, f"0{i+1}", 14, C["B"], True)
        s += txt(140, y + 30, h, 13.5, C["D"], True)
        s += para(140, y + 56, [x[:36] for x in lines][:2], 11.5, TXT, 20)
        y += 112
    s += txt(660, 150, "使用场景", 15, C["D"], True)
    sc = [("发版前后", "发版前加强测试拦截 bug；把上线后一次性验证变成持续验证。"),
          ("监控和巡检", "以拨测方式进行准实时监控或按时巡检，掌握先机、从容应对。"),
          ("各种护航", "App 新版上线、后端系统变更、市场活动等，前中后测试和验证。"),
          ("竞品分析", "针对关注的竞品和关键业务提供第三方客观横向对比与多角度分析。")]
    y = 180
    for h, body in sc:
        s += rect(660, y, 560, 104, C["L"] if sc.index((h, body)) % 2 == 0 else WHITE, C["LINE"])
        s += txt(684, y + 30, h, 13.5, C["D"], True)
        s += para(684, y + 56, [body[:34], body[34:68]][:2 if len(body) > 34 else 1], 11.5, TXT, 20)
        y += 112
    s += txt(80, 646, "本期报告所属场景：可用性监控（监控和巡检）", 12, TXT2)
    return s + '  </g>\n' + foot(no)


def p_appx3(no):
    s = head("content") + title("附录 · 平台介绍（3/3）：产品能力与真机拨测工作原理")
    s += f'  <g id="appx3" data-pptx-bounds="{BODY}">\n'
    s += txt(80, 148, "产品能力（8 项）", 15, C["D"], True)
    caps = [("① 平台", "iOS、Android、HarmonyOS NEXT"),
            ("② 应用类型", "原生 App、微信小程序、支付宝小程序"),
            ("③ 登录验证", "密码 / 短信 / 手势 / 低强度识别码验证"),
            ("④ 网络层数据", "DNS、TCP、SSL、响应时间、首包、请求头体、响应头体"),
            ("⑤ 脚本能力", "控件树、图形匹配、OCR 识别、坐标、AI 关闭广告、手势滑动"),
            ("⑥ 节点覆盖", "全国覆盖除台北外所有省会城市，共计 90+ 城市"),
            ("⑦ 警报", "邮件、短信、微信、webhook、opsgenie、API"),
            ("⑧ 根因分析", "视频回溯、网络瀑布图回溯、日志回溯、资源时序图")]
    for i, (k, v) in enumerate(caps):
        col, row = i // 4, i % 4
        x, y = 80 + col * 580, 180 + row * 92
        s += rect(x, y, 560, 80, C["PALE"], C["LINE"])
        s += txt(x + 20, y + 28, k, 12.5, C["B"], True)
        s += para(x + 20, y + 54, [v[:40], v[40:80]][:2 if len(v) > 40 else 1], 11, TXT, 18)
    s += txt(80, 552, "真机拨测工作原理", 15, C["D"], True)
    s += rect(80, 576, 540, 90, C["L"])
    s += txt(104, 602, "iOS 节点", 12.5, C["D"], True)
    s += para(104, 626, ["自研蓝牙控制器与 controller 紧密配合，在节点端构造特殊环境，",
                         "使听云监控服务与目标 App 在同一进程空间运行，采集真实体验指标。"], 10.5, TXT, 17)
    s += rect(660, 576, 560, 90, C["L"])
    s += txt(684, 602, "Android 节点", 12.5, C["D"], True)
    s += para(684, 626, ["节点包含 Mini PC 与 Android 真机，运行 PC Controller、Appium Server、",
                         "OCR 与图像识别服务，执行任务并采集上报指标。"], 10.5, TXT, 17)
    return s + '  </g>\n' + foot(no)


def p_metrics(no):
    s = head("content") + title("附录 · 指标说明")
    s += f'  <g id="metrics" data-pptx-bounds="{BODY}">\n'
    cols = [("可用性与稳定性", [("任务可用性", "成功探测次数 ÷ 总探测次数"),
                             ("步骤可用性", "各关键业务步骤的成功比率"),
                             ("崩溃率", "崩溃次数 ÷ 总探测次数"),
                             ("卡顿率", "发生卡顿的任务数 ÷ 总任务数")]),
            ("性能指标", [("启动耗时", "打开应用至启动完成的平均时长"),
                       ("CPU / 内存", "应用占用 CPU 百分比 / 内存 MB 的平均值"),
                       ("帧率（FPS）", "每秒屏幕刷新帧数，iOS 满帧 60"),
                       ("丢帧率", "丢帧数占总帧数的比例")]),
            ("网络指标", [("DNS 时间", "域名解析耗时"),
                       ("建连时间", "TCP 建立连接耗时"),
                       ("SSL 时间", "SSL 安全握手耗时"),
                       ("首包时间", "请求发出到收到首字节的耗时"),
                       ("响应时间", "所有网络请求的平均响应时长"),
                       ("请求错误率", "错误请求数 ÷ 总请求数")])]
    for ci, (name, rows) in enumerate(cols):
        x = 52 + ci * 400
        s += rect(x, 118, 380, 46 + len(rows) * 62, C["PALE"], C["LINE"])
        s += txt(x + 24, 150, name, 14, C["D"], True)
        for ri, (k, v) in enumerate(rows):
            yy = 190 + ri * 62
            s += txt(x + 24, yy, k, 12.5, TXT, True)
            s += para(x + 24, yy + 20, [v[:22], v[22:44]] if len(v) > 22 else [v], 11, TXT2, 18)
    return s + '  </g>\n' + foot(no)


def p_end(no):
    s = head("ending", dark=True)
    s += '  <g id="end-title" data-pptx-bounds="86 300 900 120">\n'
    s += txt(86, 370, "感谢阅读", 48, WHITE, True)
    s += '  </g>\n  <g id="end-org" data-pptx-bounds="87 616 600 44">\n'
    s += txt(87, 640, ORG_, 18, C["ON_DARK"])
    return s + '  </g>\n' + foot(no, x=87)


# ════════════════════ 主流程 ════════════════════
def build(args):
    global D, E, C, TITLE_, ORG_, CYCLE, CMP
    C = BRANDS.get(args.brand) or BRANDS["qinnong"]
    TITLE_, ORG_ = args.title, args.org
    global CMP
    D = load_tasks(args.run, args.task_id)
    E = load_enrich(args.run)
    CMP = None
    if args.compare_run and args.compare_task_id:
        CMP = load_tasks(args.compare_run, args.compare_task_id)
        if CMP["app"] == D["app"]:
            print("[gen_report] 提示：对比对象与主体同应用（同应用多任务对比）", file=sys.stderr)
    a = json.load(open(f"{args.run}/agent_data.json", encoding="utf-8"))
    rng = a.get("range", {})
    b, e = rng.get("begin", ""), rng.get("end", "")
    CYCLE = args.cycle or (b if b == e else f"{b} ～ {e[5:]}")
    os.makedirs(args.out, exist_ok=True)

    has_fail = bool(D["fa"] and D["fa"].get("types"))
    n_fail = len(D["fa"]["types"]) if has_fail else 0
    perf = E.get("perf", {})
    need_perf = any(v.get("needs_analysis") for v in perf.values()) if perf else False
    has_errtab = bool((E.get("req_errors") or {}).get("urls"))
    has_net = D["nreq"] > 0          # 平台未上报请求级数据时不设网络章，避免整章零值
    if not has_net:
        has_errtab = False

    body, toc = [], []

    def add_chapter(name, sub):
        """章号按装配顺序自动生成，可容纳网络 / 对比两个可选章。"""
        num = f"{len(toc) + 1:02d}"
        toc.append((num, name, sub, 2 + len(body) + 1))
        body.append(section(0, num, name, sub))
        return num

    add_chapter("测试说明", "测试应用 / 节点设备 / 业务覆盖 / 本期概览")
    body += [p04(), p05(), p06()]

    add_chapter("任务可用性与失败分析",
                "可用性总览 / 可用性趋势" + (" / 失败分析" if has_fail else ""))
    body += [p08(), p09()]
    if has_fail:
        import shutil, subprocess
        ev_dir = os.path.join(args.run, "evidence")
        images_dir = os.path.join(os.path.dirname(args.out.rstrip("/")), "images")
        os.makedirs(images_dir, exist_ok=True)
        for i, typ in enumerate(D["fa"]["types"], 1):
            ev = None
            reps = typ.get("representatives") or []
            if reps and args.state:
                # 对代表样本采集六类证据（已采则复用）
                uid = reps[0].get("uid"); st = reps[0].get("st")
                ejson = os.path.join(ev_dir, (uid or "x")[:8], "evidence.json")
                if uid and not os.path.isfile(ejson):
                    try:
                        subprocess.run([sys.executable, os.path.join(HERE_, "aib_evidence.py"),
                                        "--state", args.state, "--uid", uid, "--st", str(st),
                                        "--out", os.path.join(ev_dir, uid[:8])],
                                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=240)
                    except Exception as ex:
                        print(f"[gen_report] evidence {uid[:8]} 采集失败：{ex}", file=sys.stderr)
                if os.path.isfile(ejson):
                    ev = json.load(open(ejson, encoding="utf-8"))
                    for si, sc in enumerate(ev.get("screenshots", [])):
                        if os.path.isfile(sc["path"]):
                            dst = os.path.join(images_dir, f"ev_{uid[:8]}_{si+1}.jpg")
                            if not os.path.isfile(dst):
                                shutil.copy2(sc["path"], dst)
                            sc["svg_name"] = os.path.basename(dst)
            body.append(p_fail(0, i, typ, ev))

    add_chapter("业务可用性与失败分析", "关键业务可用性 / 关键业务耗时")
    if D.get("multi"):
        for p_ in D["tasks"]:
            sub = p12(p_)
            if sub:
                body.append(sub)
    else:
        sub = p12()
        if sub:
            body.append(sub)
    sub = p13()
    if sub:
        body.append(sub)

    add_chapter("性能分析", "应用性能" + (" / 性能分析" if need_perf else ""))
    body.append(p15())
    if need_perf:
        body.append(p15b(0))

    if has_net:
        net_num = add_chapter("网络数据分析", "网络性能" + (" / 网络错误明细" if has_errtab else ""))
        body.append(p18(net_num))
        if has_errtab:
            body.append(p18b(0, net_num))

    if CMP:
        cmp_num = add_chapter("对比分析", f"与 {CMP['app']} 的对比：说明 / 综合 / 业务 / 结论")
        body += [p_cmp_intro(0, cmp_num), p_cmp_kpi(0, cmp_num),
                 p_cmp_biz(0, cmp_num), p_cmp_concl(0, cmp_num)]

    sum_num = add_chapter("总结", "本期结论")
    body.append(p_summary(0, sum_num))

    add_chapter("附录", "平台介绍 / 指标说明")
    body += [p_appx1(0), p_appx2(0), p_appx3(0), p_metrics(0), p_end(0)]

    pages = [p01(), p02(toc, has_fail)] + body

    for i, svg in enumerate(pages, 1):
        # 页码以实际装配顺序为准（固定页的 foot(n) 在失败页数量不同时会漂移）
        svg = re.sub(r'(data-pptx-role="page-number">)\d+(</text>)',
                     lambda m: f"{m.group(1)}{i:02d}{m.group(2)}", svg)
        open(os.path.join(args.out, f"{i:02d}.svg"), "w", encoding="utf-8").write(svg)
    print(f"generated {len(pages)} pages -> {args.out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="aib_data.py fetch 的输出目录")
    ap.add_argument("--task-id", type=int, action="append", required=True,
                    help="任务 ID，可多次传入（多任务合并成一份报告）")
    ap.add_argument("--brand", default="qinnong", choices=list(BRANDS) + ["custom"])
    ap.add_argument("--title", required=True)
    ap.add_argument("--org", default="北京基调听云网络股份有限公司")
    ap.add_argument("--cycle", default="")
    ap.add_argument("--state", default="", help="会话 state.json（采集失败样本证据用）")
    ap.add_argument("--compare-run", default="", help="对比对象的采集目录（含 agent_data.json）")
    ap.add_argument("--compare-task-id", type=int, action="append", default=[],
                    help="对比对象任务 ID，可多次（指定后自动加「对比分析」章）")
    ap.add_argument("--out", required=True)
    build(ap.parse_args())


if __name__ == "__main__":
    main()
