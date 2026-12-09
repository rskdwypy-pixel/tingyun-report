# -*- coding: utf-8 -*-
"""共享工具：配置读取、数值解析、路径引用与文件指纹。"""
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))


def load_data(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if str(path).lower().endswith((".yaml", ".yml")):
        try:
            import yaml
        except ImportError as exc:
            raise RuntimeError("YAML 配置需要 PyYAML；也可改用 JSON 配置") from exc
        return yaml.safe_load(text) or {}
    return json.loads(text)


def save_json(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def deep_get(obj, path, default=None):
    if path in (None, ""):
        return obj
    cur = obj
    for part in str(path).split("."):
        if isinstance(cur, dict):
            cur = cur.get(part, default)
        elif isinstance(cur, list) and part.isdigit():
            idx = int(part)
            cur = cur[idx] if 0 <= idx < len(cur) else default
        else:
            return default
        if cur is None:
            return default
    return cur


def num(value, default=0.0):
    try:
        if value in (None, ""):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def maybe_num(value):
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def mean(values):
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None


def fmt_value(value, fmt=""):
    if value is None:
        return "—"
    if isinstance(value, dict) and "value" in value:
        value = value.get("value")
    if value is None:
        return "—"
    if fmt == "percent":
        return f"{num(value):.2f}%"
    if fmt == "integer":
        return f"{int(round(num(value))):,}"
    if fmt.startswith("decimal:"):
        n = int(fmt.split(":", 1)[1] or 2)
        return f"{num(value):,.{n}f}"
    if fmt == "date":
        return str(value)[:10]
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".")
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def short_hash(text):
    return hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:10]


def parse_time(value):
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value > 10 ** 11 else value
        return datetime.fromtimestamp(seconds, CST)
    s = str(value).strip().replace("/", "-")
    for candidate in (s, s.replace("Z", "+00:00")):
        try:
            dt = datetime.fromisoformat(candidate[:26])
            return dt.replace(tzinfo=CST) if dt.tzinfo is None else dt.astimezone(CST)
        except ValueError:
            pass
    for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:19], pattern).replace(tzinfo=CST)
        except ValueError:
            pass
    return None


def week_key(dt):
    if not dt:
        return "未知"
    monday = (dt - timedelta(days=dt.weekday())).date()
    return monday.isoformat()


def clean_text(value, limit=0):
    s = re.sub(r"\s+", " ", str(value or "").replace("\x0b", " ")).strip()
    return s[:limit] if limit and len(s) > limit else s
