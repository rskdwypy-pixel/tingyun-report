# -*- coding: utf-8 -*-
"""独立数据提供方。PC/Web 使用外部 JSON，不复用移动 AIB 字段。"""
from .common import deep_get


def normalize_pc_web(data):
    """校验并规范化 PC/Web/CDN 外部交付数据。

    输入格式：studio.pc-web.v1，sections[] 中可含 metrics/charts/tables/issues。
    这是离线导出适配器，不代表已实现任何 PC 平台在线 API。
    """
    if not isinstance(data, dict):
        raise ValueError("PC/Web 数据必须是对象")
    sections = data.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError("PC/Web 数据至少需要 sections[1]")
    out = {"provider": "pc-web-external-json", "window": data.get("window") or data.get("range") or {},
           "title": data.get("title") or "PC + App 综合拨测报告", "sections": []}
    for i, sec in enumerate(sections, 1):
        if not isinstance(sec, dict) or not sec.get("name"):
            raise ValueError(f"sections[{i}] 缺 name")
        normalized = {
            "name": str(sec["name"]), "kind": sec.get("kind") or "generic",
            "metrics": sec.get("metrics") or [], "charts": sec.get("charts") or [],
            "tables": sec.get("tables") or [], "issues": sec.get("issues") or [],
        }
        for chart in normalized["charts"]:
            if not chart.get("categories") or not chart.get("series"):
                raise ValueError(f"{sec['name']} 图表缺 categories/series")
        for table in normalized["tables"]:
            if not table.get("headers") or not isinstance(table.get("rows"), list):
                raise ValueError(f"{sec['name']} 表格缺 headers/rows")
        out["sections"].append(normalized)
    return out


def provider_status(provider):
    return {
        "aib-mobile": {"online": True, "offline": True, "model": "AIB task"},
        "pc-web-external-json": {"online": False, "offline": True, "model": "independent sections"},
    }.get(provider, {"online": False, "offline": False, "model": "unknown"})
