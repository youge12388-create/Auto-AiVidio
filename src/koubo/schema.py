"""内置舞台原语精确参数 Schema 解析与速查模块。

以 `templates/stage.html`、`templates/koubo_3d.js` 与 `templates/motion_grammar.js` 中的 `RENDERERS`
映射与各 `renderXxx` 源码为单一事实源，自动提取每套原语读取的 `scene.data` 顶层字段，
叠加已核实的嵌套对象/数组结构说明，使 `make_video.py catalog --schema <id1,id2>` 与 `scaffold`
彻底免去翻阅近万行 `stage.html`。
"""

from __future__ import annotations

import functools
import re
from pathlib import Path
from typing import Any

from .config import TEMPLATES_DIR
from .matcher import STAGE_EFFECT_CATALOG

_CATALOG_MAP: dict[str, dict[str, Any]] = {item["id"]: item for item in STAGE_EFFECT_CATALOG}

_JS_METHOD_IGNORE = {
    "map",
    "forEach",
    "length",
    "slice",
    "filter",
    "join",
    "trim",
    "includes",
    "push",
    "some",
    "every",
    "find",
    "reduce",
    "toString",
    "replace",
    "split",
    "toUpperCase",
    "toLowerCase",
    "concat",
    "indexOf",
    "toFixed",
    "startsWith",
    "endsWith",
}

# Contract X1: canonical time-anchor key regex (shared with tts.py & audio.py)
TIME_FIELD_PATTERN = re.compile(r"^(at|t|.*_at|beats|clicks|steps|roll_start)$")

_TIME_FIELD_HINTS = {
    "at",
    "t",
    "beats",
    "reveal_at",
    "active_at",
    "anim_at",
    "clicks",
    "steps",
    "rows_at",
    "setup_at",
    "strike_at",
    "punch_at",
    "stamp_at",
    "turn_at",
    "fan_at",
    "flip_at",
    "focus_at",
    "converge_at",
    "roll_start",
    "badge_at",
    "start_at",
    "eyebrow_at",
    "subline_at",
    "tilt_at",
    "separate_at",
    "pills_at",
}

# 经逐条核对 templates/stage.html 与 templates/motion_grammar.js 源码确认的嵌套数组/对象字段结构
NESTED_FIELD_SHAPES: dict[str, dict[str, str]] = {
    # --- 7 Composable Motion Grammar Primitives (templates/motion_grammar.js) ---
    "kinetic_stamp_pop": {
        "variant": "'stamp'|'rise'|'blur_focus'|'mask_up'",
        "tokens": "[{text, at(float_sec), accent?}]",
        "accent_words": "[str]",
        "spring": "{stiffness, damping, mass}",
        "subline_accent": "[str]",
        "counter": "{from, to, at(float_sec), dur_ms, label?, exit_at?(float_sec)}",
        "bg_strip": "{kind('none'|'media'|'timeline'), src?, opacity?, drift_px_s?}",
        "align": "'center'|'left'",
        "size": "'xl'|'l'|'m'",
    },
    "card_stack_3d": {
        "variant": "'isometric'|'exploded_side'",
        "layers": "[{index, label, kind('media'|'chart'|'graph'|'text'), media?, title?, lines?:[str]}]",
        "tilt": "{rotateX, rotateZ, scale, perspective}",
        "inherit_from": "'flat'|'none'",
        "legend": "{pos('right'|'left'|'none')}",
    },
    "card_flip_reveal": {
        "variant": "'pair'|'single'|'triple'",
        "title_pill": "{text, accent?:[str]}",
        "cards": "[{front:{index, title, sub?}, back:{media?, media_kind('image'|'video'|'component'), label?, index?}, badge_front?, badge_back?}]",
        "zoom_handoff": "{card(int), at(float_sec), dur_ms}",
    },
    "framed_media_callout": {
        "variant": "'pills_inside'|'outer_editorial'|'monitor_split'|'ratio_bar'",
        "frame_box": "[x0,y0,x1,y1]|{x,y,w,h}|null",
        "pills": "[{text, at(float_sec)}]",
        "outer": "{side('right'|'left'|'below'), eyebrow?, title_parts?:[{t, accent?}], kpi?:{pre?, value, unit?, at(float_sec)}, chips?:[str], callout?:{label?, quote, accent?:[str], at(float_sec)}}",
        "chapter_rail": "{segments:[{label, state?('active'|'alert')}], align?:'frame'}",
        "ratio_bar": "{pct(0..1), left, right, at(float_sec)}",
        "annotations": "[{kind('arrow'|'circle'|'underline'), target:[nx,ny], label?, at(float_sec)}]",
    },
    "parallax_wall_hero": {
        "variant": "'marquee'|'grid_drift'",
        "tiles": "[{src}|{kind:'stat', text, sub?}]",
        "row_speeds_px_s": "[float]",
        "scrim": "{opacity, radial?, brightness?}",
        "title": "{tokens?:[{text, at(float_sec), accent?}], text?, accent_words?:[str]}",
        "shift": "{at(float_sec), title_to_x(0..1), dur_ms}",
        "kpi_card": "{title, tag?, kpis:[{label, value, prefix?, suffix?}], sparkline?:[float], tilt_deg?, at(float_sec)}",
    },
    "timeline_graph_flow": {
        "mode": "'rail'|'atlas'|'tree'|'flow'|'path_compare'",
        "nodes": "[{id, label, sub?, year?, media?, parent?, at(float_sec), x?, y?}]",
        "edges": "[{from, to, label?, at(float_sec), draw_ms?, style?('line'|'bezier_flow'|'direct'), weight?}]",
        "groups": "[{ids:[str], label?, tone?('muted'|'accent'), at(float_sec)}]",
        "camera": "{follow?, keys?:[{t(float_sec), focus(node_id), zoom}]}",
        "ruler": "{from, to, pointer_keys:[{t(float_sec), value}]}",
        "layout": "'auto'|'manual'",
    },
    "asymmetric_focus_morph": {
        "variant": "'duo'|'trio'",
        "panels": "[{title, sub?, media?, kpis?:[{label, value}]}]",
        "focus_keys": "[{t(float_sec), focus(int)}]",
    },
    "saas_compare_flow": {
        "left": "{title, desc, chip, items:[str], footer, footer_tag}",
        "right": "{title, desc, chip, items:[str], cta}",
    },
    "saas_receipt_verdict": {
        "rows": "[{no, label, sub, value}]",
    },
    "saas_sidebar_showcase": {
        "tabs": "[{no, title, cards:[{image|stat, caption, tag}], footer}]",
        "active_at": "[float_sec]",
    },
    "saas_curve_flow": {
        "nodes": "[{badge, label, style?('lead'|'accent')}]",
    },
    "saas_window_stage": {
        "logs": "[{text, status?}]",
    },
    "floating_wing_badges": {
        "side": "'left'|'right'",
        "items": "[{tag, title, sub}]",
    },
    "person_callout": {
        "cards": "[{tag, text}]",
    },
    "kinetic_hero": {
        "pills": "[str]",
    },
    "kinetic_typo_stomp": {
        "lines": "[str]",
    },
    "myth_buster": {
        "myths": "[{tag, text}]",
        "setup_at": "[float_sec]",
        "strike_at": "[float_sec]",
    },
    "browser_agent": {
        "mode": "'workspace'|'dashboard'",
        "kpis": "[{label, value}]",
        "bars": "[{label, pct(0-100)}]",
        "steps": "[str]",
        "widgets": "[{tag, title}]",
        "clicks": "[float_sec]",
    },
    "social_feed_sim": {
        "tags": "[str]",
        "messages": "[{sender, text, is_ai?}]",
    },
    "radar_to_sheet": {
        "comments": "[str]",
        "headers": "[str]",
        "rows": "[[str]]",
        "rows_at": "[float_sec]",
    },
    "split_showcase": {
        "tabs": "[{tag, label|title, status?, desc}]",
    },
    "counter_equation": {
        "chips": "[str]",
    },
    "orbit_3d_ring": {
        "cards": "[{tag, title, stat, image?}]",
    },
    "scroll_converge": {
        "tiles": "[{tag, title, meta, image?}]",
        "hero": "{title, metric_num?, tags:[str], image?}",
    },
    "stage_wall_3d": {
        "items": "[{code, tag, stat, title, image?}]",
        "focus_indices": "[int]",
    },
    "particle_converge": {
        "chips": "[str]",
    },
    "deck_shuffle_3d": {
        "cards": "[{no, badge, stat, title, desc, highlight_card?}]",
        "flip_at": "[float_sec]",
    },
    "beam_hub_matrix": {
        "sources": "[{icon, name, sub}]",
        "hub": "{name, status}",
        "outputs": "[{tag, title, badge}]",
    },
    "sticker_relay_handoff": {
        "steps": "[{tag, title}]",
    },
    "masonry_media_collage": {
        "images": "[asset_path]",
        "labels": "[str]",
    },
    "spotlight_x_ray": {
        "clues": "[str]",
    },
    "console_hud_telemetry": {
        "metrics": "[{label, val}]",
    },
    "terminal_code_matrix": {
        "lines": "[str]",
    },
    "danmaku_barrage_storm": {
        "messages": "[str]",
    },
    "funnel_conversion": {
        "layers": "[{label, val, color?}]",
    },
    "radar_pentagon_chart": {
        "dimensions": "[{name, score(0-100)}]",
    },
    "bar_race_leaderboard": {
        "bars": "[{name, target, color?}]",
    },
    "timeline_evolution": {
        "nodes": "[{tag, title}]",
    },
    "mindmap_burst": {
        "branches": "[str|{title}]",
    },
    "editorial_stat_sheet": {
        "rows": "[{label, val}]",
    },
    "cinema_stage_chart": {
        "bars": "[{label, value, display?, role?}]",
    },
    "atelier_title_plate": {
        "gates": "[{no, name, desc}]",
    },
    "ar_spatial_orbit_3d": {
        "cards": "[{image, title?, tag?}]",
        "images": "[asset_path]",
    },
    "vision_curved_terminal_3d": {
        "steps": "[{text, status?('done'|'progress'), progress_total?}]",
    },
    "shader_tyndall_reveal": {
        "mode": "'full'|'breakdown'",
    },
    "bento_glass_stack_3d": {
        "layers": "[{badge, title, sub, metric}]",
        "beats": "[float_sec]",
    },
    "prism_metric_monolith_3d": {
        "bars": "[{label, value, display?, highlight?}]",
        "beats": "[float_sec]",
    },
    "spatial_carousel_deck_3d": {
        "cards": "[{tag, title, stat, desc, image?}]",
    },
    "pipeline": {
        "steps": "[str]",
        "active_at": "[float_sec]",
    },
    "bullets": {
        "items": "[str|{title, desc?}]",
        "reveal_at": "[float_sec]",
    },
    "compare": {
        "left_items": "[str]",
        "right_items": "[str]",
    },
    "metrics": {
        "cards": "[{value, unit, label, desc}]",
    },
}

_DARK_PREFERRED_TEMPLATES = {
    "kinetic_hero",
    "kinetic_typo_stomp",
    "myth_buster",
    "browser_agent",
    "counter_equation",
    "saas_sidebar_showcase",
    "saas_window_stage",
    "console_hud_telemetry",
    "terminal_code_matrix",
    "glitch_cyber_alert",
    "cinema_stage_chart",
    "atelier_title_plate",
    "particle_converge",
    "beam_hub_matrix",
    "vision_curved_terminal_3d",
    "shader_tyndall_reveal",
    "bento_glass_stack_3d",
    "prism_metric_monolith_3d",
    "spatial_carousel_deck_3d",
}


def _extract_js_function_body(src: str, fn_name: str) -> str:
    m0 = re.search(rf"function\s+{re.escape(fn_name)}\s*\([^)]*\)\s*\{{", src)
    if not m0:
        return ""
    start_brace = m0.end() - 1
    depth = 0
    in_str: str | None = None
    esc = False
    for idx in range(start_brace, len(src)):
        ch = src[idx]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ('"', "'", "`"):
            in_str = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[m0.start() : idx + 1]
    return ""


def _parse_data_fields(fn_body: str) -> list[str]:
    d_vars = set(re.findall(r"(?:const|let|var)\s+([A-Za-z_]\w*)\s*=\s*scene\.data", fn_body))
    d_vars.add("d")
    fields: list[str] = []
    seen: set[str] = set()
    for dv in sorted(d_vars):
        for fm in re.finditer(rf"\b{re.escape(dv)}\.([a-zA-Z_][a-zA-Z0-9_]*)", fn_body):
            key = fm.group(1)
            if key not in _JS_METHOD_IGNORE and key not in seen:
                seen.add(key)
                fields.append(key)
    for dm in re.finditer(r"(?:const|let|var)\s*\{([^}]+)\}\s*=\s*(?:d|scene\.data)", fn_body):
        for part in dm.group(1).split(","):
            key = part.split(":")[0].split("=")[0].strip()
            if re.match(r"^[a-zA-Z_]\w*$", key) and key not in _JS_METHOD_IGNORE and key not in seen:
                seen.add(key)
                fields.append(key)
    return fields


@functools.lru_cache(maxsize=4)
def _load_stage_schemas_cached(stage_html_str: str) -> dict[str, dict[str, Any]]:
    stage_path = Path(stage_html_str)
    html = stage_path.read_text(encoding="utf-8")
    koubo3d_path = stage_path.parent / "koubo_3d.js"
    grammar_path = stage_path.parent / "motion_grammar.js"
    grammar_src = grammar_path.read_text(encoding="utf-8") if grammar_path.is_file() else ""
    fn_source = (
        html
        + ("\n" + koubo3d_path.read_text(encoding="utf-8") if koubo3d_path.is_file() else "")
        + ("\n" + grammar_src if grammar_src else "")
    )
    m = re.search(r"const\s+RENDERERS\s*=\s*\{([\s\S]*?)\};", html)
    if not m:
        raise RuntimeError(f"无法在 {stage_path} 中定位 RENDERERS 映射表")

    pairs = list(re.findall(r"([a-z0-9_]+)\s*:\s*([A-Za-z0-9_]+)", m.group(1)))
    if grammar_src:
        mg = re.search(r"const\s+RENDERERS\s*=\s*\{([\s\S]*?)\};", grammar_src)
        if mg:
            seen_ids = {p[0] for p in pairs}
            for tpl_id, fn_name in re.findall(r"([a-z0-9_]+)\s*:\s*([A-Za-z0-9_]+)", mg.group(1)):
                if tpl_id not in seen_ids:
                    pairs.append((tpl_id, fn_name))
                    seen_ids.add(tpl_id)

    catalog_map = {item["id"]: item for item in STAGE_EFFECT_CATALOG}
    schemas: dict[str, dict[str, Any]] = {}
    for tpl_id, fn_name in pairs:
        body = _extract_js_function_body(fn_source, fn_name)
        fields = _parse_data_fields(body)
        cat_info = catalog_map.get(tpl_id) or {}
        nested = dict(NESTED_FIELD_SHAPES.get(tpl_id) or {})
        time_fields = [f for f in fields if (f in _TIME_FIELD_HINTS or bool(TIME_FIELD_PATTERN.match(f)))]
        supports_right = ("layout" in fields) or ('"right"' in body and "is-right-stage" in body)
        rec_theme = "split" if tpl_id == "chapter_bumper" else ("dark" if tpl_id in _DARK_PREFERRED_TEMPLATES else "light")
        schemas[tpl_id] = {
            "id": tpl_id,
            "function": fn_name,
            "category": str(cat_info.get("category", "custom")),
            "title": str(cat_info.get("title", tpl_id)),
            "fields": fields,
            "nested": nested,
            "supports_right_layout": supports_right,
            "time_fields": time_fields,
            "recommended_theme": rec_theme,
        }
    return schemas


def load_stage_template_schemas(stage_html_path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """从 `templates/stage.html` 加载全部内置原语的精确参数 Schema。"""
    p = Path(stage_html_path).resolve() if stage_html_path else (TEMPLATES_DIR / "stage.html").resolve()
    return _load_stage_schemas_cached(str(p))


def get_template_schema(template_id: str, stage_html_path: str | Path | None = None) -> dict[str, Any] | None:
    return load_stage_template_schemas(stage_html_path).get(template_id.strip())


def format_template_schemas(
    template_ids: list[str] | None = None,
    *,
    stage_html_path: str | Path | None = None,
) -> str:
    """格式化紧凑的原语参数速查文本，支持按需筛选本片选用的 4-6 套原语。"""
    all_schemas = load_stage_template_schemas(stage_html_path)
    if template_ids:
        selected = []
        unknown = []
        for raw in template_ids:
            tid = raw.strip()
            if not tid:
                continue
            if tid in all_schemas:
                selected.append(all_schemas[tid])
            else:
                unknown.append(tid)
    else:
        selected = list(all_schemas.values())
        unknown = []

    lines: list[str] = [
        f"=== 舞台原语精确参数 Schema ({len(selected)}/{len(all_schemas)} 套 · 来源 templates/stage.html) ===",
        "scene 通用键: start, end, theme('light'|'dark'|'split'), template, data:{...}, 可选 scale/offset_x/offset_y",
    ]
    for sc in selected:
        layout_tag = " | 支持 layout:'right'" if sc["supports_right_layout"] else ""
        lines.append(
            f"\n[{sc['id']}] ({sc['category']} · 默认 theme:{sc['recommended_theme']}{layout_tag}) {sc['title']}"
        )
        lines.append(f"  data 字段: {', '.join(sc['fields'])}")
        if sc["nested"]:
            nested_parts = [f"{k}={v}" for k, v in sc["nested"].items()]
            lines.append(f"  嵌套结构: {'; '.join(nested_parts)}")
    if unknown:
        lines.append(f"\n[提示] 未找到的内置原语（若为项目插件请查 custom_stage.js）: {', '.join(unknown)}")
    return "\n".join(lines)


def _short_headline(text: str, max_len: int = 16) -> str:
    clean = re.sub(r"[，。！？、；：,.!?;:\s]+", " ", str(text or "")).strip()
    if not clean:
        return "核心要点提炼"
    return clean if len(clean) <= max_len else clean[:max_len].rstrip()


def _split_clauses(text: str, count: int = 2) -> list[str]:
    parts = [p.strip() for p in re.split(r"[，。！？；、,!?;]+", str(text or "")) if p.strip()]
    if not parts:
        parts = ["核心动作一", "核心动作二", "核心动作三"]
    while len(parts) < count:
        parts.append(parts[-1])
    return [p[:18] for p in parts[:count]]


def build_template_seed_data(
    template_id: str,
    *,
    said: str,
    start: float,
    end: float,
    layout_right: bool = False,
    image_path: str | None = None,
    shot_idx: int = 1,
) -> dict[str, Any]:
    """为指定内置原语生成字段 100% 合法的初稿 data，供 scaffold 输出并由导演精修文案。"""
    dur = max(0.6, float(end) - float(start))
    t1 = round(start + dur * 0.22, 2)
    t2 = round(start + dur * 0.52, 2)
    t3 = round(start + dur * 0.78, 2)
    headline = _short_headline(said, 15)
    sub = _short_headline(said, 28)
    clauses = _split_clauses(said, 3)
    num_hit = re.search(r"(\d+(?:\.\d+)?)\s*(%|倍|小时|H|分钟|秒|万|千|元|次|天|个)?", said or "")
    metric_val = (num_hit.group(1) + (num_hit.group(2) or "")) if num_hit else "10×"
    metric_num = float(num_hit.group(1)) if num_hit else 10.0

    data: dict[str, Any]
    if template_id == "saas_hero_metric":
        data = {
            "icon": "★",
            "brand_title": headline,
            "subtitle": sub,
            "metric": metric_val,
            "unit": "核心量化突破",
            "convert_prefix": "实测结果",
            "accent_value": clauses[0][:10],
            "note": sub,
        }
    elif template_id == "saas_compare_flow":
        data = {
            "title": headline,
            "subtitle": sub,
            "badge_metric": "效率跃迁",
            "arrow_label": "范式升级",
            "arrow_sub": "自动化闭环",
            "left": {
                "title": "传统人工方式",
                "desc": "高频重复且耗时",
                "chip": "低效痛点",
                "items": [clauses[0], "手动反复操作易遗漏"],
                "footer": "纯人工盯屏",
                "footer_tag": "高耗时",
            },
            "right": {
                "title": "升级后的新方式",
                "desc": clauses[1],
                "chip": "核心优势",
                "items": [clauses[1], clauses[2]],
                "cta": "整套流程自动跑通",
            },
        }
    elif template_id == "saas_receipt_verdict":
        data = {
            "card_title": headline,
            "card_sub": "核心要点实测验收",
            "rows": [
                {"no": "01", "label": clauses[0], "sub": "环节一验证", "value": "通过"},
                {"no": "02", "label": clauses[1], "sub": "环节二验证", "value": "通过"},
                {"no": "03", "label": clauses[2], "sub": "环节三验证", "value": "通过"},
            ],
            "total_label": "最终定论",
            "total_value": "闭环生效",
            "kicker": "VERDICT",
            "verdict": headline,
            "highlight": headline[:6],
            "footnote": sub,
        }
    elif template_id == "saas_sidebar_showcase":
        card_a: dict[str, Any] = {"caption": clauses[0], "tag": "实测"}
        if image_path:
            card_a["image"] = image_path
        else:
            card_a["stat"] = metric_val
        data = {
            "tabs": [
                {
                    "no": "01",
                    "title": headline,
                    "cards": [card_a, {"stat": metric_val, "caption": clauses[1], "tag": "重点"}],
                    "footer": sub,
                }
            ]
        }
    elif template_id == "saas_curve_flow":
        data = {
            "title": headline,
            "subtitle": sub,
            "nodes": [
                {"badge": "01", "label": clauses[0][:10], "style": "lead"},
                {"badge": "02", "label": clauses[1][:10]},
                {"badge": "✓", "label": clauses[2][:10], "style": "accent"},
            ],
            "caption": sub,
        }
    elif template_id == "saas_window_stage":
        data = {
            "kicker": "LIVE DEMO · 实机演示",
            "model": headline,
            "giant": metric_val,
            "pill": clauses[0],
            "window_title": headline,
            "live_status": "Running · 自动执行",
            "logs": [
                {"text": clauses[0], "status": "DONE"},
                {"text": clauses[1], "status": "LIVE"},
            ],
            "footer": sub,
        }
        if image_path:
            data["image"] = image_path
    elif template_id == "floating_wing_badges":
        data = {
            "side": "right",
            "title": headline,
            "items": [
                {"tag": "01", "title": clauses[0], "sub": clauses[1]},
                {"tag": "02", "title": clauses[1], "sub": clauses[2]},
            ],
            "beats": [t1, t2],
        }
    elif template_id == "person_callout":
        data = {
            "badge": f"POINT {shot_idx:02d}",
            "title": headline,
            "highlight": headline[:6],
            "cards": [
                {"tag": "要点 01", "text": clauses[0]},
                {"tag": "要点 02", "text": clauses[1]},
            ],
            "beats": [t1, t2],
        }
    elif template_id == "kinetic_typo_stomp":
        data = {
            "lines": [clauses[0][:10], clauses[1][:10], clauses[2][:10]],
            "accent_index": 2,
            "beats": [round(start + 0.08, 2), t1, t2],
        }
    elif template_id == "kinetic_hero":
        data = {
            "eyebrow": f"CHAPTER {shot_idx:02d}",
            "title": headline,
            "highlight": headline[:6],
            "pills": [clauses[0][:10], clauses[1][:10]],
            "beats": [t1, t2],
        }
    elif template_id == "chapter_bumper":
        data = {
            "no": f"{shot_idx:02d}",
            "part_label": f"PART {shot_idx:02d}",
            "title": headline,
            "subtitle": sub,
        }
    elif template_id == "myth_buster":
        data = {
            "question": headline,
            "myths": [
                {"tag": "误区 01", "text": clauses[0]},
                {"tag": "误区 02", "text": clauses[1]},
            ],
            "setup_at": [round(start + 0.1, 2), t1],
            "strike_at": [t2, round(t2 + 0.2, 2)],
            "punch_at": t3,
            "punchline": clauses[2],
            "highlight": clauses[2][:6],
            "sub": sub,
        }
    elif template_id == "counter_equation":
        data = {
            "eyebrow": "KEY METRIC",
            "target_num": metric_num,
            "suffix": (num_hit.group(2) if (num_hit and num_hit.group(2)) else "×"),
            "title": headline,
            "chips": [clauses[0][:10], clauses[1][:10]],
            "beats": [t1, t2],
        }
    elif template_id == "editorial_stat_sheet":
        data = {
            "kicker": "DATA BRIEF",
            "model": headline,
            "value_text": metric_val,
            "note": sub,
            "sheet_title": "实测指标表",
            "status_pill": "VERIFIED",
            "rows": [
                {"label": clauses[0][:10], "val": "达标"},
                {"label": clauses[1][:10], "val": metric_val},
            ],
            "punch_at": t2,
            "punchline": clauses[2],
        }
        if image_path:
            data["image"] = image_path
    elif template_id == "atelier_title_plate":
        data = {
            "title": headline,
            "en_subtitle": "KEY INSIGHT",
            "second_line": clauses[1],
            "turn_at": t2,
        }
    elif template_id == "stamp_verdict_seal":
        data = {
            "eyebrow": "FINAL VERDICT",
            "title": headline,
            "verdict": clauses[0],
            "sub": sub,
            "seal": "结论确认",
            "stamp_at": t2,
        }
    elif template_id == "paper_balance_scale":
        data = {
            "eyebrow": "TRADEOFF",
            "title": headline,
            "winner": "right",
            "left_label": clauses[0][:10],
            "left_value": "高成本",
            "right_label": clauses[1][:10],
            "right_value": "高回报",
        }
    elif template_id == "timeline_evolution":
        data = {
            "eyebrow": "EVOLUTION",
            "title": headline,
            "nodes": [
                {"tag": "阶段 01", "title": clauses[0][:10]},
                {"tag": "阶段 02", "title": clauses[1][:10]},
                {"tag": "阶段 03", "title": clauses[2][:10]},
            ],
        }
    elif template_id == "ar_spatial_orbit_3d":
        repo_hit = re.search(r"([A-Za-z0-9_-]+/[A-Za-z0-9_.-]+)", said or "")
        badge_txt = repo_hit.group(1) if repo_hit else (clauses[0][:18] or "ai-workflow/3d-stage")
        data = {
            "images": [image_path] if image_path else [],
            "badge_text": badge_txt,
            "badge_icon": "⌘",
            "badge_at": round(start + dur * 0.56, 2),
            "portal_out": False,
        }
    elif template_id == "vision_curved_terminal_3d":
        repo_hit = re.search(r"([A-Za-z0-9_-]+/[A-Za-z0-9_.-]+)", said or "")
        skill_tag = repo_hit.group(1) if repo_hit else "ai-agent/workflow"
        data = {
            "window_title": "~/workspace",
            "context_info": headline,
            "prompt_prefix": "用 ",
            "skill_tag": skill_tag,
            "prompt_suffix": f" {clauses[0][:16]}",
            "flash_in": True,
            "steps": [
                {"text": f"加载 {skill_tag}", "status": "done"},
                {"text": clauses[1], "status": "progress", "progress_total": 10},
                {"text": f"完成 → {clauses[2][:14]}", "status": "done"},
            ],
        }
        if image_path:
            data["bg_image"] = image_path
    elif template_id == "shader_tyndall_reveal":
        data = {
            "mode": "breakdown",
            "step_no": f"{shot_idx:02d}",
            "kicker": "REALTIME SHADER",
            "title": headline,
            "subtitle": sub,
            "code_pill": "angle *= 1.0 - q; c = screen(c, bloom + rays)",
        }
        if image_path:
            data["image"] = image_path
    elif template_id == "bento_glass_stack_3d":
        data = {
            "eyebrow": f"LAYER {shot_idx:02d} · 3D STACK",
            "title": headline,
            "subtitle": sub,
            "layers": [
                {"badge": "L1", "title": clauses[0][:12], "sub": "前置感知与解析", "metric": "01"},
                {"badge": "L2", "title": clauses[1][:12], "sub": "核心处理与渲染", "metric": metric_val},
                {"badge": "L3", "title": clauses[2][:12], "sub": "高定输出与交付", "metric": "100%"},
            ],
            "beats": [round(start + 0.1, 2), t1, t2],
        }
    elif template_id == "prism_metric_monolith_3d":
        base_num = max(2.0, metric_num)
        data = {
            "eyebrow": "3D IMPACT METRIC",
            "title": headline,
            "hero_metric": metric_val,
            "unit": sub,
            "bars": [
                {"label": "传统人工", "value": round(base_num * 0.25, 1), "display": "1×", "highlight": False},
                {"label": "常规工具", "value": round(base_num * 0.55, 1), "display": "3×", "highlight": False},
                {"label": clauses[0][:8], "value": base_num, "display": metric_val, "highlight": True},
            ],
        }
    elif template_id == "kinetic_stamp_pop":
        data = {
            "variant": "stamp",
            "text": headline,
            "accent_words": [headline[:4]],
            "start_at": round(start + 0.08, 2),
            "eyebrow": f"POINT {shot_idx:02d}",
            "eyebrow_at": round(start, 2),
            "subline": sub,
            "subline_at": t2,
            "size": "xl",
            "align": "center",
            "fg": False,
        }
    elif template_id == "card_stack_3d":
        data = {
            "variant": "isometric",
            "layers": [
                {"index": "01", "label": clauses[0][:8], "kind": "media" if image_path else "text", "media": image_path or "", "title": clauses[0]},
                {"index": "02", "label": clauses[1][:8], "kind": "chart", "title": clauses[1]},
                {"index": "03", "label": clauses[2][:8], "kind": "text", "title": headline, "lines": [clauses[1], clauses[2]]},
            ],
            "top_frosted": True,
            "tilt_at": round(start + 0.15, 2),
            "separate_at": t1,
            "pills_at": t2,
            "legend": {"pos": "right"},
        }
    elif template_id == "card_flip_reveal":
        data = {
            "variant": "pair",
            "title_pill": {"text": headline, "accent": [headline[:4]]},
            "cards": [
                {
                    "front": {"index": "01", "title": clauses[0], "sub": "表象直觉"},
                    "back": {"media": image_path or "", "media_kind": "image" if image_path else "component", "label": clauses[1], "index": "01"},
                    "badge_front": "×",
                    "badge_back": "✓",
                },
                {
                    "front": {"index": "02", "title": clauses[1], "sub": "常见误区"},
                    "back": {"media": "", "media_kind": "component", "label": clauses[2], "index": "02"},
                    "badge_front": "×",
                    "badge_back": "✓",
                },
            ],
            "flip_at": t1,
            "flip_ms": 400,
            "stagger_ms": 200,
        }
    elif template_id == "framed_media_callout":
        data = {
            "clip_id": None,
            "frame_box": None,
            "variant": "pills_inside",
            "pills": [
                {"text": clauses[0][:10], "at": round(start + 0.15, 2)},
                {"text": clauses[1][:10], "at": t2},
            ],
            "chapter_tag": f"{shot_idx:02d} {headline[:8]}",
            "source_note": "实录画面",
        }
    elif template_id == "parallax_wall_hero":
        tiles: list[dict[str, Any]] = [{"kind": "stat", "text": metric_val, "sub": clauses[0][:8]}]
        if image_path:
            tiles.insert(0, {"src": image_path})
        tiles.append({"kind": "stat", "text": "100%", "sub": clauses[1][:8]})
        data = {
            "variant": "marquee",
            "tiles": tiles,
            "rows": 3,
            "angle_deg": -11,
            "eyebrow": clauses[0][:14],
            "eyebrow_at": round(start + 0.1, 2),
            "title": {"text": headline, "accent_words": [headline[:4]]},
        }
    elif template_id == "timeline_graph_flow":
        data = {
            "mode": "rail",
            "nodes": [
                {"id": "n1", "label": clauses[0][:10], "year": "01", "at": round(start + 0.1, 2)},
                {"id": "n2", "label": clauses[1][:10], "year": "02", "at": t1},
                {"id": "n3", "label": clauses[2][:10], "year": "03", "at": t2},
            ],
            "edges": [
                {"from": "n1", "to": "n2", "at": round(start + 0.2, 2), "draw_ms": 500},
                {"from": "n2", "to": "n3", "at": round(t1 + 0.1, 2), "draw_ms": 500},
            ],
            "camera": {"follow": True, "keys": []},
            "layout": "auto",
            "max_visible": 6,
        }
    elif template_id == "asymmetric_focus_morph":
        data = {
            "variant": "duo",
            "panels": [
                {"title": clauses[0][:12], "sub": sub, "media": image_path or "", "kpis": [{"label": "指标", "value": metric_val}]},
                {"title": clauses[1][:12], "sub": clauses[2], "media": "", "kpis": [{"label": "结论", "value": "优选"}]},
            ],
            "focus_keys": [{"t": round(start, 2), "focus": 0}, {"t": t2, "focus": 1}],
            "focus_w": 0.63,
            "side_w": 0.26,
            "side_opacity": 0.38,
            "morph_ms": 750,
        }
    elif template_id == "spatial_carousel_deck_3d":
        data = {
            "eyebrow": "SPATIAL SHOWCASE",
            "title": headline,
            "cards": [
                {"tag": "01", "stat": "STEP 1", "title": clauses[0][:10], "desc": sub},
                {"tag": "02", "stat": metric_val, "title": clauses[1][:10], "desc": sub},
                {"tag": "03", "stat": "DONE", "title": clauses[2][:10], "desc": sub},
            ],
        }
        if image_path:
            data["cards"][0]["image"] = image_path
    else:
        # 兜底：基于 schema 动态生成通用合法字段
        sc = get_template_schema(template_id) or {}
        flds = set(sc.get("fields") or [])
        data = {}
        if "eyebrow" in flds:
            data["eyebrow"] = f"KEY POINT {shot_idx:02d}"
        if "tag" in flds:
            data["tag"] = f"0{shot_idx}"
        if "title" in flds:
            data["title"] = headline
        if "subtitle" in flds:
            data["subtitle"] = sub
        if "text" in flds:
            data["text"] = sub
        if "verdict" in flds:
            data["verdict"] = headline
        if "steps" in flds:
            data["steps"] = (
                [{"tag": f"0{i + 1}", "title": c} for i, c in enumerate(clauses)]
                if template_id == "sticker_relay_handoff"
                else clauses
            )
        if "items" in flds and "items" not in data:
            data["items"] = [{"title": c} for c in clauses] if template_id == "bullets" else clauses
        if "beats" in flds:
            data["beats"] = [t1, t2]
        if image_path and "image" in flds:
            data["image"] = image_path

    if layout_right:
        sc = get_template_schema(template_id)
        if sc and sc.get("supports_right_layout"):
            data["layout"] = "right"
    return data
