# -*- coding: utf-8 -*-
"""指标契约、空状态与样本覆盖：报告数字的唯一来源。"""
import os
import re
from collections import defaultdict

from .common import deep_get, load_data, mean, maybe_num, num, save_json

OK = "OK_WITH_DATA"
TRUE_ZERO = "TRUE_ZERO"
NO_SAMPLE = "NO_SAMPLE"
NOT_COLLECTED = "NOT_COLLECTED"
TRUNCATED = "TRUNCATED"
NO_PERMISSION = "NO_PERMISSION"
API_ERROR = "API_ERROR"
UNKNOWN = "UNKNOWN"
STATUSES = {OK, TRUE_ZERO, NO_SAMPLE, NOT_COLLECTED, TRUNCATED,
            NO_PERMISSION, API_ERROR, UNKNOWN}


def points(task):
    p = task.get("points") or {}
    return {
        "total": num(p.get("total", task.get("pointTotal"))),
        "succ": num(p.get("succ", task.get("pointSucc"))),
        "err": num(p.get("err", task.get("pointErr"))),
        "timeout": num(p.get("timeout", task.get("pointTimeout"))),
    }


def availability(task):
    a = task.get("availability") or {}
    p = points(task)
    if p["total"] > 0:
        return p["succ"] / p["total"] * 100
    return maybe_num(a.get("weighted", task.get("availabilityWeighted")))


def task_app_id(task):
    return task.get("app_id", task.get("appId", task.get("appID", task.get("app_id") or "未分组")))


class MetricManifest:
    def __init__(self, run="", task_ids=None):
        self.run = os.path.abspath(run) if run else ""
        self.task_ids = task_ids or []
        self.metrics = {}
        self.issues = []
        self.context = {}

    def register(self, metric_id, label, value, unit="", source="", aggregation="",
                 status=None, coverage=None, extra=None):
        if status is None:
            status = OK if value is not None else UNKNOWN
        if status not in STATUSES:
            raise ValueError("未知状态: " + status)
        if status == OK and value == 0:
            status = TRUE_ZERO
        item = {
            "id": metric_id, "label": label, "value": value, "unit": unit,
            "status": status, "source": source, "aggregation": aggregation,
            "window": self.context.get("window", {}),
            "task_ids": self.task_ids,
            "coverage": coverage or {},
        }
        if extra:
            item.update(extra)
        self.metrics[metric_id] = item
        return item

    def value(self, metric_id, default=None):
        item = self.metrics.get(metric_id) or {}
        return item.get("value", default)

    def get(self, metric_id):
        return self.metrics.get(metric_id, {"value": None, "status": UNKNOWN})

    def validate(self):
        self.issues = []
        total = self.value("task.total")
        succ = self.value("task.succ")
        err = self.value("task.err")
        if None not in (total, succ, err) and abs(total - succ - err) > 0.01:
            self.issues.append({"level": "error", "code": "POINTS_NOT_CLOSED",
                                "message": f"探测总数不闭合：{total} != {succ}+{err}"})
        fa = self.get("failure.analysis_count")
        if fa.get("status") == TRUNCATED:
            self.issues.append({"level": "warning", "code": "FAILURE_SAMPLE_TRUNCATED",
                                "message": "失败分析基于散点抽样，主口径使用趋势报表"})
        for mid, item in self.metrics.items():
            if item["status"] in {NO_PERMISSION, API_ERROR, UNKNOWN}:
                self.issues.append({"level": "warning", "code": item["status"],
                                    "message": f"{mid}: {item['status']}"})
        key_count = self.metrics.get("step.key_count") or {}
        if key_count.get("definition_source") == "inferred_non_navigation":
            self.issues.append({"level": "warning", "code": "KEY_STEP_INFERRED",
                                "message": "关键业务由非导航步骤推断，未获平台 keyStep 元数据确认"})
        return self.issues

    def to_dict(self):
        self.validate()
        return {
            "schema_version": "studio.metric-manifest.v1",
            "run": self.run, "task_ids": self.task_ids,
            "context": self.context, "metrics": self.metrics,
            "issues": self.issues,
        }

    def save(self, path):
        return save_json(self.to_dict(), path)


def _load_optional(run, name, default=None):
    path = os.path.join(run, name)
    if not os.path.isfile(path):
        return default
    try:
        return load_data(path)
    except Exception:
        return default


def _daily_series(tasks):
    grouped = defaultdict(lambda: {"total": 0.0, "succ": 0.0, "err": 0.0})
    for task in tasks:
        for b in task.get("buckets") or []:
            period = str(b.get("period") or "")
            day = period[:5] if len(period) >= 5 else period[:10] or "未知"
            p = {
                "total": num(b.get("total", b.get("pointTotal"))),
                "succ": num(b.get("succ", b.get("pointSucc"))),
                "err": num(b.get("err", b.get("pointErr"))),
            }
            for k in p:
                grouped[day][k] += p[k]
    categories, values = [], []
    for day in sorted(grouped):
        p = grouped[day]
        categories.append(day)
        values.append(round(p["succ"] / p["total"] * 100, 2) if p["total"] else None)
    return {"categories": categories,
            "series": [{"name": "可用性(%)", "values": values}]}


def _network_metrics(run, tasks):
    rows = []
    for task in tasks:
        path = os.path.join(run, "data", f"trend_network_{task['id']}.json")
        if not os.path.isfile(path):
            continue
        try:
            raw = load_data(path)
            rows += list(deep_get(raw, "data.tableRow", []) or [])
        except Exception:
            continue
    return rows


def build_manifest(run, task_ids=None):
    run = os.path.abspath(run)
    agent = load_data(os.path.join(run, "agent_data.json"))
    all_tasks = agent.get("tasks") or []
    ids = set(task_ids or [t.get("id") for t in all_tasks])
    tasks = [t for t in all_tasks if t.get("id") in ids]
    task_meta = {t.get("id"): t for t in (_load_optional(run, "data/tasks.json", []) or [])}
    m = MetricManifest(run, sorted(ids))
    m.context = {"window": agent.get("range") or {},
                 "app": agent.get("app") or "", "generated_at": agent.get("generated_at", "")}
    totals = {k: sum(points(t)[k] for t in tasks) for k in ("total", "succ", "err", "timeout")}
    status = OK if totals["total"] else NO_SAMPLE
    for key, label in (("total", "探测次数"), ("succ", "成功次数"),
                       ("err", "失败次数"), ("timeout", "超时次数")):
        m.register("task." + key, label, totals[key] if status == OK else None, "次",
                   "agent_data.tasks[].points", "sum", status=status)
    av = totals["succ"] / totals["total"] * 100 if totals["total"] else None
    m.register("task.availability", "任务可用性", round(av, 4) if av is not None else None, "%",
               "agent_data.tasks[].points", "sum(succ)/sum(total)*100", status=status)

    steps = [dict(s) for s in agent.get("steps") or [] if s.get("task_id") in ids]
    key_source = "agent_data"
    for task in tasks:
        meta_steps = (task_meta.get(task.get("id"), {}).get("steps") or [])
        by_index = {}
        for st in meta_steps:
            try:
                idx = int(st.get("stepIndex"))
            except (TypeError, ValueError):
                continue
            explicit = bool(st.get("keyStep")) or bool(re.search(r"keyStep\s*:\s*true", st.get("text") or ""))
            by_index[idx] = explicit
        if by_index:
            for s in steps:
                if s.get("task_id") == task.get("id") and int(s.get("no") or 0) - 1 in by_index:
                    s["key"] = by_index[int(s.get("no") or 0) - 1]
                    s["key_source"] = "task_definition"
            if any(by_index.values()):
                key_source = "task_definition"
    if not any(s.get("key") for s in steps) and steps:
        # 兼容旧报告：无 keyStep 元数据时推断非导航步骤，但必须留下审计警告。
        nav = {"返回", "滑动", "选择", "进入app", "返回首页"}
        for s in steps:
            s["key"] = s.get("name") not in nav
            s["key_source"] = "inferred_non_navigation"
        key_source = "inferred_non_navigation"
    key_steps = [s for s in steps if s.get("key")]
    key_total = sum(num(s.get("points")) for s in key_steps)
    key_err = sum(num(s.get("err_rate")) / 100 * num(s.get("points")) for s in key_steps)
    key_av = (1 - key_err / key_total) * 100 if key_total else None
    m.register("step.key_availability", "关键业务可用性",
               round(key_av, 4) if key_av is not None else None, "%",
               "agent_data.steps", "1-sum(err_rate*points)/sum(points)",
               status=OK if key_total else NO_SAMPLE,
               coverage={"expected": len(key_steps), "observed": sum(1 for s in key_steps if num(s.get("points")) > 0)})
    m.register("step.key_count", "关键业务项数", len(key_steps), "项",
               "agent_data.steps + data/tasks.json", "count(key=true)", status=OK if key_steps else NOT_COLLECTED,
               extra={"definition_source": key_source})

    buckets = [b for t in tasks for b in t.get("buckets") or []]
    for key, label, unit in (("launch", "启动耗时", "ms"), ("cpu", "CPU占用", "%"),
                             ("mem", "内存占用", "MB"), ("flr", "丢帧率", "%")):
        val = mean([maybe_num(b.get(key)) for b in buckets if b.get(key) is not None])
        m.register("performance." + key, label, round(val, 4) if val is not None else None, unit,
                   "agent_data.tasks[].buckets", "arithmetic_mean(bucket)",
                   status=OK if val is not None else NOT_COLLECTED)

    netrows = _network_metrics(run, tasks)
    nreq = sum(num(r.get("requestCount")) for r in netrows)
    nerr = sum(num(r.get("requestErrCount")) for r in netrows)
    m.register("network.requests", "网络请求数", nreq if netrows else None, "次",
               "data/trend_network_*.json", "sum(requestCount)",
               status=OK if netrows else NOT_COLLECTED)
    m.register("network.errors", "网络错误数", nerr if netrows else None, "次",
               "data/trend_network_*.json", "sum(requestErrCount)",
               status=OK if netrows else NOT_COLLECTED)
    m.register("network.error_rate", "请求错误率", nerr / nreq * 100 if nreq else (0 if netrows else None), "%",
               "data/trend_network_*.json", "sum(errors)/sum(requests)*100",
               status=OK if nreq else (TRUE_ZERO if netrows else NOT_COLLECTED))
    for key, label in (("dnsTime", "DNS解析"), ("connectTime", "TCP建连"),
                       ("sslTime", "SSL握手"), ("firstPacketTime", "首包时间"),
                       ("responseTime", "响应时间")):
        val = mean([maybe_num(r.get(key)) for r in netrows if r.get(key) is not None])
        m.register("network." + key, label, round(val, 4) if val is not None else None, "ms",
                   "data/trend_network_*.json", "arithmetic_mean",
                   status=OK if val is not None else NOT_COLLECTED)

    fa = agent.get("failure_analysis") or _load_optional(run, "failure_analysis.json", {}) or {}
    fa_count = num(fa.get("total_failed"))
    if not fa_count:
        fa_count = sum(num(t.get("count")) for t in fa.get("types") or [])
    fa_status = OK
    if not fa:
        fa_status = NOT_COLLECTED
    elif totals["err"] and fa_count < totals["err"]:
        fa_status = TRUNCATED
    m.register("failure.analysis_count", "失败分析样本数", fa_count if fa else None, "次",
               "failure_analysis.json", "sum(types.count)", status=fa_status,
               coverage={"expected": totals["err"], "observed": fa_count,
                         "ratio": round(fa_count / totals["err"], 4) if totals["err"] else None})

    enrich = _load_optional(run, "enrich.json", {}) or {}
    sample_cov = enrich.get("sample_coverage") or []
    if sample_cov:
        expected = sum(num(x.get("expected")) for x in sample_cov)
        observed = sum(num(x.get("observed")) for x in sample_cov)
        cov_status = TRUNCATED if any(x.get("status") == TRUNCATED for x in sample_cov) else OK
        m.register("sample.scatter_coverage", "散点样本覆盖率",
                   round(observed / expected * 100, 4) if expected else None, "%",
                   "enrich.sample_coverage", "sum(observed)/sum(expected)*100", status=cov_status,
                   coverage={"expected": expected, "observed": observed, "by_task": sample_cov})

    alarms = agent.get("alarms") or []
    alarm_count = sum(num(a.get("count")) for a in alarms)
    m.register("alarm.trigger_count", "告警触发次数", alarm_count, "次",
               "agent_data.alarms", "sum(count)", status=OK)
    m.register("alarm.config_count", "告警配置数", len(alarms), "条",
               "agent_data.alarms", "count", status=OK)

    m.context["series"] = {"availability_trend": _daily_series(tasks)}
    context_tasks = []
    for t in tasks:
        meta = task_meta.get(t.get("id"), {})
        merged = {**meta, **t}
        context_tasks.append({
            "id": t.get("id"), "name": t.get("name"), "os": t.get("os") or t.get("osName"),
            "app_id": task_app_id(merged),
            "app_name": merged.get("appName") or merged.get("app_name") or "",
            "version": merged.get("appBundleVer") or merged.get("appVersion") or "",
            "points": points(t), "availability": availability(t),
        })
    m.context["tasks"] = context_tasks
    m.context["steps"] = steps
    m.context["alarms"] = alarms
    m.context["failure_analysis"] = fa
    m.context["agent_samples"] = agent.get("samples") or []
    m.context["enrich"] = enrich
    return m
