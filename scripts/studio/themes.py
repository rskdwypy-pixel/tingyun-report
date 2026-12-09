# -*- coding: utf-8 -*-
"""模板主题资产库：继承真实画布、字体、颜色、背景与 Logo。"""
import json
import os
from collections import Counter

from pptx import Presentation
from pptx.enum.dml import MSO_COLOR_TYPE

from .common import load_data, save_json, sha256_file, short_hash


def _iter(shapes):
    for shape in shapes:
        yield shape
        try:
            if shape.shape_type == 6:
                yield from _iter(shape.shapes)
        except Exception:
            pass


def _rgb(color):
    try:
        if color.type == MSO_COLOR_TYPE.RGB and color.rgb:
            return "#" + str(color.rgb)
    except Exception:
        pass
    return None


def extract_theme(template, out_dir, name="", version=""):
    template = os.path.abspath(template)
    os.makedirs(out_dir, exist_ok=True)
    prs = Presentation(template)
    fonts, colors = Counter(), Counter()
    for slide in prs.slides:
        for shape in _iter(slide.shapes):
            try:
                if shape.has_text_frame:
                    for p in shape.text_frame.paragraphs:
                        for r in p.runs:
                            if r.font.name:
                                fonts[r.font.name] += len(r.text or "")
                            c = _rgb(r.font.color)
                            if c:
                                colors[c] += len(r.text or "")
            except Exception:
                pass
            try:
                if shape.fill.type:
                    c = _rgb(shape.fill.fore_color)
                    if c:
                        colors[c] += 20
            except Exception:
                pass
    file_hash = sha256_file(template)
    theme_id = "theme-" + short_hash(file_hash + (name or os.path.basename(template)))
    assets = os.path.join(out_dir, theme_id + "_assets")
    os.makedirs(assets, exist_ok=True)
    bg, logo = "", ""
    if len(prs.slides):
        candidates = []
        for shape in _iter(prs.slides[0].shapes):
            try:
                if shape.shape_type == 13:
                    candidates.append(shape)
            except Exception:
                pass
        candidates.sort(key=lambda s: s.width * s.height, reverse=True)
        for i, shape in enumerate(candidates[:2]):
            try:
                image = shape.image
                if len(image.blob) > 12 * 1024 * 1024:
                    continue
                fn = ("background" if i == 0 else "logo") + "." + image.ext
                path = os.path.join(assets, fn)
                with open(path, "wb") as f:
                    f.write(image.blob)
                if i == 0 and shape.width * shape.height > prs.slide_width * prs.slide_height * 0.2:
                    bg = path
                else:
                    logo = path
            except Exception:
                pass
    palette = [c for c, _ in colors.most_common(10)]
    dark = next((c for c in palette if c not in {"#FFFFFF", "#000000"}), "#123A6B")
    theme = {
        "schema_version": "studio.theme.v1", "name": name or os.path.splitext(os.path.basename(template))[0],
        "version": version, "template": template, "template_sha256": file_hash,
        "canvas": [round(prs.slide_width / 9525), round(prs.slide_height / 9525)],
        "fonts": {"title": fonts.most_common(1)[0][0] if fonts else "Microsoft YaHei",
                  "body": fonts.most_common(1)[0][0] if fonts else "Microsoft YaHei", "number": "Arial"},
        "colors": {"primary": dark, "accent": palette[1] if len(palette) > 1 else dark,
                   "dark": dark, "text": "#263442", "muted": "#6C7A89",
                   "light": "#F2F6FA", "pale": "#F8FAFC", "line": "#D7E0EA",
                   "white": "#FFFFFF", "good": "#1E8449", "bad": "#C0392B", "warn": "#B9770E"},
        "palette": palette, "background_image": bg, "logo": logo,
    }
    theme_path = os.path.join(out_dir, theme_id + ".json")
    save_json(theme, theme_path)
    index_path = os.path.join(out_dir, "index.json")
    index = load_data(index_path) if os.path.isfile(index_path) else {"themes": []}
    index.setdefault("themes", [])
    index["themes"] = [x for x in index["themes"] if x.get("template_sha256") != file_hash]
    index["themes"].append({"id": theme_id, "name": theme["name"], "version": version,
                            "template_sha256": file_hash, "path": theme_path,
                            "canvas": theme["canvas"]})
    save_json(index, index_path)
    return theme_path


def load_theme(path_or_id, library=""):
    if os.path.isfile(path_or_id):
        return load_data(path_or_id)
    if library and path_or_id:
        index = load_data(os.path.join(library, "index.json"))
        for item in index.get("themes") or []:
            if item.get("id") == path_or_id:
                return load_data(item["path"])
    return {}
