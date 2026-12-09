#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Studio 扩展离线自检：契约、绑定、原生组件、全形态与失败分支。"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from PIL import Image

from studio.binding import bind_template
from studio.builder import build_native_report
from studio.contract import build_manifest, TRUNCATED, NOT_COLLECTED
from studio.evidence import build_issues
from studio.providers import normalize_pc_web
from studio.themes import extract_theme
from studio.validate import validate_pptx

RESULTS = []


def check(name, fn):
    try:
        detail = fn()
        RESULTS.append((name, True, detail or ""))
        print("[PASS]", name, "—", detail or "ok")
    except Exception as exc:
        RESULTS.append((name, False, str(exc)))
        print("[FAIL]", name, "—", exc)


def make_run(root):
    run = os.path.join(root, "run")
    os.makedirs(os.path.join(run, "data"), exist_ok=True)
    tasks = []
    for tid, succ, err, timeout in ((1, 9, 1, 1), (2, 10, 10, 8)):
        total = succ + err
        tasks.append({"id": tid, "name": f"任务{tid}", "os": "iOS",
                      "points": {"total": total, "succ": succ, "err": err, "timeout": timeout},
                      "availability": {"weighted": succ / total * 100, "avg": succ / total * 100, "min": 50},
                      "step_count": 2,
                      "buckets": [
                          {"period": "12-01 00:00 ～ 12-01 08:00", "availability": succ / total * 100,
                           "total": total / 2, "succ": succ / 2, "err": err / 2,
                           "launch": 800, "cpu": 10, "mem": 200, "flr": 2},
                          {"period": "12-02 00:00 ～ 12-02 08:00", "availability": succ / total * 100,
                           "total": total / 2, "succ": succ / 2, "err": err / 2,
                           "launch": 900, "cpu": 12, "mem": 220, "flr": 3}]})
    steps = []
    for tid in (1, 2):
        t = tasks[tid - 1]
        p = t["points"]["total"]
        av = t["availability"]["weighted"]
        steps += [{"task_id": tid, "no": 1, "name": "首页", "key": True, "points": p,
                   "availability": av, "ut_avg": 500 + tid * 10, "ut_max": 900, "err_rate": 100 - av},
                  {"task_id": tid, "no": 2, "name": "返回", "key": False, "points": p,
                   "availability": 100, "ut_avg": 100, "ut_max": 120, "err_rate": 0}]
    uid = "A" * 64
    failure = {"total_failed": 6, "types": [{
        "type": "超时", "count": 6, "root_cause": "等待预期元素超时",
        "samples": [{"uid": uid, "st": 1796055028532, "time": "2026-12-01 00:10:28",
                     "task_id": 1, "sample_url": "https://example.invalid/sample"}],
        "representatives": [{"uid": uid, "st": 1796055028532, "task_id": 1, "task_name": "任务1",
                             "app_version": "1.0", "failed_steps": [{"index": 0, "name": "首页"}],
                             "network_errors": [], "sample_url": "https://example.invalid/sample"}]}]}
    agent = {"range": {"begin": "2026-12-01", "end": "2026-12-07"}, "tasks": tasks,
             "steps": steps, "samples": [], "failure_analysis": failure,
             "alarms": [{"alarmId": 1, "name": "示例告警", "category": "内部告警", "count": 2,
                         "first": "2026-12-01 01:00", "last": "2026-12-02 01:00", "durAvg": 5,
                         "byMonth": {"12": 2}}]}
    json.dump(agent, open(os.path.join(run, "agent_data.json"), "w"), ensure_ascii=False)
    defs = []
    for tid in (1, 2):
        defs.append({"id": tid, "name": f"任务{tid}", "appID": 1, "appName": "示例App",
                     "appOsType": 1, "appBundleVer": "1.0",
                     "steps": [{"stepIndex": 0, "name": "首页", "keyStep": True, "text": "keyStep:true"},
                               {"stepIndex": 1, "name": "返回", "keyStep": False, "text": "keyStep:false"}]})
    json.dump(defs, open(os.path.join(run, "data", "tasks.json"), "w"), ensure_ascii=False)
    row = {"requestCount": 100, "requestErrCount": 2, "dnsTime": 10, "connectTime": 20,
           "sslTime": 5, "firstPacketTime": 30, "responseTime": 50}
    json.dump({"data": {"tableRow": [row]}}, open(os.path.join(run, "data", "trend_network_1.json"), "w"))
    enrich = {"sample_coverage": [{"task_id": 1, "expected": 10, "observed": 10, "status": "OK_WITH_DATA"},
                                  {"task_id": 2, "expected": 20, "observed": 10, "status": "TRUNCATED"}],
              "dimensions": {"isp": {"items": [{"name": "中国移动", "total": 15, "availability": 80, "ut": 500},
                                               {"name": "中国电信", "total": 15, "availability": 90, "ut": 450}]}}}
    json.dump(enrich, open(os.path.join(run, "enrich.json"), "w"), ensure_ascii=False)
    evdir = os.path.join(run, "evidence", "AAAAAAAA")
    os.makedirs(evdir, exist_ok=True)
    Image.new("RGB", (120, 240), "#EEEEEE").save(os.path.join(evdir, "screenshot_1.jpg"))
    json.dump({"analysis": {}}, open(os.path.join(evdir, "evidence.json"), "w"))
    return run


def spec():
    return {"main_task_id": 1,
            "journeys": [{"name": "登录旅程", "name_en": "Login", "task_ids": [1]},
                         {"name": "交易旅程", "name_en": "Transaction", "task_ids": [2]}],
            "scoring": {"metrics": [
                {"id": "task.availability", "weight": 0.6, "higher_better": True, "min": 0, "max": 100},
                {"id": "performance.launch", "weight": 0.4, "higher_better": False, "min": 0, "max": 2000}]}}


def main():
    tmp = tempfile.mkdtemp(prefix="tingyun_studio_test_")
    run = make_run(tmp)
    built = {}

    def t_manifest():
        m = build_manifest(run, [1, 2])
        assert m.value("task.total") == 30
        assert abs(m.value("task.availability") - 19 / 30 * 100) < 0.001
        assert m.value("step.key_count") == 2
        assert m.metrics["failure.analysis_count"]["status"] == TRUNCATED
        assert m.metrics["sample.scatter_coverage"]["status"] == TRUNCATED
        return "22+ 指标；失败与散点截断均显式标记"
    check("指标契约与样本覆盖", t_manifest)

    def t_availability():
        out = os.path.join(tmp, "availability.pptx")
        built["availability"] = build_native_report(run, "availability", [1, 2], "自检可用性", out, spec())
        v = validate_pptx(out)
        assert v["passed"], v["issues"]
        assert v["counts"].get("charts", 0) >= 2 and v["counts"].get("tables", 0) >= 2
        assert v["embedded_workbooks"]
        return f"{v['slides']}页 / 原生图表{v['counts']['charts']} / 表格{v['counts']['tables']}"
    check("原生可用性报告", t_availability)

    def t_forms():
        counts = {}
        for form in ("alarm", "journey", "portfolio", "competitor", "score"):
            out = os.path.join(tmp, form + ".pptx")
            built[form] = build_native_report(run, form, [1, 2], form, out, spec())
            v = validate_pptx(out)
            assert v["passed"], (form, v["issues"])
            counts[form] = v["slides"]
        return json.dumps(counts)
    check("告警/旅程/多应用/评分", t_forms)

    def t_comparisons():
        out = os.path.join(tmp, "comparison.pptx")
        build_native_report(run, "comparison", [1], "跨任务对比", out, {}, compare_run=run, compare_task_ids=[2])
        assert validate_pptx(out)["passed"]
        out2 = os.path.join(tmp, "dimension.pptx")
        build_native_report(run, "comparison", [1, 2], "运营商对比", out2, {"dimension": "isp"})
        assert validate_pptx(out2)["passed"]
        return "基线对比 + 运营商维度对比"
    check("跨期/版本基线与维度比较", t_comparisons)

    def t_pc_app():
        data = {"sections": [{"name": "PC", "metrics": [{"label": "可用性", "value": "99.9%"}],
                              "charts": [{"categories": ["A", "B"], "series": [{"name": "s", "values": [1, 2]}]}],
                              "tables": [{"headers": ["指标", "值"], "rows": [["A", 1]]}], "issues": []}]}
        out = os.path.join(tmp, "pc_app.pptx")
        build_native_report(form="pc-app", title="PC+App", out=out, external_data=data)
        assert validate_pptx(out)["passed"]
        try:
            normalize_pc_web({"sections": []})
            raise AssertionError("空 sections 应失败")
        except ValueError:
            pass
        return "独立外部 JSON provider + 格式错误阻断"
    check("PC/Web 外部数据适配", t_pc_app)

    def t_competitor_ranking():
        from studio.competitor import rank_map
        from pptx import Presentation
        # 耗时越低越好：第 1 名得满分
        assert rank_map([100, 200, 300, 400], True) == {0: 1, 1: 2, 2: 3, 3: 4}
        # 可用性越高越好：最高值排第 1
        assert rank_map([100, 86.41, 100, 100], False)[0] == 1
        out = os.path.join(tmp, "competitor.pptx")
        result = build_native_report(run, "competitor", [1, 2], "自检竞品", out, spec())
        v = validate_pptx(out)
        assert v["passed"], v["issues"]
        ppt = Presentation(out)
        all_text = []
        for slide in ppt.slides:
            for sh in slide.shapes:
                if sh.has_table:
                    all_text.append(" ".join(c.text for r in sh.table.rows for c in r.cells))
                elif sh.has_text_frame:
                    all_text.append(sh.text)
        joined = " ".join(all_text)
        assert "排名" in joined and "综合评分" in joined and "测评情况说明" in joined
        return f"{v['slides']}页 / 排名+评分+测评结构"
    check("竞品测评结构与排名", t_competitor_ranking)

    def t_binding():
        base = built["availability"]
        data = json.load(open(base["binding_data"], encoding="utf-8"))
        data["metrics"]["task.availability"]["value"] = 88.88
        data["charts"]["availability_trend"] = {"categories": ["D1", "D2"],
                                                "series": [{"name": "可用性(%)", "values": [88.88, 77.77]}]}
        data_path = os.path.join(tmp, "bind_data.json")
        json.dump(data, open(data_path, "w"), ensure_ascii=False)
        slots = {"slots": [
            {"id": "txt", "type": "text", "slide": 2, "shape": "kpi_availability",
             "value": "metrics.task.availability.value", "format": "percent"},
            {"id": "tbl", "type": "table", "slide": 3, "shape": "native-table",
             "cells": [{"row": 2, "col": 6, "value": "metrics.task.availability.value", "format": "percent"}]},
            {"id": "cht", "type": "chart", "slide": 4, "shape": "native-chart",
             "data": "charts.availability_trend"}]}
        spec_path = os.path.join(tmp, "slots.json")
        json.dump(slots, open(spec_path, "w"), ensure_ascii=False)
        dry = bind_template(base["pptx"], spec_path, data_path, dry_run=True)
        assert dry["error_count"] == 0 and not dry["output"]
        out = os.path.join(tmp, "bound.pptx")
        report_path = os.path.join(tmp, "binding.json")
        bind_template(base["pptx"], spec_path, data_path, out=out, report_path=report_path)
        v = validate_pptx(out, report_path)
        assert v["passed"] and len(v["binding_checks"]) == 3, v["binding_checks"]
        assert all(w["numeric_cells"] > 0 for w in v["embedded_workbooks"])
        return "dry-run + 文本/表格/图表/工作簿一致性"
    check("语义模板绑定", t_binding)

    def t_binding_failure():
        base = built["availability"]
        data = json.load(open(base["binding_data"], encoding="utf-8"))
        bad = {"slots": [{"id": "bad", "type": "text", "slide": 2, "shape": "NOT_EXIST",
                          "value": "metrics.task.availability.value"}]}
        try:
            bind_template(base["pptx"], bad, data, dry_run=True)
            raise AssertionError("缺槽位必须阻断")
        except RuntimeError:
            return "缺失形状阻断，不写输出"
    check("绑定失败分支", t_binding_failure)

    def t_theme():
        lib = os.path.join(tmp, "themes")
        p1 = extract_theme(built["availability"]["pptx"], lib, "fixture", "1")
        extract_theme(built["availability"]["pptx"], lib, "fixture", "1")
        index = json.load(open(os.path.join(lib, "index.json"), encoding="utf-8"))
        assert len(index["themes"]) == 1
        out = os.path.join(tmp, "theme.pptx")
        theme = json.load(open(p1, encoding="utf-8"))
        build_native_report(run, "availability", [1], "主题复用", out, theme=theme)
        assert validate_pptx(out)["passed"]
        return "重复模板去重 + 主题复用"
    check("主题资产库", t_theme)

    def t_evidence():
        agent = json.load(open(os.path.join(run, "agent_data.json"), encoding="utf-8"))
        issues = build_issues(run, agent["failure_analysis"])
        assert len(issues) == 1 and issues[0]["count"] == 1
        assert issues[0]["evidence"] and all(x["sha256"] for x in issues[0]["evidence"])
        return "问题索引 + 证据 hash"
    check("问题与证据清单", t_evidence)

    def t_score_failure():
        try:
            build_native_report(run, "score", [1], "bad", os.path.join(tmp, "bad.pptx"), {"scoring": {"metrics": []}})
            raise AssertionError("无评分配置必须阻断")
        except ValueError:
            return "无权重/区间配置时拒绝评分"
    check("评分失败分支", t_score_failure)

    ok = sum(1 for _, passed, _ in RESULTS if passed)
    print("=" * 50)
    print(f"Studio 结果：{ok}/{len(RESULTS)} 通过")
    if ok != len(RESULTS):
        for name, passed, detail in RESULTS:
            if not passed:
                print(" -", name, detail)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
