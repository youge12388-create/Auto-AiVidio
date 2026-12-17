"""防劣质视频四道铁闸审核验收引擎（Anti-Slop 4-Gate Acceptance System）。

彻底堵死“做出垃圾还显示 QA 高分通过”的漏洞：
- 铁闸 1（静态扫雷）：扫描 storyboard / scenes.js / scenes.css，拦截无目标慢缩放、正弦波飘忽特效、非确定性时间与微软雅黑硬编码；
- 铁闸 2（浏览器 DOM 体检）：在真实 Chrome 舞台抽帧运行 __kouboInspectDom()，拦截叠字残影、PPT 装饰页眉、小字作文墙、文字裁切与字体回退；
- 铁闸 3（连续运动法医）：以 4fps 连续抽帧做 OpenCV 光流与仿射运动分析，生成运动曲线图 output/motion_profile.png，精准抓出无意义全局慢放大、飘忽往复晃动、全程微动无稳态阅读窗、死静止 PPT 与前 3 秒无钩子；
- 铁闸 4（独立盲审官 + 一票否决）：核验独立审片官出具的 output/blind_review.json 六维举证评分，任一维 < 4 分或总分 < 85 分直接一票否决阻断 render。
"""

from __future__ import annotations

import base64
import json
import math
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from PIL import Image, ImageDraw, ImageFont

from .config import ROOT_DIR, STAGE_HTML_PATH, resolve_canvas_size, resolve_ffmpeg_binaries, resolve_subtitle_font_path
from .graphics import _CHROME_ARGS, _STEP_AND_CHECK_INIT_JS, _inject_stage_plugins, resolve_stage_plugins
from .speech_sync import build_stage_speech_payload

BANNED_AIMLESS_CAMERA_KINDS = frozenset({"dolly_drift", "settle_push"})
LEGACY_ZOOM_CAMERA_KINDS = frozenset({"push_in", "pull_out", "macro_focus"})
VALID_UI_FOCUS_MODES = frozenset({
    "cursor_zoom",
    "card_pullout",
    "clean_closeup",
    "spotlight_crop",
    "chart_tour",
    "slice_relay",
})
GENERIC_COMPONENT_TAGS = frozenset({
    "div", "span", "svg", "img", "p", "section",
})
PURE_SCENE_SYMBOL_RE = re.compile(r"^(?:s|scene|shot)[_-]?\d+$", re.IGNORECASE)

BLIND_REVIEW_DIMENSIONS: tuple[tuple[str, str, float], ...] = (
    ("restraint_no_slop", "稳重与运动克制（0 瞎放大 / 0 飘忽特效 / 聚焦招式不重复晕屏）", 0.22),
    ("focus_and_hierarchy", "注意力重心与手机可读性（一帧一焦点 / 横屏界面一眼看清 / 四招轮换）", 0.20),
    ("causal_word_sync", "因果叙事与卡词精准度", 0.16),
    ("craft_and_aesthetics", "审美质感与实拍空镜融合度（真实现场代入 / 0 塑料感）", 0.18),
    ("hook_and_pacing", "前 3 秒抓力、实拍呼吸节奏与最低完播门槛（替观众省力气）", 0.14),
    ("cleanliness_readability", "画面洁净度（0 叠字 / 0 裁切 / 手机小窗零眯眼）", 0.10),
)


def _item(
    check_id: str,
    gate: str,
    severity: str,
    detail: str,
    fix_hint: str = "",
    evidence: Any = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": check_id,
        "gate": gate,
        "severity": severity,  # pass | warn | fail
        "detail": detail,
        "fix_hint": fix_hint,
    }
    if evidence is not None:
        out["evidence"] = evidence
    return out


def _collect_meta_no_edit_scene_ids(storyboard: dict[str, Any]) -> set[str]:
    """读取 meta.no_edit 中按 shot_id / scene_id / id 指定的留白幕号。"""
    meta = storyboard.get("meta") if isinstance(storyboard.get("meta"), dict) else {}
    raw = meta.get("no_edit")
    ids: set[str] = set()
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                for key in ("shot_id", "scene_id", "id"):
                    val = str(item.get(key) or "").strip()
                    if val:
                        ids.add(val)
                        break
            elif isinstance(item, str) and item.strip():
                ids.add(item.strip())
    return ids


def _read_project_code_files(proj: Path, storyboard: dict[str, Any]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """收集项目 JS/HTML 脚本与 CSS 样式文本（用于铁闸 1 静态扫雷）。"""
    js_files: list[tuple[str, str]] = []
    css_files: list[tuple[str, str]] = []
    for name in ("scenes.js", "custom_stage.js"):
        fp = proj / name
        if fp.is_file():
            js_files.append((name, fp.read_text(encoding="utf-8", errors="replace")))
    for name in ("scenes.css", "custom_stage.css"):
        fp = proj / name
        if fp.is_file():
            css_files.append((name, fp.read_text(encoding="utf-8", errors="replace")))
    for idx, sc in enumerate(storyboard.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        html_src = str(sc.get("html") or sc.get("html_src") or "").strip()
        if html_src:
            hp = (proj / html_src).resolve()
            if hp.is_file():
                js_files.append((html_src, hp.read_text(encoding="utf-8", errors="replace")))
        html_code = str(sc.get("html_code") or "").strip()
        if html_code:
            js_files.append((f"scene[{idx}].html_code", html_code))
    return js_files, css_files


def _strip_js_comments(src: str) -> str:
    src = re.sub(r"/\*[\s\S]*?\*/", " ", src)
    return src


def _extract_scene_ui_focus_plan(
    scenes: list[dict[str, Any]],
    js_files: list[tuple[str, str]],
) -> tuple[list[tuple[str, str]], list[str]]:
    """从分镜配置与 scenes.js 中识别每幕使用的横屏界面聚焦招式，以及单幕连续变焦过频的幕号。"""
    # 1. 从 JS 文件切分每个 defineScene("sid", ...) 代码块，自动识别四招调用
    code_modes_by_sid: dict[str, set[str]] = {}
    bounce_scenes: list[str] = []
    def_re = re.compile(r"""(?:KC|KouboCanvas|KouboStage)\.(?:defineScene|registerRenderer)\s*\(\s*['"]([^'"]+)['"]""")
    for _fname, raw in js_files:
        cleaned = _strip_js_comments(raw)
        matches = list(def_re.finditer(cleaned))
        for i, m in enumerate(matches):
            sid = m.group(1).strip()
            start_pos = m.start()
            end_pos = matches[i + 1].start() if i + 1 < len(matches) else len(cleaned)
            body = cleaned[start_pos:end_pos]
            modes = code_modes_by_sid.setdefault(sid, set())
            if re.search(r"\bcursorFocusZoom\s*\(", body):
                modes.add("cursor_zoom")
                # 检测单幕内是否出现过多来回变焦停靠点（>=5 个 zoom 停点易引发晕动症）
                zoom_stops = len(re.findall(r"\bzoom\s*:", body))
                if zoom_stops >= 5:
                    bounce_scenes.append(f"{sid}({zoom_stops}个变焦停点)")
            if re.search(r"\buiCardPullout\s*\(", body):
                modes.add("card_pullout")
            if re.search(r"\buiCleanCloseup\s*\(", body):
                modes.add("clean_closeup")
            if re.search(r"\buiSpotlightCrop\s*\(", body):
                modes.add("spotlight_crop")
            if re.search(r"\bchartTrackTour\s*\(", body):
                modes.add("chart_tour")
            if re.search(r"\buiSliceRelay\s*\(", body):
                modes.add("slice_relay")

    # 2. 按时间顺序汇总全片界面聚焦序列（优先真实代码识别，补充显式 ui_focus_mode 声明）
    ui_sequence: list[tuple[str, str]] = []
    ordered = sorted(scenes, key=lambda s: float(s.get("start", 0.0)))
    for idx, sc in enumerate(ordered):
        sid = str(sc.get("id") or sc.get("renderer") or f"s{idx + 1:02d}")
        ren = str(sc.get("renderer") or sid)
        declared = str(sc.get("ui_focus_mode") or "").strip().lower()
        detected = set(code_modes_by_sid.get(sid, set())) | set(code_modes_by_sid.get(ren, set()))
        if declared in VALID_UI_FOCUS_MODES:
            detected.add(declared)
        if not detected:
            continue
        # 若单幕同时含多种招式，优先记录 cursor_zoom 以便冷却锁能准确拦截重复推拉
        if "cursor_zoom" in detected:
            chosen = "cursor_zoom"
        elif declared in detected:
            chosen = declared
        else:
            chosen = sorted(detected)[0]
        ui_sequence.append((sid, chosen))
    return ui_sequence, bounce_scenes


# =============================================================================
# 铁闸 1：代码与配置静态扫雷
# =============================================================================
def run_gate1_static_code_audit(proj: Path, storyboard: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    meta = storyboard.get("meta") if isinstance(storyboard.get("meta"), dict) else {}
    scenes = [sc for sc in (storyboard.get("scenes") or []) if isinstance(sc, dict)]
    js_files, css_files = _read_project_code_files(proj, storyboard)

    # 1.1 禁用伪动态 camera_motion 检测
    bad_cams: list[str] = []
    for idx, sc in enumerate(scenes):
        sid = str(sc.get("id") or sc.get("renderer") or f"s{idx + 1:02d}")
        cm = sc.get("camera_motion")
        if not cm or cm == "none":
            continue
        cm_obj = cm if isinstance(cm, dict) else {"kind": str(cm)}
        kind = str(cm_obj.get("kind") or "").strip().lower()
        if kind in BANNED_AIMLESS_CAMERA_KINDS:
            bad_cams.append(f"{sid}:{kind}")
        elif kind in LEGACY_ZOOM_CAMERA_KINDS and not (
            isinstance(cm_obj.get("focus"), (list, tuple))
            or isinstance(cm_obj.get("target"), (list, tuple))
            or isinstance(cm_obj.get("stops"), list)
        ):
            bad_cams.append(f"{sid}:{kind}(无聚焦目标)")
    if bad_cams:
        checks.append(_item(
            "gate1_banned_camera_motion",
            "gate1",
            "fail",
            f"检测到无观察目标的禁用外层缩放/漂移: {', '.join(bad_cams)}",
            "将 camera_motion 改为 'none'，或换用带明确 focusX/focusY 与停稳阅读窗的 directedCamera",
            bad_cams,
        ))
    else:
        checks.append(_item("gate1_banned_camera_motion", "gate1", "pass", "未发现禁用的无目标外层慢缩放或正弦漂移"))

    # 1.2 自动画框呼吸缩放检测
    if meta.get("auto_camera_motion") is True:
        checks.append(_item(
            "gate1_auto_zoom_enabled",
            "gate1",
            "fail",
            "meta.auto_camera_motion 被显式设为 true，会强制触发无观察目标的交替画框缩放",
            "删除 meta.auto_camera_motion 或设为 false，需要推进时使用明确的 focus_zooms / directedCamera",
        ))
    else:
        checks.append(_item("gate1_auto_zoom_enabled", "gate1", "pass", "未开启无目标自动画框呼吸缩放"))

    # 1.3 Math.sin / Math.cos 飘忽特效扫描（排除显式标注的波形/圆周几何）
    sin_hits: list[str] = []
    nondet_hits: list[str] = []
    yahei_hits: list[str] = []
    neon_hits: int = 0
    cue_calls = 0

    sin_motion_re = re.compile(
        r"(?:translate|scale|rotate|top|left|marginTop|marginLeft|offsetY|offsetX|float|bob|drift|breathe|pulse|wobble)[^\n;]{0,120}Math\.(?:sin|cos)\s*\(|"
        r"Math\.(?:sin|cos)\s*\([^\n;]{0,80}(?:localT|ctx\.t|\bt\b)[^\n;]{0,80}\)[^\n;]{0,120}(?:px|deg|translate|scale|rotate)",
        re.IGNORECASE,
    )
    nondet_re = re.compile(r"\b(?:Date\.now|performance\.now|Math\.random|setTimeout|setInterval|requestAnimationFrame)\s*\(")
    yahei_primary_re = re.compile(r"""font-?family\s*[:=]\s*['"]?\s*(?:['"]?Microsoft\s+YaHei|微软雅黑)""", re.IGNORECASE)
    neon_re = re.compile(r"box-shadow\s*[:=][^;\n]*0\s+0\s+(?:[2-9]\d|\d{3})px\s+rgba?\([^)]*(?:0\.[4-9]|1\))", re.IGNORECASE)
    cue_re = re.compile(r"\bctx\.(?:cue|cueRaw|cueSpan|beat)\s*\(")

    for fname, raw in js_files:
        cleaned = _strip_js_comments(raw)
        cue_calls += len(cue_re.findall(cleaned))
        for lineno, line in enumerate(raw.splitlines(), start=1):
            if "koubo-allow-trig" in line:
                continue
            s_line = line.strip()
            if s_line.startswith("//") or s_line.startswith("*"):
                continue
            if sin_motion_re.search(line):
                sin_hits.append(f"{fname}:{lineno}: {s_line[:80]}")
            if nondet_re.search(line):
                nondet_hits.append(f"{fname}:{lineno}: {s_line[:80]}")
            if yahei_primary_re.search(line):
                yahei_hits.append(f"{fname}:{lineno}")
            if neon_re.search(line):
                neon_hits += 1

    for fname, raw in css_files:
        for lineno, line in enumerate(raw.splitlines(), start=1):
            if yahei_primary_re.search(line):
                yahei_hits.append(f"{fname}:{lineno}")
            if neon_re.search(line):
                neon_hits += 1

    if sin_hits:
        checks.append(_item(
            "gate1_sinusoidal_float",
            "gate1",
            "fail",
            f"检测到 {len(sin_hits)} 处疑似 Math.sin/cos 驱动的飘忽晃动或呼吸缩放",
            "删除正弦波飘浮/呼吸缩放，改用 KC.settle 无过冲落定（若是合法声波/轨道几何，可在该行标注 // koubo-allow-trig）",
            sin_hits[:6],
        ))
    else:
        checks.append(_item("gate1_sinusoidal_float", "gate1", "pass", "未发现正弦波飘忽或呼吸缩放特效"))

    if nondet_hits:
        checks.append(_item(
            "gate1_nondeterministic_time",
            "gate1",
            "fail",
            f"检测到 {len(nondet_hits)} 处非确定性时间/随机调用（会导致渲染抖动或抽帧不一致）",
            "所有动效必须改为 ctx.localT / ctx.t 的纯函数，禁用 Math.random / Date.now / setTimeout",
            nondet_hits[:6],
        ))
    else:
        checks.append(_item("gate1_nondeterministic_time", "gate1", "pass", "所有场景脚本满足 100% 确定性时间铁律"))

    if yahei_hits:
        checks.append(_item(
            "gate1_yahei_primary_font",
            "gate1",
            "fail",
            f"检测到 {len(yahei_hits)} 处把微软雅黑作为主字体硬编码: {', '.join(yahei_hits[:4])}",
            "使用舞台内置精工字体 KouboSans (MiSans) / KouboDisplay (锐字真言) / KouboMono",
            yahei_hits[:6],
        ))
    else:
        checks.append(_item("gate1_yahei_primary_font", "gate1", "pass", "未硬编码微软雅黑主字体"))

    if neon_hits >= 5:
        checks.append(_item(
            "gate1_neon_slop",
            "gate1",
            "warn",
            f"检测到 {neon_hits} 处强发光 box-shadow，存在廉价 AI 霓虹边框风风险",
            "改用无描边柔和自然投影（.kb-surface）或局部 Spotlight 压暗聚光",
        ))
    else:
        checks.append(_item("gate1_neon_slop", "gate1", "pass", "投影克制，无霓虹发光堆砌"))

    scenes_with_cues = sum(1 for sc in scenes if sc.get("speech_cues"))
    if scenes_with_cues >= 3 and js_files and cue_calls == 0:
        checks.append(_item(
            "gate1_blind_timing",
            "gate1",
            "warn",
            f"分镜已配置 {scenes_with_cues} 幕 speech_cues，但场景脚本中未发现任何 ctx.cue/cueRaw/cueSpan 调用，疑似盲猜秒数",
            "使用 ctx.cue('触发词') 或 ctx.cueRaw('触发词') 让动画精准绑定人声出口点",
        ))
    else:
        checks.append(_item("gate1_blind_timing", "gate1", "pass", f"语音锚点绑定正常（检测到 {cue_calls} 处 cue 调用）"))

    # 1.4 横屏界面聚焦“防全片鼠标放大重复”冷却锁（确保四招工具箱健康轮换，绝不矫枉过正）
    ui_seq, bounce_scenes = _extract_scene_ui_focus_plan(scenes, js_files)
    consec_cursor_pairs: list[str] = []
    for (s_prev, m_prev), (s_cur, m_cur) in zip(ui_seq, ui_seq[1:]):
        if m_prev == "cursor_zoom" and m_cur == "cursor_zoom":
            consec_cursor_pairs.append(f"{s_prev}→{s_cur}")
    cursor_cnt = sum(1 for _, m in ui_seq if m == "cursor_zoom")
    distinct_ui_modes = sorted({m for _, m in ui_seq})
    over_dominant_cursor = (
        (len(ui_seq) >= 4 and (cursor_cnt / len(ui_seq)) > 0.50 + 1e-6)
        or (cursor_cnt >= 3 and len(distinct_ui_modes) == 1)
    )

    if consec_cursor_pairs or over_dominant_cursor:
        reasons: list[str] = []
        if consec_cursor_pairs:
            reasons.append(f"相邻界面幕连续重复使用鼠标跟焦放大: {', '.join(consec_cursor_pairs[:4])}")
        if over_dominant_cursor:
            reasons.append(f"鼠标跟焦放大占全部界面幕 {cursor_cnt}/{len(ui_seq)}（超过 50% 疲劳上限，当前仅用 {distinct_ui_modes}）")
        checks.append(_item(
            "gate1_ui_focus_variety_cooldown",
            "gate1",
            "fail",
            "界面聚焦招式触发防重复冷却锁 — " + "；".join(reasons),
            "在四招工具箱之间轮换：cursorFocusZoom（鼠标跟焦推近）/ uiCardPullout（局部卡片剥离）/ uiCleanCloseup（去噪特写重绘）/ uiSpotlightCrop（局部大构图聚光），禁止连续两段界面都做鼠标缩放",
            {"ui_sequence": ui_seq, "consecutive_cursor_zoom": consec_cursor_pairs},
        ))
    else:
        seq_summary = ", ".join(f"{s}:{m}" for s, m in ui_seq[:8]) if ui_seq else "无界面聚焦幕"
        checks.append(_item(
            "gate1_ui_focus_variety_cooldown",
            "gate1",
            "pass",
            f"界面聚焦招式轮换健康（共 {len(ui_seq)} 幕界面，使用 {len(distinct_ui_modes)} 种招式，0 连续重复鼠标缩放；{seq_summary}）",
        ))

    if bounce_scenes:
        checks.append(_item(
            "gate1_cursor_zoom_bounce",
            "gate1",
            "warn",
            f"检测到单幕鼠标跟焦变焦停靠点过多（易引发晕动感）: {', '.join(bounce_scenes[:4])}",
            "单幕建议只推近 1 次（至多 1 次小幅平推），或改用 chartTrackTour（单次进局轨道漫游）/ uiSliceRelay（切片破屏接力）",
            bounce_scenes,
        ))

    # 1.5 原录屏自带鼠标与合成假光标静态冲突检查（彻底杜绝“双鼠标打架”）
    native_cursor_scenes: set[str] = set()
    ev_map = meta.get("material_evidence_map") if isinstance(meta.get("material_evidence_map"), list) else []
    native_cursor_srcs = {
        str(e.get("src") or "").replace("\\", "/").lower()
        for e in ev_map
        if isinstance(e, dict) and e.get("has_native_cursor") is True and str(e.get("src") or "").strip()
    }
    for idx, sc in enumerate(scenes):
        sid = str(sc.get("id") or sc.get("renderer") or f"s{idx + 1:02d}")
        sc_data = sc.get("data") if isinstance(sc.get("data"), dict) else {}
        if sc.get("has_native_cursor") is True or sc_data.get("has_native_cursor") is True:
            native_cursor_scenes.add(sid)
            continue
        if native_cursor_srcs:
            dumped = json.dumps(sc_data, ensure_ascii=False).replace("\\", "/").lower()
            if any(ns and Path(ns).name in dumped for ns in native_cursor_srcs):
                native_cursor_scenes.add(sid)

    double_cursor_code_hits: list[str] = []
    if native_cursor_scenes:
        def_re_nc = re.compile(r"""(?:KC|KouboCanvas|KouboStage)\.(?:defineScene|registerRenderer)\s*\(\s*['"]([^'"]+)['"]""")
        for _fname, raw in js_files:
            cleaned = _strip_js_comments(raw)
            matches = list(def_re_nc.finditer(cleaned))
            for i, m in enumerate(matches):
                sid = m.group(1).strip()
                if sid not in native_cursor_scenes:
                    continue
                body = cleaned[m.start() : (matches[i + 1].start() if i + 1 < len(matches) else len(cleaned))]
                if re.search(r"\bcursorFocusZoom\s*\(", body) and not re.search(r"showCursor\s*:\s*false", body):
                    double_cursor_code_hits.append(f"{sid}(原录屏自带鼠标却未关闭 showCursor)")
                elif re.search(r"kb-cursor|kb-focus-cursor|kouboSyntheticCursor", body):
                    double_cursor_code_hits.append(f"{sid}(原录屏自带鼠标却绘制了合成光标)")
    if double_cursor_code_hits:
        checks.append(_item(
            "gate1_native_cursor_conflict",
            "gate1",
            "fail",
            f"检测到双鼠标打架风险: {'; '.join(double_cursor_code_hits[:4])}",
            "原录屏自带鼠标时禁止再叠加假光标，设置 showCursor: false 或改用 uiSliceRelay / 稳态大裁切聚光",
            double_cursor_code_hits,
        ))
    else:
        checks.append(_item("gate1_native_cursor_conflict", "gate1", "pass", "未发现原录屏鼠标与合成光标冲突"))

    # 1.6 活水增量组件防偷懒检查（允许自由复用成熟旧组件，但真实成片必须实打实产出并上屏至少 1 个新组件/新表现）
    duration_est = float(meta.get("duration") or 0.0)
    if duration_est <= 0.0 and scenes:
        duration_est = max(float(sc.get("end", 0.0)) for sc in scenes)
    meta_no_edit_ids = _collect_meta_no_edit_scene_ids(storyboard)
    has_authored_content = any(
        isinstance(sc, dict)
        and not bool(sc.get("no_edit"))
        and str(sc.get("id") or sc.get("renderer") or "").strip() not in meta_no_edit_ids
        for sc in scenes
    )
    enforce_comp_inc = (
        bool(meta.get("require_new_components"))
        or (
            duration_est >= 25.0
            and len(scenes) >= 4
            and has_authored_content
            and not bool(meta.get("skip_increment_check"))
        )
    )
    declared_new_comps = meta.get("new_components") if isinstance(meta.get("new_components"), list) else []
    all_js_blob = "\n".join(_strip_js_comments(raw) for _fn, raw in js_files)
    verified_new_comps: list[str] = []
    hollow_new_comps: list[str] = []
    for item in declared_new_comps:
        if isinstance(item, str):
            cname = item.strip()
            call_sym = cname
        elif isinstance(item, dict):
            cname = str(item.get("name") or item.get("id") or "").strip()
            call_sym = str(item.get("symbol") or item.get("renderer") or cname).strip()
        else:
            continue
        if not cname:
            continue
        # 核验该新组件/新机制确实在本片 JS 代码中有边界完整的真实调用或函数定义，拒绝空壳/子串蒙混
        used_in_js = False
        if call_sym and len(call_sym) >= 2 and call_sym.lower() not in GENERIC_COMPONENT_TAGS and not PURE_SCENE_SYMBOL_RE.fullmatch(call_sym):
            sym_esc = re.escape(call_sym)
            call_or_def_re = re.compile(
                r"(?:function\s+" + sym_esc + r"(?![A-Za-z0-9_$])\s*\("
                r"|(?<![A-Za-z0-9_$])(?:const|let|var)\s+" + sym_esc + r"(?![A-Za-z0-9_$])"
                r"|\." + sym_esc + r"\s*\("
                r"|(?<![A-Za-z0-9_$])" + sym_esc + r"\s*\()"
            )
            used_in_js = bool(call_or_def_re.search(all_js_blob))
        if used_in_js:
            verified_new_comps.append(cname)
        else:
            hollow_new_comps.append(cname)

    if enforce_comp_inc:
        if hollow_new_comps:
            checks.append(_item(
                "gate1_new_component_increment",
                "gate1",
                "fail",
                f"申报的新组件未在成片代码/分镜中实际使用（禁止空壳凑数）: {', '.join(hollow_new_comps[:4])}",
                "确保 meta.new_components 申报的新视觉组件真实调用并渲染在本片核心段落中",
                {"verified": verified_new_comps, "hollow": hollow_new_comps},
            ))
        elif len(verified_new_comps) < 1:
            checks.append(_item(
                "gate1_new_component_increment",
                "gate1",
                "fail",
                "本片未申报并实装任何新视觉组件/新镜头表现（允许自由复用旧组件，但每片必须至少产出 1 个新组件防偷懒）",
                "为本片量身新做至少 1 个新视觉组件或交互机制（如 chartTrackTour / uiSliceRelay 或项目专属新组件），并在 meta.new_components 中登记实际调用符号",
            ))
        else:
            checks.append(_item(
                "gate1_new_component_increment",
                "gate1",
                "pass",
                f"组件活水增量校验通过（旧组件自由复用 + 本片实装 {len(verified_new_comps)} 个新组件: {', '.join(verified_new_comps[:4])}）",
                evidence={"verified_new_components": verified_new_comps},
            ))
    else:
        checks.append(_item(
            "gate1_new_component_increment",
            "gate1",
            "pass",
            f"短测试片跳过组件增量门槛（已实装新组件: {', '.join(verified_new_comps) if verified_new_comps else '未申报'}）",
        ))

    fails = [c for c in checks if c["severity"] == "fail"]
    return {
        "gate": "gate1_static_code",
        "status": "fail" if fails else "pass",
        "fail_count": len(fails),
        "warn_count": sum(1 for c in checks if c["severity"] == "warn"),
        "verified_new_components": verified_new_comps,
        "checks": checks,
    }


# =============================================================================
# 铁闸 2（DOM 布局体检） + 铁闸 3（连续运动法医体检）
# =============================================================================
def _build_scene_probe_times(
    scenes: list[dict[str, Any]],
    *,
    no_edit_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """为每幕选取 OPEN / ACTION / HOLD / LATE 四个 DOM 体检时刻。"""
    probes: list[dict[str, Any]] = []
    meta_no_edit_ids = no_edit_ids or set()
    for idx, sc in enumerate(scenes):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", st + 1.0))
        dur = max(0.1, ed - st)
        sid = str(sc.get("id") or sc.get("renderer") or f"s{idx + 1:02d}")
        cues = sc.get("speech_cues") if isinstance(sc.get("speech_cues"), list) else []
        cue_t = None
        for c in cues:
            if isinstance(c, dict) and c.get("t") is not None:
                ct = float(c["t"])
                if st + 0.25 <= ct <= ed - 0.25:
                    cue_t = ct
                    break
        pts = [
            ("OPEN", st + min(0.22, dur * 0.12)),
            ("ACTION", cue_t + 0.18 if cue_t is not None else st + dur * 0.42),
            ("HOLD", st + dur * 0.72),
            ("LATE", max(st + 0.05, ed - min(0.22, dur * 0.10))),
        ]
        for phase, t in pts:
            probes.append({
                "scene_index": idx,
                "scene_id": sid,
                "phase": phase,
                "t": round(max(st, min(ed - 0.02, t)), 3),
                "no_edit": bool(sc.get("no_edit", False)) or sid in meta_no_edit_ids,
                "is_real_ui_overview": bool(sc.get("is_real_ui_overview", False)),
                "is_minimal_quote": bool(sc.get("is_minimal_quote", False)),
            })
    return probes


def _estimate_affine_motion(prev_gray: np.ndarray, cur_gray: np.ndarray) -> tuple[float, float, float]:
    """用 LK 光流 + 局部仿射拟合估算相邻两帧的全局 (scale, dx, dy)。"""
    pts = cv2.goodFeaturesToTrack(prev_gray, maxCorners=90, qualityLevel=0.02, minDistance=10, blockSize=5)
    if pts is None or len(pts) < 8:
        return 1.0, 0.0, 0.0
    nxt, status, _ = cv2.calcOpticalFlowPyrLK(prev_gray, cur_gray, pts, None, winSize=(15, 15), maxLevel=2)
    if nxt is None or status is None:
        return 1.0, 0.0, 0.0
    good_prev = pts[status.ravel() == 1]
    good_nxt = nxt[status.ravel() == 1]
    if len(good_prev) < 6:
        return 1.0, 0.0, 0.0
    mat, inliers = cv2.estimateAffinePartial2D(good_prev, good_nxt, method=cv2.RANSAC, ransacReprojThreshold=2.5)
    if mat is None or inliers is None or int(np.sum(inliers)) < max(5, int(len(good_prev) * 0.45)):
        return 1.0, 0.0, 0.0
    a, b, tx = float(mat[0, 0]), float(mat[0, 1]), float(mat[0, 2])
    ty = float(mat[1, 2])
    scale = math.hypot(a, b)
    if not (0.85 <= scale <= 1.18):
        return 1.0, 0.0, 0.0
    return scale, tx, ty


def _render_motion_profile_chart(
    out_path: Path,
    times: list[float],
    diffs: list[float],
    scales: list[float],
    scenes: list[dict[str, Any]],
    scene_verdicts: list[dict[str, Any]],
) -> None:
    """绘制清晰美观的暗底运动法医曲线图 output/motion_profile.png（供独立盲审官一眼看懂节奏健康度）。"""
    w, h = 1440, 560
    img = np.full((h, w, 3), (20, 22, 28), dtype=np.uint8)
    pad_l, pad_r, pad_t, pad_b = 74, 36, 54, 64
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    max_t = max(1.0, float(times[-1]) if times else 1.0)

    def tx_px(t: float) -> int:
        return int(round(pad_l + (max(0.0, min(max_t, t)) / max_t) * plot_w))

    # 顶栏标题
    cv2.putText(
        img,
        "KOUBO MOTION FORENSICS  |  Cyan: Frame Diff  |  Amber: Global Scale Drift  |  Green: Reading Hold",
        (pad_l, 32),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.58,
        (232, 236, 245),
        1,
        cv2.LINE_AA,
    )

    # 场景背景分隔带与健康底色
    verdict_by_idx = {v["scene_index"]: v for v in scene_verdicts}
    for idx, sc in enumerate(scenes):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", st + 1.0))
        x0, x1 = tx_px(st), tx_px(ed)
        v = verdict_by_idx.get(idx, {})
        has_bad = bool(v.get("violations"))
        bg_col = (28, 22, 42) if has_bad else ((26, 29, 36) if idx % 2 == 0 else (22, 25, 31))
        cv2.rectangle(img, (x0, pad_t), (x1, pad_t + plot_h), bg_col, -1)
        cv2.line(img, (x0, pad_t), (x0, pad_t + plot_h), (58, 64, 78), 1)
        sid = str(sc.get("id") or f"s{idx + 1:02d}")
        lbl_col = (110, 115, 255) if has_bad else (180, 192, 210)
        cv2.putText(img, sid, (x0 + 6, pad_t + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.45, lbl_col, 1, cv2.LINE_AA)

    # 网格参考线
    for frac, lbl in ((0.0, "0%"), (0.25, "12%"), (0.5, "25%"), (1.0, "50%+")):
        yy = int(round(pad_t + plot_h * (1.0 - frac)))
        cv2.line(img, (pad_l, yy), (pad_l + plot_w, yy), (42, 46, 56), 1)
        cv2.putText(img, lbl, (12, yy + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (130, 140, 158), 1, cv2.LINE_AA)

    # 绿色稳定阅读窗高亮底条（frame_diff < 0.004）
    for i in range(1, len(times)):
        if diffs[i] < 0.004:
            cv2.rectangle(img, (tx_px(times[i - 1]), pad_t + plot_h - 10), (tx_px(times[i]), pad_t + plot_h), (90, 210, 130), -1)

    # 青色帧间变化曲线
    pts_diff = []
    for t, d in zip(times, diffs):
        y = int(round(pad_t + plot_h * (1.0 - min(1.0, d / 0.50))))
        pts_diff.append((tx_px(t), y))
    if len(pts_diff) >= 2:
        cv2.polylines(img, [np.array(pts_diff, dtype=np.int32)], False, (240, 200, 70), 2, cv2.LINE_AA)

    # 琥珀色全局缩放偏移曲线（中线为 1.0，偏移 ±0.01 映射上下）
    mid_y = pad_t + int(plot_h * 0.35)
    pts_sc = []
    for t, s in zip(times, scales):
        dev = max(-0.015, min(0.015, s - 1.0))
        y = int(round(mid_y - (dev / 0.015) * (plot_h * 0.25)))
        pts_sc.append((tx_px(t), y))
    if len(pts_sc) >= 2:
        cv2.polylines(img, [np.array(pts_sc, dtype=np.int32)], False, (80, 195, 255), 1, cv2.LINE_AA)

    # X 轴时间刻度
    step_s = 5.0 if max_t <= 60 else 10.0
    cur_s = 0.0
    while cur_s <= max_t + 0.01:
        xx = tx_px(cur_s)
        cv2.line(img, (xx, pad_t + plot_h), (xx, pad_t + plot_h + 6), (120, 130, 145), 1)
        cv2.putText(img, f"{cur_s:.0f}s", (xx - 12, pad_t + plot_h + 24), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (165, 175, 190), 1, cv2.LINE_AA)
        cur_s += step_s

    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".png", img)
    if ok:
        out_path.write_bytes(buf.tobytes())


def _load_pil_cn_font(size: int = 16) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        fp = resolve_subtitle_font_path("capsule_dark")
        if fp and Path(fp).is_file():
            return ImageFont.truetype(str(fp), size=size)
    except Exception:
        pass
    return ImageFont.load_default()


def _analyze_frame_lower_void(bgr: np.ndarray) -> dict[str, Any]:
    """检测暗底画面下半内容区（字幕上方 y=45%..80%）是否存在大片空黑干等区。"""
    if bgr is None or bgr.size == 0:
        return {"is_void": False, "dark_ratio": 0.0, "std": 0.0, "upper_bright_ratio": 0.0}
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    upper = gray[int(h * 0.08) : int(h * 0.42), int(w * 0.06) : int(w * 0.94)]
    lower = gray[int(h * 0.46) : int(h * 0.80), int(w * 0.10) : int(w * 0.90)]
    if upper.size == 0 or lower.size == 0:
        return {"is_void": False, "dark_ratio": 0.0, "std": 0.0, "upper_bright_ratio": 0.0}
    dark_ratio = float(np.mean(lower < 34))
    low_std = float(np.std(lower))
    upper_bright = float(np.mean(upper > 58))
    upper_mean = float(np.mean(upper))
    # 仅针对深色界面场景（上方已有亮字/卡片，下方几乎一整片纯黑无信息）
    is_void = (upper_mean < 120.0) and (upper_bright >= 0.035) and (dark_ratio >= 0.90) and (low_std <= 9.5)
    return {
        "is_void": bool(is_void),
        "dark_ratio": round(dark_ratio, 3),
        "std": round(low_std, 2),
        "upper_bright_ratio": round(upper_bright, 3),
    }


def _detect_unmagnified_blue_spotlight_frame(bgr: np.ndarray) -> dict[str, Any]:
    """针对已渲染成片帧：检测是否在缩小角落或宽图小局部上套了蓝/亮色细框却未真正放大。"""
    if bgr is None or bgr.size == 0:
        return {"flagged": False, "reason": ""}
    h, w = bgr.shape[:2]
    # 定位高饱和蓝色边框像素（典型 spotlight ring: B 高、R 低、B-R 差值明显）
    b_ch = bgr[:, :, 0].astype(np.int16)
    g_ch = bgr[:, :, 1].astype(np.int16)
    r_ch = bgr[:, :, 2].astype(np.int16)
    blue_mask = ((b_ch > 145) & (b_ch - r_ch > 58) & (g_ch > 65)).astype(np.uint8) * 255
    # 屏蔽底部字幕带
    blue_mask[int(h * 0.83) :, :] = 0
    cnts, _ = cv2.findContours(blue_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in cnts:
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw < int(w * 0.09) or bh < int(h * 0.032):
            continue
        # 检验是否为空心边框（框内蓝色占比低，说明是细描边空心框而非实心蓝色色块/柱子）
        roi_mask = blue_mask[y : y + bh, x : x + bw]
        fill_ratio = float(np.mean(roi_mask > 0))
        if fill_ratio > 0.36:
            continue
        w_ratio = bw / max(1.0, float(w))
        h_ratio = bh / max(1.0, float(h))
        # 情况 1：画了一个很小的细蓝框（宽度 < 26% 或高度 < 13%），说明原图根本没放大就把观众视线圈向蚂蚁小字
        if w_ratio < 0.28 or h_ratio < 0.13:
            return {
                "flagged": True,
                "reason": f"检测到极小聚光蓝框({bw}x{bh}, 仅占画幅 {w_ratio:.0%}x{h_ratio:.0%})，原图未真放大，手机端无法看清",
                "bbox": [int(x), int(y), int(bw), int(bh)],
            }
        # 情况 2：半屏角落里的暗底界面框（如 00:01 右侧 30%x45% 的暗灰录屏蓝框），框内平均亮度极暗且偏居角落
        roi_gray = cv2.cvtColor(bgr[y : y + bh, x : x + bw], cv2.COLOR_BGR2GRAY)
        bright_text_ratio = float(np.mean(roi_gray > 140))
        if w_ratio < 0.36 and h_ratio < 0.56 and bright_text_ratio < 0.018:
            return {
                "flagged": True,
                "reason": f"检测到偏角暗底小框聚焦({bw}x{bh}, 亮字像素仅 {bright_text_ratio:.1%})，缩在半屏未放大",
                "bbox": [int(x), int(y), int(bw), int(bh)],
            }
    return {"flagged": False, "reason": ""}


_PAYOFF_UNITS = r"倍|%|％|分|回|次|点|万|亿|年|元|美元|小时|天|x|×"
_PAYOFF_TOKEN_RE = re.compile(
    rf"(?:\d+(?:\.\d+)?\s*(?:{_PAYOFF_UNITS})"
    rf"|[零〇一二两三四五六七八九十百千万亿]+(?:{_PAYOFF_UNITS})"
    r"|对比|相比|比起|相当于|等于|恰恰相反|相反|反而|然而|但是|可是|却|不如|差距|差了|翻了?|超过"
    r"|腰斩|暴涨|暴跌|涨了|跌了|省下|更贵|更便宜|最高|最低|冠军|榜首|垫底|第一)",
    re.IGNORECASE,
)
_PAYOFF_CONTRAST_RE = re.compile(
    r"对比|相比|比起|相当于|等于|恰恰相反|相反|反而|然而|但是|可是|却|不如|差距|差了|翻了?|超过"
    r"|腰斩|暴涨|暴跌|涨了|跌了|只要|仅需|只贵|只花|省下|更贵|更便宜|最高|最低|冠军|榜首|垫底|第一"
    r"|够.{0,6}(?:跑|用|买|换)|倍|回|次|%|％|x|×",
    re.IGNORECASE,
)


def _looks_like_payoff_contrast(text: str) -> bool:
    return bool(_PAYOFF_CONTRAST_RE.search(str(text or "")))


def _extract_expected_numeric_tokens(text: str) -> list[str]:
    """从口播台词中抽取明确的非零阿拉伯数字（用于核查是否滞后停留在 0.0 / ??）。"""
    out: list[str] = []
    for m in re.finditer(r"(?<![A-Za-z0-9\.])(\d+(?:\.\d+)?)(?:\s*(?:%|倍|x|×|分|回|点))?", str(text or "")):
        raw = m.group(1)
        try:
            if float(raw) > 0.0:
                out.append(raw)
        except Exception:
            pass
    return out


def _build_payoff_probe_points(
    proj: Path,
    storyboard: dict[str, Any],
    duration: float,
) -> list[dict[str, Any]]:
    """生成全片《关键台词秒级验货点》：优先读取 payoff_manifest，并自动补充字幕中所有关键数字/名词/对比句。"""
    meta = storyboard.get("meta") if isinstance(storyboard.get("meta"), dict) else {}
    manifest = storyboard.get("payoff_manifest") or meta.get("payoff_manifest") or []
    points: list[dict[str, Any]] = []
    used_times: list[float] = []

    def _add_point(pt: dict[str, Any]) -> None:
        t_val = float(pt.get("t", -1.0))
        if t_val < 0.0 or t_val > max(0.2, duration):
            return
        if pt["source"] == "auto_subtitle" and any(abs(t_val - ut) < 0.75 for ut in used_times):
            return
        used_times.append(t_val)
        points.append(pt)

    for idx, item in enumerate(manifest):
        if not isinstance(item, dict):
            continue
        t_raw = item.get("at_sec") if item.get("at_sec") is not None else item.get("t")
        if t_raw is None:
            continue
        txt = str(item.get("spoken") or item.get("at_word") or item.get("label") or f"关键点#{idx + 1}").strip()
        exp_toks = [str(x).strip() for x in (item.get("expected_tokens") or []) if str(x).strip()]
        _add_point({
            "t": round(float(t_raw), 3),
            "label": str(item.get("label") or item.get("at_word") or txt[:18]).strip(),
            "spoken": txt,
            "expected_tokens": exp_toks,
            "check_void": bool(item.get("check_void")) or _looks_like_payoff_contrast(txt),
            "source": "manifest",
        })

    # 明确规划的动作逐项验收，不能被附近的数字或同一镜头的其他动作合并。
    for sc in storyboard.get("scenes") or []:
        if sc.get("no_edit"):
            continue
        start, end = float(sc.get("start", 0)), float(sc.get("end", duration))
        cues = sc.get("speech_cues") or []
        for i, cue in enumerate(cues):
            if cue.get("t") is None:
                continue
            label = str(cue.get("at_word") or cue.get("id") or sc.get("id"))
            visual = cue.get("visual") or {}
            t = max(start, float(cue["t"]))
            prev = float(cues[i-1].get("t") or start) if i else start
            span = min(float(cue.get("duration") or .48), max(0, t-prev)*.8)
            motion_times = []
            if visual and visual.get("kind") != "word":
                if i == 0 and t-start < .08:
                    stop = float(cues[1].get("t") or end) if len(cues)>1 else end
                    span = min(.42, (stop-start)*.5)
                    motion_times = [start + span*.08, start + span*.8]
                else:
                    motion_times = [t-span*.64, t-span*.22]
            _add_point({
                "t": t, "label": label, "spoken": label, "motion_times": motion_times,
                "expected_tokens": [visual["label"]] if visual.get("label") else [],
                "cue_id": cue.get("id"), "source": "cue", "check_void": False,
            })
        if not any(start <= t < end for t in used_times) and sc.get("said"):
            _add_point({"t": start + (end - start) * .72, "label": str(sc.get("id")),
                        "spoken": sc["said"], "source": "scene", "expected_tokens": []})

    # 自动从 subtitles.json 补全所有含关键数字/模型名/对比结论的台词落点（取句中偏后 72% 时刻，即关键数字应已落稳）
    sub_path = proj / "subtitles.json"
    if sub_path.is_file():
        try:
            subs = json.loads(sub_path.read_text(encoding="utf-8"))
        except Exception:
            subs = []
        if isinstance(subs, list):
            for ln in subs:
                if not isinstance(ln, dict):
                    continue
                txt = str(ln.get("text") or "").strip()
                if not txt:
                    continue
                m = _PAYOFF_TOKEN_RE.search(txt)
                if not m:
                    continue
                st = float(ln.get("start", 0.0))
                ed = float(ln.get("end", st + 1.2))
                t_probe = round(min(max(0.15, st + (ed - st) * 0.72), max(0.2, duration - 0.05)), 2)
                nums = _extract_expected_numeric_tokens(txt)
                _add_point({
                    "t": t_probe,
                    "label": m.group(0).strip()[:18],
                    "spoken": txt,
                    "expected_tokens": nums[:2],
                    "check_void": _looks_like_payoff_contrast(txt),
                    "source": "auto_subtitle",
                })

    points.sort(key=lambda p: p["t"])
    return points


def _render_payoff_audit_sheet(
    out_path: Path,
    tiles: list[dict[str, Any]],
    *,
    title: str = "关键台词秒级实帧验货单（真实 360px 手机竖屏观看宽度）",
) -> None:
    """将全片关键台词精确秒数的真实画面缩至 360px 手机宽度，带清晰中文字体标注拼图。"""
    if not tiles:
        return
    h, w = tiles[0]["bgr"].shape[:2]
    tile_w, tile_h = 360, round(360*h/w)
    cols = min(4, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    pad, head_h, top_bar = 12, 46, 44
    gw = cols * tile_w + (cols + 1) * pad
    gh = top_bar + rows * (tile_h + head_h) + (rows + 1) * pad
    img_pil = Image.new("RGB", (gw, gh), (15, 19, 28))
    draw = ImageDraw.Draw(img_pil)
    f_title = _load_pil_cn_font(20)
    f_head = _load_pil_cn_font(14)
    f_sub = _load_pil_cn_font(12)

    fail_cnt = sum(1 for t in tiles if t.get("status") == "fail")
    title_col = (248, 113, 113) if fail_cnt > 0 else (110, 231, 183)
    draw.text((pad, 10), f"{title}  |  共 {len(tiles)} 处关键点 · 阻断 {fail_cnt} 处", fill=title_col, font=f_title)

    for idx, item in enumerate(tiles):
        r, c = idx // cols, idx % cols
        x0 = pad + c * (tile_w + pad)
        y0 = top_bar + pad + r * (tile_h + head_h + pad)
        status = str(item.get("status") or "pass")
        border_col = (239, 68, 68) if status == "fail" else ((251, 191, 36) if status == "warn" else (52, 211, 153))
        bg_hdr = (69, 20, 28) if status == "fail" else ((55, 42, 16) if status == "warn" else (18, 42, 34))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + head_h], fill=bg_hdr)
        t_sec = float(item.get("t", 0.0))
        mm, ss = int(t_sec // 60), t_sec % 60
        tag = "拦截" if status == "fail" else ("注意" if status == "warn" else "通过")
        spoken_short = str(item.get("spoken") or item.get("label") or "").strip()[:20]
        note_short = str(item.get("note") or "画面已准时清晰兑现").strip()[:26]
        draw.text((x0 + 6, y0 + 4), f"[{mm:02d}:{ss:04.1f}] {tag} · {spoken_short}", fill=border_col, font=f_head)
        draw.text((x0 + 6, y0 + 25), note_short, fill=(226, 232, 240), font=f_sub)

        bgr = item["bgr"]
        thumb_rgb = cv2.cvtColor(cv2.resize(bgr, (tile_w, tile_h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        img_pil.paste(Image.fromarray(thumb_rgb), (x0, y0 + head_h))
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + head_h + tile_h - 1], outline=border_col, width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img_pil.save(str(out_path), quality=88)




def _render_mobile_thumb_sheet(
    out_path: Path,
    tiles: list[dict[str, Any]],
) -> None:
    """将每幕 HOLD 关键帧缩至真实手机横屏小窗宽度（360px）拼图，供审片官与用户一眼执行“手机眯眼测试”。"""
    if not tiles:
        return
    h, w = tiles[0]["bgr"].shape[:2]
    tile_w, tile_h = 360, round(360*h/w)
    cols = min(4, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    pad, head_h = 10, 28
    gw = cols * tile_w + (cols + 1) * pad
    gh = rows * (tile_h + head_h) + (rows + 1) * pad
    canvas = np.full((gh, gw, 3), 18, dtype=np.uint8)
    for idx, item in enumerate(tiles):
        r, c = idx // cols, idx % cols
        x0 = pad + c * (tile_w + pad)
        y0 = pad + r * (tile_h + head_h + pad)
        bgr = item["bgr"]
        thumb = cv2.resize(bgr, (tile_w, tile_h), interpolation=cv2.INTER_AREA)
        mode_lbl = item.get("focus_label") or "normal"
        warn = bool(item.get("unfocused_warn"))
        col = (90, 95, 255) if warn else (160, 240, 185)
        lbl = f"{item['scene_id']} @{item['t']:.1f}s | {mode_lbl}"
        cv2.putText(canvas, lbl[:44], (x0 + 4, y0 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.42, col, 1, cv2.LINE_AA)
        canvas[y0 + head_h : y0 + head_h + tile_h, x0 : x0 + tile_w] = thumb
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if ok:
        out_path.write_bytes(buf.tobytes())


def _fit_forensics_frame_size(width: int, height: int, long_edge: int = 320) -> tuple[int, int]:
    """按原画幅等比缩放到长边 320（偶数尺寸），保持 16:9 / 9:16 / 3:4 真实纵横比。"""
    w = max(2, int(width or 2))
    h = max(2, int(height or 2))
    scale = float(long_edge) / float(max(w, h))
    out_w = max(2, int(round(w * scale / 2.0)) * 2)
    out_h = max(2, int(round(h * scale / 2.0)) * 2)
    return out_w, out_h


def _sample_video_frames_for_forensics(video_path: Path, sample_fps: float = 4.0) -> tuple[list[float], list[np.ndarray]]:
    """直接从已渲染成片按 4fps 抽样低清帧序列（按原画幅等比缩至长边 320），速度极快。"""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return [], []
    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    stride = max(1, int(round(src_fps / max(1.0, sample_fps))))
    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    target_size: tuple[int, int] | None = (
        _fit_forensics_frame_size(src_w, src_h) if src_w >= 2 and src_h >= 2 else None
    )
    times: list[float] = []
    frames: list[np.ndarray] = []
    idx = 0
    while True:
        if not cap.grab():
            break
        if idx % stride == 0:
            ok, fr = cap.retrieve()
            if ok and fr is not None:
                size_now = target_size or _fit_forensics_frame_size(fr.shape[1], fr.shape[0])
                small = cv2.resize(fr, size_now, interpolation=cv2.INTER_AREA)
                times.append(round(idx / max(1.0, src_fps), 3))
                frames.append(small)
        idx += 1
    cap.release()
    return times, frames


def _subject_frame(page, cue_id: str, t: float) -> np.ndarray | None:
    """只比较当前动作的可见矢量主体，隔离底片、镜头及标题的变化。"""
    page.evaluate("t => window.__kouboStepAndCheck(t, false, 'all', false)", t)
    pixels = page.evaluate("""async id => {
        const g = Array.from(document.querySelectorAll('#scenes-layer [data-motion-id]'))
          .find(el => el.dataset.motionId === id);
        if (!g || !g.checkVisibility({opacityProperty:true,visibilityProperty:true})) return null;
        const svg = g.ownerSVGElement;
        const copy = svg.cloneNode(false);
        copy.append(g.cloneNode(true));
        copy.removeAttribute('style');
        const img = new Image();
        img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(copy));
        await img.decode();
        const canvas = document.createElement('canvas');
        canvas.width = 240;
        canvas.height = Math.round(240 * img.height / img.width);
        const ctx = canvas.getContext('2d');
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        return canvas.toDataURL().split(',')[1];
    }""", cue_id)
    if not pixels:
        return None
    return cv2.imdecode(np.frombuffer(base64.b64decode(pixels), dtype=np.uint8), cv2.IMREAD_UNCHANGED)


def run_gates_2_and_3_runtime_audit(
    proj: Path,
    storyboard: dict[str, Any],
    *,
    video_path: Path | None = None,
    sample_fps: float = 4.0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """一次启动 Chrome 同步执行铁闸 2（DOM 真渲染体检）与铁闸 3（4fps 连续运动法医体检）。"""
    from playwright.sync_api import sync_playwright

    meta = storyboard.get("meta") if isinstance(storyboard.get("meta"), dict) else {}
    scenes = [sc for sc in (storyboard.get("scenes") or []) if isinstance(sc, dict)]
    cw, ch, _ = resolve_canvas_size(meta)
    duration = max(
        [float(meta.get("duration") or 0.0)]
        + [float(sc.get("end") or 0.0) for sc in scenes]
        + [1.0]
    )

    payload = json.loads(json.dumps(storyboard, ensure_ascii=False))
    payload.setdefault("meta", {})
    payload["meta"]["width"] = cw
    payload["meta"]["height"] = ch
    payload["meta"]["base_uri"] = proj.resolve().as_uri()
    speech_payload = build_stage_speech_payload(proj, payload)
    if speech_payload:
        payload["_speech"] = speech_payload

    css_paths, js_paths = resolve_stage_plugins(proj, payload)
    css_texts = [p.read_text(encoding="utf-8", errors="replace") for p in css_paths]
    js_texts = [p.read_text(encoding="utf-8", errors="replace") for p in js_paths]

    meta_no_edit_ids = _collect_meta_no_edit_scene_ids(storyboard)
    dom_probes = _build_scene_probe_times(scenes, no_edit_ids=meta_no_edit_ids)
    dom_results: list[dict[str, Any]] = []

    use_existing_video = video_path is not None and video_path.is_file()
    sample_times: list[float] = []
    sample_frames: list[np.ndarray] = []

    if use_existing_video:
        sample_times, sample_frames = _sample_video_frames_for_forensics(video_path, sample_fps=sample_fps)

    # 最多抽 180 帧做运动法医（45s@4fps；长片自动均匀降采样至 <= 180 帧保证速度）
    eff_fps = sample_fps
    if not use_existing_video:
        max_samples = 180
        if duration * eff_fps > max_samples:
            eff_fps = max(2.0, max_samples / max(1.0, duration))
        n_steps = max(2, int(math.floor(duration * eff_fps)) + 1)
        target_times = [round(min(duration - 0.02, i / eff_fps), 3) for i in range(n_steps)]
    else:
        target_times = []

    # 浏览器只画图形层。素材和相机在合成器里叠加，必须从同一条合成路径抽样。
    payoff_probes = _build_payoff_probe_points(proj, storyboard, duration)
    audit_times = {p["t"] for p in payoff_probes}
    audit_times.update(p["t"] for p in dom_probes if p["phase"] == "HOLD")
    audit_frames = {}
    source = "video" if use_existing_video else "stage"
    if use_existing_video:
        cap = cv2.VideoCapture(str(video_path))
        try:
            for t in sorted(audit_times):
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
                ok, frame = cap.read()
                if ok:
                    audit_frames[t] = cv2.resize(frame, (360, round(360*ch/cw)), interpolation=cv2.INTER_AREA)
        finally:
            cap.release()
    if target_times and (storyboard.get("media_clips") or storyboard.get("camera_track")
                         or meta.get("camera_track") or ((proj / "cut.mp4").is_file() and not meta.get("no_presenter"))
                         or any(s.get("focus_zooms") for s in scenes)) and (proj / "storyboard.json").is_file():
        from .compose import export_stills
        source = "composite"
        forensic_times = set(target_times)
        all_times = sorted(forensic_times | audit_times)
        with tempfile.TemporaryDirectory() as tmp:
            for offset in range(0, len(all_times), 32):
                batch = all_times[offset:offset + 32]
                paths = export_stills(proj, batch, storyboard_override=storyboard, stills_dir_override=Path(tmp))
                for t, path in zip(batch, paths, strict=True):
                    frame = cv2.imread(str(path))
                    if frame is None:
                        raise RuntimeError(f"无法读取合成抽帧 {t:.3f}s")
                    if t in audit_times:
                        audit_frames[t] = cv2.resize(frame, (360, round(360*ch/cw)), interpolation=cv2.INTER_AREA)
                    if t in forensic_times:
                        sample_times.append(t)
                        sample_frames.append(cv2.resize(frame, _fit_forensics_frame_size(cw, ch), interpolation=cv2.INTER_AREA))
                    path.unlink()
        target_times = []

    page_errors: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=_CHROME_ARGS)
        try:
            # 铁闸 2 需要原始分辨率精确测 DOM 坐标
            page = browser.new_page(viewport={"width": cw, "height": ch}, device_scale_factor=1)
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
            _inject_stage_plugins(page, css_texts, js_texts)
            page.evaluate(_STEP_AND_CHECK_INIT_JS)
            page.evaluate("sb => window.loadStoryboard(sb)", payload)
            page.evaluate("() => window.__kouboWaitReady && window.__kouboWaitReady()")

            mobile_tiles: list[dict[str, Any]] = []
            for pr in dom_probes:
                page.evaluate("([t]) => window.__kouboStepAndCheck(t, false, 'all', false)", [pr["t"]])
                metrics = page.evaluate("() => (window.__kouboInspectDom ? window.__kouboInspectDom() : { ok: false })")
                dom_results.append({**pr, "dom": metrics or {}})
                if pr["phase"] == "HOLD":
                    try:
                        raw_m = page.screenshot(type="jpeg", quality=75)
                        bgr_m = cv2.imdecode(np.frombuffer(raw_m, dtype=np.uint8), cv2.IMREAD_COLOR)
                        if bgr_m is not None:
                            uf = (metrics or {}).get("ui_focus") or {}
                            modes = uf.get("modes") or []
                            zmax = float(uf.get("max_zoom") or 1.0)
                            f_lbl = "+".join(modes) + (f"@{zmax:.1f}x" if zmax > 1.05 else "") if modes else "plain"
                            mobile_tiles.append({
                                "scene_id": pr["scene_id"],
                                "t": pr["t"],
                                "bgr": audit_frames.get(pr["t"], bgr_m),
                                "focus_label": f_lbl,
                                "unfocused_warn": bool(uf.get("raw_unfocused_ui_imgs")),
                            })
                    except Exception:
                        pass

            payoff_tiles: list[dict[str, Any]] = []
            payoff_fail_hits: list[str] = []
            subject_checks = 0
            text_checks = 0
            for pp in payoff_probes:
                pt_sec = float(pp["t"])
                page.evaluate("([t]) => window.__kouboStepAndCheck(t, false, 'all', false)", [pt_sec])
                p_dom = page.evaluate("() => (window.__kouboInspectDom ? window.__kouboInspectDom() : { ok: false })") or {}
                bgr_p = audit_frames.get(pt_sec)
                if source == "stage":
                    raw_p = page.screenshot(type="jpeg", quality=78)
                    bgr_p = cv2.imdecode(np.frombuffer(raw_p, dtype=np.uint8), cv2.IMREAD_COLOR)
                if bgr_p is None:
                    payoff_fail_hits.append(f"{pt_sec}s 验货画面解码失败")
                    continue
                p_reasons: list[str] = []
                if pp.get("source") == "cue" and pp.get("expected_tokens"):
                    visible = page.evaluate("""([id, label]) => Array.from(
                        document.querySelectorAll('#scenes-layer [data-action-id]')).some(el => {
                          const r = el.getBoundingClientRect();
                          const text = el instanceof SVGTextElement ? el.textContent : el.innerText;
                          return el.dataset.actionId === id && text.includes(label)
                            && el.checkVisibility({opacityProperty:true,visibilityProperty:true})
                            && r.width > 0 && r.height > 0 && r.right > 0 && r.bottom > 0
                            && r.left < innerWidth && r.top < innerHeight;
                        })""", [pp["cue_id"], pp["expected_tokens"][0]])
                    if not visible:
                        p_reasons.append("规划的动作未显示或关键词未落定")
                    if pp["motion_times"]:
                        subject_checks += 1
                        a, b = [_subject_frame(page, pp["cue_id"], t) for t in pp["motion_times"]]
                        if a is None or b is None or a.shape != b.shape or np.count_nonzero(
                                np.max(cv2.absdiff(a, b), axis=2) > 20) < 8:
                            p_reasons.append("主体缺失或静止，背景和标题变化不能代替主体动作")
                    else:
                        text_checks += 1
                # 检查 1：嘴里报出了非零关键数字，但此刻舞台仍挂着醒目的 0.0 / ?? 占位符
                vis_sample = str(p_dom.get("visible_text_sample") or "")
                placeholders = p_dom.get("placeholder_tokens") or []
                exp_toks = [str(x).strip() for x in (pp.get("expected_tokens") or []) if str(x).strip()]
                if placeholders and exp_toks:
                    missing_exp = [tok for tok in exp_toks if tok not in vis_sample]
                    if missing_exp:
                        ph_txt = ",".join(str(ph.get("text")) for ph in placeholders[:2])
                        p_reasons.append(f"数字滞后未落稳(仍显示 {ph_txt}，应出现 {missing_exp[0]})")
                elif exp_toks and pp.get("source") == "manifest":
                    if not any(tok in vis_sample for tok in exp_toks):
                        p_reasons.append(f"关键信息未准时兑现(缺 {exp_toks[0]})")
                # 检查 2：对比/倍率关键帧是否存在下半屏大片空黑干等
                if bool(pp.get("check_void")):
                    v_info = _analyze_frame_lower_void(bgr_p)
                    if v_info["is_void"]:
                        p_reasons.append(f"下半屏大片空黑干等({v_info['dark_ratio']:.0%})")
                # 检查 3：此关键时刻是否仍挂着未放大的界面图/录屏或双鼠标/字幕遮挡
                u_imgs = ((p_dom.get("ui_focus") or {}).get("raw_unfocused_ui_imgs") or [])
                if u_imgs:
                    p_reasons.append(f"界面未真放大({u_imgs[0].get('src')})")
                if p_dom.get("double_cursor_conflict"):
                    p_reasons.append("双鼠标冲突")
                if p_dom.get("subtitle_zone_collisions"):
                    p_reasons.append("聚焦内容压入底部字幕区")

                p_status = "fail" if p_reasons else "pass"
                if p_reasons:
                    payoff_fail_hits.append(f"@{pt_sec:.1f}s「{pp['label']}」: {'；'.join(p_reasons)}")
                payoff_tiles.append({
                    "t": pt_sec,
                    "label": pp["label"],
                    "spoken": pp["spoken"],
                    "status": p_status,
                    "note": "；".join(p_reasons) if p_reasons else ("已检测到主体运动" if pp.get("motion_times") else "已抽帧，需复核表达"),
                    "bgr": cv2.resize(bgr_p, (360, round(360*ch/cw)), interpolation=cv2.INTER_AREA),
                })

            # 若无现成 MP4，在同一浏览器页用极速 JPEG 截屏采集 4fps 连续序列供铁闸 3 分析
            if target_times:
                for t in target_times:
                    page.evaluate("([t]) => window.__kouboStepAndCheck(t, false, 'all', false)", [t])
                    raw = page.screenshot(type="jpeg", quality=62)
                    arr = np.frombuffer(raw, dtype=np.uint8)
                    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                    if bgr is not None:
                        small = cv2.resize(
                            bgr,
                            _fit_forensics_frame_size(bgr.shape[1], bgr.shape[0]),
                            interpolation=cv2.INTER_AREA,
                        )
                        sample_times.append(t)
                        sample_frames.append(small)
        finally:
            browser.close()

    # ── 汇总铁闸 2（DOM 体检）结果 ──────────────────────────────────────────
    g2_checks: list[dict[str, Any]] = []
    overlap_hits: list[str] = []
    chrome_scenes: set[str] = set()
    chrome_samples: list[str] = []
    micro_hits: list[str] = []
    clip_hits: list[str] = []
    yahei_dom_hits: list[str] = []
    sparse_hits: list[str] = []
    flat_hier_hits: list[str] = []
    dense_cards: list[str] = []

    for r in dom_results:
        d = r.get("dom") or {}
        tag = f"{r['scene_id']}@{r['t']:.2f}s({r['phase']})"
        card_count = (d.get("layoutFingerprint") or {}).get("cardCount", 0)
        if r["phase"] == "HOLD" and card_count >= 3:
            dense_cards.append(f"{tag} 同屏 {card_count} 块面板")
        if d.get("text_overlaps"):
            ov0 = d["text_overlaps"][0]
            overlap_hits.append(f"{tag}: '{ov0.get('a', '')}' 压住 '{ov0.get('b', '')}' ({ov0.get('overlap_ratio', 0):.0%})")
        if d.get("top_chrome_items"):
            chrome_scenes.add(r["scene_id"])
            for ci in d["top_chrome_items"][:2]:
                chrome_samples.append(f"{tag}: '{ci.get('text', '')}' ({ci.get('fontSize')}px)")
        if (
            not r.get("is_real_ui_overview")
            and int(d.get("micro_text_chars", 0)) >= 45
            and float(d.get("micro_text_ratio", 0.0)) >= 0.45
        ):
            micro_hits.append(f"{tag}: <24px小字 {d['micro_text_chars']}字 ({d['micro_text_ratio']:.0%})")
        if d.get("clipped_texts"):
            ct0 = d["clipped_texts"][0]
            clip_hits.append(f"{tag}: '{ct0.get('text', '')}' ({ct0.get('scrollW')}>{ct0.get('clientW')})")
        if d.get("yahei_fallback"):
            yahei_dom_hits.append(tag)
        if (
            r["phase"] in ("ACTION", "HOLD")
            and not r.get("no_edit")
            and not r.get("is_minimal_quote")
            and int(d.get("visual_count", 0)) + int(d.get("text_count", 0)) > 0
            and float(d.get("subject_area_ratio", 1.0)) < 0.14
        ):
            sparse_hits.append(f"{tag}: 主体面积仅 {d['subject_area_ratio']:.1%}")
        if (
            r["phase"] == "HOLD"
            and int(d.get("text_count", 0)) >= 3
            and int(d.get("max_font_size", 0)) < 52
            and float(d.get("hierarchy_ratio", 2.0)) < 1.5
        ):
            flat_hier_hits.append(f"{tag}: 最大字仅 {d['max_font_size']}px / 字阶比 {d['hierarchy_ratio']}x")

    if page_errors:
        g2_checks.append(_item("gate2_js_runtime", "gate2", "fail", f"舞台渲染出现 JS 报错: {page_errors[0][:120]}", "修复 scenes.js 运行时异常"))
    else:
        g2_checks.append(_item("gate2_js_runtime", "gate2", "pass", "自由画布渲染 0 JS 报错"))

    if overlap_hits:
        g2_checks.append(_item("gate2_text_overlap", "gate2", "fail", f"检测到 {len(overlap_hits)} 处真实渲染叠字/残影: {'; '.join(overlap_hits[:3])}", "退场旧字必须彻底清零（opacity=0 或移除 DOM）后再入场新字", overlap_hits[:6]))
    else:
        g2_checks.append(_item("gate2_text_overlap", "gate2", "pass", "全片关键帧 0 叠字残影"))

    if len(chrome_scenes) >= 2 or len(chrome_samples) >= 3:
        g2_checks.append(_item("gate2_ppt_chrome", "gate2", "fail", f"检测到 {len(chrome_scenes)} 幕顶部含 PPT 装饰页眉/英文眉题: {'; '.join(chrome_samples[:3])}", "删除顶部装饰页眉、PART/STEP 标签与状态小字；若是跨幕未闭合悬念条请用 ctx.persistentLoopBar()", chrome_samples[:6]))
    else:
        g2_checks.append(_item("gate2_ppt_chrome", "gate2", "pass", "顶部干净无 PPT 装饰页眉"))

    if micro_hits:
        g2_checks.append(_item("gate2_micro_text_wall", "gate2", "fail", f"检测到 {len(micro_hits)} 帧堆砌满屏 <24px 小字作文: {'; '.join(micro_hits[:3])}", "砍掉说明小作文，正文拉至 >= 32px、核心结论拉至 100-160px（真实软件全貌镜头可标 is_real_ui_overview: true）", micro_hits[:6]))
    else:
        g2_checks.append(_item("gate2_micro_text_wall", "gate2", "pass", "无满屏小字作文墙"))

    if clip_hits:
        g2_checks.append(_item("gate2_text_clipped", "gate2", "fail", f"检测到 {len(clip_hits)} 处文字溢出裁切: {'; '.join(clip_hits[:3])}", "使用 KC.fitFontSize() 按可用宽度自适应字号或合理折行", clip_hits[:6]))
    else:
        g2_checks.append(_item("gate2_text_clipped", "gate2", "pass", "所有文字完整无裁切"))

    if yahei_dom_hits:
        g2_checks.append(_item("gate2_yahei_fallback", "gate2", "fail", f"检测到 {len(yahei_dom_hits)} 帧回退到微软雅黑/宋体", "检查字体声明，统一使用 KouboSans / KouboDisplay / KouboMono"))
    else:
        g2_checks.append(_item("gate2_yahei_fallback", "gate2", "pass", "精工字体（MiSans / 锐字真言 / SourceCodePro）加载正常"))

    if sparse_hits:
        g2_checks.append(_item("gate2_sparse_void", "gate2", "warn", f"检测到 {len(sparse_hits)} 帧主体过小大片空洞: {'; '.join(sparse_hits[:3])}", "放大主体构图占比或补强具象承载物，避免小卡片浮在空洞里"))
    else:
        g2_checks.append(_item("gate2_sparse_void", "gate2", "pass", "主体构图充实饱满，无空洞小卡"))

    if flat_hier_hits:
        g2_checks.append(_item("gate2_flat_hierarchy", "gate2", "warn", f"检测到 {len(flat_hier_hits)} 帧字阶平淡缺乏主次冲击: {'; '.join(flat_hier_hits[:3])}", "把主标题/核心数字拉大至 96-160px，与次级文字拉开 >= 2x 字阶差"))
    else:
        g2_checks.append(_item("gate2_flat_hierarchy", "gate2", "pass", "字阶反差清晰有力"))

    if dense_cards:
        g2_checks.append(_item(
            "gate2_card_density", "gate2", "warn", "；".join(dense_cards),
            "核对停稳时的视觉焦点，优先保留实拍主体和一处标注，其余随口播依次替换",
        ))

    # 2.7 连续同构居中卡片墙告警（warn，不盲目误杀短片）
    from .media import AMBIENT_LAYOUTS as _AMBIENT_LAYOUTS

    _probes_by_scene: dict[int, list[dict[str, Any]]] = {}
    for _r in dom_results:
        _probes_by_scene.setdefault(int(_r["scene_index"]), []).append(_r)

    def _pick_scene_fingerprint(sidx: int) -> dict[str, Any] | None:
        probes = _probes_by_scene.get(sidx) or []
        if not probes:
            return None
        by_phase = {str(p.get("phase")): p for p in probes}
        chosen = by_phase.get("HOLD") or by_phase.get("LATE") or by_phase.get("ACTION") or probes[0]
        fp = (chosen.get("dom") or {}).get("layoutFingerprint")
        if not isinstance(fp, dict):
            return None
        dr = fp.get("dominantRect")
        if not isinstance(dr, (list, tuple)) or len(dr) != 4:
            return None
        try:
            vals = [float(x) for x in dr]
        except (TypeError, ValueError):
            return None
        return {
            "polarity": str(fp.get("polarity") or "dark").lower(),
            "hasMedia": bool(fp.get("hasMedia")),
            "dominantRect": vals,
        }

    _media_clips_cfg = [c for c in (storyboard.get("media_clips") or []) if isinstance(c, dict)]

    def _scene_has_storyboard_media(scene_obj: dict[str, Any]) -> bool:
        st_s = float(scene_obj.get("start", 0.0))
        ed_s = float(scene_obj.get("end", st_s + 1.0))
        dur_s = max(0.1, ed_s - st_s)
        for mc in _media_clips_cfg:
            layout = str(mc.get("layout", "auto")).strip().lower()
            if layout in _AMBIENT_LAYOUTS:
                continue
            try:
                c_st = float(mc.get("start", 0.0))
                c_ed = float(mc.get("end", c_st))
            except (TypeError, ValueError):
                continue
            overlap = max(0.0, min(ed_s, c_ed) - max(st_s, c_st))
            if overlap >= 0.25 * dur_s:
                return True
        return False

    _non_no_edit_total = 0
    _eligible_fp: list[tuple[int, str, dict[str, Any]]] = []
    for idx_s, sc in enumerate(scenes):
        sid_s = str(sc.get("id") or sc.get("renderer") or f"s{idx_s + 1:02d}").strip()
        if bool(sc.get("no_edit", False)) or sid_s in meta_no_edit_ids:
            continue
        _non_no_edit_total += 1
        fp_cur = _pick_scene_fingerprint(idx_s)
        if fp_cur is None:
            continue
        if fp_cur["hasMedia"] or _scene_has_storyboard_media(sc):
            continue
        _eligible_fp.append((idx_s, sid_s, fp_cur))

    _monotony_runs: list[list[tuple[int, str, dict[str, Any]]]] = []
    _cur_run: list[tuple[int, str, dict[str, Any]]] = []
    for item in _eligible_fp:
        idx_c, sid_c, fp_c = item
        if not _cur_run:
            _cur_run = [item]
            continue
        prev_idx, prev_sid, prev_fp = _cur_run[-1]
        # 必须为原分镜顺序的相邻幕（中间隔了 no_edit/实拍幕则不视为连续同构）
        if idx_c != prev_idx + 1:
            _monotony_runs.append(_cur_run)
            _cur_run = [item]
            continue
        rc, cc, wc, hc = fp_c["dominantRect"]
        rp, cp, wp, hp = prev_fp["dominantRect"]
        same_pol = fp_c["polarity"] == prev_fp["polarity"]
        center_dist = math.hypot(rc - rp, cc - cp)
        size_diff = max(abs(wc - wp), abs(hc - hp))
        centered = abs(rc - 0.5) <= 0.16 and abs(cc - 0.5) <= 0.16 and abs(rp - 0.5) <= 0.16 and abs(cp - 0.5) <= 0.16
        if same_pol and centered and center_dist <= 0.12 and size_diff <= 0.16:
            _cur_run.append(item)
        else:
            _monotony_runs.append(_cur_run)
            _cur_run = [item]
    if _cur_run:
        _monotony_runs.append(_cur_run)

    _monotony_runs = [run for run in _monotony_runs if len(run) >= 4]
    if _non_no_edit_total >= 5 and _monotony_runs:
        _run = max(_monotony_runs, key=len)
        _ids = [x[1] for x in _run]
        _pol = _run[0][2]["polarity"]
        _range_txt = f"{_ids[0]}→{_ids[-1]}" if len(_ids) > 2 else "→".join(_ids)
        g2_checks.append(_item(
            "gate2_layout_monotony",
            "gate2",
            "warn",
            f"检测到连续同构居中卡片墙：{_range_txt} 连续 {len(_ids)} 幕均无实拍/强图示介质、明暗极性同为 {_pol}、主容器居中且原位重合（{', '.join(_ids)}）",
            "用黑白极性硬切 / 插入真实实拍空镜 / strikeFlip 破局 / 强因果图示重构构图，打破连续同构居中卡片墙的审美疲劳",
            {"scene_ids": _ids, "polarity": _pol, "runs": len(_monotony_runs)},
        ))
    else:
        g2_checks.append(_item(
            "gate2_layout_monotony",
            "gate2",
            "pass",
            f"无连续同构居中卡片墙（非留白幕 {_non_no_edit_total} 幕，未触发连续 >=4 幕同构告警）",
        ))

    # 2.8 横屏软件界面手机可读性硬拦截（允许 OPEN 短暂全景锚点，但 ACTION/HOLD 必须真正聚焦看清）
    dom_by_scene: dict[int, list[dict[str, Any]]] = _probes_by_scene

    ui_unfocused_hits: list[str] = []
    ui_weak_zoom_hits: list[str] = []
    dom_cursor_zoom_scenes: set[int] = set()
    dom_ui_focus_summary: dict[str, list[str]] = {}

    for sc_idx, s_probes in sorted(dom_by_scene.items()):
        sid = s_probes[0]["scene_id"]
        is_overview = bool(s_probes[0].get("is_real_ui_overview"))
        is_no_edit_sc = bool(s_probes[0].get("no_edit"))
        all_modes: set[str] = set()
        max_z = 1.0
        for r in s_probes:
            uf = ((r.get("dom") or {}).get("ui_focus") or {})
            for m in (uf.get("modes") or []):
                all_modes.add(str(m))
            z_cur = float(uf.get("max_zoom") or 1.0)
            if z_cur > max_z:
                max_z = z_cur
        if "cursor_zoom" in all_modes:
            dom_cursor_zoom_scenes.add(sc_idx)
        if all_modes:
            dom_ui_focus_summary[sid] = sorted(all_modes)

        if is_overview or is_no_edit_sc:
            continue

        # 检查是否仅挂了 cursor_zoom / spotlight_crop / chart_tour 壳子却几乎没真放大
        if all_modes == {"cursor_zoom"} and max_z < 1.50:
            ui_weak_zoom_hits.append(f"{sid}(cursor_zoom最大仅{max_z:.2f}x<1.50x)")
        elif all_modes == {"spotlight_crop"} and max_z < 1.48:
            ui_weak_zoom_hits.append(f"{sid}(spotlight_crop仅{max_z:.2f}x<1.48x，只套框未真放大)")
        elif all_modes == {"chart_tour"} and max_z < 1.55:
            ui_weak_zoom_hits.append(f"{sid}(chart_tour最大仅{max_z:.2f}x<1.55x)")

        # 检查 HOLD/ACTION 是否存在未真正放大的宽屏界面图/录屏视频（不再允许 1.0x spotlight_crop 掩盖放行！）
        focus_phases = [r for r in s_probes if r["phase"] in ("ACTION", "HOLD", "LATE")]
        hold_unfocused: list[dict[str, Any]] = []
        for r in focus_phases:
            if r["phase"] in ("HOLD", "ACTION"):
                uimgs = (((r.get("dom") or {}).get("ui_focus") or {}).get("raw_unfocused_ui_imgs") or [])
                if uimgs:
                    hold_unfocused.extend(uimgs)
        if hold_unfocused:
            u0 = hold_unfocused[0]
            mtag = "录屏视频" if u0.get("mediaTag") == "video" else "界面图"
            ui_unfocused_hits.append(
                f"{sid}: {mtag} {u0.get('src')} ({u0.get('natW')}x{u0.get('natH')}) 渲染仅 {u0.get('renW')}x{u0.get('renH')} (倍率{u0.get('scaleRatio')}x, 模式={u0.get('hostMode')}@{u0.get('hostZoom')}x)，手机端看不清"
            )

    if ui_unfocused_hits or ui_weak_zoom_hits:
        bad_msgs = ui_unfocused_hits + ui_weak_zoom_hits
        g2_checks.append(_item(
            "gate2_ui_focus_readability",
            "gate2",
            "fail",
            f"横屏界面/图表手机小窗可读性拦截（{len(bad_msgs)} 幕未真放大看清）: {'; '.join(bad_msgs[:3])}",
            "改用有效高清兑现方式：ctx.chartTrackTour(>=1.8x单次进局漫游) / ctx.uiSliceRelay(真界面底证破屏放大接力) / ctx.uiCardPullout / ctx.uiCleanCloseup / ctx.uiSpotlightCrop(>=1.55x大裁切) / ctx.cursorFocusZoom(>=1.6x)",
            bad_msgs[:6],
        ))
    else:
        g2_checks.append(_item(
            "gate2_ui_focus_readability",
            "gate2",
            "pass",
            f"横屏界面与图表物理可读性通过（已检测到 {len(dom_ui_focus_summary)} 幕有效聚焦，0 假聚光框/缩小界面）",
        ))

    # 2.9 双鼠标打架 & 底部字幕区压盖硬拦截
    double_cursor_hits: list[str] = []
    sub_collision_hits: list[str] = []
    for r in dom_results:
        d = r.get("dom") or {}
        tag = f"{r['scene_id']}@{r['t']:.2f}s({r['phase']})"
        if d.get("double_cursor_conflict"):
            double_cursor_hits.append(f"{tag}: 原录屏鼠标与后期合成假光标同时出现")
        for sc_col in (d.get("subtitle_zone_collisions") or []):
            sub_collision_hits.append(
                f"{tag}: 聚焦框底部 y={sc_col.get('bottom')}px 侵入字幕安全线({sc_col.get('safeY')}px)「{sc_col.get('text', '')}」"
            )
    if double_cursor_hits or sub_collision_hits:
        comb = double_cursor_hits + sub_collision_hits
        g2_checks.append(_item(
            "gate2_double_cursor_and_subtitle_safe",
            "gate2",
            "fail",
            f"画面交互穿帮拦截（{len(comb)} 处）: {'; '.join(comb[:3])}",
            "原录屏带鼠标时禁叠假光标；聚焦框与读数卡全部抬高至底部字幕安全区（y <= 940px）以上",
            comb[:6],
        ))
    else:
        g2_checks.append(_item("gate2_double_cursor_and_subtitle_safe", "gate2", "pass", "0 双鼠标打架，0 聚焦内容压盖底部字幕区"))

    # 2.10 关键台词秒级实帧视觉兑现验货（产出 output/payoff_audit_sheet.jpg）
    payoff_sheet_path = proj / "output" / "payoff_audit_sheet.jpg"
    if payoff_tiles:
        _render_payoff_audit_sheet(payoff_sheet_path, payoff_tiles)
    if text_checks and not subject_checks:
        g2_checks.append(_item("gate2_text_only", "gate2", "warn", "仅检查到文字，未验证主体动作"))
    if not payoff_tiles:
        payoff_fail_hits.append("没有可核验的关键画面，请补充口播动作或明确验货点")
    if payoff_fail_hits:
        g2_checks.append(_item(
            "gate2_key_payoff_delivery",
            "gate2",
            "fail",
            f"关键台词秒级视觉兑现拦截（{len(payoff_fail_hits)}/{len(payoff_tiles)} 处未准时或未清晰兑现）: {'; '.join(payoff_fail_hits[:3])}",
            "确保数字与对比动画提前起跑、在口播吐词毫秒精准落稳（cueRaw finishAt:true），禁止半屏空黑干等与未放大细框",
            payoff_fail_hits[:8],
        ))
    else:
        g2_checks.append(_item(
            "gate2_key_payoff_delivery",
            "gate2",
            "pass",
            f"关键台词秒级实帧兑现验货通过（实检 {len(payoff_tiles)} 处关键点，0 滞后 0.0 / 0 空黑干等 / 0 假聚焦）",
        ))

    mobile_thumb_path = proj / "output" / "mobile_thumb_check.jpg"
    if mobile_tiles:
        _render_mobile_thumb_sheet(mobile_thumb_path, mobile_tiles)

    g2_fails = [c for c in g2_checks if c["severity"] == "fail"]
    gate2_res = {
        "gate": "gate2_dom_layout",
        "status": "fail" if g2_fails else "pass",
        "fail_count": len(g2_fails),
        "warn_count": sum(1 for c in g2_checks if c["severity"] == "warn"),
        "probes_checked": len(dom_results),
        "payoff_probes_checked": len(payoff_tiles),
        "subject_probes_checked": subject_checks,
        "text_probes_checked": text_checks,
        "ui_focus_summary": dom_ui_focus_summary,
        "mobile_thumb_jpg": str(mobile_thumb_path) if mobile_thumb_path.is_file() else "",
        "payoff_audit_sheet_jpg": str(payoff_sheet_path) if payoff_tiles and payoff_sheet_path.is_file() else "",
        "checks": g2_checks,
    }

    # ── 汇总铁闸 3（4fps 连续运动法医体检）───────────────────────────────────
    g3_checks: list[dict[str, Any]] = []
    diffs: list[float] = [0.0] * len(sample_frames)
    scales: list[float] = [1.0] * len(sample_frames)
    dxs: list[float] = [0.0] * len(sample_frames)
    dys: list[float] = [0.0] * len(sample_frames)

    # 按缩放后真实帧高与画幅比例自适应裁掉底部字幕带，只分析主舞台区域
    if sample_frames:
        _fh0, _fw0 = sample_frames[0].shape[:2]
        if _fw0 > _fh0:
            _crop_factor = 0.85
        elif ch >= 1700 or (_fw0 / max(1, _fh0)) <= 0.63:
            _crop_factor = 0.75
        else:
            _crop_factor = 0.78
        crop_h = max(2, min(_fh0, int(round(_fh0 * _crop_factor))))
    else:
        crop_h = 0
    grays = [cv2.cvtColor(f[:crop_h], cv2.COLOR_BGR2GRAY) for f in sample_frames]
    for i in range(1, len(sample_frames)):
        absd = cv2.absdiff(sample_frames[i - 1][:crop_h], sample_frames[i][:crop_h])
        diffs[i] = float(np.mean(absd.max(axis=2) > 12))
        sc, dx, dy = _estimate_affine_motion(grays[i - 1], grays[i])
        scales[i] = sc
        dxs[i] = dx
        dys[i] = dy

    aimless_zoom_scenes: list[str] = []
    wobble_scenes: list[str] = []
    dead_ppt_scenes: list[str] = []
    no_hold_scenes: list[str] = []
    scene_verdicts: list[dict[str, Any]] = []

    dt_step = (sample_times[1] - sample_times[0]) if len(sample_times) >= 2 else (1.0 / max(1.0, eff_fps))
    dt_step = max(0.05, dt_step)

    from .media import AMBIENT_LAYOUTS

    _video_exts = (".mp4", ".mov", ".mkv", ".webm")
    media_clips_cfg = [c for c in (storyboard.get("media_clips") or []) if isinstance(c, dict)]
    person_cfg = sorted(
        [p for p in (storyboard.get("person") or []) if isinstance(p, dict) and p.get("t") is not None],
        key=lambda x: float(x.get("t", 0.0)),
    )
    meta_cfg = storyboard.get("meta") if isinstance(storyboard.get("meta"), dict) else {}

    def _union_overlap(intervals: list[tuple[float, float]], st_t: float, ed_t: float) -> float:
        clipped = sorted((max(st_t, a), min(ed_t, b)) for a, b in intervals if min(ed_t, b) > max(st_t, a))
        if not clipped:
            return 0.0
        merged: list[list[float]] = []
        for a, b in clipped:
            if merged and a <= merged[-1][1] + 1e-4:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        return sum(b - a for a, b in merged)

    def _scene_real_dynamic(sc: dict[str, Any], st_t: float, ed_t: float) -> bool:
        sc_dur = max(0.1, ed_t - st_t)
        vid_intervals: list[tuple[float, float]] = []
        for mc in media_clips_cfg:
            layout = str(mc.get("layout", "auto")).strip().lower()
            if layout in AMBIENT_LAYOUTS:
                continue
            src = str(mc.get("src") or "").strip().lower()
            if not src.endswith(_video_exts):
                continue
            try:
                c_st = float(mc.get("start", 0.0))
                c_ed = float(mc.get("end", c_st))
            except (TypeError, ValueError):
                continue
            if c_ed > c_st:
                vid_intervals.append((c_st, c_ed))
        if _union_overlap(vid_intervals, st_t, ed_t) >= 0.60 * sc_dur:
            return True
        if bool(meta_cfg.get("no_presenter")) or not person_cfg:
            return False
        person_intervals: list[tuple[float, float]] = []
        for i, kf in enumerate(person_cfg):
            mode = str(kf.get("mode", "full")).strip().lower()
            if mode not in ("full", "panel"):
                continue
            t0 = max(0.0, float(kf.get("t", 0.0)))
            t1 = float(person_cfg[i + 1].get("t", duration)) if i + 1 < len(person_cfg) else duration
            if t1 > t0 + 0.05:
                person_intervals.append((t0, t1))
        return _union_overlap(person_intervals, st_t, ed_t) >= 0.60 * sc_dur

    cuts = {float(s.get("start", 0)) for s in scenes + media_clips_cfg}
    cuts.update(float(m["end"]) for m in media_clips_cfg if m.get("end") is not None)
    within_shot = {i for i,t in enumerate(sample_times) if i and not any(sample_times[i-1] < cut <= t for cut in cuts)}
    for idx, sc in enumerate(scenes):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", st + 1.0))
        dur = max(0.1, ed - st)
        sid = str(sc.get("id") or sc.get("renderer") or f"s{idx + 1:02d}")
        sid_meta = str(sc.get("id") or sc.get("renderer") or f"s{idx + 1:02d}").strip()
        is_no_edit = bool(sc.get("no_edit", False)) or sid_meta in meta_no_edit_ids
        is_montage = bool(sc.get("montage", False))
        is_real_dynamic = _scene_real_dynamic(sc, st, ed)
        is_continuous = bool(sc.get("is_continuous_3d", False) or sc.get("is_real_video", False) or is_real_dynamic)
        cm = sc.get("camera_motion")
        cm_kind = str(cm.get("kind") if isinstance(cm, dict) else (cm or "")).strip().lower()
        has_directed_cam = (
            cm_kind in ("directed", "keyframes", "pull_reveal", "pan_push", "pan_zoom")
            or bool(sc.get("focus_zooms"))
            or bool(sc.get("has_directed_camera"))
            or (idx in dom_cursor_zoom_scenes)
            or (str(sc.get("ui_focus_mode") or "").strip().lower() == "cursor_zoom")
        )

        # 收集本幕内部所有相邻帧（排除跨幕硬切首帧）
        idxs = [i for i, t in enumerate(sample_times) if st + 0.12 <= t <= ed - 0.08 and i in within_shot]
        if len(idxs) < 2:
            scene_verdicts.append({"scene_index": idx, "scene_id": sid, "violations": []})
            continue

        sc_diffs = [diffs[i] for i in idxs]
        sc_scales = [scales[i] for i in idxs]
        sc_dxs = [dxs[i] for i in idxs]
        sc_dys = [dys[i] for i in idxs]
        viols: list[str] = []

        # (A) 无观察目标的全局持续缩放检测
        if not has_directed_cam and not is_continuous and not is_montage and dur >= 1.6:
            grow_cnt = sum(1 for s in sc_scales if s > 1.0022)
            shrink_cnt = sum(1 for s in sc_scales if s < 0.9978)
            cum_scale = 1.0
            for s in sc_scales:
                cum_scale *= s
            mono_ratio = max(grow_cnt, shrink_cnt) / max(1, len(sc_scales))
            if mono_ratio >= 0.55 and abs(cum_scale - 1.0) >= 0.035:
                msg = f"{sid}(全局持续缩放 {cum_scale:.3f}x, 单向帧占 {mono_ratio:.0%})"
                aimless_zoom_scenes.append(msg)
                viols.append("aimless_zoom")

        # (B) 飘忽往复晃动检测（光流平移方向来回折返）
        if not is_continuous and not is_montage and dur >= 1.6:
            def _count_sign_flips(vals: list[float], thresh: float = 0.85) -> int:
                signs = [1 if v > thresh else (-1 if v < -thresh else 0) for v in vals]
                nz = [s for s in signs if s != 0]
                return sum(1 for a, b in zip(nz, nz[1:]) if a != b)

            flips_x = _count_sign_flips(sc_dxs, 0.85)
            flips_y = _count_sign_flips(sc_dys, 0.75)
            if max(flips_x, flips_y) >= 3:
                msg = f"{sid}(往复晃动折返 x:{flips_x}/y:{flips_y}次)"
                wobble_scenes.append(msg)
                viols.append("floating_wobble")

        # (C) 死静止 PPT vs 全程微动无停稳阅读窗
        max_d = max(sc_diffs) if sc_diffs else 0.0
        # 计算最长连续稳态阅读窗（frame_diff < 0.0045）
        cur_run = 0
        best_run = 0
        for d in sc_diffs:
            if d < 0.0045:
                cur_run += 1
                best_run = max(best_run, cur_run)
            else:
                cur_run = 0
        longest_hold_sec = best_run * dt_step

        if not is_no_edit and dur >= 1.8 and max_d < 0.005:
            dead_ppt_scenes.append(f"{sid}(全幕最大变化仅 {max_d:.2%})")
            viols.append("dead_ppt")
        elif not is_continuous and not is_montage and dur >= 2.2 and longest_hold_sec < 0.48:
            # 若存在明确持续推进或全部都是慢微动导致连 0.5s 停稳阅读窗都没有，拦截！
            no_hold_scenes.append(f"{sid}(最长停稳仅 {longest_hold_sec:.2f}s, 全程晃动无阅读窗)")
            viols.append("no_reading_hold")

        scene_verdicts.append({
            "scene_index": idx,
            "scene_id": sid,
            "max_diff": round(max_d, 4),
            "longest_hold_sec": round(longest_hold_sec, 2),
            "real_dynamic_scene": is_real_dynamic,
            "violations": viols,
        })

    # (D) 0-3s 开场抓力与超 6.5s 死拖检测
    opening_diffs = [diffs[i] for i in within_shot if 0.05 <= sample_times[i] <= 3.15]
    opening_peak = max(opening_diffs) if opening_diffs else 0.0

    # 全局最长无变化死拖段（排除 no_edit 区间）
    no_edit_ranges = [
        (float(sc.get("start", 0.0)), float(sc.get("end", 0.0)))
        for sc in scenes
        if sc.get("no_edit")
        or str(sc.get("id") or sc.get("renderer") or "").strip() in meta_no_edit_ids
    ]
    longest_dead_sec = 0.0
    dead_run = 0
    for i in range(1, len(sample_times)):
        t = sample_times[i]
        in_no_edit = any(a <= t <= b for a, b in no_edit_ranges)
        if not in_no_edit and diffs[i] < 0.005:
            dead_run += 1
            longest_dead_sec = max(longest_dead_sec, dead_run * dt_step)
        else:
            dead_run = 0

    if aimless_zoom_scenes:
        g3_checks.append(_item("gate3_aimless_global_zoom", "gate3", "fail", f"运动法医抓到无观察目标的全局持续放大/缩小: {', '.join(aimless_zoom_scenes[:4])}", "撤掉无目标整屏 scale 慢推，仅在需要看清局部细节时用 directedCamera 推近并停稳", aimless_zoom_scenes))
    else:
        g3_checks.append(_item("gate3_aimless_global_zoom", "gate3", "pass", "0 无观察目标的全局慢放大"))

    if wobble_scenes:
        g3_checks.append(_item("gate3_floating_wobble", "gate3", "fail", f"运动法医抓到飘忽往复晃动特效: {', '.join(wobble_scenes[:4])}", "撤掉飘浮/呼吸/反复回弹特效，使用 KC.settle 干脆落位即稳", wobble_scenes))
    else:
        g3_checks.append(_item("gate3_floating_wobble", "gate3", "pass", "0 飘忽往复晃动特效"))

    if dead_ppt_scenes:
        g3_checks.append(_item("gate3_dead_ppt", "gate3", "fail", f"存在完全静止的死 PPT 幕: {', '.join(dead_ppt_scenes[:4])}", "加入卡词信息演进、局部聚光或因果交互（若是刻意金句停顿请标 no_edit: true）", dead_ppt_scenes))
    else:
        g3_checks.append(_item("gate3_dead_ppt", "gate3", "pass", "无死静止 PPT 幕"))

    if no_hold_scenes:
        g3_checks.append(_item("gate3_reading_hold_cadence", "gate3", "fail", f"存在全程乱动/慢爬、缺少 >=0.5s 稳态阅读窗的幕: {', '.join(no_hold_scenes[:4])}", "动作在 0.3-0.6s 内干脆完成，留出至少 0.6-1.5s 纹丝不动的阅读窗", no_hold_scenes))
    else:
        g3_checks.append(_item("gate3_reading_hold_cadence", "gate3", "pass", "节奏张弛有度：动得干脆，每幕均留足稳态阅读窗"))

    if duration >= 3.0 and opening_peak < 0.020:
        g3_checks.append(_item("gate3_opening_hook", "gate3", "fail", f"前 3 秒画面峰值变化仅 {opening_peak:.2%}，开场静态无抓力", "0-3 秒内必须完成强钩子视觉变化（蒙太奇/大字砸落/真实交互触发/空间重排）"))
    else:
        g3_checks.append(_item("gate3_opening_hook", "gate3", "pass", f"前 3 秒镜内有运动（排除切镜后峰值变化 {opening_peak:.1%}）"))

    if longest_dead_sec > 6.5:
        g3_checks.append(_item("gate3_boredom_stretch", "gate3", "fail", f"检测到长达 {longest_dead_sec:.1f}s 毫无画面演进的死拖段（超过 6.5s 红线）", "拆分节奏或在长幕中段加入卡词推进、Spotlight 聚焦或数据更新"))
    else:
        g3_checks.append(_item("gate3_boredom_stretch", "gate3", "pass", f"最长稳态停顿 {longest_dead_sec:.1f}s，无超长死拖"))

    profile_path = proj / "output" / "motion_profile.png"
    if sample_times:
        _render_motion_profile_chart(profile_path, sample_times, diffs, scales, scenes, scene_verdicts)

    g3_fails = [c for c in g3_checks if c["severity"] == "fail"]
    gate3_res = {
        "gate": "gate3_motion_forensics",
        "status": "fail" if g3_fails else "pass",
        "fail_count": len(g3_fails),
        "warn_count": sum(1 for c in g3_checks if c["severity"] == "warn"),
        "sample_source": source,
        "sampled_frames": len(sample_frames),
        "sample_fps": round(eff_fps, 2),
        "opening_peak_diff": round(opening_peak, 4),
        "longest_dead_sec": round(longest_dead_sec, 2),
        "motion_profile_png": str(profile_path) if profile_path.is_file() else "",
        "scene_verdicts": scene_verdicts,
        "checks": g3_checks,
    }
    return gate2_res, gate3_res


# =============================================================================
# 铁闸 4：独立盲审官 + 六维一票否决
# =============================================================================
def evaluate_gate4_blind_review(
    proj: Path,
    *,
    require_blind_review: bool = True,
    min_dim_score: int = 4,
    min_total_score: float = 85.0,
) -> dict[str, Any]:
    review_path = proj / "output" / "blind_review.json"
    checks: list[dict[str, Any]] = []
    if not review_path.is_file():
        sev = "fail" if require_blind_review else "warn"
        checks.append(_item(
            "gate4_blind_review_present",
            "gate4",
            sev,
            "缺少独立盲审官出具的 output/blind_review.json（禁止作者自己填 5 分直接通关）",
            "由独立审片视角对照 contact_sheet.jpg + motion_profile.png 完成 6 维举证评分并写入 output/blind_review.json",
        ))
        return {
            "gate": "gate4_blind_review",
            "status": "fail" if require_blind_review else "pending",
            "fail_count": 1 if require_blind_review else 0,
            "warn_count": 0 if require_blind_review else 1,
            "total_score": 0.0,
            "review_path": str(review_path),
            "checks": checks,
        }

    try:
        data = json.loads(review_path.read_text(encoding="utf-8"))
    except Exception as exc:
        checks.append(_item("gate4_blind_review_parse", "gate4", "fail", f"blind_review.json 解析失败: {exc}", "修正为合法 JSON"))
        return {"gate": "gate4_blind_review", "status": "fail", "fail_count": 1, "warn_count": 0, "total_score": 0.0, "checks": checks}

    current_visual_hash = ""
    try:
        sb_path = proj / "storyboard.json"
        if sb_path.is_file():
            sb_obj = json.loads(sb_path.read_text(encoding="utf-8"))
            from .qa import compute_visual_hash

            current_visual_hash = compute_visual_hash(proj, sb_obj)
    except Exception:
        current_visual_hash = ""
    recorded_visual_hash = str(data.get("visual_hash") or "").strip()
    stale_visual_hash = bool(
        recorded_visual_hash and current_visual_hash and recorded_visual_hash != current_visual_hash
    )
    if stale_visual_hash:
        checks.append(_item(
            "gate4_blind_review_stale",
            "gate4",
            "fail",
            f"blind_review.json 绑定的 visual_hash 已过期（stale: {recorded_visual_hash[:12]}… != 当前 {current_visual_hash[:12]}…），需重新盲审",
            "画面/scenes.js/分镜改动后，请重新独立盲审并写入当前项目 visual_hash",
        ))
    elif recorded_visual_hash:
        checks.append(_item(
            "gate4_blind_review_fresh",
            "gate4",
            "pass",
            "blind_review.json 已绑定当前项目 visual_hash（非过期盲审）",
        ))

    reviewer = str(data.get("reviewer_role") or "").strip().lower()
    if not reviewer or reviewer in ("author", "self", "writer"):
        checks.append(_item(
            "gate4_independent_reviewer",
            "gate4",
            "fail",
            f"审片者身份不独立（reviewer_role={reviewer!r}），禁止自写自评",
            "必须由独立审片官（如 independent_critic）盲审打分",
        ))
    else:
        checks.append(_item("gate4_independent_reviewer", "gate4", "pass", f"独立审片官已签署（{reviewer}）"))

    dims_raw = data.get("dimensions") if isinstance(data.get("dimensions"), dict) else {}
    weighted_sum = 0.0
    low_dims: list[str] = []
    weak_evidence: list[str] = []
    dim_scores: dict[str, int] = {}

    for key, label, weight in BLIND_REVIEW_DIMENSIONS:
        entry = dims_raw.get(key)
        if not isinstance(entry, dict) or entry.get("score") is None:
            low_dims.append(f"{label}(缺失)")
            continue
        sc_val = int(entry.get("score", 0))
        ev_txt = str(entry.get("evidence") or "").strip()
        dim_scores[key] = sc_val
        weighted_sum += (sc_val / 5.0) * 100.0 * weight
        if sc_val < min_dim_score:
            low_dims.append(f"{label}={sc_val}/5")
        if len(ev_txt) < 10:
            weak_evidence.append(label)

    total_score = round(weighted_sum, 1)
    veto_flags = [str(v).strip() for v in (data.get("veto_flags") or []) if str(v).strip()]

    if low_dims:
        checks.append(_item("gate4_dimension_veto", "gate4", "fail", f"盲审触发一票否决（存在低于 {min_dim_score}/5 的维度）: {', '.join(low_dims)}", "按盲审逐幕返工意见修改画面后重新盲审", low_dims))
    else:
        checks.append(_item("gate4_dimension_veto", "gate4", "pass", f"全部 6 维盲审评分均 >= {min_dim_score}/5"))

    if weak_evidence:
        checks.append(_item("gate4_evidence_required", "gate4", "fail", f"盲审缺少具体画面举证（禁止空口打分）: {', '.join(weak_evidence)}", "每个维度需写清至少 10 字的具体帧号与观感依据"))
    else:
        checks.append(_item("gate4_evidence_required", "gate4", "pass", "6 维评分均附具体画面举证"))

    if veto_flags:
        checks.append(_item("gate4_explicit_veto", "gate4", "fail", f"独立审片官亮出红牌一票否决: {'; '.join(veto_flags)}", "逐项解决红牌问题后复审", veto_flags))

    if total_score < min_total_score:
        checks.append(_item("gate4_total_score", "gate4", "fail", f"盲审综合得分 {total_score}/100 低于通过线 {min_total_score}", "对照低分维度重构后再审"))
    else:
        checks.append(_item("gate4_total_score", "gate4", "pass", f"独立盲审综合得分 {total_score}/100（通过线 {min_total_score}）"))

    fails = [c for c in checks if c["severity"] == "fail"]
    return {
        "gate": "gate4_blind_review",
        "status": "fail" if fails else "pass",
        "fail_count": len(fails),
        "warn_count": sum(1 for c in checks if c["severity"] == "warn"),
        "total_score": total_score,
        "dimension_scores": dim_scores,
        "veto_flags": veto_flags,
        "summary": str(data.get("summary") or ""),
        "rework_items": list(data.get("rework_items") or []),
        "review_path": str(review_path),
        "visual_hash": current_visual_hash,
        "blind_review_visual_hash": recorded_visual_hash,
        "stale": stale_visual_hash,
        "checks": checks,
    }


def check_blind_review(
    project_dir: str | Path,
    *,
    require_blind_review: bool = True,
    min_dim_score: int = 4,
    min_total_score: float = 85.0,
) -> dict[str, Any]:
    """核验 output/blind_review.json（含 visual_hash 过期 stale 判定）。"""
    return evaluate_gate4_blind_review(
        Path(project_dir),
        require_blind_review=require_blind_review,
        min_dim_score=min_dim_score,
        min_total_score=min_total_score,
    )


def write_blind_review(
    project_dir: str | Path,
    review: dict[str, Any],
) -> dict[str, Any]:
    """写入 output/blind_review.json 并自动绑定当前项目 visual_hash。"""
    proj = Path(project_dir).resolve()
    sb_path = proj / "storyboard.json"
    if not sb_path.is_file():
        raise FileNotFoundError(f"未找到分镜文件: {sb_path}")
    storyboard = json.loads(sb_path.read_text(encoding="utf-8"))
    from .qa import compute_visual_hash

    payload = dict(review or {})
    payload["visual_hash"] = compute_visual_hash(proj, storyboard)
    out_dir = proj / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "blind_review.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def _write_acceptance_markdown(report: dict[str, Any], md_path: Path) -> None:
    lines = [
        f"# 防劣质视频四道铁闸验收报告 — {report['project']}",
        "",
        f"- **最终结论**：`{report['status'].upper()}`（阻断 {report['fail_count']} / 提醒 {report['warn_count']}）",
        f"- **检测时间**：{report['checked_at']}",
        f"- **铁闸 1（静态扫雷）**：`{report['gates']['gate1']['status'].upper()}`",
        f"- **铁闸 2（DOM 真渲染体检）**：`{report['gates']['gate2']['status'].upper()}`",
        f"- **铁闸 3（连续运动法医）**：`{report['gates']['gate3']['status'].upper()}`",
        f"- **铁闸 4（独立盲审官）**：`{report['gates']['gate4']['status'].upper()}`（总分 {report['gates']['gate4'].get('total_score', 0)}/100）",
        "",
        "## 逐项体检明细",
        "",
        "| 铁闸 | 检查项 | 结果 | 详情 | 整改建议 |",
        "| :--- | :--- | :---: | :--- | :--- |",
    ]
    for gkey in ("gate1", "gate2", "gate3", "gate4"):
        for c in report["gates"][gkey].get("checks") or []:
            icon = "PASS" if c["severity"] == "pass" else ("WARN" if c["severity"] == "warn" else "FAIL")
            lines.append(
                f"| {c['gate']} | `{c['id']}` | **{icon}** | {c['detail'].replace('|', '/')} | {(c.get('fix_hint') or '-').replace('|', '/')} |"
            )
    if report["gates"]["gate2"].get("mobile_thumb_jpg"):
        lines.extend(["", f"手机缩略图可读检查图：`{report['gates']['gate2']['mobile_thumb_jpg']}`"])
    if report["gates"]["gate2"].get("payoff_audit_sheet_jpg"):
        lines.extend(["", f"关键台词秒级实帧验货单：`{report['gates']['gate2']['payoff_audit_sheet_jpg']}`"])
    if report["gates"]["gate3"].get("motion_profile_png"):
        lines.extend(["", f"运动法医曲线图：`{report['gates']['gate3']['motion_profile_png']}`"])
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_acceptance_gate(
    project_dir: str | Path,
    *,
    video_path: str | Path | None = None,
    require_blind_review: bool = True,
    sample_fps: float = 4.0,
    write: bool = True,
) -> dict[str, Any]:
    """执行完整四道铁闸防劣质审核验收并输出 JSON + Markdown 验收报告。"""
    proj = Path(project_dir).resolve()
    sb_path = proj / "storyboard.json"
    if not sb_path.is_file():
        raise FileNotFoundError(f"未找到分镜文件: {sb_path}")
    storyboard = json.loads(sb_path.read_text(encoding="utf-8"))

    g1 = run_gate1_static_code_audit(proj, storyboard)
    vp = Path(video_path).resolve() if video_path else None
    g2, g3 = run_gates_2_and_3_runtime_audit(proj, storyboard, video_path=vp, sample_fps=sample_fps)
    g4 = evaluate_gate4_blind_review(proj, require_blind_review=require_blind_review)

    all_checks = g1["checks"] + g2["checks"] + g3["checks"] + g4["checks"]
    fail_count = sum(1 for c in all_checks if c["severity"] == "fail")
    warn_count = sum(1 for c in all_checks if c["severity"] == "warn")
    status = "pass" if fail_count == 0 else "fail"
    from .qa import compute_audio_hash, compute_visual_hash

    visual_hash = compute_visual_hash(proj, storyboard)
    audio_hash = compute_audio_hash(storyboard)

    report = {
        "project": proj.name,
        "project_dir": str(proj),
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": status,
        "visual_hash": visual_hash,
        "audio_hash": audio_hash,
        "fail_count": fail_count,
        "warn_count": warn_count,
        "gates": {
            "gate1": g1,
            "gate2": g2,
            "gate3": g3,
            "gate4": g4,
        },
        "blocking_reasons": [f"[{c['gate']}/{c['id']}] {c['detail']}" for c in all_checks if c["severity"] == "fail"],
    }

    if write:
        out_dir = proj / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        audit_json = out_dir / "acceptance_audit.json"
        audit_md = out_dir / "acceptance_report.md"
        audit_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        _write_acceptance_markdown(report, audit_md)
        report["audit_json"] = str(audit_json)
        report["audit_md"] = str(audit_md)
    return report
