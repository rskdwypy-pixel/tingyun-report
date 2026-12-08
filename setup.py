#!/usr/bin/env python3
"""听云报告 Skill · 环境自检与依赖安装

  python3 setup.py            # 检查依赖，缺什么列什么
  python3 setup.py --install  # 用 pip 安装缺失依赖

必需：requests, openpyxl, python-pptx, Pillow, PyYAML, numpy, lxml, PyMuPDF
      （后 5 个是内嵌 ppt-master 导出链所需）
Python ≥ 3.9。
"""
import importlib
import subprocess
import sys

REQUIRED = [
    ("requests", "requests>=2.31"),
    ("openpyxl", "openpyxl>=3.1"),
    ("pptx", "python-pptx>=1.0"),
    ("PIL", "Pillow>=9.0"),
    ("yaml", "PyYAML>=6.0"),
    ("numpy", "numpy>=1.20"),
    ("lxml", "lxml>=4.9"),
    ("fitz", "PyMuPDF>=1.23"),
]


def check():
    missing = []
    for mod, pkg in REQUIRED:
        try:
            importlib.import_module(mod)
            print(f"  [OK]   {pkg.split('>=')[0]}")
        except ImportError:
            missing.append(pkg)
            print(f"  [MISS] {pkg}")
    if sys.version_info < (3, 9):
        print(f"  [WARN] Python {sys.version.split()[0]}，建议 ≥ 3.9")
    return missing


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--install", action="store_true")
    a = ap.parse_args()
    print("听云报告 Skill · 依赖检查（Python %s）" % sys.version.split()[0])
    missing = check()
    if not missing:
        print("\n依赖齐全。下一步：python3 scripts/selftest.py")
        return 0
    if a.install:
        print("\n安装缺失依赖…")
        subprocess.run([sys.executable, "-m", "pip", "install", *missing], check=False)
        print("\n重新检查：")
        return 1 if check() else 0
    print(f"\n缺 {len(missing)} 个依赖。安装：python3 setup.py --install")
    return 1


if __name__ == "__main__":
    sys.exit(main())
