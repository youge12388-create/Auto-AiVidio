"""剪映专业版原生草稿导出模块（基于 pyJianYingDraft）。"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image
import cv2
import numpy as np

from pyJianYingDraft import (
    AudioMaterial,
    AudioSegment,
    ClipSettings,
    DraftFolder,
    KeyframeProperty,
    MaskType,
    TextBackground,
    TextSegment,
    TextStyle,
    Timerange,
    TrackSpec,
    TrackType,
    VideoMaterial,
    VideoSegment,
)

from .audio import (
    build_sfx_events,
    ensure_default_audio_assets,
    extract_mastered_voice,
    resolve_bgm_plan,
    resolve_pause_windows,
)
from .camera import normalize_camera_track
from .compose import _apply_subtitle_overrides, _resolve_slot_center, _resolve_stage_html, export_clean_stage_video
from .config import (
    ASSETS_AUDIO_V3_DIR,
    DEFAULT_FPS,
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
    TOP_BAR_HEIGHT,
    resolve_canvas_size,
    resolve_ffmpeg_binaries,
    resolve_jianying_draft_dir,
)
from .face import load_project_face
from .graphics import collect_overlay_scene_intervals, render_graphics_frames, render_stage_fg_frames
from .media import _apply_frame_chrome, normalize_media_clips, prepare_broll_video_clip, render_photo_subpixel
from .probe import probe_video

US_PER_SEC = 1_000_000


def _sec_to_us(sec: float) -> int:
    return max(0, int(round(sec * US_PER_SEC)))


def _format_srt_ts(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h = ms_total // 3_600_000
    m = (ms_total % 3_600_000) // 60_000
    s = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _strip_md_emphasis(text: Any) -> str:
    """剥除字幕里的 Markdown 加粗语法星号（**重点词** -> 重点词），保留纯净文本。"""
    return re.sub(r"\*\*", "", str(text or "")).strip()


def _camera_cue_keyframes(cue: dict[str, Any], total_sec: float) -> list[tuple[float, float, float, float]]:
    """把 camera.py 新键名（at/in_s/t_in_end/t_hold_end/t_out_end/tx/ty）或旧键名统一为秒级关键帧。"""
    if not isinstance(cue, dict):
        return []
    has_new_keys = any(k in cue for k in ("at", "in_s", "t_in_end", "t_hold_end", "t_out_end"))
    if has_new_keys:
        t_s = max(0.0, float(cue.get("at", cue.get("start", 0.0))))
        t_e = min(total_sec, float(cue.get("t_out_end", cue.get("end", t_s))))
        in_s = max(0.0, float(cue.get("in_s", 0.28)))
        t_in_end = min(t_e, max(t_s, float(cue.get("t_in_end", t_s + in_s))))
        t_hold_end = min(t_e, max(t_in_end, float(cue.get("t_hold_end", t_e))))
    else:
        t_s = max(0.0, float(cue.get("start", 0.0)))
        t_e = min(total_sec, float(cue.get("end", t_s)))
        span = max(0.0, t_e - t_s)
        in_s = min(max(0.0, float(cue.get("in_s", 0.28))), span * 0.4)
        out_s = min(max(0.0, float(cue.get("out_s", 0.30))), span * 0.4)
        t_in_end = min(t_e, t_s + in_s)
        t_hold_end = max(t_in_end, t_e - out_s)
    if t_e - t_s < 0.15:
        return []
    zoom_v = max(1.0, min(2.4, float(cue.get("zoom", 1.0))))
    if zoom_v <= 1.01:
        return []
    focus = cue.get("focus")
    if isinstance(focus, (list, tuple)) and len(focus) >= 2:
        fx, fy = float(focus[0]), float(focus[1])
    else:
        fx = float(cue.get("tx", cue.get("focus_x", 0.5)))
        fy = float(cue.get("ty", cue.get("focus_y", 0.5)))
    tx = max(-(zoom_v - 1.0), min(zoom_v - 1.0, (0.5 - fx) * (zoom_v - 1.0) * 2.0))
    ty = max(-(zoom_v - 1.0), min(zoom_v - 1.0, (fy - 0.5) * (zoom_v - 1.0) * 2.0))
    raw_points = [
        (t_s, 1.0, 0.0, 0.0),
        (t_in_end, zoom_v, tx, ty),
        (t_hold_end, zoom_v, tx, ty),
        (t_e, 1.0, 0.0, 0.0),
    ]
    if t_hold_end >= t_e - 1e-4 and t_in_end < t_e - 0.002:
        # 硬切释放/在停稳点直接切幕：保留到切点前一刻的放大，再瞬时回到 1.0，
        # 避免剪映把“放大 -> 1.0”线性插值成整段缓慢拉远。
        raw_points = [
            (t_s, 1.0, 0.0, 0.0),
            (t_in_end, zoom_v, tx, ty),
            (max(t_in_end, t_e - 0.001), zoom_v, tx, ty),
            (t_e, 1.0, 0.0, 0.0),
        ]
    by_time: dict[float, tuple[float, float, float, float]] = {}
    for k_t, k_sc, k_x, k_y in raw_points:
        by_time[round(k_t, 4)] = (k_t, k_sc, k_x, k_y)
    return [by_time[k] for k in sorted(by_time)]


def _write_srt(subtitles: list[dict[str, Any]], srt_path: Path) -> None:
    lines: list[str] = []
    for idx, item in enumerate(subtitles, start=1):
        lines.append(str(idx))
        lines.append(f"{_format_srt_ts(float(item['start']))} --> {_format_srt_ts(float(item['end']))}")
        lines.append(_strip_md_emphasis(item.get("text", "")))
        lines.append("")
    srt_path.write_text("\n".join(lines), encoding="utf-8")


def _export_scene_card_pngs(
    storyboard: dict[str, Any],
    cards_dir: Path,
    stage_html_path: Path | None = None,
    base_dir: Path | None = None,
) -> list[Path]:
    """为每个图文场景导出代表帧 PNG 静态备用资产。"""
    import cv2

    scenes = storyboard.get("scenes") or []
    if not scenes:
        return []
    cards_dir.mkdir(parents=True, exist_ok=True)
    times = [round((float(sc["start"]) + float(sc["end"])) * 0.5, 3) for sc in scenes]
    saved: list[Path] = []
    gfx_iter = render_graphics_frames(
        storyboard,
        times,
        use_cache=False,
        stage_html_path=stage_html_path,
        base_dir=base_dir,
    )
    try:
        for idx, (sc, frame) in enumerate(zip(scenes, gfx_iter)):
            raw_lbl = str(sc.get("renderer") or sc.get("scene") or sc.get("id") or sc.get("template") or "scene").strip()
            safe_lbl = "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in raw_lbl)[:40] or "scene"
            out_png = cards_dir / f"scene_{idx:02d}_{safe_lbl}.png"
            cv2.imwrite(str(out_png), frame)
            saved.append(out_png)
    finally:
        gfx_iter.close()
    return saved


def _fit_display_size(src_w: int, src_h: int, canvas_w: int, canvas_h: int) -> tuple[float, float]:
    """计算剪映默认适应画布缩放下的显示宽高（像素）。"""
    src_ar = src_w / max(1, src_h)
    canvas_ar = canvas_w / max(1, canvas_h)
    if src_ar < canvas_ar:
        fit_h = float(canvas_h)
        fit_w = fit_h * src_ar
    else:
        fit_w = float(canvas_w)
        fit_h = fit_w / src_ar
    return fit_w, fit_h


def _probe_media_duration_sec(path: Path) -> float:
    """用 ffprobe 探测任意音视频/图片素材时长（秒）。"""
    if not path.is_file():
        return 0.0
    try:
        _, ffprobe_bin = resolve_ffmpeg_binaries()
        res = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        data = json.loads(res.stdout or "{}")
        dur = float((data.get("format") or {}).get("duration") or 0.0)
        if dur > 0:
            return dur
        for stream in data.get("streams") or []:
            try:
                dur = max(dur, float(stream.get("duration") or 0.0))
            except (TypeError, ValueError):
                continue
        return dur
    except Exception:
        return 0.0


def _create_placeholder_stage_video(
    out_path: Path,
    canvas_w: int,
    canvas_h: int,
    fps: int,
    duration: float,
) -> Path:
    """纯配音项目缺少 cut.mp4/stage_clean.mp4 时，生成同规格深色占位舞台视频，保证草稿可正常导出。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.2, float(duration or 0.0))
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x101216:s={int(canvas_w)}x{int(canvas_h)}:d={dur:.3f}:r={int(max(1, fps))}",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            str(out_path),
        ],
        check=True,
    )
    return out_path


def _build_box_keyframe_schedule(
    clip: dict[str, Any],
    mat_w: int,
    mat_h: int,
    cw: int,
    ch: int,
    src_dur_us: int,
) -> list[tuple[int, float, float, float]]:
    """把 box_keys 转成剪映线性关键帧时间表：补齐前一点保持帧，hold/step 用保持后瞬时跳变。"""
    bkeys = clip.get("keys") or []
    if len(bkeys) <= 1:
        return []
    fit_w, fit_h = _fit_display_size(mat_w, mat_h, cw, ch)
    clip_start = float(clip.get("start", 0.0))
    is_contain = clip.get("fit") == "contain"

    def _values(bk: dict[str, Any]) -> tuple[float, float, float]:
        kx0, ky0, kx1, ky1 = [float(v) for v in bk["box"]]
        kw, kh = max(4.0, kx1 - kx0), max(4.0, ky1 - ky0)
        if is_contain:
            k_sc = min(kw / max(1.0, fit_w), kh / max(1.0, fit_h))
        else:
            k_sc = max(kw / max(1.0, fit_w), kh / max(1.0, fit_h))
        k_tx = ((kx0 + kw * 0.5) - cw * 0.5) / (cw * 0.5)
        k_ty = (ch * 0.5 - (ky0 + kh * 0.5)) / (ch * 0.5)
        return k_tx, k_ty, k_sc

    def _times(bk: dict[str, Any], is_base: bool) -> tuple[int, int]:
        rel_t = max(0.0, float(bk.get("t", clip_start)) - clip_start)
        start_us = max(0, min(src_dur_us, _sec_to_us(rel_t)))
        dur_ms = float(bk.get("dur_ms") or 0.0)
        if is_base or dur_ms <= 1e-6:
            end_us = start_us
        else:
            end_us = max(start_us, min(src_dur_us, start_us + _sec_to_us(dur_ms / 1000.0)))
        return start_us, end_us

    schedule: dict[int, tuple[float, float, float]] = {}

    def _put(t_us: int, vals: tuple[float, float, float]) -> None:
        tt = max(0, min(int(src_dur_us), int(t_us)))
        schedule[tt] = vals

    v0 = _values(bkeys[0])
    s0, _ = _times(bkeys[0], True)
    _put(s0, v0)
    prev_v = v0
    prev_us = s0
    for bk in bkeys[1:]:
        cur_v = _values(bk)
        start_us, end_us = _times(bk, False)
        ease = str(bk.get("ease") or "inout_cubic").strip().lower()
        # 前一点保持关键帧：把上一段结果固定在本次变位起点之前，避免剪映在整段空档线性慢漂移
        if start_us > prev_us:
            _put(start_us, prev_v)
        if ease in ("hold", "step"):
            if end_us > start_us:
                # 保持到终点前 1ms，再瞬时跳到目标值
                hold_us = max(start_us, end_us - 1000)
                _put(hold_us, prev_v)
                _put(end_us, cur_v)
            else:
                if start_us > prev_us:
                    _put(max(prev_us, start_us - 1), prev_v)
                _put(start_us, cur_v)
        else:
            if end_us > start_us:
                _put(start_us, prev_v)
                _put(end_us, cur_v)
            else:
                _put(start_us, cur_v)
        prev_v = cur_v
        prev_us = max(prev_us, end_us)
    return [(t_us, schedule[t_us][0], schedule[t_us][1], schedule[t_us][2]) for t_us in sorted(schedule)]


def _bgra_frames_are_dynamic(frames: list[np.ndarray]) -> bool:
    """比较首/中/末透明叠层帧差，判断 .koubo-fg 前景是否真实在动。"""
    valid = [
        f for f in frames
        if isinstance(f, np.ndarray) and f.ndim == 3 and f.shape[2] == 4 and int(f[:, :, 3].max()) >= 4
    ]
    if len(valid) < 2:
        return False
    base = valid[0]
    for f in valid[1:]:
        if f.shape != base.shape:
            return True
        mask = (base[:, :, 3] > 8) | (f[:, :, 3] > 8)
        if not bool(mask.any()):
            continue
        diff = cv2.absdiff(base[:, :, :3], f[:, :, :3]).max(axis=2)
        changed_ratio = float(np.mean((diff > 12) & mask))
        mean_abs = float(np.mean(diff[mask]))
        if changed_ratio >= 0.002 or mean_abs >= 0.8:
            return True
    return False


def _encode_transparent_mov(frames: list[np.ndarray], out_path: Path, fps: int) -> Path:
    """将透明 BGRA 帧序列编码为带 Alpha 通道的 ProRes 4444 MOV，兼容 pyJianYingDraft VideoMaterial。"""
    if not frames:
        raise ValueError("透明前景帧序列为空")
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    bgra_frames = [
        np.ascontiguousarray(f if f.shape[2] == 4 else cv2.cvtColor(f, cv2.COLOR_BGR2BGRA), dtype=np.uint8)
        for f in frames
    ]
    h, w = bgra_frames[0].shape[:2]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgra",
        "-s",
        f"{w}x{h}",
        "-r",
        str(int(max(1, fps))),
        "-i",
        "-",
        "-an",
        "-c:v",
        "prores_ks",
        "-profile:v",
        "4444",
        "-pix_fmt",
        "yuva444p10le",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    err = b""
    try:
        assert proc.stdin is not None
        for fr in bgra_frames:
            proc.stdin.write(fr.tobytes())
        proc.stdin.close()
        err = proc.stderr.read() if proc.stderr is not None else b""
        rc = proc.wait()
    except Exception:
        proc.kill()
        raise
    finally:
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None and not proc.stderr.closed:
            proc.stderr.close()
    if rc != 0:
        raise RuntimeError(f"透明前景视频编码失败 ({rc}): {err.decode('utf-8', errors='ignore')[:300]}")
    return out_path


def _build_person_segments(
    storyboard: dict[str, Any],
    total_us: int,
) -> list[dict[str, Any]]:
    """根据 person 关键帧切分人物轨道区间（跳过 hidden 段与 no_presenter 纯配音模式）。"""
    if bool((storyboard.get("meta") or {}).get("no_presenter")):
        return []
    raw_kfs = storyboard.get("person") or [{"t": 0.0, "mode": "full"}]
    kfs = sorted(raw_kfs, key=lambda x: float(x.get("t", 0.0)))

    points: list[dict[str, Any]] = []
    prev_mode = "full"
    prev_slot: Any = "bottom-left"
    prev_shape = "circle"
    prev_size = 300.0

    for item in kfs:
        start_us = _sec_to_us(float(item.get("t", 0.0)))
        if start_us >= total_us:
            continue
        mode = item.get("mode") or ("pip" if any(k in item for k in ("slot", "shape", "size")) else prev_mode)
        slot = item.get("slot", prev_slot)
        shape = item.get("shape", prev_shape)
        size = float(item.get("size", prev_size))
        entry = {
            **item,
            "start_us": start_us,
            "mode": mode,
            "slot": slot,
            "shape": shape,
            "size": size,
        }
        if points and start_us <= points[-1]["start_us"]:
            points[-1] = entry
        else:
            points.append(entry)
        prev_mode = mode
        if mode == "pip":
            prev_slot = slot
            prev_shape = shape
            prev_size = size

    if not points:
        points = [{"start_us": 0, "mode": "full", "slot": "bottom-left", "shape": "circle", "size": 300.0}]
    points[0]["start_us"] = 0

    segments: list[dict[str, Any]] = []
    for idx, pt in enumerate(points):
        end_us = points[idx + 1]["start_us"] if idx + 1 < len(points) else total_us
        if pt.get("mode") == "hidden":
            continue
        if end_us - pt["start_us"] >= 40_000:
            segments.append({**pt, "end_us": end_us})
    return segments


def _make_person_clip_and_mask(
    seg_info: dict[str, Any],
    src_w: int,
    src_h: int,
    cw: int,
    ch: int,
    face: dict[str, Any],
    topbar_h: int = TOP_BAR_HEIGHT,
) -> tuple[ClipSettings, dict[str, Any] | None]:
    """计算剪映人像片段的 ClipSettings 与圆形/矩形蒙版参数（支持 Punch Zoom 微推镜）。"""
    fit_w, fit_h = _fit_display_size(src_w, src_h, cw, ch)
    face_cx = float(face.get("cx", 0.5))
    face_cy = float(face.get("cy", 0.4))
    face_size = float(face.get("size", 0.55))
    zoom = max(1.0, min(1.5, float(seg_info.get("zoom", 1.0))))

    is_portrait = ch > cw
    if seg_info["mode"] == "full":
        if seg_info.get("layout") == "card":
            if is_portrait:
                default_h = min(float(ch - topbar_h - 420), float(cw * 0.84) * (src_h / max(1, src_w)))
                target_h = float(seg_info.get("height", max(520.0, default_h)))
                target_w = min(float(cw - 96), target_h * (src_w / max(1, src_h)))
                target_h = target_w * (src_h / max(1, src_w))
                box_x = float(seg_info.get("x", (cw - target_w) / 2.0))
                box_y = float(seg_info.get("y", topbar_h + 72.0))
            else:
                target_h = float(seg_info.get("height", 790.0))
                target_w = target_h * (src_w / max(1, src_h))
                align = seg_info.get("align", "left")
                if align == "center":
                    box_x = (cw - target_w) / 2.0
                elif align == "right":
                    box_x = float(cw) - target_w - float(seg_info.get("margin_x", 130.0))
                else:
                    box_x = float(seg_info.get("x", 130.0))
                box_y = float(seg_info.get("y", 118.0))
            scale = (target_h / fit_h) * zoom
            cx = box_x + target_w / 2.0
            cy = box_y + target_h / 2.0
            tx = (cx - cw / 2.0) / (cw / 2.0)
            ty = (ch / 2.0 - cy) / (ch / 2.0)
            mask_cfg = {
                "type": MaskType.矩形,
                "center_x": 0.0,
                "center_y": 0.0,
                "size": min(1.0, 1.0 / zoom),
                "rect_width": min(1.0, 1.0 / zoom),
                "round_corner": 10.0,
            }
            return ClipSettings(scale_x=scale, scale_y=scale, transform_x=tx, transform_y=ty), mask_cfg

        if (src_w / max(1, src_h)) < (cw / max(1, ch)) * 0.9:
            if seg_info.get("bg", "blur") == "stage":
                pad_v = float(seg_info.get("pad_v", 24.0))
                target_h = float(ch - topbar_h - pad_v * 2)
                scale = (target_h / fit_h) * zoom
                target_cy = topbar_h + pad_v + target_h / 2.0
                ty = (ch / 2.0 - target_cy) / (ch / 2.0)
                mask_cfg = {
                    "type": MaskType.矩形,
                    "center_x": 0.0,
                    "center_y": 0.0,
                    "size": min(1.0, 1.0 / zoom),
                    "rect_width": min(1.0, 1.0 / zoom),
                    "round_corner": 8.0,
                }
                return ClipSettings(scale_x=scale, scale_y=scale, transform_x=0.0, transform_y=ty), mask_cfg
            target_h = float(ch - topbar_h)
            scale = (target_h / fit_h) * zoom
            target_cy = (topbar_h + ch) / 2.0
            ty = (ch / 2.0 - target_cy) / (ch / 2.0)
            mask_cfg = (
                {
                    "type": MaskType.矩形,
                    "center_x": 0.0,
                    "center_y": 0.0,
                    "size": min(1.0, 1.0 / zoom),
                    "rect_width": min(1.0, 1.0 / zoom),
                    "round_corner": 0.0,
                }
                if zoom > 1.005
                else None
            )
            return ClipSettings(scale_x=scale, scale_y=scale, transform_x=0.0, transform_y=ty), mask_cfg
        return ClipSettings(scale_x=zoom, scale_y=zoom), None

    if seg_info["mode"] == "panel":
        if is_portrait:
            w = float(seg_info.get("width", 280.0))
            h = min(410.0, w * (src_h / max(1, src_w)))
            x = float(seg_info.get("x", 48.0))
            y = float(seg_info.get("y", max(float(topbar_h + 28), 110.0)))
        else:
            w = float(seg_info.get("width", 356.0))
            h = min(float(ch - topbar_h - 180), w * (src_h / max(1, src_w)))
            x = float(seg_info.get("x", 60.0))
            y = float(seg_info.get("y", max(float(topbar_h + 24), 96.0)))
        cx = x + w / 2.0
        cy = y + h / 2.0
        scale = (w / max(1.0, fit_w)) * zoom
        ch_s = min(float(src_h), float(src_w) * (h / max(1.0, w)))
        sy = max(0.0, min(float(src_h) - ch_s, (face_cy + 0.04) * src_h - ch_s * 0.5))
        crop_cy_frac = (sy + ch_s * 0.5) / max(1, src_h)
        crop_dy_canvas = (0.5 - crop_cy_frac) * fit_h * scale
        slot_tx = (cx - cw / 2.0) / (cw / 2.0)
        slot_ty = (ch / 2.0 - cy) / (ch / 2.0)
        ty = slot_ty - crop_dy_canvas / (ch / 2.0)
        mask_cfg = {
            "type": MaskType.矩形,
            "center_x": 0.0,
            "center_y": (0.5 - crop_cy_frac) * src_h,
            "size": min(0.99, h / max(1.0, fit_h * scale)),
            "rect_width": min(0.98, 0.98 / zoom),
            "round_corner": 12.0,
        }
        return ClipSettings(scale_x=scale, scale_y=scale, transform_x=slot_tx, transform_y=ty), mask_cfg

    slot_cx, slot_cy = _resolve_slot_center(seg_info["slot"], cw, ch)
    shape = seg_info.get("shape", "circle")
    target_px = float(seg_info.get("size", 300.0))

    if shape == "rounded":
        mask_size = min(0.95, max(0.2, (face_size * 1.12) / zoom))
        scale = (target_px * 1.25) / max(1.0, mask_size * fit_h)
        mask_cfg = {
            "type": MaskType.矩形,
            "center_x": (face_cx - 0.5) * src_w,
            "center_y": (0.5 - face_cy) * src_h,
            "size": mask_size,
            "rect_width": (mask_size * src_h * 0.8) / max(1, src_w),
            "round_corner": 18.0,
        }
    else:
        mask_size = min(0.95, max(0.2, face_size / zoom))
        scale = target_px / max(1.0, mask_size * fit_h)
        mask_cfg = {
            "type": MaskType.圆形,
            "center_x": (face_cx - 0.5) * src_w,
            "center_y": (0.5 - face_cy) * src_h,
            "size": mask_size,
        }

    mask_dx_canvas = (face_cx - 0.5) * fit_w * scale
    mask_dy_canvas = (0.5 - face_cy) * fit_h * scale
    slot_tx = (slot_cx - cw / 2.0) / (cw / 2.0)
    slot_ty = (ch / 2.0 - slot_cy) / (ch / 2.0)
    tx = slot_tx - mask_dx_canvas / (cw / 2.0)
    ty = slot_ty - mask_dy_canvas / (ch / 2.0)

    return ClipSettings(scale_x=scale, scale_y=scale, transform_x=tx, transform_y=ty), mask_cfg


def _make_broll_clip_and_mask(
    clip: dict[str, Any],
    mat_w: int,
    mat_h: int,
    cw: int,
    ch: int,
) -> tuple[ClipSettings, dict[str, Any] | None, float]:
    """计算剪映独立 B-roll 片段的 ClipSettings、圆角蒙版与基准缩放比（使用自适应求解后的 box）。"""
    if clip.get("box_xyxy") and len(clip["box_xyxy"]) == 4:
        x0, y0, x1, y1 = [float(v) for v in clip["box_xyxy"]]
        bx, by, bw, bh = x0, y0, max(4.0, x1 - x0), max(4.0, y1 - y0)
    else:
        bx, by, bw, bh = [float(v) for v in clip["box"]]
    fit_w, fit_h = _fit_display_size(mat_w, mat_h, cw, ch)
    if clip.get("fit") == "contain":
        base_scale = min(bw / max(1.0, fit_w), bh / max(1.0, fit_h))
    else:
        base_scale = max(bw / max(1.0, fit_w), bh / max(1.0, fit_h))

    cx = bx + bw * 0.5
    cy = by + bh * 0.5
    tx = (cx - cw * 0.5) / (cw * 0.5)
    ty = (ch * 0.5 - cy) / (ch * 0.5)
    alpha = 1.0 - float(clip.get("dim", 0.0)) * 0.4 if clip["layout"] in ("bg_dim", "ambient_bg") else 1.0

    need_mask = (bw < cw - 2) or (bh < ch - 2) or (int(clip.get("radius", 0)) > 1)
    mask_cfg: dict[str, Any] | None = None
    if need_mask:
        disp_w = max(1.0, fit_w * base_scale)
        disp_h = max(1.0, fit_h * base_scale)
        rect_w = max(0.05, min(1.0, bw / disp_w))
        rect_h = max(0.05, min(1.0, bh / disp_h))
        r_px = int(clip.get("radius", 0))
        round_corner = round(min(40.0, (r_px / max(1.0, min(bw, bh) * 0.5)) * 100.0), 1) if r_px > 0 else 0.0
        mask_cfg = {
            "type": MaskType.矩形,
            "center_x": 0.0,
            "center_y": 0.0,
            "size": rect_h,
            "rect_width": rect_w,
            "round_corner": round_corner,
        }

    return ClipSettings(alpha=alpha, scale_x=base_scale, scale_y=base_scale, transform_x=tx, transform_y=ty), mask_cfg, base_scale


def _ensure_jianying_compatible_image(
    src_path: Path,
    cache_dir: Path,
    clip: dict[str, Any] | None = None,
) -> Path:
    """确保静态 B-roll 图片格式与扩展名匹配，并在带画框样式时预烘焙画框 PNG 供剪映高保真还原。"""
    if clip is not None and not clip.get("preserve_alpha"):
        fs = str(clip.get("frame", "none")).strip().lower()
        if fs not in ("none", "auto", "glass"):
            bx, by, bw, bh = [int(round(v)) for v in clip["box"]]
            ix0, iy0, ix1, iy1 = [int(round(v)) for v in (clip.get("inner_xyxy") or [bx, by, bx + bw, by + bh])]
            in_w = max(16, ix1 - ix0)
            in_h = max(16, iy1 - iy0)
            inner_rel = (max(0, ix0 - bx), max(0, iy0 - by), in_w, in_h)
            cache_dir.mkdir(parents=True, exist_ok=True)
            sig_src = f"{src_path.resolve()}|{src_path.stat().st_mtime_ns}|{fs}|{bw}x{bh}|{inner_rel}|{clip.get('window_title','')}|{clip.get('status_badge','')}"
            digest = hashlib.sha1(sig_src.encode("utf-8")).hexdigest()[:10]
            out_framed = cache_dir / f"{src_path.stem}_{fs}_{digest}_framed.png"
            if not out_framed.is_file():
                with Image.open(src_path) as im:
                    pil_rgb = im.convert("RGB")
                    cp = clip.get("crop_pct") or (0.0, 0.0, 0.0, 0.0)
                    if any(float(v) > 0.001 for v in cp):
                        pw, ph = pil_rgb.size
                        ct, cb, cl, cr = [max(0.0, min(0.4, float(v))) for v in cp]
                        pil_rgb = pil_rgb.crop(
                            (int(round(pw * cl)), int(round(ph * ct)), int(round(pw * (1.0 - cr))), int(round(ph * (1.0 - cb))))
                        )
                body_bgr = render_photo_subpixel(
                    pil_rgb,
                    in_w,
                    in_h,
                    elapsed_sec=0.0,
                    rate_per_sec=0.0,
                    focus=clip.get("kb_focus", (0.5, 0.45)),
                    fit=str(clip.get("fit", "cover")),
                )
                framed_bgr = _apply_frame_chrome(body_bgr, max(16, bw), max(16, bh), inner_rel, clip)
                cv2.imwrite(str(out_framed), framed_bgr)
            return out_framed

    ext = src_path.suffix.lower()
    with Image.open(src_path) as im:
        fmt = (im.format or "").upper()
        if (fmt == "JPEG" and ext in (".jpg", ".jpeg")) or (fmt == "PNG" and ext == ".png"):
            return src_path
        cache_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha1(str(src_path.resolve()).encode("utf-8")).hexdigest()[:8]
        out_png = cache_dir / f"{src_path.stem}_{digest}_jy.png"
        if not out_png.is_file() or out_png.stat().st_mtime < src_path.stat().st_mtime:
            im.convert("RGBA" if im.mode in ("RGBA", "LA") else "RGB").save(out_png, format="PNG")
        return out_png


def _append_broll_layer_tracks(
    script: Any,
    layer_clips: list[dict[str, Any]],
    track_base_name: str,
    broll_cache_dir: Path,
    broll_mats: dict[str, VideoMaterial],
    cw: int,
    ch: int,
    fps: int,
    total_us: int,
) -> int:
    """将指定 z_layer 的 B-roll 片段写入剪映独立视频轨（自动双轨避让重叠）。"""
    if not layer_clips:
        return 0

    tracks: list[tuple[Any, int]] = []  # [(track_ref, last_end_us)]
    added = 0

    for clip in sorted(layer_clips, key=lambda c: c["start"]):
        src_path: Path = clip["src_path"]
        if not src_path.is_file():
            continue

        st_us = _sec_to_us(float(clip["start"]))
        ed_us = min(total_us, _sec_to_us(float(clip["end"])))
        dur_us = ed_us - st_us
        if dur_us < 40_000:
            continue

        if clip["actual_kind"] == "video":
            mat_path = prepare_broll_video_clip(clip, broll_cache_dir, fps=fps)
        else:
            mat_path = _ensure_jianying_compatible_image(src_path, broll_cache_dir, clip=clip)

        key = str(mat_path.resolve())
        if key not in broll_mats:
            broll_mats[key] = VideoMaterial(str(mat_path), material_name=mat_path.name)
        mat = broll_mats[key]

        src_dur_us = min(dur_us, mat.duration) if mat.material_type == "video" else dur_us
        if src_dur_us < 40_000:
            continue

        clip_cfg, mask_cfg, base_scale = _make_broll_clip_and_mask(clip, mat.width, mat.height, cw, ch)
        vseg = VideoSegment(
            mat,
            Timerange(st_us, src_dur_us),
            source_timerange=Timerange(0, src_dur_us),
            volume=0.0,
            clip_settings=clip_cfg,
        )
        if mask_cfg is not None:
            vseg.add_mask(
                mask_cfg["type"],
                center_x=mask_cfg["center_x"],
                center_y=mask_cfg["center_y"],
                size=mask_cfg["size"],
                rect_width=mask_cfg["rect_width"],
                round_corner=mask_cfg["round_corner"],
            )

        # 静图还原微推镜关键帧
        if mat.material_type == "photo" and float(clip.get("ken_burns_rate", 0.0)) > 0.0005:
            end_scale = base_scale * (1.0 + float(clip["ken_burns_rate"]) * (src_dur_us / US_PER_SEC))
            vseg.add_keyframe(KeyframeProperty.uniform_scale, 0, base_scale)
            vseg.add_keyframe(KeyframeProperty.uniform_scale, src_dur_us, end_scale)

        # 若存在 box_keys 画框变位，写入剪映位置与缩放关键帧
        bkeys = clip.get("keys") or []
        if len(bkeys) > 1:
            for t_off_us, k_tx, k_ty, k_sc in _build_box_keyframe_schedule(
                clip, mat.width, mat.height, cw, ch, src_dur_us
            ):
                vseg.add_keyframe(KeyframeProperty.position_x, t_off_us, k_tx)
                vseg.add_keyframe(KeyframeProperty.position_y, t_off_us, k_ty)
                if mat.material_type != "photo" or float(clip.get("ken_burns_rate", 0.0)) <= 0.0005:
                    vseg.add_keyframe(KeyframeProperty.uniform_scale, t_off_us, k_sc)

        # 淡入淡出关键帧（透明度）
        fi_us = _sec_to_us(float(clip.get("fade_in", 0.0)))
        fo_us = _sec_to_us(float(clip.get("fade_out", 0.0)))
        base_alpha = clip_cfg.alpha
        if (fi_us >= 30_000 or fo_us >= 30_000) and (fi_us + fo_us < src_dur_us - 40_000):
            if fi_us >= 30_000:
                vseg.add_keyframe(KeyframeProperty.alpha, 0, 0.0)
                vseg.add_keyframe(KeyframeProperty.alpha, fi_us, base_alpha)
            if fo_us >= 30_000:
                vseg.add_keyframe(KeyframeProperty.alpha, max(fi_us, src_dur_us - fo_us), base_alpha)
                vseg.add_keyframe(KeyframeProperty.alpha, src_dur_us, 0.0)

        # 选择无时间重叠的轨道，必要时自动增开避让轨
        picked_idx: int | None = None
        for idx_t, (t_ref, last_e) in enumerate(tracks):
            if st_us >= last_e:
                picked_idx = idx_t
                break
        if picked_idx is None:
            suffix = "" if not tracks else f"_{len(tracks) + 1}"
            new_ref = script.append_track(TrackSpec(TrackType.video, name=f"{track_base_name}{suffix}", mute=True))
            tracks.append((new_ref, st_us + src_dur_us))
            target_track = new_ref
        else:
            target_track = tracks[picked_idx][0]
            tracks[picked_idx] = (target_track, st_us + src_dur_us)

        script.add_segment(vseg, target_track)
        added += 1

    return added


def export_jianying_draft(
    project_dir: str | Path,
    draft_name: str | None = None,
    copy_to_jianying: bool = True,
    prefer_stems: bool = True,
) -> dict[str, Any]:
    """生成剪映专业版可二次编辑多轨草稿（优先挂载精修三路 Stems，回退动态轨池；支持纯配音无 cut.mp4）。"""
    proj = Path(project_dir).resolve()
    sb_path = proj / "storyboard.json"
    cut_path = proj / "cut.mp4"
    sub_path = proj / "subtitles.json"
    if not sb_path.is_file():
        raise FileNotFoundError(f"找不到分镜文件: {sb_path}")

    storyboard = json.loads(sb_path.read_text(encoding="utf-8"))
    raw_subs = json.loads(sub_path.read_text(encoding="utf-8")) if sub_path.is_file() else []
    subtitles = _apply_subtitle_overrides(raw_subs, storyboard.get("subtitle_overrides") or {})

    meta = storyboard.get("meta") or {}
    cw, ch, is_portrait = resolve_canvas_size(meta)
    fps = int(meta.get("fps", DEFAULT_FPS))
    topbar_h = int(meta.get("topbar_height", TOP_BAR_HEIGHT))
    face = load_project_face(proj, storyboard)
    stage_html_path = _resolve_stage_html(proj, storyboard)

    out_dir = proj / "output"
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    stems_dir = out_dir / "stems"
    stem_paths = {
        "voice": stems_dir / "voice.wav",
        "bgm": stems_dir / "bgm.wav",
        "sfx": stems_dir / "sfx.wav",
    }
    stems_complete = all(p.is_file() and p.stat().st_size > 44 for p in stem_paths.values())
    use_stems = bool(prefer_stems and stems_complete)

    cut_exists = cut_path.is_file()
    cut_info = probe_video(cut_path) if cut_exists else None
    src_w = int(cut_info["width"]) if cut_info else cw
    src_h = int(cut_info["height"]) if cut_info else ch
    is_no_presenter = bool(meta.get("no_presenter")) or (not cut_exists)

    voice_wav = assets_dir / "voice_mastered.wav"
    active_voice_path: Path | None = None
    if use_stems:
        active_voice_path = stem_paths["voice"]
    elif is_no_presenter:
        for cand in (voice_wav, stem_paths["voice"], proj / "voice_master.wav", out_dir / "mixed_audio.wav"):
            if cand.is_file() and cand.stat().st_size > 44:
                active_voice_path = cand
                break
        if active_voice_path is None and cut_exists:
            extract_mastered_voice(
                cut_path,
                out_voice_wav=voice_wav,
                duration=float(cut_info["duration"]),
                audio_cfg=storyboard.get("audio") or {},
            )
            active_voice_path = voice_wav
        if active_voice_path is None:
            raise FileNotFoundError(
                f"找不到预处理视频 {cut_path}，且项目缺少可用配音音轨"
                "（voice_master.wav / output/stems/voice.wav / output/mixed_audio.wav）"
            )
    else:
        if not voice_wav.is_file():
            extract_mastered_voice(
                cut_path,
                out_voice_wav=voice_wav,
                duration=float(cut_info["duration"]),
                audio_cfg=storyboard.get("audio") or {},
            )
        active_voice_path = voice_wav

    stage_mp4 = assets_dir / "stage_clean.mp4"
    if not stage_mp4.is_file():
        if cut_exists:
            print(f"[draft] 未检测到纯净舞台轨，先生成: {stage_mp4}")
            export_clean_stage_video(proj, use_cache=True)
        else:
            stage_dur = _probe_media_duration_sec(active_voice_path)
            if stage_dur <= 0:
                stage_dur = max(
                    float(meta.get("duration", 0.0) or 0.0),
                    max(
                        (float(sc.get("end", 0.0) or 0.0) for sc in storyboard.get("scenes") or [] if isinstance(sc, dict)),
                        default=0.0,
                    ),
                    1.0,
                )
            print(f"[draft] 纯配音项目无 cut.mp4，生成同规格占位舞台轨: {stage_mp4}")
            _create_placeholder_stage_video(stage_mp4, cw, ch, fps, stage_dur)

    try:
        card_pngs = _export_scene_card_pngs(
            storyboard, assets_dir / "cards", stage_html_path=stage_html_path, base_dir=proj
        )
    except Exception as exc:
        print(f"[draft] 场景卡片素材导出失败，草稿继续生成: {exc}")
        card_pngs = []
    srt_path = out_dir / "subtitles.srt"
    _write_srt(subtitles, srt_path)

    resolved_name = draft_name or f"koubo_{proj.name}"
    local_draft_root = out_dir / "jianying_draft"
    local_draft_root.mkdir(parents=True, exist_ok=True)

    stage_mat = VideoMaterial(str(stage_mp4), material_name="stage_clean.mp4")
    person_mat = (
        VideoMaterial(str(cut_path), material_name="cut.mp4")
        if (cut_exists and not bool(meta.get("no_presenter")))
        else None
    )
    voice_mat = AudioMaterial(str(active_voice_path), material_name=active_voice_path.name)
    duration_candidates = [stage_mat.duration, voice_mat.duration]
    if person_mat is not None:
        duration_candidates.append(person_mat.duration)
    total_us = min(d for d in duration_candidates if d > 0)
    total_sec = total_us / US_PER_SEC

    bgm_plan: list[dict[str, Any]] = []
    sfx_events: list[dict[str, Any]] = []
    pause_windows: list[tuple[float, float]] = []
    if not use_stems:
        pause_windows = resolve_pause_windows(proj)
        bgm_plan = resolve_bgm_plan(
            storyboard,
            total_sec,
            audio_dir=ASSETS_AUDIO_V3_DIR,
            pause_windows=pause_windows,
        )
        sfx_events = build_sfx_events(
            storyboard,
            total_sec,
            audio_dir=ASSETS_AUDIO_V3_DIR,
            project_dir=proj,
            pause_windows=pause_windows,
        )

    folder = DraftFolder(str(local_draft_root))
    script = folder.create_draft(
        resolved_name,
        cw,
        ch,
        fps=fps,
        maintrack_adsorb=False,
        allow_replace=True,
    )

    # 1. 视频轨（自底向上严格对齐 compose.py 四层合成栈）：
    #    [B-roll底纹原片轨(可选)] -> 舞台与动态卡片轨 -> [B-roll侧栏媒体轨(可选)] -> 口播人像主轨 -> [B-roll前景媒体轨(可选)]
    media_clips = normalize_media_clips(
        proj,
        storyboard,
        duration=total_sec,
        canvas_w=cw,
        canvas_h=ch,
        topbar_h=topbar_h,
        face=face,
    )
    broll_cache_dir = assets_dir / "broll_clips"
    broll_mats: dict[str, VideoMaterial] = {}
    broll_added = 0

    under_clips = [c for c in media_clips if c["z_layer"] == "under_stage"]
    over_stage_clips = [c for c in media_clips if c["z_layer"] == "over_stage"]
    over_person_clips = [c for c in media_clips if c["z_layer"] == "over_person"]

    if under_clips:
        broll_added += _append_broll_layer_tracks(
            script, under_clips, "B-roll底纹原片轨", broll_cache_dir, broll_mats, cw, ch, fps, total_us
        )

    t_stage = script.append_track(TrackSpec(TrackType.video, name="舞台与动态卡片轨", mute=True))
    stage_seg = VideoSegment(
        stage_mat,
        Timerange(0, total_us),
        source_timerange=Timerange(0, total_us),
        volume=0.0,
    )
    camera_cues = normalize_camera_track(storyboard)
    for cue in camera_cues:
        for k_t, k_sc, k_x, k_y in _camera_cue_keyframes(cue, total_sec):
            k_us = max(0, min(total_us, _sec_to_us(k_t)))
            stage_seg.add_keyframe(KeyframeProperty.uniform_scale, k_us, round(k_sc, 4))
            stage_seg.add_keyframe(KeyframeProperty.position_x, k_us, round(k_x, 4))
            stage_seg.add_keyframe(KeyframeProperty.position_y, k_us, round(k_y, 4))
    script.add_segment(stage_seg, t_stage)

    if over_stage_clips:
        broll_added += _append_broll_layer_tracks(
            script, over_stage_clips, "B-roll侧栏媒体轨", broll_cache_dir, broll_mats, cw, ch, fps, total_us
        )

    over_person_iv, _ar_sandwich_iv, media_sandwich_iv = collect_overlay_scene_intervals(
        storyboard, include_media_sandwich=True
    )

    person_segs: list[dict[str, Any]] = []
    t_person = None
    if person_mat is not None:
        t_person = script.append_track(TrackSpec(TrackType.video, name="口播人像主轨", mute=True))
        person_segs = _build_person_segments(storyboard, total_us)
        for pseg in person_segs:
            st_us = pseg["start_us"]
            dur_us = pseg["end_us"] - st_us
            clip_cfg, mask_cfg = _make_person_clip_and_mask(pseg, src_w, src_h, cw, ch, face, topbar_h=topbar_h)
            vseg = VideoSegment(
                person_mat,
                Timerange(st_us, dur_us),
                source_timerange=Timerange(st_us, dur_us),
                volume=0.0,
                clip_settings=clip_cfg,
            )
            if mask_cfg is not None:
                kw: dict[str, Any] = {
                    "center_x": mask_cfg["center_x"],
                    "center_y": mask_cfg["center_y"],
                    "size": mask_cfg["size"],
                }
                if mask_cfg["type"] == MaskType.矩形:
                    kw["rect_width"] = mask_cfg["rect_width"]
                    kw["round_corner"] = mask_cfg["round_corner"]
                vseg.add_mask(mask_cfg["type"], **kw)
            script.add_segment(vseg, t_person)

    if over_person_clips:
        broll_added += _append_broll_layer_tracks(
            script, over_person_clips, "B-roll前景媒体轨", broll_cache_dir, broll_mats, cw, ch, fps, total_us
        )

    # 1.4 over_person 图形叠加轨：必须在口播人像主轨之后追加（剪映后加轨道在上方，绝不反压到人像背后）
    over_person_scene_added = 0
    if over_person_iv:
        ov_dir = assets_dir / "over_person_fg"
        ov_dir.mkdir(parents=True, exist_ok=True)
        valid_ov: list[tuple[float, float, float]] = []
        ov_times: list[float] = []
        for s_iv, e_iv in over_person_iv:
            st_c = max(0.0, float(s_iv))
            ed_c = min(total_sec, float(e_iv))
            if ed_c - st_c < 0.1:
                continue
            rep_t = round(min(ed_c - 0.05, max(st_c + 0.02, st_c + min(1.0, (ed_c - st_c) * 0.5))), 4)
            valid_ov.append((st_c, ed_c, rep_t))
            ov_times.append(rep_t)
        if valid_ov:
            t_over_scene = script.append_track(TrackSpec(TrackType.video, name="over_person 图形叠加轨", mute=True))
            ov_map: dict[float, np.ndarray] = {}
            try:
                ov_iter = render_graphics_frames(
                    storyboard,
                    ov_times,
                    use_cache=False,
                    stage_html_path=stage_html_path,
                    transparent_intervals=over_person_iv,
                    base_dir=proj,
                )
                try:
                    ov_map = {round(float(t), 4): fr for t, fr in zip(ov_times, ov_iter)}
                finally:
                    ov_iter.close()
            except Exception as exc:
                print(f"[draft] over_person 图形叠层渲染跳过: {exc}")
            last_ov_end_us = 0
            for idx_ov, (st_c, ed_c, rep_t) in enumerate(valid_ov, start=1):
                bgra = ov_map.get(round(float(rep_t), 4))
                if bgra is None or bgra.ndim != 3 or bgra.shape[2] != 4:
                    continue
                if int(bgra[:, :, 3].max()) < 4:
                    continue
                ov_png = ov_dir / f"over_person_{idx_ov:02d}_{rep_t:.2f}s.png"
                cv2.imwrite(str(ov_png), bgra)
                st_us = max(last_ov_end_us, _sec_to_us(st_c))
                ed_us = min(total_us, _sec_to_us(ed_c))
                dur_us = ed_us - st_us
                if dur_us < 40_000:
                    continue
                ov_mat = VideoMaterial(str(ov_png), material_name=ov_png.name)
                ov_seg = VideoSegment(
                    ov_mat,
                    Timerange(st_us, dur_us),
                    source_timerange=Timerange(0, dur_us),
                    volume=0.0,
                )
                script.add_segment(ov_seg, t_over_scene)
                last_ov_end_us = ed_us
                over_person_scene_added += 1

    # 1.5 前景透明排版轨（media_sandwich）：静态前景保留单 PNG，动态 .koubo-fg 自动导出带 Alpha 视频
    stage_fg_added = 0
    stage_fg_dynamic = 0
    if media_sandwich_iv:
        fg_dir = assets_dir / "stage_fg"
        fg_dir.mkdir(parents=True, exist_ok=True)
        valid_ivs: list[dict[str, Any]] = []
        sample_times: list[float] = []
        for idx_fg, (s_iv, e_iv) in enumerate(media_sandwich_iv, start=1):
            st_c = max(0.0, float(s_iv))
            ed_c = min(total_sec, float(e_iv))
            if ed_c - st_c < 0.1:
                continue
            rep_t = round(min(ed_c - 0.08, st_c + min(1.4, (ed_c - st_c) * 0.55)), 4)
            first_t = round(min(ed_c - 0.02, st_c + 0.04), 4)
            mid_t = round(st_c + (ed_c - st_c) * 0.5, 4)
            last_t = round(max(st_c + 0.02, ed_c - 0.04), 4)
            info = {
                "idx": idx_fg,
                "st": st_c,
                "ed": ed_c,
                "rep": rep_t,
                "samples": [first_t, mid_t, last_t, rep_t],
            }
            valid_ivs.append(info)
            sample_times.extend(info["samples"])
        if valid_ivs:
            uniq_times = sorted({round(float(t), 4) for t in sample_times})
            fg_map = render_stage_fg_frames(
                storyboard,
                uniq_times,
                media_sandwich_iv,
                stage_html_path=stage_html_path,
                base_dir=proj,
            )
            dynamic_ivs: list[dict[str, Any]] = []
            for info in valid_ivs:
                rep_bgra = fg_map.get(round(float(info["rep"]), 4))
                sample_bgra = [
                    fg_map.get(round(float(t_info), 4))
                    for t_info in info["samples"][:3]
                ]
                info["is_dynamic"] = bool(
                    (info["ed"] - info["st"]) >= 0.8
                    and _bgra_frames_are_dynamic([f for f in sample_bgra if isinstance(f, np.ndarray)])
                )
                if info["is_dynamic"]:
                    dynamic_ivs.append(info)
                info["static_bgra"] = rep_bgra if isinstance(rep_bgra, np.ndarray) else None

            dyn_frames_map: dict[float, np.ndarray] = {}
            if dynamic_ivs:
                fg_fps = max(8, min(12, int(meta.get("fps", 12) or 12)))
                dyn_times: list[float] = []
                for info in dynamic_ivs:
                    n_frames = max(2, int(np.ceil((info["ed"] - info["st"]) * fg_fps)))
                    ts = [round(info["st"] + i / float(fg_fps), 4) for i in range(n_frames)]
                    ts = [t_v for t_v in ts if t_v <= info["ed"] - 0.002]
                    if len(ts) < 2:
                        ts = [round(info["st"], 4), round(max(info["st"], info["ed"] - 0.02), 4)]
                    info["frame_times"] = ts
                    dyn_times.extend(ts)
                if dyn_times:
                    dyn_times = sorted({round(float(t), 4) for t in dyn_times})
                    dyn_frames_map = render_stage_fg_frames(
                        storyboard,
                        dyn_times,
                        media_sandwich_iv,
                        stage_html_path=stage_html_path,
                        base_dir=proj,
                    )

            seg_plan: list[dict[str, Any]] = []
            for info in valid_ivs:
                st_c, ed_c = info["st"], info["ed"]
                mat_path: Path | None = None
                is_video = False
                if info.get("is_dynamic"):
                    frames_seq = [
                        dyn_frames_map.get(round(float(t_v), 4))
                        for t_v in info.get("frame_times") or []
                    ]
                    frames_seq = [f for f in frames_seq if isinstance(f, np.ndarray)]
                    if len(frames_seq) >= 2:
                        fg_mov = fg_dir / f"fg_{info['idx']:02d}_{st_c:.2f}s_anim.mov"
                        try:
                            _encode_transparent_mov(frames_seq, fg_mov, max(8, min(12, int(meta.get("fps", 12) or 12))))
                            mat_path = fg_mov
                            is_video = True
                            stage_fg_dynamic += 1
                        except Exception as exc:
                            print(f"[draft] 动态前景视频导出失败，回退静图: {exc}")
                if mat_path is None:
                    bgra = info.get("static_bgra")
                    if bgra is None or bgra.ndim != 3 or bgra.shape[2] != 4:
                        continue
                    if int(bgra[:, :, 3].max()) < 4:
                        continue
                    fg_png = fg_dir / f"fg_{info['idx']:02d}_{info['rep']:.2f}s.png"
                    cv2.imwrite(str(fg_png), bgra)
                    mat_path = fg_png
                    is_video = False
                seg_plan.append({
                    "st": st_c,
                    "ed": ed_c,
                    "path": mat_path,
                    "is_video": is_video,
                })

            t_fg = None
            last_fg_end_us = 0
            for sp in sorted(seg_plan, key=lambda x: x["st"]):
                st_us = max(last_fg_end_us, _sec_to_us(sp["st"]))
                ed_us = min(total_us, _sec_to_us(sp["ed"]))
                dur_us = ed_us - st_us
                if dur_us < 40_000:
                    continue
                if t_fg is None:
                    t_fg = script.append_track(TrackSpec(TrackType.video, name="前景排版叠层轨", mute=True))
                fg_mat = VideoMaterial(str(sp["path"]), material_name=sp["path"].name)
                src_dur_us = min(dur_us, fg_mat.duration) if fg_mat.material_type == "video" else dur_us
                if src_dur_us < 40_000:
                    continue
                fg_seg = VideoSegment(
                    fg_mat,
                    Timerange(st_us, src_dur_us),
                    source_timerange=Timerange(0, src_dur_us),
                    volume=0.0,
                )
                script.add_segment(fg_seg, t_fg)
                last_fg_end_us = st_us + src_dur_us
                stage_fg_added += 1

    # 2. 文本字幕轨
    t_text = script.append_track(TrackSpec(TrackType.text, name="可编辑字幕轨"))
    clean_subs = sorted(subtitles, key=lambda x: float(x["start"]))
    last_sub_end_us = 0
    sub_count = 0
    for idx, item in enumerate(clean_subs):
        s_us = max(last_sub_end_us, _sec_to_us(float(item["start"])))
        e_us = min(total_us, _sec_to_us(float(item["end"])))
        if idx + 1 < len(clean_subs):
            next_s_us = _sec_to_us(float(clean_subs[idx + 1]["start"]))
            if e_us > next_s_us:
                e_us = next_s_us
        if e_us - s_us < 60_000:
            continue
        tseg = TextSegment(
            _strip_md_emphasis(item.get("text", "")),
            Timerange(s_us, e_us - s_us),
            style=TextStyle(
                size=7.4 if is_portrait else 6.8,
                bold=True,
                color=(1.0, 1.0, 1.0),
                align=1,
                auto_wrapping=True,
                max_line_width=0.84 if is_portrait else 0.78,
            ),
            clip_settings=ClipSettings(transform_x=0.0, transform_y=-0.66 if is_portrait else -0.83),
            background=TextBackground(
                color="#0F1117",
                style=1,
                alpha=0.90,
                round_radius=0.25,
                height=0.22,
                width=0.18,
            ),
        )
        script.add_segment(tseg, t_text)
        last_sub_end_us = e_us
        sub_count += 1

    # 3. 音频轨：优先直接挂载已精修三路 Stems（听感与成片 100% 一致且各自可调音量）
    t_voice = script.append_track(TrackSpec(TrackType.audio, name="口播人声主轨"))
    v_aud_seg = AudioSegment(
        voice_mat,
        Timerange(0, total_us),
        source_timerange=Timerange(0, total_us),
        volume=1.0,
    )
    script.add_segment(v_aud_seg, t_voice)

    bgm_segs_count = 0
    sfx_added = 0
    sfx_track_count = 0
    if use_stems:
        t_bgm = script.append_track(TrackSpec(TrackType.audio, name="BGM背景音乐轨（精修分轨）"))
        bgm_stem_mat = AudioMaterial(str(stem_paths["bgm"]), material_name="bgm.wav")
        bgm_use_us = min(total_us, bgm_stem_mat.duration)
        if bgm_use_us >= 40_000:
            script.add_segment(
                AudioSegment(
                    bgm_stem_mat,
                    Timerange(0, bgm_use_us),
                    source_timerange=Timerange(0, bgm_use_us),
                    volume=1.0,
                ),
                t_bgm,
            )
            bgm_segs_count = 1
        t_sfx_stem = script.append_track(TrackSpec(TrackType.audio, name="动效配音轨（精修分轨）"))
        sfx_stem_mat = AudioMaterial(str(stem_paths["sfx"]), material_name="sfx.wav")
        sfx_use_us = min(total_us, sfx_stem_mat.duration)
        if sfx_use_us >= 40_000:
            script.add_segment(
                AudioSegment(
                    sfx_stem_mat,
                    Timerange(0, sfx_use_us),
                    source_timerange=Timerange(0, sfx_use_us),
                    volume=1.0,
                ),
                t_sfx_stem,
            )
            sfx_added = 1
            sfx_track_count = 1
    else:
        if bgm_plan:
            t_bgm = script.append_track(TrackSpec(TrackType.audio, name="BGM背景音乐轨"))
            bgm_mats: dict[str, AudioMaterial] = {}
            last_bgm_end_us = 0
            for b_idx, bseg in enumerate(bgm_plan):
                bp = str(bseg["path"])
                if not Path(bp).is_file():
                    continue
                if bp not in bgm_mats:
                    bgm_mats[bp] = AudioMaterial(bp, material_name=Path(bp).name)
                bgm_mat = bgm_mats[bp]
                seg_start_us = max(last_bgm_end_us, _sec_to_us(float(bseg["start"])))
                seg_end_us = min(total_us, _sec_to_us(float(bseg["end"])))
                if seg_end_us - seg_start_us < 100_000:
                    continue
                cursor_us = seg_start_us
                parts: list[tuple[int, int]] = []
                while cursor_us < seg_end_us:
                    plen = min(bgm_mat.duration, seg_end_us - cursor_us)
                    if plen < 50_000:
                        break
                    parts.append((cursor_us, plen))
                    cursor_us += plen
                for p_idx, (st_us, plen) in enumerate(parts):
                    aseg = AudioSegment(
                        bgm_mat,
                        Timerange(st_us, plen),
                        source_timerange=Timerange(0, plen),
                        volume=round(min(0.18, float(bseg["volume"]) * 0.78), 4),
                    )
                    in_fade = "0.8s" if p_idx == 0 and plen > 1_000_000 else "0s"
                    out_fade = "1.2s" if p_idx == len(parts) - 1 and plen > 1_500_000 else "0s"
                    if in_fade != "0s" or out_fade != "0s":
                        aseg.add_fade(in_fade, out_fade)
                    script.add_segment(aseg, t_bgm)
                    bgm_segs_count += 1
                last_bgm_end_us = cursor_us

        sfx_mats: dict[str, AudioMaterial] = {}
        sfx_tracks: list[tuple[Any, int]] = []
        for ev in sfx_events:
            p = str(ev["path"])
            if p not in sfx_mats:
                sfx_mats[p] = AudioMaterial(p, material_name=Path(p).name)
            mat = sfx_mats[p]
            st_us = _sec_to_us(float(ev["time"]))
            trim_us = _sec_to_us(float(ev.get("trim_start_sec") or 0.0))
            avail_us = max(0, mat.duration - trim_us)
            dur_us = min(avail_us, total_us - st_us)
            if dur_us < 40_000:
                continue

            picked_idx: int | None = None
            for idx_t, (_tref, end_us) in enumerate(sfx_tracks):
                if st_us >= end_us:
                    picked_idx = idx_t
                    break
            if picked_idx is None:
                target_track = script.append_track(
                    TrackSpec(TrackType.audio, name=f"动效配音轨{len(sfx_tracks) + 1}")
                )
                sfx_tracks.append((target_track, st_us + dur_us))
            else:
                target_track = sfx_tracks[picked_idx][0]
                sfx_tracks[picked_idx] = (target_track, st_us + dur_us)

            sseg = AudioSegment(
                mat,
                Timerange(st_us, dur_us),
                source_timerange=Timerange(trim_us, dur_us),
                volume=round(min(0.32, float(ev["gain"])), 4),
            )
            script.add_segment(sseg, target_track)
            sfx_added += 1
        sfx_track_count = len(sfx_tracks)

    script.save()

    local_draft_dir = local_draft_root / resolved_name
    jy_draft_dir: Path | None = None
    if copy_to_jianying:
        jy_root = resolve_jianying_draft_dir()
        jy_root.mkdir(parents=True, exist_ok=True)
        jy_draft_dir = jy_root / resolved_name
        if jy_draft_dir.exists():
            shutil.rmtree(jy_draft_dir)
        shutil.copytree(local_draft_dir, jy_draft_dir)

    return {
        "draft_name": resolved_name,
        "local_draft_dir": str(local_draft_dir),
        "jianying_draft_dir": str(jy_draft_dir) if jy_draft_dir else None,
        "stage_clean_path": str(stage_mp4),
        "voice_mastered_path": str(active_voice_path),
        "srt_path": str(srt_path),
        "cards_count": len(card_pngs),
        "person_segments": len(person_segs),
        "broll_segments": broll_added,
        "over_person_segments": over_person_scene_added,
        "stage_fg_segments": stage_fg_added,
        "stage_fg_dynamic_segments": stage_fg_dynamic,
        "subtitle_segments": sub_count,
        "bgm_segments": bgm_segs_count,
        "sfx_segments": sfx_added,
        "sfx_tracks": sfx_track_count,
        "audio_mode": "stems" if use_stems else "events",
        "stems_used": bool(use_stems),
        "stems": {k: str(v) for k, v in stem_paths.items()} if use_stems else {},
        "duration_sec": round(total_sec, 3),
    }
