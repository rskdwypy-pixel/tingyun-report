# -*- coding: utf-8 -*-
"""统一原生报告生成器：availability/alarm/journey/portfolio/comparison/score/pc-app。"""
import os
from collections import defaultdict

from .common import deep_get, load_data, mean, maybe_num, num, parse_time, save_json, week_key
from .components import NativeDeck
from .contract import (MetricManifest, availability, build_manifest, points,
                       task_app_id, OK, TRUE_ZERO, NO_SAMPLE, NOT_COLLECTED)
from .evidence import build_issues, save_issue_index
from .providers import normalize_pc_web

FORMS = ("availability", "alarm", "journey", "portfolio", "comparison", "competitor", "score", "pc-app")


def _fmt(v, digits=2, suffix=""):
    return "—" if v is None else f"{v:.{digits}f}{suffix}"


def _clean_chart(spec):
    cats = spec.get("categories") or []
    series = spec.get("series") or []
    if not series:
        return {"categories": [], "series": []}
    keep = [i for i in range(len(cats)) if all(i < len(s.get("values") or []) and s["values"][i] is not None for s in series)]
    return {"categories": [cats[i] for i in keep],
            "series": [{"name": s.get("name"), "values": [(s.get("values") or [])[i] for i in keep]} for s in series]}


def _task_chart(tasks):
    return {"categories": [str(t.get("name") or t.get("id"))[:18] for t in tasks],
            "series": [{"name": "可用性(%)", "values": [t.get("availability") for t in tasks]}]}


def _alert_chart(run, alarms):
    path = os.path.join(run, "data", "alarm_v2_logs.json")
    rows = load_data(path) if os.path.isfile(path) else []
    if not isinstance(rows, list):
        rows = []
    by_week = defaultdict(int)
    for r in rows:
        dt = parse_time(r.get("ctime") or r.get("beginTime") or r.get("startTime") or r.get("createTime"))
        by_week[week_key(dt)] += 1
    if by_week:
        cats = sorted(by_week)
        return {"categories": cats, "series": [{"name": "告警次数", "values": [by_week[c] for c in cats]}]}
    by_month = defaultdict(int)
    for a in alarms:
        for month, count in (a.get("byMonth") or {}).items():
            by_month[str(month)] += num(count)
    cats = sorted(by_month)
    return {"categories": cats, "series": [{"name": "告警次数", "values": [by_month[c] for c in cats]}]}


def _issue_image(issue):
    for item in issue.get("evidence") or []:
        if item.get("name", "").lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and os.path.isfile(item.get("path", "")):
            return item["path"]
    return ""


def _add_issues(deck, issues, spec, limit=6):
    overrides = spec.get("issue_status") or {}
    for issue in issues[:limit]:
        issue["status"] = overrides.get(issue["issue_id"], overrides.get(issue["title"], issue.get("status") or "待处理"))
        deck.evidence_slide(f"问题详情：{issue['title'][:60]}", issue, _issue_image(issue),
                            "failure_analysis + evidence；样本链接可回溯")


def _summary_items(manifest, issues):
    av = manifest.value("task.availability")
    total = manifest.value("task.total")
    err = manifest.value("task.err")
    timeout = manifest.value("task.timeout")
    items = [("整体可用性", f"{_fmt(av)}%；{int(num(total))} 次探测，失败 {int(num(err))} 次，其中超时 {int(num(timeout))} 次。")]
    if issues:
        top = issues[0]
        items.append(("失败集中项", f"{top['title']}，抽样问题清单中 {top['count']} 次；请结合样本链接与证据包复核。"))
    perf = manifest.value("performance.launch")
    if perf is not None:
        items.append(("应用性能", f"启动 {_fmt(perf, 1)} ms，CPU {_fmt(manifest.value('performance.cpu'))}%，内存 {_fmt(manifest.value('performance.mem'), 1)} MB。"))
    warnings = [i["message"] for i in manifest.to_dict().get("issues") if i.get("level") == "warning"]
    if warnings:
        items.append(("数据口径", "；".join(warnings[:3])))
    return items


def _context_cycle(manifest):
    w = manifest.context.get("window") or {}
    b, e = w.get("begin", ""), w.get("end", "")
    return b if b == e else f"{b} ～ {e}"


def _binding_data(manifest, charts=None, issues=None, extra=None):
    data = {"metrics": manifest.metrics, "context": manifest.context,
            "charts": charts or {}, "issues": issues or []}
    if extra:
        data.update(extra)
    return data


def _finish(deck, manifest, out, binding_data, run=""):
    deck.save(out)
    stem, _ = os.path.splitext(out)
    manifest.save(stem + ".manifest.json")
    save_json(binding_data, stem + ".binding_data.json")
    save_json({"slide_sources": deck.provenance}, stem + ".provenance.json")
    if run:
        save_issue_index(run, binding_data.get("issues") or [])
    return {"pptx": out, "manifest": stem + ".manifest.json",
            "binding_data": stem + ".binding_data.json", "provenance": stem + ".provenance.json"}


def _availability(deck, m, issues):
    deck.kpi_slide(f"任务可用性：{_fmt(m.value('task.availability'))}%", [
        {"label": "任务可用性", "value": _fmt(m.value("task.availability")) + "%",
         "sub": f"{int(num(m.value('task.total')))} 次探测", "slot": "kpi_availability"},
        {"label": "关键业务可用性", "value": _fmt(m.value("step.key_availability")) + "%" if m.value("step.key_availability") is not None else "—",
         "sub": f"{int(num(m.value('step.key_count')))} 项关键业务"},
        {"label": "失败 / 超时", "value": f"{int(num(m.value('task.err')))} / {int(num(m.value('task.timeout')))}",
         "sub": "趋势报表全量口径", "color": deck.c["bad"] if num(m.value("task.err")) else deck.c["good"]},
        {"label": "启动耗时", "value": _fmt(m.value("performance.launch"), 1),
         "sub": "ms · 时间片均值"},
    ], _summary_items(m, issues)[:3], "metric:task.* / step.* / performance.launch")
    tasks = m.context["tasks"]
    deck.table_slide("测试任务与覆盖", ["任务", "平台", "探测", "成功", "失败", "可用性"],
                     [[t["name"], t.get("os") or "—", int(t["points"]["total"]), int(t["points"]["succ"]),
                       int(t["points"]["err"]), _fmt(t.get("availability")) + "%"] for t in tasks],
                     "agent_data.tasks", col_widths=[3, 1, 1, 1, 1, 1])
    trend = _clean_chart(m.context["series"]["availability_trend"])
    if trend["categories"]:
        deck.chart_slide(f"可用性趋势：{len(trend['categories'])} 个采集日", trend, "column", "%",
                         "agent_data.tasks[].buckets；按日 sum(succ)/sum(total)",
                         "空时段已剔除，不以 0 代替无数据。")
    else:
        deck.status_slide("可用性趋势", NO_SAMPLE, "当前窗口没有可绘制的时间序列。")
    if len(tasks) > 1:
        deck.chart_slide("任务间可用性对比", _clean_chart(_task_chart(tasks)), "column", "%",
                         "agent_data.tasks；任务级加权口径")
    steps = m.context["steps"]
    deck.table_slide("关键业务步骤明细", ["任务", "步骤", "探测", "可用性", "平均耗时"],
                     [[s.get("task_id"), s.get("name"), int(num(s.get("points"))),
                       _fmt(maybe_num(s.get("availability"))) + "%" if s.get("availability") is not None else "无数据",
                       _fmt(maybe_num(s.get("ut_avg")), 1, " ms")] for s in steps if s.get("key")],
                     "agent_data.steps", "无数据步骤保留并显式标注，不参与关键业务加权。", page_size=11)
    deck.table_slide("应用性能与数据状态", ["指标", "数值", "状态", "来源"],
                     [[m.metrics[k]["label"], _fmt(m.value(k)) + " " + m.metrics[k]["unit"],
                       m.metrics[k]["status"], m.metrics[k]["source"]]
                      for k in ("performance.launch", "performance.cpu", "performance.mem", "performance.flr",
                                "network.requests", "network.error_rate")],
                     "metric manifest", "NOT_COLLECTED 不等于 0。")
    _add_issues(deck, issues, {})
    deck.bullets_slide("本期结论与建议", _summary_items(m, issues),
                       "metric manifest + issue index", "建议按问题索引分配负责人并回填修复状态。")


def _alarm(deck, m, issues, run):
    alarms = m.context["alarms"]
    count = int(num(m.value("alarm.trigger_count")))
    deck.kpi_slide(f"告警复盘：本期 {count} 次触发", [
        {"label": "告警触发", "value": count, "sub": "告警日志口径"},
        {"label": "告警配置", "value": int(num(m.value("alarm.config_count"))), "sub": "配置数量"},
        {"label": "任务可用性", "value": _fmt(m.value("task.availability")) + "%", "sub": "与告警分开解读"},
        {"label": "业务失败", "value": int(num(m.value("task.err"))), "sub": "无告警不等于无失败"},
    ], [("口径说明", "脚本适配、未配置告警与业务失败分别统计；排除原因必须显式记录。")],
       "agent_data.alarms + alarm_v2_logs")
    deck.table_slide("告警问题汇总", ["告警", "分类", "次数", "首次", "最近", "持续均值"],
                     [[a.get("name"), a.get("category"), int(num(a.get("count"))), a.get("first") or "—",
                       a.get("last") or "—", _fmt(maybe_num(a.get("durAvg")), 1, " min")] for a in alarms],
                     "agent_data.alarms", "概率/等级来自平台配置，不由生成器推断。")
    chart = _clean_chart(_alert_chart(run, alarms))
    if chart["categories"]:
        deck.chart_slide("告警趋势", chart, "column", "次", "data/alarm_v2_logs.json 或 alarms.byMonth",
                         "脚本适配原因是否排除，应在问题状态中单独说明。")
    else:
        deck.status_slide("告警趋势", TRUE_ZERO if count == 0 else NOT_COLLECTED,
                          "本期没有可绘制的告警日志；无告警不等于业务无失败。")
    _add_issues(deck, issues, {})
    deck.bullets_slide("拨测总结", _summary_items(m, issues), "metric manifest + issue index")


def _journey(deck, m, issues, spec):
    journeys = spec.get("journeys") or []
    if not journeys:
        raise ValueError("journey 形态需要 spec.journeys：name/task_ids，可选 name_en")
    task_map = {t["id"]: t for t in m.context["tasks"]}
    rows, journey_charts, journey_items = [], {"categories": [], "series": [{"name": "可用性(%)", "values": []}]}, []
    for j in journeys:
        ts = [task_map[tid] for tid in j.get("task_ids") or [] if tid in task_map]
        if not ts:
            continue
        total = sum(t["points"]["total"] for t in ts)
        succ = sum(t["points"]["succ"] for t in ts)
        av = succ / total * 100 if total else None
        name = j.get("name") or "Journey"
        rows.append([name + (f" / {j['name_en']}" if j.get("name_en") else ""), len(ts), int(total),
                     int(total - succ), _fmt(av) + "%" if av is not None else "无数据"])
        journey_charts["categories"].append(name)
        journey_charts["series"][0]["values"].append(av)
        journey_issues = [i for i in issues if i.get("task_id") in {t["id"] for t in ts}]
        body = "；".join(f"{i['title']} ×{i['count']}" for i in journey_issues[:3]) or "本期散点样本未发现问题"
        journey_items.append((name, body))
    if not rows:
        raise ValueError("journeys 未匹配到所选任务")
    deck.table_slide("业务旅程总览 / User Journey Overview", ["Journey", "任务数", "探测", "失败", "可用性"],
                     rows, "spec.journeys + agent_data.tasks", "旅程由配置映射，不根据任务名猜测。")
    deck.chart_slide("业务旅程可用性对比", _clean_chart(journey_charts), "column", "%", "journey weighted availability")
    deck.bullets_slide("发现问题 / Problems Found", journey_items, "issue index grouped by journey")
    _add_issues(deck, issues, spec)


def _portfolio(deck, m, issues):
    tasks = m.context["tasks"]
    grouped = defaultdict(list)
    for t in tasks:
        key = t.get("app_name") or t.get("app_id") or "未分组"
        if key == "未分组":
            key = "任务：" + str(t.get("name"))
        grouped[str(key)].append(t)
    rows, chart = [], {"categories": [], "series": [{"name": "可用性(%)", "values": []}]}
    for name, ts in grouped.items():
        total = sum(t["points"]["total"] for t in ts)
        succ = sum(t["points"]["succ"] for t in ts)
        av = succ / total * 100 if total else None
        rows.append([name, len(ts), int(total), int(total - succ), _fmt(av) + "%" if av is not None else "无数据"])
        chart["categories"].append(name[:18]); chart["series"][0]["values"].append(av)
    deck.table_slide("应用运行总览", ["应用/任务组", "任务数", "探测", "失败", "可用性"], rows,
                     "agent_data + task metadata", "缺少应用元数据时按任务分组并显式标注。")
    deck.chart_slide("应用横向可用性", _clean_chart(chart), "column", "%", "portfolio weighted availability")
    risks = [(i["title"], f"{i.get('task_name') or i.get('task_id')} · {i['count']} 次 · {i['status']}") for i in issues[:6]]
    deck.bullets_slide("关键风险清单", risks or [("本期未形成问题清单", "请结合散点样本覆盖状态判断。")], "issue index")
    deck.bullets_slide("行动建议", [("优先处理高频问题", "按问题索引排序，先处理影响探测最多的业务链路。"),
                                  ("补齐元数据", "完善应用、版本、旅程映射，下一期可直接做版本与旅程对比。"),
                                  ("跟踪修复状态", "将 issue_status 回填到报告规格，形成闭环。")], "portfolio recommendations")


def _dimension_comparison(deck, m, dimension):
    dims = (m.context.get("enrich") or {}).get("dimensions") or {}
    block = dims.get(dimension) or {}
    items = block.get("items") or []
    if not items:
        raise ValueError(f"当前 enrich.json 没有 {dimension} 维度指标；请先重新运行 enrich")
    rows = [[x.get("name"), int(num(x.get("total"))), _fmt(maybe_num(x.get("availability"))) + "%",
             _fmt(maybe_num(x.get("ut")), 1, " ms")] for x in items]
    deck.table_slide(f"维度对比：{dimension}", [dimension, "样本", "可用性", "平均耗时"], rows,
                     "enrich.dimensions." + dimension, "按散点样本聚合，覆盖状态见 manifest。")
    chart = {"categories": [str(x.get("name"))[:20] for x in items],
             "series": [{"name": "可用性(%)", "values": [x.get("availability") for x in items]}]}
    deck.chart_slide(f"{dimension} 可用性对比", _clean_chart(chart), "column", "%", "enrich.dimensions")


def _comparison(deck, m, issues, spec, compare_run, compare_task_ids):
    dimension = spec.get("dimension") or ""
    if dimension and not compare_run:
        _dimension_comparison(deck, m, dimension)
        return
    if not compare_run:
        raise ValueError("comparison 需要 --compare-run，或 spec.dimension=isp/hdModel/city/os")
    base = build_manifest(compare_run, compare_task_ids)
    metric_ids = ["task.availability", "step.key_availability", "performance.launch",
                  "performance.cpu", "performance.mem", "performance.flr", "network.error_rate"]
    higher = {"task.availability": True, "step.key_availability": True,
              "performance.launch": False, "performance.cpu": False, "performance.mem": False,
              "performance.flr": False, "network.error_rate": False}
    rows, av_chart = [], {"categories": ["本期", "基线"], "series": [{"name": "任务可用性(%)", "values": [m.value("task.availability"), base.value("task.availability")]}]}
    for mid in metric_ids:
        a, b = m.value(mid), base.value(mid)
        delta = a - b if None not in (a, b) else None
        rel = delta / abs(b) * 100 if delta is not None and b else None
        if a is None or b is None:
            verdict = "数据不全"
        elif abs(delta) < 1e-9:
            verdict = "持平"
        else:
            better = delta > 0 if higher[mid] else delta < 0
            verdict = "本期较优" if better else "基线较优"
        rows.append([m.metrics[mid]["label"], _fmt(a), _fmt(b), _fmt(delta), _fmt(rel) + "%" if rel is not None else "—", verdict])
    deck.table_slide("跨期/版本综合对比", ["指标", "本期", "基线", "绝对差", "相对差", "判定"], rows,
                     "current manifest vs baseline manifest", spec.get("label") or "同公式对比；样本量与窗口见两份 manifest。")
    deck.chart_slide("任务可用性：本期与基线", _clean_chart(av_chart), "column", "%", "task.availability")
    deck.bullets_slide("对比结论", [("对比窗口", f"本期 {_context_cycle(m)}；基线 {_context_cycle(base)}"),
                                  ("样本口径", "两侧均使用各自趋势报表加权值；不同节点/版本时需在外部说明。")], "two metric manifests")


def _competitor(deck, m, issues, run, spec):
    """主任务 + 多竞品：可用性、同名业务、性能、网络与稳定性。"""
    tasks = list(m.context["tasks"])
    if len(tasks) < 2:
        raise ValueError("competitor 至少需要主任务和一个竞品任务")
    main_id = spec.get("main_task_id") or tasks[0]["id"]
    tasks = [t for t in tasks if t["id"] == main_id] + [t for t in tasks if t["id"] != main_id]
    agent = load_data(os.path.join(run, "agent_data.json"))
    raw_tasks = {t.get("id"): t for t in agent.get("tasks") or []}
    stats = []
    for t in tasks:
        raw = raw_tasks.get(t["id"], {})
        buckets = raw.get("buckets") or []
        item = dict(t)
        for key in ("launch", "cpu", "mem", "flr"):
            item[key] = mean([maybe_num(b.get(key)) for b in buckets if b.get(key) is not None])
        nrows = []
        np = os.path.join(run, "data", f"trend_network_{t['id']}.json")
        if os.path.isfile(np):
            nrows = deep_get(load_data(np), "data.tableRow", []) or []
        item["nreq"] = sum(num(r.get("requestCount")) for r in nrows)
        item["nerr"] = sum(num(r.get("requestErrCount")) for r in nrows)
        item["nrate"] = item["nerr"] / item["nreq"] * 100 if item["nreq"] else None
        item["has_net_rows"] = bool(nrows)
        item["response"] = mean([maybe_num(r.get("responseTime")) for r in nrows if r.get("responseTime") is not None])
        erows = []
        ep = os.path.join(run, "data", f"trend_error_{t['id']}.json")
        if os.path.isfile(ep):
            erows = deep_get(load_data(ep), "data.tableRow", []) or []
        item["crash"] = sum(num(r.get("pointCrash")) for r in erows)
        item["anr"] = sum(num(r.get("pointAnr")) for r in erows)
        item["white"] = sum(num(r.get("pointWhite")) for r in erows)
        item["white_err"] = sum(num(r.get("whiteErrCount")) for r in erows)
        stats.append(item)
    main = stats[0]
    deck.table_slide("竞品对比口径与任务覆盖", ["角色", "任务", "平台", "探测", "成功", "失败", "可用性"],
                     [["主任务" if t["id"] == main_id else "竞品", t["name"], t.get("os") or "—",
                       int(t["points"]["total"]), int(t["points"]["succ"]), int(t["points"]["err"]),
                       _fmt(t.get("availability")) + "%" if t.get("availability") is not None else "无数据"] for t in stats],
                     "agent_data.tasks + task metadata",
                     "同一采集窗口、同一指标公式；无数据任务不以 0% 代替。微信任务以平台 WeChat 应用元数据为准。",
                     col_widths=[0.8, 2.4, 1, 1, 1, 1, 1.1])
    av_chart = {"categories": [t["name"].replace("-竞品", "") for t in stats],
                "series": [{"name": "可用性(%)", "values": [t.get("availability") for t in stats]}]}
    deck.chart_slide("四方任务可用性对比", _clean_chart(av_chart), "column", "%",
                     "任务级 sum(succ)/sum(total)", "主任务：" + str(main.get("name")))
    deck.table_slide("应用性能对比", ["任务", "启动 ms", "CPU %", "内存 MB", "丢帧率 %"],
                     [[t["name"], _fmt(t.get("launch"), 1), _fmt(t.get("cpu")), _fmt(t.get("mem"), 1), _fmt(t.get("flr"))] for t in stats],
                     "agent_data.tasks[].buckets；时间片算术均值", "耗时类指标越低越好；样本量见任务覆盖页。")
    launch_chart = {"categories": [t["name"].replace("-竞品", "") for t in stats],
                    "series": [{"name": "启动耗时(ms)", "values": [t.get("launch") for t in stats]}]}
    deck.chart_slide("启动耗时对比", _clean_chart(launch_chart), "column", "ms", "buckets.launch mean")

    steps = m.context["steps"]
    by_name = defaultdict(dict)
    for s in steps:
        if s.get("key"):
            by_name[str(s.get("name") or "").strip()][s.get("task_id")] = s
    common = [name for name, group in by_name.items() if all(t["id"] in group for t in stats)]
    common.sort(key=lambda name: -max(num(by_name[name][t["id"]].get("ut_avg")) for t in stats))
    business_rows = []
    for name in common[:24]:
        group = by_name[name]
        business_rows.append([name] + [_fmt(maybe_num(group[t["id"]].get("ut_avg")), 0) for t in stats])
    if business_rows:
        deck.table_slide("同名业务耗时对比（ms）", ["业务"] + [t["name"].replace("-竞品", "") for t in stats],
                         business_rows, "agent_data.steps；四任务同名关键业务交集",
                         "只比较同名业务；业务路径或脚本判定不同需在交付说明中另注。", page_size=10)
        top = common[:6]
        spec_chart = {"categories": top, "series": []}
        for t in stats:
            spec_chart["series"].append({"name": t["name"].replace("-竞品", ""),
                                         "values": [maybe_num(by_name[n][t["id"]].get("ut_avg")) for n in top]})
        deck.chart_slide("重点业务耗时四方对比", _clean_chart(spec_chart), "column", "ms",
                         "agent_data.steps.ut_avg", "按四任务最大平均耗时选取前 6 个同名业务。")
    else:
        deck.status_slide("同名业务耗时对比", NO_SAMPLE, "四任务没有可比较的同名关键业务；未按名称相似度强行匹配。")

    deck.table_slide("网络指标对比", ["任务", "请求数", "错误数", "错误率", "响应 ms"],
                     [[t["name"], int(t["nreq"]), int(t["nerr"]),
                       (_fmt(t.get("nrate"), 3) + "%" if t.get("nrate") is not None else
                        ("无请求" if t.get("has_net_rows") else "未采集")),
                       _fmt(t.get("response"), 1)] for t in stats],
                     "data/trend_network_*.json", "无请求 ≠ 未采集；未采集 ≠ 无错误。请求数为 0 时不计算错误率。")
    deck.table_slide("稳定性对比", ["任务", "崩溃", "卡顿", "白屏监测点", "白屏错误"],
                     [[t["name"], int(t["crash"]), int(t["anr"]), int(t["white"]), int(t["white_err"])] for t in stats],
                     "data/trend_error_*.json", "pointWhite 表示有白屏监测的探测点，不等于发生白屏错误；错误看 whiteErrCount。")
    _add_issues(deck, issues, spec, limit=4)
    valid_av = [(t.get("availability"), t["name"]) for t in stats if t.get("availability") is not None]
    if valid_av:
        best_value = max(v for v, _ in valid_av)
        av_leaders = "、".join(n for v, n in valid_av if abs(v - best_value) < 0.0001)
    else:
        best_value, av_leaders = None, "无可用数据"
    valid_launch = [(t.get("launch"), t["name"]) for t in stats if t.get("launch") is not None]
    if valid_launch:
        best_launch_value = min(v for v, _ in valid_launch)
        launch_leaders = "、".join(n for v, n in valid_launch if abs(v - best_launch_value) < 0.01)
    else:
        launch_leaders = "无可用数据"
    gaps = []
    for name in common:
        group = by_name[name]
        main_ut = maybe_num(group.get(main_id, {}).get("ut_avg"))
        competitor_ut = mean([maybe_num(group[t["id"]].get("ut_avg")) for t in stats if t["id"] != main_id])
        if main_ut is not None and competitor_ut is not None:
            gaps.append((main_ut - competitor_ut, name, main_ut, competitor_ut))
    gaps.sort(reverse=True)
    conclusions = [("可用性领先方（并列不拆开）",
                    f"{av_leaders}" + (f"，均为 {best_value:.2f}%" if best_value is not None else "")
                    + f"；主任务为 {_fmt(main.get('availability'))}%。"),
                   ("启动性能领先方", f"{launch_leaders}；主任务启动 {_fmt(main.get('launch'), 1)} ms。"),
                   ("对比范围", f"{len(common)} 个四方同名关键业务进入耗时对比；其余业务不强行外推。")]
    if gaps:
        delta, name, main_ut, competitor_ut = gaps[0]
        conclusions.append(("主任务最大业务差距",
                            f"{name}：主任务 {main_ut:.0f} ms，三家竞品均值 {competitor_ut:.0f} ms，差值 {delta:+.0f} ms。"))
    if issues:
        conclusions.append(("问题复盘", f"{issues[0]['title']}，问题清单 {issues[0]['count']} 个样本；见证据页与样本链接。"))
    if num(main["points"]["err"]) == 0:
        conclusions.append(("行动建议", "主任务本期 0 失败；优先复核与竞品耗时差距大的同名业务，不把其他竞品的失败归因到主任务。"))
    else:
        conclusions.append(("行动建议", "优先复核主任务失败集中步骤及与竞品差距大的同名业务，结合样本链接定位。"))
    deck.bullets_slide("竞品对比结论", conclusions[:6], "competitor metrics + issue index")
    return {"availability": av_chart, "launch": launch_chart}


def _score(deck, m, spec):
    cfg = spec.get("scoring") or {}
    entries = cfg.get("metrics") or []
    if not entries:
        raise ValueError("score 需要 spec.scoring.metrics：id/weight/min/max/higher_better")
    weighted, weight_sum, rows, labels, values = 0.0, 0.0, [], [], []
    for e in entries:
        mid = e.get("id")
        if mid not in m.metrics:
            raise ValueError("评分指标不存在：" + str(mid))
        value = m.value(mid)
        weight = num(e.get("weight"), 1.0)
        lo, hi = maybe_num(e.get("min")), maybe_num(e.get("max"))
        if value is None or lo is None or hi is None or hi == lo:
            rows.append([m.metrics[mid]["label"], _fmt(value), weight, "—", "缺值或区间无效"])
            continue
        norm = (value - lo) / (hi - lo) if e.get("higher_better", True) else (hi - value) / (hi - lo)
        norm = max(0.0, min(1.0, norm)) * 100
        weighted += norm * weight; weight_sum += weight
        rows.append([m.metrics[mid]["label"], _fmt(value), weight, _fmt(norm), m.metrics[mid]["source"]])
        labels.append(m.metrics[mid]["label"]); values.append(norm)
    if not weight_sum:
        raise ValueError("评分没有有效指标，拒绝生成虚构总分")
    score = weighted / weight_sum
    m.register("score.total", "综合评分", round(score, 4), "分", "spec.scoring + metric manifest",
               "sum(normalized*weight)/sum(valid_weight)", extra={"formula": cfg.get("formula") or "min-max 归一化"})
    deck.kpi_slide(f"综合评分：{score:.1f} 分", [{"label": "综合评分", "value": f"{score:.1f}",
        "sub": f"有效权重 {weight_sum:.2f}"}], [("评分公式", cfg.get("formula") or "各指标按指定 min/max 归一化后加权；缺失权重不计入分母。")], "score.total")
    deck.table_slide("评分明细与审计", ["指标", "原值", "权重", "归一分", "来源/说明"], rows,
                     "spec.scoring", "权重和区间来自用户配置，不由模型生成。")
    deck.chart_slide("指标归一化得分", {"categories": labels, "series": [{"name": "得分", "values": values}]},
                     "column", "分", "score normalized metrics")


def _pc_app(deck, external):
    for section in external["sections"]:
        deck.section("", section["name"], section.get("kind", ""))
        metrics = section.get("metrics") or []
        if metrics:
            deck.kpi_slide(section["name"] + " · 核心指标", [
                {"label": x.get("label"), "value": x.get("value", "—"),
                 "sub": x.get("unit") or x.get("source") or ""} for x in metrics[:4]], source="pc-web external json")
        for ch in section.get("charts") or []:
            deck.chart_slide(section["name"] + " · " + str(ch.get("title") or "图表"), ch,
                             ch.get("kind") or "column", ch.get("unit") or "", "pc-web external json", ch.get("note") or "")
        for tb in section.get("tables") or []:
            deck.table_slide(section["name"] + " · " + str(tb.get("title") or "明细"),
                             tb["headers"], tb["rows"], "pc-web external json", tb.get("note") or "")
        for issue in section.get("issues") or []:
            deck.evidence_slide(section["name"] + " · 问题详情", issue, issue.get("image_path") or "", "pc-web external issues")


def build_native_report(run="", form="availability", task_ids=None, title="", out="",
                        spec=None, theme=None, compare_run="", compare_task_ids=None,
                        external_data=None):
    spec = spec or {}
    if form not in FORMS:
        raise ValueError("未知报告形态：" + form)
    if form == "pc-app":
        external = normalize_pc_web(external_data if isinstance(external_data, dict) else load_data(external_data))
        title = title or external.get("title")
        m = MetricManifest()
        m.context = {"window": external.get("window") or {}, "provider": external["provider"]}
        issues = []
    else:
        m = build_manifest(run, task_ids)
        issues = build_issues(run, m.context.get("failure_analysis"))
        external = None
    title = title or spec.get("title") or "听云拨测报告"
    org = spec.get("org") or "北京基调听云网络股份有限公司"
    cycle = spec.get("cycle") or _context_cycle(m)
    deck = NativeDeck(theme=theme, title=title, org=org, cycle=cycle)
    deck.cover(title, spec.get("subtitle") or {"availability": "可用性监测报告", "alarm": "告警驱动月报",
               "journey": "业务旅程月报 / User Journey Report", "portfolio": "多应用运行态势报告",
               "comparison": "跨期与多维对比分析", "competitor": "主任务与多竞品对比分析",
               "score": "综合评分与明细审计",
               "pc-app": "PC + App 综合拨测"}.get(form, ""))
    if form == "availability":
        _availability(deck, m, issues)
        charts = {"availability_trend": m.context["series"]["availability_trend"],
                  "tasks": _task_chart(m.context["tasks"])}
    elif form == "alarm":
        _alarm(deck, m, issues, run)
        charts = {"alarm_trend": _alert_chart(run, m.context["alarms"])}
    elif form == "journey":
        _journey(deck, m, issues, spec)
        charts = {}
    elif form == "portfolio":
        _portfolio(deck, m, issues)
        charts = {}
    elif form == "comparison":
        _comparison(deck, m, issues, spec, compare_run, compare_task_ids or [])
        charts = {}
    elif form == "competitor":
        from .competitor import build_competitor_report
        result = build_competitor_report(run, task_ids or spec.get("task_ids") or [], title, out,
                                         spec=spec, theme=theme)
        return result
    elif form == "score":
        _score(deck, m, spec)
        charts = {"score": {"categories": [], "series": []}}
    else:
        _pc_app(deck, external)
        charts = {}
    binding = _binding_data(m, charts, issues, {"title": title, "cycle": cycle, "form": form})
    if external:
        binding["external"] = external
    return _finish(deck, m, out, binding, run)
