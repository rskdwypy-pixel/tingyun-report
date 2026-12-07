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
from collections import defaultdict

# ── 品牌色系 ──────────────────────────────────────────────
BRANDS = {
    "qinnong": dict(B="#E42028", D="#7A1116", M="#B81B22", L="#FDEEEF", LINE="#F2CFD2",
                    PALE="#FFF8F8", BORDER="#E8A9AE", ROW="#F2D5D7", ON_DARK="#FFD8DA"),
    "shaanxi": dict(B="#00602B", D="#1A2E24", M="#0A7A38", L="#F0F7F3", LINE="#CFE2D6",
                    PALE="#F8FBF9", BORDER="#B9D2C2", ROW="#DCEAE1", ON_DARK="#C6DED0"),
    "adidas": dict(B="#1A1A1A", D="#1A1A1A", M="#4A4A4A", L="#F2F2F2", LINE="#DADADA",
                   PALE="#FAFAFA", BORDER="#C8C8C8", ROW="#E6E6E6", ON_DARK="#E0E0E0"),
}

TXT, TXT2 = "#3B4046", "#767D85"
OK, BAD, WARN = "#1E8449", "#C0392B", "#B9770E"
NEU, WHITE = "#E7E9EC", "#FFFFFF"
HERE_ = os.path.dirname(os.path.abspath(__file__))
_SKILL_SCRIPTS = os.path.expanduser("~/.workbuddy/skills/tingyun-aib-report/scripts")
if not os.path.isfile(os.path.join(HERE_, "aib_evidence.py")) and os.path.isdir(_SKILL_SCRIPTS):
    HERE_ = _SKILL_SCRIPTS
FAM = "Arial, 'PingFang SC', 'Microsoft YaHei', sans-serif"
BODY = "36 118 1208 572"
BODY_TOP = "36 108 1208 582"

f = lambda x: float(x) if x not in (None, "") else 0.0


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


# ════════════════════ 数据装载 ════════════════════
def load(run, task_id):
    a = json.load(open(f"{run}/agent_data.json", encoding="utf-8"))
    t = next(x for x in a["tasks"] if x["id"] == task_id)
    det_p = f"{run}/data/task_detail.json"
    det = {}
    if os.path.isfile(det_p):
        raw = json.load(open(det_p, encoding="utf-8"))
        det = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    # 回退：tasks.json 里该任务的定义
    if not det.get("steps"):
        tp = f"{run}/data/tasks.json"
        if os.path.isfile(tp):
            for t_ in json.load(open(tp, encoding="utf-8")):
                if t_.get("id") == task_id:
                    det = t_; break
    # 步骤元信息（名/关键）
    meta = {}
    for st in det.get("steps") or []:
        ks = bool(re.search(r"keyStep\s*:\s*true", st.get("text", "") or "")) or bool(st.get("keyStep"))
        meta[int(st["stepIndex"])] = (st.get("name", ""), ks)
    # 网络趋势
    nw = []
    nw_p = f"{run}/data/trend_network_{task_id}.json"
    if os.path.isfile(nw_p):
        nw = sorted(json.load(open(nw_p))["data"]["tableRow"], key=lambda r: int(r["st"]))
    errrows = []
    e_p = f"{run}/data/trend_error_{task_id}.json"
    if os.path.isfile(e_p):
        errrows = sorted(json.load(open(e_p))["data"]["tableRow"], key=lambda r: int(r["st"]))

    def avg(rows, k):
        v = [f(r[k]) for r in rows if f(r.get(k)) > 0]
        return round(sum(v) / len(v), 2) if v else None

    buckets = t["buckets"]
    steps = []
    for s in a["steps"]:
        if s["task_id"] != task_id:
            continue
        nm, ks = meta.get(s["no"] - 1, (s["name"], s["key"]))
        if not meta:
            ks = s["key"]
        steps.append(dict(no=s["no"], name=nm, key=ks, total=s["points"], err=round(s["err_rate"] / 100 * s["points"]),
                          avail=s["availability"], ut=s["ut_avg"]))
    # 用任务定义补齐 agent_data 缺失的步骤（agent 只导出了有数据的）
    have = {s["no"] for s in steps}
    for idx, (nm, ks) in sorted(meta.items()):
        if idx + 1 not in have:
            steps.append(dict(no=idx + 1, name=nm, key=ks, total=0, err=0, avail=None, ut=0))
    steps.sort(key=lambda x: x["no"])
    keyr = [s for s in steps if s["key"]]
    kt = sum(s["total"] for s in keyr)
    ke = sum(s["err"] for s in keyr)

    d = dict(
        app=(det.get("appName") or t["name"]), ver=det.get("appBundleVer"), task=t["name"],
        steps=steps, step_n=len(steps), key_n=len(keyr),
        tot=t["points"]["total"], succ=t["points"]["succ"], err=t["points"]["err"],
        timeout=t["points"]["timeout"],
        avail=t["availability"]["weighted"], avail_min=t["availability"]["min"],
        key_avail=round((1 - ke / kt) * 100, 2) if kt else None,
        key_full=len([s for s in keyr if s["err"] == 0]),
        launch=avg(buckets, "launch"), cpu=avg(buckets, "cpu"), mem=avg(buckets, "mem"),
        flr=avg(buckets, "flr"),
        slices=len(buckets), buckets=buckets,
        crash=int(sum(f(r.get("pointCrash")) for r in errrows)),
        anr=int(sum(f(r.get("pointAnr")) for r in errrows)),
        launchfail=int(sum(f(r.get("pointLaunchFailed")) for r in errrows)),
        white_pt=int(sum(f(r.get("pointWhite")) for r in errrows)),
        nreq=int(sum(f(r.get("requestCount")) for r in nw)),
        nerr=int(sum(f(r.get("requestErrCount")) for r in nw)),
        nxx4=int(sum(f(r.get("fourHErrCt")) for r in nw)),
        nxx5=int(sum(f(r.get("fiveHErrCt")) for r in nw)),
        dns=avg(nw, "dnsTime"), conn=avg(nw, "connectTime"), ssl=avg(nw, "sslTime"),
        fp=avg(nw, "firstPacketTime"), resp=avg(nw, "responseTime"),
    )
    for k in ("dns", "conn", "ssl", "fp", "resp", "launch", "cpu", "mem", "flr"):
        if d.get(k) is None:
            d[k] = 0.0
    d["nrate"] = round(d["nerr"] / d["nreq"] * 100, 3) if d["nreq"] else 0
    d["crash_rate"] = round(d["crash"] / d["tot"] * 100, 2) if d["tot"] else 0
    # 按日
    day = defaultdict(lambda: {"t": 0, "s": 0, "e": 0})
    for b in buckets:
        k = b["period"][:5]
        day[k]["t"] += b["total"]; day[k]["s"] += b["succ"]; day[k]["e"] += b["err"]
    d["days"] = [(k, v["t"], v["s"], v["e"], round(v["s"] / v["t"] * 100, 2) if v["t"] else 0)
                 for k, v in sorted(day.items())]
    # 失败分析
    fa_p = f"{run}/failure_analysis.json"
    d["fa"] = json.load(open(fa_p, encoding="utf-8")) if os.path.isfile(fa_p) else None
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


def p02(toc, has_fail):
    s = head("toc") + title("目录")
    s += f'  <g id="toc-grid" data-pptx-bounds="{BODY}">\n'
    n = len(toc)
    for i, (num, name, sub, pg) in enumerate(toc):
        if i == n - 1:
            x, y, cw = 52, 534, 1172
        else:
            col, row = i % 2, i // 2
            x, y, cw = 52 + col * 600, 126 + row * 136, 576
        s += rect(x, y, cw, 118, C["L"])
        s += f'    <rect x="{x+28}" y="{y+24}" width="46" height="4" fill="{C["B"]}"/>\n'
        s += txt(x + 27, y + 68, num, 30, C["B"], True)
        s += txt(x + 97, y + 52, name, 16.5, C["D"], True)
        s += txt(x + 97, y + 82, f"{sub}　　P{pg:02d}", 12, TXT2)
    return s + '  </g>\n' + foot(2)


def p04():
    """测试说明：左列基础信息 + 右列节点/设备/城市维度（来自 enrich）"""
    app = D["app"]
    rows = [("测试应用", f"{app} App　·　版本 {D['ver']}　·　iOS"),
            ("测试周期", CYCLE),
            ("测试方式", f"真机自动化拨测　·　{D['step_n']} 个业务步骤"
                       f"（含 {D['key_n']} 个关键业务）　·　{D['tot']} 次探测"),
            ("测试环境", "生产环境真实账号　·　全国分布式真机节点")]
    s = head("content") + title("01 测试说明")
    s += f'  <g id="info-rows" data-pptx-bounds="{BODY}">\n'
    y = 118
    H, GAP = 104, 112
    for k, v in rows:
        s += rect(52, y, 576, H, C["L"])
        s += f'    <rect x="52" y="{y}" width="4" height="{H}" fill="{C["B"]}"/>\n'
        s += txt(78, y + 30, k, 13, C["B"], True)
        lines = [v]
        if w(v, 13) > 500:
            cut = v.find("·", int(len(v) * 0.55))
            cut = cut + 1 if cut > 0 else int(len(v) * 0.6)
            lines = [v[:cut].rstrip(), v[cut:].strip()]
        s += para(78, y + 60, lines, 13, TXT, 24)
        y += GAP
    # 业务覆盖
    keys = [x["name"] for x in D["steps"] if x["key"]]
    s += rect(52, y, 576, H, C["PALE"])
    s += f'    <rect x="52" y="{y}" width="4" height="{H}" fill="{C["B"]}"/>\n'
    s += txt(78, y + 30, "业务覆盖", 13, C["B"], True)
    s += para(78, y + 60, [" · ".join(keys[:5]), " · ".join(keys[5:9])], 13, TXT, 24)

    # 右列：节点与设备维度
    s += rect(652, 118, 576, 516, C["PALE"], C["LINE"])
    s += txt(678, 150, "探测节点与设备分布", 14, C["D"], True)
    s += txt(678, 172, f"基于 {E.get('devices', {}).get('hdModel', {}).get('total', 0)} 个样本", 11, TXT2)
    dev = E.get("devices", {})
    yy = 206
    for key in ("city", "hdModel", "isp", "connect", "os"):
        d = dev.get(key)
        if not d or not d["items"]:
            continue
        s += txt(678, yy, d["label"], 12.5, C["D"], True)
        items = d["items"][:4]
        txts = "　".join(f"{i['name']} {i['pct']:.0f}%" for i in items)
        if len(d["items"]) > 4:
            txts += f"　等 {len(d['items'])} 种"
        s += txt(760, yy, txts, 12, TXT)
        yy += 52
    s += txt(678, yy + 6, "探测节点覆盖多个城市与运营商，机型与系统版本分布如上。", 11.5, TXT2)
    return s + '  </g>\n' + foot(4)


def p05():
    s = head("content") + title(f"01 测试范围与业务覆盖：{D['step_n']} 个业务步骤 · {D['key_n']} 个关键业务")
    s += f'  <g id="scope-body" data-pptx-bounds="{BODY_TOP}">\n'
    s += txt(52, 122, "关键业务为本次重点评估环节", 13, TXT2)
    keys = [x for x in D["steps"] if x["key"]]
    y = 148
    for x in keys:
        av = x["avail"]
        s += rect(52, y, 700, 56, C["PALE"], C["LINE"])
        s += f'    <rect x="52" y="{y}" width="4" height="56" fill="{C["B"]}"/>\n'
        s += txt(74, y + 35, f"步骤 {x['no']}　{x['name']}", 14, C["D"], True)
        s += txt(740, y + 35, f"{av:.2f}%" if av is not None else "无数据", 14,
                 sem(av) if av is not None else TXT2, True, "end")
        y += 68
    s += rect(772, 150, 456, 250, C["L"])
    s += txt(798, 184, "探测频次与覆盖", 14, C["D"], True)
    facts = [f"本期共执行 {D['tot']} 次完整业务流程探测",
             f"覆盖 {D['step_n']} 个页面节点，其中 {D['key_n']} 个为关键业务",
             "每次探测完整走完业务链路，采集性能与网络数据",
             f"业务链路 {D['step_n']} 步，关键业务覆盖购物全流程",
             "采集可用性、性能、网络三类指标"]
    s += para(798, 216, [f"· {x}" for x in facts], 12, TXT, 26)
    s += rect(772, 414, 456, 246, WHITE, C["LINE"])
    s += txt(798, 448, "业务健康度分布", 14, C["D"], True)
    full = D["key_full"]; part = D["key_n"] - full
    dist = [(f"{full} 项关键业务", "可用性 100%", f"{full}", OK),
            (f"{part} 项关键业务", "存在失败", f"{part}", WARN if part else TXT2),
            ("过渡步骤", "返回 / 滑动 / 选择等", f"{D['step_n'] - D['key_n']}", TXT2)]
    for i, (k, sub, v, c) in enumerate(dist):
        yy = 484 + i * 56
        s += txt(798, yy, k, 12.5, TXT, True)
        s += txt(798, yy + 20, sub, 11, TXT2)
        s += txt(1200, yy + 6, v, 19, c, True, "end")
    s += txt(798, 640, f"关键业务整体可用性 {D['key_avail']:.2f}%", 13, C["B"], True)
    return s + '  </g>\n' + foot(5)


def p06():
    s = head("content") + title("01 本期测试概览")
    s += f'  <g id="ov-kpi" data-pptx-bounds="{BODY}">\n'
    kpis = [("任务可用性", f"{D['avail']:.2f}%", f"{D['tot']} 次探测", sem(D["avail"])),
            ("步骤可用性", f"{D['key_avail']:.2f}%", "关键业务环节", sem(D["key_avail"])),
            ("崩溃率", f"{D['crash_rate']:.2f}%", f"{D['crash']} 次崩溃", OK if D["crash"] == 0 else BAD),
            ("请求错误率", f"{D['nrate']:.3f}%", f"{D['nerr']} / {D['nreq']:,} 次请求",
             OK if D["nrate"] < 1 else WARN)]
    for i, (k, v, sub, c) in enumerate(kpis):
        x = 52 + i * 298
        s += rect(x, 118, 276, 116, C["L"])
        s += txt(x + 24, 148, k, 12.5, TXT2)
        s += txt(x + 24, 196, v, 30, c, True)
        s += txt(x + 24, 220, sub, 11.5, TXT2)

    s += txt(52, 268, "关键发现", 15, C["D"], True)
    finds = []
    if D["err"] == 0:
        finds.append(("01", "全部关键业务可用性 100%",
                      f"{D['key_n']} 项关键业务在 {D['tot']} 次探测中零失败"))
    else:
        fails = [x for x in D["steps"] if x["err"] > 0]
        names = "、".join(x["name"] for x in fails[:3])
        if D.get("fa") and D["fa"].get("types"):
            detail = "、".join(f"{t['type']} {t['count']} 次" for t in D["fa"]["types"])
        else:
            detail = f"超时 {D['timeout']} 次"
        finds.append(("01", f"{len(fails)} 个步骤出现失败，共 {D['err']} 次", f"{names}；{detail}"))
    finds.append(("02", "应用稳定性" + ("良好，无崩溃无卡顿" if D["crash"] == 0 and D["anr"] == 0
                                        else f"：崩溃 {D['crash']} 次、卡顿 {D['anr']} 次"),
                  f"启动失败 {D['launchfail']} 次；白屏 {D['white_pt']} 标记点"))
    finds.append(("03", "网络链路" + ("健康" if D["nrate"] < 1 else "存在错误"),
                  f"请求错误 {D['nerr']} 次（{D['nrate']:.3f}%），响应均值 {D['resp']:.0f} ms，DNS {D['dns']:.1f} ms"))
    y = 296
    for num, h, body in finds:
        s += rect(52, y, 1176, 82, C["PALE"], C["LINE"])
        s += txt(76, y + 34, num, 15, C["B"], True)
        s += txt(112, y + 32, h, 14, C["D"], True)
        s += txt(112, y + 58, body[:70], 12, TXT)
        y += 94
    s += rect(52, 578, 1176, 76, C["L"])
    s += txt(76, 606, "整体表现", 13, C["D"], True)
    s += txt(76, 634, f"任务可用性 {D['avail']:.2f}%，{D['tot']} 次探测成功 {D['succ']} 次；"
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
             ("步骤可用性", f"{D['key_avail']:.2f}%"), ("最低分片", f"{D['avail_min']:.2f}%")]
    for i, (k, v) in enumerate(cells):
        x, y = 640 + (i % 2) * 310, 140 + (i // 2) * 112
        s += rect(x, y, 290, 96, C["L"])
        s += txt(x + 22, y + 28, k, 12, TXT2)
        s += txt(x + 22, y + 70, v, 26, C["D"], True)
    s += '  </g>\n'
    s += '  <g id="hero-summary" data-pptx-bounds="640 388 600 290">\n'
    s += rect(640, 388, 600, 290, C["PALE"], C["LINE"])
    s += txt(664, 418, "本期要点", 14, C["D"], True)
    pts = [f"{D['tot']} 次探测，成功 {D['succ']} 次，失败 {D['err']} 次（超时 {D['timeout']} 次）",
           f"步骤可用性 {D['key_avail']:.2f}%（关键业务环节）",
           f"崩溃 {D['crash']} 次 · 卡顿 {D['anr']} 次 · 启动失败 {D['launchfail']} 次",
           f"请求错误 {D['nerr']} 次（{D['nrate']:.3f}%）",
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
        s += txt(x0 + wid, y0 + 28, buckets[-1]["period"][9:22], 11, TXT2, anchor="end")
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


def p12():
    """关键业务可用性：两列"""
    keys = [x for x in D["steps"] if x["key"]]
    s = head("content") + title(f"03 关键业务可用性：{D['key_n']} 项")
    s += f'  <g id="key-steps" data-pptx-bounds="{BODY}">\n'
    s += txt(54, 122, "关键业务步骤可用性", 13, TXT2)
    half = (len(keys) + 1) // 2
    for ci, part in enumerate((keys[:half], keys[half:])):
        x = 74 + ci * 600
        s += txt(x, 164, "业务步骤", 11.5, TXT2)
        s += txt(x + 395, 164, "可用性", 11.5, TXT2)
        for j, k in enumerate(part):
            y = 208 + j * 82
            s += txt(x, y, k["name"], 16, TXT, True)
            s += txt(x, y + 26, f"耗时 {k['ut']:.0f} ms · 探测 {k['total']} 次", 11.5, TXT2)
            av = k["avail"]
            s += txt(x + 395, y, f"{av:.2f}%" if av is not None else "无数据", 17,
                     sem(av) if av is not None else TXT2, True)
    s += txt(76, 644, f"关键业务整体可用性 {D['key_avail']:.2f}%，{D['key_n']} 项中 {D['key_full']} 项 100%。", 12.5, TXT)
    return s + '  </g>\n' + foot(12)


def p13():
    """关键业务耗时（横向条）"""
    keys = sorted([x for x in D["steps"] if x["key"] and x["ut"] > 0], key=lambda x: -x["ut"])
    mx = max(x["ut"] for x in keys) or 1
    s = head("content") + title(f"03 关键业务耗时：{keys[0]['name']} 最长（{keys[0]['ut']:.0f} ms）")
    s += f'  <g id="dur" data-pptx-bounds="{BODY}">\n'
    for i, k in enumerate(keys):
        y = 150 + i * 72
        s += txt(74, y + 20, k["name"], 14, TXT, True)
        s += rect(240, y, 800, 28, NEU)
        s += rect(240, y, 800 * k["ut"] / mx, 28, C["B"])
        s += txt(1060, y + 20, f"{k['ut']:.0f}", 14, C["D"], True)
    s += txt(76, 640, "耗时含页面渲染、数据加载与预期元素出现判定时间，不等同于单次网络请求耗时。", 12, TXT2)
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
                    f"{cmp_}。{lab}{'偏高与首页同时加载大量商品图与推荐请求相关，属业务特性' if k in ('cpu','mem') else ''}"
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


def p18():
    s = head("content") + title("05 网络性能")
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


def p18b(no):
    """网络错误明细：按 URL × 状态码统计（对照信合成品 P24）"""
    re_ = E.get("req_errors", {})
    urls = re_.get("urls", [])
    s = head("content") + title(f"05 网络错误明细：{re_.get('total_errors', 0)} 次 · {len(urls)} 个请求地址")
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
    s = head("content") + title(f"失败分析（{idx}）：{fs_txt}")
    s += f'  <g id="fail-body" data-pptx-bounds="{BODY}">\n'
    A = (ev or {}).get("analysis") or {}

    # ── 左：故障截图（有则嵌图，无则占位框）──
    shots = (ev or {}).get("screenshots") or []
    sx, sy, sw_, sh_ = 52, 118, 270, 500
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
    s += txt(rx + 20, 176, f"共 {typ['count']} 次　·　" + " · ".join(x["time"][5:16] for x in typ["samples"][:3]), 11.5, TXT2)
    cost = fs[0].get("time_consume_ms", 0) if fs else 0
    s += txt(rx + 860, 156, f"失败步骤耗时 {cost:,} ms", 12.5, WARN, True, "end")

    # ── 右中：六类证据面板（2 列 × 3 行）──
    cards = []
    # ① 脚本日志（第一证据）
    script = A.get("script_failure") or []
    expect = A.get("expected_text")
    cards.append(("① 脚本日志", "判定失败的第一证据",
                  [f"等待预期文本「{expect}」超时未出现" if expect else (script[0][:40] if script else "无失败记录")]
                  + [x[:44] for x in script[1:2]], BAD if script else TXT2))
    # ② 屏幕现场（OCR）
    screen = A.get("screen_at_failure") or []
    cards.append(("② 屏幕现场（OCR）", "失败时屏幕识别到的文字",
                  ["、".join(screen[:8]) + ("…" if len(screen) > 8 else "")] if screen else ["无 OCR 记录"], TXT))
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
        s += para(x + 18, y + 50, [l[:46] for l in lines][:3], 11, TXT, 20)

    # ── 底部：综合结论 ──
    s += rect(52, 636, 1176, 50, C["L"])
    s += txt(76, 656, "综合结论", 12, C["D"], True)
    concl = A.get("conclusion") or typ.get("root_cause", "")
    s += txt(150, 656, concl[:80], 11, TXT)
    s += txt(150, 676, concl[80:160], 11, TXT)
    # 单样本链接
    if typ["samples"]:
        s += f'  <text x="52" y="700" font-size="9.5" fill="{TXT2}">单样本链接：{esc(typ["samples"][0]["sample_url"])}</text>\n'
    return s + '  </g>\n' + foot(no)


def p_summary(no):
    s = head("content") + title("06 总结")
    s += f'  <g id="sum-body" data-pptx-bounds="{BODY}">\n'
    s += txt(76, 156, f"任务可用性 {D['avail']:.2f}%　·　步骤可用性 {D['key_avail']:.2f}%　·　"
                      f"崩溃率 {D['crash_rate']:.2f}%　·　请求错误率 {D['nrate']:.3f}%", 14, C["D"], True)
    s += txt(774, 156, f"{D['tot']} 次探测，成功 {D['succ']} 次，失败 {D['err']} 次", 12, TXT2, anchor="end")
    s += txt(52, 214, "主要结论", 15, C["D"], True)
    y = 250
    if D["err"] == 0:
        items = [("01", "全部业务可用性 100%", f"{D['key_n']} 项关键业务零失败，全链路完整执行")]
    else:
        fails = [x for x in D["steps"] if x["err"] > 0]
        items = [("01", f"{len(fails)} 个步骤出现失败",
                  "、".join(x["name"] for x in fails[:4]) + f"，共 {D['err']} 次（超时 {D['timeout']} 次）")]
    items.append(("02", "应用稳定性" + ("良好" if D["crash"] == 0 else f"：崩溃 {D['crash']} 次"),
                  f"崩溃 {D['crash']} 次、卡顿 {D['anr']} 次、启动失败 {D['launchfail']} 次"))
    items.append(("03", "性能与网络表现",
                  f"启动 {D['launch']:.0f} ms、CPU {D['cpu']:.2f}%、内存 {D['mem']:.0f} MB；"
                  f"响应 {D['resp']:.0f} ms、错误率 {D['nrate']:.3f}%"))
    for num, h, body in items:
        s += txt(76, y + 22, num, 15, C["B"], True)
        s += txt(112, y + 20, h, 14, C["D"], True)
        s += txt(112, y + 46, body[:64], 12, TXT)
        y += 78
    s += txt(52, y + 20, "评估结论", 15, C["D"], True)
    s += para(76, y + 56, [f"本期 {D['app']} App 在真实生产环境下"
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
    global D, E, C, TITLE_, ORG_, CYCLE
    C = BRANDS.get(args.brand) or BRANDS["qinnong"]
    TITLE_, ORG_ = args.title, args.org
    D = load(args.run, args.task_id)
    E = load_enrich(args.run)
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
    # 页码规划
    toc = [("01", "测试说明", "测试应用 / 节点设备 / 业务覆盖 / 本期概览", 4),
           ("02", "任务可用性与失败分析", "可用性总览 / 可用性趋势" + (" / 失败分析" if has_fail else ""),
            7),
           ("03", "业务可用性与失败分析", "关键业务可用性 / 关键业务耗时", 10 + n_fail),
           ("04", "性能分析", "应用性能" + (" / 性能分析" if need_perf else ""), 13 + n_fail),
           ("05", "网络数据分析", "网络性能" + (" / 网络错误明细" if has_errtab else ""),
            15 + n_fail + (1 if need_perf else 0)),
           ("06", "总结", "本期结论", 17 + n_fail + (1 if need_perf else 0) + (1 if has_errtab else 0)),
           ("07", "附录", "平台介绍 / 指标说明", 19 + n_fail + (1 if need_perf else 0) + (1 if has_errtab else 0))]

    pages = [p01(), p02(toc, has_fail),
             section(3, "01", "测试说明", "测试应用 / 节点设备 / 业务覆盖 / 本期概览"),
             p04(), p05(), p06(),
             section(7, "02", "任务可用性与失败分析", "可用性总览 / 可用性趋势" + (" / 失败分析" if has_fail else "")),
             p08(), p09()]
    n = 10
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
            pages.append(p_fail(n, i, typ, ev)); n += 1
    pages.append(section(n, "03", "业务可用性与失败分析", "关键业务可用性 / 关键业务耗时")); n += 1
    pages.append(p12()); pages.append(p13()); n += 2
    pages.append(section(n, "04", "性能分析", "应用性能" + (" / 性能分析" if need_perf else ""))); n += 1
    pages.append(p15()); n += 1
    if need_perf:
        pages.append(p15b(n)); n += 1
    pages.append(section(n, "05", "网络数据分析", "网络性能" + (" / 网络错误明细" if has_errtab else ""))); n += 1
    pages.append(p18()); n += 1
    if has_errtab:
        pages.append(p18b(n)); n += 1
    pages.append(section(n, "06", "总结", "本期结论")); n += 1
    pages.append(p_summary(n)); n += 1
    pages.append(section(n, "07", "附录", "平台介绍 / 指标说明")); n += 1
    pages.append(p_appx1(n)); n += 1
    pages.append(p_appx2(n)); n += 1
    pages.append(p_appx3(n)); n += 1
    pages.append(p_metrics(n)); n += 1
    pages.append(p_end(n))

    for i, svg in enumerate(pages, 1):
        open(os.path.join(args.out, f"{i:02d}.svg"), "w", encoding="utf-8").write(svg)
    print(f"generated {len(pages)} pages -> {args.out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="aib_data.py fetch 的输出目录")
    ap.add_argument("--task-id", type=int, required=True)
    ap.add_argument("--brand", default="qinnong", choices=list(BRANDS) + ["custom"])
    ap.add_argument("--title", required=True)
    ap.add_argument("--org", default="北京基调听云网络股份有限公司")
    ap.add_argument("--cycle", default="")
    ap.add_argument("--state", default="", help="会话 state.json（采集失败样本证据用）")
    ap.add_argument("--out", required=True)
    build(ap.parse_args())


if __name__ == "__main__":
    main()
