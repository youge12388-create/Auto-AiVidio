"""原生 B-roll 媒体轨（media_clips）管理、分辨率感知自适应画框与 PIL 亚像素推镜合成模块。

设计要点（Blueprint §3.3 B-1 & 契约 X3）：
- 分辨率感知画框求解器 `resolve_adaptive_frame`：
  * 非 ambient_bg/bg_dim 媒体默认 `fit="contain"`、面积克制在 24%–46%（横屏）/ 28%–50%（竖屏），硬上限放大倍率 `<= 1.25x`；
  * 竖图/手机录屏（`ar < 0.9`）在 `layout="auto"` 下自动路由到 `device_phone`，绝不 cover 裁切或模糊拉伸；
  * `full` 仅在放大 `<= 1.25x` 且（视频源 >= 1080p 或显式 `allow_fullbleed: true`）时保留，否则自动降级 `framed_center`；
  * `ambient_bg` / `bg_dim` 是唯一显式全屏氛围层（强制 `blur >= 10`、暗场 `brightness <= 0.42` / 亮场 `light_frost` 0.72 + `pan_vec` 漂移）。
- 6 种令牌化新框体（`mat / glass / browser / monitor / polaroid / device_phone`）+ 2 种兼容窗体（`saas_window / saas_window_dark`），
  均从 `themes.get_tokens()` 读取主题色并统一具备圆角遮罩、1px 细亮边与双层阴影。
- 支持入场/退场动画（`fade / spring_up / scale_pop / clip_reveal / glide_left / glide_right`）与 `box_keys` 画框变位插值（契约 X3 冻结缓动）。
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import math
import re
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

VALID_LAYOUTS = {
    "auto",
    "framed_center",
    "framed_left",
    "framed_right",
    "split_left",
    "split_right",
    "editorial_float",
    "device_phone",
    "pip_corner",
    "ambient_bg",
    # 旧值保留，但全部经过求解器护栏
    "full",
    "overlay",
    "right_panel",
    "bg_dim",
}

VALID_FRAMES = {
    "auto",
    "none",
    "mat",
    "glass",
    "browser",
    "monitor",
    "polaroid",
    "device_phone",
    "saas_window",
    "saas_window_dark",
}

VALID_MEDIA_TYPES = {"video", "photo", "receipt", "ai_image"}
AMBIENT_LAYOUTS = {"ambient_bg", "bg_dim"}
FRAMED_LAYOUTS = {
    "framed_center",
    "framed_left",
    "framed_right",
    "split_left",
    "split_right",
    "editorial_float",
    "device_phone",
    "pip_corner",
    "overlay",
    "right_panel",
}

MAX_UPSCALE_CRISP = 1.25
MAX_UPSCALE_OVERRIDE = 1.50
MAX_KEN_BURNS_RATE = 0.02
DEFAULT_FRAMED_KB_RATE = 0.015

# 预设面积、面积带、默认锚点与尺寸上限（横屏 16:9 基准）
_LAYOUT_SPECS: dict[str, dict[str, Any]] = {
    "framed_center": {"area": 0.34, "band": (0.24, 0.46), "anchor": (0.50, 0.52), "max_w": 0.62, "max_h": 0.72},
    "framed_left": {"area": 0.28, "band": (0.22, 0.38), "anchor": (0.31, 0.52), "max_w": 0.56, "max_h": 0.72},
    "framed_right": {"area": 0.28, "band": (0.22, 0.38), "anchor": (0.69, 0.52), "max_w": 0.56, "max_h": 0.72},
    "split_left": {"area": 0.32, "band": (0.22, 0.44), "anchor": (0.28, 0.52), "max_w": 0.50, "max_h": 0.76},
    "split_right": {"area": 0.32, "band": (0.22, 0.44), "anchor": (0.72, 0.52), "max_w": 0.50, "max_h": 0.76},
    "editorial_float": {"area": 0.22, "band": (0.16, 0.34), "anchor": (0.50, 0.50), "max_w": 0.52, "max_h": 0.68},
    "device_phone": {"area": 0.18, "band": (0.12, 0.34), "anchor": (0.50, 0.52), "max_w": 0.46, "max_h": 0.78},
    "pip_corner": {"area": 0.06, "band": (0.04, 0.08), "anchor": (0.84, 0.78), "max_w": 0.30, "max_h": 0.34},
    "overlay": {"area": 0.28, "band": (0.18, 0.42), "anchor": (0.72, 0.52), "max_w": 0.56, "max_h": 0.74},
    "right_panel": {"area": 0.36, "band": (0.22, 0.48), "anchor": (0.63, 0.50), "max_w": 0.68, "max_h": 0.78},
}

# 中性无色偏默认画框色板（无任何固定主题色；支持通过 meta.palette / clip.palette 自由定制）
_FALLBACK_TOKENS: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#FFFFFF",
        "bg_2": "#F4F4F5",
        "ink": "#141416",
        "muted": "#6B6B73",
        "card": "#FFFFFF",
        "rim": "rgba(20,20,22,0.12)",
        "accent": "#2563EB",
        "accent_2": "#1D4ED8",
        "accent_tint": "#EFF6FF",
        "neg": "#DC2626",
        "shadow": "0 24px 60px rgba(0,0,0,0.12)",
        "scrim_rgb": "255,255,255",
        "radius": {"card": 16, "frame": 14, "pill": 999},
    },
    "dark": {
        "bg": "#111114",
        "bg_2": "#09090B",
        "ink": "#F8FAFC",
        "muted": "#A1A1AA",
        "card": "rgba(24,24,27,0.88)",
        "rim": "rgba(255,255,255,0.16)",
        "accent": "#F4F4F5",
        "accent_2": "#D4D4D8",
        "accent_tint": "rgba(255,255,255,0.12)",
        "neg": "#F87171",
        "shadow": "0 32px 84px rgba(0,0,0,0.58)",
        "scrim_rgb": "17,17,20",
        "radius": {"card": 16, "frame": 14, "pill": 999},
    },
}


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def _smoothstep(u: float) -> float:
    u = _clamp(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def eval_easing(name: str, u: float) -> float:
    """契约 X3 冻结缓动公式（与 JS KouboStage.mediaBox 逐字等价）。"""
    x = _clamp(float(u), 0.0, 1.0)
    k = str(name or "inout_cubic").strip().lower()
    if k == "linear":
        return x
    if k == "out_cubic":
        return 1.0 - (1.0 - x) ** 3
    if k == "inout_cubic":
        return 4.0 * x * x * x if x < 0.5 else 1.0 - ((-2.0 * x + 2.0) ** 3) / 2.0
    if k == "out_quart":
        return 1.0 - (1.0 - x) ** 4
    if k == "out_back":
        return 1.0 + 2.70158 * ((x - 1.0) ** 3) + 1.70158 * ((x - 1.0) ** 2)
    return 4.0 * x * x * x if x < 0.5 else 1.0 - ((-2.0 * x + 2.0) ** 3) / 2.0


def _get_theme_tokens(
    aesthetic: str = "free",
    polarity: str = "dark",
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """解析自由画框与字幕的中性配色（已彻底去除固定主题包，完全尊重 meta.palette / overrides）。"""
    pol = "light" if str(polarity).strip().lower() == "light" else "dark"
    base = dict(_FALLBACK_TOKENS[pol])
    if isinstance(overrides, dict):
        # 既支持扁平自由调色盘 {bg, ink, card, accent, rim, ...}，也支持 {light: {...}, dark: {...}}
        for k, v in overrides.items():
            if k in ("light", "dark"):
                continue
            if v is not None:
                base[k] = v
        pol_ov = overrides.get(pol)
        if isinstance(pol_ov, dict):
            base.update(pol_ov)
    return base


def _parse_rgb_color(raw: Any, default: tuple[int, int, int] = (24, 23, 26)) -> tuple[int, int, int]:
    """解析 #RGB / #RRGGBB / rgb(...) / rgba(...) / 'r,g,b' 为 (R, G, B)。"""
    if not raw:
        return default
    s = str(raw).strip()
    if s.startswith("#"):
        hx = s[1:]
        if len(hx) == 3:
            hx = "".join(ch * 2 for ch in hx)
        if len(hx) >= 6:
            try:
                return int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
            except ValueError:
                return default
    m = re.findall(r"\d+(?:\.\d+)?", s)
    if len(m) >= 3:
        try:
            return (
                int(_clamp(float(m[0]), 0, 255)),
                int(_clamp(float(m[1]), 0, 255)),
                int(_clamp(float(m[2]), 0, 255)),
            )
        except ValueError:
            return default
    return default


def _rgb_to_bgr(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    return (rgb[2], rgb[1], rgb[0])


def _scene_polarity_at(storyboard: dict[str, Any], t: float) -> str:
    """判定某时间点所处镜头的明暗极性（light | dark）。"""
    for sc in storyboard.get("scenes") or []:
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", 0.0))
        if st - 1e-4 <= t <= ed + 1e-4:
            th = str(sc.get("theme", "")).strip().lower()
            if th in ("light", "dark"):
                return th
            if th == "split":
                return "dark"
    plan = (storyboard.get("meta") or {}).get("polarity_plan")
    if isinstance(plan, list):
        for seg in plan:
            if not isinstance(seg, dict):
                continue
            if float(seg.get("start", 0.0)) - 1e-4 <= t <= float(seg.get("end", 0.0)) + 1e-4:
                p = str(seg.get("polarity", "")).strip().lower()
                if p in ("light", "dark"):
                    return p
    return "dark"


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


def _frame_chrome_insets(frame_style: str, inner_h: int) -> tuple[int, int, int, int]:
    """返回框体装饰的四边外扩像素 (pad_l, pad_t, pad_r, pad_b)。"""
    fs = str(frame_style or "none").strip().lower()
    if fs in ("saas_window", "saas_window_dark"):
        return (0, 46 if inner_h >= 180 else 34, 0, 0)
    if fs == "browser":
        return (0, 44 if inner_h >= 180 else 32, 0, 0)
    if fs == "monitor":
        return (12, 12, 12, 26)
    if fs == "mat":
        return (18, 18, 18, 18)
    if fs == "polaroid":
        return (18, 18, 18, 54)
    if fs == "device_phone":
        return (14, 24, 14, 24)
    # glass / none 无额外外扩装饰边（描边与圆角绘制于边界内侧）
    return (0, 0, 0, 0)


def _default_radius_for_frame(frame_style: str, layout: str, tokens: dict[str, Any] | None = None) -> int:
    if layout in ("ambient_bg", "bg_dim", "full"):
        return 0
    fs = str(frame_style or "none").strip().lower()
    if fs == "device_phone":
        return 38
    if fs == "polaroid":
        return 10
    if fs == "mat":
        return 12
    if fs in ("browser", "saas_window", "saas_window_dark"):
        return 18
    if fs == "monitor":
        return 20
    if layout == "pip_corner":
        return 16
    if isinstance(tokens, dict):
        rad = tokens.get("radius")
        if isinstance(rad, dict) and rad.get("frame") is not None:
            return int(rad["frame"])
    return 18


def _parse_crop_pct(raw: Any) -> tuple[float, float, float, float]:
    if isinstance(raw, (list, tuple)) and len(raw) == 4:
        ct, cb, cl, cr = [_clamp(float(v), 0.0, 0.42) for v in raw]
        if ct + cb >= 0.85:
            ct, cb = 0.0, 0.0
        if cl + cr >= 0.85:
            cl, cr = 0.0, 0.0
        return (round(ct, 4), round(cb, 4), round(cl, 4), round(cr, 4))
    return (0.0, 0.0, 0.0, 0.0)


def _compute_cover_crop_loss(src_ar: float, box_ar: float) -> float:
    if src_ar <= 1e-6 or box_ar <= 1e-6:
        return 0.0
    ratio = min(src_ar / box_ar, box_ar / src_ar)
    return round(_clamp(1.0 - ratio, 0.0, 1.0), 4)


def resolve_adaptive_frame(
    src_w: int,
    src_h: int,
    crop_pct: tuple[float, float, float, float] | list[float] | None,
    canvas_w: int,
    canvas_h: int,
    *,
    layout: str = "auto",
    area: float | None = None,
    anchor: tuple[float, float] | list[float] | None = None,
    max_upscale: float = MAX_UPSCALE_CRISP,
    topbar_h: int = 0,
    bottom_safe: int = 150,
    portrait_canvas: bool = False,
    frame: str = "auto",
    fit: str | None = None,
    source_origin: str = "stock",
    media_type: str = "photo",
    actual_kind: str = "photo",
    polarity: str = "dark",
    allow_fullbleed: bool = False,
    allow_upscale: bool = False,
    keep_topbar: bool = True,
    explicit_box: tuple[float, float, float, float] | list[float] | None = None,
    overlay_side: str = "right",
    overlay_width_ratio: float = 0.46,
) -> dict[str, Any]:
    """分辨率感知画框求解器（纯函数、零 IO，Blueprint §3.3 B-1 冻结契约）。

    返回：
        {
          "layout": str,
          "frame": str,
          "box": [x0, y0, x1, y1],
          "inner": [ix0, iy0, ix1, iy1],
          "fit": "contain" | "cover",
          "upscale": float,
          "area_ratio": float,
          "crop_loss": float,
          "demoted_from": str | None,
          "flags": list[str],
        }
    """
    cw = max(64, int(canvas_w))
    ch = max(64, int(canvas_h))
    is_portrait_canvas = bool(portrait_canvas) or (ch > cw)
    canvas_area = float(cw * ch)

    ct, cb, cl, cr = _parse_crop_pct(crop_pct)
    eff_w = max(1.0, float(max(1, int(src_w))) * (1.0 - cl - cr))
    eff_h = max(1.0, float(max(1, int(src_h))) * (1.0 - ct - cb))
    ar = eff_w / eff_h

    req_layout = str(layout or "auto").strip().lower()
    if req_layout not in VALID_LAYOUTS:
        req_layout = "auto"

    req_frame = str(frame or "auto").strip().lower()
    if req_frame not in VALID_FRAMES:
        req_frame = "auto"

    flags: list[str] = []
    demoted_from: str | None = None

    req_max = max(0.5, float(max_upscale))
    if allow_upscale:
        cap_upscale = (
            MAX_UPSCALE_OVERRIDE
            if req_max <= MAX_UPSCALE_CRISP + 1e-6
            else min(req_max, MAX_UPSCALE_OVERRIDE)
        )
    else:
        cap_upscale = min(req_max, MAX_UPSCALE_CRISP)

    # 规则 6：ambient_bg / bg_dim 为唯一显式全屏氛围层，豁免放大上限
    if req_layout in AMBIENT_LAYOUTS:
        box = [0, 0, cw, ch]
        upscale = max(cw / eff_w, ch / eff_h)
        crop_loss = _compute_cover_crop_loss(ar, cw / ch)
        return {
            "layout": req_layout,
            "frame": "none",
            "box": box,
            "inner": list(box),
            "fit": "cover",
            "upscale": round(upscale, 4),
            "area_ratio": 1.0,
            "crop_loss": crop_loss,
            "demoted_from": None,
            "flags": ["ambient_bg"],
        }

    # 规则 4：layout == "auto" 智能路由
    resolved_layout = req_layout
    resolved_frame = req_frame
    if resolved_layout == "auto":
        if ar < 0.9:
            resolved_layout = "device_phone"
            if resolved_frame == "auto":
                resolved_frame = "device_phone"
        elif media_type == "receipt" or source_origin == "receipt":
            resolved_layout = "framed_center"
            if resolved_frame == "auto":
                resolved_frame = "browser"
        elif source_origin == "own":
            resolved_layout = "framed_left"
            if resolved_frame == "auto":
                resolved_frame = "monitor"
        else:
            resolved_layout = "framed_center"
            if resolved_frame == "auto":
                resolved_frame = "glass" if polarity == "dark" else "mat"

    # 规则 5：full 降级检查
    if resolved_layout == "full":
        y0_full = int(topbar_h) if keep_topbar else 0
        full_w = float(cw)
        full_h = float(max(16, ch - y0_full))
        use_fit = str(fit or "cover").strip().lower()
        if use_fit not in ("cover", "contain"):
            use_fit = "cover"
        scale_full = (
            max(full_w / eff_w, full_h / eff_h)
            if use_fit == "cover"
            else min(full_w / eff_w, full_h / eff_h)
        )
        is_landscape_hd_video = (actual_kind == "video") and (int(src_w) >= 1920 and int(src_h) >= 1080)
        portrait_hd_min_h = 1600 if ch >= 1700 else max(1080, int(round(ch * 0.84)))
        is_portrait_hd_video = (
            (actual_kind == "video")
            and is_portrait_canvas
            and (int(src_w) >= 1080 and int(src_h) >= portrait_hd_min_h)
        )
        is_hd_video = is_landscape_hd_video or is_portrait_hd_video
        if scale_full <= cap_upscale + 1e-6 and (is_hd_video or allow_fullbleed):
            box = [0, y0_full, cw, ch]
            crop_loss = _compute_cover_crop_loss(ar, full_w / full_h) if use_fit == "cover" else 0.0
            if allow_upscale and scale_full > MAX_UPSCALE_CRISP + 1e-6:
                flags.append("upscale_override")
            return {
                "layout": "full",
                "frame": "none" if resolved_frame == "auto" else resolved_frame,
                "box": box,
                "inner": list(box),
                "fit": use_fit,
                "upscale": round(scale_full, 4),
                "area_ratio": round((full_w * full_h) / canvas_area, 4),
                "crop_loss": crop_loss,
                "demoted_from": None,
                "flags": flags,
            }
        # 不满足全屏清晰度条件 -> 自动降级为 framed_center
        demoted_from = "full"
        resolved_layout = "framed_center"
        flags.append("demoted_from_full")
        if resolved_frame in ("auto", "none"):
            resolved_frame = "glass" if polarity == "dark" else "mat"

    # 为指定 layout 补齐 frame == "auto" 的默认框体
    if resolved_frame == "auto":
        if resolved_layout == "device_phone":
            resolved_frame = "device_phone"
        elif resolved_layout == "editorial_float":
            resolved_frame = "polaroid"
        elif resolved_layout == "pip_corner":
            resolved_frame = "glass"
        elif media_type == "receipt" or source_origin == "receipt":
            resolved_frame = "browser"
        elif source_origin == "own":
            resolved_frame = "monitor"
        else:
            resolved_frame = "glass" if polarity == "dark" else "mat"

    # 默认 fit = "contain"（保留原素材宽高比，零裁切）；device_phone 严禁 cover 裁切
    if resolved_layout == "device_phone":
        resolved_fit = "contain"
    elif fit is not None and str(fit).strip().lower() in ("contain", "cover"):
        resolved_fit = str(fit).strip().lower()
    else:
        resolved_fit = "contain"

    # 安全区计算
    margin_x = 36 if is_portrait_canvas else 56
    safe_y0 = int(topbar_h) + (36 if is_portrait_canvas else 24)
    eff_bottom_safe = int(bottom_safe)
    if is_portrait_canvas:
        portrait_min_bottom = 310 if ch >= 1700 else max(160, int(round(310 * ch / 1920.0)))
        if eff_bottom_safe < portrait_min_bottom:
            eff_bottom_safe = portrait_min_bottom
    safe_y1 = max(safe_y0 + 120, ch - eff_bottom_safe)
    safe_h = float(safe_y1 - safe_y0)
    safe_w = float(max(120, cw - margin_x * 2))

    # 规则 5b：用户显式指定 box（[x0, y0, x1, y1]）同样受放大倍率护栏约束
    if explicit_box is not None and len(explicit_box) == 4:
        ex0, ey0, ex1, ey1 = [float(v) for v in explicit_box]
        ew = max(16.0, ex1 - ex0)
        eh = max(16.0, ey1 - ey0)
        ecx = ex0 + ew * 0.5
        ecy = ey0 + eh * 0.5
        pl, pt, pr, pb = _frame_chrome_insets(resolved_frame, int(round(eh)))
        in_w = max(16.0, ew - pl - pr)
        in_h = max(16.0, eh - pt - pb)
        req_scale = (
            max(in_w / eff_w, in_h / eff_h)
            if resolved_fit == "cover"
            else min(in_w / eff_w, in_h / eff_h)
        )
        # 无论 contain 还是 cover，内框任何维度若超过 eff * cap 都做等比收敛
        dim_scale = max(in_w / eff_w, in_h / eff_h) if resolved_fit == "cover" else min(in_w / eff_w, in_h / eff_h)
        if dim_scale > cap_upscale + 1e-6:
            shrink = cap_upscale / dim_scale
            in_w = max(16.0, in_w * shrink)
            in_h = max(16.0, in_h * shrink)
            ew = in_w + pl + pr
            eh = in_h + pt + pb
            flags.append("explicit_box_capped")
        ew = min(ew, float(cw))
        eh = min(eh, float(ch))
        nx0 = int(round(_clamp(ecx - ew * 0.5, 0.0, max(0.0, cw - ew))))
        ny0 = int(round(_clamp(ecy - eh * 0.5, 0.0, max(0.0, ch - eh))))
        ow = int(round(ew))
        oh = int(round(eh))
        nx1 = min(cw, nx0 + ow)
        ny1 = min(ch, ny0 + oh)
        ix0 = nx0 + pl
        iy0 = ny0 + pt
        ix1 = max(ix0 + 16, nx1 - pr)
        iy1 = max(iy0 + 16, ny1 - pb)
        final_in_w = float(ix1 - ix0)
        final_in_h = float(iy1 - iy0)
        upscale = (
            max(final_in_w / eff_w, final_in_h / eff_h)
            if resolved_fit == "cover"
            else min(final_in_w / eff_w, final_in_h / eff_h)
        )
        if allow_upscale and upscale > MAX_UPSCALE_CRISP + 1e-6:
            flags.append("upscale_override")
        crop_loss = _compute_cover_crop_loss(ar, final_in_w / max(1.0, final_in_h)) if resolved_fit == "cover" else 0.0
        if resolved_layout != "pip_corner" and (eff_w * MAX_UPSCALE_CRISP < 0.22 * cw):
            flags.append("too_small")
        return {
            "layout": resolved_layout,
            "frame": resolved_frame,
            "box": [nx0, ny0, nx1, ny1],
            "inner": [ix0, iy0, ix1, iy1],
            "fit": resolved_fit,
            "upscale": round(upscale, 4),
            "area_ratio": round(((nx1 - nx0) * (ny1 - ny0)) / canvas_area, 4),
            "crop_loss": crop_loss,
            "demoted_from": demoted_from,
            "flags": flags,
        }

    # 规则 2 & 3：按预设目标面积、安全区与 max_upscale 求解
    spec = _LAYOUT_SPECS.get(resolved_layout, _LAYOUT_SPECS["framed_center"])
    band_lo, band_hi = spec["band"]
    max_w_ratio = float(spec["max_w"])
    max_h_ratio = float(spec["max_h"])

    if is_portrait_canvas and resolved_layout != "pip_corner":
        band_lo, band_hi = 0.28, 0.50
        max_w_ratio = 0.86
        max_h_ratio = 0.76

    if resolved_layout == "overlay":
        if not is_portrait_canvas:
            max_w_ratio = min(0.56, _clamp(float(overlay_width_ratio), 0.34, 0.56))
        default_anchor = (0.50, 0.46) if is_portrait_canvas else (
            (0.28, 0.52) if str(overlay_side).lower() == "left" else (0.72, 0.52)
        )
    elif resolved_layout == "right_panel" and is_portrait_canvas:
        default_anchor = (0.50, 0.52)
    else:
        default_anchor = spec["anchor"]
        if is_portrait_canvas and resolved_layout in ("framed_left", "framed_right", "split_left", "split_right"):
            default_anchor = (0.50, 0.48)

    # 先按画布与预设估算目标内容尺寸 (in_w, in_h)（与原素材同宽高比 ar）
    if resolved_layout == "device_phone":
        target_h = safe_h * 0.74
        if area is not None:
            est_w = math.sqrt(float(area) * canvas_area * ar)
            target_h = _clamp(est_w / ar, safe_h * 0.62, safe_h * 0.78)
        in_h = _clamp(target_h, safe_h * 0.62, safe_h * 0.78)
        in_w = in_h * ar
    else:
        target_area = float(area) if area is not None else float(spec["area"])
        if is_portrait_canvas and area is None and resolved_layout not in ("pip_corner",):
            target_area = _clamp(target_area, band_lo, band_hi)
        in_w = math.sqrt(max(0.01, target_area) * canvas_area * ar)
        in_h = in_w / ar

    # 预估框体装饰外扩
    pl, pt, pr, pb = _frame_chrome_insets(resolved_frame, int(round(in_h)))

    # ① 钳位到安全区（保证外框 box 不超安全区且保留准确 ar）
    max_outer_w = min(safe_w, cw * max_w_ratio)
    max_outer_h = min(safe_h, safe_h * max_h_ratio)
    max_in_w_safe = max(32.0, max_outer_w - pl - pr)
    max_in_h_safe = max(32.0, max_outer_h - pt - pb)

    if in_w > max_in_w_safe:
        in_w = max_in_w_safe
        in_h = in_w / ar
    if in_h > max_in_h_safe:
        in_h = max_in_h_safe
        in_w = in_h * ar

    # ② 钳位到放大倍率上限（w <= eff_w * cap_upscale 且 h <= eff_h * cap_upscale）
    capped_by_upscale = False
    max_in_w_up = eff_w * cap_upscale
    max_in_h_up = eff_h * cap_upscale
    if in_w > max_in_w_up + 1e-6:
        in_w = max_in_w_up
        in_h = in_w / ar
        capped_by_upscale = True
    if in_h > max_in_h_up + 1e-6:
        in_h = max_in_h_up
        in_w = in_h * ar
        capped_by_upscale = True

    # 最终整数像素（向下取整，绝不因四舍五入突破 1.25x 上限）
    in_wi = max(16, int(math.floor(in_w + 1e-6)))
    in_hi = max(16, int(math.floor(in_h + 1e-6)))
    # 重新按实际内容高度精确获取 chrome insets
    pl, pt, pr, pb = _frame_chrome_insets(resolved_frame, in_hi)
    outer_w = in_wi + pl + pr
    outer_h = in_hi + pt + pb

    # 若加上 chrome 后略超安全区，整体向内收缩并维持 ar
    if outer_w > safe_w or outer_h > safe_h:
        s_fit = min((safe_w - pl - pr) / max(1.0, float(in_wi)), (safe_h - pt - pb) / max(1.0, float(in_hi)))
        s_fit = max(0.1, min(1.0, s_fit))
        in_wi = max(16, int(math.floor(in_wi * s_fit)))
        in_hi = max(16, int(math.floor(in_hi * s_fit)))
        outer_w = in_wi + pl + pr
        outer_h = in_hi + pt + pb

    # 锚点定位并夹紧在安全区内
    if anchor is not None and len(anchor) == 2:
        ax, ay = float(anchor[0]), float(anchor[1])
    else:
        ax, ay = default_anchor
    cx = ax * cw
    cy = ay * ch
    x0 = int(round(_clamp(cx - outer_w * 0.5, float(margin_x), max(float(margin_x), cw - margin_x - outer_w))))
    y0 = int(round(_clamp(cy - outer_h * 0.5, float(safe_y0), max(float(safe_y0), safe_y1 - outer_h))))
    x1 = min(cw, x0 + outer_w)
    y1 = min(ch, y0 + outer_h)
    ix0 = x0 + pl
    iy0 = y0 + pt
    ix1 = max(ix0 + 16, x1 - pr)
    iy1 = max(iy0 + 16, y1 - pb)

    actual_in_w = float(ix1 - ix0)
    actual_in_h = float(iy1 - iy0)
    actual_upscale = (
        max(actual_in_w / eff_w, actual_in_h / eff_h)
        if resolved_fit == "cover"
        else min(actual_in_w / eff_w, actual_in_h / eff_h)
    )
    area_ratio = ((x1 - x0) * (y1 - y0)) / canvas_area
    crop_loss = _compute_cover_crop_loss(ar, actual_in_w / max(1.0, actual_in_h)) if resolved_fit == "cover" else 0.0

    if capped_by_upscale and resolved_layout != "device_phone" and area_ratio < band_lo - 1e-4:
        flags.append("undersized")
    if resolved_layout != "pip_corner" and (eff_w * MAX_UPSCALE_CRISP < 0.22 * cw):
        flags.append("too_small")
    if allow_upscale and actual_upscale > MAX_UPSCALE_CRISP + 1e-6:
        flags.append("upscale_override")

    return {
        "layout": resolved_layout,
        "frame": resolved_frame,
        "box": [x0, y0, x1, y1],
        "inner": [ix0, iy0, ix1, iy1],
        "fit": resolved_fit,
        "upscale": round(actual_upscale, 4),
        "area_ratio": round(area_ratio, 4),
        "crop_loss": crop_loss,
        "demoted_from": demoted_from,
        "flags": flags,
    }




def _probe_media_info(path: Path) -> tuple[int, int, float, bool]:
    """探测图片或视频的 (width, height, duration_sec, has_alpha)。"""
    if not path.is_file():
        return 1920, 1080, 0.0, False
    if is_video_path(path):
        info = probe_video(path)
        return int(info["width"]), int(info["height"]), float(info["duration"]), bool(info.get("has_alpha", False))
    with Image.open(path) as im:
        w, h = im.size
        has_alpha = False
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            try:
                rgba = im.convert("RGBA")
                lo, _ = rgba.getchannel("A").getextrema()
                has_alpha = int(lo) < 250
            except Exception:
                has_alpha = False
    return int(w), int(h), 0.0, has_alpha


def _convert_user_box_to_xyxy(raw_box: Any, canvas_w: int, canvas_h: int) -> list[float] | None:
    """兼容读取显式 box：支持新版 [x0, y0, x1, y1] 与旧版 [x, y, w, h]。"""
    if not isinstance(raw_box, (list, tuple)) or len(raw_box) != 4:
        return None
    a, b, c, d = [float(v) for v in raw_box]
    # 若明显满足 x1 <= x0 或 y1 <= y0，必然是旧版 [x, y, w, h]
    if c <= a or d <= b:
        return [a, b, a + max(16.0, c), b + max(16.0, d)]
    # 若 a + c > canvas_w + 1 或 b + d > canvas_h + 1，必然是 [x0, y0, x1, y1]
    if (a + c) > canvas_w + 1 or (b + d) > canvas_h + 1:
        return [a, b, c, d]
    # 其余默认按契约 X3 的 [x0, y0, x1, y1] 解析
    return [a, b, c, d]


def _default_z_layer(layout: str) -> str:
    if layout in AMBIENT_LAYOUTS:
        return "under_stage"
    if layout in ("full", "overlay", "pip_corner"):
        return "over_person"
    return "over_stage"


def normalize_media_clips(
    proj: Path,
    storyboard: dict[str, Any],
    duration: float,
    canvas_w: int = DEFAULT_WIDTH,
    canvas_h: int = DEFAULT_HEIGHT,
    topbar_h: int = TOP_BAR_HEIGHT,
    face: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """规范化 storyboard.media_clips，应用自适应画框求解、放大上限护栏、box_keys 与主题令牌。"""
    raw_clips = storyboard.get("media_clips") or []
    if not raw_clips:
        return []

    meta = storyboard.get("meta") or {}
    aesthetic = str(meta.get("aesthetic", "free")).strip().lower()
    raw_palette = meta.get("palette") if isinstance(meta.get("palette"), dict) else None
    raw_ov = meta.get("theme_overrides") if isinstance(meta.get("theme_overrides"), dict) else None
    theme_overrides: dict[str, Any] | None = None
    if raw_palette or raw_ov:
        theme_overrides = {**(raw_ov or {}), **(raw_palette or {})}
    face_cfg = face or meta.get("face") or {"cx": 0.5, "cy": 0.4, "size": 0.55}
    default_side = _resolve_default_overlay_side(storyboard, face_cfg)
    is_portrait_canvas = canvas_h > canvas_w
    if is_portrait_canvas:
        bottom_safe_default = 330 if canvas_h >= 1700 else max(180, int(round(330 * canvas_h / 1920.0)))
    else:
        bottom_safe_default = 150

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

        raw_source = str(item.get("source", "")).strip().lower()
        if raw_source not in ("own", "stock", "receipt", "ai"):
            low_src = src_raw.replace("\\", "/").lower()
            if media_type == "receipt" or "/receipts/" in low_src:
                raw_source = "receipt"
            elif "/own/" in low_src or "own_" in low_src or "_live" in low_src:
                raw_source = "own"
            else:
                raw_source = "stock"

        # 优先探测真实文件像素与透明通道；若文件不存在且 item 显式给了 src_width/src_height（用于无盘单元测试）则采用
        if src_path.is_file():
            src_w, src_h, src_dur, detected_alpha = _probe_media_info(src_path)
        else:
            src_w = int(item.get("src_width") or 1920)
            src_h = int(item.get("src_height") or 1080)
            src_dur = float(item.get("src_duration") or 0.0)
            detected_alpha = bool(item.get("has_alpha", False))
        preserve_alpha = bool(item.get("preserve_alpha", detected_alpha))

        crop_pct = _parse_crop_pct(item.get("crop_pct"))
        polarity = str(item.get("polarity") or _scene_polarity_at(storyboard, (eff_start + eff_end) * 0.5)).lower()
        if polarity not in ("light", "dark"):
            polarity = "dark"

        req_layout = str(item.get("layout", "auto")).strip().lower()
        if req_layout not in VALID_LAYOUTS:
            req_layout = "auto"

        req_frame = str(item.get("frame", "auto")).strip().lower()
        if req_frame not in VALID_FRAMES:
            req_frame = "auto"
        if preserve_alpha and req_frame == "auto":
            req_frame = "none"

        overlay_side = str(item.get("overlay_side", "auto")).strip().lower()
        if overlay_side not in ("left", "right"):
            overlay_side = default_side
        overlay_width_ratio = _clamp(float(item.get("overlay_width_ratio", 0.46)), 0.34, 0.56)

        explicit_xyxy = _convert_user_box_to_xyxy(item.get("box"), canvas_w, canvas_h)
        allow_fullbleed = bool(item.get("allow_fullbleed", False))
        allow_upscale = bool(item.get("allow_upscale", False))
        max_upscale_req = float(item.get("max_upscale", MAX_UPSCALE_CRISP))
        keep_topbar = bool(item.get("keep_topbar", True))
        req_area = float(item["area"]) if item.get("area") is not None else None
        req_anchor = item.get("anchor") if (isinstance(item.get("anchor"), (list, tuple)) and len(item["anchor"]) == 2) else None
        req_fit = str(item["fit"]).strip().lower() if item.get("fit") is not None else None
        b_safe = int(item.get("bottom_safe", bottom_safe_default))

        solved = resolve_adaptive_frame(
            src_w,
            src_h,
            crop_pct,
            canvas_w,
            canvas_h,
            layout=req_layout,
            area=req_area,
            anchor=req_anchor,
            max_upscale=max_upscale_req,
            topbar_h=topbar_h,
            bottom_safe=b_safe,
            portrait_canvas=is_portrait_canvas,
            frame=req_frame,
            fit=req_fit,
            source_origin=raw_source,
            media_type=media_type,
            actual_kind=actual_kind,
            polarity=polarity,
            allow_fullbleed=allow_fullbleed,
            allow_upscale=allow_upscale,
            keep_topbar=keep_topbar,
            explicit_box=explicit_xyxy,
            overlay_side=overlay_side,
            overlay_width_ratio=overlay_width_ratio,
        )

        layout = solved["layout"]
        frame_style = solved["frame"]
        fit_mode = solved["fit"]
        box_xyxy = list(solved["box"])
        inner_xyxy = list(solved["inner"])
        box_xywh = (
            int(box_xyxy[0]),
            int(box_xyxy[1]),
            max(16, int(box_xyxy[2] - box_xyxy[0])),
            max(16, int(box_xyxy[3] - box_xyxy[1])),
        )

        # 解析 box_keys（共享元素式画框变位，契约 X3）
        keys: list[dict[str, Any]] = [
            {
                "t": round(eff_start, 4),
                "box": list(box_xyxy),
                "inner": list(inner_xyxy),
            }
        ]
        raw_box_keys = item.get("box_keys")
        has_explicit_box_keys = "box_keys" in item
        if isinstance(raw_box_keys, list) and raw_box_keys:
            pass
        elif (
            not has_explicit_box_keys
            and bool(meta.get("auto_camera_motion", False))
            and item.get("auto_motion") is not False
            and layout not in ("full", "ambient_bg", "bg_dim", "pip_corner")
            and clip_dur >= 1.5
        ):
            # 仅当项目显式开启 auto_camera_motion=True 时才施加画框呼吸缩放（默认关闭，杜绝无观察目标的盲目放大/缩小）
            base_area = float(solved.get("area_ratio") or req_area or 0.30)
            target_area = min(0.46, round(base_area * 1.15, 4)) if (idx % 2 == 0) else max(0.22, round(base_area * 0.87, 4))
            if abs(target_area - base_area) >= 0.018:
                raw_box_keys = [
                    {
                        "t": round(eff_start + min(0.18, clip_dur * 0.08), 4),
                        "area": target_area,
                        "dur_ms": max(500, int(round((clip_dur - min(0.26, clip_dur * 0.12)) * 1000))),
                        "ease": "out_cubic" if (idx % 2 == 0) else "inout_cubic",
                    }
                ]
        else:
            raw_box_keys = []
        if isinstance(raw_box_keys, list):
            for bk in sorted(
                [k for k in raw_box_keys if isinstance(k, dict) and k.get("t") is not None],
                key=lambda k: float(k["t"]),
            ):
                kt = round(_clamp(float(bk["t"]), eff_start, eff_end), 4)
                k_box_override = _convert_user_box_to_xyxy(bk.get("box"), canvas_w, canvas_h)
                k_solved = resolve_adaptive_frame(
                    src_w,
                    src_h,
                    crop_pct,
                    canvas_w,
                    canvas_h,
                    layout=str(bk.get("layout", layout)),
                    area=float(bk["area"]) if bk.get("area") is not None else req_area,
                    anchor=bk.get("anchor") if (isinstance(bk.get("anchor"), (list, tuple)) and len(bk["anchor"]) == 2) else req_anchor,
                    max_upscale=max_upscale_req,
                    topbar_h=topbar_h,
                    bottom_safe=b_safe,
                    portrait_canvas=is_portrait_canvas,
                    frame=str(bk.get("frame", frame_style)),
                    fit=str(bk.get("fit", fit_mode)),
                    source_origin=raw_source,
                    media_type=media_type,
                    actual_kind=actual_kind,
                    polarity=polarity,
                    allow_fullbleed=allow_fullbleed,
                    allow_upscale=allow_upscale,
                    keep_topbar=keep_topbar,
                    explicit_box=k_box_override,
                    overlay_side=overlay_side,
                    overlay_width_ratio=overlay_width_ratio,
                )
                keys.append(
                    {
                        "t": kt,
                        "box": list(k_solved["box"]),
                        "inner": list(k_solved["inner"]),
                        "dur_ms": max(1, int(bk.get("dur_ms", 333))),
                        "ease": str(bk.get("ease", "inout_cubic")).strip().lower(),
                    }
                )

        if not has_explicit_box_keys and len(keys) == 2 and (idx % 2 == 0):
            w_s = keys[0]["box"][2] - keys[0]["box"][0]
            w_e = keys[1]["box"][2] - keys[1]["box"][0]
            if w_e - w_s < 12:
                smaller_area = max(0.20, round(float(solved.get("area_ratio") or req_area or 0.30) * 0.87, 4))
                s_solved = resolve_adaptive_frame(
                    src_w, src_h, crop_pct, canvas_w, canvas_h,
                    layout=layout, area=smaller_area, anchor=req_anchor,
                    max_upscale=max_upscale_req, topbar_h=topbar_h, bottom_safe=b_safe,
                    portrait_canvas=is_portrait_canvas, frame=frame_style, fit=fit_mode,
                    source_origin=raw_source, media_type=media_type, actual_kind=actual_kind,
                    polarity=polarity, allow_fullbleed=allow_fullbleed, allow_upscale=allow_upscale,
                    keep_topbar=keep_topbar, overlay_side=overlay_side, overlay_width_ratio=overlay_width_ratio,
                )
                keys[0]["box"] = list(s_solved["box"])
                keys[0]["inner"] = list(s_solved["inner"])

        default_z = _default_z_layer(layout)
        z_layer = str(item.get("z_layer", default_z)).strip().lower()
        if z_layer not in ("under_stage", "over_stage", "over_person"):
            z_layer = default_z

        # 规则 7：推镜速率（含旧键兼容，画框内静图默认 0.008/s，且总放大 <= max_upscale）
        is_framed_still = (actual_kind != "video") and (layout not in ("full", "ambient_bg", "bg_dim"))
        kb_raw = item.get("ken_burns")
        if kb_raw is False:
            kb_rate_raw = 0.0
            kb_focus = (0.5, 0.45)
        elif isinstance(kb_raw, dict):
            default_r = DEFAULT_FRAMED_KB_RATE if is_framed_still else (0.010 if media_type == "receipt" else 0.012)
            raw_r = kb_raw.get("rate_per_sec", kb_raw.get("zoom_rate", default_r))
            kb_rate_raw = float(raw_r if raw_r is not None else default_r)
            foc = kb_raw.get("focus", kb_raw.get("pan"))
            if isinstance(foc, (list, tuple)) and len(foc) == 2:
                kb_focus = (_clamp(float(foc[0]), 0.0, 1.0), _clamp(float(foc[1]), 0.0, 1.0))
            else:
                kb_focus = (0.5, 0.15 if media_type == "receipt" else 0.45)
        else:
            if actual_kind == "video":
                kb_rate_raw = 0.0
            elif is_framed_still:
                kb_rate_raw = DEFAULT_FRAMED_KB_RATE
            else:
                kb_rate_raw = 0.010 if media_type == "receipt" else 0.012
            kb_focus = (0.5, 0.15 if media_type == "receipt" else 0.45)

        base_scale = float(solved["upscale"])
        req_max_kb = max(0.5, float(max_upscale_req))
        cap_for_kb = (
            (MAX_UPSCALE_OVERRIDE if req_max_kb <= MAX_UPSCALE_CRISP + 1e-6 else min(req_max_kb, MAX_UPSCALE_OVERRIDE))
            if allow_upscale
            else min(req_max_kb, MAX_UPSCALE_CRISP)
        )
        kb_rate_clamped = _clamp(kb_rate_raw, 0.0, MAX_KEN_BURNS_RATE)
        if layout not in AMBIENT_LAYOUTS and actual_kind != "video" and kb_rate_clamped > 0.0:
            if base_scale >= cap_for_kb - 1e-6:
                kb_rate_clamped = 0.0
            else:
                max_rate_for_cap = max(0.0, (cap_for_kb / max(base_scale, 1e-6) - 1.0) / max(clip_dur, 0.04))
                if kb_rate_clamped > max_rate_for_cap:
                    kb_rate_clamped = max_rate_for_cap
        effective_upscale = (
            base_scale * (1.0 + kb_rate_clamped * clip_dur)
            if (actual_kind != "video" and layout not in AMBIENT_LAYOUTS)
            else base_scale
        )

        # 规则 6：ambient_bg / bg_dim 强制 blur >= 10 与暗场 brightness <= 0.42 / 亮场 light_frost
        clip_pal = item.get("palette") if isinstance(item.get("palette"), dict) else None
        merged_tok_ov = {**(theme_overrides or {}), **(clip_pal or {})} if (theme_overrides or clip_pal) else None
        tokens = _get_theme_tokens(aesthetic, polarity, merged_tok_ov)
        fade_in = min(float(item.get("fade_in", 0.18)), clip_dur * 0.4)
        fade_out = min(float(item.get("fade_out", 0.18)), clip_dur * 0.4)

        if layout in AMBIENT_LAYOUTS:
            raw_blur = float(item.get("blur_sigma", item.get("blur", 16.0)))
            blur_sigma = _clamp(max(10.0, raw_blur), 10.0, 48.0)
            tint_mode = str(item.get("tint_mode", "light_frost" if polarity == "light" else "dark_dim")).strip().lower()
            frost_opacity = _clamp(float(item.get("frost_opacity", 0.72)), 0.45, 0.92)
            if tint_mode == "light_frost":
                dim_val = _clamp(float(item.get("dim", 0.0)), 0.0, 0.5)
                brightness_val = 1.0
            else:
                if item.get("brightness") is not None:
                    brightness_val = _clamp(float(item["brightness"]), 0.08, 0.42)
                    dim_val = round(1.0 - brightness_val, 4)
                else:
                    dim_val = _clamp(max(0.58, float(item.get("dim", 0.68))), 0.58, 0.92)
                    brightness_val = round(1.0 - dim_val, 4)
            desat_val = _clamp(float(item.get("desaturate", 0.34)), 0.0, 0.85)
        else:
            blur_sigma = _clamp(float(item.get("blur_sigma", item.get("blur", 0.0))), 0.0, 48.0)
            tint_mode = "none"
            frost_opacity = 0.0
            dim_val = _clamp(float(item.get("dim", 0.0)), 0.0, 0.92)
            brightness_val = round(1.0 - dim_val, 4)
            desat_val = _clamp(float(item.get("desaturate", 0.0)), 0.0, 0.85)

        raw_pan = item.get("pan_vec")
        if isinstance(raw_pan, (list, tuple)) and len(raw_pan) == 2:
            pan_vec = (float(raw_pan[0]), float(raw_pan[1]))
        else:
            pan_vec = (0.0, 0.0)

        # 入场 / 退场动画（规则 10）
        enter_raw = item.get("enter")
        if isinstance(enter_raw, dict):
            enter_cfg = {
                "kind": str(enter_raw.get("kind", "fade")).strip().lower(),
                "dur_ms": max(1, int(enter_raw.get("dur_ms", 420))),
            }
        else:
            enter_cfg = {"kind": "fade", "dur_ms": max(1, int(round(fade_in * 1000)))}

        exit_raw = item.get("exit")
        if isinstance(exit_raw, dict):
            exit_cfg = {
                "kind": str(exit_raw.get("kind", "fade")).strip().lower(),
                "dur_ms": max(1, int(exit_raw.get("dur_ms", 200))),
            }
        else:
            exit_cfg = {"kind": "fade", "dur_ms": max(1, int(round(fade_out * 1000)))}

        default_radius = _default_radius_for_frame(frame_style, layout, tokens)
        radius = max(0, int(item.get("radius", default_radius)))
        tilt_deg = float(item.get("tilt_deg", (-1.5 if idx % 2 == 0 else 1.5) if layout == "editorial_float" else 0.0))

        source_note = str(item.get("source_note", "")).strip()
        # 若同一时段存在 framed_media_callout 舞台场景且舞台层已画 source_note，则避免媒体层重复叠字
        stage_draws_source_note = False
        if source_note:
            for sc in storyboard.get("scenes") or []:
                if not isinstance(sc, dict):
                    continue
                if str(sc.get("template", "")).strip() == "framed_media_callout":
                    s_st = float(sc.get("start", 0.0))
                    s_ed = float(sc.get("end", 0.0))
                    s_data = sc.get("data") if isinstance(sc.get("data"), dict) else {}
                    if min(eff_end, s_ed) - max(eff_start, s_st) >= 0.2 and str(s_data.get("source_note") or "").strip():
                        stage_draws_source_note = True
                        break

        entry: dict[str, Any] = {
            **item,
            "id": str(item.get("id") or f"clip_{idx + 1:02d}"),
            "src_raw": src_raw,
            "src_path": src_path,
            "media_type": media_type,
            "source_origin": raw_source,
            "actual_kind": actual_kind,
            "declared_media_type": declared_type or media_type,
            "has_alpha": bool(preserve_alpha),
            "preserve_alpha": bool(preserve_alpha),
            "layout": layout,
            "requested_layout": req_layout,
            "z_layer": z_layer,
            "start": round(eff_start, 4),
            "end": round(eff_end, 4),
            "raw_start": round(raw_start, 4),
            "lead_sec": round(lead_sec, 4),
            "duration": round(clip_dur, 4),
            "trim_start": max(0.0, float(item.get("trim_start", 0.0))),
            "loop": bool(item.get("loop", True)),
            "ken_burns_rate_raw": round(kb_rate_raw, 5),
            "ken_burns_rate": round(kb_rate_clamped, 5),
            "ken_burns_focus": kb_focus,
            "fit": fit_mode,
            "crop_pct": crop_pct,
            "frame": frame_style,
            "window_title": str(item.get("window_title", "")).strip(),
            "status_badge": str(item.get("status_badge", "")).strip(),
            "overlay_side": overlay_side,
            "overlay_width_ratio": overlay_width_ratio,
            "dim": dim_val,
            "brightness": brightness_val,
            "tint_mode": tint_mode,
            "frost_opacity": frost_opacity,
            "pan_vec": pan_vec,
            "blur_sigma": blur_sigma,
            "desaturate": desat_val,
            "vignette": bool(item.get("vignette", layout in AMBIENT_LAYOUTS)),
            "radius": radius,
            "tilt_deg": tilt_deg,
            "keep_topbar": keep_topbar,
            "fade_in": max(0.0, fade_in),
            "fade_out": max(0.0, fade_out),
            "enter": enter_cfg,
            "exit": exit_cfg,
            "caption": str(item.get("caption", "")).strip(),
            "source_note": source_note,
            "render_source_note": bool(source_note and not stage_draws_source_note),
            "src_width": src_w,
            "src_height": src_h,
            "src_duration": round(src_dur, 3),
            "aesthetic": aesthetic,
            "polarity": polarity,
            "theme_tokens": tokens,
            # 兼容既有 (x, y, w, h) + 新版契约 X3 / B-1 字段
            "box": box_xywh,
            "box_xyxy": box_xyxy,
            "inner_xyxy": inner_xyxy,
            "keys": keys,
            "upscale": round(base_scale, 4),
            "effective_upscale": round(effective_upscale, 4),
            "area_ratio": round(float(solved["area_ratio"]), 4),
            "crop_loss": round(float(solved["crop_loss"]), 4),
            "demoted_from": solved["demoted_from"],
            "flags": list(solved["flags"]),
        }
        normalized.append(entry)

    normalized.sort(key=lambda c: (c["start"], c["id"]))
    return normalized


def build_media_layout_payload(
    proj: Path,
    storyboard: dict[str, Any],
    duration: float,
    canvas_w: int = DEFAULT_WIDTH,
    canvas_h: int = DEFAULT_HEIGHT,
    topbar_h: int = TOP_BAR_HEIGHT,
    face: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """构建契约 X3 的 `_media_layout` 字典，供 graphics.py 注入 window.loadStoryboard。"""
    clips = normalize_media_clips(
        proj,
        storyboard,
        duration=duration,
        canvas_w=canvas_w,
        canvas_h=canvas_h,
        topbar_h=topbar_h,
        face=face,
    )
    out: dict[str, Any] = {}
    for c in clips:
        out[c["id"]] = {
            "start": round(float(c["start"]), 4),
            "end": round(float(c["end"]), 4),
            "layout": c["layout"],
            "frame": c["frame"],
            "radius": int(c["radius"]),
            "keys": c["keys"],
            "src_w": int(c["src_width"]),
            "src_h": int(c["src_height"]),
            "upscale": round(float(c["upscale"]), 4),
        }
    return out


def eval_clip_box_at(keys: list[dict[str, Any]], t: float) -> tuple[list[float], list[float]]:
    """按契约 X3 缓动在关键帧间插值返回当前时刻的 (box_xyxy, inner_xyxy)。"""
    if not keys:
        return [0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]
    if len(keys) == 1 or t <= float(keys[0]["t"]):
        return [float(v) for v in keys[0]["box"]], [float(v) for v in keys[0]["inner"]]

    idx = 0
    for i, kf in enumerate(keys):
        if t >= float(kf["t"]):
            idx = i
        else:
            break

    cur = keys[idx]
    if idx == 0:
        return [float(v) for v in cur["box"]], [float(v) for v in cur["inner"]]

    prev = keys[idx - 1]
    dur_s = max(0.0, float(cur.get("dur_ms", 333)) / 1000.0)
    dt = float(t) - float(cur["t"])
    if dur_s <= 1e-6 or dt >= dur_s:
        return [float(v) for v in cur["box"]], [float(v) for v in cur["inner"]]

    k = eval_easing(str(cur.get("ease", "inout_cubic")), dt / dur_s)
    box = [float(prev["box"][j]) + (float(cur["box"][j]) - float(prev["box"][j])) * k for j in range(4)]
    inner = [float(prev["inner"][j]) + (float(cur["inner"][j]) - float(prev["inner"][j])) * k for j in range(4)]
    return box, inner


def collect_bg_dim_intervals(clips: list[dict[str, Any]]) -> list[tuple[float, float]]:
    """收集所有需要舞台透明底层的 bg_dim / ambient_bg 区间。"""
    return [(c["start"], c["end"]) for c in clips if c["layout"] in AMBIENT_LAYOUTS]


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


def _apply_mild_usm(bgr: np.ndarray, amount: float = 0.3) -> np.ndarray:
    """轻度反锐化掩模（用于 1.0 < scale <= 1.25 微放大，提升边缘清晰度）。"""
    if amount <= 1e-4 or bgr.shape[0] < 16 or bgr.shape[1] < 16:
        return bgr
    blur = cv2.GaussianBlur(bgr, (0, 0), 1.0)
    return cv2.addWeighted(bgr, 1.0 + amount, blur, -amount, 0)


def _resize_crisp_bgr(img_bgr: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    """规则 8：缩小用 INTER_AREA，微放大（1.0 < s <= 1.25）用 LANCZOS + 轻度 USM (0.3)。"""
    sh, sw = img_bgr.shape[:2]
    tw = max(2, int(target_w))
    th = max(2, int(target_h))
    if sw == tw and sh == th:
        return img_bgr
    scale = max(tw / max(1, sw), th / max(1, sh))
    if scale < 0.999:
        return cv2.resize(img_bgr, (tw, th), interpolation=cv2.INTER_AREA)
    up = cv2.resize(img_bgr, (tw, th), interpolation=cv2.INTER_LANCZOS4)
    if scale <= MAX_UPSCALE_CRISP + 0.02:
        return _apply_mild_usm(up, amount=0.3)
    return up


_PHOTO_CONTAIN_CACHE: dict[tuple[Any, ...], tuple[Image.Image, np.ndarray]] = {}
_PHOTO_COVER_CACHE: dict[tuple[Any, ...], tuple[Image.Image, np.ndarray]] = {}


def render_photo_subpixel(
    pil_img: Image.Image,
    target_w: int,
    target_h: int,
    elapsed_sec: float,
    rate_per_sec: float = DEFAULT_FRAMED_KB_RATE,
    focus: tuple[float, float] = (0.5, 0.45),
    fit: str = "contain",
    bg_rgb: tuple[int, int, int] = (18, 20, 26),
    pan_vec: tuple[float, float] = (0.0, 0.0),
    preserve_alpha: bool = False,
) -> np.ndarray:
    """使用浮点亚像素缓慢推镜渲染（零整数像素抖动，支持透明 PNG 输出 4 通道 BGRA）。"""
    src_w, src_h = pil_img.size
    tw = max(2, int(target_w))
    th = max(2, int(target_h))
    rate = _clamp(rate_per_sec, 0.0, MAX_KEN_BURNS_RATE)
    zoom = 1.0 + rate * max(0.0, elapsed_sec)
    pvx, pvy = pan_vec

    if preserve_alpha and pil_img.mode in ("RGBA", "LA"):
        rgba_src = pil_img if pil_img.mode == "RGBA" else pil_img.convert("RGBA")
        scale = min(tw / max(1, src_w), th / max(1, src_h)) if fit == "contain" else max(tw / max(1, src_w), th / max(1, src_h))
        nw = max(2, int(round(src_w * scale)))
        nh = max(2, int(round(src_h * scale)))
        fitted = rgba_src.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas_rgba = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        canvas_rgba.paste(fitted, ((tw - nw) // 2, (th - nh) // 2), fitted)
        arr = np.array(canvas_rgba, dtype=np.uint8)
        base_bgra = np.ascontiguousarray(arr[:, :, [2, 1, 0, 3]])
        if zoom <= 1.0001 and abs(pvx) < 1e-4 and abs(pvy) < 1e-4:
            return base_bgra
        cw = tw / zoom
        ch = th / zoom
        fx, fy = focus
        x0 = _clamp(fx * tw - cw * 0.5 + pvx * elapsed_sec, 0.0, max(0.0, tw - cw))
        y0 = _clamp(fy * th - ch * 0.5 + pvy * elapsed_sec, 0.0, max(0.0, th - ch))
        sx_step = cw / tw
        sy_step = ch / th
        M_inv = np.array(
            [[sx_step, 0.0, x0 + 0.5 * sx_step - 0.5], [0.0, sy_step, y0 + 0.5 * sy_step - 0.5]],
            dtype=np.float32,
        )
        return cv2.warpAffine(
            base_bgra,
            M_inv,
            (tw, th),
            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0, 0),
        )

    if fit == "contain":
        scale = min(tw / max(1, src_w), th / max(1, src_h))
        ckey = (id(pil_img), src_w, src_h, tw, th, tuple(bg_rgb))
        cached = _PHOTO_CONTAIN_CACHE.get(ckey)
        if cached is not None and cached[0] is pil_img:
            base_bgr = cached[1]
        else:
            nw = max(2, int(round(src_w * scale)))
            nh = max(2, int(round(src_h * scale)))
            fitted = pil_img.resize((nw, nh), Image.Resampling.LANCZOS)
            bg = Image.new("RGB", (tw, th), bg_rgb)
            bg.paste(fitted, ((tw - nw) // 2, (th - nh) // 2))
            base_bgr = np.array(bg, dtype=np.uint8)[:, :, ::-1].copy()
            if len(_PHOTO_CONTAIN_CACHE) >= 16:
                _PHOTO_CONTAIN_CACHE.clear()
            _PHOTO_CONTAIN_CACHE[ckey] = (pil_img, base_bgr)

        if zoom <= 1.0001 and abs(pvx) < 1e-4 and abs(pvy) < 1e-4:
            bgr = base_bgr.copy()
            if 1.001 < scale <= MAX_UPSCALE_CRISP + 0.02:
                bgr = _apply_mild_usm(bgr, amount=0.3)
            return bgr
        cw = tw / zoom
        ch = th / zoom
        fx, fy = focus
        x0 = _clamp(fx * tw - cw * 0.5 + pvx * elapsed_sec, 0.0, max(0.0, tw - cw))
        y0 = _clamp(fy * th - ch * 0.5 + pvy * elapsed_sec, 0.0, max(0.0, th - ch))
        sx_step = cw / tw
        sy_step = ch / th
        M_inv = np.array(
            [
                [sx_step, 0.0, x0 + 0.5 * sx_step - 0.5],
                [0.0, sy_step, y0 + 0.5 * sy_step - 0.5],
            ],
            dtype=np.float32,
        )
        bgr = cv2.warpAffine(
            base_bgr,
            M_inv,
            (tw, th),
            flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_REPLICATE,
        )
        eff_scale = scale * zoom
        if 1.001 < eff_scale <= MAX_UPSCALE_CRISP + 0.02:
            bgr = _apply_mild_usm(bgr, amount=0.3)
        return bgr

    bx, by, bw, bh = _cover_crop_box_float(src_w, src_h, tw, th, focus)
    # 存在斜向漂移 pan_vec 时，自动增加轻微缩放余量以支持无黑边移动
    eff_zoom = zoom
    if abs(pvx) > 1e-3 or abs(pvy) > 1e-3:
        eff_zoom = max(eff_zoom, 1.08)
    cw = bw / eff_zoom
    ch = bh / eff_zoom
    fx, fy = focus
    cx = bx + bw * fx + pvx * elapsed_sec
    cy = by + bh * fy + pvy * elapsed_sec
    x0 = _clamp(cx - cw * 0.5, 0.0, max(0.0, src_w - cw))
    y0 = _clamp(cy - ch * 0.5, 0.0, max(0.0, src_h - ch))
    x1 = min(float(src_w), x0 + cw)
    y1 = min(float(src_h), y0 + ch)

    ckey_cov = (id(pil_img), src_w, src_h)
    cached_cov = _PHOTO_COVER_CACHE.get(ckey_cov)
    if cached_cov is not None and cached_cov[0] is pil_img:
        src_bgr = cached_cov[1]
    else:
        rgb_im = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
        src_bgr = np.array(rgb_im, dtype=np.uint8)[:, :, ::-1].copy()
        if len(_PHOTO_COVER_CACHE) >= 16:
            _PHOTO_COVER_CACHE.clear()
        _PHOTO_COVER_CACHE[ckey_cov] = (pil_img, src_bgr)

    cw_eff = max(1.0, x1 - x0)
    ch_eff = max(1.0, y1 - y0)
    sx_step = cw_eff / tw
    sy_step = ch_eff / th
    M_inv = np.array(
        [
            [sx_step, 0.0, x0 + 0.5 * sx_step - 0.5],
            [0.0, sy_step, y0 + 0.5 * sy_step - 0.5],
        ],
        dtype=np.float32,
    )
    bgr = cv2.warpAffine(
        src_bgr,
        M_inv,
        (tw, th),
        flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    )
    eff_scale = max(tw / cw_eff, th / ch_eff)
    if 1.001 < eff_scale <= MAX_UPSCALE_CRISP + 0.02:
        bgr = _apply_mild_usm(bgr, amount=0.3)
    return bgr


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
        "keys": clip.get("keys") or [],
        "fit": clip.get("fit", "contain"),
        "crop_pct": clip.get("crop_pct", (0.0, 0.0, 0.0, 0.0)),
        "frame": clip.get("frame", "none"),
        "preserve_alpha": bool(clip.get("preserve_alpha", False)),
        "fps": fps,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _saas_window_bar_height(frame_style: str, total_h: int) -> int:
    if frame_style in ("saas_window", "saas_window_dark") and total_h >= 240:
        return 46
    if frame_style == "browser" and total_h >= 220:
        return 44
    return 0


_WINDOW_BAR_CACHE: dict[tuple[int, int, str, str, str, str, str], np.ndarray] = {}


def _get_window_bar(
    tw: int,
    bar_h: int,
    frame_style: str,
    window_title: str,
    status_badge: str,
    polarity: str = "dark",
    tokens: dict[str, Any] | None = None,
) -> np.ndarray:
    """缓存高定浏览器/SaaS 窗口顶栏图像，支持令牌自适应配色。"""
    tok = tokens or _FALLBACK_TOKENS["dark" if polarity == "dark" else "light"]
    accent_hex = str(tok.get("accent", "#8554E8"))
    key = (tw, bar_h, frame_style, window_title, status_badge, polarity, accent_hex)
    cached = _WINDOW_BAR_CACHE.get(key)
    if cached is not None:
        return cached

    is_dark = (frame_style == "saas_window_dark") or (frame_style == "browser" and polarity == "dark")
    if is_dark:
        bar_rgb = _parse_rgb_color(tok.get("bg_2"), (22, 24, 32))
        sep_rgb = (48, 52, 66)
        title_rgb = _parse_rgb_color(tok.get("muted"), (190, 196, 210))
        url_bg = (34, 36, 46)
    else:
        bar_rgb = _parse_rgb_color(tok.get("bg_2"), (246, 247, 251))
        sep_rgb = (224, 227, 236)
        title_rgb = _parse_rgb_color(tok.get("muted"), (92, 98, 112))
        url_bg = (255, 255, 255)
    accent_rgb = _parse_rgb_color(accent_hex, (133, 84, 232))

    bar_im = Image.new("RGB", (tw, bar_h), bar_rgb)
    draw = ImageDraw.Draw(bar_im)
    draw.line([(0, bar_h - 1), (tw, bar_h - 1)], fill=sep_rgb, width=1)

    dot_cy = bar_h // 2
    for idx, col in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        cx = 22 + idx * 18
        draw.ellipse([cx - 5, dot_cy - 5, cx + 5, dot_cy + 5], fill=col)

    try:
        font_title = ImageFont.truetype(str(DEFAULT_FONT_PATH), 17)
        font_badge = ImageFont.truetype(str(DEFAULT_FONT_PATH), 14)
    except Exception:
        font_title = ImageFont.load_default()
        font_badge = ImageFont.load_default()

    # browser 样式在中间绘制紧凑地址胶囊
    if frame_style == "browser":
        pill_w = min(max(180, int(tw * 0.44)), max(180, tw - 180))
        pill_h = max(24, bar_h - 16)
        px0 = (tw - pill_w) // 2
        py0 = (bar_h - pill_h) // 2
        draw.rounded_rectangle([px0, py0, px0 + pill_w, py0 + pill_h], radius=pill_h // 2, fill=url_bg, outline=sep_rgb, width=1)
        label = window_title or "evidence.local"
        tb = draw.textbbox((0, 0), label, font=font_title)
        text_w, text_h = tb[2] - tb[0], tb[3] - tb[1]
        tx = px0 + max(12, (pill_w - text_w) // 2)
        ty = py0 + (pill_h - text_h) // 2 - 1
        draw.text((tx, ty), label, fill=title_rgb, font=font_title)
    elif window_title:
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
        pw = sw + 32
        ph = 26
        px1 = tw - 16
        px0 = max(100, px1 - pw)
        py0 = (bar_h - ph) // 2
        pill_bg = (255, 255, 255) if is_dark else (20, 21, 27)
        pill_fg = (20, 21, 27) if is_dark else (255, 255, 255)
        draw.rounded_rectangle([px0, py0, px1, py0 + ph], radius=13, fill=pill_bg)
        gx = px0 + 12
        gy = py0 + ph // 2
        draw.ellipse([gx - 4, gy - 4, gx + 4, gy + 4], fill=accent_rgb)
        draw.text((px0 + 22, py0 + (ph - sh) // 2 - 2), status_badge, fill=pill_fg, font=font_badge)

    bar_bgr = np.array(bar_im, dtype=np.uint8)[:, :, ::-1].copy()
    if len(_WINDOW_BAR_CACHE) > 48:
        _WINDOW_BAR_CACHE.clear()
    _WINDOW_BAR_CACHE[key] = bar_bgr
    return bar_bgr


def _apply_frame_chrome(
    content_bgr: np.ndarray,
    outer_w: int,
    outer_h: int,
    inner_rect_rel: tuple[int, int, int, int],
    clip: dict[str, Any],
) -> np.ndarray:
    """按 6 种令牌化框体 + 2 种 SaaS 窗体包裹媒体内容，输出 (outer_h, outer_w, 3) BGR。"""
    fs = str(clip.get("frame", "none")).strip().lower()
    ix0, iy0, in_w, in_h = inner_rect_rel
    in_w = max(8, min(outer_w, in_w))
    in_h = max(8, min(outer_h, in_h))

    if content_bgr.shape[1] != in_w or content_bgr.shape[0] != in_h:
        body = _resize_crisp_bgr(content_bgr, in_w, in_h)
    else:
        body = content_bgr

    if fs in ("none", "glass"):
        if body.shape[1] != outer_w or body.shape[0] != outer_h:
            return _resize_crisp_bgr(body, outer_w, outer_h)
        return body

    tokens = clip.get("theme_tokens") or _FALLBACK_TOKENS["dark"]
    polarity = str(clip.get("polarity", "dark")).lower()

    if fs in ("saas_window", "saas_window_dark", "browser"):
        bar_h = max(0, iy0)
        if bar_h <= 0:
            return _resize_crisp_bgr(body, outer_w, outer_h)
        bar_bgr = _get_window_bar(
            outer_w,
            bar_h,
            fs,
            str(clip.get("window_title", "")),
            str(clip.get("status_badge", "")),
            polarity=polarity,
            tokens=tokens,
        )
        out = np.empty((outer_h, outer_w, 3), dtype=np.uint8)
        out[:bar_h] = bar_bgr
        rem_h = max(2, outer_h - bar_h)
        out[bar_h:] = body if (body.shape[0] == rem_h and body.shape[1] == outer_w) else _resize_crisp_bgr(body, outer_w, rem_h)
        return out

    if fs == "monitor":
        bezel_rgb = (22, 23, 28) if polarity == "dark" else (30, 32, 38)
        out = np.full((outer_h, outer_w, 3), _rgb_to_bgr(bezel_rgb), dtype=np.uint8)
        out[iy0 : iy0 + in_h, ix0 : ix0 + in_w] = body
        # 底部细微金属下巴与状态指示灯
        chin_y = iy0 + in_h + max(4, (outer_h - (iy0 + in_h)) // 2)
        accent_bgr = _rgb_to_bgr(_parse_rgb_color(tokens.get("accent"), (133, 84, 232)))
        if 0 <= chin_y < outer_h:
            cv2.circle(out, (outer_w // 2, chin_y), 3, accent_bgr, -1, lineType=cv2.LINE_AA)
        return out

    if fs == "device_phone":
        shell_rgb = (18, 19, 24)
        out = np.full((outer_h, outer_w, 3), _rgb_to_bgr(shell_rgb), dtype=np.uint8)
        out[iy0 : iy0 + in_h, ix0 : ix0 + in_w] = body
        # 顶部灵动岛胶囊
        pill_w = max(44, int(outer_w * 0.24))
        pill_h = 10
        px0 = (outer_w - pill_w) // 2
        py0 = max(5, (iy0 - pill_h) // 2)
        cv2.rectangle(out, (px0, py0), (px0 + pill_w, py0 + pill_h), (8, 9, 12), -1)
        # 底部手势指示条
        bar_w = max(54, int(outer_w * 0.30))
        bx0 = (outer_w - bar_w) // 2
        by0 = min(outer_h - 8, iy0 + in_h + max(6, (outer_h - (iy0 + in_h)) // 2))
        cv2.line(out, (bx0, by0), (bx0 + bar_w, by0), (168, 172, 184), 3, lineType=cv2.LINE_AA)
        return out

    if fs in ("mat", "polaroid"):
        mat_rgb = _parse_rgb_color(tokens.get("card"), (247, 244, 238) if polarity == "light" else (36, 34, 42))
        if fs == "polaroid" and polarity == "dark":
            # Polaroid 相纸在暗底也保持柔和纸感亮框，制造强实体对比
            mat_rgb = (244, 241, 235)
        out = np.full((outer_h, outer_w, 3), _rgb_to_bgr(mat_rgb), dtype=np.uint8)
        out[iy0 : iy0 + in_h, ix0 : ix0 + in_w] = body
        # 内框 1px 细压边
        rim_col = (210, 206, 198) if sum(mat_rgb) > 380 else (68, 66, 78)
        cv2.rectangle(out, (ix0 - 1, iy0 - 1), (ix0 + in_w, iy0 + in_h), _rgb_to_bgr(rim_col), 1)
        if fs == "polaroid" and clip.get("caption"):
            # 将 caption 精致地写在拍立得底部留白区
            pil_card = Image.fromarray(out[:, :, ::-1])
            draw = ImageDraw.Draw(pil_card)
            try:
                fnt = ImageFont.truetype(str(DEFAULT_FONT_PATH), 18)
            except Exception:
                fnt = ImageFont.load_default()
            cap_text = str(clip["caption"])[:32]
            tb = draw.textbbox((0, 0), cap_text, font=fnt)
            cw_t = tb[2] - tb[0]
            ch_t = tb[3] - tb[1]
            tx = max(ix0, (outer_w - cw_t) // 2)
            chin_top = iy0 + in_h
            ty = chin_top + max(6, (outer_h - chin_top - ch_t) // 2 - 2)
            ink = (42, 40, 38) if sum(mat_rgb) > 380 else (232, 228, 222)
            draw.text((tx, ty), cap_text, font=fnt, fill=ink)
            out = np.array(pil_card, dtype=np.uint8)[:, :, ::-1].copy()
        return out

    return _resize_crisp_bgr(body, outer_w, outer_h)


def _apply_saas_window_frame(
    content_bgr: np.ndarray,
    tw: int,
    th: int,
    frame_style: str,
    window_title: str = "",
    status_badge: str = "",
) -> np.ndarray:
    """兼容旧版调用：为自有实机录屏/证据图套上高定 macOS SaaS 窗口顶栏。"""
    bar_h = _saas_window_bar_height(frame_style, th)
    if bar_h <= 0:
        return content_bgr
    polarity = "dark" if frame_style == "saas_window_dark" else "light"
    return _apply_frame_chrome(
        content_bgr,
        tw,
        th,
        (0, bar_h, tw, max(16, th - bar_h)),
        {
            "frame": frame_style,
            "window_title": window_title,
            "status_badge": status_badge,
            "polarity": polarity,
            "theme_tokens": _FALLBACK_TOKENS[polarity],
        },
    )


def prepare_broll_video_clip(
    clip: dict[str, Any],
    out_dir: Path,
    fps: int = DEFAULT_FPS,
) -> Path:
    """将真视频 B-roll 预裁切为标准定帧率静音高光 MP4（带缓存，供合成与剪映共享）。"""
    src_path: Path = clip["src_path"]
    if not src_path.is_file():
        raise FileNotFoundError(f"找不到 B-roll 视频素材: {src_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in clip["id"])
    keep_alpha = bool(clip.get("preserve_alpha", False))
    out_vid = out_dir / (f"{safe_id}_alpha.mov" if keep_alpha else f"{safe_id}.mp4")
    sig_file = out_dir / f"{safe_id}.sig"
    sig = _clip_cache_signature(clip, fps)

    if out_vid.is_file() and sig_file.is_file() and sig_file.read_text(encoding="utf-8").strip() == sig:
        return out_vid

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    # 若存在 box_keys，取全部关键帧中的最大内框尺寸进行编码，避免变位放大时发糊
    keys = clip.get("keys") or []
    if keys:
        max_w = max(max(16, int(round(k["inner"][2] - k["inner"][0]))) for k in keys)
        max_h = max(max(16, int(round(k["inner"][3] - k["inner"][1]))) for k in keys)
    else:
        ix0, iy0, ix1, iy1 = clip.get("inner_xyxy") or [0, 0, clip["box"][2], clip["box"][3]]
        max_w = max(16, int(ix1 - ix0))
        max_h = max(16, int(iy1 - iy0))

    enc_w = max(2, max_w - (max_w % 2))
    enc_h = max(2, max_h - (max_h % 2))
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

    pad_color = "0x00000000" if keep_alpha else "black"
    fmt_prefix = "format=rgba," if keep_alpha else ""
    if clip.get("fit", "contain") == "contain":
        vf = (
            f"fps={fps},{fmt_prefix}"
            f"{crop_prefix}"
            f"scale={enc_w}:{enc_h}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={enc_w}:{enc_h}:(ow-iw)/2:(oh-ih)/2:color={pad_color},setsar=1"
        )
    else:
        vf = (
            f"fps={fps},{fmt_prefix}"
            f"{crop_prefix}"
            f"scale={enc_w}:{enc_h}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={enc_w}:{enc_h},setsar=1"
        )

    cmd: list[str] = [ffmpeg_bin, "-y", "-hide_banner", "-v", "error"]
    if need_loop:
        cmd += ["-stream_loop", "-1"]
    if trim_start > 0.001 and (src_dur <= 0.1 or trim_start < src_dur - 0.1):
        cmd += ["-ss", f"{trim_start:.3f}"]
    if keep_alpha:
        cmd += [
            "-i",
            str(src_path),
            "-t",
            f"{dur:.3f}",
            "-an",
            "-vf",
            vf,
            "-c:v",
            "png",
            "-pix_fmt",
            "rgba",
            str(out_vid),
        ]
    else:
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
            str(out_vid),
        ]
    subprocess.run(cmd, check=True)
    sig_file.write_text(sig, encoding="utf-8")
    return out_vid


_VIGNETTE_U8_CACHE: dict[tuple[int, int, bool], np.ndarray] = {}
_CAPTION_BADGE_CACHE: dict[tuple[str, int, str], tuple[np.ndarray, np.ndarray, np.ndarray]] = {}


def _get_vignette_u8(h: int, w: int, is_frost: bool) -> np.ndarray:
    key = (h, w, is_frost)
    cached = _VIGNETTE_U8_CACHE.get(key)
    if cached is not None:
        return cached
    yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    dist2 = xx * xx + yy * yy
    if is_frost:
        vig = np.clip(1.0 - 0.10 * dist2, 0.86, 1.0)
    else:
        vig = np.clip(1.0 - 0.36 * dist2, 0.44, 1.0)
    vig_u8 = cv2.cvtColor(np.clip(np.round(vig * 255.0), 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    if len(_VIGNETTE_U8_CACHE) >= 16:
        _VIGNETTE_U8_CACHE.clear()
    _VIGNETTE_U8_CACHE[key] = vig_u8
    return vig_u8


def _apply_dim_and_vignette(
    frame_bgr: np.ndarray,
    dim: float,
    vignette: bool,
    blur_sigma: float = 0.0,
    desaturate: float = 0.0,
    tint_mode: str = "none",
    frost_opacity: float = 0.72,
    frost_bgr: tuple[int, int, int] = (255, 255, 255),
) -> np.ndarray:
    if (
        dim <= 0.005
        and not vignette
        and blur_sigma <= 0.2
        and desaturate <= 0.01
        and tint_mode != "light_frost"
    ):
        return frame_bgr
    h, w = frame_bgr.shape[:2]
    is_frost = tint_mode == "light_frost"

    # 降采样模糊时直接在 1/6 小图上完成去饱和与压暗/霜白遮罩，再线性放大 + 查表暗角
    if blur_sigma > 0.25 and w >= 32 and h >= 32:
        down = 6
        sw, sh = max(8, w // down), max(8, h // down)
        small = cv2.resize(frame_bgr, (sw, sh), interpolation=cv2.INTER_AREA)
        sig_s = max(0.6, blur_sigma / down)
        small = cv2.GaussianBlur(small, (0, 0), sig_s)
        out_s = small.astype(np.float32)
        if desaturate > 0.01:
            luma = (0.114 * out_s[:, :, 0] + 0.587 * out_s[:, :, 1] + 0.299 * out_s[:, :, 2])[:, :, None]
            ds = _clamp(desaturate, 0.0, 0.85)
            out_s = out_s * (1.0 - ds) + luma * ds
        if is_frost:
            fo = _clamp(frost_opacity, 0.45, 0.92)
            veil = np.array(frost_bgr, dtype=np.float32)[None, None, :]
            out_s = out_s * (1.0 - fo) + veil * fo
        elif dim > 0.005:
            out_s *= 1.0 - _clamp(dim, 0.0, 0.92)
        work_u8 = np.clip(out_s, 0, 255).astype(np.uint8)
        work = cv2.resize(work_u8, (w, h), interpolation=cv2.INTER_LINEAR)
        if vignette:
            vig_u8 = _get_vignette_u8(h, w, is_frost)
            return cv2.multiply(work, vig_u8, scale=1.0 / 255.0, dtype=cv2.CV_8U)
        return work

    work = frame_bgr
    if desaturate > 0.01:
        ds = _clamp(desaturate, 0.0, 0.85)
        gray3 = cv2.cvtColor(cv2.cvtColor(work, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        work = cv2.addWeighted(work, 1.0 - ds, gray3, ds, 0.0)

    if is_frost:
        fo = _clamp(frost_opacity, 0.45, 0.92)
        veil = np.full_like(work, frost_bgr, dtype=np.uint8)
        work = cv2.addWeighted(work, 1.0 - fo, veil, fo, 0.0)
    elif dim > 0.005:
        keep = 1.0 - _clamp(dim, 0.0, 0.92)
        work = cv2.convertScaleAbs(work, alpha=keep, beta=0.0)

    if vignette:
        vig_u8 = _get_vignette_u8(h, w, is_frost)
        work = cv2.multiply(work, vig_u8, scale=1.0 / 255.0, dtype=cv2.CV_8U)
    elif work is frame_bgr:
        return frame_bgr.copy()
    return work


def _draw_caption_badge(
    frame_bgr: np.ndarray,
    caption: str,
    font_path: str = DEFAULT_FONT_PATH,
    *,
    corner: str = "bottom_right",
    bottom_offset: int = 16,
) -> np.ndarray:
    if not caption:
        return frame_bgr
    h, w = frame_bgr.shape[:2]
    font_size = 20 if w >= 900 else 17
    ckey = (caption, font_size, str(font_path))
    cached = _CAPTION_BADGE_CACHE.get(ckey)
    if cached is None:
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
        bgr_u8 = np.ascontiguousarray(rgba[:, :, [2, 1, 0]])
        w1 = rgba[:, :, 3].astype(np.float32) / 255.0
        w2 = 1.0 - w1
        if len(_CAPTION_BADGE_CACHE) >= 64:
            _CAPTION_BADGE_CACHE.clear()
        _CAPTION_BADGE_CACHE[ckey] = (bgr_u8, w1, w2)
    else:
        bgr_u8, w1, w2 = cached

    bh, bw = bgr_u8.shape[:2]
    if corner == "bottom_left":
        x0 = max(12, 24 if w >= 900 else 14)
    else:
        x0 = max(12, w - bw - 18)
    y0 = max(12, h - bh - max(12, int(bottom_offset)))
    x1 = min(w, x0 + bw)
    y1 = min(h, y0 + bh)
    pw, ph = x1 - x0, y1 - y0
    if pw > 0 and ph > 0:
        out = frame_bgr.copy()
        out[y0:y1, x0:x1] = cv2.blendLinear(
            np.ascontiguousarray(bgr_u8[:ph, :pw]),
            np.ascontiguousarray(out[y0:y1, x0:x1]),
            np.ascontiguousarray(w1[:ph, :pw]),
            np.ascontiguousarray(w2[:ph, :pw]),
        )
        return out
    return frame_bgr


def _eval_enter_exit_transform(clip: dict[str, Any], t: float) -> tuple[float, float, float, float, float]:
    """计算入场/退场动画状态，返回 (alpha, dx_px, dy_px, scale, clip_reveal_ratio)。"""
    st, ed = float(clip["start"]), float(clip["end"])
    if t < st or t > ed:
        return 0.0, 0.0, 0.0, 1.0, 1.0

    alpha = 1.0
    dx, dy, scale, reveal = 0.0, 0.0, 1.0, 1.0

    enter = clip.get("enter") or {"kind": "fade", "dur_ms": int(round(clip.get("fade_in", 0.18) * 1000))}
    e_dur = min(float(enter.get("dur_ms", 420)) / 1000.0, clip["duration"] * 0.45)
    e_kind = str(enter.get("kind", "fade")).strip().lower()
    if e_dur > 0.001 and (t - st) < e_dur:
        u = _clamp((t - st) / e_dur, 0.0, 1.0)
        if e_kind == "spring_up":
            k = eval_easing("out_back", u)
            alpha = min(alpha, _clamp(u * 2.4, 0.0, 1.0))
            dy += (1.0 - k) * 48.0
            scale *= 0.94 + 0.06 * _clamp(k, 0.0, 1.08)
        elif e_kind == "scale_pop":
            k = eval_easing("out_back", u)
            alpha = min(alpha, _clamp(u * 2.5, 0.0, 1.0))
            scale *= 0.86 + 0.14 * _clamp(k, 0.0, 1.08)
        elif e_kind == "clip_reveal":
            k = eval_easing("out_cubic", u)
            reveal = min(reveal, max(0.02, k))
            alpha = min(alpha, _clamp(u * 3.0, 0.0, 1.0))
        elif e_kind == "glide_left":
            k = eval_easing("out_cubic", u)
            alpha = min(alpha, _clamp(u * 2.2, 0.0, 1.0))
            dx += (1.0 - k) * 90.0
        elif e_kind == "glide_right":
            k = eval_easing("out_cubic", u)
            alpha = min(alpha, _clamp(u * 2.2, 0.0, 1.0))
            dx -= (1.0 - k) * 90.0
        else:
            alpha = min(alpha, _smoothstep(u))

    exit_cfg = clip.get("exit") or {"kind": "fade", "dur_ms": int(round(clip.get("fade_out", 0.18) * 1000))}
    x_dur = min(float(exit_cfg.get("dur_ms", 200)) / 1000.0, clip["duration"] * 0.45)
    x_kind = str(exit_cfg.get("kind", "fade")).strip().lower()
    if x_dur > 0.001 and (ed - t) < x_dur:
        u = _clamp((ed - t) / x_dur, 0.0, 1.0)  # 1 -> 0
        if x_kind == "spring_up":
            k = eval_easing("out_cubic", u)
            alpha = min(alpha, k)
            dy += (1.0 - k) * 32.0
        elif x_kind == "scale_pop":
            k = eval_easing("out_cubic", u)
            alpha = min(alpha, k)
            scale *= 0.92 + 0.08 * k
        elif x_kind == "clip_reveal":
            reveal = min(reveal, max(0.02, eval_easing("out_cubic", u)))
            alpha = min(alpha, _clamp(u * 2.5, 0.0, 1.0))
        elif x_kind == "glide_left":
            k = eval_easing("out_cubic", u)
            alpha = min(alpha, k)
            dx -= (1.0 - k) * 70.0
        elif x_kind == "glide_right":
            k = eval_easing("out_cubic", u)
            alpha = min(alpha, k)
            dx += (1.0 - k) * 70.0
        else:
            alpha = min(alpha, _smoothstep(u))

    return _clamp(alpha, 0.0, 1.0), dx, dy, scale, reveal




_MASK_F32_LUT = np.arange(256, dtype=np.float32) / 255.0


class _RoundedMaskCache:
    """2x 超采样圆角与描边遮罩缓存。"""

    def __init__(self) -> None:
        self._cache: dict[tuple[int, int, int, int], tuple[np.ndarray, np.ndarray]] = {}
        self._u8_cache: dict[tuple[int, int, int, int], np.ndarray] = {}

    def get(self, w: int, h: int, r: int, border_px: int = 2) -> tuple[np.ndarray, np.ndarray]:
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

        if len(self._cache) > 64:
            self._cache.clear()
            self._u8_cache.clear()
        self._cache[key] = (fill_mask, stroke_mask)
        self._u8_cache[key] = np.clip(np.round(fill_mask * 255.0), 0, 255).astype(np.uint8)
        return fill_mask, stroke_mask

    def get_fill_u8(self, w: int, h: int, r: int, border_px: int = 2) -> np.ndarray:
        key = (w, h, min(r, w // 2, h // 2), border_px)
        u8 = self._u8_cache.get(key)
        if u8 is None:
            self.get(w, h, r, border_px=border_px)
            u8 = self._u8_cache[key]
        return u8


def composite_media_clip(
    canvas: np.ndarray,
    clip_bgr: np.ndarray,
    clip: dict[str, Any],
    alpha_w: float,
    mask_cache: _RoundedMaskCache,
    *,
    box_override: tuple[int, int, int, int] | None = None,
    inner_rel_override: tuple[int, int, int, int] | None = None,
    clip_reveal: float = 1.0,
) -> None:
    """将单个 B-roll 画面按框体、圆角遮罩、1px 细亮边、双层阴影与动画合成到 canvas。"""
    if alpha_w <= 0.005:
        return

    ch, cw = canvas.shape[:2]
    if box_override is not None:
        x, y, tw, th = box_override
    else:
        x, y, tw, th = clip["box"]
    tw = max(4, int(tw))
    th = max(4, int(th))

    if inner_rel_override is not None:
        inner_rel = inner_rel_override
    else:
        bxy = clip.get("box_xyxy") or [x, y, x + tw, y + th]
        ixy = clip.get("inner_xyxy") or bxy
        inner_rel = (
            max(0, int(round(ixy[0] - bxy[0]))),
            max(0, int(round(ixy[1] - bxy[1]))),
            max(4, int(round(ixy[2] - ixy[0]))),
            max(4, int(round(ixy[3] - ixy[1]))),
        )

    # 透明通道媒体直通合成路径（ProRes 4444 / 透明 MOV / 透明 PNG 贴片：零黑底、保留逐像素 Alpha）
    is_bgra = clip_bgr.ndim == 3 and clip_bgr.shape[2] == 4
    frame_name = str(clip.get("frame", "none")).strip().lower()
    if is_bgra and frame_name == "none":
        bgra = clip_bgr
        if bgra.shape[1] != tw or bgra.shape[0] != th:
            interp = cv2.INTER_AREA if (tw < bgra.shape[1] and th < bgra.shape[0]) else cv2.INTER_LINEAR
            bgra = cv2.resize(bgra, (tw, th), interpolation=interp)
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(cw, x + tw), min(ch, y + th)
        if clip_reveal < 0.999:
            vis_h = max(2, int(round(th * _clamp(clip_reveal, 0.02, 1.0))))
            y1 = min(y1, y + vis_h)
        pw, ph = x1 - x0, y1 - y0
        if pw <= 0 or ph <= 0:
            return
        patch = bgra[y0 - y : y0 - y + ph, x0 - x : x0 - x + pw]
        a_f = (patch[:, :, 3:4].astype(np.float32) / 255.0) * float(alpha_w)
        roi = canvas[y0:y1, x0:x1].astype(np.float32)
        out_f = roi * (1.0 - a_f) + patch[:, :, :3].astype(np.float32) * a_f
        canvas[y0:y1, x0:x1] = np.clip(out_f, 0, 255).astype(np.uint8)
        if clip.get("render_source_note") and clip.get("source_note"):
            sn_off = 138 if (ch >= 900 and (y + th) >= ch - 80) else 18
            canvas[:] = _draw_caption_badge(canvas, str(clip["source_note"]), corner="bottom_left", bottom_offset=sn_off)
        return

    if is_bgra:
        # 显式套了实体画框时，将透明通道预合成到主题卡片底色上再套框
        tok_bg = _rgb_to_bgr(_parse_rgb_color((clip.get("theme_tokens") or _FALLBACK_TOKENS["dark"]).get("bg_2"), (20, 22, 28)))
        a_ch = clip_bgr[:, :, 3:4].astype(np.float32) / 255.0
        bg_fill = np.full((clip_bgr.shape[0], clip_bgr.shape[1], 3), tok_bg, dtype=np.float32)
        clip_bgr = np.clip(bg_fill * (1.0 - a_ch) + clip_bgr[:, :, :3].astype(np.float32) * a_ch, 0, 255).astype(np.uint8)

    framed = _apply_frame_chrome(clip_bgr, tw, th, inner_rel, clip)

    tokens = clip.get("theme_tokens") or _FALLBACK_TOKENS["dark"]
    frost_bgr = _rgb_to_bgr(_parse_rgb_color(tokens.get("scrim_rgb"), (255, 255, 255)))
    img = _apply_dim_and_vignette(
        framed,
        float(clip.get("dim", 0.0)),
        bool(clip.get("vignette", False)),
        blur_sigma=float(clip.get("blur_sigma", 0.0)),
        desaturate=float(clip.get("desaturate", 0.0)),
        tint_mode=str(clip.get("tint_mode", "none")),
        frost_opacity=float(clip.get("frost_opacity", 0.72)),
        frost_bgr=frost_bgr,
    )
    if clip.get("caption") and str(clip.get("frame", "")) != "polaroid":
        img = _draw_caption_badge(img, clip["caption"])
    if clip.get("render_source_note") and clip.get("source_note"):
        # 全屏实拍主动抬高角标避开底部字幕胶囊，画框媒体落在框体左下角
        is_full_bottom = (y + th) >= ch - 80
        sn_off = (260 if ch > cw else 138) if is_full_bottom else 16
        img = _draw_caption_badge(img, str(clip["source_note"]), corner="bottom_left", bottom_offset=sn_off)

    radius = int(clip.get("radius", 0))
    is_full_unframed = (radius <= 1) and (clip["layout"] in ("full", "bg_dim", "ambient_bg"))
    if is_full_unframed:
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

    # 规则 9：所有画框布局一律绘制圆角遮罩、1px 细亮边与双层阴影
    border_px = 1 if clip["layout"] not in ("full", "bg_dim", "ambient_bg") else 0
    pad = border_px + 2
    fill_mask, stroke_mask = mask_cache.get(tw, th, radius, border_px=max(1, border_px))
    if clip_reveal < 0.999:
        vis_h = max(2, int(round(th * _clamp(clip_reveal, 0.02, 1.0))))
        fill_mask = fill_mask.copy()
        stroke_mask = stroke_mask.copy()
        fill_mask[pad + vis_h :, :] = 0.0
        stroke_mask[pad + vis_h :, :] = 0.0

    mh, mw = fill_mask.shape
    px0 = x - pad
    py0 = y - pad

    # 规则 9：双层柔和弥散阴影（任何画框布局不再跳过；不透明快路径跳过被内部画面遮盖的像素）
    is_dark_pol = str(clip.get("polarity", "dark")).lower() == "dark"
    is_fast_opaque = (
        alpha_w >= 0.995
        and clip_reveal >= 0.999
        and x >= 0
        and y >= 0
        and x + tw <= cw
        and y + th <= ch
        and tw > radius * 2 + 12
        and th > radius * 2 + 12
    )
    band = radius + pad + 4
    fast_ix0, fast_iy0 = x + band - pad, y + band - pad
    fast_ix1, fast_iy1 = x + tw - (band - pad), y + th - (band - pad)

    fill_u8 = mask_cache.get_fill_u8(tw, th, radius, border_px=max(1, border_px))
    if clip_reveal < 0.999:
        vis_h_s = max(2, int(round(th * _clamp(clip_reveal, 0.02, 1.0))))
        fill_u8 = fill_u8.copy()
        fill_u8[pad + vis_h_s :, :] = 0

    def _darken_shadow_rect(sy0_: int, sy1_: int, sx0_: int, sx1_: int, off_x_: int, off_y_: int, sh_lut_: np.ndarray) -> None:
        if sy1_ <= sy0_ or sx1_ <= sx0_:
            return
        lmx0, lmy0 = sx0_ - (px0 + off_x_), sy0_ - (py0 + off_y_)
        lmx1, lmy1 = sx1_ - (px0 + off_x_), sy1_ - (py0 + off_y_)
        sc_1c = cv2.LUT(fill_u8[lmy0:lmy1, lmx0:lmx1], sh_lut_)
        sc_3c = cv2.cvtColor(sc_1c, cv2.COLOR_GRAY2BGR)
        canvas[sy0_:sy1_, sx0_:sx1_] = cv2.multiply(canvas[sy0_:sy1_, sx0_:sx1_], sc_3c, scale=1.0 / 255.0, dtype=cv2.CV_8U)

    shadow_layers = ((0, 22, 0.24 if is_dark_pol else 0.14), (0, 8, 0.22 if is_dark_pol else 0.15))
    for off_x, off_y, strength in shadow_layers:
        sx0 = px0 + off_x
        sy0 = py0 + off_y
        dx0_s, dy0_s = max(0, sx0), max(0, sy0)
        dx1_s, dy1_s = min(cw, sx0 + mw), min(ch, sy0 + mh)
        if dx1_s <= dx0_s or dy1_s <= dy0_s:
            continue
        if alpha_w >= 0.995 and clip_reveal >= 0.999 and off_x == 0 and off_y > 0:
            dy0_s = max(dy0_s, y + th - radius - 4)
            if dy1_s <= dy0_s:
                continue
        eff_strength = strength * (1.0 if alpha_w >= 0.995 else alpha_w)
        sh_lut = np.clip(np.round((1.0 - _MASK_F32_LUT * eff_strength) * 255.0), 0, 255).astype(np.uint8)
        if is_fast_opaque and dy0_s < fast_iy1 and dy1_s > fast_iy0 and dx0_s < fast_ix1 and dx1_s > fast_ix0:
            ox0, oy0 = max(dx0_s, fast_ix0), max(dy0_s, fast_iy0)
            ox1, oy1 = min(dx1_s, fast_ix1), min(dy1_s, fast_iy1)
            _darken_shadow_rect(dy0_s, oy0, dx0_s, dx1_s, off_x, off_y, sh_lut)
            _darken_shadow_rect(oy1, dy1_s, dx0_s, dx1_s, off_x, off_y, sh_lut)
            _darken_shadow_rect(oy0, oy1, dx0_s, ox0, off_x, off_y, sh_lut)
            _darken_shadow_rect(oy0, oy1, ox1, dx1_s, off_x, off_y, sh_lut)
        else:
            _darken_shadow_rect(dy0_s, dy1_s, dx0_s, dx1_s, off_x, off_y, sh_lut)

    dx0, dy0 = max(0, px0), max(0, py0)
    dx1, dy1 = min(cw, px0 + mw), min(ch, py0 + mh)
    if dx1 <= dx0 or dy1 <= dy0:
        return

    # 令牌化 1px 细亮边颜色
    rim_rgb = _parse_rgb_color(tokens.get("rim"), (250, 250, 252) if is_dark_pol else (24, 26, 32))
    bcol = np.array([float(rim_rgb[2]), float(rim_rgb[1]), float(rim_rgb[0])], dtype=np.float32)
    rim_alpha = 0.34 if is_dark_pol else 0.24

    # 极速不透明路径（内部零浮点拷贝，仅四边抗锯齿混合）
    if is_fast_opaque:
        ix0, iy0 = fast_ix0, fast_iy0
        ix1, iy1 = fast_ix1, fast_iy1
        canvas[iy0:iy1, ix0:ix1] = img[iy0 - y : iy1 - y, ix0 - x : ix1 - x]

        def _blend_strip(sy0_: int, sy1_: int, sx0_: int, sx1_: int) -> None:
            if sy1_ <= sy0_ or sx1_ <= sx0_:
                return
            lmx0, lmy0 = sx0_ - px0, sy0_ - py0
            lmx1, lmy1 = sx1_ - px0, sy1_ - py0
            af_s = fill_mask[lmy0:lmy1, lmx0:lmx1, None]
            roi_s = canvas[sy0_:sy1_, sx0_:sx1_].astype(np.float32)
            fg_s = np.zeros_like(roi_s)
            fx0, fy0 = max(sx0_, x), max(sy0_, y)
            fx1, fy1 = min(sx1_, x + tw), min(sy1_, y + th)
            if fx1 > fx0 and fy1 > fy0:
                fg_s[fy0 - sy0_ : fy1 - sy0_, fx0 - sx0_ : fx1 - sx0_] = img[fy0 - y : fy1 - y, fx0 - x : fx1 - x]
            out_s = roi_s * (1.0 - af_s) + fg_s * af_s
            if border_px > 0:
                as_s = stroke_mask[lmy0:lmy1, lmx0:lmx1, None] * rim_alpha
                out_s = out_s * (1.0 - as_s) + bcol * as_s
            canvas[sy0_:sy1_, sx0_:sx1_] = np.clip(out_s, 0, 255).astype(np.uint8)

        _blend_strip(dy0, iy0, dx0, dx1)
        _blend_strip(iy1, dy1, dx0, dx1)
        _blend_strip(iy0, iy1, dx0, ix0)
        _blend_strip(iy0, iy1, ix1, dx1)
        return

    padded = np.zeros((mh, mw, 3), dtype=np.float32)
    padded[pad : pad + th, pad : pad + tw] = img.astype(np.float32)

    mx0, my0 = dx0 - px0, dy0 - py0
    mx1, my1 = mx0 + (dx1 - dx0), my0 + (dy1 - dy0)
    af = fill_mask[my0:my1, mx0:mx1, None] * alpha_w
    as_ = stroke_mask[my0:my1, mx0:mx1, None] * (rim_alpha * alpha_w)

    roi = canvas[dy0:dy1, dx0:dx1].astype(np.float32)
    fg = padded[my0:my1, mx0:mx1]
    out = roi * (1.0 - af) + fg * af
    if border_px > 0:
        out = out * (1.0 - as_) + bcol * as_
    canvas[dy0:dy1, dx0:dx1] = np.clip(out, 0, 255).astype(np.uint8)


class MediaClipTrack:
    """管理整条视频的所有 media_clips 预裁切、缓存图像解码、box_keys 插值与按层合成。"""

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
        self._pil_cache: dict[tuple[str, tuple[float, float, float, float]], Image.Image] = {}
        self._caps: dict[str, cv2.VideoCapture] = {}
        self._cap_next_idx: dict[str, int] = {}
        self._alpha_procs: dict[str, tuple[subprocess.Popen[bytes], int, int]] = {}
        self._alpha_dims: dict[str, tuple[int, int]] = {}
        self._last_frames: dict[str, np.ndarray] = {}

        if prepare_videos:
            video_clips = [c for c in self.clips if c["actual_kind"] == "video"]
            if len(video_clips) >= 2:
                with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(video_clips))) as pool:
                    futs = [
                        (c, pool.submit(prepare_broll_video_clip, c, self.broll_cache_dir, fps=fps))
                        for c in video_clips
                    ]
                    for c, fut in futs:
                        c["prepared_path"] = fut.result()
            else:
                for c in video_clips:
                    c["prepared_path"] = prepare_broll_video_clip(c, self.broll_cache_dir, fps=fps)

    def has_clips(self) -> bool:
        return bool(self.clips)

    def bg_dim_intervals(self) -> list[tuple[float, float]]:
        return collect_bg_dim_intervals(self.clips)

    def is_bg_dim_active(self, t: float) -> bool:
        return any(c["layout"] in AMBIENT_LAYOUTS and c["start"] <= t <= c["end"] for c in self.clips)

    def has_full_cover_no_topbar(self, t: float) -> bool:
        return any(
            c["layout"] == "full" and not c["keep_topbar"] and c["start"] <= t <= c["end"]
            for c in self.clips
        )

    def _get_pil(self, clip: dict[str, Any]) -> Image.Image:
        cp = tuple(clip.get("crop_pct", (0.0, 0.0, 0.0, 0.0)))
        want_rgba = bool(clip.get("preserve_alpha", False))
        mode_tag = "RGBA" if want_rgba else "RGB"
        key = (f"{clip['src_path']}|{mode_tag}", (float(cp[0]), float(cp[1]), float(cp[2]), float(cp[3])))
        cached = self._pil_cache.get(key)
        if cached is not None:
            return cached
        raw_key = (f"{clip['src_path']}|{mode_tag}", (0.0, 0.0, 0.0, 0.0))
        base_im = self._pil_cache.get(raw_key)
        if base_im is None:
            with Image.open(clip["src_path"]) as im:
                base_im = im.convert("RGBA" if want_rgba else "RGB")
            self._pil_cache[raw_key] = base_im
        ct, cb, cl, cr = key[1]
        if ct > 0.001 or cb > 0.001 or cl > 0.001 or cr > 0.001:
            iw, ih = base_im.size
            cropped = base_im.crop((
                int(round(iw * cl)),
                int(round(ih * ct)),
                int(round(iw * (1.0 - cr))),
                int(round(ih * (1.0 - cb))),
            ))
            self._pil_cache[key] = cropped
            return cropped
        return base_im

    def _close_alpha_proc(self, cid: str) -> None:
        entry = self._alpha_procs.pop(cid, None)
        if entry is not None:
            proc, _, _ = entry
            try:
                if proc.stdout:
                    proc.stdout.close()
                proc.terminate()
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _read_alpha_video_frame(self, clip: dict[str, Any], elapsed_sec: float, sequential: bool) -> np.ndarray:
        """通过 FFmpeg 解码带 Alpha 通道的视频帧，完整输出 4 通道 BGRA。"""
        cid = clip["id"]
        vpath = Path(clip.get("prepared_path") or clip["src_path"])
        dims = self._alpha_dims.get(cid)
        if dims is None:
            info = probe_video(vpath)
            dims = (int(info["width"]), int(info["height"]))
            self._alpha_dims[cid] = dims
        vw, vh = dims
        frame_bytes = vw * vh * 4
        frame_idx = max(0, int(round(elapsed_sec * self.fps)))
        ffmpeg_bin, _ = resolve_ffmpeg_binaries()

        if not sequential:
            t_pos = max(0.0, frame_idx / max(1.0, float(self.fps)))
            res = subprocess.run(
                [
                    ffmpeg_bin, "-v", "error", "-ss", f"{t_pos:.3f}",
                    "-i", str(vpath), "-frames:v", "1",
                    "-f", "rawvideo", "-pix_fmt", "bgra", "-",
                ],
                capture_output=True,
                check=False,
            )
            if len(res.stdout) >= frame_bytes:
                frame = np.frombuffer(res.stdout[:frame_bytes], dtype=np.uint8).reshape((vh, vw, 4)).copy()
                self._last_frames[cid] = frame
                return frame
            if cid in self._last_frames:
                return self._last_frames[cid]
            return np.zeros((vh, vw, 4), dtype=np.uint8)

        expected_next = self._cap_next_idx.get(cid, 0)
        if cid not in self._alpha_procs or frame_idx < expected_next or (frame_idx - expected_next) > 8:
            self._close_alpha_proc(cid)
            t_seek = max(0.0, frame_idx / max(1.0, float(self.fps)))
            cmd = [ffmpeg_bin, "-v", "error"]
            if frame_idx > 0:
                cmd += ["-ss", f"{t_seek:.3f}"]
            cmd += ["-i", str(vpath), "-f", "rawvideo", "-pix_fmt", "bgra", "-"]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self._alpha_procs[cid] = (proc, vw, vh)
            expected_next = frame_idx

        proc, _, _ = self._alpha_procs[cid]
        assert proc.stdout is not None
        frame: np.ndarray | None = None
        while expected_next <= frame_idx:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            frame = np.frombuffer(buf, dtype=np.uint8).reshape((vh, vw, 4)).copy()
            expected_next += 1
        self._cap_next_idx[cid] = expected_next

        if frame is not None:
            self._last_frames[cid] = frame
            return frame
        if cid in self._last_frames:
            return self._last_frames[cid]
        return np.zeros((vh, vw, 4), dtype=np.uint8)

    def _read_video_frame(self, clip: dict[str, Any], elapsed_sec: float, sequential: bool) -> np.ndarray:
        if bool(clip.get("preserve_alpha", False)):
            return self._read_alpha_video_frame(clip, elapsed_sec, sequential=sequential)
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
            if t > c["end"] + 0.1:
                if cid in self._caps:
                    self._caps[cid].release()
                    del self._caps[cid]
                    self._cap_next_idx.pop(cid, None)
                    self._last_frames.pop(cid, None)
                if cid in self._alpha_procs:
                    self._close_alpha_proc(cid)
                    self._cap_next_idx.pop(cid, None)
                    self._last_frames.pop(cid, None)

    def render_layer(self, canvas: np.ndarray, t: float, z_layer: str, sequential: bool = True) -> bool:
        """在指定层级（under_stage / over_stage / over_person）渲染全部激活的 media_clips。"""
        rendered_any = False
        for clip in self.clips:
            if clip["z_layer"] != z_layer:
                continue
            alpha_w, dx, dy, sc, reveal = _eval_enter_exit_transform(clip, t)
            if alpha_w <= 0.005:
                continue
            elapsed = max(0.0, t - clip["start"])

            box_xyxy, inner_xyxy = eval_clip_box_at(clip.get("keys") or [], t)
            bx0, by0, bx1, by1 = box_xyxy
            ix0, iy0, ix1, iy1 = inner_xyxy
            ow = max(8.0, bx1 - bx0)
            oh = max(8.0, by1 - by0)
            # 应用入场/退场位移与微缩放
            cx = (bx0 + bx1) * 0.5 + dx
            cy = (by0 + by1) * 0.5 + dy
            now_w = max(8, int(round(ow * sc)))
            now_h = max(8, int(round(oh * sc)))
            now_x = int(round(cx - now_w * 0.5))
            now_y = int(round(cy - now_h * 0.5))

            rel_l = max(0, int(round((ix0 - bx0) * sc)))
            rel_t = max(0, int(round((iy0 - by0) * sc)))
            rel_w = max(4, int(round((ix1 - ix0) * sc)))
            rel_h = max(4, int(round((iy1 - iy0) * sc)))

            if clip["actual_kind"] == "video":
                frame_bgr = self._read_video_frame(clip, elapsed, sequential=sequential)
            else:
                pil_im = self._get_pil(clip)
                tok = clip.get("theme_tokens") or _FALLBACK_TOKENS["dark"]
                bg_rgb = _parse_rgb_color(tok.get("bg_2"), (18, 20, 26))
                frame_bgr = render_photo_subpixel(
                    pil_im,
                    rel_w,
                    rel_h,
                    elapsed_sec=elapsed,
                    rate_per_sec=clip["ken_burns_rate"],
                    focus=clip["ken_burns_focus"],
                    fit=clip["fit"],
                    bg_rgb=bg_rgb,
                    pan_vec=clip.get("pan_vec", (0.0, 0.0)),
                    preserve_alpha=bool(clip.get("preserve_alpha", False)),
                )

            composite_media_clip(
                canvas,
                frame_bgr,
                clip,
                alpha_w,
                self._mask_cache,
                box_override=(now_x, now_y, now_w, now_h),
                inner_rel_override=(rel_l, rel_t, rel_w, rel_h),
                clip_reveal=reveal,
            )
            rendered_any = True

        if sequential:
            self._release_expired_caps(t)
        return rendered_any

    def close(self) -> None:
        for cap in self._caps.values():
            cap.release()
        self._caps.clear()
        for cid in list(self._alpha_procs.keys()):
            self._close_alpha_proc(cid)
        self._alpha_dims.clear()
        self._cap_next_idx.clear()
        self._last_frames.clear()
        self._pil_cache.clear()
