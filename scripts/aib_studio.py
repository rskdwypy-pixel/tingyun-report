#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""听云报告 Studio · 统一入口。

常用：
  python3 scripts/aib_studio.py fetch --username ... --password ... \
      --task-id 9344 --begin 2026-12-01 --end 2026-12-07 --out ./run
  python3 scripts/aib_studio.py build --run ./run --form availability \
      --task-id 9344 --title "XX App 可用性月报" --out ./report.pptx
  python3 scripts/aib_studio.py bind --template base.pptx --spec slots.json \
      --data report.binding_data.json --out bound.pptx --dry-run --report binding.json
"""
import argparse
import importlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from studio.builder import FORMS, build_native_report
from studio.contract import build_manifest
from studio.evidence import build_issues, save_issue_index
from studio.common import load_data, save_json
from studio.providers import provider_status
from studio.themes import extract_theme, load_theme
from studio.validate import validate_pptx


def delegate(script, command, argv):
    cmd = [sys.executable, os.path.join(HERE, script), command] + list(argv)
    return subprocess.run(cmd).returncode


def cmd_build(args):
    spec = load_data(args.spec) if args.spec else {}
    form = args.form or spec.get("form") or "availability"
    task_ids = args.task_id or spec.get("task_ids") or []
    title = args.title or spec.get("title") or "听云拨测报告"
    out = args.out or spec.get("out") or ""
    if not out:
        raise ValueError("请用 --out 或 spec.out 指定 PPTX 输出路径")
    theme = {}
    theme_path = args.theme or spec.get("theme_path") or ""
    if theme_path:
        theme = load_theme(theme_path, args.library)
    if isinstance(spec.get("theme"), dict):
        theme = {**theme, **spec["theme"]}
    result = build_native_report(
        run=args.run, form=form, task_ids=task_ids, title=title, out=out,
        spec=spec, theme=theme, compare_run=args.compare_run or spec.get("compare_run") or "",
        compare_task_ids=args.compare_task_id or spec.get("compare_task_ids") or [],
        external_data=args.external_data or spec.get("external_data") or "")
    validation_path = os.path.splitext(out)[0] + ".validation.json"
    validation = validate_pptx(out, out_path=validation_path)
    result["validation"] = validation_path
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"原生对象：charts={validation['counts'].get('charts', 0)} tables={validation['counts'].get('tables', 0)} "
          f"embedded_workbooks={len(validation['embedded_workbooks'])}")
    print(f"结构校验：{'PASS' if validation['passed'] else 'FAIL'}；视觉状态：{validation['visual_status']}")
    return 0 if validation["passed"] else 1


def cmd_manifest(args):
    m = build_manifest(args.run, args.task_id)
    m.save(args.out)
    print("metrics:", len(m.metrics), "issues:", len(m.issues), "out:", args.out)
    return 0


def cmd_theme(args):
    if args.action == "extract":
        path = extract_theme(args.template, args.library, args.name, args.version)
        print("theme:", path)
    else:
        index_path = os.path.join(args.library, "index.json")
        index = load_data(index_path) if os.path.isfile(index_path) else {"themes": []}
        print(json.dumps(index, ensure_ascii=False, indent=2))
    return 0


def cmd_validate(args):
    result = validate_pptx(args.deck, args.binding_report, args.out)
    print(json.dumps({k: v for k, v in result.items() if k not in ("fonts", "binding_checks")},
                     ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


def cmd_doctor(args):
    print("Python:", sys.version.split()[0])
    missing = []
    core_missing = []
    core = {"openpyxl", "pptx", "PIL", "lxml"}
    for module in ("requests", "openpyxl", "pptx", "PIL", "yaml", "numpy", "lxml", "fitz"):
        try:
            importlib.import_module(module)
            print("  [OK]", module)
        except ImportError:
            missing.append(module)
            if module in core:
                core_missing.append(module)
            print("  [MISS]", module)
    print("Providers:")
    for p in ("aib-mobile", "pc-web-external-json"):
        print(" ", p, provider_status(p))
    print("Forms:", ", ".join(FORMS))
    if args.selftest:
        return subprocess.run([sys.executable, os.path.join(HERE, "selftest.py")]).returncode
    if core_missing:
        return 1
    if missing:
        print("离线 Studio 可用；安装全部依赖可启用在线采集与旧 SVG 完整链路：python3 setup.py --install")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("build", help="使用原生组件生成报告")
    p.add_argument("--run", default="")
    p.add_argument("--form", choices=FORMS)
    p.add_argument("--task-id", type=int, action="append", default=[])
    p.add_argument("--title", default="")
    p.add_argument("--out", default="")
    p.add_argument("--spec", default="")
    p.add_argument("--theme", default="")
    p.add_argument("--library", default="")
    p.add_argument("--compare-run", default="")
    p.add_argument("--compare-task-id", type=int, action="append", default=[])
    p.add_argument("--external-data", default="")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("manifest", help="只生成指标契约")
    p.add_argument("--run", required=True)
    p.add_argument("--task-id", type=int, action="append", default=[])
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_manifest)

    p = sub.add_parser("issues", help="生成问题索引与证据清单")
    p.add_argument("--run", required=True)
    p.add_argument("--out", required=True)
    def _issues(a):
        agent = load_data(os.path.join(a.run, "agent_data.json"))
        issues = build_issues(a.run, agent.get("failure_analysis"))
        save_issue_index(a.run, issues, a.out)
        print("issues:", len(issues), "out:", a.out)
        return 0
    p.set_defaults(func=_issues)

    p = sub.add_parser("theme", help="提取或列出模板主题")
    p.add_argument("action", choices=["extract", "list"])
    p.add_argument("--template", default="")
    p.add_argument("--library", required=True)
    p.add_argument("--name", default="")
    p.add_argument("--version", default="")
    p.set_defaults(func=cmd_theme)

    p = sub.add_parser("validate", help="校验 PPTX 与绑定一致性")
    p.add_argument("--deck", required=True)
    p.add_argument("--binding-report", default="")
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("doctor", help="检查安装与能力")
    p.add_argument("--selftest", action="store_true")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("spec-example", help="输出报告规格示例")
    p.add_argument("--out", default="")
    def _example(a):
        path = os.path.join(ROOT, "references", "report_spec.example.json")
        data = load_data(path)
        if a.out:
            save_json(data, a.out); print(a.out)
        else:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    p.set_defaults(func=_example)

    # 旧入口和 bind 使用各自参数；这里注册占位命令，确保总 help 可见。
    for name, help_text in (("fetch", "采集平台数据"), ("list", "列任务"),
                            ("import-xlsx", "导入平台 Excel"), ("read-deck", "回读成品 PPT"),
                            ("legacy", "旧 SVG 一键链路"), ("bind", "语义模板绑定")):
        sub.add_parser(name, help=help_text, add_help=False)

    args, unknown = ap.parse_known_args(argv)
    if args.command in ("fetch", "list", "import-xlsx", "read-deck"):
        return delegate("aib_data.py", args.command, unknown)
    if args.command == "legacy":
        return subprocess.run([sys.executable, os.path.join(HERE, "aib_report.py")] + unknown).returncode
    if args.command == "bind":
        from studio.binding import main as bind_main
        return bind_main(unknown)
    if not hasattr(args, "func"):
        # 动态注册旧入口和 bind，保持 help 简洁。
        if args.command == "bind":
            return 0
        ap.error("未知命令")
    return args.func(args)


if __name__ == "__main__":
    # 旧入口与 bind 接受各自完整参数，所以在这里预先接管。
    if len(sys.argv) > 1 and sys.argv[1] in {"fetch", "list", "import-xlsx", "read-deck", "legacy", "bind"}:
        command = sys.argv[1]
        rest = sys.argv[2:]
        if command == "bind":
            from studio.binding import main as bind_main
            code = bind_main(rest)
        elif command == "legacy":
            code = subprocess.run([sys.executable, os.path.join(HERE, "aib_report.py")] + rest).returncode
        else:
            code = delegate("aib_data.py", command, rest)
        raise SystemExit(code)
    raise SystemExit(main())
