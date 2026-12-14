"""防劣质视频四道铁闸审核验收引擎（Anti-Slop 4-Gate Acceptance System）。

彻底堵死“做出垃圾还显示 QA 高分通过”的漏洞：
- 铁闸 1（静态扫雷）：扫描 storyboard / scenes.js / scenes.css，拦截无目标慢缩放、正弦波飘忽特效、非确定性时间与微软雅黑硬编码；
- 铁闸 2（浏览器 DOM 体检）：在真实 Chrome 舞台抽帧运行 __kouboInspectDom()，拦截叠字残影、PPT 装饰页眉、小字作文墙、文字裁切与字体回退；
- 铁闸 3（连续运动法医）：以 4fps 连续抽帧做 OpenCV 光流与仿射运动分析，生成运动曲线图 output/motion_profile.png，精准抓出无意义全局慢放大、飘忽往复晃动、全程微动无稳态阅读窗、死静止 PPT 与前 3 秒无钩子；
- 铁闸 4（独立盲审官 + 一票否决）：核验独立审片官出具的 output/blind_review.json 六维举证评分，任一维 < 4 分或总分 < 85 分直接一票否决阻断 render。
"""

from __future__ import annotations

import json
import math
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .config import ROOT_DIR, STAGE_HTML_PATH, resolve_canvas_size, resolve_ffmpeg_binaries
from .graphics import _CHROME_ARGS, _STEP_AND_CHECK_INIT_JS, _inject_stage_plugins, resolve_stage_plugins
from .speech_sync import build_stage_speech_payload

BANNED_AIMLESS_CAMERA_KINDS = frozenset({"dolly_drift", "settle_push"})
LEGACY_ZOOM_CAMERA_KINDS = frozenset({"push_in", "pull_out", "macro_focus"})
VALID_UI_FOCUS_MODES = frozenset({"cursor_zoom", "card_pullout", "clean_closeup", "spotlight_crop"})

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
            "单幕建议只推近 1 次（至多 1 次小幅平推），避免放大→缩回→再放大的来回抖动",
            bounce_scenes,
        ))

    fails = [c for c in checks if c["severity"] == "fail"]
    return {
        "gate": "gate1_static_code",
        "status": "fail" if fails else "pass",
        "fail_count": len(fails),
        "warn_count": sum(1 for c in checks if c["severity"] == "warn"),
        "checks": checks,
    }


# =============================================================================
# 铁闸 2（DOM 布局体检） + 铁闸 3（连续运动法医体检）
# =============================================================================
def _build_scene_probe_times(scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """为每幕选取 OPEN / ACTION / HOLD / LATE 四个 DOM 体检时刻。"""
    probes: list[dict[str, Any]] = []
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
                "no_edit": bool(sc.get("no_edit", False)),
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


def _render_mobile_thumb_sheet(
    out_path: Path,
    tiles: list[dict[str, Any]],
) -> None:
    """将每幕 HOLD 关键帧缩至真实手机横屏小窗宽度（360px）拼图，供审片官与用户一眼执行“手机眯眼测试”。"""
    if not tiles:
        return
    tile_w, tile_h = 360, 202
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


def _sample_video_frames_for_forensics(video_path: Path, sample_fps: float = 4.0) -> tuple[list[float], list[np.ndarray]]:
    """直接从已渲染成片按 4fps 抽样低清帧序列（320x180），速度极快。"""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return [], []
    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    stride = max(1, int(round(src_fps / max(1.0, sample_fps))))
    times: list[float] = []
    frames: list[np.ndarray] = []
    idx = 0
    while True:
        if not cap.grab():
            break
        if idx % stride == 0:
            ok, fr = cap.retrieve()
            if ok and fr is not None:
                small = cv2.resize(fr, (320, 180), interpolation=cv2.INTER_AREA)
                times.append(round(idx / max(1.0, src_fps), 3))
                frames.append(small)
        idx += 1
    cap.release()
    return times, frames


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

    dom_probes = _build_scene_probe_times(scenes)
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
                                "bgr": bgr_m,
                                "focus_label": f_lbl,
                                "unfocused_warn": bool(uf.get("raw_unfocused_ui_imgs")),
                            })
                    except Exception:
                        pass

            # 若无现成 MP4，在同一浏览器页用极速 JPEG 截屏采集 4fps 连续序列供铁闸 3 分析
            if target_times:
                for t in target_times:
                    page.evaluate("([t]) => window.__kouboStepAndCheck(t, false, 'all', false)", [t])
                    raw = page.screenshot(type="jpeg", quality=62)
                    arr = np.frombuffer(raw, dtype=np.uint8)
                    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                    if bgr is not None:
                        small = cv2.resize(bgr, (320, 180), interpolation=cv2.INTER_AREA)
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

    for r in dom_results:
        d = r.get("dom") or {}
        tag = f"{r['scene_id']}@{r['t']:.2f}s({r['phase']})"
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

    # 2.8 横屏软件界面手机可读性硬拦截（允许 OPEN 短暂全景锚点，但 ACTION/HOLD 必须真正聚焦看清）
    dom_by_scene: dict[int, list[dict[str, Any]]] = {}
    for r in dom_results:
        dom_by_scene.setdefault(int(r["scene_index"]), []).append(r)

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

        # 检查是否仅挂了 cursor_zoom 壳子却几乎没放大（< 1.32x）
        if all_modes == {"cursor_zoom"} and max_z < 1.32:
            ui_weak_zoom_hits.append(f"{sid}(cursor_zoom最大仅{max_z:.2f}x<1.32x)")

        # 检查 HOLD/LATE/ACTION 是否存在未聚焦缩小宽屏界面截图
        focus_phases = [r for r in s_probes if r["phase"] in ("ACTION", "HOLD", "LATE")]
        achieved_focus = any(
            any(m in ("card_pullout", "clean_closeup", "spotlight_crop") for m in (((r.get("dom") or {}).get("ui_focus") or {}).get("modes") or []))
            or (
                "cursor_zoom" in (((r.get("dom") or {}).get("ui_focus") or {}).get("modes") or [])
                and float((((r.get("dom") or {}).get("ui_focus") or {}).get("max_zoom") or 1.0)) >= 1.32
            )
            for r in focus_phases
        )
        hold_unfocused: list[dict[str, Any]] = []
        for r in focus_phases:
            if r["phase"] in ("HOLD", "ACTION"):
                uimgs = (((r.get("dom") or {}).get("ui_focus") or {}).get("raw_unfocused_ui_imgs") or [])
                if uimgs:
                    hold_unfocused.extend(uimgs)
        if hold_unfocused and not achieved_focus:
            u0 = hold_unfocused[0]
            ui_unfocused_hits.append(
                f"{sid}: 界面图 {u0.get('src')} ({u0.get('natW')}x{u0.get('natH')}) 缩在 {u0.get('renW')}x{u0.get('renH')} 框内({u0.get('scaleRatio')}x)且未启用有效聚焦"
            )

    if ui_unfocused_hits or ui_weak_zoom_hits:
        bad_msgs = ui_unfocused_hits + ui_weak_zoom_hits
        g2_checks.append(_item(
            "gate2_ui_focus_readability",
            "gate2",
            "fail",
            f"横屏界面手机小窗可读性拦截（{len(bad_msgs)} 幕未替观众聚焦看清小字）: {'; '.join(bad_msgs[:3])}",
            "使用四招聚焦工具箱之一：ctx.cursorFocusZoom(>=1.5x鼠标跟焦推近) / ctx.uiCardPullout(局部卡片剥离) / ctx.uiCleanCloseup(去噪特写重绘) / ctx.uiSpotlightCrop(局部大构图聚光)",
            bad_msgs[:6],
        ))
    else:
        g2_checks.append(_item(
            "gate2_ui_focus_readability",
            "gate2",
            "pass",
            f"横屏界面手机小窗可读性通过（已检测到 {len(dom_ui_focus_summary)} 幕有效聚焦，0 缩小未聚焦宽屏截图）",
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
        "ui_focus_summary": dom_ui_focus_summary,
        "mobile_thumb_jpg": str(mobile_thumb_path) if mobile_thumb_path.is_file() else "",
        "checks": g2_checks,
    }

    # ── 汇总铁闸 3（4fps 连续运动法医体检）───────────────────────────────────
    g3_checks: list[dict[str, Any]] = []
    diffs: list[float] = [0.0] * len(sample_frames)
    scales: list[float] = [1.0] * len(sample_frames)
    dxs: list[float] = [0.0] * len(sample_frames)
    dys: list[float] = [0.0] * len(sample_frames)

    # 裁掉底部 18% 字幕带，只分析主舞台区域
    crop_h = int(180 * 0.82)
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

    for idx, sc in enumerate(scenes):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", st + 1.0))
        dur = max(0.1, ed - st)
        sid = str(sc.get("id") or sc.get("renderer") or f"s{idx + 1:02d}")
        is_no_edit = bool(sc.get("no_edit", False))
        is_montage = bool(sc.get("montage", False))
        is_continuous = bool(sc.get("is_continuous_3d", False) or sc.get("is_real_video", False))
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
        idxs = [i for i, t in enumerate(sample_times) if st + 0.12 <= t <= ed - 0.08 and i > 0 and sample_times[i - 1] >= st]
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
            "violations": viols,
        })

    # (D) 0-3s 开场抓力与超 6.5s 死拖检测
    opening_diffs = [diffs[i] for i, t in enumerate(sample_times) if 0.05 <= t <= 3.15 and i > 0]
    opening_peak = max(opening_diffs) if opening_diffs else 0.0

    # 全局最长无变化死拖段（排除 no_edit 区间）
    no_edit_ranges = [(float(sc.get("start", 0.0)), float(sc.get("end", 0.0))) for sc in scenes if sc.get("no_edit")]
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
        g3_checks.append(_item("gate3_opening_hook", "gate3", "pass", f"前 3 秒具备清晰动态钩子（峰值变化 {opening_peak:.1%}）"))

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
        "checks": checks,
    }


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

    report = {
        "project": proj.name,
        "project_dir": str(proj),
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": status,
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
