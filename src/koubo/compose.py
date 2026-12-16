"""视频合成模块：图形底图 + 平滑缩放移动人物窗口 + PIL 黑底字幕。"""

from __future__ import annotations

import concurrent.futures
import json
import os
import queue
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .audio import render_mixed_audio
from .config import (
    DEFAULT_FONT_PATH,
    DEFAULT_FPS,
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
    ROOT_DIR,
    SLOTS,
    SLOTS_PORTRAIT,
    STAGE_HTML_PATH,
    TOP_BAR_HEIGHT,
    resolve_canvas_size,
    resolve_ffmpeg_binaries,
    resolve_subtitle_font_path,
)
from .camera import apply_virtual_camera, eval_camera_state, normalize_camera_track
from .face import load_project_face
from .graphics import (
    _in_intervals,
    collect_overlay_scene_intervals,
    render_ar_depth_pass_frames,
    render_graphics_frames,
    render_stage_fg_frames,
)
from .media import MediaClipTrack, _get_theme_tokens, _parse_rgb_color
from .probe import probe_video
from .segment import PersonSegmenter


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def _ease_in_out_cubic(x: float) -> float:
    x = _clamp(x, 0.0, 1.0)
    return 4 * x * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2


def _ease_out_back(x: float) -> float:
    x = _clamp(x, 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


def _lerp(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def _resolve_slot_center(slot: Any, canvas_w: int, canvas_h: int) -> tuple[float, float]:
    if isinstance(slot, (list, tuple)) and len(slot) == 2:
        return float(slot[0]), float(slot[1])
    is_portrait = canvas_h > canvas_w
    if isinstance(slot, str):
        if is_portrait and slot in SLOTS_PORTRAIT:
            cx, cy = SLOTS_PORTRAIT[slot]
            return float(cx) * (canvas_w / 1080.0), float(cy) * (canvas_h / 1920.0)
        if (not is_portrait) and slot in SLOTS:
            cx, cy = SLOTS[slot]
            return float(cx) * (canvas_w / 1920.0), float(cy) * (canvas_h / 1080.0)
    return float(canvas_w) * (0.25 if is_portrait else 0.2), float(canvas_h) * (0.70 if is_portrait else 0.72)


def _cover_crop_rect(
    src_w: int,
    src_h: int,
    canvas_w: int,
    canvas_h: int,
    face: dict[str, Any],
) -> tuple[float, float, float, float]:
    """计算按 cover 模式铺满目标宽高比时的源裁切矩形 (sx, sy, sw, sh)。"""
    face_cx = float(face.get("cx", 0.5))
    face_cy = float(face.get("cy", 0.4))
    target_ar = canvas_w / canvas_h
    src_ar = src_w / src_h
    if src_ar > target_ar:
        sh = float(src_h)
        sw = sh * target_ar
        sx = _clamp(face_cx * src_w - sw / 2.0, 0.0, max(0.0, src_w - sw))
        sy = 0.0
    else:
        sw = float(src_w)
        sh = sw / target_ar
        sx = 0.0
        sy = _clamp(face_cy * src_h - sh * 0.45, 0.0, max(0.0, src_h - sh))
    return sx, sy, sw, sh


def _resolve_stage_html(proj: Path, storyboard: dict[str, Any]) -> Path:
    """优先使用工程专属 stage.html（或 meta.stage_html），不存在时回退全局默认模板。"""
    meta = storyboard.get("meta") or {}
    custom = meta.get("stage_html")
    if custom:
        candidate = (proj / str(custom)).resolve()
        if candidate.is_file():
            return candidate
    local_stage = proj / "stage.html"
    if local_stage.is_file():
        return local_stage
    return STAGE_HTML_PATH


def _apply_zoom_to_crop(
    crop: tuple[float, float, float, float],
    zoom: float,
    src_w: int,
    src_h: int,
    face: dict[str, Any],
) -> tuple[float, float, float, float]:
    """以人脸为中心对源裁切框做微推镜（Punch Zoom），不超出原片边界。"""
    z = _clamp(float(zoom), 1.0, 1.5)
    if z <= 1.001:
        return crop
    sx, sy, sw, sh = crop
    nw = max(32.0, sw / z)
    nh = max(32.0, sh / z)
    face_cx = float(face.get("cx", 0.5)) * src_w
    face_cy = float(face.get("cy", 0.4)) * src_h
    # 焦点柔和拉向人脸中心与原裁切中心之间，避免画面大幅跳动
    cur_cx = sx + sw * 0.5
    cur_cy = sy + sh * 0.5
    focus_x = _lerp(cur_cx, face_cx, 0.55)
    focus_y = _lerp(cur_cy, face_cy, 0.55)
    nx = _clamp(focus_x - nw * 0.5, 0.0, max(0.0, float(src_w) - nw))
    ny = _clamp(focus_y - nh * 0.5, 0.0, max(0.0, float(src_h) - nh))
    return nx, ny, nw, nh


def _compute_kf_state(
    kf: dict[str, Any],
    src_w: int,
    src_h: int,
    canvas_w: int,
    canvas_h: int,
    face: dict[str, Any],
    topbar_h: int = TOP_BAR_HEIGHT,
) -> dict[str, Any]:
    """计算单个 person 关键帧对应的目标框、圆角、源裁切矩形与权重。"""
    mode = kf.get("mode", "pip")
    is_portrait = canvas_h > canvas_w
    zoom = _clamp(float(kf.get("zoom", 1.0)), 1.0, 1.5)
    face_cx = float(face.get("cx", 0.5))
    face_cy = float(face.get("cy", 0.4))
    face_size = float(face.get("size", 0.55))

    if mode == "hidden":
        h = float(kf.get("height", 790.0 if not is_portrait else 960.0))
        w = h * (src_w / max(1, src_h))
        return {
            "box": ((canvas_w - w) * 0.5 if is_portrait else 130.0, 118.0, w, h),
            "radius": 28.0,
            "crop": (0.0, 0.0, float(src_w), float(src_h)),
            "pip_weight": 0.0,
            "bg_weight": 0.0,
            "alpha_weight": 0.0,
            "border_tone": "auto",
        }

    if mode == "full":
        if kf.get("layout") == "card":
            if is_portrait:
                default_h = min(float(canvas_h - topbar_h - 420), float(canvas_w * 0.84) * (src_h / max(1, src_w)))
                h = float(kf.get("height", max(520.0, default_h)))
                w = min(float(canvas_w - 96), h * (src_w / max(1, src_h)))
                h = w * (src_h / max(1, src_w))
                x = float(kf.get("x", (canvas_w - w) / 2.0))
                y = float(kf.get("y", topbar_h + 72.0))
            else:
                h = float(kf.get("height", 790.0))
                w = h * (src_w / max(1, src_h))
                align = kf.get("align", "left")
                if align == "center":
                    x = (canvas_w - w) / 2.0
                elif align == "right":
                    x = float(canvas_w) - w - float(kf.get("margin_x", 130.0))
                else:
                    x = float(kf.get("x", 130.0))
                y = float(kf.get("y", 118.0))
            crop = _apply_zoom_to_crop((0.0, 0.0, float(src_w), float(src_h)), zoom, src_w, src_h, face)
            return {
                "box": (x, y, w, h),
                "radius": float(kf.get("radius", 28.0)),
                "crop": crop,
                "pip_weight": 1.0,
                "bg_weight": 0.0,
                "alpha_weight": 1.0,
                "border_tone": kf.get("border_tone", "auto"),
            }
        if (src_w / src_h) < (canvas_w / canvas_h) * 0.9:
            bg_mode = kf.get("bg", "blur")
            crop = _apply_zoom_to_crop((0.0, 0.0, float(src_w), float(src_h)), zoom, src_w, src_h, face)
            if bg_mode == "stage":
                pad_v = float(kf.get("pad_v", 24.0))
                radius = float(kf.get("radius", 24.0))
                h = float(canvas_h - topbar_h - pad_v * 2)
                w = h * src_w / src_h
                x = (canvas_w - w) / 2.0
                y = float(topbar_h) + pad_v
                return {
                    "box": (x, y, w, h),
                    "radius": radius,
                    "crop": crop,
                    "pip_weight": 0.9,
                    "bg_weight": 0.0,
                    "alpha_weight": 1.0,
                    "border_tone": kf.get("border_tone", "auto"),
                }
            h = float(canvas_h - topbar_h)
            w = h * src_w / src_h
            x = (canvas_w - w) / 2.0
            y = float(topbar_h)
            return {
                "box": (x, y, w, h),
                "radius": 0.0,
                "crop": crop,
                "pip_weight": 0.0,
                "bg_weight": 1.0,
                "alpha_weight": 1.0,
                "border_tone": "auto",
            }
        crop = _apply_zoom_to_crop(_cover_crop_rect(src_w, src_h, canvas_w, canvas_h, face), zoom, src_w, src_h, face)
        return {
            "box": (0.0, 0.0, float(canvas_w), float(canvas_h)),
            "radius": 0.0,
            "crop": crop,
            "pip_weight": 0.0,
            "bg_weight": 0.0,
            "alpha_weight": 1.0,
            "border_tone": "auto",
        }

    if mode == "panel":
        if is_portrait:
            w = float(kf.get("width", 280.0))
            h = min(410.0, w * (src_h / max(1, src_w)))
            x = float(kf.get("x", 48.0))
            y = float(kf.get("y", max(float(topbar_h + 28), 110.0)))
        else:
            w = float(kf.get("width", 356.0))
            h = min(float(canvas_h - topbar_h - 180), w * (src_h / max(1, src_w)))
            x = float(kf.get("x", 60.0))
            y = float(kf.get("y", max(float(topbar_h + 24), 96.0)))
        radius = float(kf.get("radius", 28.0))

        cw_s = float(src_w)
        ch_s = min(float(src_h), cw_s * (h / max(1.0, w)))
        sx = 0.0
        sy = _clamp((face_cy + 0.04) * src_h - ch_s * 0.5, 0.0, max(0.0, src_h - ch_s))
        crop = _apply_zoom_to_crop((sx, sy, cw_s, ch_s), zoom, src_w, src_h, face)
        return {
            "box": (x, y, w, h),
            "radius": radius,
            "crop": crop,
            "pip_weight": 1.0,
            "bg_weight": 0.0,
            "alpha_weight": 1.0,
            "border_tone": kf.get("border_tone", "auto"),
        }

    # pip 小窗模式
    shape = kf.get("shape", "circle")
    size = float(kf.get("size", 320))
    if shape == "rounded":
        w = size
        h = size * 1.25  # 宽高比 4:5
        radius = 32.0
    else:
        w = size
        h = size
        radius = size / 2.0

    cx, cy = _resolve_slot_center(kf.get("slot", "bottom-left"), canvas_w, canvas_h)
    x = _clamp(cx - w / 2.0, 16.0, max(16.0, canvas_w - w - 16.0))
    y = _clamp(cy - h / 2.0, float(topbar_h + 12), max(float(topbar_h + 12), canvas_h - h - 16.0))

    # 源裁切以人脸为中心
    if shape == "rounded":
        ch = min(float(src_h), max(64.0, face_size * src_h * 1.12))
        cw = ch * 0.8
        if cw > src_w:
            cw = float(src_w)
            ch = cw / 0.8
    else:
        side = min(float(src_w), float(src_h), max(64.0, face_size * src_h))
        cw = side
        ch = side

    sx = _clamp(face_cx * src_w - cw / 2.0, 0.0, max(0.0, src_w - cw))
    sy = _clamp(face_cy * src_h - ch * 0.45, 0.0, max(0.0, src_h - ch))
    crop = _apply_zoom_to_crop((sx, sy, cw, ch), zoom, src_w, src_h, face)

    return {
        "box": (x, y, w, h),
        "radius": radius,
        "crop": crop,
        "pip_weight": 1.0,
        "bg_weight": 0.0,
        "alpha_weight": 1.0,
        "border_tone": kf.get("border_tone", "auto"),
    }


def _build_person_timeline(
    storyboard: dict[str, Any],
    src_w: int,
    src_h: int,
    canvas_w: int,
    canvas_h: int,
    topbar_h: int = TOP_BAR_HEIGHT,
    face_override: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    if bool((storyboard.get("meta") or {}).get("no_presenter")):
        raw_kfs = [{"t": 0.0, "mode": "hidden"}]
    else:
        raw_kfs = storyboard.get("person") or [{"t": 0.0, "mode": "full"}]
    kfs = sorted(raw_kfs, key=lambda item: float(item.get("t", 0.0)))
    face = face_override or (storyboard.get("meta") or {}).get("face") or {"cx": 0.5, "cy": 0.4, "size": 0.55}

    resolved: list[dict[str, Any]] = []
    prev_mode = "full"
    prev_shape = "circle"
    prev_size = 320.0
    prev_slot: Any = "bottom-left"
    prev_zoom = 1.0

    for item in kfs:
        mode = item.get("mode")
        if mode is None:
            mode = "pip" if any(k in item for k in ("slot", "shape", "size")) else prev_mode
        shape = item.get("shape", prev_shape)
        size = float(item.get("size", prev_size))
        slot = item.get("slot", prev_slot)
        zoom = _clamp(float(item.get("zoom", 1.0)), 1.0, 1.5)

        is_punch_zoom = (
            bool(item.get("cut"))
            or (
                resolved
                and mode == prev_mode
                and abs(zoom - prev_zoom) > 0.01
                and "dur" not in item
            )
        )
        if is_punch_zoom:
            default_dur = 0.0
        elif mode == "hidden" or prev_mode == "hidden" or item.get("layout") == "card":
            default_dur = 0.22
        else:
            default_dur = 0.55

        norm = {
            **item,
            "t": float(item.get("t", 0.0)),
            "mode": mode,
            "shape": shape,
            "size": size,
            "slot": slot,
            "zoom": zoom,
            "ease": item.get("ease", "smooth"),
            "dur": float(item.get("dur", default_dur)),
        }
        state = _compute_kf_state(norm, src_w, src_h, canvas_w, canvas_h, face, topbar_h=topbar_h)
        resolved.append({**norm, "state": state})

        prev_mode = mode
        prev_zoom = zoom
        if mode == "pip":
            prev_shape = shape
            prev_size = size
            prev_slot = slot

    return resolved


def _eval_person_state(timeline: list[dict[str, Any]], t: float) -> dict[str, Any]:
    idx = 0
    for i, kf in enumerate(timeline):
        if t >= kf["t"]:
            idx = i
        else:
            break

    cur = timeline[idx]
    if idx == 0:
        return cur["state"]

    dur = cur["dur"]
    dt = t - cur["t"]
    if dur <= 0 or dt >= dur:
        return cur["state"]

    prev_kf = timeline[idx - 1]
    prev_s = prev_kf["state"]
    cur_s = cur["state"]
    u = _clamp(dt / dur, 0.0, 1.0)
    k = _ease_out_back(u) if cur["ease"] == "pop" else _ease_in_out_cubic(u)

    # hidden <-> visible 之间做原位微缩放淡入/淡出，避免画框跨屏乱飘
    if prev_kf["mode"] == "hidden" and cur["mode"] != "hidden":
        bx, by, bw, bh = cur_s["box"]
        sc = _lerp(0.92, 1.0, k)
        nbw, nbh = bw * sc, bh * sc
        nbx = bx + (bw - nbw) * 0.5
        nby = by + (bh - nbh) * 0.5
        return {
            "box": (nbx, nby, max(16.0, nbw), max(16.0, nbh)),
            "radius": cur_s["radius"],
            "crop": cur_s["crop"],
            "pip_weight": cur_s["pip_weight"],
            "bg_weight": cur_s["bg_weight"] * u,
            "alpha_weight": _ease_in_out_cubic(u),
            "border_tone": cur_s.get("border_tone", "auto"),
        }

    if cur["mode"] == "hidden" and prev_kf["mode"] != "hidden":
        bx, by, bw, bh = prev_s["box"]
        sc = _lerp(1.0, 0.93, _ease_in_out_cubic(u))
        nbw, nbh = bw * sc, bh * sc
        nbx = bx + (bw - nbw) * 0.5
        nby = by + (bh - nbh) * 0.5
        return {
            "box": (nbx, nby, max(16.0, nbw), max(16.0, nbh)),
            "radius": prev_s["radius"],
            "crop": prev_s["crop"],
            "pip_weight": prev_s["pip_weight"],
            "bg_weight": prev_s["bg_weight"] * (1.0 - u),
            "alpha_weight": 1.0 - _ease_in_out_cubic(u),
            "border_tone": prev_s.get("border_tone", "auto"),
        }

    box = tuple(_lerp(prev_s["box"][j], cur_s["box"][j], k) for j in range(4))
    crop = tuple(_lerp(prev_s["crop"][j], cur_s["crop"][j], k) for j in range(4))
    radius = max(0.0, _lerp(prev_s["radius"], cur_s["radius"], _clamp(k, 0.0, 1.0)))
    pip_weight = _clamp(_lerp(prev_s["pip_weight"], cur_s["pip_weight"], u), 0.0, 1.0)
    bg_weight = _clamp(_lerp(prev_s["bg_weight"], cur_s["bg_weight"], u), 0.0, 1.0)
    alpha_weight = _clamp(_lerp(prev_s.get("alpha_weight", 1.0), cur_s.get("alpha_weight", 1.0), u), 0.0, 1.0)

    return {
        "box": (box[0], box[1], max(16.0, box[2]), max(16.0, box[3])),
        "radius": radius,
        "crop": (crop[0], crop[1], max(16.0, crop[2]), max(16.0, crop[3])),
        "pip_weight": pip_weight,
        "bg_weight": bg_weight,
        "alpha_weight": alpha_weight,
        "border_tone": cur_s.get("border_tone", "auto"),
    }


_ALPHA_F32_LUT = np.arange(256, dtype=np.float32) / 255.0
_INV_ALPHA_F32_LUT = 1.0 - _ALPHA_F32_LUT
_LAST_BGRA_CACHE: dict[str, Any] = {}


class _MaskCache:
    """缓存 2x 超采样抗锯齿圆角遮罩、玻璃高光细边与高斯弥散投影图，避免每帧重绘。"""

    def __init__(self) -> None:
        self._cache: dict[tuple[int, int, int, int], tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        self._shadow_u8_cache: dict[tuple[int, int, int, int], np.ndarray] = {}

    def get(self, w: int, h: int, r: int, border_px: int = 2) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        key = (w, h, min(r, w // 2, h // 2), border_px)
        if key in self._cache:
            return self._cache[key]

        rw, rh, rr, bp = key
        ss = 2
        pad = 28  # 充足外扩以容纳大半径高斯弥散环境投影
        mw, mh = rw + pad * 2, rh + pad * 2

        # 填充遮罩
        fill_hi = Image.new("L", (mw * ss, mh * ss), 0)
        d_fill = ImageDraw.Draw(fill_hi)
        d_fill.rounded_rectangle(
            [pad * ss, pad * ss, (pad + rw) * ss - 1, (pad + rh) * ss - 1],
            radius=rr * ss,
            fill=255,
        )
        fill_mask = np.array(fill_hi.resize((mw, mh), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

        # 降采样 1/4 高斯柔和弥散环境阴影遮罩（视觉完全等价，速度提升 ~12x）
        sw_m = max(8, mw // 4)
        sh_m = max(8, mh // 4)
        sm = cv2.resize(fill_mask, (sw_m, sh_m), interpolation=cv2.INTER_AREA)
        sm = cv2.GaussianBlur(sm, (0, 0), 2.8)
        shadow_mask = cv2.resize(sm, (mw, mh), interpolation=cv2.INTER_LINEAR)

        # 极细玻璃高光边遮罩（Hairline Specular Rim）
        stroke_hi = Image.new("L", (mw * ss, mh * ss), 0)
        if bp > 0:
            d_stroke = ImageDraw.Draw(stroke_hi)
            d_stroke.rounded_rectangle(
                [pad * ss, pad * ss, (pad + rw) * ss - 1, (pad + rh) * ss - 1],
                radius=rr * ss,
                outline=255,
                width=bp * ss,
            )
        stroke_mask = np.array(stroke_hi.resize((mw, mh), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

        if len(self._cache) > 256:
            self._cache.clear()
            self._shadow_u8_cache.clear()
        self._cache[key] = (fill_mask, stroke_mask, shadow_mask)
        self._shadow_u8_cache[key] = np.clip(np.round(shadow_mask * 255.0), 0, 255).astype(np.uint8)
        return fill_mask, stroke_mask, shadow_mask

    def get_u8_shadow(self, w: int, h: int, r: int, border_px: int = 2) -> np.ndarray:
        key = (w, h, min(r, w // 2, h // 2), border_px)
        sh = self._shadow_u8_cache.get(key)
        if sh is None:
            self.get(w, h, r, border_px=border_px)
            sh = self._shadow_u8_cache[key]
        return sh


class _SubtitleRenderer:
    """使用 PIL 渲染高定多模字幕图层（capsule_dark/pill、capsule_light、minimal_low/cinema，支持关键词令牌染色）。"""

    _VALID_STYLES = ("pill", "cinema", "capsule_dark", "capsule_light", "minimal_low")

    def __init__(
        self,
        canvas_w: int,
        canvas_h: int,
        font_path: str = DEFAULT_FONT_PATH,
        style: str = "pill",
        font_size: int | None = None,
        bottom_margin: int | None = None,
        y_offset: int = 0,
        hidden: bool = False,
        accent_words: list[str] | None = None,
        accent_rgb: tuple[int, int, int] = (214, 194, 255),
        card_rgb: tuple[int, int, int] = (248, 248, 250),
        ink_rgb: tuple[int, int, int] = (24, 23, 26),
        accent_scale: float = 1.0,
        auto_numbers: bool = False,
    ) -> None:
        self.canvas_w = canvas_w
        self.canvas_h = canvas_h
        self.is_portrait = canvas_h > canvas_w
        self.style = style if style in self._VALID_STYLES else "capsule_dark"
        self.hidden = bool(hidden)
        self.bottom_margin_override = int(bottom_margin) if bottom_margin is not None else None
        self.y_offset = int(y_offset or 0)
        self.accent_words = [str(w).strip() for w in (accent_words or []) if str(w).strip()]
        self.accent_rgb = accent_rgb
        self.card_rgb = card_rgb
        self.ink_rgb = ink_rgb
        self.accent_scale = float(_clamp(float(accent_scale or 1.0), 1.0, 1.38))
        self.auto_numbers = bool(auto_numbers)
        is_capsule = self.style in ("pill", "capsule_dark", "capsule_light")
        if font_size is not None and int(font_size) >= 18:
            self.font_size = int(_clamp(float(font_size), 22.0, 88.0))
        elif self.is_portrait:
            self.font_size = 44 if is_capsule else 46
        else:
            self.font_size = 41 if is_capsule else 43
        self.accent_font_size = int(round(self.font_size * self.accent_scale))
        if Path(font_path).is_file():
            self.font = ImageFont.truetype(font_path, self.font_size)
            self.accent_font = (
                ImageFont.truetype(font_path, self.accent_font_size)
                if self.accent_font_size > self.font_size
                else self.font
            )
        else:
            self.font = ImageFont.load_default()
            self.accent_font = self.font
        self._last_text: str | None = None
        self._last_patch: tuple[int, int, np.ndarray, np.ndarray] | None = None

    def _base_bottom_margin(self, landscape_default: int = 42) -> int:
        if not self.is_portrait:
            return int(landscape_default)
        # 9:16（约 1920 高）留 310px，3:4（约 1440 高）协调收紧到 210px
        return 310 if self.canvas_h >= 1700 else 210

    def _split_accent_spans(self, line: str) -> list[tuple[str, bool]]:
        if not line:
            return [("", False)]
        # 支持行内 **关键词** 显式强调标记，兼容常规 accent_words 与可选 auto_numbers（数字+单位自动提亮放大）
        if "**" in line:
            raw_parts = re.split(r"(\*\*[^*]+\*\*)", line)
            spans_marked: list[tuple[str, bool]] = []
            for part in raw_parts:
                if not part:
                    continue
                if part.startswith("**") and part.endswith("**") and len(part) > 4:
                    spans_marked.append((part[2:-2], True))
                else:
                    spans_marked.extend(self._split_accent_spans(part))
            return spans_marked

        words = sorted(self.accent_words, key=len, reverse=True)
        num_re = re.compile(r"\d+(?:[.,]\d+)?(?:\s*(?:%|倍|万|亿|元|块|秒|分钟|小时|条|个|帧|fps|x|×|k|m|b))?", re.IGNORECASE)
        if not words and not self.auto_numbers:
            return [(line, False)]
        spans: list[tuple[str, bool]] = []
        i = 0
        n = len(line)
        buf: list[str] = []
        while i < n:
            matched: str | None = None
            for w in words:
                if line[i : i + len(w)].lower() == w.lower():
                    matched = line[i : i + len(w)]
                    break
            if matched is None and self.auto_numbers:
                nm = num_re.match(line, i)
                if nm and nm.group(0):
                    matched = nm.group(0)
            if matched:
                if buf:
                    spans.append(("".join(buf), False))
                    buf = []
                spans.append((matched, True))
                i += len(matched)
            else:
                buf.append(line[i])
                i += 1
        if buf:
            spans.append(("".join(buf), False))
        return spans

    def _measure_styled_lines(self, dd: ImageDraw.ImageDraw, lines: list[str], spacing: int = 10) -> tuple[int, int]:
        max_w = 0.0
        total_h = 0.0
        for idx, line in enumerate(lines):
            lw = 0.0
            lh = float(self.font_size)
            for seg, is_acc in self._split_accent_spans(line):
                if not seg:
                    continue
                fnt = self.accent_font if is_acc else self.font
                sb = dd.textbbox((0, 0), seg, font=fnt)
                lw += max(0.0, float(sb[2] - sb[0]))
                lh = max(lh, float(sb[3] - sb[1]))
            max_w = max(max_w, lw)
            total_h += lh + (spacing if idx < len(lines) - 1 else 0)
        return int(round(max_w)), int(round(total_h))

    def _draw_styled_lines(
        self,
        draw: ImageDraw.ImageDraw,
        lines: list[str],
        center_x: float,
        top_y: float,
        base_fill: tuple[int, int, int, int],
        accent_fill: tuple[int, int, int, int],
        spacing: int = 10,
        stroke_width: int = 0,
        stroke_fill: tuple[int, int, int, int] | None = None,
    ) -> None:
        cur_y = top_y
        for line in lines:
            spans = [(seg, is_acc) for seg, is_acc in self._split_accent_spans(line) if seg]
            line_w = 0.0
            line_h = float(self.font_size)
            span_metrics: list[tuple[str, bool, Any, tuple[int, int, int, int], float]] = []
            for seg, is_acc in spans:
                fnt = self.accent_font if is_acc else self.font
                sb = draw.textbbox((0, 0), seg, font=fnt)
                sw = max(0.0, float(sb[2] - sb[0]))
                sh = float(sb[3] - sb[1])
                line_w += sw
                line_h = max(line_h, sh)
                span_metrics.append((seg, is_acc, fnt, sb, sw))
            cur_x = center_x - line_w / 2.0
            for seg, is_acc, fnt, sb, sw in span_metrics:
                fill = accent_fill if is_acc else base_fill
                # 放大词与常规词底基线对齐，保证整体底部字幕稳态不跳行
                seg_h = float(sb[3] - sb[1])
                y_draw = cur_y + (line_h - seg_h) * 0.72 - sb[1]
                kwargs: dict[str, Any] = {"font": fnt, "fill": fill}
                if stroke_width > 0 and stroke_fill is not None:
                    kwargs["stroke_width"] = stroke_width
                    kwargs["stroke_fill"] = stroke_fill
                draw.text((cur_x - sb[0], y_draw), seg, **kwargs)
                cur_x += sw
            cur_y += line_h + spacing

    def _wrap_text(self, dd: ImageDraw.ImageDraw, text: str) -> str:
        """在竖屏或窄画幅下防止超宽裁切：超过安全宽时智能对半折行（不切断 **强调词** 标记）。"""
        max_w = int(self.canvas_w - (150 if self.is_portrait else 180))
        tw, _ = self._measure_styled_lines(dd, [text])
        if tw <= max_w or len(text) <= 8 or "\n" in text:
            return text
        plain = text.replace("**", "")
        mid = len(text) // 2
        best_pos = mid
        for delta in range(0, min(6, mid)):
            for cand in (mid - delta, mid + delta):
                if 1 <= cand < len(text) - 1 and text[cand] in " ，,、：:；;":
                    # 保证切点左侧 ** 数量为偶数，避免拆断强调标记
                    if text[: cand + 1].count("**") % 2 == 0:
                        best_pos = cand + 1
                        break
            else:
                continue
            break
        if text[:best_pos].count("**") % 2 != 0:
            return plain
        return (text[:best_pos].strip() + "\n" + text[best_pos:].strip()).strip()

    def render_overlay(self, frame: np.ndarray, text: str | None) -> None:
        if not text or self.hidden:
            return

        if text != self._last_text or self._last_patch is None:
            dummy = Image.new("RGBA", (10, 10))
            dd = ImageDraw.Draw(dummy)
            render_text = self._wrap_text(dd, text)
            lines = render_text.split("\n")
            if self.accent_font_size > self.font_size or "**" in render_text:
                tw, th = self._measure_styled_lines(dd, lines, spacing=10)
            elif "\n" in render_text:
                bbox = dd.multiline_textbbox((0, 0), render_text, font=self.font, spacing=10, align="center")
                tw = int(round(bbox[2] - bbox[0]))
                th = int(round(bbox[3] - bbox[1]))
            else:
                bbox = dd.textbbox((0, 0), render_text, font=self.font)
                tw = int(round(bbox[2] - bbox[0]))
                th = int(round(bbox[3] - bbox[1]))
            acc_rgba = (self.accent_rgb[0], self.accent_rgb[1], self.accent_rgb[2], 255)

            if self.style in ("cinema", "minimal_low"):
                pad_x = 48
                pad_y = 26
                bw = tw + pad_x * 2
                bh = th + pad_y * 2
                glow_l = np.zeros((bh, bw), dtype=np.float32)
                glow_alpha = 0.42 if self.style == "minimal_low" else 0.56
                cv2.ellipse(
                    glow_l,
                    (bw // 2, bh // 2 + 4),
                    (max(20, tw // 2 + 24), max(14, th // 2 + 14)),
                    0.0,
                    0.0,
                    360.0,
                    glow_alpha,
                    -1,
                )
                glow_l = cv2.GaussianBlur(glow_l, (0, 0), 14.0)
                mist = Image.fromarray(np.clip(glow_l * 255.0, 0, 255).astype(np.uint8), mode="L")
                img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
                black_bg = Image.new("RGBA", (bw, bh), (6, 7, 10, 255))
                img.paste(black_bg, (0, 0), mask=mist)
                draw = ImageDraw.Draw(img)
                self._draw_styled_lines(
                    draw,
                    lines,
                    center_x=bw / 2.0,
                    top_y=float(pad_y),
                    base_fill=(250, 250, 250, 255),
                    accent_fill=acc_rgba,
                    spacing=10,
                    stroke_width=2,
                    stroke_fill=(8, 9, 12, 220),
                )
                bottom_margin = self._base_bottom_margin(34 if self.style == "minimal_low" else 44)
            elif self.style == "capsule_light":
                pad_x = 30
                pad_y = 15
                sh_pad = 12
                box_w = tw + pad_x * 2
                box_h = th + pad_y * 2
                bw = box_w + sh_pad * 2
                bh = box_h + sh_pad * 2
                sh_mask = Image.new("L", (bw, bh), 0)
                ImageDraw.Draw(sh_mask).rounded_rectangle(
                    [sh_pad, sh_pad + 4, sh_pad + box_w - 1, sh_pad + box_h + 3],
                    radius=18,
                    fill=72,
                )
                sh_arr = cv2.GaussianBlur(np.array(sh_mask, dtype=np.float32), (0, 0), 5.0)
                img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
                img.paste(
                    Image.new("RGBA", (bw, bh), (0, 0, 0, 255)),
                    (0, 0),
                    mask=Image.fromarray(np.clip(sh_arr, 0, 255).astype(np.uint8), mode="L"),
                )
                draw = ImageDraw.Draw(img)
                cr, cg, cb = self.card_rgb
                ir, ig, ib = self.ink_rgb
                draw.rounded_rectangle(
                    [sh_pad, sh_pad, sh_pad + box_w - 1, sh_pad + box_h - 1],
                    radius=18,
                    fill=(cr, cg, cb, 242),
                    outline=(ir, ig, ib, 32),
                    width=1,
                )
                self._draw_styled_lines(
                    draw,
                    lines,
                    center_x=bw / 2.0,
                    top_y=float(sh_pad + pad_y),
                    base_fill=(ir, ig, ib, 255),
                    accent_fill=acc_rgba,
                    spacing=10,
                )
                bottom_margin = self._base_bottom_margin(42)
            else:
                # 精工暗色胶囊（对齐 FredTalk 视觉规格：极净炭黑 #19191C、克制柔和投影、无粗笨边框）
                pad_x = 32
                pad_y = 14
                sh_pad = 14
                box_w = tw + pad_x * 2
                box_h = th + pad_y * 2
                bw = box_w + sh_pad * 2
                bh = box_h + sh_pad * 2
                radius = 16

                sh_mask = Image.new("L", (bw, bh), 0)
                ImageDraw.Draw(sh_mask).rounded_rectangle(
                    [sh_pad, sh_pad + 5, sh_pad + box_w - 1, sh_pad + box_h + 4],
                    radius=radius,
                    fill=84,
                )
                sh_arr = cv2.GaussianBlur(np.array(sh_mask, dtype=np.float32), (0, 0), 7.0)
                img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
                img.paste(
                    Image.new("RGBA", (bw, bh), (0, 0, 0, 255)),
                    (0, 0),
                    mask=Image.fromarray(np.clip(sh_arr, 0, 255).astype(np.uint8), mode="L"),
                )
                draw = ImageDraw.Draw(img)
                draw.rounded_rectangle(
                    [sh_pad, sh_pad, sh_pad + box_w - 1, sh_pad + box_h - 1],
                    radius=radius,
                    fill=(20, 21, 25, 236),
                )
                self._draw_styled_lines(
                    draw,
                    lines,
                    center_x=bw / 2.0,
                    top_y=float(sh_pad + pad_y),
                    base_fill=(252, 252, 254, 255),
                    accent_fill=acc_rgba,
                    spacing=10,
                )
                bottom_margin = self._base_bottom_margin(42)

            rgba = np.array(img, dtype=np.uint8)
            bgr = rgba[:, :, [2, 1, 0]].astype(np.float32)
            alpha = (rgba[:, :, 3:4].astype(np.float32)) / 255.0

            if self.bottom_margin_override is not None:
                bottom_margin = self.bottom_margin_override
            x0 = max(0, (self.canvas_w - bw) // 2)
            y0 = int(_clamp(float(self.canvas_h - bottom_margin - bh + self.y_offset), 0.0, float(max(0, self.canvas_h - bh))))
            self._last_text = text
            self._last_patch = (x0, y0, bgr, alpha)

        x0, y0, bgr, alpha = self._last_patch
        bh, bw = bgr.shape[:2]
        x1 = min(self.canvas_w, x0 + bw)
        y1 = min(self.canvas_h, y0 + bh)
        pw, ph = x1 - x0, y1 - y0
        if pw <= 0 or ph <= 0:
            return

        roi = frame[y0:y1, x0:x1].astype(np.float32)
        blended = roi * (1.0 - alpha[:ph, :pw]) + bgr[:ph, :pw] * alpha[:ph, :pw]
        frame[y0:y1, x0:x1] = np.clip(blended, 0, 255).astype(np.uint8)


def _build_subtitle_renderer(cw: int, ch: int, meta: dict[str, Any], aesthetic: str = "free") -> _SubtitleRenderer:
    """从 meta.subtitle / meta.palette 构建自由配色字幕渲染器（零固定主题绑定）。"""
    sub_cfg = meta.get("subtitle") if isinstance(meta.get("subtitle"), dict) else {}
    raw_palette = meta.get("palette") if isinstance(meta.get("palette"), dict) else {}
    raw_ov = meta.get("theme_overrides") if isinstance(meta.get("theme_overrides"), dict) else {}
    style_contract = meta.get("style_contract") if isinstance(meta.get("style_contract"), dict) else {}
    merged_pal = {**raw_ov, **raw_palette} if (raw_palette or raw_ov) else None

    style = str(
        sub_cfg.get("style")
        or meta.get("subtitle_style")
        or style_contract.get("subtitle_style")
        or "capsule_dark"
    ).strip().lower()

    pol_for_sub = "light" if style == "capsule_light" else "dark"
    tok = _get_theme_tokens(aesthetic, pol_for_sub, merged_pal)
    accent_src = sub_cfg.get("accent_color") or meta.get("subtitle_accent_color") or tok.get("accent")
    card_src = sub_cfg.get("bg_color") or sub_cfg.get("card_color") or tok.get("card")
    ink_src = sub_cfg.get("text_color") or sub_cfg.get("ink_color") or tok.get("ink")
    accent_rgb = _parse_rgb_color(accent_src, (250, 204, 21) if pol_for_sub == "dark" else (37, 99, 235))
    card_rgb = _parse_rgb_color(card_src, (248, 248, 250))
    ink_rgb = _parse_rgb_color(ink_src, (20, 20, 22))

    raw_accent = sub_cfg.get("accent_words")
    if isinstance(raw_accent, str):
        accent_words = [w.strip() for w in raw_accent.split(",") if w.strip()]
    elif isinstance(raw_accent, list):
        accent_words = [str(w).strip() for w in raw_accent if str(w).strip()]
    else:
        accent_words = []

    raw_fs = sub_cfg.get("font_size", meta.get("subtitle_font_size"))
    font_size = int(raw_fs) if raw_fs is not None and str(raw_fs).strip() != "" else None
    raw_bm = sub_cfg.get("bottom_margin", meta.get("subtitle_bottom_margin"))
    bottom_margin = int(raw_bm) if raw_bm is not None and str(raw_bm).strip() != "" else None
    raw_yo = sub_cfg.get("y_offset", meta.get("subtitle_y_offset", 0))
    y_offset = int(raw_yo) if raw_yo is not None and str(raw_yo).strip() != "" else 0
    hidden = bool(sub_cfg.get("hidden", meta.get("subtitle_hidden", False)))
    raw_scale = sub_cfg.get("emphasis_scale", sub_cfg.get("accent_scale", meta.get("subtitle_emphasis_scale", 1.0)))
    accent_scale = float(raw_scale) if raw_scale is not None and str(raw_scale).strip() != "" else 1.0
    auto_numbers = bool(sub_cfg.get("auto_numbers", meta.get("subtitle_auto_numbers", False)))
    raw_font = sub_cfg.get("font_path") or meta.get("subtitle_font_path")
    font_path = str(raw_font) if (raw_font and Path(str(raw_font)).is_file()) else resolve_subtitle_font_path(style)
    return _SubtitleRenderer(
        cw,
        ch,
        font_path=font_path,
        style=style,
        font_size=font_size,
        bottom_margin=bottom_margin,
        y_offset=y_offset,
        hidden=hidden,
        accent_words=accent_words,
        accent_rgb=accent_rgb,
        card_rgb=card_rgb,
        ink_rgb=ink_rgb,
        accent_scale=accent_scale,
        auto_numbers=auto_numbers,
    )


def _find_subtitle(subtitles: list[dict[str, Any]], t: float) -> str | None:
    for item in subtitles:
        if item["start"] <= t <= item["end"]:
            return item["text"]
    return None


def _apply_subtitle_overrides(
    subtitles: list[dict[str, Any]],
    overrides: dict[str, str],
) -> list[dict[str, Any]]:
    if not overrides:
        return subtitles
    result: list[dict[str, Any]] = []
    for idx, item in enumerate(subtitles):
        text = item["text"]
        if str(idx) in overrides:
            text = overrides[str(idx)]
        elif text in overrides:
            text = overrides[text]
        result.append({**item, "text": text})
    return result


def _composite_person(
    canvas: np.ndarray,
    src_frame: np.ndarray,
    state: dict[str, Any],
    mask_cache: _MaskCache,
) -> None:
    ch, cw = canvas.shape[:2]
    sh, sw = src_frame.shape[:2]

    x, y, w, h = state["box"]
    sx, sy, crop_w, crop_h = state["crop"]
    radius = state["radius"]
    pip_w = state["pip_weight"]
    alpha_w = float(state.get("alpha_weight", 1.0))

    if alpha_w <= 0.01:
        return

    # 从源视频裁切
    ix0 = max(0, min(sw - 2, int(round(sx))))
    iy0 = max(0, min(sh - 2, int(round(sy))))
    ix1 = max(ix0 + 2, min(sw, int(round(sx + crop_w))))
    iy1 = max(iy0 + 2, min(sh, int(round(sy + crop_h))))
    crop_img = src_frame[iy0:iy1, ix0:ix1]

    rw = max(2, int(round(w)))
    rh = max(2, int(round(h)))
    interp = cv2.INTER_AREA if (rw < (ix1 - ix0) and rh < (iy1 - iy0)) else cv2.INTER_CUBIC
    person_resized = cv2.resize(crop_img, (rw, rh), interpolation=interp)

    # 纯全屏状态下直接铺在底图之上（调用方随后会补回顶栏）
    if pip_w < 0.02 and radius < 1.5 and abs(x) < 2 and abs(y) < 2 and rw == cw and rh == ch:
        canvas[:] = person_resized
        return

    border_px = 2
    pad = 28
    ri = int(round(radius))
    fill_mask, stroke_mask, shadow_mask = mask_cache.get(rw, rh, ri, border_px=border_px)
    mh, mw = fill_mask.shape

    xi = int(round(x))
    yi = int(round(y))
    px0 = xi - pad
    py0 = yi - pad

    is_fast_opaque = (
        alpha_w >= 0.995
        and xi >= 0
        and yi >= 0
        and xi + rw <= cw
        and yi + rh <= ch
        and rw > ri * 2 + 12
        and rh > ri * 2 + 12
    )
    band = ri + 6
    in_x0, in_y0 = xi + band, yi + band
    in_x1, in_y1 = xi + rw - band, yi + rh - band

    # 先铺高斯柔和弥散环境阴影（稳定不透明快路径跳过被内部画面覆盖的中心百万像素）
    if pip_w > 0.05:
        sx0 = px0
        sy0 = py0 + 14
        dx0_s = max(0, sx0)
        dy0_s = max(0, sy0)
        dx1_s = min(cw, sx0 + mw)
        dy1_s = min(ch, sy0 + mh)
        if dx1_s > dx0_s and dy1_s > dy0_s:
            shadow_u8 = mask_cache.get_u8_shadow(rw, rh, ri, border_px=border_px)
            sh_lut = np.clip(np.round((1.0 - _ALPHA_F32_LUT * (0.34 * pip_w * alpha_w)) * 255.0), 0, 255).astype(np.uint8)

            def _darken_p_shadow(ry0_: int, ry1_: int, rx0_: int, rx1_: int) -> None:
                if ry1_ <= ry0_ or rx1_ <= rx0_:
                    return
                mx0_, my0_ = rx0_ - sx0, ry0_ - sy0
                mx1_, my1_ = rx1_ - sx0, ry1_ - sy0
                sc_1c = cv2.LUT(shadow_u8[my0_:my1_, mx0_:mx1_], sh_lut)
                sc_3c = cv2.cvtColor(sc_1c, cv2.COLOR_GRAY2BGR)
                canvas[ry0_:ry1_, rx0_:rx1_] = cv2.multiply(
                    canvas[ry0_:ry1_, rx0_:rx1_], sc_3c, scale=1.0 / 255.0, dtype=cv2.CV_8U
                )

            if is_fast_opaque and dy0_s < in_y1 and dy1_s > in_y0 and dx0_s < in_x1 and dx1_s > in_x0:
                oy0, oy1 = max(dy0_s, in_y0), min(dy1_s, in_y1)
                ox0, ox1 = max(dx0_s, in_x0), min(dx1_s, in_x1)
                _darken_p_shadow(dy0_s, oy0, dx0_s, dx1_s)
                _darken_p_shadow(oy1, dy1_s, dx0_s, dx1_s)
                _darken_p_shadow(oy0, oy1, dx0_s, ox0)
                _darken_p_shadow(oy0, oy1, ox1, dx1_s)
            else:
                _darken_p_shadow(dy0_s, dy1_s, dx0_s, dx1_s)

    dx0 = max(0, px0)
    dy0 = max(0, py0)
    dx1 = min(cw, px0 + mw)
    dy1 = min(ch, py0 + mh)
    if dx1 <= dx0 or dy1 <= dy0:
        return

    # 极速不透明路径（95%+ 的稳定主讲帧）：内部人像区域零浮点直贴，仅对四边薄带做圆角与玻璃高光边抗锯齿混合
    if is_fast_opaque:
        tone = state.get("border_tone", "auto")
        if tone == "gold":
            border_col = np.array([105.0, 195.0, 238.0], dtype=np.float32)
        else:
            if tone == "auto":
                is_dark_bg = float(np.mean(canvas[dy0 : min(dy1, dy0 + 16), dx0 : min(dx1, dx0 + 32)])) < 110.0
            else:
                is_dark_bg = (tone == "light")
            border_col = np.array([248.0, 248.0, 252.0] if is_dark_bg else [28.0, 30.0, 36.0], dtype=np.float32)

        canvas[in_y0:in_y1, in_x0:in_x1] = person_resized[in_y0 - yi : in_y1 - yi, in_x0 - xi : in_x1 - xi]

        s_weight = 0.32 * pip_w

        def _blend_p_strip(sy0_: int, sy1_: int, sx0_: int, sx1_: int) -> None:
            if sy1_ <= sy0_ or sx1_ <= sx0_:
                return
            lmx0, lmy0 = sx0_ - px0, sy0_ - py0
            lmx1, lmy1 = sx1_ - px0, sy1_ - py0
            af_s = fill_mask[lmy0:lmy1, lmx0:lmx1, None]
            roi_s = canvas[sy0_:sy1_, sx0_:sx1_].astype(np.float32)
            fg_s = np.zeros_like(roi_s)
            fx0, fy0 = max(sx0_, xi), max(sy0_, yi)
            fx1, fy1 = min(sx1_, xi + rw), min(sy1_, yi + rh)
            if fx1 > fx0 and fy1 > fy0:
                fg_s[fy0 - sy0_ : fy1 - sy0_, fx0 - sx0_ : fx1 - sx0_] = person_resized[fy0 - yi : fy1 - yi, fx0 - xi : fx1 - xi]
            out_s = roi_s * (1.0 - af_s) + fg_s * af_s
            if s_weight > 0.005:
                as_s = stroke_mask[lmy0:lmy1, lmx0:lmx1, None] * s_weight
                out_s = out_s * (1.0 - as_s) + border_col * as_s
            canvas[sy0_:sy1_, sx0_:sx1_] = np.clip(out_s, 0, 255).astype(np.uint8)

        _blend_p_strip(dy0, in_y0, dx0, dx1)
        _blend_p_strip(in_y1, dy1, dx0, dx1)
        _blend_p_strip(in_y0, in_y1, dx0, in_x0)
        _blend_p_strip(in_y0, in_y1, in_x1, dx1)
        return

    # 人物图嵌入到 (mh, mw) 缓冲中（过渡/透明帧兜底路径）
    person_padded = np.zeros((mh, mw, 3), dtype=np.float32)
    person_padded[pad : pad + rh, pad : pad + rw] = person_resized.astype(np.float32)

    mx0 = dx0 - px0
    my0 = dy0 - py0
    mx1 = mx0 + (dx1 - dx0)
    my1 = my0 + (dy1 - dy0)

    alpha_f = fill_mask[my0:my1, mx0:mx1, None] * alpha_w
    alpha_s = stroke_mask[my0:my1, mx0:mx1, None] * (0.32 * pip_w * alpha_w)

    roi = canvas[dy0:dy1, dx0:dx1].astype(np.float32)
    fg = person_padded[my0:my1, mx0:mx1]
    out = roi * (1.0 - alpha_f) + fg * alpha_f
    tone = state.get("border_tone", "auto")
    if tone == "gold":
        border_col = np.array([105.0, 195.0, 238.0], dtype=np.float32)
    else:
        if tone == "auto":
            is_dark_bg = float(np.mean(roi)) < 110.0
        else:
            is_dark_bg = (tone == "light")
        border_col = np.array([248.0, 248.0, 252.0] if is_dark_bg else [28.0, 30.0, 36.0], dtype=np.float32)
    out = out * (1.0 - alpha_s) + border_col * alpha_s
    canvas[dy0:dy1, dx0:dx1] = np.clip(out, 0, 255).astype(np.uint8)


def _blur_background(
    src_frame: np.ndarray,
    cw: int,
    ch: int,
    face: dict[str, Any],
) -> np.ndarray:
    """将竖屏原片按 cover 裁切、降采样高斯模糊并提亮为白底协调背景。"""
    sh, sw = src_frame.shape[:2]
    sx, sy, crop_w, crop_h = _cover_crop_rect(sw, sh, cw, ch, face)
    ix0 = max(0, min(sw - 2, int(round(sx))))
    iy0 = max(0, min(sh - 2, int(round(sy))))
    ix1 = max(ix0 + 2, min(sw, int(round(sx + crop_w))))
    iy1 = max(iy0 + 2, min(sh, int(round(sy + crop_h))))
    crop_img = src_frame[iy0:iy1, ix0:ix1]

    small = cv2.resize(crop_img, (max(2, cw // 10), max(2, ch // 10)), interpolation=cv2.INTER_AREA)
    blurred = cv2.GaussianBlur(small, (0, 0), 6)
    bg = cv2.resize(blurred, (cw, ch), interpolation=cv2.INTER_LINEAR)
    return np.clip(bg.astype(np.float32) * 0.72 + 255.0 * 0.28, 0, 255).astype(np.uint8)


def _blend_stage_over_bg(bg_bgr: np.ndarray, gfx_frame: np.ndarray) -> np.ndarray:
    """将透明 BGRA 图形舞台叠在底层实拍/视频画布之上；普通 BGR 帧直接返回副本（ROI + blendLinear + 静态缓存）。"""
    if gfx_frame.ndim == 3 and gfx_frame.shape[2] == 4:
        cached = _LAST_BGRA_CACHE.get("entry")
        if cached is not None and cached[0] is gfx_frame:
            _, rx, ry, rw, rh, fg_roi, w1, w2 = cached
        else:
            a_ch = gfx_frame[:, :, 3]
            nz = cv2.findNonZero(a_ch)
            if nz is None:
                rx = ry = rw = rh = 0
                fg_roi = w1 = w2 = None
            else:
                rx, ry, rw, rh = cv2.boundingRect(nz)
                a_roi = np.ascontiguousarray(a_ch[ry : ry + rh, rx : rx + rw])
                fg_roi = np.ascontiguousarray(gfx_frame[ry : ry + rh, rx : rx + rw, :3])
                w1 = cv2.LUT(a_roi, _ALPHA_F32_LUT)
                w2 = cv2.LUT(a_roi, _INV_ALPHA_F32_LUT)
            _LAST_BGRA_CACHE["entry"] = (gfx_frame, rx, ry, rw, rh, fg_roi, w1, w2)
        out = bg_bgr.copy()
        if rw > 0 and rh > 0 and fg_roi is not None:
            bg_roi = np.ascontiguousarray(out[ry : ry + rh, rx : rx + rw])
            out[ry : ry + rh, rx : rx + rw] = cv2.blendLinear(fg_roi, bg_roi, w1, w2)
        return out
    return gfx_frame.copy()


def _compose_stage_layer(
    gfx_frame: np.ndarray,
    src_frame: np.ndarray,
    state: dict[str, Any],
    face: dict[str, Any],
    topbar_h: int = TOP_BAR_HEIGHT,
    media_track: MediaClipTrack | None = None,
    t: float = 0.0,
    sequential: bool = True,
) -> tuple[np.ndarray, np.ndarray | None]:
    """构建纯净舞台底图（支持 bg_dim 实拍视频底纹透明叠层与竖屏模糊背景）。"""
    ch, cw = gfx_frame.shape[:2]

    if media_track is not None and media_track.is_bg_dim_active(t):
        bg_canvas = np.full((ch, cw, 3), 14, dtype=np.uint8)
        media_track.render_layer(bg_canvas, t, "under_stage", sequential=sequential)
        stage = _blend_stage_over_bg(bg_canvas, gfx_frame)
    elif gfx_frame.ndim == 3 and gfx_frame.shape[2] == 4:
        bg_canvas = np.full((ch, cw, 3), 14, dtype=np.uint8)
        stage = _blend_stage_over_bg(bg_canvas, gfx_frame)
    else:
        stage = gfx_frame.copy()

    bg_w = float(state.get("bg_weight", 0.0))
    if bg_w > 0.01:
        topbar = stage[:topbar_h, :].copy() if topbar_h > 0 else None
        blur_bg = _blur_background(src_frame, cw, ch, face)
        if bg_w >= 0.99:
            stage[:] = blur_bg
        else:
            blended = stage.astype(np.float32) * (1.0 - bg_w) + blur_bg.astype(np.float32) * bg_w
            stage = np.clip(blended, 0, 255).astype(np.uint8)
        if topbar is not None:
            stage[:topbar_h, :] = topbar
        return stage, topbar

    return stage, None


def _extract_full_canvas_person(
    src_frame: np.ndarray,
    state: dict[str, Any],
    face: dict[str, Any],
    cw: int,
    ch: int,
) -> np.ndarray:
    """按当前推镜比例把主讲人画面铺满全画布，供 AR 深度夹层前景合成使用。"""
    sh, sw = src_frame.shape[:2]
    if float(state.get("pip_weight", 0.0)) < 0.05:
        sx, sy, crop_w, crop_h = state["crop"]
    else:
        zoom = float(state.get("zoom", 1.0))
        sx, sy, crop_w, crop_h = _apply_zoom_to_crop(_cover_crop_rect(sw, sh, cw, ch, face), zoom, sw, sh, face)
    ix0 = max(0, min(sw - 2, int(round(sx))))
    iy0 = max(0, min(sh - 2, int(round(sy))))
    ix1 = max(ix0 + 2, min(sw, int(round(sx + crop_w))))
    iy1 = max(iy0 + 2, min(sh, int(round(sy + crop_h))))
    crop_img = src_frame[iy0:iy1, ix0:ix1]
    interp = cv2.INTER_AREA if (cw < (ix1 - ix0) and ch < (iy1 - iy0)) else cv2.INTER_CUBIC
    return cv2.resize(crop_img, (cw, ch), interpolation=interp)


class _CreatorOverlayRenderer:
    """将创作者个人指纹中的 IP 虚拟形象（优先）或圆形头像叠加到安全角落，保持透明通道零黑边。"""

    def __init__(
        self,
        meta: dict[str, Any],
        canvas_w: int,
        canvas_h: int,
        project_dir: Path,
        topbar_h: int = TOP_BAR_HEIGHT,
    ) -> None:
        self.canvas_w = canvas_w
        self.canvas_h = canvas_h
        self.enabled = False
        self._overlay_bgr: np.ndarray | None = None
        self._overlay_alpha: np.ndarray | None = None
        self._pos: tuple[int, int] = (0, 0)

        prof = meta.get("creator_profile")
        if not isinstance(prof, dict) or prof.get("show_ip") is False:
            return
        raw_path = str(prof.get("ip_character_path") or prof.get("avatar_path") or "").strip()
        if not raw_path:
            return
        is_avatar = not bool(str(prof.get("ip_character_path") or "").strip())

        cand = Path(raw_path).expanduser()
        if not cand.is_absolute():
            p_proj = (project_dir / cand).resolve()
            p_root = (ROOT_DIR / cand).resolve()
            cand = p_proj if p_proj.is_file() else p_root
        if not cand.is_file():
            return

        try:
            with Image.open(cand) as im:
                rgba = im.convert("RGBA")
                src_w, src_h = rgba.size
                if src_w < 8 or src_h < 8:
                    return
                is_portrait = canvas_h > canvas_w
                scale_mult = float(prof.get("ip_scale") or 1.0)
                scale_mult = max(0.5, min(2.0, scale_mult))
                if is_avatar:
                    target_size = int(round((112 if is_portrait else 124) * scale_mult))
                    side = min(src_w, src_h)
                    x0 = (src_w - side) // 2
                    y0 = (src_h - side) // 2
                    sq = rgba.crop((x0, y0, x0 + side, y0 + side)).resize(
                        (target_size, target_size), Image.Resampling.LANCZOS
                    )
                    # 圆形头像柔边裁切 + 细白描边
                    mask = Image.new("L", (target_size, target_size), 0)
                    ImageDraw.Draw(mask).ellipse((2, 2, target_size - 3, target_size - 3), fill=255)
                    sq_alpha = sq.getchannel("A")
                    comb_a = Image.fromarray(
                        np.minimum(np.array(sq_alpha, dtype=np.uint8), np.array(mask, dtype=np.uint8))
                    )
                    sq.putalpha(comb_a)
                    ring = Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
                    ImageDraw.Draw(ring).ellipse(
                        (2, 2, target_size - 3, target_size - 3), outline=(255, 255, 255, 220), width=3
                    )
                    rgba_out = Image.alpha_composite(sq, ring)
                else:
                    max_h = int(round((220 if is_portrait else 230) * scale_mult))
                    max_w = int(round((220 if is_portrait else 260) * scale_mult))
                    ratio = min(max_w / src_w, max_h / src_h, 1.25)
                    tw = max(16, int(round(src_w * ratio)))
                    th = max(16, int(round(src_h * ratio)))
                    rgba_out = rgba.resize((tw, th), Image.Resampling.LANCZOS)

                arr = np.array(rgba_out, dtype=np.uint8)
                oh, ow = arr.shape[:2]
                self._overlay_bgr = np.ascontiguousarray(arr[:, :, [2, 1, 0]])
                self._overlay_alpha = (arr[:, :, 3:4].astype(np.float32) / 255.0) * float(
                    prof.get("ip_opacity", 0.96)
                )

                pos_mode = str(prof.get("ip_position") or ("top_right" if is_portrait else "bottom_right")).lower()
                margin_x = 34
                if pos_mode == "top_right":
                    px = canvas_w - ow - margin_x
                    py = max(topbar_h + 24, 96)
                elif pos_mode == "top_left":
                    px = margin_x
                    py = max(topbar_h + 24, 96)
                elif pos_mode == "bottom_left":
                    px = margin_x
                    py = canvas_h - oh - (380 if is_portrait else 132)
                else:  # bottom_right
                    px = canvas_w - ow - margin_x
                    py = canvas_h - oh - (380 if is_portrait else 132)
                self._pos = (max(0, min(canvas_w - ow, px)), max(0, min(canvas_h - oh, py)))
                self.enabled = True
        except Exception:
            self.enabled = False

    def render_overlay(self, canvas: np.ndarray) -> None:
        if not self.enabled or self._overlay_bgr is None or self._overlay_alpha is None:
            return
        px, py = self._pos
        oh, ow = self._overlay_bgr.shape[:2]
        if px + ow > canvas.shape[1] or py + oh > canvas.shape[0]:
            return
        roi = canvas[py : py + oh, px : px + ow]
        a = self._overlay_alpha
        blended = roi.astype(np.float32) * (1.0 - a) + self._overlay_bgr.astype(np.float32) * a
        canvas[py : py + oh, px : px + ow] = np.clip(blended, 0, 255).astype(np.uint8)


def _compose_frame(
    gfx_frame: np.ndarray,
    src_frame: np.ndarray,
    state: dict[str, Any],
    mask_cache: _MaskCache,
    sub_renderer: _SubtitleRenderer,
    sub_text: str | None,
    face: dict[str, Any],
    topbar_h: int = TOP_BAR_HEIGHT,
    media_track: MediaClipTrack | None = None,
    t: float = 0.0,
    sequential: bool = True,
    ar_back_frame: np.ndarray | None = None,
    segmenter: PersonSegmenter | None = None,
    is_over_person: bool = False,
    is_ar_sandwich: bool = False,
    fg_frame: np.ndarray | None = None,
    camera_cues: list[dict[str, Any]] | None = None,
    fps: float = 30.0,
    creator_overlay: _CreatorOverlayRenderer | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """单帧合成公共路径，支持常规舞台、over_person、AR 夹层、media_sandwich 与字幕前全画布焦点急推。"""
    ch, cw = gfx_frame.shape[:2]
    cam_dt = 1.0 / max(1.0, float(fps))

    if is_ar_sandwich:
        person_bg = _extract_full_canvas_person(src_frame, state, face, cw, ch)
        stage_frame = _blend_stage_over_bg(person_bg, ar_back_frame) if ar_back_frame is not None else person_bg.copy()
        seg = segmenter or PersonSegmenter()
        alpha = seg.segment_person_alpha(person_bg, face=face)
        a_2d = np.ascontiguousarray(alpha[:, :, 0], dtype=np.float32)
        stage_frame = cv2.blendLinear(
            np.ascontiguousarray(person_bg),
            np.ascontiguousarray(stage_frame),
            a_2d,
            1.0 - a_2d,
        )
        stage_frame = _blend_stage_over_bg(stage_frame, gfx_frame)
        canvas = stage_frame.copy()
        if media_track is not None and media_track.has_clips():
            media_track.render_layer(canvas, t, "over_stage", sequential=sequential)
            media_track.render_layer(canvas, t, "over_person", sequential=sequential)
        if fg_frame is not None:
            canvas = _blend_stage_over_bg(canvas, fg_frame)
        if camera_cues:
            canvas = apply_virtual_camera(canvas, eval_camera_state(camera_cues, t, dt=cam_dt))
        if creator_overlay is not None:
            creator_overlay.render_overlay(canvas)
        sub_renderer.render_overlay(canvas, sub_text)
        return canvas, stage_frame

    if is_over_person:
        bg_canvas = np.full((ch, cw, 3), 14, dtype=np.uint8)
        if media_track is not None and media_track.is_bg_dim_active(t):
            media_track.render_layer(bg_canvas, t, "under_stage", sequential=sequential)
        canvas = bg_canvas.copy()
        if media_track is not None and media_track.has_clips():
            media_track.render_layer(canvas, t, "over_stage", sequential=sequential)
        _composite_person(canvas, src_frame, state, mask_cache)
        canvas = _blend_stage_over_bg(canvas, gfx_frame)
        stage_frame = _blend_stage_over_bg(bg_canvas, gfx_frame)
        if media_track is not None and media_track.has_clips():
            media_track.render_layer(canvas, t, "over_person", sequential=sequential)
        if fg_frame is not None:
            canvas = _blend_stage_over_bg(canvas, fg_frame)
        if camera_cues:
            canvas = apply_virtual_camera(canvas, eval_camera_state(camera_cues, t, dt=cam_dt))
        if creator_overlay is not None:
            creator_overlay.render_overlay(canvas)
        sub_renderer.render_overlay(canvas, sub_text)
        return canvas, stage_frame

    # 新合成栈：[0] ambient_bg(under_stage) -> [1] stage_bg -> [2] media over_stage
    #         -> [3] person -> [4] media over_person -> [5] stage_fg(透明 .koubo-fg) -> [6] 字幕
    stage_frame, topbar = _compose_stage_layer(
        gfx_frame,
        src_frame,
        state,
        face,
        topbar_h=topbar_h,
        media_track=media_track,
        t=t,
        sequential=sequential,
    )
    canvas = stage_frame.copy()
    if media_track is not None and media_track.has_clips():
        media_track.render_layer(canvas, t, "over_stage", sequential=sequential)
    _composite_person(canvas, src_frame, state, mask_cache)
    if media_track is not None and media_track.has_clips():
        media_track.render_layer(canvas, t, "over_person", sequential=sequential)
    hide_topbar = media_track is not None and media_track.has_full_cover_no_topbar(t)
    if topbar is not None and topbar_h > 0 and not hide_topbar:
        canvas[:topbar_h, :] = topbar
    if fg_frame is not None:
        canvas = _blend_stage_over_bg(canvas, fg_frame)
    if camera_cues:
        canvas = apply_virtual_camera(canvas, eval_camera_state(camera_cues, t, dt=cam_dt))
    if creator_overlay is not None:
        creator_overlay.render_overlay(canvas)
    sub_renderer.render_overlay(canvas, sub_text)
    return canvas, stage_frame


def _estimate_storyboard_duration_from_dict(storyboard: dict[str, Any]) -> float:
    meta = storyboard.get("meta") or {}
    dur = float(meta.get("duration", 0.0) or 0.0)
    for sc in storyboard.get("scenes") or []:
        dur = max(dur, float(sc.get("end", 0.0) or 0.0))
    for mc in storyboard.get("media_clips") or []:
        dur = max(dur, float(mc.get("end", 0.0) or 0.0))
    return max(dur, 1.0)


def _load_project_inputs(
    project_dir: Path,
    *,
    allow_missing_cut_if_no_presenter: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]], Path | None]:
    sb_path = project_dir / "storyboard.json"
    if not sb_path.is_file():
        raise FileNotFoundError(f"找不到分镜文件: {sb_path}")
    storyboard = json.loads(sb_path.read_text(encoding="utf-8"))

    cut_path: Path | None = project_dir / "cut.mp4"
    if not cut_path.is_file():
        meta = storyboard.get("meta") or {}
        person_kfs = storyboard.get("person") or []
        all_hidden = (not person_kfs) or all(
            str(kf.get("mode", "")).strip().lower() == "hidden"
            for kf in person_kfs
            if isinstance(kf, dict)
        )
        is_no_pres = bool(meta.get("no_presenter", False)) or all_hidden
        if allow_missing_cut_if_no_presenter and is_no_pres:
            cut_path = None
        else:
            raise FileNotFoundError(f"找不到预处理视频: {cut_path}，请先执行 prep。")

    sub_path = project_dir / "subtitles.json"
    if sub_path.is_file():
        subtitles = json.loads(sub_path.read_text(encoding="utf-8"))
    elif isinstance(storyboard.get("subtitles"), list):
        subtitles = list(storyboard["subtitles"])
    else:
        subtitles = []
    subtitles = _apply_subtitle_overrides(subtitles, storyboard.get("subtitle_overrides") or {})
    return storyboard, subtitles, cut_path


def export_stills(
    project_dir: str | Path,
    times: list[float],
    use_cache: bool = False,
    *,
    storyboard_override: dict[str, Any] | None = None,
    stills_dir_override: Path | None = None,
) -> list[Path]:
    """渲染指定时间点的合成静帧到 output/stills/，用于快速审片（支持主题覆盖与无出镜夹具）。"""
    proj = Path(project_dir)
    loaded_sb, subtitles, cut_path = _load_project_inputs(proj, allow_missing_cut_if_no_presenter=True)
    storyboard = storyboard_override if storyboard_override is not None else loaded_sb

    meta = storyboard.get("meta") or {}
    cw, ch, _ = resolve_canvas_size(meta)
    fps = int(meta.get("fps", DEFAULT_FPS))
    aesthetic = str(meta.get("aesthetic", "free")).strip().lower()
    topbar_h = int(meta.get("topbar_height", TOP_BAR_HEIGHT) or 0)
    face = load_project_face(proj, storyboard)
    stage_html_path = _resolve_stage_html(proj, storyboard)
    if cut_path is not None and cut_path.is_file():
        ffmpeg_bin, _ = resolve_ffmpeg_binaries()
        info = probe_video(cut_path)
        src_w, src_h = info["width"], info["height"]
        duration = info["duration"]
    else:
        ffmpeg_bin = ""
        src_w, src_h = cw, ch
        duration = _estimate_storyboard_duration_from_dict(storyboard)

    valid_times = [round(_clamp(t, 0.0, max(0.0, duration - 0.04)), 3) for t in times]
    sb_for_person = (
        {**storyboard, "person": [{"t": 0.0, "mode": "hidden"}]}
        if (cut_path is None or bool(meta.get("no_presenter")))
        else storyboard
    )
    timeline = _build_person_timeline(sb_for_person, src_w, src_h, cw, ch, topbar_h=topbar_h, face_override=face)
    mask_cache = _MaskCache()
    sub_renderer = _build_subtitle_renderer(cw, ch, meta, aesthetic)
    creator_overlay = _CreatorOverlayRenderer(meta, cw, ch, proj, topbar_h=topbar_h)
    camera_cues = normalize_camera_track(storyboard)
    media_track = MediaClipTrack(
        proj,
        storyboard,
        duration=duration,
        canvas_w=cw,
        canvas_h=ch,
        fps=fps,
        topbar_h=topbar_h,
        face=face,
        prepare_videos=True,
    )

    stills_dir = stills_dir_override if stills_dir_override is not None else (proj / "output" / "stills")
    stills_dir.mkdir(parents=True, exist_ok=True)

    over_person_iv, ar_sandwich_iv, media_sandwich_iv = collect_overlay_scene_intervals(
        storyboard, include_media_sandwich=True
    )
    ar_back_map = render_ar_depth_pass_frames(
        storyboard,
        valid_times,
        ar_sandwich_iv,
        depth_pass="back",
        stage_html_path=stage_html_path,
        base_dir=proj,
    )
    stage_fg_map = render_stage_fg_frames(
        storyboard,
        valid_times,
        media_sandwich_iv,
        stage_html_path=stage_html_path,
        base_dir=proj,
    )
    segmenter = PersonSegmenter() if ar_sandwich_iv else None

    def _extract_src_frame(t_val: float) -> np.ndarray:
        if cut_path is not None and cut_path.is_file():
            cmd = [
                ffmpeg_bin,
                "-v",
                "error",
                "-ss",
                f"{t_val:.3f}",
                "-i",
                str(cut_path),
                "-frames:v",
                "1",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "bgr24",
                "-",
            ]
            res = subprocess.run(cmd, capture_output=True, check=True)
            expected = src_w * src_h * 3
            if len(res.stdout) < expected:
                raise RuntimeError(f"解码 t={t_val:.3f}s 源帧失败，字节数不足。")
            return np.frombuffer(res.stdout[:expected], dtype=np.uint8).reshape((src_h, src_w, 3))
        return np.zeros((src_h, src_w, 3), dtype=np.uint8)

    src_pool: concurrent.futures.ThreadPoolExecutor | None = None
    src_futs: list[concurrent.futures.Future[np.ndarray]] | None = None
    if cut_path is not None and cut_path.is_file() and valid_times:
        src_pool = concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(valid_times)))
        src_futs = [src_pool.submit(_extract_src_frame, tv) for tv in valid_times]

    gfx_iter = render_graphics_frames(
        storyboard,
        valid_times,
        use_cache=use_cache,
        stage_html_path=stage_html_path,
        transparent_intervals=media_track.bg_dim_intervals() + over_person_iv,
        base_dir=proj,
        ar_front_intervals=ar_sandwich_iv,
        stage_bg_intervals=media_sandwich_iv,
    )
    saved: list[Path] = []
    png_params = [int(cv2.IMWRITE_PNG_COMPRESSION), 1]

    try:
        for idx, (t, gfx_frame) in enumerate(zip(valid_times, gfx_iter)):
            src_frame = src_futs[idx].result() if src_futs is not None else _extract_src_frame(t)

            p_state = _eval_person_state(timeline, t)
            sub_text = _find_subtitle(subtitles, t)
            canvas, _ = _compose_frame(
                gfx_frame,
                src_frame,
                p_state,
                mask_cache,
                sub_renderer,
                sub_text,
                face,
                topbar_h=topbar_h,
                media_track=media_track,
                t=t,
                sequential=False,
                ar_back_frame=ar_back_map.get(round(float(t), 4)),
                segmenter=segmenter,
                is_over_person=_in_intervals(float(t), over_person_iv),
                is_ar_sandwich=_in_intervals(float(t), ar_sandwich_iv),
                fg_frame=stage_fg_map.get(round(float(t), 4)),
                camera_cues=camera_cues,
                fps=fps,
                creator_overlay=creator_overlay,
            )

            out_file = stills_dir / f"still_{idx:02d}_{t:.2f}s.png"
            cv2.imwrite(str(out_file), canvas, png_params)
            saved.append(out_file)
    finally:
        gfx_iter.close()
        media_track.close()
        if src_pool is not None:
            src_pool.shutdown(wait=True)

    return saved


def _rawvideo_decode_cmd(ffmpeg_bin: str, cut_path: Path, fps: int) -> list[str]:
    return [
        ffmpeg_bin,
        "-hide_banner",
        "-v",
        "warning",
        "-i",
        str(cut_path),
        "-vf",
        f"fps={fps}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-",
    ]


_ENCODER_CACHE: dict[str, tuple[str, list[str]]] = {}


def _resolve_h264_encoder(ffmpeg_bin: str, fast: bool = False) -> tuple[str, list[str]]:
    """自动探测本机可用硬件 H.264 编码器（NVENC/QSV/AMF），不可用时优雅回退 libx264。"""
    cache_key = f"{ffmpeg_bin}:{'fast' if fast else 'std'}"
    if cache_key in _ENCODER_CACHE:
        return _ENCODER_CACHE[cache_key]

    candidates = [
        ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "21" if fast else "19"]),
        ("h264_qsv", ["-c:v", "h264_qsv", "-preset", "veryfast" if fast else "fast", "-global_quality", "22" if fast else "20"]),
        ("h264_amf", ["-c:v", "h264_amf", "-quality", "speed" if fast else "balanced", "-qp_i", "20", "-qp_p", "20"]),
    ]
    for name, args in candidates:
        try:
            proc = subprocess.run(
                [
                    ffmpeg_bin,
                    "-hide_banner",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=black:s=320x240:d=0.1",
                    "-pix_fmt",
                    "yuv420p",
                    *args,
                    "-f",
                    "null",
                    "-",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=8,
            )
            if proc.returncode == 0:
                _ENCODER_CACHE[cache_key] = (name, args)
                return name, args
        except Exception:
            continue

    fallback = ("libx264", ["-c:v", "libx264", "-preset", "veryfast" if fast else "fast", "-crf", "20"])
    _ENCODER_CACHE[cache_key] = fallback
    return fallback


def _stage_encode_cmd(
    ffmpeg_bin: str,
    cw: int,
    ch: int,
    fps: int,
    out_path: Path,
    *,
    primary_encoder: str | None = None,
) -> list[str]:
    if primary_encoder in ("h264_qsv", "h264_amf") and (os.cpu_count() or 2) >= 8:
        enc_args = ["-c:v", "libx264", "-preset", "superfast", "-crf", "21"]
    else:
        _, enc_args = _resolve_h264_encoder(ffmpeg_bin, fast=True)
    return [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-v",
        "warning",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{cw}x{ch}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-an",
        *enc_args,
        "-pix_fmt",
        "yuv420p",
        str(out_path),
    ]


def export_clean_stage_video(
    project_dir: str | Path,
    use_cache: bool = True,
) -> Path:
    """单独导出无人物小窗与无字幕的纯净舞台底轨视频 output/assets/stage_clean.mp4。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    proj = Path(project_dir)
    storyboard, _, cut_path = _load_project_inputs(proj)

    meta = storyboard.get("meta") or {}
    cw, ch, _ = resolve_canvas_size(meta)
    fps = int(meta.get("fps", DEFAULT_FPS))
    topbar_h = int(meta.get("topbar_height", TOP_BAR_HEIGHT))
    face = load_project_face(proj, storyboard)
    stage_html_path = _resolve_stage_html(proj, storyboard)

    info = probe_video(cut_path)
    src_w, src_h = info["width"], info["height"]
    duration = info["duration"]
    total_frames = max(1, int(round(duration * fps)))
    times = [i / fps for i in range(total_frames)]
    timeline = _build_person_timeline(storyboard, src_w, src_h, cw, ch, topbar_h=topbar_h, face_override=face)
    media_track = MediaClipTrack(
        proj,
        storyboard,
        duration=duration,
        canvas_w=cw,
        canvas_h=ch,
        fps=fps,
        topbar_h=topbar_h,
        face=face,
        prepare_videos=True,
    )

    assets_dir = proj / "output" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    stage_mp4 = assets_dir / "stage_clean.mp4"
    dec_log = assets_dir / "stage_decode.ffmpeg.log"
    enc_log = assets_dir / "stage_encode.ffmpeg.log"

    dec_cmd = _rawvideo_decode_cmd(ffmpeg_bin, cut_path, fps)
    stage_cmd = _stage_encode_cmd(ffmpeg_bin, cw, ch, fps, stage_mp4)
    frame_bytes = src_w * src_h * 3

    with open(dec_log, "w", encoding="utf-8") as dec_f, open(enc_log, "w", encoding="utf-8") as enc_f:
        dec_proc = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE, stderr=dec_f)
        stage_proc = subprocess.Popen(stage_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=enc_f)
        gfx_iter = None
        try:
            assert dec_proc.stdout is not None
            assert stage_proc.stdin is not None
            gfx_iter = render_graphics_frames(
                storyboard,
                times,
                use_cache=use_cache,
                stage_html_path=stage_html_path,
                transparent_intervals=media_track.bg_dim_intervals(),
                base_dir=proj,
            )
            last_src: np.ndarray | None = None
            for t, gfx_frame in zip(times, gfx_iter):
                raw = dec_proc.stdout.read(frame_bytes)
                if len(raw) == frame_bytes:
                    src_frame = np.frombuffer(raw, dtype=np.uint8).reshape((src_h, src_w, 3))
                    last_src = src_frame
                elif last_src is not None:
                    src_frame = last_src
                else:
                    raise RuntimeError("解码管道未输出任何源视频帧。")

                p_state = _eval_person_state(timeline, t)
                stage_frame, _ = _compose_stage_layer(
                    gfx_frame,
                    src_frame,
                    p_state,
                    face,
                    topbar_h=topbar_h,
                    media_track=media_track,
                    t=t,
                    sequential=True,
                )
                stage_proc.stdin.write(stage_frame.tobytes())
            stage_proc.stdin.close()
        finally:
            if gfx_iter is not None:
                gfx_iter.close()
            media_track.close()
            if dec_proc.stdout:
                dec_proc.stdout.close()
            dec_rc = dec_proc.wait()
            stage_rc = stage_proc.wait()

    if dec_rc != 0:
        raise RuntimeError(f"舞台轨解码失败 ({dec_rc})，日志: {dec_log}")
    if stage_rc != 0:
        raise RuntimeError(f"舞台轨编码失败 ({stage_rc})，日志: {enc_log}")
    return stage_mp4


def _resolve_aac_peak_limit(audio_cfg: dict[str, Any] | None) -> float | None:
    """解析 AAC True-Peak 限幅天花板：未设置默认 0.89（约 -1.0dBTP）；False/0 关闭；合法浮点按指定值。"""
    cfg = audio_cfg if isinstance(audio_cfg, dict) else {}
    raw = cfg.get("aac_peak_limit", None)
    if raw is None:
        return 0.89
    if isinstance(raw, bool):
        return 0.89 if raw else None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        raise ValueError("audio.aac_peak_limit 应在 0.0625 到 1 之间（或 False/0 显式关闭）")
    if val == 0.0:
        return None
    if not 0.0625 <= val <= 1.0:
        raise ValueError("audio.aac_peak_limit 应在 0.0625 到 1 之间")
    return val


def render_final_video(
    project_dir: str | Path,
    use_cache: bool = True,
) -> dict[str, Any]:
    """完整合成 1920x1080 30fps 成片到 output/final.mp4，同步输出混音与纯净舞台轨。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    proj = Path(project_dir)
    storyboard, subtitles, cut_path = _load_project_inputs(proj)

    meta = storyboard.get("meta") or {}
    cw, ch, _ = resolve_canvas_size(meta)
    fps = int(meta.get("fps", DEFAULT_FPS))
    aesthetic = str(meta.get("aesthetic", "free")).strip().lower()
    topbar_h = int(meta.get("topbar_height", TOP_BAR_HEIGHT) or 0)
    face = load_project_face(proj, storyboard)
    stage_html_path = _resolve_stage_html(proj, storyboard)

    info = probe_video(cut_path)
    src_w, src_h = info["width"], info["height"]
    duration = info["duration"]
    total_frames = max(1, int(round(duration * fps)))
    times = [i / fps for i in range(total_frames)]

    # AAC 编码可能重建出高于 PCM 母带的真峰：默认开启 0.89（约 -1.0dBTP）True-Peak 护栏；
    # 显式 False / 0 允许关闭，显式合法浮点数则按指定值生效。
    audio_filters = []
    peak = _resolve_aac_peak_limit(storyboard.get("audio") or {})
    if peak is not None:
        audio_filters = ["-af", f"alimiter=limit={peak}:attack=4:release=50:level=0:latency=1"]

    out_dir = proj / "output"
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = out_dir / "final.mp4"
    stage_mp4 = assets_dir / "stage_clean.mp4"
    mixed_wav = out_dir / "mixed_audio.wav"
    dec_log = out_dir / "decode.ffmpeg.log"
    enc_log = out_dir / "encode.ffmpeg.log"
    stage_log = assets_dir / "stage_encode.ffmpeg.log"

    # 1. 后台立即异步启动混音，与媒体轨准备、Chrome 启动及首块舞台渲染重叠执行
    audio_pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    audio_fut = audio_pool.submit(render_mixed_audio, cut_path, storyboard, mixed_wav, duration=duration, project_dir=proj)
    gfx_iter: Any = None
    try:
        timeline = _build_person_timeline(storyboard, src_w, src_h, cw, ch, topbar_h=topbar_h, face_override=face)
        mask_cache = _MaskCache()
        sub_renderer = _build_subtitle_renderer(cw, ch, meta, aesthetic)
        creator_overlay = _CreatorOverlayRenderer(meta, cw, ch, proj, topbar_h=topbar_h)
        media_track = MediaClipTrack(
            proj,
            storyboard,
            duration=duration,
            canvas_w=cw,
            canvas_h=ch,
            fps=fps,
            topbar_h=topbar_h,
            face=face,
            prepare_videos=True,
        )
        if media_track.has_clips():
            v_cnt = sum(1 for c in media_track.clips if c["actual_kind"] == "video")
            p_cnt = len(media_track.clips) - v_cnt
            print(f"[media] 已加载 {len(media_track.clips)} 段原生 B-roll 媒体轨（真视频 {v_cnt} 段，摄影/截图 {p_cnt} 段）")

        over_person_iv, ar_sandwich_iv, media_sandwich_iv = collect_overlay_scene_intervals(
            storyboard, include_media_sandwich=True
        )
        ar_back_map = render_ar_depth_pass_frames(
            storyboard,
            times,
            ar_sandwich_iv,
            depth_pass="back",
            stage_html_path=stage_html_path,
            base_dir=proj,
        )
        stage_fg_map = render_stage_fg_frames(
            storyboard,
            times,
            media_sandwich_iv,
            stage_html_path=stage_html_path,
            base_dir=proj,
        )
        segmenter = PersonSegmenter() if ar_sandwich_iv else None
        camera_cues = normalize_camera_track(storyboard)
        if camera_cues:
            print(f"[camera] 已启用全画布焦点急推轨道: {len(camera_cues)} 个关键推拉点")

        enc_name, enc_args = _resolve_h264_encoder(ffmpeg_bin, fast=False)
        print(f"[compose] 视频编码器已就绪: {enc_name}")

        # 创建舞台生成器并预拉取第 1 帧（驱动多进程 Chrome 启动与首批渲染与后台混音并行）
        gfx_iter = render_graphics_frames(
            storyboard,
            times,
            use_cache=use_cache,
            stage_html_path=stage_html_path,
            transparent_intervals=media_track.bg_dim_intervals() + over_person_iv,
            base_dir=proj,
            ar_front_intervals=ar_sandwich_iv,
            stage_bg_intervals=media_sandwich_iv,
        )
        first_gfx = next(gfx_iter, None)

        audio_report = audio_fut.result()
        vm = audio_report.get("voice_metrics") or {}
        v_mast = vm.get("mastered") or {}
        print(
            f"[audio] 混音完成: 降噪={vm.get('denoise_mode', 'auto')} "
            f"(底噪p05={v_mast.get('noise_p05_db', '-')}dB, SNR={v_mast.get('snr_db', '-')}dB, ΔSNR={vm.get('snr_gain_db', 0):+.1f}dB)，"
            f"BGM={'开启' if audio_report['bgm_enabled'] else '关闭'}，"
            f"动效 {audio_report['sfx_count']} 处/{audio_report.get('sfx_types_used', 0)} 类 (SFX峰值 {audio_report.get('sfx_peak_level', 0):.3f})，"
            f"总峰值 {audio_report['peak_level']}"
        )

        # 2. 启动解码管道与错峰双路编码管道（成品 final.mp4 + 纯净舞台底轨 stage_clean.mp4）
        dec_cmd = _rawvideo_decode_cmd(ffmpeg_bin, cut_path, fps)
        enc_cmd = [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-v",
            "warning",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{cw}x{ch}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-i",
            str(mixed_wav),
            "-map",
            "0:v",
            "-map",
            "1:a:0",
            *enc_args,
            "-pix_fmt",
            "yuv420p",
            *audio_filters,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(out_mp4),
        ]
        stage_cmd = _stage_encode_cmd(ffmpeg_bin, cw, ch, fps, stage_mp4, primary_encoder=enc_name)

        t0 = time.perf_counter()
        frame_bytes = src_w * src_h * 3
        written_frames = 0
        pipe_buf = 1024 * 1024 * 8

        with (
            open(dec_log, "w", encoding="utf-8") as dec_f,
            open(enc_log, "w", encoding="utf-8") as enc_f,
            open(stage_log, "w", encoding="utf-8") as stg_f,
        ):
            dec_proc = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE, stderr=dec_f, bufsize=pipe_buf)
            enc_proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=enc_f, bufsize=pipe_buf)
            stage_proc = subprocess.Popen(stage_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=stg_f, bufsize=pipe_buf)

            write_q: queue.Queue[tuple[np.ndarray, np.ndarray] | None] = queue.Queue(maxsize=12)
            write_err: list[BaseException] = []

            def _pipe_writer() -> None:
                try:
                    assert stage_proc.stdin is not None
                    assert enc_proc.stdin is not None
                    while True:
                        item = write_q.get()
                        if item is None:
                            break
                        stg_arr, can_arr = item
                        stage_proc.stdin.write(memoryview(np.ascontiguousarray(stg_arr)))
                        enc_proc.stdin.write(memoryview(np.ascontiguousarray(can_arr)))
                except BaseException as exc:
                    write_err.append(exc)
                    # 清空队列防止主线程阻塞在 put()
                    while True:
                        try:
                            if write_q.get_nowait() is None:
                                break
                        except queue.Empty:
                            break

            writer_thread = threading.Thread(target=_pipe_writer, daemon=True)
            writer_thread.start()

            try:
                assert dec_proc.stdout is not None
                assert enc_proc.stdin is not None
                assert stage_proc.stdin is not None

                def _all_gfx():
                    if first_gfx is not None:
                        yield first_gfx
                    for g in gfx_iter:
                        yield g

                last_src_frame: np.ndarray | None = None
                for t, gfx_frame in zip(times, _all_gfx()):
                    if write_err:
                        raise RuntimeError(f"编码管道提前关闭，请查看日志: {enc_log}") from write_err[0]
                    raw = dec_proc.stdout.read(frame_bytes)
                    if len(raw) == frame_bytes:
                        src_frame = np.frombuffer(raw, dtype=np.uint8).reshape((src_h, src_w, 3))
                        last_src_frame = src_frame
                    elif last_src_frame is not None:
                        src_frame = last_src_frame
                    else:
                        raise RuntimeError("解码管道未输出任何源视频帧。")

                    p_state = _eval_person_state(timeline, t)
                    sub_text = _find_subtitle(subtitles, t)
                    canvas, stage_frame = _compose_frame(
                        gfx_frame,
                        src_frame,
                        p_state,
                        mask_cache,
                        sub_renderer,
                        sub_text,
                        face,
                        topbar_h=topbar_h,
                        media_track=media_track,
                        t=t,
                        sequential=True,
                        ar_back_frame=ar_back_map.get(round(float(t), 4)),
                        segmenter=segmenter,
                        is_over_person=_in_intervals(float(t), over_person_iv),
                        is_ar_sandwich=_in_intervals(float(t), ar_sandwich_iv),
                        fg_frame=stage_fg_map.get(round(float(t), 4)),
                        camera_cues=camera_cues,
                        fps=fps,
                        creator_overlay=creator_overlay,
                    )

                    while True:
                        if write_err:
                            raise RuntimeError(f"编码管道提前关闭，请查看日志: {enc_log}") from write_err[0]
                        try:
                            write_q.put((stage_frame, canvas), timeout=0.5)
                            written_frames += 1
                            break
                        except queue.Full:
                            continue

                write_q.put(None)
                writer_thread.join()
                if write_err:
                    raise RuntimeError(f"编码管道提前关闭，请查看日志: {enc_log}") from write_err[0]
                stage_proc.stdin.close()
                enc_proc.stdin.close()
            finally:
                if writer_thread.is_alive():
                    try:
                        write_q.put_nowait(None)
                    except Exception:
                        pass
                    writer_thread.join(timeout=5.0)
                if dec_proc.stdout:
                    dec_proc.stdout.close()
                dec_rc = dec_proc.wait()
                stage_rc = stage_proc.wait()
                enc_rc = enc_proc.wait()
    finally:
        if gfx_iter is not None:
            gfx_iter.close()
        if "media_track" in locals():
            media_track.close()
        audio_pool.shutdown(wait=True)

    if dec_rc != 0:
        raise RuntimeError(f"视频解码进程异常退出 ({dec_rc})，日志: {dec_log}")
    if stage_rc != 0:
        raise RuntimeError(f"舞台轨编码进程异常退出 ({stage_rc})，日志: {stage_log}")
    if enc_rc != 0:
        raise RuntimeError(f"视频编码进程异常退出 ({enc_rc})，日志: {enc_log}")

    elapsed = time.perf_counter() - t0
    out_info = probe_video(out_mp4)
    return {
        "output_path": str(out_mp4),
        "stage_clean_path": str(stage_mp4),
        "stems": audio_report.get("stems") or {},
        "audio_report": audio_report,
        "frames": written_frames,
        "broll_clips_count": len(media_track.clips),
        "elapsed_sec": round(elapsed, 2),
        "probe": out_info,
    }
