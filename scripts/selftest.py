#!/usr/bin/env python3
"""听云 AIB 报告 Skill · 离线自检

不登录、不需要真实数据，用内置 fixture 验证技能的离线环节：
  1. 全部脚本语法
  2. 依赖可用性
  3. import-xlsx（导出明细聚合）
  4. generate_data_report（详细数据报告）
  5. build_report（从零生成 PPT）
  6. deck_edit_lib.verify（页码/计数校验）
  7. read-deck（可选，--deck 指定成品 PPT 时）

用法：
  python3 selftest.py
  python3 selftest.py --deck /path/to/成品.pptx
"""
import argparse
import json
import os
import py_compile
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

FIXTURE_SUMMARY = {
    "range": {"begin": "2026-12-02", "end": "2026-12-04"},
    "generatedAt": "selftest-fixture",
    "tasks": [{
        "id": 99999, "name": "自检示例App-iOS", "osName": "iOS",
        "appId": 1, "pointTotal": 100, "pointSucc": 100, "pointErr": 0,
        "pointTimeout": 0, "availabilityWeighted": 100.0,
        "availabilityAvg": 100.0, "availabilityMin": 100.0,
        "utAvg": 500, "stepCount": 2, "stepsCovered": ["task", "step"],
        "buckets": [
            {"period": "12-02 16:00 ～ 12-02 18:00", "availability": 100.0,
             "pointTotal": 50, "pointSucc": 50, "pointErr": 0, "ut": 500000,
             "launch": 300.0, "cpu": 1.5, "mem": 180.0, "flr": 1.2},
            {"period": "12-02 18:00 ～ 12-02 20:00", "availability": 100.0,
             "pointTotal": 50, "pointSucc": 50, "pointErr": 0, "ut": 510000,
             "launch": 310.0, "cpu": 1.6, "mem": 181.0, "flr": 1.3},
        ],
        "monthly": {"12": {"availabilityWeighted": 100.0, "pointTotal": 100}},
    }],
    "steps": [
        {"stepName": "首页", "keyStep": True, "pointTotal": 100, "pointErr": 0,
         "pointTimeout": 0, "availabilityWeighted": 100.0, "utAvg": 500.0,
         "utMax": 800.0, "errRate": 0.0},
        {"stepName": "登录", "keyStep": True, "pointTotal": 100, "pointErr": 0,
         "pointTimeout": 0, "availabilityWeighted": 100.0, "utAvg": 900.0,
         "utMax": 1200.0, "errRate": 0.0},
        {"stepName": "返回", "keyStep": False, "pointTotal": 100, "pointErr": 0,
         "pointTimeout": 0, "availabilityWeighted": 100.0, "utAvg": 100.0,
         "utMax": 200.0, "errRate": 0.0},
    ],
    "alarms": [], "alarmCategoryTotals": {}, "alarmCategoryTriggers": {},
    "durationStats": {"avg": 0, "p50": 0, "p90": 0, "max": 0, "min": 0,
                      "gt60min": 0, "gt120min": 0},
    "topAlarmDays": [], "logTotal": 0,
    "口径说明": {"availabilityWeighted": "ΣpointSucc/ΣpointTotal（加权，主口径）"},
}

results = []


def check(name, fn):
    try:
        detail = fn()
        results.append((name, True, detail or ""))
        print(f"  [PASS] {name}" + (f" — {detail}" if detail else ""))
    except Exception as e:
        results.append((name, False, str(e)))
        print(f"  [FAIL] {name} — {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deck", default="", help="可选：成品 PPT，测试 read-deck")
    args = ap.parse_args()

    print("听云 AIB 报告 Skill · 离线自检")
    print("=" * 50)

    # 1. 语法
    print("\n[1] 脚本语法")
    def t_syntax():
        for f in sorted(os.listdir(HERE)):
            if f.endswith(".py"):
                py_compile.compile(os.path.join(HERE, f), doraise=True)
        return f"{len([f for f in os.listdir(HERE) if f.endswith('.py')])} 个脚本"
    check("全部脚本 py_compile", t_syntax)

    # 2. 依赖
    print("\n[2] 依赖")
    def t_deps():
        have, miss = [], []
        for m in ("openpyxl", "pptx"):
            try:
                __import__(m); have.append(m)
            except ImportError:
                miss.append(m)
        if miss:
            raise RuntimeError(f"缺 {', '.join(miss)}：pip install {' '.join(miss)}")
        return f"{', '.join(have)} 可用（requests 仅在线采集需要）"
    check("离线依赖", t_deps)

    tmp = tempfile.mkdtemp(prefix="tingyun_selftest_")

    # 3. import-xlsx
    print("\n[3] 导出明细聚合")
    def t_xlsx():
        import openpyxl
        p = os.path.join(tmp, "mock_errors.xlsx")
        wb = openpyxl.Workbook(); ws = wb.active
        ws.append(["发生时间", "错误URL", "错误码", "错误数量", "接入方式"])
        ws.append(["2026-12-04 17:11:54", "https://loc.map.baidu.com/sdk.php", "请求超时", 1, "Wi-Fi"])
        ws.append(["2026-12-03 16:07:54", "https://loc.map.baidu.com/sdk.php", "请求超时", 1, "Wi-Fi"])
        ws.append(["2026-12-04 17:11:34", "https://api.map.baidu.com/sdkcs/verify", "请求超时", 1, "4G"])
        wb.save(p)
        out = os.path.join(tmp, "net.json")
        subprocess.run([sys.executable, os.path.join(HERE, "aib_data.py"), "import-xlsx",
                        "--files", p, "--out", out], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        d = json.load(open(out, encoding="utf-8"))
        assert d["total_errors"] == 3, d["total_errors"]
        assert d["by_url"]["https://loc.map.baidu.com/sdk.php"] == 2
        return "3 条 → loc.map 2 + api.map 1"
    check("import-xlsx", t_xlsx)

    # 4. generate_data_report
    print("\n[4] 详细数据报告")
    def t_report():
        sys.path.insert(0, HERE)
        import aib_data
        sp = os.path.join(tmp, "summary.json")
        json.dump(FIXTURE_SUMMARY, open(sp, "w"), ensure_ascii=False)
        rp = os.path.join(tmp, "data_report.md")
        aib_data.generate_data_report(FIXTURE_SUMMARY, tmp,
                                      "2026-12-02", "2026-12-04", rp)
        txt = open(rp, encoding="utf-8").read()
        assert "总体可用性" in txt and "分时段明细" in txt and "步骤级数据" in txt
        return f"{len(txt.splitlines())} 行"
    check("generate_data_report", t_report)

    # 5. build_report
    print("\n[5] 从零生成 PPT")
    ppt_path = os.path.join(tmp, "from_scratch.pptx")
    def t_build():
        sp = os.path.join(tmp, "summary.json")
        subprocess.run([sys.executable, os.path.join(HERE, "build_report.py"),
                        "--summary", sp, "--brand", "#E42028",
                        "--title", "自检测试报告", "--out", ppt_path],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        from pptx import Presentation
        n = len(Presentation(ppt_path).slides._sldIdLst)
        assert n >= 10, n
        return f"{n} 页"
    check("build_report", t_build)

    # 5b. 双产物导出
    print("\n[5b] 双产物导出")
    def t_export():
        out = os.path.join(tmp, "agent_data.json")
        xl = os.path.join(tmp, "data.xlsx")
        subprocess.run([sys.executable, os.path.join(HERE, "aib_export.py"),
                        "--summary", os.path.join(tmp, "summary.json"),
                        "--begin", "2026-12-02", "--end", "2026-12-04",
                        "--excel", xl, "--agent-data", out],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import openpyxl
        wb = openpyxl.load_workbook(xl)
        d = json.load(open(out, encoding="utf-8"))
        assert "单样本清单" in wb.sheetnames and "samples" in d
        return f"{len(wb.sheetnames)} sheets + agent_data"
    check("aib_export 双产物", t_export)

    # 5c. 失败分析结构（用 fixture，不联网）
    print("\n[5c] 失败分析结构")
    def t_failure():
        sys.path.insert(0, HERE)
        import aib_failure_analysis as fa
        faxture = {"types": [{"type": "超时", "count": 2, "analysis": "### 超时\n- 失败步骤 11",
                              "root_cause": "步骤等待超时"}],
                   "summary": {"超时": 2}, "overall": "### 总体\n- 失败 2 个",
                   "baseline": {"time": "x", "duration_ms": 100, "task_status": 0,
                                "error_groups": {}}}
        fp = os.path.join(tmp, "failure.json")
        json.dump(faxture, open(fp, "w"), ensure_ascii=False)
        md = os.path.join(tmp, "failure.md")
        subprocess.run([sys.executable, os.path.join(HERE, "aib_failure_analysis.py"),
                        "report", "--analysis", fp, "--out", md],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        txt = open(md, encoding="utf-8").read()
        assert "超时" in txt and "失败步骤 11" in txt
        return "分类+归因报告渲染正常"
    check("aib_failure_analysis", t_failure)

    # 5d. 两个报告技能（normalize + build_report / build_from_template）
    print("\n[5d] 报告技能")
    def t_build_report():
        from pathlib import Path
        sys.path.insert(0, HERE)
        import normalize_data
        ad = {"schema_version": "1.0", "range": {"begin": "2026-12-01", "end": "2026-12-07"},
              "tasks": [{"id": 1, "name": "fixture", "os": "iOS",
                         "points": {"total": 10, "succ": 9, "err": 1, "timeout": 1},
                         "availability": {"weighted": 90.0, "avg": 90.0, "min": 80.0},
                         "buckets": [{"period": "12-01", "availability": 90, "total": 10,
                                      "succ": 9, "err": 1, "ut": 1000, "launch": 300,
                                      "cpu": 1.5, "mem": 180, "flr": 1.2}]}],
              "steps": [{"task_id": 1, "no": 1, "name": "首页", "key": True,
                         "points": 10, "availability": 100, "ut_avg": 500, "ut_max": 900,
                         "err_rate": 0}]}
        norm = os.path.join(tmp, "norm.json")
        json.dump(normalize_data.normalize(ad), open(norm, "w"), ensure_ascii=False)
        outp = os.path.join(tmp, "built.pptx")
        subprocess.run([sys.executable, os.path.join(HERE, "build_report.py"),
                        "--summary", norm, "--out", outp],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        from pptx import Presentation
        n = len(Presentation(outp).slides._sldIdLst)
        assert n >= 10, n
        return f"从零生成 {n} 页"
    check("build_report(normalize)", t_build_report)

    # 5e. gen_report 结构（离线，用 fixture 目录）
    print("\n[5e] 报告生成器")
    def t_gen():
        import shutil
        fr = os.path.join(tmp, "fixture_run")
        os.makedirs(f"{fr}/data", exist_ok=True)
        json.dump({"range": {"begin": "2026-12-01", "end": "2026-12-07"}, "generated_at": "t",
                   "tasks": [{"id": 1, "name": "fixture", "os": "iOS", "points": {"total": 10, "succ": 9, "err": 1, "timeout": 1},
                              "availability": {"weighted": 90.0, "avg": 90.0, "min": 80.0},
                              "step_count": 3, "buckets": [{"period": "12-01 00:00 ～ 12-01 02:00", "availability": 90, "total": 10, "succ": 9, "err": 1, "ut": 1000, "launch": 300, "cpu": 1.5, "mem": 180, "flr": 1.2}]}],
                   "steps": [{"task_id": 1, "no": 1, "name": "首页", "key": True, "points": 10, "availability": 100, "ut_avg": 500, "ut_max": 900, "err_rate": 0}],
                   "samples": [], "alarms": [], "duration_stats": {}, "definitions": {}, "failure_analysis": None}, open(f"{fr}/agent_data.json", "w"), ensure_ascii=False)
        json.dump({"steps": [{"stepIndex": 0, "name": "首页", "text": "keyStep:true", "keyStep": True}], "appName": "fx", "appBundleVer": "1.0"}, open(f"{fr}/data/task_detail.json", "w"), ensure_ascii=False)
        outd = os.path.join(tmp, "gen_out")
        subprocess.run([sys.executable, os.path.join(HERE, "gen_report.py"), "--run", fr, "--task-id", "1",
                        "--brand", "adidas", "--title", "测试", "--out", outd], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        n = len([x for x in os.listdir(outd) if x.endswith(".svg")])
        assert n >= 15, n
        return f"{n} 页 SVG"
    check("gen_report", t_gen)

    # 6. verify
    print("\n[6] 成品校验")
    def t_verify():
        subprocess.run([sys.executable, os.path.join(HERE, "deck_edit_lib.py"),
                        "verify", "--deck", ppt_path], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "页码连续 / 无问题"
    check("deck_edit_lib.verify", t_verify)

    # 7. read-deck（可选）
    if args.deck:
        print("\n[7] 成品 deck 回读")
        def t_read():
            out = os.path.join(tmp, "deck_profile.json")
            subprocess.run([sys.executable, os.path.join(HERE, "aib_data.py"),
                            "read-deck", "--deck", args.deck, "--out", out],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            d = json.load(open(out, encoding="utf-8"))
            assert d["slide_count"] > 0
            return f"{d['slide_count']} 页，识别 {len(d['color_frequency'])} 种配色"
        check("read-deck", t_read)

    # 汇总
    print("\n" + "=" * 50)
    ok = sum(1 for _, p, _ in results if p)
    total = len(results)
    print(f"结果：{ok}/{total} 通过")
    if ok < total:
        print("失败项：")
        for n, p, d in results:
            if not p:
                print(f"  - {n}: {d}")
        sys.exit(1)
    print("离线自检全部通过。在线功能（list/fetch）需用户提供账密后实测。")


if __name__ == "__main__":
    main()
