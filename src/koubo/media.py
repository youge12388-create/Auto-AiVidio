"""原生 B-roll 媒体轨（media_clips）管理、静音高光切片与 PIL 亚像素推镜合成模块。

设计要点：
- 支持 4 种融合布局：
  1. full：全屏空镜切出（Cutaway，人声不断、原声强制静音、按需保留或隐藏顶栏）
  2. overlay：避人脸侧翼悬浮（40%-55% 宽度，同片固定单侧不左右乱跳，带圆角投影与淡入淡出）
  3. right_panel：右侧实拍画中画（配合左侧 9:16 主讲舱 panel）
  4. bg_dim：暗化动态视频/实景底纹（位于舞台底层，配合透明 HTML 动态图叠层）
- 静态配图/网页证据统一使用 PIL 浮点 box 亚像素推镜（默认 1.5%/s，上限 2.0%/s，绝不使用易抖动的 FFmpeg zoompan）。
- 真视频片段经 FFmpeg 预裁切为标准 30fps 静音高光短片，既保障 compose 顺序解码零卡顿，又能直接进入剪映独立 B-roll 媒体轨。
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import (
    ASSETS_BROLL_LIBRARY_DIR,
    DEFAULT_FONT_PATH,
    DEFAULT_FPS,
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
    ROOT_DIR,
    TOP_BAR_HEIGHT,
    resolve_ffmpeg_binaries,
)
from .probe import probe_video

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VALID_LAYOUTS = {"full", "overlay", "right_panel", "bg_dim"}
VALID_MEDIA_TYPES = {"video", "photo", "receipt", "ai_image"}
MAX_KEN_BURNS_RATE = 0.02


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def _smoothstep(u: float) -> float:
    u = _clamp(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def is_video_path(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTS


def is_image_path(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTS


def resolve_media_path(proj: Path, raw_src: str) -> Path:
    """按工程目录 -> 仓库根目录 -> 全局素材池顺序解析媒体路径。"""
    p = Path(raw_src)
    if p.is_absolute():
        return p
    cand_proj = (proj / p).resolve()
    if cand_proj.is_file():
        return cand_proj
    cand_root = (ROOT_DIR / p).resolve()
    if cand_root.is_file():
        return cand_root
    cand_lib = (ASSETS_BROLL_LIBRARY_DIR / p).resolve()
    if cand_lib.is_file():
        return cand_lib
    return cand_proj


def _resolve_default_overlay_side(storyboard: dict[str, Any], face: dict[str, Any]) -> str:
    """确定全片统一的侧翼悬浮方位，避免左右乱跳。"""
    meta_side = str((storyboard.get("meta") or {}).get("overlay_side", "")).strip().lower()
    if meta_side in ("left", "right"):
        return meta_side

    # 若存在左侧 card/panel 人像，默认放在右侧避让
    for kf in storyboard.get("person") or []:
        mode = kf.get("mode")
        if mode == "panel":
            x = float(kf.get("x", 60.0))
            return "right" if x < 960 else "left"
        if mode == "full" and kf.get("layout") == "card":
            align = str(kf.get("align", "left"))
            if align == "left":
                return "right"
            if align == "right":
                return "left"

    face_cx = float(face.get("cx", 0.5))
    return "right" if face_cx <= 0.52 else "left"


def _resolve_clip_box(
    clip: dict[str, Any],
    canvas_w: int,
    canvas_h: int,
    topbar_h: int,
    src_ar: float,
    default_side: str,
) -> tuple[int, int, int, int]:
    """计算媒体片段在 1920x1080 画布中的整数像素边界 (x, y, w, h)。"""
    custom_box = clip.get("box")
    if isinstance(custom_box, (list, tuple)) and len(custom_box) == 4:
        bx, by, bw, bh = [int(round(float(v))) for v in custom_box]
        bw = max(16, min(canvas_w, bw))
        bh = max(16, min(canvas_h, bh))
        bx = int(_clamp(bx, 0, canvas_w - bw))
        by = int(_clamp(by, 0, canvas_h - bh))
        return bx, by, bw, bh

    layout = clip["layout"]
    is_portrait = canvas_h > canvas_w
    if layout == "bg_dim":
        return 0, 0, canvas_w, canvas_h

    if layout == "full":
        y0 = topbar_h if clip.get("keep_topbar", True) else 0
        return 0, y0, canvas_w, max(16, canvas_h - y0)

    if layout == "right_panel":
        if is_portrait:
            # 9:16 竖屏：中下部宽幅实拍展示窗（避开顶部标题/主讲舱与底部 340px 字幕及抖音栏）
            margin_x = int(clip.get("margin_x", 48))
            w = max(320, canvas_w - margin_x * 2)
            target_ar = _clamp(src_ar if src_ar > 0.1 else (16.0 / 9.0), 0.75, 1.95)
            max_h = max(360, canvas_h - topbar_h - 680)
            h = min(max_h, max(440, int(round(w / target_ar))))
            x0 = (canvas_w - w) // 2
            y0 = int(clip.get("y", max(topbar_h + 260, (canvas_h - 320 - h) // 2 + 120)))
            y0 = int(_clamp(y0, topbar_h + 40, max(topbar_h + 40, canvas_h - 330 - h)))
            return x0, y0, w, h
        margin_r = int(clip.get("margin_x", 56))
        x0 = int(clip.get("x", 456))
        y0 = int(clip.get("y", max(topbar_h + 24, 96)))
        bottom_safe = int(clip.get("bottom_safe", 142))
        w = max(320, canvas_w - x0 - margin_r)
        h = max(240, canvas_h - y0 - bottom_safe)
        return x0, y0, w, h

    # overlay：横屏避人脸侧翼悬浮；竖屏居中偏上宽幅证据悬浮卡（留足底部 340px 字幕安全区）
    if is_portrait:
        width_ratio = _clamp(float(clip.get("overlay_width_ratio", 0.86)), 0.56, 0.92)
        w = int(round(canvas_w * width_ratio))
        top_safe = topbar_h + 110
        bottom_safe = 390
        max_h = max(320, canvas_h - top_safe - bottom_safe)
        target_ar = _clamp(src_ar if src_ar > 0.1 else (16.0 / 9.0), 0.65, 2.0)
        h = int(round(w / target_ar))
        if h > max_h:
            h = max_h
        elif h < 360:
            h = min(max_h, 420)
        x0 = (canvas_w - w) // 2
        y0 = top_safe + max(0, int((max_h - h) * 0.35))
        return x0, y0, w, h

    width_ratio = _clamp(float(clip.get("overlay_width_ratio", 0.46)), 0.34, 0.56)
    side = str(clip.get("overlay_side", "auto")).lower()
    if side not in ("left", "right"):
        side = default_side

    margin_x = int(clip.get("margin_x", 64))
    top_safe = topbar_h + 44
    bottom_safe = 152
    max_h = max(260, canvas_h - top_safe - bottom_safe)

    w = int(round(canvas_w * width_ratio))
    # 依据原素材宽高比估算舒适卡片高度，并钳位在视觉安全区内
    target_ar = _clamp(src_ar if src_ar > 0.1 else (16.0 / 9.0), 0.75, 2.0)
    h = int(round(w / target_ar))
    if h > max_h:
        h = max_h
        w = min(int(canvas_w * 0.56), max(int(canvas_w * 0.36), int(round(h * target_ar))))
    elif h < 360:
        h = min(max_h, 420)

    x0 = (canvas_w - margin_x - w) if side == "right" else margin_x
    y0 = top_safe + max(0, (max_h - h) // 2)
    return x0, y0, w, h


def _probe_media_dimensions(path: Path) -> tuple[int, int, float]:
    """探测图片或视频的 (width, height, duration_sec)。"""
    if not path.is_file():
        return 1920, 1080, 0.0
    if is_video_path(path):
        info = probe_video(path)
        return int(info["width"]), int(info["height"]), float(info["duration"])
    with Image.open(path) as im:
        w, h = im.size
    return int(w), int(h), 0.0


def normalize_media_clips(
    proj: Path,
    storyboard: dict[str, Any],
    duration: float,
    canvas_w: int = DEFAULT_WIDTH,
    canvas_h: int = DEFAULT_HEIGHT,
    topbar_h: int = TOP_BAR_HEIGHT,
    face: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """规范化 storyboard.media_clips，补全默认布局、时间区间、z_layer 与源尺寸。"""
    raw_clips = storyboard.get("media_clips") or []
    if not raw_clips:
        return []

    face_cfg = face or (storyboard.get("meta") or {}).get("face") or {"cx": 0.5, "cy": 0.4, "size": 0.55}
    default_side = _resolve_default_overlay_side(storyboard, face_cfg)

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_clips):
        src_raw = str(item.get("src", "")).strip()
        if not src_raw:
            continue
        src_path = resolve_media_path(proj, src_raw)

        raw_start = float(item.get("start", 0.0))
        raw_end = float(item.get("end", raw_start + 3.0))
        lead_sec = max(0.0, float(item.get("lead_sec", 0.0)))
        eff_start = _clamp(raw_start - lead_sec, 0.0, max(0.0, duration - 0.04))
        eff_end = _clamp(raw_end, eff_start + 0.04, duration)
        clip_dur = max(0.04, eff_end - eff_start)

        actual_kind = "video" if is_video_path(src_path) else ("photo" if is_image_path(src_path) else "unknown")
        declared_type = str(item.get("media_type", "")).strip().lower()
        if declared_type not in VALID_MEDIA_TYPES:
            media_type = "video" if actual_kind == "video" else "photo"
        else:
            media_type = declared_type

        layout = str(item.get("layout", "full")).strip().lower()
        if layout not in VALID_LAYOUTS:
            layout = "full"

        src_w, src_h, src_dur = _probe_media_dimensions(src_path) if src_path.is_file() else (1920, 1080, 0.0)
        src_ar = src_w / max(1, src_h)

        # z_layer 决定在合成栈中的层级
        default_z = {
            "bg_dim": "under_stage",
            "full": "over_person",
            "right_panel": "over_stage",
            "overlay": "over_person",
        }[layout]
        z_layer = str(item.get("z_layer", default_z))
        if z_layer not in ("under_stage", "over_stage", "over_person"):
            z_layer = default_z

        # Ken Burns 参数（仅静图生效）
        kb_raw = item.get("ken_burns")
        if kb_raw is False:
            kb_rate_raw = 0.0
            kb_focus = (0.5, 0.45)
        elif isinstance(kb_raw, dict):
            default_r = 0.010 if media_type == "receipt" else 0.015
            kb_rate_raw = float(kb_raw.get("rate_per_sec", default_r))
            foc = kb_raw.get("focus")
            if isinstance(foc, (list, tuple)) and len(foc) == 2:
                kb_focus = (_clamp(float(foc[0]), 0.0, 1.0), _clamp(float(foc[1]), 0.0, 1.0))
            else:
                kb_focus = (0.5, 0.15 if media_type == "receipt" else 0.45)
        else:
            kb_rate_raw = 0.0 if actual_kind == "video" else (0.010 if media_type == "receipt" else 0.015)
            kb_focus = (0.5, 0.15 if media_type == "receipt" else 0.45)

        fade_in = min(float(item.get("fade_in", 0.18)), clip_dur * 0.4)
        fade_out = min(float(item.get("fade_out", 0.18)), clip_dur * 0.4)
        default_dim = 0.68 if layout == "bg_dim" else 0.0
        default_blur = 16.0 if layout == "bg_dim" else 0.0
        default_desat = 0.34 if layout == "bg_dim" else 0.0
        default_radius = 22 if layout in ("overlay", "right_panel") else 0

        crop_pct_raw = item.get("crop_pct")
        if isinstance(crop_pct_raw, (list, tuple)) and len(crop_pct_raw) == 4:
            ct, cb, cl, cr = [_clamp(float(v), 0.0, 0.42) for v in crop_pct_raw]
            if ct + cb >= 0.85:
                ct, cb = 0.0, 0.0
            if cl + cr >= 0.85:
                cl, cr = 0.0, 0.0
            crop_pct = (round(ct, 4), round(cb, 4), round(cl, 4), round(cr, 4))
        else:
            crop_pct = (0.0, 0.0, 0.0, 0.0)

        frame_style = str(item.get("frame", "none")).strip().lower()
        if frame_style not in ("none", "saas_window", "saas_window_dark"):
            frame_style = "none"

        raw_source = str(item.get("source", "")).strip().lower()
        if raw_source not in ("own", "stock", "receipt", "ai"):
            low_src = src_raw.replace("\\", "/").lower()
            if media_type == "receipt" or "/receipts/" in low_src:
                raw_source = "receipt"
            elif "/own/" in low_src or "own_" in low_src or "_live" in low_src:
                raw_source = "own"
            else:
                raw_source = "stock"

        entry: dict[str, Any] = {
            **item,
            "id": str(item.get("id") or f"clip_{idx + 1:02d}"),
            "src_raw": src_raw,
            "src_path": src_path,
            "media_type": media_type,
            "source_origin": raw_source,
            "actual_kind": actual_kind,
            "declared_media_type": declared_type or media_type,
            "layout": layout,
            "z_layer": z_layer,
            "start": round(eff_start, 4),
            "end": round(eff_end, 4),
            "raw_start": round(raw_start, 4),
            "lead_sec": round(lead_sec, 4),
            "duration": round(clip_dur, 4),
            "trim_start": max(0.0, float(item.get("trim_start", 0.0))),
            "loop": bool(item.get("loop", True)),
            "ken_burns_rate_raw": round(kb_rate_raw, 5),
            "ken_burns_rate": round(_clamp(kb_rate_raw, 0.0, MAX_KEN_BURNS_RATE), 5),
            "ken_burns_focus": kb_focus,
            "fit": str(item.get("fit", "cover")).lower(),
            "crop_pct": crop_pct,
            "frame": frame_style,
            "window_title": str(item.get("window_title", "")).strip(),
            "status_badge": str(item.get("status_badge", "")).strip(),
            "overlay_side": str(item.get("overlay_side", default_side)).lower()
            if str(item.get("overlay_side", "auto")).lower() in ("left", "right")
            else default_side,
            "overlay_width_ratio": _clamp(float(item.get("overlay_width_ratio", 0.46)), 0.34, 0.56),
            "dim": _clamp(float(item.get("dim", default_dim)), 0.0, 0.92),
            "blur_sigma": _clamp(float(item.get("blur_sigma", item.get("blur", default_blur))), 0.0, 48.0),
            "desaturate": _clamp(float(item.get("desaturate", default_desat)), 0.0, 0.85),
            "vignette": bool(item.get("vignette", layout == "bg_dim")),
            "radius": max(0, int(item.get("radius", default_radius))),
            "keep_topbar": bool(item.get("keep_topbar", True)),
            "fade_in": max(0.0, fade_in),
            "fade_out": max(0.0, fade_out),
            "caption": str(item.get("caption", "")).strip(),
            "src_width": src_w,
            "src_height": src_h,
            "src_duration": round(src_dur, 3),
        }
        entry["box"] = _resolve_clip_box(entry, canvas_w, canvas_h, topbar_h, src_ar, default_side)
        normalized.append(entry)

    normalized.sort(key=lambda c: (c["start"], c["id"]))
    return normalized


def collect_bg_dim_intervals(clips: list[dict[str, Any]]) -> list[tuple[float, float]]:
    """收集所有需要舞台透明底层的 bg_dim 区间。"""
    return [(c["start"], c["end"]) for c in clips if c["layout"] == "bg_dim"]


def _cover_crop_box_float(
    src_w: int,
    src_h: int,
    target_w: int,
    target_h: int,
    focus: tuple[float, float],
) -> tuple[float, float, float, float]:
    """计算 cover 模式的基准浮点裁切框 (x0, y0, cw, ch)。"""
    target_ar = target_w / max(1, target_h)
    src_ar = src_w / max(1, src_h)
    fx, fy = focus
    if src_ar > target_ar:
        ch = float(src_h)
        cw = ch * target_ar
        x0 = _clamp(fx * src_w - cw * 0.5, 0.0, max(0.0, src_w - cw))
        y0 = 0.0
    else:
        cw = float(src_w)
        ch = cw / target_ar
        x0 = 0.0
        y0 = _clamp(fy * src_h - ch * 0.5, 0.0, max(0.0, src_h - ch))
    return x0, y0, cw, ch


def render_photo_subpixel(
    pil_img: Image.Image,
    target_w: int,
    target_h: int,
    elapsed_sec: float,
    rate_per_sec: float = 0.015,
    focus: tuple[float, float] = (0.5, 0.45),
    fit: str = "cover",
) -> np.ndarray:
    """使用 PIL 浮点 box 进行亚像素缓慢推镜渲染（零整数像素抖动），返回 BGR 数组。"""
    src_w, src_h = pil_img.size
    rate = _clamp(rate_per_sec, 0.0, MAX_KEN_BURNS_RATE)
    zoom = 1.0 + rate * max(0.0, elapsed_sec)

    if fit == "contain":
        # 适合需要完整展示边框的证据图：先等比缩放贴入深色底板，再微推
        scale = min(target_w / max(1, src_w), target_h / max(1, src_h))
        nw = max(2, int(round(src_w * scale)))
        nh = max(2, int(round(src_h * scale)))
        fitted = pil_img.resize((nw, nh), Image.Resampling.LANCZOS)
        bg = Image.new("RGB", (target_w, target_h), (18, 20, 26))
        bg.paste(fitted, ((target_w - nw) // 2, (target_h - nh) // 2))
        if zoom <= 1.0001:
            rgb = np.array(bg, dtype=np.uint8)
            return rgb[:, :, ::-1].copy()
        cw = target_w / zoom
        ch = target_h / zoom
        fx, fy = focus
        x0 = _clamp(fx * target_w - cw * 0.5, 0.0, target_w - cw)
        y0 = _clamp(fy * target_h - ch * 0.5, 0.0, target_h - ch)
        zoomed = bg.resize((target_w, target_h), Image.Resampling.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))
        rgb = np.array(zoomed, dtype=np.uint8)
        return rgb[:, :, ::-1].copy()

    bx, by, bw, bh = _cover_crop_box_float(src_w, src_h, target_w, target_h, focus)
    cw = bw / zoom
    ch = bh / zoom
    fx, fy = focus
    cx = bx + bw * fx
    cy = by + bh * fy
    x0 = _clamp(cx - cw * 0.5, 0.0, max(0.0, src_w - cw))
    y0 = _clamp(cy - ch * 0.5, 0.0, max(0.0, src_h - ch))
    x1 = min(float(src_w), x0 + cw)
    y1 = min(float(src_h), y0 + ch)

    out_im = pil_img.resize((target_w, target_h), Image.Resampling.LANCZOS, box=(x0, y0, x1, y1))
    rgb = np.array(out_im, dtype=np.uint8)
    return rgb[:, :, ::-1].copy()


def _clip_cache_signature(clip: dict[str, Any], fps: int) -> str:
    src_path: Path = clip["src_path"]
    st = src_path.stat()
    payload = {
        "src": str(src_path.resolve()),
        "size": st.st_size,
        "mtime": int(st.st_mtime),
        "trim_start": clip["trim_start"],
        "duration": clip["duration"],
        "loop": clip["loop"],
        "box": clip["box"],
        "crop_pct": clip.get("crop_pct", (0.0, 0.0, 0.0, 0.0)),
        "frame": clip.get("frame", "none"),
        "fps": fps,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _saas_window_bar_height(frame_style: str, total_h: int) -> int:
    if frame_style in ("saas_window", "saas_window_dark") and total_h >= 240:
        return 46
    return 0


_WINDOW_BAR_CACHE: dict[tuple[int, int, str, str, str], np.ndarray] = {}


def _get_saas_window_bar(
    tw: int,
    bar_h: int,
    frame_style: str,
    window_title: str,
    status_badge: str,
) -> np.ndarray:
    """缓存高定 macOS SaaS 窗口顶栏图像，避免逐帧反复加载字体与重绘。"""
    key = (tw, bar_h, frame_style, window_title, status_badge)
    cached = _WINDOW_BAR_CACHE.get(key)
    if cached is not None:
        return cached

    is_dark = frame_style == "saas_window_dark"
    bar_rgb = (24, 26, 34) if is_dark else (248, 249, 252)
    sep_rgb = (44, 48, 60) if is_dark else (228, 231, 238)
    title_rgb = (196, 202, 214) if is_dark else (92, 98, 112)

    bar_im = Image.new("RGB", (tw, bar_h), bar_rgb)
    draw = ImageDraw.Draw(bar_im)
    draw.line([(0, bar_h - 1), (tw, bar_h - 1)], fill=sep_rgb, width=1)

    dot_cy = bar_h // 2
    for idx, col in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        cx = 24 + idx * 20
        draw.ellipse([cx - 6, dot_cy - 6, cx + 6, dot_cy + 6], fill=col)

    try:
        font_title = ImageFont.truetype(str(DEFAULT_FONT_PATH), 18)
        font_badge = ImageFont.truetype(str(DEFAULT_FONT_PATH), 15)
    except Exception:
        font_title = ImageFont.load_default()
        font_badge = ImageFont.load_default()

    if window_title:
        tb = draw.textbbox((0, 0), window_title, font=font_title)
        text_w = tb[2] - tb[0]
        text_h = tb[3] - tb[1]
        tx = max(92, (tw - text_w) // 2)
        ty = (bar_h - text_h) // 2 - 2
        draw.text((tx, ty), window_title, fill=title_rgb, font=font_title)

    if status_badge:
        sb = draw.textbbox((0, 0), status_badge, font=font_badge)
        sw = sb[2] - sb[0]
        sh = sb[3] - sb[1]
        pw = sw + 34
        ph = 28
        px1 = tw - 18
        px0 = max(100, px1 - pw)
        py0 = (bar_h - ph) // 2
        pill_bg = (255, 255, 255) if is_dark else (20, 21, 27)
        pill_fg = (20, 21, 27) if is_dark else (255, 255, 255)
        draw.rounded_rectangle([px0, py0, px1, py0 + ph], radius=14, fill=pill_bg)
        gx = px0 + 13
        gy = py0 + ph // 2
        draw.ellipse([gx - 4, gy - 4, gx + 4, gy + 4], fill=(52, 211, 153))
        draw.text((px0 + 23, py0 + (ph - sh) // 2 - 2), status_badge, fill=pill_fg, font=font_badge)

    bar_bgr = np.array(bar_im, dtype=np.uint8)[:, :, ::-1].copy()
    if len(_WINDOW_BAR_CACHE) > 32:
        _WINDOW_BAR_CACHE.clear()
    _WINDOW_BAR_CACHE[key] = bar_bgr
    return bar_bgr


def _apply_saas_window_frame(
    content_bgr: np.ndarray,
    tw: int,
    th: int,
    frame_style: str,
    window_title: str = "",
    status_badge: str = "",
) -> np.ndarray:
    """为自有实机录屏/证据图套上高定 macOS SaaS 窗口顶栏（带缓存，零逐帧字体绘制开销）。"""
    bar_h = _saas_window_bar_height(frame_style, th)
    if bar_h <= 0:
        return content_bgr
    body_h = max(16, th - bar_h)
    if content_bgr.shape[1] != tw or content_bgr.shape[0] != body_h:
        body_bgr = cv2.resize(content_bgr, (tw, body_h), interpolation=cv2.INTER_LINEAR)
    else:
        body_bgr = content_bgr

    bar_bgr = _get_saas_window_bar(tw, bar_h, frame_style, window_title, status_badge)
    out = np.empty((th, tw, 3), dtype=np.uint8)
    out[:bar_h] = bar_bgr
    out[bar_h:] = body_bgr
    return out


def prepare_broll_video_clip(
    clip: dict[str, Any],
    out_dir: Path,
    fps: int = DEFAULT_FPS,
) -> Path:
    """将真视频 B-roll 预裁切为标准 30fps 静音高光 MP4（带缓存，供合成与剪映共享）。"""
    src_path: Path = clip["src_path"]
    if not src_path.is_file():
        raise FileNotFoundError(f"找不到 B-roll 视频素材: {src_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in clip["id"])
    out_mp4 = out_dir / f"{safe_id}.mp4"
    sig_file = out_dir / f"{safe_id}.sig"
    sig = _clip_cache_signature(clip, fps)

    if out_mp4.is_file() and sig_file.is_file() and sig_file.read_text(encoding="utf-8").strip() == sig:
        return out_mp4

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    _, _, tw, th = clip["box"]
    bar_h = _saas_window_bar_height(str(clip.get("frame", "none")), th)
    target_h = max(16, th - bar_h)
    # H.264 yuv420p 要求宽高为偶数
    enc_w = max(2, tw - (tw % 2))
    enc_h = max(2, target_h - (target_h % 2))
    trim_start = float(clip["trim_start"])
    dur = float(clip["duration"])
    src_dur = float(clip["src_duration"])
    need_loop = bool(clip["loop"]) and (src_dur <= 0.1 or (src_dur - trim_start) < dur - 0.05)

    ct, cb, cl, cr = clip.get("crop_pct", (0.0, 0.0, 0.0, 0.0))
    crop_prefix = ""
    if ct > 0.001 or cb > 0.001 or cl > 0.001 or cr > 0.001:
        w_ratio = max(0.1, 1.0 - cl - cr)
        h_ratio = max(0.1, 1.0 - ct - cb)
        crop_prefix = f"crop=iw*{w_ratio:.4f}:ih*{h_ratio:.4f}:iw*{cl:.4f}:ih*{ct:.4f},"

    vf = (
        f"fps={fps},"
        f"{crop_prefix}"
        f"scale={enc_w}:{enc_h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={enc_w}:{enc_h},setsar=1"
    )

    cmd: list[str] = [ffmpeg_bin, "-y", "-hide_banner", "-v", "error"]
    if need_loop:
        cmd += ["-stream_loop", "-1"]
    if trim_start > 0.001 and (src_dur <= 0.1 or trim_start < src_dur - 0.1):
        cmd += ["-ss", f"{trim_start:.3f}"]
    cmd += [
        "-i",
        str(src_path),
        "-t",
        f"{dur:.3f}",
        "-an",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    sig_file.write_text(sig, encoding="utf-8")
    return out_mp4


def _apply_dim_and_vignette(
    frame_bgr: np.ndarray,
    dim: float,
    vignette: bool,
    blur_sigma: float = 0.0,
    desaturate: float = 0.0,
) -> np.ndarray:
    if dim <= 0.005 and not vignette and blur_sigma <= 0.2 and desaturate <= 0.01:
        return frame_bgr
    work = frame_bgr
    h, w = work.shape[:2]
    # 电影级大光圈奶油景深柔焦（降采样高速高斯滤波，消除实拍锐边与前景图表打架）
    if blur_sigma > 0.25 and w >= 32 and h >= 32:
        down = 6
        sw, sh = max(8, w // down), max(8, h // down)
        small = cv2.resize(work, (sw, sh), interpolation=cv2.INTER_AREA)
        sig_s = max(0.6, blur_sigma / down)
        small = cv2.GaussianBlur(small, (0, 0), sig_s)
        work = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)

    out = work.astype(np.float32)
    # 适度收敛背景花哨饱和度，守护全片 60-30-10 单强调色纯净度
    if desaturate > 0.01:
        luma = (0.114 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.299 * out[:, :, 2])[:, :, None]
        ds = _clamp(desaturate, 0.0, 0.85)
        out = out * (1.0 - ds) + luma * ds

    if dim > 0.005:
        out *= (1.0 - _clamp(dim, 0.0, 0.92))

    if vignette:
        yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
        xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
        dist2 = xx * xx + yy * yy
        vig = np.clip(1.0 - 0.36 * dist2, 0.44, 1.0)[:, :, None]
        out *= vig
    return np.clip(out, 0, 255).astype(np.uint8)


def _draw_caption_badge(frame_bgr: np.ndarray, caption: str, font_path: str = DEFAULT_FONT_PATH) -> np.ndarray:
    if not caption:
        return frame_bgr
    h, w = frame_bgr.shape[:2]
    font_size = 20 if w >= 900 else 17
    font = ImageFont.truetype(font_path, font_size) if Path(font_path).is_file() else ImageFont.load_default()
    dummy = Image.new("RGBA", (10, 10))
    bbox = ImageDraw.Draw(dummy).textbbox((0, 0), caption, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 14, 7
    bw, bh = tw + pad_x * 2, th + pad_y * 2
    badge = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(badge)
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=8, fill=(14, 16, 22, 200), outline=(255, 255, 255, 50), width=1)
    d.text((pad_x - bbox[0], pad_y - bbox[1]), caption, font=font, fill=(242, 244, 248, 255))

    rgba = np.array(badge, dtype=np.uint8)
    bgr = rgba[:, :, [2, 1, 0]].astype(np.float32)
    alpha = rgba[:, :, 3:4].astype(np.float32) / 255.0

    x0 = max(12, w - bw - 18)
    y0 = max(12, h - bh - 16)
    x1 = min(w, x0 + bw)
    y1 = min(h, y0 + bh)
    pw, ph = x1 - x0, y1 - y0
    if pw > 0 and ph > 0:
        out = frame_bgr.copy()
        roi = out[y0:y1, x0:x1].astype(np.float32)
        out[y0:y1, x0:x1] = np.clip(roi * (1.0 - alpha[:ph, :pw]) + bgr[:ph, :pw] * alpha[:ph, :pw], 0, 255).astype(np.uint8)
        return out
    return frame_bgr


def _clip_envelope_alpha(clip: dict[str, Any], t: float) -> float:
    st, ed = clip["start"], clip["end"]
    if t < st or t > ed:
        return 0.0
    a = 1.0
    fi = clip["fade_in"]
    fo = clip["fade_out"]
    if fi > 0.001 and (t - st) < fi:
        a = min(a, _smoothstep((t - st) / fi))
    if fo > 0.001 and (ed - t) < fo:
        a = min(a, _smoothstep((ed - t) / fo))
    return _clamp(a, 0.0, 1.0)


class _RoundedMaskCache:
    """2x 超采样圆角与描边遮罩缓存。"""

    def __init__(self) -> None:
        self._cache: dict[tuple[int, int, int, int], tuple[np.ndarray, np.ndarray]] = {}

    def get(self, w: int, h: int, r: int, border_px: int = 3) -> tuple[np.ndarray, np.ndarray]:
        key = (w, h, min(r, w // 2, h // 2), border_px)
        if key in self._cache:
            return self._cache[key]
        rw, rh, rr, bp = key
        ss = 2
        pad = bp + 2
        mw, mh = rw + pad * 2, rh + pad * 2

        fill_hi = Image.new("L", (mw * ss, mh * ss), 0)
        ImageDraw.Draw(fill_hi).rounded_rectangle(
            [pad * ss, pad * ss, (pad + rw) * ss - 1, (pad + rh) * ss - 1],
            radius=rr * ss,
            fill=255,
        )
        fill_mask = np.array(fill_hi.resize((mw, mh), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

        stroke_hi = Image.new("L", (mw * ss, mh * ss), 0)
        if bp > 0:
            ImageDraw.Draw(stroke_hi).rounded_rectangle(
                [pad * ss, pad * ss, (pad + rw) * ss - 1, (pad + rh) * ss - 1],
                radius=rr * ss,
                outline=255,
                width=bp * ss,
            )
        stroke_mask = np.array(stroke_hi.resize((mw, mh), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

        if len(self._cache) > 48:
            self._cache.clear()
        self._cache[key] = (fill_mask, stroke_mask)
        return fill_mask, stroke_mask


def composite_media_clip(
    canvas: np.ndarray,
    clip_bgr: np.ndarray,
    clip: dict[str, Any],
    alpha_w: float,
    mask_cache: _RoundedMaskCache,
) -> None:
    """将单个 B-roll 画面按布局、圆角投影与淡入淡出合成到 canvas。"""
    if alpha_w <= 0.005:
        return

    ch, cw = canvas.shape[:2]
    x, y, tw, th = clip["box"]
    frame_style = str(clip.get("frame", "none"))
    bar_h = _saas_window_bar_height(frame_style, th)
    if bar_h > 0:
        clip_bgr = _apply_saas_window_frame(
            clip_bgr,
            tw,
            th,
            frame_style=frame_style,
            window_title=str(clip.get("window_title", "")),
            status_badge=str(clip.get("status_badge", "")),
        )
    elif clip_bgr.shape[1] != tw or clip_bgr.shape[0] != th:
        clip_bgr = cv2.resize(clip_bgr, (tw, th), interpolation=cv2.INTER_LANCZOS4)

    img = _apply_dim_and_vignette(
        clip_bgr,
        clip["dim"],
        clip["vignette"],
        blur_sigma=float(clip.get("blur_sigma", 0.0)),
        desaturate=float(clip.get("desaturate", 0.0)),
    )
    if clip["caption"]:
        img = _draw_caption_badge(img, clip["caption"])

    radius = int(clip["radius"])
    # 无圆角全幅（full / bg_dim）走快速矩形混合路径
    if radius <= 1 and clip["layout"] in ("full", "bg_dim"):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(cw, x + tw), min(ch, y + th)
        pw, ph = x1 - x0, y1 - y0
        if pw <= 0 or ph <= 0:
            return
        src_patch = img[y0 - y : y0 - y + ph, x0 - x : x0 - x + pw]
        if alpha_w >= 0.995:
            canvas[y0:y1, x0:x1] = src_patch
        else:
            roi = canvas[y0:y1, x0:x1].astype(np.float32)
            out = roi * (1.0 - alpha_w) + src_patch.astype(np.float32) * alpha_w
            canvas[y0:y1, x0:x1] = np.clip(out, 0, 255).astype(np.uint8)
        return

    border_px = 2 if clip["layout"] in ("overlay", "right_panel") else 0
    pad = border_px + 2
    fill_mask, stroke_mask = mask_cache.get(tw, th, radius, border_px=border_px)
    mh, mw = fill_mask.shape
    px0 = x - pad
    py0 = y - pad

    # 双层柔和弥散悬浮阴影（仅操作底边与侧边外溢带，避免对整块窗口内部做无意义的 float32 乘法）
    if clip["layout"] in ("overlay", "right_panel"):
        for off_x, off_y, strength in ((0, 20, 0.16), (0, 8, 0.18)):
            sx0 = px0 + off_x
            sy0 = py0 + off_y
            dx0, dy0 = max(0, sx0), max(0, sy0)
            dx1, dy1 = min(cw, sx0 + mw), min(ch, sy0 + mh)
            if dx1 > dx0 and dy1 > dy0:
                # 若不透明卡片完全盖住内部，只暗化底部露出的阴影条（加速 ~10x）
                if alpha_w >= 0.995 and off_x == 0 and off_y > 0:
                    strip_y0 = max(dy0, y + th - radius - 4)
                    if dy1 > strip_y0:
                        mx0, my0 = dx0 - sx0, strip_y0 - sy0
                        mx1, my1 = mx0 + (dx1 - dx0), my0 + (dy1 - strip_y0)
                        sh_a = fill_mask[my0:my1, mx0:mx1, None] * strength
                        roi_s = canvas[strip_y0:dy1, dx0:dx1].astype(np.float32)
                        canvas[strip_y0:dy1, dx0:dx1] = (roi_s * (1.0 - sh_a)).astype(np.uint8)
                else:
                    mx0, my0 = dx0 - sx0, dy0 - sy0
                    mx1, my1 = mx0 + (dx1 - dx0), my0 + (dy1 - dy0)
                    sh_a = fill_mask[my0:my1, mx0:mx1, None] * (strength * alpha_w)
                    roi_s = canvas[dy0:dy1, dx0:dx1].astype(np.float32)
                    canvas[dy0:dy1, dx0:dx1] = (roi_s * (1.0 - sh_a)).astype(np.uint8)

    dx0, dy0 = max(0, px0), max(0, py0)
    dx1, dy1 = min(cw, px0 + mw), min(ch, py0 + mh)
    if dx1 <= dx0 or dy1 <= dy0:
        return

    # 极速不透明路径（95%+ 的视频实录帧）：内部矩形直接零拷贝贴入，仅对四周圆角/细边带做浮点抗锯齿混合
    if alpha_w >= 0.995 and x >= 0 and y >= 0 and x + tw <= cw and y + th <= ch and tw > radius * 2 + 12 and th > radius * 2 + 12:
        band = radius + pad + 4
        is_dark_bg = float(np.mean(canvas[dy0 : min(dy1, dy0 + 16), dx0 : min(dx1, dx0 + 32)])) < 115.0
        bcol = np.array([250.0, 250.0, 252.0] if is_dark_bg else [24.0, 26.0, 32.0], dtype=np.float32)

        # 1. 中心大片不透明区域零浮点极速拷贝
        ix0, iy0 = x + band - pad, y + band - pad
        ix1, iy1 = x + tw - (band - pad), y + th - (band - pad)
        canvas[iy0:iy1, ix0:ix1] = img[iy0 - y : iy1 - y, ix0 - x : ix1 - x]

        # 2. 仅对四条薄边带做圆角+细描边抗锯齿混合（像素量缩减 ~85%）
        def _blend_strip(sy0_: int, sy1_: int, sx0_: int, sx1_: int) -> None:
            if sy1_ <= sy0_ or sx1_ <= sx0_:
                return
            lmx0, lmy0 = sx0_ - px0, sy0_ - py0
            lmx1, lmy1 = sx1_ - px0, sy1_ - py0
            af_s = fill_mask[lmy0:lmy1, lmx0:lmx1, None]
            roi_s = canvas[sy0_:sy1_, sx0_:sx1_].astype(np.float32)
            # 映射回 img 的有效子块
            fg_s = np.zeros_like(roi_s)
            fx0 = max(sx0_, x)
            fy0 = max(sy0_, y)
            fx1 = min(sx1_, x + tw)
            fy1 = min(sy1_, y + th)
            if fx1 > fx0 and fy1 > fy0:
                fg_s[fy0 - sy0_ : fy1 - sy0_, fx0 - sx0_ : fx1 - sx0_] = img[fy0 - y : fy1 - y, fx0 - x : fx1 - x]
            out_s = roi_s * (1.0 - af_s) + fg_s * af_s
            if border_px > 0:
                as_s = stroke_mask[lmy0:lmy1, lmx0:lmx1, None] * 0.28
                out_s = out_s * (1.0 - as_s) + bcol * as_s
            canvas[sy0_:sy1_, sx0_:sx1_] = np.clip(out_s, 0, 255).astype(np.uint8)

        _blend_strip(dy0, iy0, dx0, dx1)  # 顶边带
        _blend_strip(iy1, dy1, dx0, dx1)  # 底边带
        _blend_strip(iy0, iy1, dx0, ix0)  # 左边带
        _blend_strip(iy0, iy1, ix1, dx1)  # 右边带
        return

    padded = np.zeros((mh, mw, 3), dtype=np.float32)
    padded[pad : pad + th, pad : pad + tw] = img.astype(np.float32)

    mx0, my0 = dx0 - px0, dy0 - py0
    mx1, my1 = mx0 + (dx1 - dx0), my0 + (dy1 - dy0)
    af = fill_mask[my0:my1, mx0:mx1, None] * alpha_w
    as_ = stroke_mask[my0:my1, mx0:mx1, None] * (0.28 * alpha_w)

    roi = canvas[dy0:dy1, dx0:dx1].astype(np.float32)
    fg = padded[my0:my1, mx0:mx1]
    out = roi * (1.0 - af) + fg * af
    if border_px > 0:
        is_dark_bg = float(np.mean(roi)) < 115.0
        bcol = np.array([250.0, 250.0, 252.0] if is_dark_bg else [24.0, 26.0, 32.0], dtype=np.float32)
        out = out * (1.0 - as_) + bcol * as_
    canvas[dy0:dy1, dx0:dx1] = np.clip(out, 0, 255).astype(np.uint8)


class MediaClipTrack:
    """管理整条视频的所有 media_clips 预裁切、缓存图像解码与按层合成。"""

    def __init__(
        self,
        proj: Path,
        storyboard: dict[str, Any],
        duration: float,
        canvas_w: int = DEFAULT_WIDTH,
        canvas_h: int = DEFAULT_HEIGHT,
        fps: int = DEFAULT_FPS,
        topbar_h: int = TOP_BAR_HEIGHT,
        face: dict[str, Any] | None = None,
        prepare_videos: bool = True,
    ) -> None:
        self.proj = proj
        self.fps = fps
        self.canvas_w = canvas_w
        self.canvas_h = canvas_h
        self.clips = normalize_media_clips(
            proj,
            storyboard,
            duration=duration,
            canvas_w=canvas_w,
            canvas_h=canvas_h,
            topbar_h=topbar_h,
            face=face,
        )
        self.broll_cache_dir = proj / "output" / "assets" / "broll_clips"
        self._mask_cache = _RoundedMaskCache()
        self._pil_cache: dict[str, Image.Image] = {}
        self._caps: dict[str, cv2.VideoCapture] = {}
        self._cap_next_idx: dict[str, int] = {}
        self._last_frames: dict[str, np.ndarray] = {}

        if prepare_videos:
            for c in self.clips:
                if c["actual_kind"] == "video":
                    c["prepared_path"] = prepare_broll_video_clip(c, self.broll_cache_dir, fps=fps)

    def has_clips(self) -> bool:
        return bool(self.clips)

    def bg_dim_intervals(self) -> list[tuple[float, float]]:
        return collect_bg_dim_intervals(self.clips)

    def is_bg_dim_active(self, t: float) -> bool:
        return any(c["layout"] == "bg_dim" and c["start"] <= t <= c["end"] for c in self.clips)

    def has_full_cover_no_topbar(self, t: float) -> bool:
        return any(
            c["layout"] == "full" and not c["keep_topbar"] and c["start"] <= t <= c["end"]
            for c in self.clips
        )

    def _get_pil(self, clip: dict[str, Any]) -> Image.Image:
        key = str(clip["src_path"])
        if key not in self._pil_cache:
            with Image.open(clip["src_path"]) as im:
                self._pil_cache[key] = im.convert("RGB")
        return self._pil_cache[key]

    def _read_video_frame(self, clip: dict[str, Any], elapsed_sec: float, sequential: bool) -> np.ndarray:
        cid = clip["id"]
        vpath = Path(clip.get("prepared_path") or clip["src_path"])
        frame_idx = max(0, int(round(elapsed_sec * self.fps)))

        cap = self._caps.get(cid)
        if cap is None:
            cap = cv2.VideoCapture(str(vpath))
            if not cap.isOpened():
                raise RuntimeError(f"无法打开 B-roll 视频片段: {vpath}")
            self._caps[cid] = cap
            self._cap_next_idx[cid] = 0

        expected_next = self._cap_next_idx.get(cid, 0)
        if not sequential or frame_idx < expected_next or (frame_idx - expected_next) > 2:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            expected_next = frame_idx

        frame: np.ndarray | None = None
        while expected_next <= frame_idx:
            ok, f = cap.read()
            if not ok or f is None:
                break
            frame = f
            expected_next += 1
        self._cap_next_idx[cid] = expected_next

        if frame is not None:
            self._last_frames[cid] = frame
            return frame
        if cid in self._last_frames:
            return self._last_frames[cid]
        _, _, tw, th = clip["box"]
        return np.zeros((th, tw, 3), dtype=np.uint8)

    def _release_expired_caps(self, t: float) -> None:
        for c in self.clips:
            cid = c["id"]
            if cid in self._caps and t > c["end"] + 0.1:
                self._caps[cid].release()
                del self._caps[cid]
                self._cap_next_idx.pop(cid, None)
                self._last_frames.pop(cid, None)

    def render_layer(self, canvas: np.ndarray, t: float, z_layer: str, sequential: bool = True) -> bool:
        """在指定层级（under_stage / over_stage / over_person）渲染全部激活的 media_clips。"""
        rendered_any = False
        for clip in self.clips:
            if clip["z_layer"] != z_layer:
                continue
            alpha_w = _clip_envelope_alpha(clip, t)
            if alpha_w <= 0.005:
                continue
            elapsed = max(0.0, t - clip["start"])
            _, _, tw, th = clip["box"]
            if clip["actual_kind"] == "video":
                frame_bgr = self._read_video_frame(clip, elapsed, sequential=sequential)
            else:
                pil_im = self._get_pil(clip)
                ct, cb, cl, cr = clip.get("crop_pct", (0.0, 0.0, 0.0, 0.0))
                if ct > 0.001 or cb > 0.001 or cl > 0.001 or cr > 0.001:
                    iw, ih = pil_im.size
                    pil_im = pil_im.crop((
                        int(round(iw * cl)),
                        int(round(ih * ct)),
                        int(round(iw * (1.0 - cr))),
                        int(round(ih * (1.0 - cb))),
                    ))
                bar_h = _saas_window_bar_height(str(clip.get("frame", "none")), th)
                frame_bgr = render_photo_subpixel(
                    pil_im,
                    tw,
                    max(16, th - bar_h),
                    elapsed_sec=elapsed,
                    rate_per_sec=clip["ken_burns_rate"],
                    focus=clip["ken_burns_focus"],
                    fit=clip["fit"],
                )
            composite_media_clip(canvas, frame_bgr, clip, alpha_w, self._mask_cache)
            rendered_any = True

        if sequential:
            self._release_expired_caps(t)
        return rendered_any

    def close(self) -> None:
        for cap in self._caps.values():
            cap.release()
        self._caps.clear()
        self._cap_next_idx.clear()
        self._last_frames.clear()
        self._pil_cache.clear()
