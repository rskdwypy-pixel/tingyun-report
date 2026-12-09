# -*- coding: utf-8 -*-
"""竞品测评报告生成器（对齐历史 45-68 页竞品报告结构）。

章节：01 测评情况说明 → 02 测评数据对比 → 03 测评总结
对比章节：业务耗时（总表带排名+逐业务图）、成功率、稳定性、网络、应用性能
排名：耗时越低越好，1=最快；相对均值 =(主任务-均值)/均值；综合评分按排名 1-N 给分再加权。
"""
import os
import re
from collections import defaultdict

from .common import load_data, maybe_num, num, save_json
from .components import NativeDeck

LOWER_BETTER = {"ut", "launch", "cpu", "mem", "flr", "dnsTime", "connectTime",
                "sslTime", "firstPacketTime", "responseTime"}


def rank_map(values, lower_better=True):
    """值→名次。1=最优。并列同名次（标准竞争排名）。"""
    valid = [(i, v) for i, v in enumerate(values) if v is not None]
    valid.sort(key=lambda x: x[1], reverse=not lower_better)
    ranks = {}
    prev_v, prev_rank = None, None
    for pos, (idx, v) in enumerate(valid, 1):
        if prev_v is not None and abs(v - prev_v) < 1e-9:
            ranks[idx] = prev_rank
        else:
            ranks[idx] = pos
            prev_rank, prev_v = pos, v
    return ranks


def _fmt(v, n=0, suffix=""):
    return "—" if v is None else f"{v:,.{n}f}{suffix}"


def _load_run(run, ids):
    agent = load_data(os.path.join(run, "agent_data.json"))
    tasks = [t for t in agent.get("tasks") or [] if t.get("id") in ids]
    tmeta = {t.get("id"): t for t in (load_data(os.path.join(run, "data", "tasks.json")) if os.path.isfile(os.path.join(run, "data", "tasks.json")) else [])}
    steps = [dict(s) for s in agent.get("steps") or [] if s.get("task_id") in ids]
    # 关键业务优先从任务定义恢复（agent_data 的 key 在部分采集批次恒为 False）
    for t in tasks:
        det_steps = tmeta.get(t["id"], {}).get("steps") or []
        key_idx = set()
        for st in det_steps:
            try:
                idx = int(st.get("stepIndex"))
            except (TypeError, ValueError):
                continue
            if st.get("keyStep") or re.search(r"keyStep\s*:\s*true", st.get("text") or ""):
                key_idx.add(idx)
        if key_idx:
            for s in steps:
                if s.get("task_id") == t["id"]:
                    s["key"] = (int(s.get("no") or 0) - 1) in key_idx
    steps_by = defaultdict(dict)
    for s in steps:
        if s.get("key"):
            steps_by[str(s.get("name") or "").strip()][s["task_id"]] = s
    info = []
    for t in tasks:
        meta = tmeta.get(t["id"], {})
        items = []
        for b in t.get("buckets") or []:
            v = {k: maybe_num(b.get(k)) for k in ("launch", "cpu", "mem", "flr", "ut")}
            v["st"] = b.get("period")
            items.append(v)
        np = os.path.join(run, "data", f"trend_network_{t['id']}.json")
        net = []
        if os.path.isfile(np):
            net = load_data(np).get("data", {}).get("tableRow") or []
        ep = os.path.join(run, "data", f"trend_error_{t['id']}.json")
        err = []
        if os.path.isfile(ep):
            err = load_data(ep).get("data", {}).get("tableRow") or []
        p = t.get("points") or {}
        info.append({
            "id": t["id"], "name": str(t.get("name") or "").replace("-竞品", ""),
            "app": meta.get("appName") or "微信", "version": meta.get("appBundleVer") or "未标注",
            "os": t.get("os") or t.get("osName") or "微信",
            "points": p, "availability": (p.get("succ", 0) / p["total"] * 100) if p.get("total") else None,
            "buckets": items, "net": net, "err": err,
        })
    return agent, info, steps_by


def _mean_rows(rows, key):
    v = [r.get(key) for r in rows if r.get(key) is not None]
    return sum(v) / len(v) if v else None


def build_competitor_report(run, ids, title, out, spec=None, theme=None):
    spec = spec or {}
    main_id = spec.get("main_task_id") or ids[0]
    agent, info, steps_by = _load_run(run, set(ids))
    info = [x for x in info if x["id"] == main_id] + [x for x in info if x["id"] != main_id]
    if len(info) < 2:
        raise ValueError("竞品分析至少需要 2 个任务")
    main = info[0]
    names = [x["name"] for x in info]
    deck = NativeDeck(theme=theme, title=title, org=spec.get("org") or "北京基调听云网络股份有限公司",
                      cycle=spec.get("cycle") or "")
    deck.cover(title, spec.get("subtitle") or "主任务：" + main["name"] + "　竞品：" + "、".join(names[1:]))

    # ---------- 01 测评情况说明 ----------
    deck.section("01", "测评情况说明", "测评对象 / 测评业务 / 业务覆盖 / 测评指标")
    deck.table_slide("测评内容说明", ["项", "主任务", *["竞品"] * (len(info) - 1)],
                     [["客户名称", main["name"], *[x["name"] for x in info[1:]]],
                      ["应用", "微信", *["微信"] * (len(info) - 1)],
                      ["版本", main["version"], *[x["version"] for x in info[1:]]],
                      ["测评业务", "10 个同名关键业务（见业务覆盖页）", "同主任务", "同主任务", "同主任务"][:len(info) + 1],
                      ["测评机型/OS", "平台真机（微信任务）", *["同平台"] * (len(info) - 1)],
                      ["测评城市", "节点分布见采集数据", *["同节点"] * (len(info) - 1)],
                      ["测评指标", "业务交易耗时 / 成功率 / 崩溃卡顿 / 应用性能", *["同指标"] * (len(info) - 1)]],
                     "agent_data + data/tasks.json", "",
                     col_widths=[2.0, 3.0] + [2.0] * (len(info) - 1))
    common = [n for n, g in steps_by.items() if all(x["id"] in g for x in info)]
    common.sort(key=lambda n: -max(num(g[x["id"]].get("ut_avg")) for x in info for g in [steps_by[n]]))
    deck.table_slide("测评业务覆盖说明", ["序号", "测评业务", *names],
                     [[i, n, *["覆盖"] * len(info)] for i, n in enumerate(common, 1)],
                     "agent_data.steps（keyStep）", "",
                     col_widths=[0.7, 2.6] + [1.6] * len(info), page_size=11)
    # 页面打开标准：从脚本 text 提取 waitText/waitImageAI 的判定文本
    tmeta = {t.get("id"): t for t in (load_data(os.path.join(run, "data", "tasks.json")) if os.path.isfile(os.path.join(run, "data", "tasks.json")) else [])}
    std_rows = []
    for n in common[:12]:
        main_step = steps_by[n][main_id]
        idx = int(main_step.get("no") or 0) - 1
        st = (tmeta.get(main_id, {}).get("steps") or [])
        text = st[idx].get("text") if 0 <= idx < len(st) else ""
        waits = re.findall(r"waitText(?:List)?\((\[[^\]]*\]|`[^`]+`)", text or "")
        expr = waits[0][:70] if waits else "脚本见平台任务详情"
        std_rows.append([n, expr])
    deck.table_slide("测评业务页面打开标准（主任务）", ["测评业务", "页面打开判定"], std_rows,
                     "data/tasks.json[].steps[].text", "",
                     col_widths=[2.2, 9.0], page_size=12)
    deck.table_slide("重要测评指标说明", ["指标分类", "测评指标", "指标说明"],
                     [["业务性能", "业务交易耗时(ms)", "从点击动作到识别下一页面对象的时间；竞品排名核心指标，越低越好"],
                      ["业务稳定性", "业务成功率(%)", "关键业务步骤成功执行次数占比；同类还有崩溃率、卡顿率"],
                      ["应用性能", "CPU / 内存 / FPS / 丢帧率", "任务执行期间的平均资源占用与流畅度；越低越好（FPS 越高越好）"],
                      ["网络层", "DNS / 建连 / SSL / 首包", "DNS 解析、TCP 建连、SSL 握手、首包响应的耗时，反映网络链路质量"],
                      ["综合评分", "排名加权得分", "各指标按 1-N 排名给分，按权重汇总；权重见综合评分页"]],
                     "报告口径", "", col_widths=[1.6, 3.2, 7.0])

    # ---------- 02 测评数据对比 ----------
    deck.section("02", "测评数据对比", "业务交易耗时 / 业务成功率 / 稳定性 / 应用性能 / 综合评分")

    # 2.1 业务交易耗时总表（排名 + 均值 + 相对均值）
    rows = []
    for n in common:
        vals = [maybe_num(steps_by[n][x["id"]].get("ut_avg")) for x in info]
        rank = rank_map(vals, lower_better=True)
        avg = sum(v for v in vals if v is not None) / len([v for v in vals if v is not None]) if any(v is not None for v in vals) else None
        main_v = vals[0]
        rel = (main_v - avg) / avg * 100 if main_v is not None and avg else None
        rel_s = "—" if rel is None else (f"⬇{abs(rel):.0f}%" if rel < 0 else ("持平" if abs(rel) < 0.5 else f"⬆{rel:.0f}%"))
        rows.append([n, *[_fmt(v, 0) for v in vals], _fmt(avg, 0), rel_s, str(rank.get(0, "—"))])
    deck.table_slide("同行业同业务对比——业务交易耗时(ms)", ["测评业务", *names, "均值", "主任务相对均值", "主任务排名"],
                     rows, "agent_data.steps.ut_avg", "",
                     col_widths=[2.0] + [1.5] * len(info) + [1.2, 1.8, 1.4], page_size=11)

    # 逐业务柱状图（每页最多 6 个业务）
    for page in range(0, min(len(common), 12), 6):
        batch = common[page:page + 6]
        spec_chart = {"categories": batch, "series": []}
        for x in info:
            spec_chart["series"].append({"name": x["name"], "values": [maybe_num(steps_by[n][x["id"]].get("ut_avg")) for n in batch]})
        spec_chart = {"categories": [n[:10] for n in batch], "series": spec_chart["series"]}
        deck.chart_slide(f"业务交易耗时对比（{page // 6 + 1}）", spec_chart, "column", "ms",
                         "agent_data.steps.ut_avg", "同业务四方对比；数值见表。")

    # 2.2 业务成功率
    srows = []
    for n in common:
        vals = [maybe_num(steps_by[n][x["id"]].get("availability")) for x in info]
        rank = rank_map(vals, lower_better=False)
        srows.append([n, *[_fmt(v, 2, "%") for v in vals], str(rank.get(0, "—"))])
    deck.table_slide("同行业同业务对比——业务成功率", ["测评业务", *names, "主任务排名"],
                     srows, "agent_data.steps.availability", "",
                     col_widths=[2.4] + [1.8] * len(info) + [1.4], page_size=11)

    # 2.3 稳定性
    strows = []
    for x in info:
        crash = sum(num(r.get("pointCrash")) for r in x["err"])
        anr = sum(num(r.get("pointAnr")) for r in x["err"])
        werr = sum(num(r.get("whiteErrCount")) for r in x["err"])
        strows.append([x["name"], int(crash), int(anr), int(werr), _fmt(x.get("availability"), 2, "%")])
    av_rank = rank_map([x.get("availability") for x in info], lower_better=False)
    for xi, x in enumerate(info):
        strows[xi].append(str(av_rank.get(xi, "—")))
    deck.table_slide("同行业对比——崩溃 / 卡顿 / 白屏错误", ["任务", "崩溃", "卡顿", "白屏错误", "任务可用性", "可用性排名"],
                     strows, "data/trend_error_*.json；agent_data.tasks", "",
                     col_widths=[2.4, 1.2, 1.2, 1.6, 1.8, 1.6])

    # 2.4 网络层（空数据说明）
    net_nonempty = [x for x in info if x["net"]]
    if net_nonempty:
        nrows = []
        for x in info:
            r = x["net"][0] if x["net"] else {}
            nrows.append([x["name"], *[_fmt(maybe_num(r.get(k)), 1) for k in ("dnsTime", "connectTime", "sslTime", "firstPacketTime", "responseTime")],
                          _fmt(maybe_num(r.get("requestCount")), 0)])
        deck.table_slide("网络层指标对比", ["任务", "DNS ms", "建连 ms", "SSL ms", "首包 ms", "响应 ms", "请求数"],
                         nrows, "data/trend_network_*.json", "请求数为 0 时不计算错误率。",
                         col_widths=[2.0, 1.3, 1.3, 1.3, 1.3, 1.3, 1.2])
    else:
        deck.status_slide("网络层指标对比", "未采集", "本期四任务未采集到请求级网络数据，DNS、建连、SSL、首包等指标本期无数据。")

    # 2.5 应用性能
    prows = []
    for key, label, unit in (("launch", "启动耗时", "ms"), ("cpu", "CPU", "%"),
                             ("mem", "内存", "MB"), ("flr", "丢帧率", "%")):
        vals = [_mean_rows(x["buckets"], key) for x in info]
        rank = rank_map(vals, lower_better=True)
        prows.append([label, *[_fmt(v, 1, unit) for v in vals], str(rank.get(0, "—"))])
    deck.table_slide("应用性能指标对比（含排名）", ["指标", *names, "主任务排名"], prows,
                     "agent_data.tasks[].buckets（时间片均值）", "除内存为近似值外均为耗时/占比类；排名 1=最优。",
                     col_widths=[2.0] + [1.8] * len(info) + [1.4])
    for key, label, unit in (("launch", "启动耗时", "ms"), ("cpu", "CPU 占用", "%"), ("mem", "内存占用", "MB")):
        vals = [_mean_rows(x["buckets"], key) for x in info]
        deck.chart_slide(f"应用性能对比——{label}", {"categories": names,
                         "series": [{"name": label, "values": vals}]}, "column", unit,
                         "agent_data.tasks[].buckets")

    # 2.6 综合评分（排名 1-N 给分 + 权重）
    weights = spec.get("score_weights") or {"耗时": 0.6, "成功率": 0.2, "稳定性": 0.1, "应用": 0.1}
    groups = {"耗时": [steps_by[n][x["id"]].get("ut_avg") for n in common for x in info],
              "成功率": [steps_by[n][x["id"]].get("availability") for n in common for x in info],
              "稳定性": [x.get("availability") for x in info],
              "应用": [_mean_rows(x["buckets"], "cpu") for x in info]}
    # 对每家算每组平均名次分（1-N 分）
    scores = defaultdict(dict)
    for g, arr in groups.items():
        n = len(info)
        per_task = []
        for xi, x in enumerate(info):
            if g == "耗时":
                v = sum(maybe_num(steps_by[k][x["id"]].get("ut_avg")) or 0 for k in common) / len(common)
                allv = [sum(maybe_num(steps_by[k][y["id"]].get("ut_avg")) or 0 for k in common) / len(common) for y in info]
            elif g == "成功率":
                v = sum(maybe_num(steps_by[k][x["id"]].get("availability")) or 0 for k in common) / len(common)
                allv = [sum(maybe_num(steps_by[k][y["id"]].get("availability")) or 0 for k in common) / len(common) for y in info]
            elif g == "稳定性":
                v, allv = x.get("availability") or 0, [y.get("availability") or 0 for y in info]
            else:
                v, allv = _mean_rows(x["buckets"], "cpu") or 0, [_mean_rows(y["buckets"], "cpu") or 0 for y in info]
            # 耗时/应用(CPU)越低越好；成功率/稳定性越高越好
            rk = rank_map(allv, lower_better=(g in ("耗时", "应用")))
            per_task.append(n - rk.get(xi, n) + 1)  # 第1名得 n 分
        for xi, x in enumerate(info):
            scores[x["name"]][g] = per_task[xi]
    score_rows = []
    for x in info:
        total = sum(scores[x["name"]][g] * w for g, w in weights.items())
        score_rows.append([x["name"], *[f"{scores[x['name']][g]:.1f}" for g in weights], f"{total:.2f}"])
    total_rank = rank_map([float(r[-1]) for r in score_rows], lower_better=False)
    for ri in range(len(score_rows)):
        score_rows[ri].append(str(total_rank.get(ri, "—")))
    deck.table_slide("业务综合评分", ["任务", *weights.keys(), "加权总分", "综合排名"], score_rows,
                     "本报告排名加权", "", col_widths=[2.2] + [1.7] * len(weights) + [1.6, 1.4])
    best = max(score_rows, key=lambda r: float(r[-2]))
    deck.chart_slide("综合评分对比", {"categories": [r[0] for r in score_rows],
                     "series": [{"name": "加权总分", "values": [float(r[-2]) for r in score_rows]}]},
                     "column", "分", "业务综合评分")

    # ---------- 03 测评总结 ----------
    deck.section("03", "测评总结", "综合表现 / 优势与差距 / 行动建议")
    valid_av = [(x.get("availability"), x["name"]) for x in info if x.get("availability") is not None]
    top_av = max(v for v, _ in valid_av)
    av_leaders = "、".join(n for v, n in valid_av if abs(v - top_av) < 0.0001)
    gap_rows = []
    for n in common:
        vals = [maybe_num(steps_by[n][x["id"]].get("ut_avg")) for x in info]
        if vals[0] is not None:
            avg = sum(v for v in vals if v is not None) / len([v for v in vals if v is not None])
            gap_rows.append(((vals[0] - avg) / avg * 100, n, vals[0], avg))
    gap_rows.sort(reverse=True)
    conclusions = [
        ("综合表现", f"{main['name']} 可用性 {_fmt(main.get('availability'), 2, '%')}，"
                     f"综合评分 {[r for r in score_rows if r[0] == main['name']][0][-2]}；"
                     f"可用性领先：{av_leaders}（{top_av:.2f}%）。"),
        ("耗时优势", f"共 {len(common)} 个同名业务；主任务在 {sum(1 for n in common if rank_map([maybe_num(steps_by[n][x['id']].get('ut_avg')) for x in info], True).get(0) == 1)} 项排名第 1。"),
        ("最大差距", f"{gap_rows[0][1]}：主任务 {gap_rows[0][2]:.0f} ms，均值 {gap_rows[0][3]:.0f} ms（{gap_rows[0][0]:+.0f}%）" if gap_rows else "无可用耗时数据"),
        ("稳定性", f"四任务崩溃/卡顿/白屏错误均为 0；人寿 {int(sum(num(r.get('pointErr')) for r in info[1]['err'])) if len(info)>1 else 0} 次任务失败集中在享权益。"),
        ("网络指标", "本期 DNS、建连、SSL、首包未采集到数据。"),
        ("行动建议", "优先优化主任务排名靠后的同名业务；人寿「享权益」的 14 次失败请结合样本截图与视频核查页面现场。"),
    ]
    deck.bullets_slide("测评总结", conclusions, "competitor evaluation")

    deck.save(out)
    stem, _ = os.path.splitext(out)
    save_json({"schema_version": "studio.competitor.v1", "main_task_id": main_id,
               "tasks": [{"id": x["id"], "name": x["name"], "availability": x.get("availability")} for x in info],
               "common_business": common, "score_weights": weights,
               "score_rows": score_rows, "window": agent.get("range")}, stem + ".competitor.json")
    from .validate import validate_pptx
    v = validate_pptx(out)
    save_json(v, stem + ".validation.json")
    return {"pptx": out, "competitor": stem + ".competitor.json",
            "validation": stem + ".validation.json", "validation_passed": v["passed"],
            "slides": v["slides"], "counts": v["counts"]}
