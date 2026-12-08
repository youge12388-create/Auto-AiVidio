"""前置风格定调预演图生成器（Lookdev）与对标视频/截图色彩风格反推模块。

在编写整份分镜 JSON 与长耗时渲染之前，仅需数秒即可用当前视频的真实出镜帧与真实口播文案，
批量合成多套美学母版（及可选对标参考视频/截图的复刻方案）的可视化对比预演图：
- output/style_preview.jpg（单屏看图拍板拼图）
- output/style_preview.html（含色卡、对标分析与一键配置片段的交互预览页）
- output/lookdev/lookdev_manifest.json
"""

from __future__ import annotations

import base64
import colorsys
import html
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from .compose import (
    _MaskCache,
    _build_person_timeline,
    _build_subtitle_renderer,
    _compose_frame,
    _eval_person_state,
)
from .config import (
    DEFAULT_FONT_PATH,
    STAGE_HTML_PATH,
    TOP_BAR_HEIGHT,
    resolve_canvas_size,
    resolve_ffmpeg_binaries,
)
from .face import detect_video_face, load_project_face
from .graphics import _inject_stage_plugins, resolve_stage_plugins
from .media import IMAGE_EXTS, VIDEO_EXTS
from .probe import probe_video
from .themes import THEMES, get_theme, get_tokens, list_all_themes, list_themes, resolve_stage_theme_binding
from .visual_library import (
    apply_profile_to_meta,
    load_active_creator_profile,
    load_creator_profile,
    load_custom_style,
    load_film_history_theme,
    recommend_film_history_styles,
    remix_themes,
    save_style_from_reference,
)

# 注意：下表 graphic_template 仅作为前置看图定调时的单张配色/字体演示卡，绝不代表主题与动效绑定；
# 正式分镜中全部 64 套动效按内容句意平等选角，均可套用任意 10 套主题色板。
_THEME_LOOKDEV_DEFAULTS: dict[str, dict[str, str]] = {
    "saas_violet": {"tag": "AI 工具 / 方法论 / 效率实录", "graphic_template": "saas_hero_metric", "chrome": "default"},
    "editorial_mono": {"tag": "深度评论 / 观点杂志 / 社论朱砂", "graphic_template": "editorial_stat_sheet", "chrome": "default"},
    "wallstreet_gold": {"tag": "财经宏观 / 商业算账 / ROI 研判", "graphic_template": "editorial_stat_sheet", "chrome": "default"},
    "cinema_atelier": {"tag": "人物故事 / 造物纪录 / 无顶栏电影风", "graphic_template": "atelier_title_plate", "chrome": "none"},
    "cyber_prism": {"tag": "3D 动效 / 硬核工程 / 开发者架构", "graphic_template": "kinetic_stamp_pop", "chrome": "default"},
    "gallery_white": {"tag": "瑞士画廊 / AI 周报 / 资讯速递", "graphic_template": "kinetic_stamp_pop", "chrome": "default"},
    "archival_paper": {"tag": "档案纸 / 浓缩咖啡馆 / 科普人文", "graphic_template": "editorial_stat_sheet", "chrome": "default"},
    "midnight_blueprint": {"tag": "午夜蓝图 / 极客炫技 / 系统工程", "graphic_template": "card_stack_3d", "chrome": "default"},
    "porcelain_jade": {"tag": "青瓷玉润 / 开源发布 / 独立产品", "graphic_template": "asymmetric_focus_morph", "chrome": "default"},
    "warm_studio": {"tag": "暖纸手账 / 教程分享 / 生活方式", "graphic_template": "card_flip_reveal", "chrome": "default"},
}


def _build_style_presets() -> dict[str, dict[str, Any]]:
    presets: dict[str, dict[str, Any]] = {}
    for tid in list_themes():
        th = THEMES[tid]
        lt = get_tokens(tid, "light")
        dk = get_tokens(tid, "dark")
        meta_cfg = _THEME_LOOKDEV_DEFAULTS.get(tid, {})
        sub_style = "cinema" if tid == "cinema_atelier" else str(th.get("subtitle") or "capsule_dark")
        presets[tid] = {
            "name": th["label"],
            "tag": meta_cfg.get("tag") or " / ".join(th.get("genre_refs") or []),
            "aesthetic": tid,
            # Render BOTH light (left frame) and dark (right frame) polarities per Blueprint §3.4 C-9
            "presenter_theme": "light",
            "graphic_theme": "dark",
            "graphic_template": meta_cfg.get("graphic_template", "kinetic_stamp_pop"),
            "subtitle_style": sub_style,
            "chrome": meta_cfg.get("chrome", "default"),
            "swatches": [lt["bg"], dk["bg"], lt["accent"], dk["accent"]],
        }
    return presets


STYLE_PRESETS: dict[str, dict[str, Any]] = _build_style_presets()

DEFAULT_LOOKDEV_STYLES = ["saas_violet", "editorial_mono", "archival_paper", "midnight_blueprint"]

_METRIC_RE = re.compile(
    r"([¥$￥]?\d+(?:\.\d+)?\s*(?:%|倍|x|X|×|万|亿|小时|分钟|秒|个|套|步|天|年|H|h|K|k|M)?)"
)
_FILLER_PREFIX_RE = re.compile(r"^(?:大家好|哈喽|hello|ok|废话少说|那今天|今天|首先|然后|其实|但是|所以|就是|那个|呃|嗯)[，,、\s]*", re.I)


def _trim_text(text: str, limit: int) -> str:
    s = re.sub(r"\s+", " ", text or "").strip()
    if len(s) <= limit:
        return s
    return s[: max(2, limit - 1)].rstrip("，,、：:；; ") + "…"


def extract_script_snippets(
    project_dir: str | Path,
    text_override: str | None = None,
) -> dict[str, Any]:
    """从当前项目的真实字幕或文案中提取开场金句、核心数字、要点与样板字幕，杜绝假数据预演。"""
    proj = Path(project_dir).resolve()
    lines: list[str] = []

    if text_override and text_override.strip():
        lines = [p.strip() for p in re.split(r"[。！？!?；;\n]+", text_override) if p.strip()]
    else:
        sub_path = proj / "subtitles.json"
        if sub_path.is_file():
            try:
                subs = json.loads(sub_path.read_text(encoding="utf-8"))
                lines = [str(item.get("text", "")).strip() for item in subs if str(item.get("text", "")).strip()]
            except Exception:
                lines = []
        if not lines:
            txt_path = proj / "transcript.txt"
            if txt_path.is_file():
                for ln in txt_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    cleaned = re.sub(r"^\[[^\]]+\]\s*", "", ln).strip()
                    if cleaned:
                        lines.append(cleaned)

    full_text = " ".join(lines)

    # 1. 开场主标：优先找前 8 条里信息密度最高的一句
    hook_title = "三步搞定高质感口播精剪"
    for ln in lines[:10]:
        core = _FILLER_PREFIX_RE.sub("", ln).strip()
        if 6 <= len(core) <= 22:
            hook_title = core
            break
    else:
        if lines:
            hook_title = _trim_text(_FILLER_PREFIX_RE.sub("", lines[0]) or lines[0], 18)

    # 2. 样板底部字幕（保留真实口语，≤15字）
    sample_sub = "先看预演图定风格，再动手剪辑不返工"
    for ln in lines[:8]:
        if 6 <= len(ln) <= 16:
            sample_sub = ln
            break
    else:
        if lines:
            sample_sub = _trim_text(lines[0], 15)

    # 3. 提取真实数字指标
    metric_val = "3×"
    metric_unit = "提效"
    metric_note = "前置看图定调 · 告别盲剪返工"
    m_hit = _METRIC_RE.search(full_text)
    if m_hit:
        raw_m = m_hit.group(1).strip()
        num_m = re.match(r"([¥$￥]?\d+(?:\.\d+)?)\s*(.*)", raw_m)
        if num_m:
            metric_val = num_m.group(1)
            unit_part = (num_m.group(2) or "").strip()
            metric_unit = unit_part if unit_part else "核心指标"
        # 找包含该数字的原句作说明
        for ln in lines:
            if raw_m in ln or metric_val in ln:
                metric_note = _trim_text(ln, 20)
                break

    # 4. 提取 3 条分布在全片的真实要点（跳过与开场主标重复的句子）
    bullets: list[str] = []
    if len(lines) >= 2:
        cand_pool = [ln for ln in lines if _FILLER_PREFIX_RE.sub("", ln).strip() != hook_title and ln != hook_title]
        if cand_pool:
            step = max(1, len(cand_pool) // 3)
            picks = [cand_pool[0], cand_pool[min(len(cand_pool) - 1, step)], cand_pool[-1]]
            for p in picks:
                c = _trim_text(_FILLER_PREFIX_RE.sub("", p) or p, 16)
                if c and c not in bullets:
                    bullets.append(c)
    while len(bullets) < 3:
        defaults = ["真实出镜构图预演", "核心信息图风格校准", "确认分镜后一键成片"]
        bullets.append(defaults[len(bullets)])

    # 5. 高亮词（优先数字或英文专有名词，其次取主标后半段 4–6 字避免高亮“如果你只”类虚词）
    en_hit = re.search(r"[A-Za-z][A-Za-z0-9_-]{2,14}", hook_title)
    if metric_val in hook_title:
        highlight = metric_val
    elif en_hit:
        highlight = en_hit.group(0)
    elif len(hook_title) >= 6:
        highlight = hook_title[-4:]
    else:
        highlight = hook_title

    return {
        "hook_title": hook_title,
        "highlight": highlight,
        "sample_subtitle": sample_sub,
        "metric": metric_val,
        "unit": metric_unit,
        "metric_note": metric_note,
        "bullets": bullets[:3],
        "source_lines_count": len(lines),
    }


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{int(rgb[0]):02X}{int(rgb[1]):02X}{int(rgb[2]):02X}"


def _build_harmonious_palette(accent_rgb: tuple[int, int, int], is_dark: bool) -> dict[str, str]:
    """根据提取到的对标主强调色生成克制高定的 60-30-10 色板变量。"""
    r, g, b = accent_rgb
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    # 适度归一化饱和度与明度，避免廉价荧光刺眼或发灰
    s_clean = min(0.82, max(0.45, s))
    v_clean = min(0.92, max(0.55, v))
    ar, ag, ab = [int(round(c * 255)) for c in colorsys.hsv_to_rgb(h, s_clean, v_clean)]
    a2r, a2g, a2b = [int(round(c * 255)) for c in colorsys.hsv_to_rgb(h, min(0.90, s_clean * 1.05), max(0.38, v_clean * 0.78))]
    atr, atg, atb = [int(round(c * 255)) for c in colorsys.hsv_to_rgb(h, max(0.22, s_clean * 0.45), 0.96)]
    tintr, tintg, tintb = [int(round(c * 255)) for c in colorsys.hsv_to_rgb(h, 0.08, 0.99)]

    return {
        "accent": _rgb_to_hex((ar, ag, ab)),
        "accent_2": _rgb_to_hex((a2r, a2g, a2b)),
        "accent_tint": _rgb_to_hex((tintr, tintg, tintb)),
        "accent_soft": f"rgba({ar}, {ag}, {ab}, 0.16)",
        "accent_text": _rgb_to_hex((atr, atg, atb)),
        "glow_rgb": f"{ar}, {ag}, {ab}",
        "bg_light": "#FFFFFF" if not is_dark else "#FAF8F5",
        "bg_dark": "#111218" if not is_dark else "#0D0E12",
    }


def _sample_reference_frames(ref_path: Path, max_frames: int = 5) -> list[np.ndarray]:
    ext = ref_path.suffix.lower()
    if ext in IMAGE_EXTS:
        img = cv2.imread(str(ref_path))
        if img is None:
            raise ValueError(f"无法读取对标参考图片: {ref_path}")
        return [img]
    if ext in VIDEO_EXTS:
        cap = cv2.VideoCapture(str(ref_path))
        frames: list[np.ndarray] = []
        try:
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            if total > 0:
                fracs = np.linspace(0.12, 0.88, max_frames)
                for fr in fracs:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * fr))
                    ok, frame = cap.read()
                    if ok and frame is not None:
                        frames.append(frame)
            if not frames:
                ok, frame = cap.read()
                if ok and frame is not None:
                    frames.append(frame)
        finally:
            cap.release()
        if frames:
            return frames
        # OpenCV 兜底：使用 FFmpeg 抽 1 帧
        ffmpeg_bin, _ = resolve_ffmpeg_binaries()
        tmp_png = ref_path.with_suffix(".ref_tmp.png")
        try:
            subprocess.run(
                [ffmpeg_bin, "-y", "-v", "error", "-ss", "1.0", "-i", str(ref_path), "-frames:v", "1", str(tmp_png)],
                check=True,
            )
            img = cv2.imread(str(tmp_png))
            if img is not None:
                return [img]
        finally:
            if tmp_png.is_file():
                tmp_png.unlink(missing_ok=True)
        raise ValueError(f"无法从对标参考视频抽帧: {ref_path}")
    raise ValueError(f"不支持的对标参考格式（需视频或图片）: {ref_path}")


def analyze_reference_style(
    ref_path: str | Path,
    out_dir: str | Path,
) -> dict[str, Any]:
    """分析用户拖入的对标视频或参考截图，提取明暗基调、主强调色与可复用的 meta.palette。"""
    ref = Path(ref_path).resolve()
    if not ref.is_file():
        raise FileNotFoundError(f"找不到对标参考文件: {ref}")

    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    frames = _sample_reference_frames(ref, max_frames=5)

    # 保存参考抽帧条，便于审片页对照
    strip_tiles = [cv2.resize(f, (320, 180), interpolation=cv2.INTER_AREA) for f in frames]
    strip_img = np.hstack(strip_tiles)
    strip_path = out / "ref_keyframes.jpg"
    cv2.imwrite(str(strip_path), strip_img, [int(cv2.IMWRITE_JPEG_QUALITY), 88])

    lumas: list[float] = []
    sats: list[float] = []
    chroma_pixels_hsv: list[np.ndarray] = []
    chroma_pixels_rgb: list[np.ndarray] = []

    for f in frames:
        small = cv2.resize(f, (240, 135), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        lumas.append(float(np.median(hsv[:, :, 2])))
        sats.append(float(np.mean(hsv[:, :, 1])))

        h_ch = hsv[:, :, 0]
        s_ch = hsv[:, :, 1]
        v_ch = hsv[:, :, 2]
        # 挑出非灰白黑的高彩度候选强调色（略去纯肤色柔和区，除非全画面只有暖金）
        mask = (s_ch >= 75) & (v_ch >= 65)
        if np.any(mask):
            chroma_pixels_hsv.append(hsv[mask])
            chroma_pixels_rgb.append(rgb[mask])

    median_luma = float(np.median(lumas)) if lumas else 128.0
    mean_sat = float(np.mean(sats)) if sats else 40.0
    is_dark = median_luma < 118.0

    # 从高彩度像素按 18 个色相桶找最显著的主强调色
    accent_rgb = (124, 77, 255) if not is_dark else (232, 185, 91)
    if chroma_pixels_hsv:
        all_hsv = np.concatenate(chroma_pixels_hsv, axis=0)
        all_rgb = np.concatenate(chroma_pixels_rgb, axis=0)
        h_vals = all_hsv[:, 0].astype(np.int32)  # OpenCV H in [0, 179]
        # 按饱和度加权统计 18 个色相区间
        weights = all_hsv[:, 1].astype(np.float64) * (all_hsv[:, 2].astype(np.float64) / 255.0)
        hist, _ = np.histogram(h_vals, bins=18, range=(0, 180), weights=weights)
        best_bin = int(np.argmax(hist))
        lo_h, hi_h = best_bin * 10, (best_bin + 1) * 10
        in_bin = (h_vals >= lo_h) & (h_vals < hi_h)
        if np.any(in_bin):
            med_rgb = np.median(all_rgb[in_bin], axis=0)
            accent_rgb = (int(med_rgb[0]), int(med_rgb[1]), int(med_rgb[2]))

    palette = _build_harmonious_palette(accent_rgb, is_dark=is_dark)

    # 根据明暗与主色色相匹配最接近的基础母版
    ah, _, _ = colorsys.rgb_to_hsv(accent_rgb[0] / 255.0, accent_rgb[1] / 255.0, accent_rgb[2] / 255.0)
    hue_deg = ah * 360.0
    if is_dark:
        if 25 <= hue_deg <= 68:
            base_aes = "wallstreet_gold" if mean_sat >= 42 else "cinema_atelier"
        elif 175 <= hue_deg <= 245:
            base_aes = "cyber_prism"
        else:
            base_aes = "cinema_atelier" if mean_sat < 35 else "saas_violet"
    else:
        base_aes = "saas_violet"

    subtitle_style = "cinema" if base_aes == "cinema_atelier" else "pill"
    summary = {
        "ref_path": str(ref),
        "ref_keyframes": str(strip_path),
        "sampled_frames": len(frames),
        "median_luma": round(median_luma, 1),
        "mean_saturation": round(mean_sat, 1),
        "dominant_theme": "dark" if is_dark else "light",
        "extracted_accent_hex": palette["accent"],
        "recommended_base_aesthetic": base_aes,
        "recommended_subtitle_style": subtitle_style,
        "palette": palette,
    }
    (out / "ref_style_analysis.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def _load_presenter_frame(proj: Path) -> tuple[np.ndarray, int, int]:
    """加载真实出镜帧（优先 frame_mid.jpg，其次从 cut.mp4/input.mp4 抽取 25% 处帧）。"""
    mid_jpg = proj / "frame_mid.jpg"
    if mid_jpg.is_file():
        img = cv2.imread(str(mid_jpg))
        if img is not None:
            return img, img.shape[1], img.shape[0]

    for name in ("cut.mp4", "input.mp4"):
        vp = proj / name
        if vp.is_file():
            try:
                info = probe_video(vp)
                t_sample = max(0.1, float(info["duration"]) * 0.25)
                ffmpeg_bin, _ = resolve_ffmpeg_binaries()
                res = subprocess.run(
                    [
                        ffmpeg_bin,
                        "-v",
                        "error",
                        "-ss",
                        f"{t_sample:.3f}",
                        "-i",
                        str(vp),
                        "-frames:v",
                        "1",
                        "-f",
                        "rawvideo",
                        "-pix_fmt",
                        "bgr24",
                        "-",
                    ],
                    capture_output=True,
                    check=True,
                )
                w, h = int(info["width"]), int(info["height"])
                if len(res.stdout) >= w * h * 3:
                    frame = np.frombuffer(res.stdout[: w * h * 3], dtype=np.uint8).reshape((h, w, 3)).copy()
                    return frame, w, h
            except Exception:
                continue

    # 兜底：无视频源时生成雅致棚拍占位人像卡
    placeholder = np.full((1080, 1920, 3), (38, 34, 32), dtype=np.uint8)
    cv2.circle(placeholder, (960, 420), 140, (90, 86, 82), -1)
    cv2.ellipse(placeholder, (960, 860), (290, 320), 0, 180, 360, (74, 70, 66), -1)
    return placeholder, 1920, 1080


def _build_option_storyboard(
    option: dict[str, Any],
    snippets: dict[str, Any],
    *,
    cw: int,
    ch: int,
    brand: str,
    face: dict[str, Any],
) -> dict[str, Any]:
    aes = option["aesthetic"]
    p_theme = option["presenter_theme"]
    g_theme = option["graphic_theme"]
    g_tpl = option["graphic_template"]
    is_portrait = ch > cw

    if g_tpl == "saas_hero_metric":
        graphic_data: dict[str, Any] = {
            "icon": (brand[:1] if brand else "A").upper(),
            "brand_title": brand or "核心观点提炼",
            "subtitle": snippets["hook_title"],
            "metric": snippets["metric"],
            "unit": snippets["unit"],
            "convert_prefix": "核心要点 · ",
            "accent_value": _trim_text(snippets["bullets"][0], 11),
            "note": _trim_text(snippets["metric_note"], 16),
        }
    elif g_tpl == "editorial_stat_sheet":
        graphic_data = {
            "kicker": "核心观点与量化拆解",
            "model": snippets["hook_title"],
            "value_text": snippets["metric"],
            "unit": snippets["unit"],
            "note": snippets["metric_note"],
            "sheet_title": "分镜关键要点预览",
            "status_pill": f"● {option['name']}",
            "punchline": _trim_text(snippets["bullets"][0], 18),
            "rows": [
                {"label": snippets["bullets"][0], "val": "STEP 01"},
                {"label": snippets["bullets"][1], "val": "STEP 02"},
                {"label": snippets["bullets"][2], "val": "STEP 03"},
            ],
        }
    elif g_tpl == "atelier_title_plate":
        graphic_data = {
            "title": snippets["hook_title"],
            "en_subtitle": "STYLE LOOKDEV · CINEMATIC PREVIEW",
            "second_line": snippets["metric_note"],
            "stamp": f"{snippets['metric']} {snippets['unit']}".strip(),
        }
    elif g_tpl == "kinetic_stamp_pop":
        graphic_data = {
            "variant": "stamp",
            "eyebrow": f"{brand or 'LOOKDEV'} · {option['name']}",
            "eyebrow_at": 3.0,
            "text": snippets["hook_title"],
            "accent_words": [snippets["highlight"]],
            "start_at": 3.1,
            "subline": snippets["metric_note"],
            "subline_at": 3.5,
            "size": "l",
            "align": "center",
        }
    elif g_tpl == "card_stack_3d":
        graphic_data = {
            "variant": "isometric",
            "layers": [
                {"index": "01", "label": snippets["bullets"][0][:8], "kind": "text", "title": snippets["bullets"][0]},
                {"index": "02", "label": snippets["bullets"][1][:8], "kind": "chart"},
                {"index": "03", "label": snippets["bullets"][2][:8], "kind": "text", "title": snippets["hook_title"]},
            ],
            "top_frosted": True,
            "tilt_at": 3.0,
            "separate_at": 3.1,
            "pills_at": 3.2,
            "legend": {"pos": "right"},
        }
    elif g_tpl == "card_flip_reveal":
        graphic_data = {
            "variant": "pair",
            "title_pill": {"text": snippets["hook_title"], "accent": [snippets["highlight"]]},
            "cards": [
                {"front": {"index": "01", "title": snippets["bullets"][0]}, "back": {"media_kind": "component", "label": snippets["metric_note"], "index": "01"}, "badge_front": "×", "badge_back": "✓"},
                {"front": {"index": "02", "title": snippets["bullets"][1]}, "back": {"media_kind": "component", "label": snippets["bullets"][2], "index": "02"}, "badge_front": "×", "badge_back": "✓"},
            ],
            "flip_at": 3.2,
            "flip_ms": 400,
            "stagger_ms": 200,
        }
    elif g_tpl == "asymmetric_focus_morph":
        graphic_data = {
            "variant": "duo",
            "panels": [
                {"title": snippets["hook_title"], "sub": snippets["bullets"][0], "kpis": [{"label": snippets["unit"], "value": snippets["metric"]}]},
                {"title": snippets["bullets"][1], "sub": snippets["bullets"][2], "kpis": [{"label": "预览", "value": option["name"]}]},
            ],
            "focus_keys": [{"t": 3.0, "focus": 0}],
        }
    else:
        graphic_data = {
            "eyebrow": f"{brand or 'LOOKDEV'} · 风格预演",
            "title": snippets["hook_title"],
            "highlight": snippets["highlight"],
            "pills": snippets["bullets"][:3],
        }

    meta: dict[str, Any] = {
        "width": cw,
        "height": ch,
        "aspect": "9:16" if is_portrait else "16:9",
        "fps": 30,
        "aesthetic": aes,
        "brand": brand,
        "status_pill": option["name"],
        "chrome": option.get("chrome", "default"),
        "subtitle_style": option.get("subtitle_style", "pill"),
        "face": face,
    }
    if option.get("theme_overrides"):
        meta["theme_overrides"] = option["theme_overrides"]
    if option.get("palette"):
        meta["palette"] = option["palette"]

    person_kfs = [
        {"t": 0.0, "mode": "full", "layout": "card", "align": "left" if not is_portrait else "center"},
        {"t": 3.0, "mode": "hidden"},
    ]

    return {
        "meta": meta,
        "chapters": [
            {"name": "开场定调", "start": 0.0},
            {"name": "核心拆解", "start": 3.0},
        ],
        "person": person_kfs,
        "scenes": [
            {
                "start": 0.0,
                "end": 3.0,
                "template": "person_callout",
                "theme": p_theme,
                "data": {
                    "badge": f"方案 {option['code']} · {option['name']}",
                    "title": snippets["hook_title"],
                    "highlight": snippets["highlight"],
                    "cards": [
                        {"label": "01", "text": snippets["bullets"][0]},
                        {"label": "02", "text": snippets["bullets"][1]},
                    ],
                    "beats": [0.1, 0.3],
                },
            },
            {
                "start": 3.0,
                "end": 6.0,
                "template": g_tpl,
                "theme": g_theme,
                "data": graphic_data,
            },
        ],
    }


def _load_pil_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if Path(DEFAULT_FONT_PATH).is_file():
        return ImageFont.truetype(DEFAULT_FONT_PATH, size)
    return ImageFont.load_default()


def _hex_to_rgb(hx: str, default: tuple[int, int, int] = (124, 77, 255)) -> tuple[int, int, int]:
    s = hx.strip().lstrip("#")
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            return default
    return default


def _build_preview_grid_jpg(
    rendered_options: list[dict[str, Any]],
    out_jpg: Path,
    *,
    project_name: str,
    aspect_label: str,
    is_portrait: bool,
) -> None:
    """使用 PIL 中文字体合成高清晰单屏风格对比拼图 output/style_preview.jpg。"""
    if is_portrait:
        tile_w, tile_h = 330, 586
    else:
        tile_w, tile_h = 640, 360

    pad = 24
    col_gap = 18
    row_header_h = 56
    top_banner_h = 92
    row_h = row_header_h + tile_h + 16
    total_w = pad * 2 + tile_w * 2 + col_gap
    total_h = top_banner_h + pad + len(rendered_options) * (row_h + 14) + pad

    canvas = Image.new("RGB", (total_w, total_h), (14, 16, 22))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_pil_font(28)
    f_sub = _load_pil_font(16)
    f_opt = _load_pil_font(22)
    f_tag = _load_pil_font(15)

    # 顶栏提示
    draw.rectangle([0, 0, total_w, top_banner_h], fill=(20, 23, 32))
    draw.line([0, top_banner_h - 1, total_w, top_banner_h - 1], fill=(42, 47, 62), width=2)
    draw.text((pad, 18), f"风格定调预演图 · {project_name} ({aspect_label})", font=f_title, fill=(248, 250, 252))
    draw.text(
        (pad, 56),
        "请直接回复喜欢的方案编号（如 A / B / C / D），或指出想微调的配色、字号、字幕样式，确认后再进入分镜包装",
        font=f_sub,
        fill=(156, 163, 175),
    )

    y_cur = top_banner_h + pad
    for opt in rendered_options:
        # 卡片背景板
        draw.rounded_rectangle(
            [pad - 8, y_cur - 6, total_w - pad + 8, y_cur + row_h - 6],
            radius=14,
            fill=(22, 26, 36),
            outline=(45, 52, 68),
            width=1,
        )
        # 左侧方案编号胶囊
        accent_rgb = _hex_to_rgb(opt["swatches"][-1])
        draw.rounded_rectangle([pad + 4, y_cur + 8, pad + 92, y_cur + 42], radius=8, fill=accent_rgb)
        # 根据强调色亮度选黑白字
        lum = 0.299 * accent_rgb[0] + 0.587 * accent_rgb[1] + 0.114 * accent_rgb[2]
        badge_fg = (15, 17, 23) if lum > 155 else (255, 255, 255)
        draw.text((pad + 18, y_cur + 13), f"方案 {opt['code']}", font=f_tag, fill=badge_fg)

        draw.text((pad + 106, y_cur + 8), f"{opt['name']}  ({opt['key']})", font=f_opt, fill=(248, 250, 252))
        draw.text((pad + 106, y_cur + 35), opt["tag"], font=f_tag, fill=(148, 163, 184))

        # 右上角色卡小圆点
        sw_x = total_w - pad - 18
        for hx in reversed(opt["swatches"]):
            rgb = _hex_to_rgb(hx)
            draw.ellipse([sw_x - 20, y_cur + 16, sw_x, y_cur + 36], fill=rgb, outline=(220, 224, 234), width=1)
            sw_x -= 28

        # 贴两张实景图（左：真人出镜构图；右：核心信息图）
        img_y = y_cur + row_header_h
        for col_i, key_name in enumerate(("presenter_png", "graphic_png")):
            tile_x = pad + col_i * (tile_w + col_gap)
            im = Image.open(opt[key_name]).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            canvas.paste(im, (tile_x, img_y))
            draw.rectangle([tile_x, img_y, tile_x + tile_w - 1, img_y + tile_h - 1], outline=(58, 66, 84), width=1)

        y_cur += row_h + 14

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_jpg, quality=92)


def _write_preview_html(
    rendered_options: list[dict[str, Any]],
    out_html: Path,
    *,
    project_name: str,
    aspect_label: str,
    snippets: dict[str, Any],
    ref_analysis: dict[str, Any] | None,
) -> None:
    cards_html: list[str] = []
    for opt in rendered_options:
        p_b64 = base64.b64encode(Path(opt["presenter_png"]).read_bytes()).decode("ascii")
        g_b64 = base64.b64encode(Path(opt["graphic_png"]).read_bytes()).decode("ascii")
        swatches = "".join(
            f"<span class='sw' style='background:{html.escape(hx)}' title='{html.escape(hx)}'></span>"
            for hx in opt["swatches"]
        )
        meta_snippet = {"aesthetic": opt["aesthetic"], "subtitle_style": opt["subtitle_style"]}
        if opt.get("chrome") == "none":
            meta_snippet["chrome"] = "none"
        if opt.get("palette"):
            meta_snippet["palette"] = opt["palette"]
        meta_json = html.escape(json.dumps(meta_snippet, ensure_ascii=False))
        cards_html.append(
            f"<section class='opt-card'>"
            f"<div class='opt-head'><div><span class='code'>方案 {html.escape(opt['code'])}</span>"
            f"<h2>{html.escape(opt['name'])} <code>{html.escape(opt['key'])}</code></h2>"
            f"<p class='tag'>{html.escape(opt['tag'])}</p></div><div class='swatches'>{swatches}</div></div>"
            f"<div class='pair'>"
            f"<figure><img src='data:image/png;base64,{p_b64}' alt=''><figcaption>① 真人出镜构图 & 字幕样式</figcaption></figure>"
            f"<figure><img src='data:image/png;base64,{g_b64}' alt=''><figcaption>② 核心动态信息图基调</figcaption></figure>"
            f"</div>"
            f"<pre class='snippet'>storyboard.meta 推荐片段: {meta_json}</pre>"
            f"</section>"
        )

    ref_section = ""
    if ref_analysis:
        ref_b64 = base64.b64encode(Path(ref_analysis["ref_keyframes"]).read_bytes()).decode("ascii")
        ref_section = (
            f"<section class='ref-box'><h3>对标参考风格提取结果</h3>"
            f"<p>来源: <code>{html.escape(ref_analysis['ref_path'])}</code> · "
            f"基调: <b>{html.escape(ref_analysis['dominant_theme'])}</b> (中位亮度 {ref_analysis['median_luma']}) · "
            f"提取主强调色: <span class='sw inline' style='background:{html.escape(ref_analysis['extracted_accent_hex'])}'></span> "
            f"<code>{html.escape(ref_analysis['extracted_accent_hex'])}</code> · "
            f"匹配母版: <code>{html.escape(ref_analysis['recommended_base_aesthetic'])}</code></p>"
            f"<img class='ref-strip' src='data:image/jpeg;base64,{ref_b64}' alt='对标抽帧'></section>"
        )

    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>风格定调预演图 · {html.escape(project_name)}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#0C0E14;color:#F8FAFC;font:15px/1.6 "Microsoft YaHei",system-ui,sans-serif}}
header{{padding:22px 36px;background:#121520;border-bottom:1px solid #252A3A;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px}}
h1{{margin:0;font-size:21px}} .sub{{color:#94A3B8;font-size:13px;margin-top:4px}}
main{{max-width:1440px;margin:0 auto;padding:26px 32px;display:flex;flex-direction:column;gap:24px}}
.ref-box{{background:#141826;border:1px solid #2D354C;border-radius:14px;padding:18px 22px}}
.ref-box h3{{margin:0 0 8px 0;font-size:16px}} .ref-strip{{width:100%;max-width:960px;border-radius:10px;margin-top:10px;border:1px solid #2A3248}}
.opt-card{{background:#141722;border:1px solid #262C3E;border-radius:16px;padding:20px 24px}}
.opt-head{{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:14px;flex-wrap:wrap}}
.opt-head h2{{margin:4px 0 2px 0;font-size:19px}} .opt-head code{{font-size:13px;color:#A5B4FC;background:#1E2438;padding:2px 8px;border-radius:6px}}
.code{{display:inline-block;background:#7C4DFF;color:#FFF;font-weight:700;font-size:12px;padding:3px 10px;border-radius:999px;margin-bottom:4px}}
.tag{{margin:0;color:#94A3B8;font-size:13px}}
.swatches{{display:flex;gap:8px}} .sw{{width:22px;height:22px;border-radius:50%;border:1.5px solid rgba(255,255,255,.35);display:inline-block}}
.sw.inline{{width:14px;height:14px;vertical-align:middle;margin:0 4px}}
.pair{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}
figure{{margin:0}} figure img{{width:100%;border-radius:10px;border:1px solid #2B3246;display:block}}
figcaption{{font-size:12px;color:#94A3B8;margin-top:6px;text-align:center}}
.snippet{{margin:14px 0 0 0;padding:10px 14px;background:#0D1018;border:1px solid #23293A;border-radius:8px;color:#CBD5E1;font:12px/1.5 Consolas,monospace;overflow-x:auto}}
</style></head><body>
<header><div><h1>风格定调预演图 · {html.escape(project_name)}（{html.escape(aspect_label)}）</h1>
<div class="sub">使用真实出镜帧与真实口播文案「{html.escape(snippets['hook_title'])}」渲染 · 请先定风格再进入分镜包装</div></div></header>
<main>{ref_section}{"".join(cards_html)}</main></body></html>"""
    out_html.write_text(page, encoding="utf-8")


def _option_from_style_def(
    key: str,
    style_def: dict[str, Any],
    code: str,
    *,
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """将自定义/混搭风格定义转换为 lookdev 渲染选项，自动绑定 base_aesthetic + theme_overrides。"""
    base_aes = str(style_def.get("base_aesthetic") or key).strip().lower()
    if base_aes not in THEMES:
        base_aes = "saas_violet"
    meta_cfg = _THEME_LOOKDEV_DEFAULTS.get(base_aes, {})
    lt = style_def.get("light") or get_tokens(base_aes, "light")
    dk = style_def.get("dark") or get_tokens(base_aes, "dark")
    ov: dict[str, Any] = {
        "light": dict(lt),
        "dark": dict(dk),
        "surface": dict(style_def.get("surface") or {}),
        "type": dict(style_def.get("type") or {}),
        "motion_feel": style_def.get("motion_feel", "snappy"),
        "radius": dict(style_def.get("radius") or {"card": 16, "frame": 14, "pill": 999}),
    }
    sub_style = str(style_def.get("subtitle") or "capsule_dark")
    if isinstance(profile, dict):
        pm = apply_profile_to_meta({"aesthetic": base_aes, "theme_overrides": ov}, profile)
        ov = pm.get("theme_overrides") or ov
        if (pm.get("subtitle") or {}).get("style"):
            sub_style = str(pm["subtitle"]["style"])
    return {
        "key": key,
        "code": code,
        "name": str(style_def.get("label") or key),
        "tag": str(style_def.get("notes") or meta_cfg.get("tag") or "自定义/混搭双极性风格"),
        "aesthetic": base_aes,
        "presenter_theme": "light",
        "graphic_theme": "dark",
        "graphic_template": meta_cfg.get("graphic_template", "kinetic_stamp_pop"),
        "subtitle_style": sub_style,
        "chrome": meta_cfg.get("chrome", "default"),
        "swatches": [lt["bg"], dk["bg"], lt["accent"], dk["accent"]],
        "theme_overrides": ov,
        "style_id": key,
        "lineage": style_def.get("lineage"),
    }


def build_smart_lookdev_options(
    text: str,
    project_name: str,
    *,
    profile: dict[str, Any] | None = None,
    count: int = 4,
) -> list[dict[str, Any]]:
    """智能多元风格预演池：组合「主号/白紫底风 + 48 套影像史匹配皮肤 + 5 轴基因混搭 + 反差流派」，告别万年不变的固定 4 套。"""
    codes = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    options: list[dict[str, Any]] = []
    used_keys: set[str] = set()

    def _add_preset(key: str, *, apply_prof: bool = True) -> None:
        if key in used_keys or len(options) >= count:
            return
        if key in STYLE_PRESETS:
            preset = dict(STYLE_PRESETS[key])
            preset["key"] = key
            preset["code"] = codes[len(options)]
            if apply_prof and profile:
                pm = apply_profile_to_meta({"aesthetic": key}, profile)
                if pm.get("theme_overrides"):
                    preset["theme_overrides"] = pm["theme_overrides"]
                if (pm.get("subtitle") or {}).get("style"):
                    preset["subtitle_style"] = str(pm["subtitle"]["style"])
            options.append(preset)
            used_keys.add(key)
        else:
            st_def = load_custom_style(key) or load_film_history_theme(key)
            if st_def is not None:
                options.append(_option_from_style_def(st_def["id"], st_def, codes[len(options)], profile=profile if apply_prof else None))
                used_keys.add(st_def["id"])

    # 1. 保留创作者主号底风（默认白紫高定风 saas_violet，确保常用招牌风不丢）
    anchor_key = str((profile or {}).get("base_aesthetic") or "saas_violet").strip().lower()
    _add_preset(anchor_key, apply_prof=True)

    # 2. 从 48 套影像艺术史中按口播文案挑出最契合的 2 套可编译皮肤
    fh_recs = recommend_film_history_styles(text, limit=3, seed=project_name)
    primary_fh_id: str | None = None
    for fh in fh_recs:
        fid = str(fh.get("id") or "")
        if not fid or fid in used_keys:
            continue
        if primary_fh_id is None:
            primary_fh_id = fid
            _add_preset(fid, apply_prof=False)
            break

    # 3. 现场用「主号底风 × 影像史风格 × 反差基础风」进行 5 轴基因混搭裂变出 1 套专属皮肤
    if len(options) < count:
        contrast_base = "editorial_mono" if anchor_key != "editorial_mono" else "midnight_blueprint"
        remix_sources = [anchor_key]
        if primary_fh_id:
            remix_sources.append(primary_fh_id)
        remix_sources.append(contrast_base)
        remixed = remix_themes(remix_sources, count=2, seed=f"{project_name}_smart", profile=None)
        for rm in remixed:
            if rm["id"] not in used_keys and len(options) < count:
                options.append(_option_from_style_def(rm["id"], rm, codes[len(options)], profile=None))
                used_keys.add(rm["id"])
                break

    # 4. 第 4 套放第二流派影像史皮肤或高反差内置主题，拉开明暗/冷暖跨度
    for fh in fh_recs:
        fid = str(fh.get("id") or "")
        if fid and fid != primary_fh_id and fid not in used_keys and len(options) < count:
            _add_preset(fid, apply_prof=False)
            break

    for fallback in DEFAULT_LOOKDEV_STYLES:
        if len(options) >= count:
            break
        _add_preset(fallback, apply_prof=False)

    return options[:count]


def generate_style_previews(
    project_dir: str | Path,
    *,
    styles: list[str] | None = None,
    themes: list[str] | None = None,
    aspect: str | None = None,
    ref_path: str | Path | None = None,
    brand: str | None = None,
    text_override: str | None = None,
    remix_from: list[str] | None = None,
    remix_count: int = 4,
    profile: str | dict[str, Any] | None = None,
    save_ref_style: str | None = None,
    save_ref_label: str | None = None,
    smart_mix: bool = False,
) -> dict[str, Any]:
    """用当前项目的真实画面与真实文案生成多套风格预演图，支持内置/私人/48套影像史编译风、基因混搭、个人指纹与对标入库。"""
    proj = Path(project_dir).resolve()
    proj.mkdir(parents=True, exist_ok=True)
    out_dir = proj / "output"
    lookdev_dir = out_dir / "lookdev"
    lookdev_dir.mkdir(parents=True, exist_ok=True)

    # 读取已有 storyboard.json（若存在）中的默认配置
    existing_meta: dict[str, Any] = {}
    sb_file = proj / "storyboard.json"
    if sb_file.is_file():
        try:
            existing_meta = (json.loads(sb_file.read_text(encoding="utf-8")).get("meta") or {})
        except Exception:
            existing_meta = {}

    prof_obj: dict[str, Any] | None = None
    if isinstance(profile, str):
        p_str = profile.strip()
        if p_str.lower() == "auto":
            prof_obj = load_active_creator_profile()
        elif p_str and p_str.lower() not in ("none", "off"):
            prof_obj = load_creator_profile(p_str)
    elif isinstance(profile, dict):
        prof_obj = dict(profile)
    elif profile is None:
        prof_obj = load_active_creator_profile()

    meta_for_size = dict(existing_meta)
    if aspect:
        meta_for_size["aspect"] = aspect
        meta_for_size.pop("width", None)
        meta_for_size.pop("height", None)
    cw, ch, is_portrait = resolve_canvas_size(meta_for_size)
    aspect_label = "9:16 竖屏" if is_portrait else "16:9 横屏"
    brand_str = (
        brand
        if brand is not None
        else str((prof_obj or {}).get("brand") or existing_meta.get("brand") or proj.name.upper())
    )

    # 加载真实出镜帧与人脸构图
    src_frame, src_w, src_h = _load_presenter_frame(proj)
    face = load_project_face(proj, {"meta": existing_meta})
    if not (proj / "face_detect.json").is_file() and not existing_meta.get("face"):
        for cand_name in ("cut.mp4", "input.mp4"):
            vp = proj / cand_name
            if vp.is_file():
                try:
                    face = detect_video_face(vp, out_json=proj / "face_detect.json")["face"]
                except Exception:
                    pass
                break

    snippets = extract_script_snippets(proj, text_override=text_override)

    # 组装候选风格列表（支持内置 10 套、自定义收藏库、48 套影像艺术史编译风、基因混搭裂变与个人指纹压印）
    options: list[dict[str, Any]] = []
    codes = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if remix_from:
        remixed = remix_themes(remix_from, count=max(2, min(8, int(remix_count))), seed=proj.name, profile=prof_obj)
        for rm in remixed:
            options.append(_option_from_style_def(rm["id"], rm, codes[len(options)], profile=None))
    elif smart_mix and themes is None and not styles:
        sample_txt = text_override or " ".join(
            [snippets.get("hook_title", ""), snippets.get("sample_subtitle", ""), *(snippets.get("bullets") or [])]
        )
        options = build_smart_lookdev_options(sample_txt, proj.name, profile=prof_obj, count=4)
    else:
        chosen = themes if themes is not None else styles
        req_styles = list(chosen) if chosen else list(DEFAULT_LOOKDEV_STYLES)
        if "all" in req_styles:
            req_styles = list_all_themes(include_custom=True)
        for key in req_styles:
            if key in STYLE_PRESETS:
                preset = dict(STYLE_PRESETS[key])
                preset["key"] = key
                preset["code"] = codes[len(options)]
                if prof_obj:
                    pm = apply_profile_to_meta({"aesthetic": key}, prof_obj)
                    if pm.get("theme_overrides"):
                        preset["theme_overrides"] = pm["theme_overrides"]
                    if (pm.get("subtitle") or {}).get("style"):
                        preset["subtitle_style"] = str(pm["subtitle"]["style"])
                options.append(preset)
            else:
                custom_def = load_custom_style(key) or load_film_history_theme(key)
                if custom_def is not None:
                    options.append(_option_from_style_def(custom_def["id"], custom_def, codes[len(options)], profile=prof_obj))

    ref_analysis: dict[str, Any] | None = None
    saved_ref_style: dict[str, Any] | None = None
    if ref_path:
        if save_ref_style:
            saved_ref_style = save_style_from_reference(
                ref_path,
                style_id=save_ref_style,
                label=save_ref_label or None,
            )
            ref_analysis = saved_ref_style.get("ref_analysis")
            options.append(
                _option_from_style_def(
                    saved_ref_style["id"],
                    saved_ref_style,
                    codes[len(options)],
                    profile=prof_obj,
                )
            )
        else:
            ref_analysis = analyze_reference_style(ref_path, lookdev_dir)
            base_key = ref_analysis["recommended_base_aesthetic"]
            base_preset = dict(STYLE_PRESETS.get(base_key, STYLE_PRESETS["saas_violet"]))
            pal = ref_analysis["palette"]
            dom_theme = ref_analysis["dominant_theme"]
            options.append(
                {
                    "key": "ref_matched",
                    "code": codes[len(options)],
                    "name": "对标参考复刻风",
                    "tag": f"自动提取对标色 {pal['accent']} · 匹配 {base_key} ({dom_theme})",
                    "aesthetic": base_key,
                    "presenter_theme": dom_theme,
                    "graphic_theme": dom_theme,
                    "graphic_template": base_preset["graphic_template"],
                    "subtitle_style": ref_analysis["recommended_subtitle_style"],
                    "chrome": base_preset["chrome"],
                    "swatches": [pal["bg_dark"] if dom_theme == "dark" else pal["bg_light"], pal["accent_text"], pal["accent"]],
                    "palette": pal,
                }
            )

    if not options:
        raise ValueError(f"未匹配到有效风格预设，可选值: {', '.join(list_all_themes(include_custom=True))}")

    # 单浏览器实例高速渲染全部候选方案（每个方案 2 帧）
    css_paths, js_paths = resolve_stage_plugins(proj, {"meta": existing_meta})
    css_texts = [p.read_text(encoding="utf-8") for p in css_paths]
    js_texts = [p.read_text(encoding="utf-8") for p in js_paths]
    mask_cache = _MaskCache()

    rendered_options: list[dict[str, Any]] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-gpu-sandbox", "--allow-file-access-from-files"],
        )
        try:
            page = browser.new_page(viewport={"width": cw, "height": ch}, device_scale_factor=1)
            page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
            page.evaluate("() => document.fonts.ready")
            _inject_stage_plugins(page, css_texts, js_texts)

            for opt in options:
                sb = _build_option_storyboard(
                    opt,
                    snippets,
                    cw=cw,
                    ch=ch,
                    brand=brand_str,
                    face=face,
                )
                page.evaluate("sb => window.loadStoryboard(sb)", sb)
                aes = opt["aesthetic"]
                default_tb = 0 if (aes == "cinema_atelier" or opt.get("chrome") == "none") else TOP_BAR_HEIGHT
                timeline = _build_person_timeline(sb, src_w, src_h, cw, ch, topbar_h=default_tb, face_override=face)
                sub_renderer = _build_subtitle_renderer(cw, ch, sb["meta"], aes)

                out_files: dict[str, str] = {}
                for tag_name, t_val in (("presenter_png", 1.2), ("graphic_png", 4.4)):
                    page.evaluate("t => window.renderAt(t)", t_val)
                    png_bytes = page.screenshot(type="png")
                    gfx = cv2.imdecode(np.frombuffer(png_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
                    p_state = _eval_person_state(timeline, t_val)
                    canvas, _ = _compose_frame(
                        gfx,
                        src_frame,
                        p_state,
                        mask_cache,
                        sub_renderer,
                        snippets["sample_subtitle"],
                        face,
                        topbar_h=default_tb,
                        media_track=None,
                        t=t_val,
                        sequential=False,
                    )
                    out_png = lookdev_dir / f"style_{opt['code']}_{opt['key']}_{tag_name.split('_')[0]}.png"
                    cv2.imwrite(str(out_png), canvas)
                    out_files[tag_name] = str(out_png)

                rendered_options.append(
                    {
                        **opt,
                        **out_files,
                        "light_png": out_files["presenter_png"],
                        "dark_png": out_files["graphic_png"],
                        "polarities": [opt["presenter_theme"], opt["graphic_theme"]],
                    }
                )
        finally:
            browser.close()

    grid_jpg = out_dir / "style_preview.jpg"
    preview_html = out_dir / "style_preview.html"
    _build_preview_grid_jpg(
        rendered_options,
        grid_jpg,
        project_name=proj.name,
        aspect_label=aspect_label,
        is_portrait=is_portrait,
    )
    _write_preview_html(
        rendered_options,
        preview_html,
        project_name=proj.name,
        aspect_label=aspect_label,
        snippets=snippets,
        ref_analysis=ref_analysis,
    )

    manifest = {
        "project": proj.name,
        "aspect": "9:16" if is_portrait else "16:9",
        "canvas": {"width": cw, "height": ch},
        "snippets": snippets,
        "ref_analysis": ref_analysis,
        "saved_ref_style": saved_ref_style["id"] if saved_ref_style else None,
        "profile": prof_obj.get("id") if prof_obj else None,
        "style_preview_jpg": str(grid_jpg),
        "style_preview_html": str(preview_html),
        "options": rendered_options,
    }
    manifest_path = lookdev_dir / "lookdev_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    return manifest
