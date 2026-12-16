"""全画布虚拟 2D 摄影机（Directed Focus Whip-Zoom）。

作用于“完整画面合成之后、底部字幕叠层之前”，实现头部口播/Screen Studio 风格的
重点焦点急推、链式横移甩镜、速度联动快门动态模糊、外围聚光压暗与停留轻锐化：
- 底部字幕始终稳居画面底部安全区，不随镜头飞出或变形；
- 浮点亚像素仿射采样 + 视窗边界夹紧，杜绝抖动与黑边；
- zoom == 1.0 且无聚光压暗时零拷贝直通，不拖慢普通帧渲染。
"""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np

_DEFAULT_MAX_ZOOM = 1.6
_HARD_MAX_ZOOM = 3.6
_MAX_ZOOM = _HARD_MAX_ZOOM


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def _eval_ease(name: str, u: float) -> float:
    x = _clamp(float(u), 0.0, 1.0)
    k = str(name or "whip").strip().lower()
    if k == "linear":
        return x
    if k == "snap":
        return 1.0 - math.pow(1.0 - x, 6.0)
    if k == "whip":
        return 1.0 - math.pow(1.0 - x, 4.5)
    if k == "out_quint":
        return 1.0 - math.pow(1.0 - x, 5.0)
    if k == "out_quart":
        return 1.0 - math.pow(1.0 - x, 4.0)
    if k == "out_cubic":
        return 1.0 - math.pow(1.0 - x, 3.0)
    if k == "in_cubic":
        return x * x * x
    if k == "inout_expo":
        if x <= 0.0:
            return 0.0
        if x >= 1.0:
            return 1.0
        return math.pow(2.0, 20.0 * x - 10.0) / 2.0 if x < 0.5 else (2.0 - math.pow(2.0, -20.0 * x + 10.0)) / 2.0
    # 默认对称柔顺 S 曲线（inout_cubic）
    return 4.0 * x * x * x if x < 0.5 else 1.0 - math.pow(-2.0 * x + 2.0, 3.0) / 2.0


def _parse_cue(raw: dict[str, Any], idx: int, *, scene_start: float | None = None, scene_end: float | None = None) -> dict[str, Any] | None:
    at_raw = raw.get("at", raw.get("t", raw.get("start")))
    if at_raw is None:
        return None
    try:
        at = float(at_raw)
    except (TypeError, ValueError):
        return None
    allow_extreme_zoom = bool(raw.get("allow_extreme_zoom", False))
    max_zoom = _HARD_MAX_ZOOM if allow_extreme_zoom else _DEFAULT_MAX_ZOOM
    zoom = _clamp(float(raw.get("zoom", 1.85)), 1.0, max_zoom)
    tgt = raw.get("target", raw.get("focus", [0.5, 0.5]))
    if isinstance(tgt, (list, tuple)) and len(tgt) == 2:
        tx = _clamp(float(tgt[0]), 0.0, 1.0)
        ty = _clamp(float(tgt[1]), 0.0, 1.0)
    else:
        tx, ty = 0.5, 0.5
    in_s = max(0.04, float(raw.get("in_ms", 320)) / 1000.0)
    if raw.get("end") is not None and raw.get("hold_ms") is None:
        total_s = max(in_s + 0.08, float(raw["end"]) - at)
        out_s = max(0.0, float(raw.get("out_ms", 0 if raw.get("hard_release") else 340)) / 1000.0)
        hold_s = max(0.05, total_s - in_s - out_s)
    else:
        hold_s = max(0.05, float(raw.get("hold_ms", 950)) / 1000.0)
        out_s = max(0.0, float(raw.get("out_ms", 0 if raw.get("hard_release") else 360)) / 1000.0)

    hard_release = bool(raw.get("hard_release", out_s <= 0.001))
    cut_at_raw = raw.get("cut_at", scene_end)
    cut_at = float(cut_at_raw) if cut_at_raw is not None else None
    t_in_end = at + in_s
    t_hold_end = t_in_end + hold_s
    t_out_end = t_hold_end if hard_release else (t_hold_end + out_s)
    if cut_at is not None and cut_at > at:
        t_out_end = min(t_out_end, cut_at)
        t_hold_end = min(t_hold_end, cut_at)

    # 目标点期望落在屏幕上的比例位置（默认居中偏上一点 0.46，主动避开底部字幕胶囊）
    anchor = raw.get("screen_anchor", [0.50, 0.46])
    if isinstance(anchor, (list, tuple)) and len(anchor) == 2:
        ax = _clamp(float(anchor[0]), 0.20, 0.80)
        ay = _clamp(float(anchor[1]), 0.20, 0.78)
    else:
        ax, ay = 0.50, 0.46

    return {
        "id": str(raw.get("id") or f"cam_{idx + 1:02d}"),
        "at": round(at, 4),
        "in_s": round(in_s, 4),
        "t_in_end": round(t_in_end, 4),
        "t_hold_end": round(t_hold_end, 4),
        "t_out_end": round(t_out_end, 4),
        "zoom": round(zoom, 4),
        "allow_extreme_zoom": allow_extreme_zoom,
        "tx": round(tx, 4),
        "ty": round(ty, 4),
        "ax": round(ax, 4),
        "ay": round(ay, 4),
        "ease_in": str(raw.get("ease_in", raw.get("ease", "whip"))).strip().lower(),
        "ease_out": str(raw.get("ease_out", "inout_cubic")).strip().lower(),
        "motion_blur": _clamp(float(raw.get("motion_blur", 0.36)), 0.0, 1.0),
        "dim_outside": _clamp(float(raw.get("dim_outside", 0.0)), 0.0, 0.65),
        "focus_radius": _clamp(float(raw.get("focus_radius", 0.34)), 0.12, 0.85),
        "hard_release": hard_release,
        "scene_start": scene_start,
        "scene_end": cut_at,
    }


def normalize_camera_track(storyboard: dict[str, Any] | None) -> list[dict[str, Any]]:
    """收集并排序 storyboard 中所有全画布焦点急推关键帧（支持顶级 camera_track 与 scene.focus_zooms）。"""
    if not isinstance(storyboard, dict):
        return []
    out: list[dict[str, Any]] = []
    meta = storyboard.get("meta") if isinstance(storyboard.get("meta"), dict) else {}
    for raw in list(storyboard.get("camera_track") or []) + list(meta.get("camera_track") or []):
        if isinstance(raw, dict):
            parsed = _parse_cue(raw, len(out))
            if parsed is not None:
                out.append(parsed)
    for sc in storyboard.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        fz = sc.get("focus_zooms")
        if not isinstance(fz, list):
            continue
        sc_st = float(sc.get("start", 0.0)) if sc.get("start") is not None else None
        sc_ed = float(sc.get("end", 0.0)) if sc.get("end") is not None else None
        for raw in fz:
            if isinstance(raw, dict):
                parsed = _parse_cue(raw, len(out), scene_start=sc_st, scene_end=sc_ed)
                if parsed is not None:
                    out.append(parsed)
    out.sort(key=lambda c: (c["at"], c["id"]))
    # 同一幕内紧邻或重叠的两个焦点急推自动无缝链式甩镜，避免中途先往 1.0x 回弹再急推的折点
    for i in range(len(out) - 1):
        cur, nxt = out[i], out[i + 1]
        same_cut = (cur["scene_end"] is None) or (nxt["at"] < cur["scene_end"] - 1e-4)
        if same_cut and nxt["at"] < cur["t_out_end"]:
            cur["t_hold_end"] = max(cur["t_hold_end"], nxt["t_in_end"])
            cur["t_out_end"] = max(cur["t_out_end"], cur["t_hold_end"])
            cur["hard_release"] = True
    return out


def _sample_pose(cues: list[dict[str, Any]], t: float) -> tuple[float, float, float, float, float, float, float, float]:
    """顺序递推时刻 t 的虚拟镜头姿态：(zoom, tx, ty, ax, ay, dim, radius, blur_strength)。"""
    zoom = 1.0
    tx, ty = 0.5, 0.5
    ax, ay = 0.5, 0.46
    dim = 0.0
    radius = 0.34
    blur = 0.0

    for c in cues:
        at = c["at"]
        if t < at:
            break
        scene_end = c["scene_end"]
        if scene_end is not None and t >= scene_end - 1e-5:
            zoom, tx, ty, ax, ay, dim, blur = 1.0, 0.5, 0.5, 0.5, 0.46, 0.0, 0.0
            continue
        if t < c["t_in_end"]:
            u = _eval_ease(c["ease_in"], (t - at) / max(1e-4, c["in_s"]))
            # 从全景进入时直接把焦点锚定到目标坐标，保证缩放笔直冲向目标点无弯曲弧线偏移
            from_tx = c["tx"] if zoom <= 1.005 else tx
            from_ty = c["ty"] if zoom <= 1.005 else ty
            from_ax = c["ax"] if zoom <= 1.005 else ax
            from_ay = c["ay"] if zoom <= 1.005 else ay
            zoom = _lerp(zoom, c["zoom"], u)
            tx = _lerp(from_tx, c["tx"], u)
            ty = _lerp(from_ty, c["ty"], u)
            ax = _lerp(from_ax, c["ax"], u)
            ay = _lerp(from_ay, c["ay"], u)
            dim = _lerp(dim, c["dim_outside"], u)
            radius = c["focus_radius"]
            blur = c["motion_blur"]
        elif t < c["t_hold_end"]:
            zoom = c["zoom"]
            tx, ty = c["tx"], c["ty"]
            ax, ay = c["ax"], c["ay"]
            dim = c["dim_outside"]
            radius = c["focus_radius"]
            blur = c["motion_blur"]
        elif t < c["t_out_end"]:
            out_span = max(1e-4, c["t_out_end"] - c["t_hold_end"])
            u = _eval_ease(c["ease_out"], (t - c["t_hold_end"]) / out_span)
            zoom = _lerp(c["zoom"], 1.0, u)
            tx, ty = c["tx"], c["ty"]
            ax, ay = c["ax"], c["ay"]
            dim = _lerp(c["dim_outside"], 0.0, u)
            radius = c["focus_radius"]
            blur = c["motion_blur"] * 0.72
        else:
            zoom, tx, ty, ax, ay, dim, blur = 1.0, 0.5, 0.5, 0.5, 0.46, 0.0, 0.0

    return zoom, tx, ty, ax, ay, dim, radius, blur


def eval_camera_state(cues: list[dict[str, Any]] | None, t: float, dt: float = 1.0 / 30.0) -> dict[str, float]:
    """求值时刻 t 的虚拟摄影机状态与瞬时帧间速度（用于驱动快速推拉时的动态模糊）。"""
    if not cues:
        return {
            "active": 0.0,
            "zoom": 1.0,
            "tx": 0.5,
            "ty": 0.5,
            "ax": 0.5,
            "ay": 0.46,
            "dim_outside": 0.0,
            "focus_radius": 0.34,
            "motion_blur": 0.0,
            "prev_zoom": 1.0,
            "prev_tx": 0.5,
            "prev_ty": 0.5,
            "speed": 0.0,
        }
    z, tx, ty, ax, ay, dim, rad, blur = _sample_pose(cues, float(t))
    pz, ptx, pty, _, _, _, _, _ = _sample_pose(cues, max(0.0, float(t) - dt))
    speed = math.hypot((tx - ptx) * max(1.0, z), (ty - pty) * max(1.0, z)) + abs(z - pz) * 0.85
    active = 1.0 if (z > 1.001 or dim > 0.002) else 0.0
    return {
        "active": active,
        "zoom": z,
        "tx": tx,
        "ty": ty,
        "ax": ax,
        "ay": ay,
        "dim_outside": dim,
        "focus_radius": rad,
        "motion_blur": blur,
        "prev_zoom": pz,
        "prev_tx": ptx,
        "prev_ty": pty,
        "speed": speed,
    }


def _warp_camera_view(
    frame_bgr: np.ndarray,
    zoom: float,
    tx: float,
    ty: float,
    ax: float,
    ay: float,
    *,
    interp: int = cv2.INTER_CUBIC,
) -> tuple[np.ndarray, float, float]:
    ch, cw = frame_bgr.shape[:2]
    z = max(1.0, float(zoom))
    if z <= 1.0005:
        return frame_bgr, tx, ty
    view_w = cw / z
    view_h = ch / z
    # 让目标点 (tx*cw, ty*ch) 尽量落在屏幕期望锚点 (ax*cw, ay*ch)，再夹紧消除任何黑边
    x0 = _clamp(tx * cw - ax * view_w, 0.0, cw - view_w)
    y0 = _clamp(ty * ch - ay * view_h, 0.0, ch - view_h)
    inv_z = 1.0 / z
    mat = np.array([[inv_z, 0.0, x0], [0.0, inv_z, y0]], dtype=np.float32)
    warped = cv2.warpAffine(
        frame_bgr,
        mat,
        (cw, ch),
        flags=interp | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    )
    out_fx = _clamp((tx * cw - x0) / max(1e-3, view_w), 0.0, 1.0)
    out_fy = _clamp((ty * ch - y0) / max(1e-3, view_h), 0.0, 1.0)
    return warped, out_fx, out_fy


def _apply_spotlight_vignette(frame_bgr: np.ndarray, fx: float, fy: float, radius: float, dim: float) -> np.ndarray:
    """在低分辨率网格计算柔滑椭圆聚光遮罩后双线性放大叠加，速度快且零色带。"""
    ch, cw = frame_bgr.shape[:2]
    gw, gh = 160, 90
    xs = np.linspace(0.0, 1.0, gw, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, gh, dtype=np.float32)[:, None]
    rx = max(0.12, float(radius))
    ry = max(0.12, float(radius) * 1.08)
    dist = np.sqrt(((xs - fx) / rx) ** 2 + ((ys - fy) / ry) ** 2)
    t = np.clip((dist - 0.58) / 0.92, 0.0, 1.0)
    smooth = t * t * (3.0 - 2.0 * t)
    gain_small = (1.0 - float(dim) * smooth).astype(np.float32)
    gain = cv2.resize(gain_small, (cw, ch), interpolation=cv2.INTER_LINEAR)
    out = frame_bgr.astype(np.float32) * gain[:, :, None]
    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def apply_virtual_camera(frame_bgr: np.ndarray, state: dict[str, float]) -> np.ndarray:
    """对完整合成帧（字幕前）施加虚拟 2D 摄影机变换、速度联动快门模糊与外围聚光压暗。"""
    if not state or state.get("active", 0.0) <= 0.0:
        return frame_bgr
    z = float(state["zoom"])
    tx, ty = float(state["tx"]), float(state["ty"])
    ax, ay = float(state["ax"]), float(state["ay"])
    blur_k = float(state.get("motion_blur", 0.0))
    speed = float(state.get("speed", 0.0))
    dim = float(state.get("dim_outside", 0.0))
    rad = float(state.get("focus_radius", 0.34))

    # 高速急推/甩镜帧使用 9 抽头平滑沿轨快门混叠（消除重影阶梯），停留定格帧 100% 锐利零模糊
    if blur_k > 0.02 and speed > 0.022:
        pz = float(state.get("prev_zoom", z))
        ptx = float(state.get("prev_tx", tx))
        pty = float(state.get("prev_ty", ty))
        shutter = _clamp(blur_k * 0.80, 0.14, 0.78)
        raw_w = (0.04, 0.06, 0.09, 0.11, 0.13, 0.14, 0.14, 0.15, 0.14)
        n_taps = len(raw_w)
        acc = np.zeros(frame_bgr.shape, dtype=np.float32)
        out_fx, out_fy = ax, ay
        for i, w in enumerate(raw_w):
            frac = (i / (n_taps - 1)) * shutter
            sz = _lerp(z, pz, shutter - frac)
            stx = _lerp(tx, ptx, shutter - frac)
            sty = _lerp(ty, pty, shutter - frac)
            sample, sfx, sfy = _warp_camera_view(frame_bgr, sz, stx, sty, ax, ay, interp=cv2.INTER_LINEAR)
            acc += sample.astype(np.float32) * w
            if i == n_taps - 1:
                out_fx, out_fy = sfx, sfy
        out = np.clip(acc, 0.0, 255.0).astype(np.uint8)
    else:
        out, out_fx, out_fy = _warp_camera_view(frame_bgr, z, tx, ty, ax, ay, interp=cv2.INTER_CUBIC)
        if z >= 1.28:
            # 轻度自适应反锐化掩模，补偿局部放大后的轻微变软
            amt = _clamp((z - 1.25) * 0.20, 0.04, 0.26)
            soft = cv2.GaussianBlur(out, (0, 0), 1.05)
            out = cv2.addWeighted(out, 1.0 + amt, soft, -amt, 0.0)

    if dim > 0.005:
        out = _apply_spotlight_vignette(out, out_fx, out_fy, rad, dim)
    return out
