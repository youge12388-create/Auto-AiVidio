"""自动化多维质检门禁（QA）与可视化审片接触表（Contact Sheet）模块。

融合借鉴四大开源口播/剪辑 Agent Skills 精华：
- ArtCog/chatmonteur (MIT): 阻断式物理/音频/黑帧 QC 门禁、避人脸侧翼悬浮与 HTML 接触表
- iart-ai/b-roll-skills: 节奏单调检测、防遮挡/视觉提前入画与全局网格审片图（contact_sheet.jpg）
- louisedesadeleer/b-roll-finder: 4 类语义路由、网页证据 60% 上限与静图亚像素推镜限速
- nateherkai/herk-edit-kit: 防复用台账、严格区分真视频与摄影配图，拦截纯代码占比过高
"""

from __future__ import annotations

import base64
import concurrent.futures
import copy
import hashlib
import html
import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from PIL import Image, ImageDraw, ImageFont

from .acceptance_gate import run_gate1_static_code_audit
from .audio import (
    _measure_mono_voice_stats,
    _read_audio_stereo_f32,
    build_sfx_events,
    resolve_bgm_plan,
    resolve_pause_windows,
)
from .camera import normalize_camera_track
from .compose import (
    _apply_subtitle_overrides,
    _estimate_storyboard_duration_from_dict,
    _load_project_inputs,
    _resolve_stage_html,
    export_stills,
)
from .config import (
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
    STAGE_HTML_PATH,
    TOP_BAR_HEIGHT,
    resolve_canvas_size,
    resolve_ffmpeg_binaries,
    resolve_subtitle_font_path,
)
from .face import load_project_face
from .graphics import resolve_stage_plugins
from .ledger import build_footage_ledger
from .media import AMBIENT_LAYOUTS, MAX_KEN_BURNS_RATE, normalize_media_clips, resolve_media_path
from .probe import probe_video
from .stock import (
    DEFAULT_BROLL_COOLDOWN_PROJECTS,
    _sha256_path,
    get_library_broll_hashes,
    get_library_broll_origins,
    get_recent_broll_usage,
    get_retired_broll_hashes,
    has_video_sources_ready,
)

_FRAME_POSITIONS = (0.10, 0.25, 0.45, 0.65, 0.80, 0.92)
_BLACK_YAVG = 14.0
_WHITE_YAVG = 252.0
_CONFIRM_AFTER = 0.5
_MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".mkv", ".webm"}
PURE_MOTION_PRODUCTION_MODES = frozenset({"cinema_3d", "pure_motion", "motion_graphics"})

_VISUAL_META_AUDIO_EXCLUDE = frozenset({
    "audio",
    "sound_pass",
    "bgm",
    "bgm_style",
    "bgm_segments",
    "sfx",
    "sfx_cues",
    "sfx_policy",
    "sfx_enabled",
    "bgm_enabled",
    "music",
    "voice",
    "master_profile",
    "silence_notes",
    "post_visual_sound_pass",
})


def _stable_json_hash(payload: Any) -> str:
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def compute_audio_hash(storyboard: dict[str, Any]) -> str:
    """音频内容指纹：覆盖 storyboard.audio 的实际配置（排除 sound_pass 元数据自身避免自引用）。"""
    audio = storyboard.get("audio")
    if isinstance(audio, dict):
        audio_view = {k: v for k, v in audio.items() if k != "sound_pass"}
    else:
        audio_view = audio
    return _stable_json_hash(audio_view if audio_view is not None else {})


def compute_visual_hash(proj: Path | str | None, storyboard: dict[str, Any]) -> str:
    """画面内容指纹：覆盖画面配置、场景、媒体、人像、镜头、章节与自由画布源码文件。"""
    proj_path = Path(proj).resolve() if proj is not None else None
    raw_meta = storyboard.get("meta") if isinstance(storyboard.get("meta"), dict) else {}
    meta_view = {k: v for k, v in raw_meta.items() if str(k).lower() not in _VISUAL_META_AUDIO_EXCLUDE}
    scenes = storyboard.get("scenes") if isinstance(storyboard.get("scenes"), list) else []
    file_hashes: dict[str, str] = {}
    if proj_path is not None:
        rel_files = ["scenes.js", "scenes.css", "custom_stage.js", "custom_stage.css"]
        for sc in scenes:
            if not isinstance(sc, dict):
                continue
            html_src = str(sc.get("html") or sc.get("html_src") or sc.get("html_file") or sc.get("html_path") or "").strip()
            if html_src and not html_src.startswith(("http://", "https://")):
                rel_files.append(html_src.replace("\\", "/"))
        for rel in dict.fromkeys(rel_files):
            fp = (proj_path / rel).resolve()
            if fp.is_file():
                try:
                    file_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
                except Exception:
                    file_hashes[rel] = ""
    payload = {
        "meta": meta_view,
        "scenes": scenes,
        "media_clips": storyboard.get("media_clips") if isinstance(storyboard.get("media_clips"), list) else [],
        "person": storyboard.get("person") if isinstance(storyboard.get("person"), list) else [],
        "camera_track": storyboard.get("camera_track") if isinstance(storyboard.get("camera_track"), list) else [],
        "chapters": storyboard.get("chapters") if isinstance(storyboard.get("chapters"), list) else [],
        "files": file_hashes,
    }
    return _stable_json_hash(payload)

# 常见中文口播 ASR 高频同音错别字默认巡检表（可在 storyboard.meta.typo_blacklist 追加行业专属词）
_ASR_TYPO_BLACKLIST = [
    "货客",
    "别人交AI",
    "被提示词",
    "甩锈掌柜",
    "坑吃坑吃",
    "不是占天",
    "一信店",
]


def _char_count(text: str) -> int:
    score = 0.0
    for ch in text.strip():
        if "\u4e00" <= ch <= "\u9fff":
            score += 1.0
        elif not ch.isspace():
            score += 0.5
    return int(round(score))


def _check_item(check_id: str, category: str, severity: str, detail: str, fix_hint: str = "") -> dict[str, Any]:
    return {
        "id": check_id,
        "category": category,
        "severity": severity,  # pass | warn | fail
        "detail": detail,
        "fix_hint": fix_hint,
    }






def _volume_and_silence_stats(path: Path, noise_db: str = "-48dB") -> tuple[dict[str, float | None], float]:
    """单次纯音频解码同步提取音量与最长静音时长，避免重复全片解码。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-hide_banner",
            "-vn",
            "-i",
            str(path),
            "-af",
            f"volumedetect,silencedetect=noise={noise_db}:d=1.2",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    mean_v = None
    max_v = None
    max_dur = 0.0
    for line in (proc.stderr or "").splitlines():
        m1 = re.search(r"mean_volume:\s*(-?[0-9.]+)\s*dB", line)
        if m1:
            mean_v = float(m1.group(1))
        m2 = re.search(r"max_volume:\s*(-?[0-9.]+)\s*dB", line)
        if m2:
            max_v = float(m2.group(1))
        ms = re.search(r"silence_duration:\s*([0-9.]+)", line)
        if ms:
            max_dur = max(max_dur, float(ms.group(1)))
    return {"mean_db": mean_v, "max_db": max_v}, round(max_dur, 2)


def _luma_at(path: Path, at: float) -> float | None:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-v",
            "error",
            "-ss",
            f"{max(0.0, at):.3f}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            "signalstats,metadata=print:file=-",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    for line in (proc.stdout or "").splitlines():
        if "signalstats.YAVG" in line:
            try:
                return float(line.split("=")[1])
            except (IndexError, ValueError):
                return None
    return None


def _frame_std_at(path: Path, at: float) -> float | None:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-v",
                "error",
                "-ss",
                f"{max(0.0, at):.3f}",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-vf",
                "scale=160:90,format=gray",
                "-f",
                "rawvideo",
                "pipe:1",
            ],
            capture_output=True,
            check=False,
        )
        arr = np.frombuffer(proc.stdout, dtype=np.uint8)
        if arr.size == 0:
            return None
        return float(np.std(arr))
    except Exception:
        return None


def _sample_frame_luma(path: Path, duration: float) -> dict[str, float]:
    out: dict[str, float] = {}
    targets = [(frac, duration * frac) for frac in _FRAME_POSITIONS]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(_FRAME_POSITIONS)) as pool:
        futs = [(frac, at, pool.submit(_luma_at, path, at)) for frac, at in targets]
        for frac, at, fut in futs:
            luma = fut.result()
            if luma is None:
                continue
            if luma < _BLACK_YAVG:
                for confirm_at in (min(at + _CONFIRM_AFTER, duration - 0.1), max(0.0, at - _CONFIRM_AFTER)):
                    c = _luma_at(path, confirm_at)
                    if c is not None:
                        luma = max(luma, c)
                    if luma >= _BLACK_YAVG:
                        break
            elif luma > _WHITE_YAVG:
                # 高调白底极简画布：若帧内存在清晰深色排版元素（像素标准差 >= 8.0）则合法，不判纯白故障屏
                confirm_points = [at, min(at + _CONFIRM_AFTER, max(0.0, duration - 0.1)), max(0.0, at - _CONFIRM_AFTER)]
                legal_white = False
                for c_at in confirm_points:
                    std_v = _frame_std_at(path, c_at)
                    if std_v is None or std_v < 8.0:
                        continue
                    if abs(c_at - at) < 1e-6:
                        legal_white = True
                        break
                    c_luma = _luma_at(path, c_at)
                    if c_luma is not None and c_luma > _WHITE_YAVG:
                        legal_white = True
                        break
                if legal_white:
                    luma = float(_WHITE_YAVG)
            out[f"{int(round(frac * 100))}%"] = round(luma, 1)
    return out


def _audit_visual_aesthetics(path: Path) -> dict[str, Any]:
    """流式快速审计成片光学连贯性与高定色彩克制度（闪帧、单点亮度突刺、平均饱和度与霓虹杂色占比）。"""
    cap = cv2.VideoCapture(str(path))
    lumas: list[float] = []
    sats: list[float] = []
    neon_ratios: list[float] = []
    f_idx = 0
    stride = 6  # 30fps 下每 0.2s 采样一次，兼顾毫秒级耗时与闪帧捕捉
    while True:
        if not cap.grab():
            break
        if f_idx % stride == 0:
            ok, fr = cap.retrieve()
            if ok and fr is not None:
                small = cv2.resize(fr, (160, 90), interpolation=cv2.INTER_AREA)
                hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
                s_ch = hsv[:, :, 1]
                v_ch = hsv[:, :, 2]
                lumas.append(float(np.mean(v_ch)))
                sats.append(float(np.mean(s_ch)))
                neon_ratios.append(float(np.mean((s_ch > 220) & (v_ch > 215))))
        f_idx += 1
    cap.release()

    flash_spikes = 0
    for i in range(1, len(lumas) - 1):
        d_prev = lumas[i] - lumas[i - 1]
        d_next = lumas[i] - lumas[i + 1]
        if (d_prev > 92.0 and d_next > 92.0) or (d_prev < -92.0 and d_next < -92.0):
            flash_spikes += 1

    return {
        "sampled_frames": len(lumas),
        "flash_spikes": flash_spikes,
        "mean_saturation": round(float(np.mean(sats)), 1) if sats else 0.0,
        "neon_pixel_ratio": round(float(np.mean(neon_ratios)), 4) if neon_ratios else 0.0,
    }


_TEXT_ONLY_DATA_KEYS = {"source_note", "caption", "note", "title", "quote", "label", "text", "eyebrow", "subline"}


def _collect_referenced_broll_paths(proj: Path, storyboard: dict[str, Any]) -> list[Path]:
    found: list[Path] = []

    def walk(obj: Any, parent_key: str = "") -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if str(k).lower() in _TEXT_ONLY_DATA_KEYS:
                    continue
                walk(v, str(k).lower())
        elif isinstance(obj, list):
            for v in obj:
                walk(v, parent_key)
        elif isinstance(obj, str):
            low = obj.lower().strip()
            if any(low.endswith(ext) for ext in _MEDIA_EXTS) and not low.startswith(("http://", "https://")):
                found.append(resolve_media_path(proj, obj))

    walk(storyboard.get("scenes") or [])
    walk(storyboard.get("media_clips") or [])
    walk((storyboard.get("meta") or {}).get("broll") or {})
    return found


def _scene_has_embedded_media(proj: Path, sc: dict[str, Any]) -> bool:
    hit = False

    def walk(obj: Any) -> None:
        nonlocal hit
        if hit:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                if str(k).lower() in _TEXT_ONLY_DATA_KEYS:
                    continue
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)
        elif isinstance(obj, str):
            low = obj.lower().strip()
            if any(low.endswith(ext) for ext in _MEDIA_EXTS) and not low.startswith(("http://", "https://")):
                if resolve_media_path(proj, obj).is_file():
                    hit = True

    walk(sc.get("data") or {})
    return hit


def _person_kf_at(person_kfs: list[dict[str, Any]], t: float) -> dict[str, Any]:
    cur = person_kfs[0]
    for kf in person_kfs:
        if t >= float(kf.get("t", 0.0)):
            cur = kf
        else:
            break
    return cur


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


def _resolve_broll_waiver(meta: dict[str, Any]) -> tuple[bool, str]:
    """仅当用户显式批准实拍豁免（meta.broll_waiver.approved_by_user=True 且附 >=6 字明确理由）时允许放行零实拍。"""
    waiver = meta.get("broll_waiver")
    if not isinstance(waiver, dict):
        return False, ""
    if waiver.get("approved_by_user") is not True:
        return False, ""
    reason = str(waiver.get("reason") or "").strip()
    if len(reason) < 6:
        return False, ""
    return True, reason


def compute_broll_distribution_metrics(
    norm_clips: list[dict[str, Any]],
    person_kfs: list[dict[str, Any]],
    *,
    has_presenter: bool,
    duration: float,
) -> dict[str, Any]:
    """统计实拍视频空镜独立段数、源视频数与最长无实拍空窗期（防止扎堆偷懒或借口零实拍）。"""
    dur = max(0.1, float(duration or 0.0))
    real_vid_clips = sorted(
        [
            c
            for c in norm_clips
            if c.get("actual_kind") == "video"
            and str(c.get("layout", "")).lower() not in AMBIENT_LAYOUTS
            and (
                c.get("layout") == "full"
                or float(c.get("area_ratio", 0.34)) >= 0.12
            )
            and float(c.get("end", 0.0)) > float(c.get("start", 0.0)) + 0.15
        ],
        key=lambda c: (float(c["start"]), float(c["end"])),
    )

    # 合并紧邻切开的同源视频片（避免把 1 段视频硬切 4 刀刷段数）；不同源文件或间隔 > 0.35s 记为独立段
    merged_vid_segs: list[dict[str, Any]] = []
    for c in real_vid_clips:
        st = max(0.0, float(c["start"]))
        ed = min(dur, float(c["end"]))
        src = str(c.get("src_raw") or "")
        if (
            merged_vid_segs
            and merged_vid_segs[-1]["src"] == src
            and st <= merged_vid_segs[-1]["end"] + 0.35
        ):
            merged_vid_segs[-1]["end"] = max(merged_vid_segs[-1]["end"], ed)
        else:
            merged_vid_segs.append({"start": st, "end": ed, "src": src})

    unique_video_srcs = {s["src"] for s in merged_vid_segs if s["src"]}

    # 合并所有“真实世界视觉存在”区间（真视频 B-roll + 真人可见片段）以测算最大实拍空窗期
    real_intervals: list[tuple[float, float]] = [(s["start"], s["end"]) for s in merged_vid_segs]
    if has_presenter and person_kfs:
        for i, kf in enumerate(person_kfs):
            if str(kf.get("mode", "full")) == "hidden":
                continue
            t0 = max(0.0, float(kf.get("t", 0.0)))
            t1 = min(dur, float(person_kfs[i + 1].get("t", dur)) if i + 1 < len(person_kfs) else dur)
            if t1 > t0 + 0.15:
                real_intervals.append((t0, t1))

    real_intervals.sort()
    union_iv: list[list[float]] = []
    for a, b in real_intervals:
        if union_iv and a <= union_iv[-1][1] + 0.05:
            union_iv[-1][1] = max(union_iv[-1][1], b)
        else:
            union_iv.append([a, b])

    max_drought = 0.0
    drought_span = (0.0, 0.0)
    cursor = 0.0
    for a, b in union_iv:
        gap = max(0.0, a - cursor)
        if gap > max_drought:
            max_drought = gap
            drought_span = (round(cursor, 2), round(a, 2))
        cursor = max(cursor, b)
    tail_gap = max(0.0, dur - cursor)
    if tail_gap > max_drought:
        max_drought = tail_gap
        drought_span = (round(cursor, 2), round(dur, 2))

    opening_real_sec = round(union_iv[0][0], 2) if union_iv else None
    return {
        "real_video_segment_count": len(merged_vid_segs),
        "real_video_unique_sources": len(unique_video_srcs),
        "max_real_drought_sec": round(max_drought, 2),
        "max_real_drought_span": list(drought_span),
        "opening_real_sec": opening_real_sec,
    }


def compute_visual_mix_metrics(
    proj: Path,
    storyboard: dict[str, Any],
    duration: float,
    norm_clips: list[dict[str, Any]],
) -> dict[str, float]:
    """按 0.1s 采样统计四类主视觉画面时长占比（加总=100%）与独立辅助占比。"""
    step = 0.1
    n_samples = max(1, int(round(duration / step)))
    meta = storyboard.get("meta") or {}
    has_presenter = (not bool(meta.get("no_presenter", False))) and (
        bool(storyboard.get("person")) or (proj / "cut.mp4").is_file()
    )
    person_kfs = (
        sorted(storyboard.get("person") or [{"t": 0.0, "mode": "full"}], key=lambda x: float(x.get("t", 0.0)))
        if has_presenter
        else [{"t": 0.0, "mode": "hidden"}]
    )
    scenes = storyboard.get("scenes") or []
    scene_media_flags = [
        (float(sc.get("start", 0.0)), float(sc.get("end", 0.0)), _scene_has_embedded_media(proj, sc))
        for sc in scenes
    ]

    cnt_person = 0
    cnt_real_video = 0
    cnt_photo_receipt = 0
    cnt_pure_code = 0
    cnt_receipt = 0
    cnt_own_media = 0
    cnt_person_presence = 0
    cnt_ambient_bg = 0

    for i in range(n_samples):
        t = min(duration - 0.01, (i + 0.5) * step)
        active = [c for c in norm_clips if c["start"] <= t <= c["end"]]
        pkf = _person_kf_at(person_kfs, t)
        person_visible = str(pkf.get("mode", "full")) != "hidden"
        if person_visible:
            cnt_person_presence += 1

        has_receipt = any(
            c["media_type"] == "receipt" or "receipts" in str(c["src_raw"]).lower()
            for c in active
        )
        if has_receipt:
            cnt_receipt += 1

        if any(c.get("source_origin") == "own" for c in active):
            cnt_own_media += 1

        if any(str(c.get("layout", "")).lower() in AMBIENT_LAYOUTS for c in active):
            cnt_ambient_bg += 1

        # B-6 配比口径修正：画框媒体（面积 >= 0.12 且可见）计入“实拍 / 证据”占比，不误判为纯代码
        # ambient_bg / bg_dim 只是压暗模糊底纹，绝不充当清晰前景真视频或换气实拍。
        visible_real = [
            c
            for c in active
            if (
                str(c.get("layout", "")).lower() not in AMBIENT_LAYOUTS
                and (
                    c["layout"] == "full"
                    or float(c.get("area_ratio", 0.34)) >= 0.12
                )
            )
        ]
        has_full_video = any(c["layout"] == "full" and c["actual_kind"] == "video" for c in visible_real)
        has_full_photo = any(c["layout"] == "full" and c["actual_kind"] == "photo" for c in visible_real)
        has_any_video = any(c["actual_kind"] == "video" for c in visible_real)
        has_any_photo = any(c["actual_kind"] == "photo" for c in visible_real)
        has_scene_photo = any(st <= t <= ed and has_m for st, ed, has_m in scene_media_flags)

        if has_full_video or has_any_video:
            cnt_real_video += 1
        elif has_full_photo or has_any_photo or has_scene_photo:
            cnt_photo_receipt += 1
        elif person_visible:
            cnt_person += 1
        else:
            cnt_pure_code += 1

    inv = 1.0 / n_samples
    pure_code_r = round(cnt_pure_code * inv, 3)
    return {
        "person_talking_ratio": round(cnt_person * inv, 3),
        "real_video_ratio": round(cnt_real_video * inv, 3),
        "photo_or_receipt_ratio": round(cnt_photo_receipt * inv, 3),
        "pure_code_ratio": pure_code_r,
        "real_visual_ratio": round(max(0.0, 1.0 - pure_code_r), 3),
        "receipt_ratio": round(cnt_receipt * inv, 3),
        "ambient_bg_ratio": round(cnt_ambient_bg * inv, 3),
        "own_media_ratio": round(cnt_own_media * inv, 3),
        "person_presence_ratio": round(cnt_person_presence * inv, 3),
    }


def evaluate_media_framing_checks(norm_clips: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Blueprint §3.3 B-6 媒体清晰度与自适应画框门禁（纯函数，便于单测）。"""
    checks: list[dict[str, Any]] = []
    if not norm_clips:
        checks.append(_check_item("media_upscale_guard", "framing", "pass", "无媒体片段需要放大倍率检查"))
        checks.append(_check_item("media_area_band", "framing", "pass", "无媒体片段需要画框面积检查"))
        checks.append(_check_item("fullbleed_lowres", "framing", "pass", "无低清全屏铺满违规"))
        return checks

    upscale_fails: list[str] = []
    upscale_warns: list[str] = []
    too_small_hits: list[str] = []
    crop_loss_warns: list[str] = []
    area_band_warns: list[str] = []
    demoted_info: list[str] = []
    fullbleed_lowres_fails: list[str] = []

    for c in norm_clips:
        cid = str(c.get("id", "clip"))
        layout = str(c.get("layout", "auto")).lower()
        flags = list(c.get("flags") or [])
        if c.get("demoted_from") == "full":
            demoted_info.append(f"{cid}(full->{layout})")
        if layout in AMBIENT_LAYOUTS:
            continue

        eff_up = max(float(c.get("upscale", 1.0)), float(c.get("effective_upscale", c.get("upscale", 1.0))))
        if eff_up > 1.50 + 1e-4:
            upscale_fails.append(f"{cid}({eff_up:.2f}x)")
        elif eff_up > 1.25 + 1e-4:
            upscale_warns.append(f"{cid}({eff_up:.2f}x)")

        if "too_small" in flags:
            too_small_hits.append(f"{cid}({c.get('src_width', 0)}x{c.get('src_height', 0)})")

        if str(c.get("fit", "contain")).lower() == "cover" and float(c.get("crop_loss", 0.0)) > 0.45 + 1e-4:
            crop_loss_warns.append(f"{cid}(loss={float(c['crop_loss']):.0%})")

        area_r = float(c.get("area_ratio", 0.34))
        min_area = 0.08 if layout == "device_phone" else 0.12
        if layout not in ("full", "pip_corner") and (area_r < min_area - 1e-4 or area_r > 0.60 + 1e-4):
            area_band_warns.append(f"{cid}({layout}:{area_r:.1%})")

        src_w = int(c.get("src_width", 0))
        src_h = int(c.get("src_height", 0))
        is_portrait_hd_full = (src_h > src_w) and (src_w >= 1080) and (src_h >= 1600)
        if layout == "full" and src_w < 1600 and not is_portrait_hd_full:
            fullbleed_lowres_fails.append(f"{cid}({src_w}x{src_h})" if src_h > 0 else f"{cid}({src_w}px)")

    if upscale_fails:
        checks.append(_check_item(
            "media_upscale_guard",
            "framing",
            "fail",
            f"非 ambient 媒体放大倍率超过 1.50x 硬上限: {', '.join(upscale_fails)}",
            "改用 layout:'auto' 或更小画框/更高分辨率素材，确保有效放大倍率 <= 1.25x",
        ))
    elif upscale_warns:
        checks.append(_check_item(
            "media_upscale_guard",
            "framing",
            "warn",
            f"非 ambient 媒体放大倍率超过 1.25x 清晰红线: {', '.join(upscale_warns)}",
            "适当缩小画框面积或替换更高清素材，将放大倍率收敛在 1.25x 以内",
        ))
    else:
        checks.append(_check_item("media_upscale_guard", "framing", "pass", "全部非 ambient 媒体放大倍率均在清晰安全上限内"))

    if too_small_hits:
        checks.append(_check_item(
            "media_too_small",
            "framing",
            "fail",
            f"存在分辨率过低素材（1.25x 放大后仍不足画布宽度的 22%）: {', '.join(too_small_hits)}",
            "替换为宽度 >= 960px 的高清素材，禁止强拉小图上屏",
        ))

    if crop_loss_warns:
        checks.append(_check_item(
            "media_crop_loss_guard",
            "framing",
            "warn",
            f"cover 裁切损失超过 45%: {', '.join(crop_loss_warns)}",
            "改用 fit:'contain' 或 layout:'auto'（竖图走 device_phone）以保留完整构图",
        ))
    else:
        checks.append(_check_item("media_crop_loss_guard", "framing", "pass", "无过度 cover 裁切损失（均 <= 45%）"))

    demote_note = f"；[info] 已自动降级 full: {', '.join(demoted_info)}" if demoted_info else ""
    if area_band_warns:
        checks.append(_check_item(
            "media_area_band",
            "framing",
            "warn",
            f"画框面积超出 12%–60% 舒适区间: {', '.join(area_band_warns)}{demote_note}",
            "将画框面积收敛在 24%–46%（横屏）或 28%–50%（竖屏）以兼顾清晰度与外部排版留白",
        ))
    else:
        checks.append(_check_item("media_area_band", "framing", "pass", f"全部画框媒体面积比例克制均衡{demote_note}"))

    if fullbleed_lowres_fails:
        checks.append(_check_item(
            "fullbleed_lowres",
            "framing",
            "fail",
            f"非 ambient 媒体全屏铺满但原生清晰度不足（横屏需宽 >= 1600px，竖屏需 >= 1080x1600）: {', '.join(fullbleed_lowres_fails)}",
            "改为 layout:'auto' 走自适应画框，或替换为对应画幅的 >=1080p 原生高清素材",
        ))
    else:
        checks.append(_check_item("fullbleed_lowres", "framing", "pass", "无低清媒体全屏铺满违规"))

    return checks




def _style_contract_discipline(contract: dict, scenes: list[dict]) -> dict:
    """只检查显式效果标记，不把旁白、素材名或创作说明当作效果。"""
    def normalize(value: str) -> str:
        word = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", value.strip()).lower().replace("-", "_")
        return {"shake": "screen_shake", "camera_shake": "screen_shake",
                "flash_white": "white_flash", "闪白": "white_flash", "震屏": "screen_shake"}.get(word, word)

    raw = contract["banned_effects"]
    banned = {normalize(v) for v in ([raw] if isinstance(raw, str) else raw) if isinstance(v, str)}
    fields = {"transition", "enter_transition", "exit_transition", "effect", "effects", "fx",
              "animation", "motion", "camera_motion", "visual_effects"}

    def effects(obj, marker=False):
        if isinstance(obj, list):
            for entry in obj:
                yield from effects(entry, marker)
        elif isinstance(obj, dict):
            if marker and obj.get("enabled") is False:
                return
            for key, value in obj.items():
                key = normalize(key)
                if key in banned and value and not (isinstance(value, dict) and value.get("enabled") is False):
                    yield key
                elif key in fields or (marker and key in {"kind", "name", "type", "id"}):
                    yield from effects(value, True)
                elif key in {"data", "speech_cues"}:
                    yield from effects(value)
        elif marker and isinstance(obj, str):
            yield normalize(obj)

    violations = []
    for i, sc in enumerate(scenes, 1):
        hits = banned.intersection(effects(sc))
        if hits:
            violations.append(f"{sc.get('id') or i} ({', '.join(sorted(hits))})")
    label = f"{contract.get('name') or '未指定'} / {contract.get('polarity') or '未指定'}"
    return _check_item("style_contract_discipline", "visual", "fail" if violations else "pass",
                       f"审美决定表 {label}，" + ("禁用效果：" + "、".join(violations) if violations else "禁用效果检查通过"))


def run_qa_audit(
    project_dir: str | Path,
    mode: str = "full",
    strict: bool = False,
    *,
    broll_ledger_path: str | Path | None = None,
    primitive_ledger_path: str | Path | None = None,
    library_dir: str | Path | None = None,
    ledger_result: dict[str, Any] | None = None,
    gate1_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """执行全维自动化质量验收（mode='plan' 渲染前预检，mode='full' 成片全量门禁）。"""
    proj = Path(project_dir).resolve()
    storyboard, subtitles, cut_path = _load_project_inputs(proj, allow_missing_cut_if_no_presenter=(mode == "plan"))
    duration = (
        float(probe_video(cut_path)["duration"])
        if (cut_path is not None and cut_path.is_file())
        else _estimate_storyboard_duration_from_dict(storyboard)
    )
    stage_html = _resolve_stage_html(proj, storyboard)

    meta = storyboard.get("meta") or {}
    production_mode = str(meta.get("production_mode") or "hybrid_talking_head").strip().lower() or "hybrid_talking_head"
    is_pure_motion = production_mode in PURE_MOTION_PRODUCTION_MODES
    broll_waived, broll_waiver_reason = _resolve_broll_waiver(meta)
    cw, ch, is_portrait = resolve_canvas_size(meta)
    topbar_h = int(meta.get("topbar_height", TOP_BAR_HEIGHT))
    face = load_project_face(proj, storyboard)
    plugin_css, plugin_js = resolve_stage_plugins(proj, storyboard)

    norm_clips = normalize_media_clips(
        proj,
        storyboard,
        duration=duration,
        canvas_w=cw,
        canvas_h=ch,
        topbar_h=topbar_h,
        face=face,
    )
    if isinstance(ledger_result, dict) and isinstance(ledger_result.get("summary"), dict):
        ledger = ledger_result
    else:
        ledger = build_footage_ledger(proj, write=True)
    visual_mix = compute_visual_mix_metrics(proj, storyboard, duration, norm_clips)
    has_presenter_top = (not bool(meta.get("no_presenter", False))) and (
        bool(storyboard.get("person")) or (proj / "cut.mp4").is_file()
    )
    person_kfs_top = (
        sorted(storyboard.get("person") or [{"t": 0.0, "mode": "full"}], key=lambda x: float(x.get("t", 0.0)))
        if has_presenter_top
        else [{"t": 0.0, "mode": "hidden"}]
    )
    broll_dist = compute_broll_distribution_metrics(
        norm_clips,
        person_kfs_top,
        has_presenter=has_presenter_top,
        duration=duration,
    )
    video_env = has_video_sources_ready(
        exclude_project=proj.name,
        ledger_path=broll_ledger_path,
    )

    checks: list[dict[str, Any]] = []
    metrics: dict[str, Any] = {
        "project": proj.name,
        "mode": mode,
        "production_mode": production_mode,
        "broll_waived": broll_waived,
        "broll_waiver_reason": broll_waiver_reason,
        "broll_distribution": broll_dist,
        "cut_duration": round(duration, 3),
        "canvas": {"width": cw, "height": ch, "portrait": is_portrait},
        "stage_html": str(stage_html),
        "uses_custom_stage": stage_html.resolve() != STAGE_HTML_PATH.resolve(),
        "stage_plugins": [p.name for p in (*plugin_css, *plugin_js)],
        "media_clips_count": len(norm_clips),
        "visual_mix": visual_mix,
        "ledger_summary": ledger["summary"],
        "ledger_path": ledger["ledger_path"],
        "video_sources_ready": video_env,
    }

    # --- 0. 分镜底稿精修与审片占位门禁（防止 scaffold 未精修直出导致质量下滑） ---
    unpolished_reasons: list[str] = []
    if meta.get("_needs_polish"):
        unpolished_reasons.append("meta._needs_polish 尚未清除（请完成文案精修后删除该标记）")
    raw_reviews = meta.get("visual_reviews") if isinstance(meta.get("visual_reviews"), dict) else {}
    pending_reviews = [
        k
        for k, rv in raw_reviews.items()
        if isinstance(rv, dict) and (int(rv.get("score") or 0) <= 0 or "待审片" in str(rv.get("note") or ""))
    ]
    if pending_reviews:
        unpolished_reasons.append(f"有 {len(pending_reviews)} 份素材尚未审片打分: {', '.join(pending_reviews[:3])}")
    unpolished_scenes = [
        f"#{i + 1}"
        for i, sc in enumerate(storyboard.get("scenes") or [])
        if isinstance(sc, dict) and (sc.get("_needs_polish") or (isinstance(sc.get("data"), dict) and sc["data"].get("_needs_polish")))
    ]
    if unpolished_scenes:
        unpolished_reasons.append(f"存在未精修场景标记: {', '.join(unpolished_scenes[:4])}")
    if unpolished_reasons:
        checks.append(_check_item(
            "scaffold_polish",
            "editorial",
            "fail",
            "分镜底稿尚未完成导演精修与审片确认: " + "；".join(unpolished_reasons),
            "先查看 output/assets_sheet.jpg 填写 visual_reviews(1-5分与真实评语)，精炼 scenes[].data 文案并删除 _needs_polish 后重检",
        ))

    # --- 0b. 声画同步导演画面稿与专业黑话校验（有 visual_script.json 或引用 lexicon_refs 时强检） ---
    vs_file = proj / "visual_script.json"
    if vs_file.is_file():
        try:
            from .visual_script import validate_visual_script as _validate_vs

            vs_res = _validate_vs(proj, storyboard=storyboard)
            metrics["visual_script_validation"] = vs_res
            if not vs_res["ok"]:
                checks.append(_check_item(
                    "visual_script_sync",
                    "editorial",
                    "fail",
                    f"声画同步导演画面稿未通过校验（{len(vs_res['errors'])} 项）: " + "；".join(vs_res["errors"][:3]),
                    "请补齐 visual_script.json 中的美术世界观、逐幕画面构思、有效专业黑话与语音触发点后重新运行 script compile",
                ))
            elif vs_res.get("warnings"):
                checks.append(_check_item(
                    "visual_script_sync",
                    "editorial",
                    "warn",
                    f"声画同步画面稿基本完备，有 {len(vs_res['warnings'])} 条提示: " + "；".join(vs_res["warnings"][:2]),
                    "检查挂靠词与语音骨架拼写是否一致，以获得精确到帧的声画同步",
                ))
            else:
                checks.append(_check_item(
                    "visual_script_sync",
                    "editorial",
                    "pass",
                    f"声画同步导演画面稿校验通过（{vs_res['shots_count']} 幕，引用 {vs_res['total_lexicon_refs']} 项专业黑话，绑定 {vs_res['total_speech_cues']} 个语音动作锚点）",
                ))
        except Exception as exc:
            checks.append(_check_item("visual_script_sync", "editorial", "fail", f"读取 visual_script.json 校验异常: {exc}"))
    else:
        bad_lex: list[str] = []
        all_sb_lex: list[str] = []
        for sc in (storyboard.get("scenes") or []):
            if isinstance(sc, dict) and isinstance(sc.get("lexicon_refs"), list):
                all_sb_lex.extend(str(x) for x in sc["lexicon_refs"] if str(x).strip())
        if all_sb_lex:
            from .lexicon import resolve_lexicon_refs as _resolve_lex

            bad_lex = _resolve_lex(all_sb_lex).get("unresolved") or []
        if bad_lex:
            checks.append(_check_item(
                "visual_script_sync",
                "editorial",
                "fail",
                f"分镜引用了黑话词库中不存在的编号/流派: {', '.join(bad_lex[:4])}",
                "运行 make_video.py lexicon search 核对有效编号后更新 lexicon_refs",
            ))

    # --- 1. 自由画布实现完整性与视觉多样性门禁（彻底解除固定模板/固定主题束缚） ---
    scenes = sorted(storyboard.get("scenes") or [], key=lambda s: float(s.get("start", 0.0)))
    meta_no_edit_ids = _collect_meta_no_edit_scene_ids(storyboard)
    contract = meta.get("style_contract")
    if isinstance(contract, dict) and isinstance(contract.get("banned_effects"), (list, str)):
        checks.append(_style_contract_discipline(contract, scenes))

    def _scene_label(sc: dict[str, Any], idx: int = 0) -> str:
        return str(
            sc.get("renderer")
            or sc.get("component")
            or sc.get("scene")
            or sc.get("id")
            or sc.get("html")
            or sc.get("html_src")
            or sc.get("template")
            or f"scene_{idx + 1:02d}"
        ).strip()

    tpls = [_scene_label(s, idx) for idx, s in enumerate(scenes)]
    unique_tpls = set(tpls)
    tpl_counts = Counter(tpls)
    html_scenes = [s for s in scenes if str(s.get("html") or s.get("html_src") or s.get("html_code") or "").strip()]
    metrics["scene_count"] = len(scenes)
    metrics["unique_scenes"] = len(unique_tpls)
    metrics["unique_templates"] = len(unique_tpls)
    metrics["template_distribution"] = dict(tpl_counts)
    metrics["html_scene_count"] = len(html_scenes)

    if plugin_css or plugin_js or html_scenes or metrics["uses_custom_stage"]:
        parts: list[str] = []
        if plugin_js or plugin_css:
            parts.append("自由代码插件: " + ", ".join(metrics["stage_plugins"]))
        if html_scenes:
            parts.append(f"单幕独立 HTML: {len(html_scenes)} 幕")
        if metrics["uses_custom_stage"]:
            parts.append(f"专属舞台: {stage_html.name}")
        checks.append(_check_item(
            "free_canvas_authoring",
            "visual_craft",
            "pass",
            "已启用无模板自由画布原创画面（" + "；".join(parts) + "）",
        ))
    elif norm_clips:
        checks.append(_check_item(
            "free_canvas_authoring",
            "visual_craft",
            "pass",
            f"纯真实素材/实拍主导画面（{len(norm_clips)} 段媒体轨）",
        ))
    elif scenes:
        checks.append(_check_item(
            "free_canvas_authoring",
            "visual_craft",
            "fail",
            "分镜包含图形场景，但未检测到自由画布代码（scenes.js / custom_stage.js / 单幕 html / 专属 stage.html）",
            "请在项目目录编写 scenes.js（调用 KouboCanvas.defineScene）或为每幕配置独立 html 文件",
        ))

    if len(scenes) >= 4 and len(unique_tpls) < min(3, len(scenes)):
        checks.append(_check_item(
            "scene_variety",
            "visual_craft",
            "warn",
            f"全片 {len(scenes)} 幕仅复用 {len(unique_tpls)} 个画面实现，建议按每句文案语义设计专属构图",
            "在 scenes.js 或独立单幕 html 中按文案隐喻区分视觉结构",
        ))
    else:
        checks.append(_check_item("scene_variety", "visual_craft", "pass", f"分镜画面构图独立清晰（共 {len(scenes)} 幕，{len(unique_tpls)} 种独立画面）"))

    # B-6 媒体清晰度与自适应画框门禁（upscale / too_small / crop_loss / area_band / fullbleed_lowres）
    metrics["demoted_full_clips"] = [c["id"] for c in norm_clips if c.get("demoted_from") == "full"]
    checks.extend(evaluate_media_framing_checks(norm_clips))

    # --- 2. B-roll 素材真实性、防复用台账与推镜/时长校验 ---
    broll_refs = _collect_referenced_broll_paths(proj, storyboard)
    broll_disk = [
        p
        for folder in (proj / "assets" / "own", proj / "assets" / "broll", proj / "assets" / "stock", proj / "assets" / "receipts", proj / "assets" / "raw")
        if folder.exists()
        for p in folder.rglob("*")
        if p.is_file() and p.suffix.lower() in _MEDIA_EXTS
    ]
    missing_broll = [str(p) for p in broll_refs if not p.is_file()]
    used_unique = int(ledger["summary"]["used_unique_assets"])
    metrics["broll_disk_count"] = len(broll_disk)
    metrics["broll_ref_count"] = len(broll_refs)
    metrics["broll_unique_used"] = used_unique
    scene_pols: set[str] = set()
    for sc in scenes:
        if not isinstance(sc, dict):
            continue
        for pk in ("theme", "polarity"):
            pv = str(sc.get(pk) or "").strip().lower()
            if pv in ("light", "dark"):
                scene_pols.add(pv)
    for seg in (meta.get("polarity_plan") or []):
        if isinstance(seg, dict):
            pv = str(seg.get("polarity") or "").strip().lower()
            if pv in ("light", "dark"):
                scene_pols.add(pv)
    has_light_dark = {"light", "dark"}.issubset(scene_pols)
    software_mode = (
        production_mode in ("pure_motion", "software_explainer", "motion_graphics")
        and (
            bool(meta.get("no_presenter", False))
            or (production_mode in ("pure_motion", "motion_graphics") and "no_presenter" not in meta)
        )
    )
    software_relax = bool(
        software_mode
        and not broll_waived
        and float(visual_mix.get("real_visual_ratio", 0.0)) >= 0.30
        and used_unique >= 2
        and has_light_dark
    )
    software_hard_block = bool(
        software_mode
        and not broll_waived
        and float(visual_mix.get("real_visual_ratio", 0.0)) < 0.25
    )
    metrics["software_explainer_grading"] = {
        "software_mode": software_mode,
        "real_visual_ratio": visual_mix.get("real_visual_ratio", 0.0),
        "used_unique_assets": used_unique,
        "polarities": sorted(scene_pols),
        "relaxed_external_broll_gates": software_relax,
        "hard_block_pure_code": software_hard_block,
    }

    if missing_broll:
        checks.append(_check_item("broll_missing", "broll", "fail", f"分镜引用的 B-roll/媒体轨文件缺失: {missing_broll[:3]}"))
    elif broll_waived:
        checks.append(_check_item(
            "broll_presence",
            "broll",
            "pass",
            f"已获用户显式实拍豁免（{broll_waiver_reason}），放行当前素材数 {used_unique} 份",
        ))
    elif software_relax:
        checks.append(_check_item(
            "broll_presence",
            "broll",
            "pass",
            f"软件/概念拆解片已融入 {used_unique} 份独立真实素材（自有实机录屏 + 定制具象视觉合计真实影像占比 {visual_mix['real_visual_ratio']:.0%}），豁免通用外部实拍空镜数量硬卡",
        ))
    elif duration >= 50.0 and used_unique < 4:
        waiver_tip = "（禁止借口 pure_motion/cinema_3d 跳过实拍，除非用户明确同意并写入 meta.broll_waiver）" if is_pure_motion else ""
        checks.append(_check_item(
            "broll_presence",
            "broll",
            "fail",
            f"分镜实际仅引用 {used_unique} 份去重独立真实素材（{duration:.0f}s 长片硬门槛 >= 4 份）{waiver_tip}",
            "通过自有实拍、贴题高清空镜视频或 2× 真实证据补足；若缺贴题实拍请立刻向用户预警，禁止塞入无关旧素材",
        ))
    elif duration >= 25.0 and used_unique < 2:
        waiver_tip = "（禁止借口 pure_motion/cinema_3d 跳过实拍，除非用户明确同意并写入 meta.broll_waiver）" if is_pure_motion else ""
        checks.append(_check_item(
            "broll_presence",
            "broll",
            "fail",
            f"分镜实际仅引用 {used_unique} 份去重独立真实素材（{duration:.0f}s 视频硬门槛 >= 2 份）{waiver_tip}",
            "引入贴题高清实拍空镜并接入 media_clips；素材不足时先向用户预警",
        ))
    else:
        checks.append(_check_item(
            "broll_presence",
            "broll",
            "pass",
            f"已真实融入 {used_unique} 份独立 B-roll 资产（media_clips {len(norm_clips)} 段，磁盘候选 {len(broll_disk)} 份）",
        ))

    if software_hard_block:
        checks.append(_check_item(
            "software_explainer_real_visual",
            "broll",
            "fail",
            f"软件/概念拆解片真实影像占比仅 {visual_mix['real_visual_ratio']:.0%}（低于 25% 硬底线，禁止纯代码 PPT 充数）",
            "融入自有实机录屏、定制具象场景图/摄影图，或经用户明确批准后写入 meta.broll_waiver",
        ))

    # 严禁静态图冒充真视频 B-roll
    fake_videos = [
        f"{c['id']}({c['src_raw']})"
        for c in norm_clips
        if c["declared_media_type"] == "video" and c["actual_kind"] != "video"
    ]
    if fake_videos:
        checks.append(_check_item(
            "fake_video_broll",
            "broll",
            "fail",
            f"检测到静态图冒充 video 类型 B-roll: {', '.join(fake_videos)}",
            "将静态图 media_type 改为 photo / receipt / ai_image，真视频仅限 .mp4/.mov/.webm 实拍文件",
        ))
    else:
        checks.append(_check_item("fake_video_broll", "broll", "pass", "无静态图冒充真视频 B-roll 情况"))

    # SHA-256 防复用台账硬阻断
    reuse_viols = ledger.get("reuse_violations") or []
    if reuse_viols:
        brief = "; ".join(f"{v['file']}({v['detail']})" for v in reuse_viols[:3])
        checks.append(_check_item(
            "footage_reuse",
            "broll",
            "fail",
            f"footage-ledger 检测到 {len(reuse_viols)} 处同素材重复复用: {brief}",
            "为每个镜头替换独立素材；若从同一长视频源多段裁切，请设置互不重叠的 trim_start",
        ))
    else:
        checks.append(_check_item("footage_reuse", "broll", "pass", "SHA-256 防复用台账校验通过（全片零素材重复）"))

    # 跨片非自有 B-roll 硬冷却（近 4 片）与已停用素材硬阻断
    # 防绕过铁律：
    # 1. retired 停用黑名单对所有目录（包括 assets/own/）与 allow_cross_project_reuse 无条件硬拦截；
    # 2. 命中共享空镜库哈希的素材即使被拷进 assets/own/ 伪装自有素材，仍强制按近 4 片冷却拦截；
    # 3. 同时扫描 media_clips 与 scenes[].data 内嵌媒体路径，不留盲区；
    # 4. allow_cross_project_reuse 必须填写非空 reuse_reason（>=4字），豁免时强制告警留痕。
    retired_hashes = get_retired_broll_hashes(library_dir=library_dir)
    library_hashes = get_library_broll_hashes(library_dir=library_dir)
    library_origins = get_library_broll_origins(library_dir=library_dir)
    recent_broll = get_recent_broll_usage(
        recent_n=DEFAULT_BROLL_COOLDOWN_PROJECTS,
        ledger_path=broll_ledger_path,
        exclude_project=proj.name,
    )
    retired_hits: list[str] = []
    cooldown_hits: list[str] = []
    unjustified_bypass_hits: list[str] = []
    exempted_reuse_warns: list[str] = []
    seen_checked_hash: set[str] = set()

    check_targets: list[dict[str, Any]] = []
    for raw_clip in (storyboard.get("media_clips") or []):
        if not isinstance(raw_clip, dict):
            continue
        raw_src = str(raw_clip.get("src") or "").strip().replace("\\", "/")
        if not raw_src:
            continue
        src_origin = str(raw_clip.get("source") or "").strip().lower()
        is_own = (src_origin == "own") or raw_src.lower().startswith("assets/own/") or "/assets/own/" in raw_src.lower()
        check_targets.append({
            "raw_src": raw_src,
            "is_own": is_own,
            "allow_reuse": bool(raw_clip.get("allow_cross_project_reuse", False)),
            "reuse_reason": str(raw_clip.get("reuse_reason") or "").strip(),
            "origin_tag": "media_clip",
        })

    # 同时采集 scenes[].data 中内嵌引用的图片/视频路径，防止把旧图塞进 scene.data 绕过跨片检查
    def _walk_scene_media(obj: Any, sc_allow: bool, sc_reason: str) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if str(k).lower() in _TEXT_ONLY_DATA_KEYS:
                    continue
                _walk_scene_media(v, sc_allow, sc_reason)
        elif isinstance(obj, list):
            for v in obj:
                _walk_scene_media(v, sc_allow, sc_reason)
        elif isinstance(obj, str):
            low = obj.lower().strip()
            if any(low.endswith(ext) for ext in _MEDIA_EXTS) and not low.startswith(("http://", "https://")):
                norm_s = obj.strip().replace("\\", "/")
                is_own = norm_s.lower().startswith("assets/own/") or "/assets/own/" in norm_s.lower()
                check_targets.append({
                    "raw_src": norm_s,
                    "is_own": is_own,
                    "allow_reuse": sc_allow,
                    "reuse_reason": sc_reason,
                    "origin_tag": "scene_embed",
                })

    for sc in (storyboard.get("scenes") or []):
        if isinstance(sc, dict):
            _walk_scene_media(
                sc.get("data") or {},
                bool(sc.get("allow_cross_project_reuse", False)),
                str(sc.get("reuse_reason") or "").strip(),
            )

    for tgt in check_targets:
        resolved_fp = resolve_media_path(proj, tgt["raw_src"])
        if resolved_fp is None or not resolved_fp.is_file():
            continue
        try:
            digest = _sha256_path(resolved_fp).lower()
        except Exception:
            continue
        if digest in seen_checked_hash:
            continue
        seen_checked_hash.add(digest)

        label = resolved_fp.name
        is_own = bool(tgt["is_own"])
        in_shared_library = digest in library_hashes

        # 规则 1：停用黑名单无条件硬拦截（即使放进 assets/own/ 或加了 allow_cross_project_reuse）
        if digest in retired_hashes:
            disguise_note = "（放进 assets/own/ 仍不可绕过停用黑名单）" if is_own else ""
            retired_hits.append(f"{label}（{retired_hashes[digest]['reason']}）{disguise_note}")
            continue

        # 规则 2：真正未入共享空镜库的自有实拍允许豁免跨片冷却；若命中共享库哈希则视同公共空镜，禁止伪装 own 绕过
        if is_own and not in_shared_library:
            continue

        if digest in recent_broll:
            projs_txt = "/".join(recent_broll[digest][:3])
            if tgt["allow_reuse"]:
                if len(tgt["reuse_reason"]) >= 4:
                    exempted_reuse_warns.append(f"{label}（近期用于: {projs_txt}；豁免理由: {tgt['reuse_reason'][:36]}）")
                else:
                    unjustified_bypass_hits.append(f"{label}（设置了 allow_cross_project_reuse 但缺少 >=4 字 reuse_reason）")
            else:
                disguise_tag = " [共享库素材伪装于 assets/own/]" if (is_own and in_shared_library) else ""
                emb_tag = " [scene.data内嵌]" if tgt["origin_tag"] == "scene_embed" else ""
                cooldown_hits.append(f"{label}（近期用于: {projs_txt}）{disguise_tag}{emb_tag}")

    metrics["cross_project_broll_retired_hits"] = retired_hits
    metrics["cross_project_broll_cooldown_hits"] = cooldown_hits
    metrics["cross_project_broll_exempted"] = exempted_reuse_warns
    if retired_hits or cooldown_hits or unjustified_bypass_hits:
        parts: list[str] = []
        if retired_hits:
            parts.append(f"已停用素材 {len(retired_hits)} 份: {'; '.join(retired_hits[:3])}")
        if cooldown_hits:
            parts.append(f"近 {DEFAULT_BROLL_COOLDOWN_PROJECTS} 片重复使用 {len(cooldown_hits)} 份: {'; '.join(cooldown_hits[:3])}")
        if unjustified_bypass_hits:
            parts.append(f"无理由绕过豁免 {len(unjustified_bypass_hits)} 份: {'; '.join(unjustified_bypass_hits[:3])}")
        checks.append(_check_item(
            "cross_project_broll_reuse",
            "broll",
            "fail",
            "跨片素材硬拦截 — " + " | ".join(parts),
            "替换为全新贴题实拍/录屏，或生成专属定制视觉图（禁止把共享库旧素材拷进 assets/own/ 绕过检查）",
        ))
    elif exempted_reuse_warns:
        checks.append(_check_item(
            "cross_project_broll_reuse",
            "broll",
            "warn",
            f"存在 {len(exempted_reuse_warns)} 份显式豁免的跨片复用素材: {'; '.join(exempted_reuse_warns[:3])}",
            "建议仅在系列续集强连贯场景保留显式豁免，其余替换为新素材",
        ))
    else:
        checks.append(_check_item(
            "cross_project_broll_reuse",
            "broll",
            "pass",
            f"跨片素材防复用校验通过（零停用素材、零伪装复用，且近 {DEFAULT_BROLL_COOLDOWN_PROJECTS} 片非自有素材零重复）",
        ))

    # 活水增量防偷懒检查（老素材允许合理搭配，但严禁 100% 吃老本，必须确有历史零使用记录的新找/新造素材真剪进成片）
    all_prior_broll = get_recent_broll_usage(
        recent_n=9999,
        ledger_path=broll_ledger_path,
        exclude_project=proj.name,
    )
    fresh_external_assets: list[dict[str, Any]] = []
    reused_external_assets: list[dict[str, Any]] = []
    seen_inc_hash: set[str] = set()
    for tgt in check_targets:
        resolved_fp = resolve_media_path(proj, tgt["raw_src"])
        if resolved_fp is None or not resolved_fp.is_file():
            continue
        try:
            digest = _sha256_path(resolved_fp).lower()
        except Exception:
            continue
        if digest in seen_inc_hash:
            continue
        seen_inc_hash.add(digest)
        raw_low = tgt["raw_src"].lower()
        is_external_dir = any(seg in raw_low for seg in ("assets/stock/", "assets/generated/", "assets/web/", "assets/broll_library/"))
        is_true_own = bool(tgt["is_own"]) and (digest not in library_hashes) and not is_external_dir
        if is_true_own:
            continue
        prior_projs = all_prior_broll.get(digest) or []
        in_library = digest in library_hashes
        lib_origin = str(library_origins.get(digest) or "").strip()
        entry = {
            "name": resolved_fp.name,
            "path": str(resolved_fp),
            "src": tgt["raw_src"],
            "prior_projects": prior_projs,
            "prior_count": len(prior_projs),
            "is_fresh": (len(prior_projs) == 0) and ((not in_library) or (lib_origin == proj.name)),
        }
        if entry["is_fresh"]:
            fresh_external_assets.append(entry)
        else:
            reused_external_assets.append(entry)

    total_ext_cnt = len(fresh_external_assets) + len(reused_external_assets)
    min_fresh_required = int(meta.get("min_fresh_materials") or (2 if duration >= 40.0 else 1))
    metrics["fresh_external_materials"] = [a["name"] for a in fresh_external_assets]
    metrics["reused_external_materials"] = [a["name"] for a in reused_external_assets]

    # 产出《本片新增素材实帧验货图》output/fresh_assets_audit.jpg（有图有真相，新找的与老库搭配一目了然）
    fresh_sheet_path = proj / "output" / "fresh_assets_audit.jpg"
    audit_pool = fresh_external_assets + reused_external_assets
    if audit_pool and not meta.get("skip_fresh_sheet"):
        try:
            tile_w, tile_h = 360, 202
            cols = min(3, len(audit_pool))
            rows = (len(audit_pool) + cols - 1) // cols
            pad, head_h, top_bar = 12, 44, 42
            gw = cols * tile_w + (cols + 1) * pad
            gh = top_bar + rows * (tile_h + head_h) + (rows + 1) * pad
            sheet_im = Image.new("RGB", (gw, gh), (15, 19, 28))
            draw = ImageDraw.Draw(sheet_im)
            try:
                f_fp = resolve_subtitle_font_path("capsule_dark")
                f_t = ImageFont.truetype(str(f_fp), 19)
                f_h = ImageFont.truetype(str(f_fp), 13)
                f_s = ImageFont.truetype(str(f_fp), 12)
            except Exception:
                f_t = f_h = f_s = ImageFont.load_default()
            draw.text(
                (pad, 10),
                f"本片素材活水增量验货图 | 全新网搜/新造 {len(fresh_external_assets)} 份 · 老库搭配 {len(reused_external_assets)} 份",
                fill=(110, 231, 183) if len(fresh_external_assets) >= min_fresh_required else (251, 191, 36),
                font=f_t,
            )
            for idx_a, a_info in enumerate(audit_pool):
                rr, cc = idx_a // cols, idx_a % cols
                x0 = pad + cc * (tile_w + pad)
                y0 = top_bar + pad + rr * (tile_h + head_h + pad)
                is_f = bool(a_info["is_fresh"])
                b_col = (52, 211, 153) if is_f else (251, 191, 36)
                h_bg = (18, 42, 34) if is_f else (55, 42, 16)
                draw.rectangle([x0, y0, x0 + tile_w, y0 + head_h], fill=h_bg)
                badge_txt = "全新获取 · 历史 0 次" if is_f else f"老库搭配 · 历史 {a_info['prior_count']} 次"
                draw.text((x0 + 6, y0 + 4), badge_txt, fill=b_col, font=f_h)
                draw.text((x0 + 6, y0 + 24), a_info["name"][:34], fill=(226, 232, 240), font=f_s)
                fp_a = Path(a_info["path"])
                frame_rgb = None
                if fp_a.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}:
                    cap_a = cv2.VideoCapture(str(fp_a))
                    if cap_a.isOpened():
                        fc = int(cap_a.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                        if fc > 10:
                            cap_a.set(cv2.CAP_PROP_POS_FRAMES, int(fc * 0.35))
                        ok_a, bgr_a = cap_a.read()
                        cap_a.release()
                        if ok_a and bgr_a is not None:
                            frame_rgb = cv2.cvtColor(cv2.resize(bgr_a, (tile_w, tile_h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                else:
                    bgr_a = cv2.imread(str(fp_a))
                    if bgr_a is not None:
                        frame_rgb = cv2.cvtColor(cv2.resize(bgr_a, (tile_w, tile_h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                if frame_rgb is not None:
                    sheet_im.paste(Image.fromarray(frame_rgb), (x0, y0 + head_h))
                draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + head_h + tile_h - 1], outline=b_col, width=2)
            fresh_sheet_path.parent.mkdir(parents=True, exist_ok=True)
            sheet_im.save(str(fresh_sheet_path), quality=88)
            metrics["fresh_assets_audit_jpg"] = str(fresh_sheet_path)
        except Exception:
            pass

    enforce_fresh = (
        bool(meta.get("require_fresh_materials"))
        or (duration >= 25.0 and total_ext_cnt > 0 and not broll_waived)
    )
    if enforce_fresh and len(reused_external_assets) > 0 and len(fresh_external_assets) == 0:
        checks.append(_check_item(
            "fresh_material_increment",
            "broll",
            "fail",
            f"防偷懒拦截：本片 {len(reused_external_assets)} 份外部素材全部复用老库存（0 份全新网搜/新造素材），禁止 100% 吃老本",
            f"老素材允许合理搭配，但本片必须至少真去网上新找或新造 {min_fresh_required} 份历史使用 0 次的高清贴题新素材剪进成片",
        ))
    elif enforce_fresh and len(fresh_external_assets) < min_fresh_required:
        checks.append(_check_item(
            "fresh_material_increment",
            "broll",
            "fail",
            f"防偷懒拦截：本片仅含 {len(fresh_external_assets)} 份全新外部素材（低于活水底线 {min_fresh_required} 份）",
            f"补充至少 {min_fresh_required - len(fresh_external_assets)} 份全新联网搜集或定制生成的高清贴题素材并剪进成片",
        ))
    else:
        checks.append(_check_item(
            "fresh_material_increment",
            "broll",
            "pass",
            f"素材活水增量通过（全新获取/新造 {len(fresh_external_assets)} 份 + 合理搭配老库 {len(reused_external_assets)} 份）",
        ))

    # 亚像素静图推镜速度硬上限 (<= 2.0%/s)
    fast_kb = [
        f"{c['id']}({c['ken_burns_rate_raw'] * 100:.2f}%/s)"
        for c in norm_clips
        if c["actual_kind"] == "photo" and float(c["ken_burns_rate_raw"]) > MAX_KEN_BURNS_RATE + 0.0005
    ]
    if fast_kb:
        checks.append(_check_item(
            "ken_burns_speed",
            "broll",
            "fail",
            f"静图推镜速度超过 2.0%/s 上限: {', '.join(fast_kb)}",
            "将 ken_burns.rate_per_sec 控制在 0.010 ~ 0.020（推荐 0.015）",
        ))
    else:
        checks.append(_check_item("ken_burns_speed", "broll", "pass", "静态配图亚像素推镜速度均在 2.0%/s 安全上限内"))

    # 外部网页截图占比硬上限（克制用图：<= 22% 最佳实践，> 35% 阻断防大面积网页刷屏）
    if visual_mix["receipt_ratio"] > 0.35:
        checks.append(_check_item(
            "receipt_ratio_cap",
            "broll",
            "fail",
            f"外部网页截图（receipt）占全片 {visual_mix['receipt_ratio']:.0%}，超过 35% 上限（易拉低高级观感）",
            "优先使用自有实拍素材与高定 SaaS 动效组件，仅在必要举证处少量点缀官网/网页截图",
        ))
    elif visual_mix["receipt_ratio"] > 0.22:
        checks.append(_check_item(
            "receipt_ratio_cap",
            "broll",
            "warn",
            f"外部网页截图占全片 {visual_mix['receipt_ratio']:.0%}（建议控制在 22% 以内，避免满屏小字）",
        ))
    else:
        checks.append(_check_item("receipt_ratio_cap", "broll", "pass", f"外部网页截图克制合规（{visual_mix['receipt_ratio']:.0%} <= 22%）"))

    # 空镜时长与防静止尾帧检查
    freeze_tail = []
    long_cutaways = []
    for c in norm_clips:
        if c["actual_kind"] == "video" and not c["loop"] and c["src_duration"] > 0.1:
            if c["trim_start"] + c["duration"] > c["src_duration"] + 0.12:
                freeze_tail.append(f"{c['id']}(需 {c['trim_start'] + c['duration']:.1f}s > 源长 {c['src_duration']:.1f}s)")
        if c["layout"] == "full" and c["duration"] > 8.5:
            long_cutaways.append(f"{c['id']}({c['duration']:.1f}s)")
    if freeze_tail:
        checks.append(_check_item(
            "broll_freeze_tail",
            "broll",
            "fail",
            f"非循环 B-roll 视频超过源片时长将导致静止尾帧: {', '.join(freeze_tail)}",
            "缩短片段时长、调小 trim_start 或开启 loop: true",
        ))
    elif long_cutaways:
        checks.append(_check_item(
            "broll_clip_duration",
            "rhythm",
            "warn",
            f"存在超过 8.5s 的单段全屏空镜: {', '.join(long_cutaways)}（建议切 2-4s 高光片段）",
        ))
    else:
        checks.append(_check_item("broll_clip_duration", "broll", "pass", "B-roll 片段时长与高光裁切安全，无静止尾帧风险"))

    # --- 3. 实拍空镜三道硬红线（占比 + 段数 + 最大空窗期）与四类画面混合制占比门禁 ---
    # 严防绕过：不再允许 AI 靠切换 production_mode=cinema_3d/pure_motion 静默免除实拍空镜；
    # 只有用户显式批准 meta.broll_waiver(approved_by_user=True, reason>=6字) 时方可豁免。
    pure_r = visual_mix["pure_code_ratio"]
    real_vid_r = visual_mix["real_video_ratio"]
    photo_r = visual_mix["photo_or_receipt_ratio"]
    person_r = visual_mix["person_talking_ratio"]
    mix_desc = f"真人 {person_r:.0%} / 真视频B-roll {real_vid_r:.0%} / 摄影与证据 {photo_r:.0%} / 纯代码 {pure_r:.0%}"
    vid_segs = int(broll_dist["real_video_segment_count"])
    max_drought = float(broll_dist["max_real_drought_sec"])
    d_span = broll_dist["max_real_drought_span"]

    if broll_waived:
        checks.append(_check_item(
            "pure_code_ratio",
            "visual_mix",
            "pass",
            f"已获用户显式实拍豁免（{broll_waiver_reason}），放行当前纯代码占比 {pure_r:.0%}",
        ))
    elif software_relax:
        checks.append(_check_item(
            "pure_code_ratio",
            "visual_mix",
            "pass",
            f"软件/概念拆解片已融入自有实机录屏与定制具象素材（真实影像占比 {visual_mix['real_visual_ratio']:.0%} >= 30%，独立素材 {used_unique} 份，跨幕明暗极性完整），豁免通用纯代码上限硬卡",
        ))
    elif duration >= 60.0 and pure_r > 0.55:
        waiver_note = "；严禁借口 pure_motion/cinema_3d 跳过实拍" if is_pure_motion else ""
        checks.append(_check_item(
            "pure_code_ratio",
            "visual_mix",
            "fail",
            f"纯代码画面占比高达 {pure_r:.0%}（长片硬上限 55%，真实影像仅 {visual_mix['real_visual_ratio']:.0%}）；构成: {mix_desc}{waiver_note}",
            "补入贴题真实视频 B-roll、自有实拍或聚焦版真实界面证据（仅用户明确要求纯 3D 时可设 meta.broll_waiver）",
        ))
    elif 20.0 <= duration < 60.0 and pure_r > 0.60:
        waiver_note = "；严禁借口 pure_motion/cinema_3d 跳过实拍" if is_pure_motion else ""
        checks.append(_check_item(
            "pure_code_ratio",
            "visual_mix",
            "fail",
            f"短片纯代码画面占比高达 {pure_r:.0%}（短片硬上限 60%，真实影像仅 {visual_mix['real_visual_ratio']:.0%}）；构成: {mix_desc}{waiver_note}",
            "补入真人出镜段、自有实机录屏或真实动态 B-roll，降低观众理解门槛",
        ))
    elif duration < 60.0 and pure_r > 0.55:
        checks.append(_check_item(
            "pure_code_ratio",
            "visual_mix",
            "warn",
            f"短片纯代码占比偏高 ({pure_r:.0%}，建议 <= 55%)；构成: {mix_desc}",
            "建议补充 1-2 段真人露脸、自有实拍或真实视频空镜",
        ))
    else:
        checks.append(_check_item("pure_code_ratio", "visual_mix", "pass", f"画面混合比例健康（{mix_desc}）"))

    # 硬红线 3a：真实实拍视频 B-roll 最低占比（无论是否配置外部 API，硬阻断不软化，杜绝零实拍借口）
    person_active_r = visual_mix["person_presence_ratio"]
    if broll_waived:
        checks.append(_check_item(
            "real_video_broll_ratio",
            "visual_mix",
            "pass",
            f"已获用户显式实拍豁免（{broll_waiver_reason}），放行真视频占比 {real_vid_r:.0%}",
        ))
    elif software_relax:
        checks.append(_check_item(
            "real_video_broll_ratio",
            "visual_mix",
            "pass",
            f"软件/概念拆解片已融入真实录屏与定制具象视觉（真实影像占比 {visual_mix['real_visual_ratio']:.0%}），豁免外部通用实拍空镜占比硬卡",
        ))
    elif duration >= 50.0:
        min_vid_r = 0.20 if person_active_r >= 0.15 else 0.25
        min_real_combined = 0.35
        if real_vid_r < min_vid_r or (person_active_r >= 0.15 and (real_vid_r + person_r) < min_real_combined):
            checks.append(_check_item(
                "real_video_broll_ratio",
                "visual_mix",
                "fail",
                f"真实动态实拍 B-roll 占比仅 {real_vid_r:.0%}（{duration:.0f}s 长片硬红线 >= {min_vid_r:.0%}；构成: {mix_desc}）",
                "必须补入贴题真实实拍视频空镜（人物情绪、办公/使用现场、真实操作画面）；若缺贴题实拍请立刻向用户预警，禁止拿无关旧空镜凑数或借口纯 3D 跳过",
            ))
        else:
            checks.append(_check_item("real_video_broll_ratio", "visual_mix", "pass", f"真实动态实拍 B-roll 占比达标（{real_vid_r:.0%} >= {min_vid_r:.0%}）"))
    elif 25.0 <= duration < 50.0:
        min_vid_r = 0.15 if person_active_r >= 0.15 else 0.20
        if real_vid_r < min_vid_r:
            checks.append(_check_item(
                "real_video_broll_ratio",
                "visual_mix",
                "fail",
                f"中短片真实动态实拍 B-roll 占比仅 {real_vid_r:.0%}（{duration:.0f}s 硬红线 >= {min_vid_r:.0%}；构成: {mix_desc}）",
                "在开场痛点、场景代入与验证段落补入真实动态实拍空镜；若缺贴题素材请提前向用户预警",
            ))
        else:
            checks.append(_check_item("real_video_broll_ratio", "visual_mix", "pass", f"中短片真实动态实拍 B-roll 占比达标（{real_vid_r:.0%} >= {min_vid_r:.0%}）"))
    elif 18.0 <= duration < 25.0:
        min_vid_r = 0.12 if person_active_r >= 0.15 else 0.15
        if real_vid_r < min_vid_r:
            checks.append(_check_item(
                "real_video_broll_ratio",
                "visual_mix",
                "fail",
                f"短视频真实动态实拍 B-roll 占比仅 {real_vid_r:.0%}（硬红线 >= {min_vid_r:.0%}）",
                "补入至少 1-2 段贴题真实实拍空镜增强生活代入感",
            ))
        else:
            checks.append(_check_item("real_video_broll_ratio", "visual_mix", "pass", f"短视频真实动态实拍 B-roll 占比达标（{real_vid_r:.0%}）"))
    else:
        checks.append(_check_item("real_video_broll_ratio", "visual_mix", "pass", f"超短片/微片段（{duration:.1f}s）真视频占比 {real_vid_r:.0%}"))

    # 硬红线 3b：真实实拍视频独立段数下限（防止只塞 1 段超长空镜敷衍了事）
    if broll_waived or duration < 18.0:
        checks.append(_check_item(
            "broll_segment_count",
            "visual_mix",
            "pass",
            "已获显式实拍豁免或属微型片段，跳过实拍段数校验" if broll_waived else f"微片段（{duration:.1f}s）实拍 {vid_segs} 段",
        ))
    elif software_relax:
        checks.append(_check_item(
            "broll_segment_count",
            "visual_mix",
            "pass",
            f"软件/概念拆解片已具 {used_unique} 份独立真实素材与跨幕明暗极性切换，豁免外部通用实拍空镜段数硬卡",
        ))
    else:
        min_segs = 4 if duration >= 50.0 else (3 if duration >= 35.0 else (2 if duration >= 22.0 else 1))
        if vid_segs < min_segs:
            checks.append(_check_item(
                "broll_segment_count",
                "visual_mix",
                "fail",
                f"真实实拍视频空镜仅 {vid_segs} 段（{duration:.0f}s 视频硬红线 >= {min_segs} 段，避免单段敷衍或纯动画干渴）",
                "在痛点建立、反差举例、节奏换气与结果验证处穿插贴题实拍空镜；缺少贴题素材时提前向用户预警",
            ))
        else:
            checks.append(_check_item(
                "broll_segment_count",
                "visual_mix",
                "pass",
                f"真实实拍视频空镜段数达标（共 {vid_segs} 段，含 {broll_dist['real_video_unique_sources']} 个独立实拍源，门槛 >= {min_segs} 段）",
            ))

    # 硬红线 3c：最大实拍空窗期限制（每隔 ~15-20s 必须让大脑回到真实世界喘口气）
    if broll_waived or duration < 25.0:
        checks.append(_check_item(
            "broll_max_drought_gap",
            "visual_mix",
            "pass",
            "已获显式实拍豁免或片长 < 25s，跳过实拍空窗期校验",
        ))
    elif software_relax:
        checks.append(_check_item(
            "broll_max_drought_gap",
            "visual_mix",
            "pass",
            "软件/概念拆解片已通过自有实机录屏、定制具象素材与跨幕明暗极性维持视觉换气，豁免外部通用实拍空窗硬卡",
        ))
    elif max_drought > 22.0:
        checks.append(_check_item(
            "broll_max_drought_gap",
            "visual_mix",
            "fail",
            f"检测到长达 {max_drought:.1f}s（{d_span[0]:.1f}–{d_span[1]:.1f}s）无任何真实实拍视频或真人画面（硬红线 <= 22.0s），易引发纯动画/纯字视觉疲劳",
            "在该空窗中段插入 3–5 秒贴题实拍空镜或人物情绪切镜，替观众大脑换气",
        ))
    elif max_drought > 18.0:
        checks.append(_check_item(
            "broll_max_drought_gap",
            "visual_mix",
            "warn",
            f"存在 {max_drought:.1f}s（{d_span[0]:.1f}–{d_span[1]:.1f}s）无实拍呼吸段（建议控制在 18s 以内）",
            "建议在长逻辑段中穿插 1 段贴题实拍空镜维持低门槛观感",
        ))
    else:
        checks.append(_check_item(
            "broll_max_drought_gap",
            "visual_mix",
            "pass",
            f"实拍空镜分布均衡，最长无实拍空窗仅 {max_drought:.1f}s（<= 18s 舒适呼吸带）",
        ))

    no_presenter = bool(meta["no_presenter"]) if "no_presenter" in meta else is_pure_motion
    if not no_presenter and duration >= 25.0 and visual_mix["person_presence_ratio"] < 0.01:
        checks.append(_check_item(
            "person_presence",
            "visual_mix",
            "warn",
            "全片 0% 真人出镜（口播视频缺少真人眼神与手势信任感；若为纯配音混剪请设 meta.no_presenter: true）",
            "在开场钩子、关键定论或收尾处安排真人 full/panel 露脸段",
        ))
    else:
        checks.append(_check_item(
            "person_presence",
            "visual_mix",
            "pass",
            (f"纯动效/3D 模式（{production_mode}）默认无出镜" if (is_pure_motion and "no_presenter" not in meta) else "无露脸模式已显式声明")
            if no_presenter
            else f"真人出镜占比正常（总在场 {visual_mix['person_presence_ratio']:.0%}）",
        ))

    # --- 4. 画面节奏与人像机位校验（完全自由色彩，仅防超长死帧与僵硬机位） ---
    static_long: list[str] = []
    for idx, sc in enumerate(scenes):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", 0.0))
        dur_sc = ed - st
        covered_by_media = any(c["start"] < ed - 0.2 and c["end"] > st + 0.2 for c in norm_clips)
        has_motion = (
            sc.get("animated") is not False
            or bool(sc.get("camera_motion"))
            or covered_by_media
        )
        if dur_sc > 9.0 and not has_motion:
            lbl = _scene_label(sc, idx)
            static_long.append(f"scene {idx} ({lbl} {st:.1f}-{ed:.1f}s, {dur_sc:.1f}s)")
    if static_long:
        checks.append(_check_item("static_stretch", "rhythm", "fail", f"存在超过 9 秒且显式静止的幕: {'; '.join(static_long)}", "拆分场景、补入 media_clips 或在自由画面内加入节奏演进"))
    else:
        checks.append(_check_item("static_stretch", "rhythm", "pass", "所有场景节奏紧凑，无超长死帧"))

    meta = storyboard.get("meta") or {}
    has_presenter = (not bool(meta.get("no_presenter", False))) and (
        bool(storyboard.get("person")) or (proj / "cut.mp4").is_file()
    )
    person_kfs = (
        sorted(storyboard.get("person") or [{"t": 0.0, "mode": "full"}], key=lambda x: float(x.get("t", 0.0)))
        if has_presenter
        else [{"t": 0.0, "mode": "hidden"}]
    )
    person_modes = {str(k.get("mode", "pip")) for k in person_kfs}
    punch_zooms = [k for k in person_kfs if float(k.get("zoom", 1.0)) > 1.02]
    longest_pip = 0.0
    flickers: list[str] = []
    for i, kf in enumerate(person_kfs):
        t0 = float(kf.get("t", 0.0))
        t1 = float(person_kfs[i + 1]["t"]) if i + 1 < len(person_kfs) else duration
        seg_d = t1 - t0
        if kf.get("mode") == "pip":
            longest_pip = max(longest_pip, seg_d)
        if 0 < seg_d < 0.7:
            flickers.append(f"{t0:.2f}-{t1:.2f}s ({kf.get('mode')})")
    metrics["person_keyframes"] = len(person_kfs)
    metrics["person_modes"] = sorted(person_modes)
    metrics["punch_zoom_count"] = len(punch_zooms)
    metrics["longest_pip_sec"] = round(longest_pip, 2)

    if duration >= 60.0 and longest_pip > 48.0 and len(person_kfs) <= 3:
        checks.append(_check_item(
            "camera_rigidity",
            "camera",
            "fail",
            f"单机位小窗连续僵滞 {longest_pip:.1f}s 且全片仅 {len(person_kfs)} 次机位调度，缺乏镜头呼吸",
            "按内容情绪交替调度全屏/左侧竖屏主讲舱/全幅隐藏/微推镜",
        ))
    else:
        checks.append(_check_item("camera_rigidity", "camera", "pass", f"机位调度自然呼吸（{len(person_kfs)} 节点，微推镜 {len(punch_zooms)} 次，模式 {sorted(person_modes)}）"))

    if flickers:
        checks.append(_check_item("camera_flicker", "camera", "fail", f"存在极短人像闪现片段 (<0.7s): {', '.join(flickers)}"))
    else:
        checks.append(_check_item("camera_flicker", "camera", "pass", "机位切换无异常闪现"))

    # 镜头推进/拉远/多关键帧运镜与实测演进覆盖率检测（严禁奖励无目标的 dolly_drift / settle_push 伪动态）
    active_motion_modes = {
        "directed", "pan_push", "pan_zoom", "keyframes", "pull_reveal",
    }
    legacy_targeted_modes = {"push_in", "pull_out", "macro_focus"}
    # 同步执行铁闸 1 代码静态扫雷，防止伪动态/飘忽特效混过 plan QA
    if isinstance(gate1_result, dict) and isinstance(gate1_result.get("checks"), list):
        gate1_res = gate1_result
    else:
        gate1_res = run_gate1_static_code_audit(proj, storyboard)
    metrics["anti_slop_gate1"] = {
        "status": gate1_res["status"],
        "fail_count": gate1_res["fail_count"],
        "warn_count": gate1_res["warn_count"],
    }
    for g1c in gate1_res["checks"]:
        if g1c["severity"] in ("fail", "warn"):
            checks.append(_check_item(g1c["id"], "anti_slop", g1c["severity"], g1c["detail"], g1c.get("fix_hint", "")))

    motion_audit_path = proj / "output" / "motion_audit.json"
    motion_audit: dict[str, Any] | None = None
    sb_file = proj / "storyboard.json"
    if motion_audit_path.is_file():
        try:
            ma_data = json.loads(motion_audit_path.read_text(encoding="utf-8"))
            if isinstance(ma_data, dict):
                ma_vhash = str(ma_data.get("visual_hash") or "")
                if ma_vhash:
                    if ma_vhash == compute_visual_hash(proj, storyboard):
                        motion_audit = ma_data
                else:
                    sb_mtime = sb_file.stat().st_mtime if sb_file.is_file() else 0.0
                    js_file = proj / "scenes.js"
                    js_mtime = js_file.stat().st_mtime if js_file.is_file() else 0.0
                    if motion_audit_path.stat().st_mtime + 1e-3 >= max(sb_mtime, js_mtime):
                        motion_audit = ma_data
        except Exception:
            motion_audit = None
    verified_moving_ids = {
        str(item.get("scene_id") or "")
        for item in ((motion_audit or {}).get("scenes") or [])
        if isinstance(item, dict) and float(item.get("evolution_ratio", item.get("max_change_ratio")) or 0.0) >= 0.008
    }
    accept_gate3_moving_ids: set[str] = set()
    acc_audit_path = proj / "output" / "acceptance_audit.json"
    if acc_audit_path.is_file():
        try:
            acc_audit = json.loads(acc_audit_path.read_text(encoding="utf-8"))
            if isinstance(acc_audit, dict):
                acc_vh = str(acc_audit.get("visual_hash") or "")
                if acc_vh and acc_vh == compute_visual_hash(proj, storyboard):
                    verdicts = ((acc_audit.get("gates") or {}).get("gate3") or {}).get("scene_verdicts") or []
                    for v in verdicts:
                        if isinstance(v, dict) and float(v.get("max_diff") or 0.0) >= 0.005:
                            sid_v = str(v.get("scene_id") or "").strip()
                            if sid_v:
                                accept_gate3_moving_ids.add(sid_v)
        except Exception:
            accept_gate3_moving_ids = set()

    camera_cues = normalize_camera_track(storyboard)
    metrics["focus_zoom_count"] = len(camera_cues)
    eval_scenes = [
        sc for sc in scenes
        if any(sc.get(k) for k in ("renderer", "component", "scene", "html", "html_src", "template"))
        and sc.get("template") not in ("none", "chapter_bumper")
        and not sc.get("no_edit")
        and str(sc.get("id") or sc.get("renderer") or "").strip() not in meta_no_edit_ids
        and (float(sc.get("end", 0.0)) - float(sc.get("start", 0.0))) >= 1.2
    ]
    dynamic_count = 0
    for sc in eval_scenes:
        st_s = float(sc.get("start", 0.0))
        ed_s = float(sc.get("end", 0.0))
        tpl_s = str(sc.get("template") or "").strip()
        s_data = sc.get("data") if isinstance(sc.get("data"), dict) else {}
        cm_raw = sc.get("camera_motion")
        cm_kind = str(cm_raw.get("kind") if isinstance(cm_raw, dict) else (cm_raw or "")).strip().lower()
        has_targeted_legacy = cm_kind in legacy_targeted_modes and isinstance(cm_raw, dict) and (
            isinstance(cm_raw.get("focus"), (list, tuple)) or isinstance(cm_raw.get("target"), (list, tuple))
        )
        has_cam = (
            cm_kind in active_motion_modes
            or has_targeted_legacy
            or (isinstance(cm_raw, dict) and bool(cm_raw.get("stops")))
            or bool(sc.get("has_directed_camera"))
        )
        if not has_cam and str(sc.get("id") or "") in verified_moving_ids:
            has_cam = True
        if not has_cam:
            for cc in camera_cues:
                if min(ed_s, float(cc["t_out_end"])) - max(st_s, float(cc["at"])) >= 0.15 and float(cc["zoom"]) > 1.05:
                    has_cam = True
                    break
        if not has_cam and isinstance(s_data.get("zoom_handoff"), dict):
            has_cam = True
        if not has_cam and tpl_s in ("parallax_wall_hero", "spatial_carousel_deck_3d", "orbit_3d_ring"):
            has_cam = True
        if not has_cam and tpl_s == "timeline_graph_flow" and isinstance(s_data.get("camera"), dict) and s_data["camera"].get("follow"):
            has_cam = True
        if not has_cam:
            for nc in norm_clips:
                nc_st = float(nc.get("start", 0.0))
                nc_ed = float(nc.get("end", 0.0))
                if min(ed_s, nc_ed) - max(st_s, nc_st) < 0.4:
                    continue
                if len(nc.get("keys") or nc.get("box_keys") or []) >= 2:
                    has_cam = True
                    break
                if float(nc.get("ken_burns_rate", 0.0)) >= 0.012:
                    has_cam = True
                    break
        if has_cam:
            dynamic_count += 1

    motion_cov = dynamic_count / len(eval_scenes) if eval_scenes else None
    metrics["camera_motion_coverage"] = round(motion_cov, 3) if motion_cov is not None else None
    metrics["camera_scenes_evaluated"] = len(eval_scenes)
    if motion_cov is None:
        checks.append(_check_item("camera_motion_coverage", "camera", "warn",
                                  "无适用镜头，运镜覆盖率未测"))
    else:
        min_cov = 0.70 if is_pure_motion else 0.60
        cov_sev = "warn" if motion_cov < min_cov else "pass"
        cov_hint = (
            "纯动效/3D 模式下建议 >= 70% 场景具备显式运镜、镜头推拉或实测像素动态变化，杜绝静态 PPT"
            if (is_pure_motion and cov_sev != "pass")
            else ""
        )
        checks.append(_check_item(
            "camera_motion_coverage", "camera", cov_sev,
            f"显式运镜/实测动态覆盖 {dynamic_count}/{len(eval_scenes)} 幕 ({motion_cov:.0%}，当前片型 {production_mode} 门槛 >= {min_cov:.0%})，脚本内动作与叙事效果需审看实帧",
            cov_hint,
        ))

    # --- 4a-2. 开场注意力钩子与实测静态 PPT 冻结硬门禁 ---
    if scenes:
        first_sc = scenes[0]
        first_id = str(first_sc.get("id") or first_sc.get("renderer") or "s01").strip()
        if not first_sc.get("no_edit") and first_id not in meta_no_edit_ids:
            att0 = first_sc.get("attention") if isinstance(first_sc.get("attention"), dict) else {}
            has_att0 = bool(any(att0.values()) and att0.get("expect") and att0.get("after"))
            has_cue0 = bool(first_sc.get("speech_cues"))
            cm0 = first_sc.get("camera_motion")
            has_cm0 = bool(cm0 and cm0 != "none")
            has_focus0 = any(float(cc["at"]) < float(first_sc.get("end", 3.0)) for cc in camera_cues)
            if (proj / "visual_script.json").is_file() and not has_att0:
                checks.append(_check_item(
                    "opening_hook_gate", "editorial", "fail",
                    f"开场第一幕 ({first_sc.get('id', 's01')}) 缺少完整的视觉注意力钩子规划（attention），易沦为静态开屏",
                    "补全第一幕的 attention（expect/focus/before/cue/after/handoff）并重新编译",
                ))
            elif not (has_att0 or has_cue0 or has_cm0 or has_focus0):
                checks.append(_check_item(
                    "opening_hook_gate", "editorial", "warn",
                    f"开场第一幕 ({first_sc.get('id', 's01')}) 未配置开场动作锚点或推进运镜，前几秒抓力偏弱",
                    "为首幕配置 attention + speech_cues 或 camera_motion / camera_track 推进",
                ))
            else:
                checks.append(_check_item("opening_hook_gate", "editorial", "pass", "开场首幕具备视觉注意力钩子与动态推进配置"))

    if motion_audit is not None:
        frozen_raw = [str(x) for x in (motion_audit.get("frozen_scenes") or [])]
        frozen_overridden = [sid for sid in frozen_raw if sid in accept_gate3_moving_ids]
        frozen = [sid for sid in frozen_raw if sid not in accept_gate3_moving_ids]
        metrics["motion_audit"] = {
            "checked_scenes": len(motion_audit.get("scenes") or []),
            "frozen_count": len(frozen),
            "frozen_scenes": frozen,
            "gate3_motion_confirmed": frozen_overridden,
        }
        if frozen:
            checks.append(_check_item(
                "attention_motion_alive", "motion", "fail",
                f"实测有 {len(frozen)} 幕开场、主动作或幕内演进几乎静止（像素变化 < 0.5%，疑似静态 PPT）：{', '.join(frozen[:6])}",
                "检查对应幕的 ctx.cue() / 镜头推进 / 画面重排是否真正随时间变化，并重跑 preflight 复测实帧",
            ))
        elif motion_audit.get("scenes"):
            extra = (
                f"（其中 {len(frozen_overridden)} 幕经铁闸 3 4fps 真实光流复核非静止: {', '.join(frozen_overridden[:4])}）"
                if frozen_overridden else ""
            )
            checks.append(_check_item(
                "attention_motion_alive", "motion", "pass",
                f"共 {len(motion_audit['scenes'])} 幕通过开场、主动作或幕内演进抽检{extra}",
            ))

    # --- 4b. 剪辑手法克制与粗剪接缝校验（融合 Editing Craft / kelip-edit 统计红线） ---
    short_text_scenes: list[str] = []
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        scene_id = str(sc.get("id") or sc.get("renderer") or "").strip()
        if bool(sc.get("montage", False)) or bool(sc.get("no_edit", False)) or scene_id in meta_no_edit_ids:
            continue
        sc_dur = float(sc.get("end", 0.0)) - float(sc.get("start", 0.0))
        if sc_dur < 1.0:
            lbl_sc = str(sc.get("template") or sc.get("id") or sc.get("renderer") or "free_canvas")
            short_text_scenes.append(f"scene {i} ({lbl_sc} {sc_dur:.2f}s)")
    if short_text_scenes:
        checks.append(_check_item(
            "editorial_text_dwell",
            "rhythm",
            "warn",
            f"存在停留不足 1.0s 的图文场景: {'; '.join(short_text_scenes[:5])}",
            "头部作者 91–93% 字/图至少停留 1.0s（中位 3.1–3.4s）；延长镜头或将快切蒙太奇标 montage: true",
        ))
    else:
        checks.append(_check_item("editorial_text_dwell", "rhythm", "pass", "全部图文场景停留均 ≥ 1.0s，阅读窗口充足"))

    trn_scenes = []
    for sc in scenes:
        tr = sc.get("enter_transition")
        tr_k = tr.get("kind", "") if isinstance(tr, dict) else (str(tr) if isinstance(tr, str) else "")
        if tr_k and tr_k.lower() not in ("none", "hard", "cut"):
            trn_scenes.append(tr_k)
    trn_ratio = len(trn_scenes) / max(1, len(scenes))
    metrics["transition_ratio"] = round(trn_ratio, 3)
    if len(scenes) >= 4 and trn_ratio > 0.45:
        checks.append(_check_item(
            "editorial_transition_restraint",
            "rhythm",
            "warn",
            f"可见转场占比偏高 ({trn_ratio:.0%}, {len(trn_scenes)}/{len(scenes)} 镜)",
            "头部作者换镜头 87–95% 采用干脆硬切，可见转场仅占 5–13%；请仅在大章节明暗翻转或共享形变处保留转场",
        ))
    else:
        checks.append(_check_item("editorial_transition_restraint", "rhythm", "pass", f"转场使用克制（可见转场占比 {trn_ratio:.0%}，以硬切为主）"))

    try:
        from .editorial import check_edit_plan as _check_edit_plan, extract_project_seams as _extract_seams

        seams, _ = _extract_seams(proj, w0=0.0, w1=duration)
        if seams and has_presenter:
            cut_times = sorted(
                {round(float(s.get("start", 0.0)), 3) for s in scenes}
                | {round(float(c["start"]), 3) for c in norm_clips}
                | {round(float(k.get("t", 0.0)), 3) for k in person_kfs}
            )
            exposed_seams: list[str] = []
            for s_t in seams:
                pm = str(_person_kf_at(person_kfs, s_t).get("mode", "full"))
                if pm != "hidden" and not any(abs(ct - s_t) <= 0.10 for ct in cut_times):
                    exposed_seams.append(f"{s_t:.2f}s")
            metrics["roughcut_seams_total"] = len(seams)
            metrics["roughcut_seams_exposed"] = exposed_seams
            if exposed_seams:
                checks.append(_check_item(
                    "editorial_seam_cover",
                    "camera",
                    "warn",
                    f"检测到 {len(exposed_seams)}/{len(seams)} 处粗剪接缝处主讲人可见且无切镜掩盖: {', '.join(exposed_seams[:6])}",
                    "在接缝帧放换素材、Punch Zoom (zoom 1.14) 或隐藏人像盖住摄像头跳帧",
                ))
            else:
                checks.append(_check_item("editorial_seam_cover", "camera", "pass", f"全部 {len(seams)} 处粗剪接缝均已安全掩盖"))

        declared_style = str(meta.get("editing_style") or "").strip()
        if declared_style and (proj / "storyboard.json").is_file():
            ed_res = _check_edit_plan(proj / "storyboard.json", style=declared_style, project_dir=proj)
            ed_rows = [
                {"measure": r["measure"], "plan": r["plan_txt"], "ref": r["ref_txt"], "status": r["status"]}
                for r in ed_res["rows"]
            ]
            metrics["editorial_audit"] = {
                "style": ed_res["style"],
                "style_name": ed_res["style_name"],
                "rows": ed_rows,
            }
            deviations = [
                f"{r['measure']}={r['plan']}({r['status']}，参考{r['ref']})"
                for r in ed_rows
                if r["status"] in ("偏多", "偏少")
            ]
            if len(deviations) >= 3:
                checks.append(_check_item(
                    "editorial_rhythm",
                    "rhythm",
                    "warn",
                    f"对照 {ed_res['style_name']} 节奏基准有 {len(deviations)} 项偏离: {'; '.join(deviations[:3])}",
                    f"参考 {declared_style} 节奏密度适当增减镜头切分、停留时长或主讲人回归频率",
                ))
            else:
                checks.append(_check_item(
                    "editorial_rhythm",
                    "rhythm",
                    "pass",
                    f"对照 {ed_res['style_name']} 节奏基准整体吻合（仅 {len(deviations)} 项轻度偏离）",
                ))
    except Exception:
        pass

    # --- 5. 字幕质量与错别字巡检 ---
    overlong_subs = [f"#{i}:{s['text']}" for i, s in enumerate(subtitles) if _char_count(str(s.get("text", ""))) > 16]
    extra_blacklist = [str(w).strip() for w in (meta.get("typo_blacklist") or []) if str(w).strip()]
    active_blacklist = list(dict.fromkeys([*_ASR_TYPO_BLACKLIST, *extra_blacklist]))
    typo_hits = []
    overlap_subs = 0
    prev_e = 0.0
    for i, s in enumerate(subtitles):
        txt = str(s.get("text", "")).strip()
        for bad in active_blacklist:
            if bad in txt:
                typo_hits.append(f"#{i} '{bad}' in '{txt}'")
        st_s, ed_s = float(s["start"]), float(s["end"])
        if st_s < prev_e - 0.03:
            overlap_subs += 1
        prev_e = max(prev_e, ed_s)
    metrics["subtitle_count"] = len(subtitles)
    metrics["typo_hits"] = typo_hits

    if typo_hits:
        checks.append(_check_item("subtitle_typos", "subtitle", "fail", f"字幕中检测到疑似未纠错同音错别字: {'; '.join(typo_hits[:5])}", "在 storyboard.json 的 subtitle_overrides 中逐条修正"))
    else:
        checks.append(_check_item("subtitle_typos", "subtitle", "pass", f"全部 {len(subtitles)} 条字幕通过高频错别字巡检"))

    if overlong_subs:
        checks.append(_check_item("subtitle_length", "subtitle", "warn", f"有 {len(overlong_subs)} 条字幕超过 16 汉字: {overlong_subs[:3]}"))
    else:
        checks.append(_check_item("subtitle_length", "subtitle", "pass", "所有字幕长度控制在 16 字安全区内"))

    if overlap_subs > 0:
        checks.append(_check_item("subtitle_overlap", "subtitle", "warn", f"检测到 {overlap_subs} 处字幕时间戳轻微重叠"))
    else:
        checks.append(_check_item("subtitle_overlap", "subtitle", "pass", "字幕时间轴严格非重叠"))

    # --- 6. 音乐与音效规划检查 ---
    pause_windows = resolve_pause_windows(proj)
    bgm_plan = resolve_bgm_plan(storyboard, duration, pause_windows=pause_windows)
    sfx_events = build_sfx_events(storyboard, duration, project_dir=proj, pause_windows=pause_windows)
    # 按独立音效簇统计密度（微爆发 steps 与复合层 layers 共享 group_id 计为 1 簇，与 audio_qa.sfx_density_budget 口径一致）
    sfx_cluster_ids = {
        f"grp:{ev['group_id']}" if ev.get("group_id") else f"solo:{idx_e}"
        for idx_e, ev in enumerate(sfx_events)
    }
    sfx_clusters = len(sfx_cluster_ids)
    sfx_per_min = sfx_clusters / max(duration / 60.0, 0.1)
    sfx_counts = Counter(e["name"] for e in sfx_events)
    sfx_unique = len(sfx_counts)
    sfx_top_name, sfx_top_cnt = sfx_counts.most_common(1)[0] if sfx_counts else ("", 0)
    sfx_top_ratio = (sfx_top_cnt / len(sfx_events)) if sfx_events else 0.0
    sfx_max_gain = max((float(e["gain"]) for e in sfx_events), default=0.0)

    metrics["bgm_segments_plan"] = len(bgm_plan)
    metrics["bgm_styles"] = [b["style"] for b in bgm_plan]
    metrics["sfx_count"] = len(sfx_events)
    metrics["sfx_clusters"] = sfx_clusters
    metrics["sfx_per_min"] = round(sfx_per_min, 1)
    metrics["sfx_unique_types"] = sfx_unique
    metrics["sfx_top_ratio"] = round(sfx_top_ratio, 3)
    metrics["sfx_max_gain"] = round(sfx_max_gain, 4)

    if not bgm_plan:
        checks.append(_check_item("bgm_enabled", "audio", "warn", "未配置背景音乐 BGM"))
    else:
        checks.append(_check_item("bgm_enabled", "audio", "pass", f"已适配 {len(bgm_plan)} 段背景音乐: {[b['style'] for b in bgm_plan]}"))

    if len(sfx_events) >= 6 and (sfx_unique < 3 or sfx_top_ratio > 0.50):
        checks.append(_check_item(
            "sfx_diversity",
            "audio",
            "warn",
            f"动效音效偏单一（仅 {sfx_unique} 类，'{sfx_top_name}' 占比 {sfx_top_ratio:.0%}）",
            "按画面材质与情绪区分使用 wood_tap / soft_thud / paper_rustle / camera_shutter / strike_slash / warm_swell 等不同质感音效",
        ))
    else:
        checks.append(_check_item("sfx_diversity", "audio", "pass", f"动效音色多样化达标（{sfx_unique} 类质感，最高单类占比 {sfx_top_ratio:.0%}）"))

    if sfx_max_gain > 0.36:
        checks.append(_check_item(
            "sfx_balance",
            "audio",
            "warn",
            f"动效最大混音增益偏高 ({sfx_max_gain:.2f} > 0.36)，存在喧宾夺主盖过人声的风险",
            "降低 audio.sfx_volume 至 0.18~0.24 或保持默认 balanced 人声优先模式",
        ))
    else:
        checks.append(_check_item("sfx_balance", "audio", "pass", f"动效音量克制位于人声之后（最大增益 {sfx_max_gain:.2f}）"))

    # 检查项目专属音效目录 assets/sfx/sfx_credits.json 的商用许可证与署名提示
    sfx_credits_file = proj / "assets" / "sfx" / "sfx_credits.json"
    if sfx_credits_file.is_file():
        try:
            cred_rows = json.loads(sfx_credits_file.read_text(encoding="utf-8"))
            if isinstance(cred_rows, list) and cred_rows:
                nc_hits = [
                    f"{r.get('file')} ({r.get('license')})"
                    for r in cred_rows
                    if isinstance(r, dict) and "NC" in str(r.get("license", "")).upper()
                ]
                by_hits = [
                    f"{r.get('file')} -> {r.get('credit_note')}"
                    for r in cred_rows
                    if isinstance(r, dict) and r.get("attribution_required") and "NC" not in str(r.get("license", "")).upper()
                ]
                metrics["sfx_credits_count"] = len(cred_rows)
                if nc_hits:
                    checks.append(_check_item(
                        "sfx_license",
                        "audio",
                        "warn",
                        f"项目自定义音效包含非商用许可 (BY-NC): {'; '.join(nc_hits[:4])}",
                        "商用发布前请使用 `make_video.py sfx search ... --license cc0` 或 `--license by` 替换",
                    ))
                elif by_hits:
                    checks.append(_check_item(
                        "sfx_license",
                        "audio",
                        "pass",
                        f"项目自定义音效许可安全（含 {len(by_hits)} 条 CC-BY 需署名，已登记于 sfx_credits.json）",
                    ))
                else:
                    checks.append(_check_item("sfx_license", "audio", "pass", f"项目自定义音效 {len(cred_rows)} 条均为免署名商用许可 (CC0/Mixkit)"))
        except Exception:
            pass

    # --- 7 & 8. 成片物理、帧亮度、音频响度与剪映多轨完整性门禁（mode == "full"） ---
    if mode == "full":
        final_mp4 = proj / "output" / "final.mp4"
        stage_mp4 = proj / "output" / "assets" / "stage_clean.mp4"
        if not final_mp4.is_file():
            checks.append(_check_item("final_exists", "render", "fail", f"缺少成片文件: {final_mp4}"))
        else:
            finfo = probe_video(final_mp4)
            metrics["final_probe"] = finfo
            f_dur = float(finfo["duration"])
            drift = abs(f_dur - duration)
            if finfo["width"] != cw or finfo["height"] != ch:
                checks.append(_check_item("final_resolution", "render", "fail", f"成片分辨率异常: {finfo['width']}x{finfo['height']}，要求 {cw}x{ch}"))
            else:
                orient = "9:16 竖屏" if is_portrait else "16:9 横屏"
                checks.append(_check_item("final_resolution", "render", "pass", f"成片规格正确: {cw}x{ch} ({orient}) @ {finfo['fps']}fps"))

            if drift > 0.5:
                checks.append(_check_item("duration_drift", "render", "fail", f"成片时长漂移 {drift:.2f}s (成片 {f_dur:.2f}s vs cut.mp4 {duration:.2f}s)"))
            else:
                checks.append(_check_item("duration_drift", "render", "pass", f"成片时长精准对齐（误差 {drift:.2f}s）"))

            if not finfo["has_audio"]:
                checks.append(_check_item("final_audio", "audio", "fail", "成片缺少音轨"))
            else:
                vol, max_gap = _volume_and_silence_stats(final_mp4)
                metrics["audio_volume"] = vol
                metrics["max_silence_gap"] = max_gap
                mean_db, max_db = vol["mean_db"], vol["max_db"]
                if mean_db is None or mean_db < -35.0:
                    checks.append(_check_item("audio_loudness", "audio", "fail", f"成片音轨平均响度过低或无声: {mean_db} dB"))
                elif mean_db > -7.0:
                    checks.append(_check_item("audio_loudness", "audio", "warn", f"成片平均响度偏高: {mean_db} dB"))
                else:
                    checks.append(_check_item("audio_loudness", "audio", "pass", f"音轨响度达标（mean={mean_db} dB, peak={max_db} dB）"))

                if max_db is not None and max_db > -0.05:
                    checks.append(_check_item("audio_clipping", "audio", "warn", f"音频峰值接近削波上限 ({max_db} dB)"))
                else:
                    checks.append(_check_item("audio_clipping", "audio", "pass", f"音频峰值安全无破音 ({max_db} dB)"))

                if max_gap > 2.2:
                    checks.append(_check_item("audio_silence_gap", "audio", "warn", f"检测到最长 {max_gap}s 的异常静音空档"))
                else:
                    checks.append(_check_item("audio_silence_gap", "audio", "pass", f"无异常死寂停顿（最长静默 {max_gap}s）"))

                voice_wav = proj / "output" / "assets" / "voice_mastered.wav"
                if voice_wav.is_file():
                    v_arr = _read_audio_stereo_f32(voice_wav)
                    v_stats = _measure_mono_voice_stats(v_arr[:, 0])
                    metrics["voice_mastered_stats"] = v_stats
                    # 排除无停顿单频测试信号，拦截真实人声底噪被母带放大或严重沙沙噪声
                    if v_stats["noise_p05_db"] > -28.0 and v_stats["snr_db"] < 18.0:
                        checks.append(_check_item(
                            "voice_noise_floor",
                            "audio",
                            "fail",
                            f"增强后人声底噪偏高且信噪比不足（底噪 p05={v_stats['noise_p05_db']}dB, SNR={v_stats['snr_db']}dB）",
                            "检查原片录音底噪与 audio.voice_denoise 配置，严禁过度压缩抬高底噪",
                        ))
                    else:
                        checks.append(_check_item(
                            "voice_noise_floor",
                            "audio",
                            "pass",
                            f"人声底噪干净健康（有效说话={v_stats['speech_rms_db']}dB, 底噪p05={v_stats['noise_p05_db']}dB, SNR={v_stats['snr_db']}dB）",
                        ))

            luma_map = _sample_frame_luma(final_mp4, f_dur)
            metrics["frame_luma"] = luma_map
            bad_frames = [f"{k}:{v}" for k, v in luma_map.items() if v < _BLACK_YAVG or v > _WHITE_YAVG]
            if len(luma_map) < len(_FRAME_POSITIONS):
                checks.append(_check_item("frame_decode", "render", "fail", f"仅成功解码 {len(luma_map)}/{len(_FRAME_POSITIONS)} 个抽检帧，文件可能损坏"))
            elif bad_frames:
                checks.append(_check_item("frame_luma", "render", "fail", f"抽检到异常死黑或全白崩坏帧: {', '.join(bad_frames)}"))
            else:
                checks.append(_check_item("frame_luma", "render", "pass", f"全片 6 节点帧解码与亮度正常: {luma_map}"))

            aes_stats = _audit_visual_aesthetics(final_mp4)
            metrics["aesthetic_audit"] = aes_stats
            if aes_stats["flash_spikes"] > 0:
                checks.append(_check_item(
                    "flash_glitches",
                    "aesthetic",
                    "warn",
                    f"检测到 {aes_stats['flash_spikes']} 处瞬时亮度暴冲闪帧",
                    "参照 docs/aesthetic-bible.md 禁用全屏闪白与突兀明暗跳切，改用平滑柔焦过渡",
                ))
            else:
                checks.append(_check_item("flash_glitches", "aesthetic", "pass", "光学连贯性健康：闪帧 = 0，无刺眼亮度突刺"))

            if aes_stats["mean_saturation"] > 115.0 or aes_stats["neon_pixel_ratio"] > 0.20:
                checks.append(_check_item(
                    "color_restraint",
                    "aesthetic",
                    "warn",
                    f"画面色彩饱和度偏高（mean_sat={aes_stats['mean_saturation']}/255，高饱和像素={aes_stats['neon_pixel_ratio']:.1%}）",
                    "适当收束背景与点缀色饱和度，让主视觉层次更耐看",
                ))
            else:
                checks.append(_check_item(
                    "color_restraint",
                    "aesthetic",
                    "pass",
                    f"高定色彩克制达标（平均饱和度 {aes_stats['mean_saturation']}/255，高饱和占比 {aes_stats['neon_pixel_ratio']:.1%}）",
                ))

        if not stage_mp4.is_file():
            checks.append(_check_item("stage_clean_exists", "render", "fail", f"缺少纯净舞台底轨: {stage_mp4}"))
        else:
            checks.append(_check_item("stage_clean_exists", "render", "pass", f"纯净舞台底轨完整存在 ({stage_mp4.stat().st_size // 1024} KB)"))

        jy_root = proj / "output" / "jianying_draft"
        draft_jsons = list(jy_root.glob("*/draft_content.json")) if jy_root.exists() else []
        if not draft_jsons:
            checks.append(_check_item("jianying_draft", "deliverable", "warn", "尚未检测到本地剪映专业版草稿备份，请使用 --with-draft 导出"))
        else:
            try:
                draft_data = json.loads(draft_jsons[0].read_text(encoding="utf-8"))
                mats = draft_data.get("materials") or {}
                missing_mats = []
                for m_group in ("videos", "audios"):
                    for item in mats.get(m_group) or []:
                        mp = item.get("path")
                        if mp and not Path(mp).is_file():
                            missing_mats.append(mp)
                v_tracks = [tr for tr in (draft_data.get("tracks") or []) if tr.get("type") == "video"]
                metrics["jianying_video_tracks"] = len(v_tracks)
                if missing_mats:
                    checks.append(_check_item("jianying_draft", "deliverable", "fail", f"剪映草稿引用的素材文件缺失: {missing_mats[:2]}"))
                elif norm_clips and len(v_tracks) < 3:
                    checks.append(_check_item("jianying_draft", "deliverable", "fail", f"分镜含 {len(norm_clips)} 段 media_clips，但剪映草稿仅 {len(v_tracks)} 条视频轨，缺少独立 B-roll 轨"))
                else:
                    checks.append(_check_item(
                        "jianying_draft",
                        "deliverable",
                        "pass",
                        f"剪映草稿结构与全部引用素材校验通过（{draft_jsons[0].parent.name}，{len(v_tracks)} 条视频轨）",
                    ))
            except Exception as exc:
                checks.append(_check_item("jianying_draft", "deliverable", "fail", f"剪映草稿 JSON 解析失败: {exc}"))

    # B-6：接入 Track D 的 audio_qa.run_audio_checks（优雅降级保护）
    try:
        from .audio_qa import run_audio_checks as _run_audio_checks  # type: ignore[import-not-found]
    except Exception:
        _run_audio_checks = None
    if _run_audio_checks is not None:
        final_candidate = (proj / "output" / "final.mp4") if mode == "full" else None
        try:
            extra_audio_checks = _run_audio_checks(proj, storyboard, final_candidate)
            if isinstance(extra_audio_checks, list):
                existing_ids = {c.get("id") for c in checks}
                for item in extra_audio_checks:
                    if not isinstance(item, dict):
                        continue
                    norm_item = dict(item)
                    if "id" not in norm_item and "check_id" in norm_item:
                        norm_item["id"] = norm_item["check_id"]
                    if norm_item.get("severity") in ("pass", "warn", "fail") and norm_item.get("id") not in existing_ids:
                        checks.append(norm_item)
                        existing_ids.add(norm_item["id"])
        except Exception as exc:
            checks.append(_check_item("audio_qa_hook", "audio", "warn", f"audio_qa 扩展检查执行异常: {exc}"))

    fails = [c for c in checks if c["severity"] == "fail"]
    warns = [c for c in checks if c["severity"] == "warn"]
    score = max(0, 100 - len(fails) * 15 - len(warns) * 3)
    status = "pass" if len(fails) == 0 else "fail"

    report = {
        "status": status,
        "score": score,
        "fail_count": len(fails),
        "warn_count": len(warns),
        "pass_count": sum(1 for c in checks if c["severity"] == "pass"),
        "metrics": metrics,
        "checks": checks,
    }
    out_dir = proj / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / ("qa_preflight.json" if mode == "plan" else "qa_report.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["report_path"] = str(report_path)

    if strict and status != "pass":
        summary = "\n".join(f"  ✗ [{c['id']}] {c['detail']}" for c in fails)
        raise RuntimeError(f"QA 自动验收未通过（得分 {score}/100，{len(fails)} 项阻断）：\n{summary}\n详情见: {report_path}")
    return report


def _said_around(subtitles: list[dict[str, Any]], t: float) -> str:
    hits = [s["text"] for s in subtitles if float(s["start"]) - 0.5 <= t <= float(s["end"]) + 0.5]
    return " / ".join(hits[:2]) if hits else ""


def _person_label_at(storyboard: dict[str, Any], t: float) -> str:
    kfs = sorted(storyboard.get("person") or [{"t": 0.0, "mode": "full"}], key=lambda x: float(x.get("t", 0.0)))
    cur = _person_kf_at(kfs, t)
    mode = str(cur.get("mode", "full"))
    z = float(cur.get("zoom", 1.0))
    return f"{mode}@{z:.2f}x" if z > 1.02 else mode


def _active_media_tags_at(norm_clips: list[dict[str, Any]], t: float) -> list[str]:
    tags: list[str] = []
    for c in norm_clips:
        if c["start"] <= t <= c["end"]:
            fname = Path(c["src_raw"]).name
            up = float(c.get("upscale", 1.0))
            tags.append(f"{c['layout']}@{up:.2f}x:{fname}")
    return tags


def _imread_unicode(path: Path) -> np.ndarray | None:
    try:
        raw = np.fromfile(str(path), dtype=np.uint8)
        if raw.size == 0:
            return None
        return cv2.imdecode(raw, cv2.IMREAD_COLOR)
    except Exception:
        return None


def _read_video_mid_frame(path: Path, duration: float) -> np.ndarray | None:
    try:
        cap = cv2.VideoCapture(str(path))
        if cap.isOpened():
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            if total_frames > 1:
                cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, total_frames // 2))
            ok, frame = cap.read()
            cap.release()
            if ok and frame is not None and frame.size > 0:
                return frame
        else:
            cap.release()
    except Exception:
        pass
    try:
        ffmpeg_bin, _ = resolve_ffmpeg_binaries()
        mid_t = max(0.0, float(duration) * 0.5)
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-v",
                "error",
                "-ss",
                f"{mid_t:.3f}",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "pipe:1",
            ],
            capture_output=True,
            check=True,
        )
        arr = np.frombuffer(proc.stdout, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR) if arr.size else None
    except Exception:
        return None


def _fit_letterbox(img: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    h, w = img.shape[:2]
    canvas = np.full((target_h, target_w, 3), 18, dtype=np.uint8)
    if h <= 0 or w <= 0:
        return canvas
    scale = min(target_w / w, target_h / h)
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
    x0 = (target_w - nw) // 2
    y0 = (target_h - nh) // 2
    canvas[y0 : y0 + nh, x0 : x0 + nw] = resized
    return canvas


def generate_assets_sheet(
    project_dir: str | Path,
    *,
    max_items: int = 24,
) -> dict[str, Any]:
    """将项目内候选素材（own/broll/stock/receipts）拼成单张总览审片图 output/assets_sheet.jpg（宽 <= 1280px）。"""
    proj = Path(project_dir).resolve()
    buckets = [
        ("OWN", proj / "assets" / "own"),
        ("BROLL", proj / "assets" / "broll"),
        ("STOCK", proj / "assets" / "stock"),
        ("RECEIPT", proj / "assets" / "receipts"),
    ]
    video_exts = {".mp4", ".mov", ".mkv", ".webm"}
    image_exts = {".jpg", ".jpeg", ".png", ".webp"}

    items: list[dict[str, Any]] = []
    seen_rel: set[str] = set()
    for tag, folder in buckets:
        if not folder.is_dir():
            continue
        for fp in sorted(folder.rglob("*")):
            if not fp.is_file() or fp.name.startswith("."):
                continue
            ext = fp.suffix.lower()
            if ext not in video_exts and ext not in image_exts:
                continue
            rel = fp.relative_to(proj).as_posix()
            if rel in seen_rel:
                continue
            seen_rel.add(rel)
            is_vid = ext in video_exts
            dur = 0.0
            w, h = 0, 0
            frame: np.ndarray | None = None
            if is_vid:
                try:
                    info = probe_video(fp)
                    dur = float(info.get("duration") or 0.0)
                    w = int(info.get("width") or 0)
                    h = int(info.get("height") or 0)
                except Exception:
                    pass
                frame = _read_video_mid_frame(fp, dur)
            else:
                frame = _imread_unicode(fp)
                if frame is not None:
                    h, w = frame.shape[:2]
            if frame is None:
                continue
            items.append(
                {
                    "idx": len(items) + 1,
                    "tag": tag,
                    "kind": "video" if is_vid else "image",
                    "rel": rel,
                    "width": w,
                    "height": h,
                    "duration": round(dur, 2),
                    "_frame": frame,
                }
            )
            if len(items) >= max_items:
                break
        if len(items) >= max_items:
            break

    if not items:
        return {"assets_sheet_jpg": None, "count": 0, "items": []}

    cols = 3 if len(items) >= 3 else len(items)
    rows = (len(items) + cols - 1) // cols
    tile_w, tile_h = 400, 225
    pad = 12
    header_h = 34
    grid_w = cols * tile_w + (cols + 1) * pad
    grid_h = rows * (tile_h + header_h) + (rows + 1) * pad
    sheet_img = np.full((grid_h, grid_w, 3), 20, dtype=np.uint8)

    meta_items: list[dict[str, Any]] = []
    for i, it in enumerate(items):
        r = i // cols
        c = i % cols
        x0 = pad + c * (tile_w + pad)
        y0 = pad + r * (tile_h + header_h + pad)
        thumb = _fit_letterbox(it["_frame"], tile_w, tile_h)
        dur_str = f" {it['duration']:.1f}s" if it["kind"] == "video" else ""
        # ASCII 标题防 OpenCV putText 中文乱码：标明序号、来源、尺寸、文件名(ASCII安全化)
        name_ascii = Path(it["rel"]).name.encode("ascii", "replace").decode("ascii")
        label = f"#{it['idx']:02d} [{it['tag']}/{it['kind'][:3].upper()}] {it['width']}x{it['height']}{dur_str} {name_ascii}"
        cv2.putText(
            sheet_img,
            label[:48],
            (x0 + 4, y0 + 23),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.44,
            (238, 240, 245),
            1,
            cv2.LINE_AA,
        )
        sheet_img[y0 + header_h : y0 + header_h + tile_h, x0 : x0 + tile_w] = thumb
        meta_items.append({k: v for k, v in it.items() if k != "_frame"})

    out_dir = proj / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_jpg = out_dir / "assets_sheet.jpg"
    ok_enc, buf = cv2.imencode(".jpg", sheet_img, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    if ok_enc:
        out_jpg.write_bytes(buf.tobytes())
    return {
        "assets_sheet_jpg": str(out_jpg),
        "width": grid_w,
        "height": grid_h,
        "count": len(meta_items),
        "items": meta_items,
    }


def _motion_samples(
    sc: dict,
    opening: bool,
    fps: int,
    *,
    no_edit: bool | None = None,
) -> list[tuple[float, str]]:
    """抽检每一幕入场起点与导演指定的主动作。夹在幕内，避免切镜被误读成物体运动。"""
    start, end = float(sc["start"]), float(sc["end"])
    is_no_edit = bool(sc.get("no_edit")) if no_edit is None else bool(no_edit or sc.get("no_edit"))
    if is_no_edit or end - start < 3 / fps:
        return []
    att = sc.get("attention") or {}
    key = att.get("cue") if isinstance(att, dict) else None
    cues = [c for c in sc.get("speech_cues") or [] if isinstance(c, dict)]
    cue = next((c for c in cues if key and c.get("id") == key), None)
    long_scene = round(end - start, 6) >= 3.0
    if not cue and cues:
        cue = min(cues, key=lambda c: float(c.get("local_t") or 0))
    # 每一幕都必须采入场起点，确保非首幕“0–0.5s 干脆入场 + 停稳阅读窗”不会被漏采成 0.0%
    points: list[tuple[float, str]] = [(start, "OPEN")]
    if cue and (cue.get("t") is not None or cue.get("local_t") is not None):
        at = float(cue["t"]) if cue.get("t") is not None else start + float(cue["local_t"])
        dur = float(cue.get("duration", 0.38))
        points.extend([(at - 0.10, "BEFORE"), (at + dur * 0.45, "ACTION"), (at + dur + 0.08, "AFTER")])
    else:
        points.extend([(start + min(0.5, (end - start) / 3), "HOOK"),
                       (start + min(2.0, (end - start) * 0.8), "HOLD")])
    if opening and cues:
        starts = [float(c["t"]) for c in cues if c.get("t") is not None]
        if starts:
            points.append((min(end - 1 / fps, max(starts) + .35), "HOOK"))
    if long_scene:
        # 固定三帧优先，剩余预算保留入场起点与指定动作。OPEN 最高优先级，绝不漏采幕首入场。
        priorities = {"OPEN": 0, "ACTION": 1, "BEFORE": 2, "AFTER": 3, "HOOK": 4, "HOLD": 5}
        points = [(start + (end - start) * pct / 100, f"EVOLVE_{pct}") for pct in (25, 60, 88)] + sorted(
            points, key=lambda point: priorities[point[1]])
    used = {}
    for t, phase in points:
        if start <= t < end and all(abs(t - u) >= 1 / fps for u in used):
            used[round(t, 3)] = phase
            if len(used) == 5:
                break
    return sorted(used.items())


def _is_frozen_motion(entry: dict) -> bool:
    """全幕实测：只要存在真实主动作变化（含开场干脆落定后稳态阅读窗）即不算静止 PPT。"""
    max_ratio = float(entry.get("max_change_ratio") or 0.0)
    if max_ratio < 0.005:
        pairs = entry.get("pairs") or []
        if pairs:
            max_ratio = max(float(p.get("change_ratio") or 0.0) for p in pairs)
    entry["evolution_ratio"] = round(max_ratio, 4)
    return max_ratio < 0.005


def export_motion_excerpt(project_dir: Path, at: float) -> Path:
    """预审用的局部动态样本，最多三秒，取原片声音，不渲染全片或写成片。"""
    proj = Path(project_dir).resolve()
    sb, _, cut = _load_project_inputs(proj, allow_missing_cut_if_no_presenter=True)
    duration = float(probe_video(cut)["duration"]) if cut else _estimate_storyboard_duration_from_dict(sb)
    if not 0 <= at < duration:
        raise ValueError("抽检位置超出片长")
    fps = 12
    start = max(0.0, at - 0.8)
    count = int(min(3.0, duration - start) * fps)
    if count < 2:
        raise ValueError("片段过短")
    folder = proj / "output" / "preview_check"
    folder.mkdir(parents=True, exist_ok=True)
    times = [start + i / fps for i in range(count)]
    stills = export_stills(proj, times, stills_dir_override=folder / "frames")
    if len(stills) != count:
        raise RuntimeError("预审抽帧不完整")
    ffmpeg, _ = resolve_ffmpeg_binaries()
    cmd = [ffmpeg, "-y", "-v", "error", "-f", "image2pipe", "-framerate", str(fps), "-i", "-"]
    voice = proj / "voice_master.wav"
    source = voice if voice.is_file() else cut
    if source:
        cmd.extend(["-ss", str(start), "-i", str(source), "-map", "0:v", "-map", "1:a?", "-c:a", "aac"])
    path = folder / f"motion_{at:.3f}.mp4"
    cmd.extend(["-t", str(count / fps), "-vf", "scale=960:-2", "-pix_fmt", "yuv420p", "-c:v", "libx264", str(path)])
    subprocess.run(cmd, input=b"".join(p.read_bytes() for p in stills), check=True)
    return path


def generate_contact_sheet(
    project_dir: str | Path,
    from_final: bool = False,
    compact: bool = True,
    *,
    storyboard_override: dict[str, Any] | None = None,
    out_jpg_path: Path | None = None,
    write_html: bool = True,
) -> dict[str, Any]:
    """为全片每一幕与关键 B-roll 片段生成审片网格大图 contact_sheet.jpg 与含占比仪表盘的 contact_sheet.html。"""
    proj = Path(project_dir).resolve()
    loaded_sb, subtitles, cut_path = _load_project_inputs(proj, allow_missing_cut_if_no_presenter=True)
    storyboard = storyboard_override if storyboard_override is not None else loaded_sb
    duration = (
        float(probe_video(cut_path)["duration"])
        if (cut_path is not None and cut_path.is_file())
        else _estimate_storyboard_duration_from_dict(storyboard)
    )
    meta = storyboard.get("meta") or {}
    art_dir_name = str(meta.get("art_direction") or meta.get("visual_direction") or "free_canvas").strip()
    cw, ch, is_portrait = resolve_canvas_size(meta)
    topbar_h = int(meta.get("topbar_height", TOP_BAR_HEIGHT) or 0)
    face = load_project_face(proj, storyboard)

    norm_clips = normalize_media_clips(
        proj,
        storyboard,
        duration=duration,
        canvas_w=cw,
        canvas_h=ch,
        topbar_h=topbar_h,
        face=face,
    )
    visual_mix = compute_visual_mix_metrics(proj, storyboard, duration, norm_clips)
    scenes = sorted(storyboard.get("scenes") or [], key=lambda s: float(s.get("start", 0.0)))
    meta_no_edit_ids = _collect_meta_no_edit_scene_ids(storyboard)

    slots: list[dict[str, Any]] = []
    for idx_sc, sc in enumerate(scenes):
        st, ed = float(sc["start"]), float(sc["end"])
        lbl = str(
            sc.get("renderer")
            or sc.get("component")
            or sc.get("scene")
            or sc.get("id")
            or sc.get("html")
            or sc.get("html_src")
            or sc.get("template")
            or f"scene_{idx_sc + 1:02d}"
        ).strip()
        t_rep = round(min(duration - 0.1, max(0.05, st + (ed - st) * 0.65)), 2)
        scene_id = str(sc.get("id") or sc.get("renderer") or f"s{idx_sc + 1:02d}").strip()
        scene_no_edit = bool(sc.get("no_edit")) or scene_id in meta_no_edit_ids
        points = _motion_samples(sc, idx_sc == 0, int(meta.get("fps") or 30), no_edit=scene_no_edit)
        if len(points) < 5 and not any(phase == "EVOLVE_60" or abs(t - t_rep) < 0.10 for t, phase in points):
            points.append((t_rep, ""))
        for t, phase in points:
            slots.append({
                "start": st, "end": ed, "t": t,
                "template": f"{lbl} {phase}".strip(),
                "phase": phase, "scene_index": idx_sc,
                "theme": str(sc.get("mood") or sc.get("theme") or "free"),
                "aesthetic": art_dir_name,
                "person": _person_label_at(storyboard, t),
                "media_tags": _active_media_tags_at(norm_clips, t),
                "said": _said_around(subtitles, t),
            })

    # 补充未落在现有抽帧附近的 media_clips 高光中点，确保每段 B-roll 都被审片覆盖
    for c in norm_clips:
        mid_t = round(min(duration - 0.1, max(0.05, (c["start"] + c["end"]) * 0.5)), 2)
        if not any(abs(s["t"] - mid_t) < 0.8 for s in slots):
            slots.append({
                "start": c["start"],
                "end": c["end"],
                "t": mid_t,
                "template": f"broll:{c['layout']}",
                "theme": "media",
                "aesthetic": art_dir_name,
                "person": _person_label_at(storyboard, mid_t),
                "media_tags": _active_media_tags_at(norm_clips, mid_t),
                "said": _said_around(subtitles, mid_t),
            })

    if not slots:
        slots = [{
            "start": 0.0,
            "end": duration,
            "t": round(duration * 0.5, 2),
            "template": "full",
            "theme": "free",
            "aesthetic": art_dir_name,
            "person": _person_label_at(storyboard, duration * 0.5),
            "media_tags": [],
            "said": "",
        }]

    slots.sort(key=lambda s: s["t"])
    for idx, s in enumerate(slots, start=1):
        s["idx"] = idx

    out_dir = proj / "output"
    sheet_frames_dir = out_dir / "sheet_frames"
    sheet_frames_dir.mkdir(parents=True, exist_ok=True)
    times = [s["t"] for s in slots]

    frame_paths: list[Path] = []
    final_mp4 = out_dir / "final.mp4"
    if from_final and final_mp4.is_file() and storyboard_override is None:
        ffmpeg_bin, _ = resolve_ffmpeg_binaries()
        for i, t in enumerate(times):
            p = sheet_frames_dir / f"slot_{i:02d}_{t:.2f}s.png"
            subprocess.run(
                [ffmpeg_bin, "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(final_mp4), "-frames:v", "1", str(p)],
                check=True,
            )
            frame_paths.append(p)
    else:
        stills_sub = (out_dir / "preview_check" / "_stills_override") if storyboard_override is not None else None
        frame_paths = export_stills(
            proj,
            times,
            use_cache=False,
            storyboard_override=storyboard_override,
            stills_dir_override=stills_sub,
        )

    if is_portrait:
        tile_w, tile_h = (250, 444) if compact else (300, 533)
        html_w, html_h = 300, 533
        cols = 5
    else:
        tile_w, tile_h = (360, 202) if compact else (480, 270)
        html_w, html_h = 480, 270
        cols = 4
    rows = (len(frame_paths) + cols - 1) // cols
    pad = 10 if compact else 12
    header_h = 30 if compact else 34
    footer_h = 24 if compact else 28
    grid_w = cols * tile_w + (cols + 1) * pad
    grid_h = rows * (tile_h + header_h + footer_h) + (rows + 1) * pad
    sheet_img = np.full((grid_h, grid_w, 3), 22, dtype=np.uint8)

    html_rows: list[str] = []
    previous = {}
    scene_motion_stats: dict[int, dict[str, Any]] = {}
    if len(frame_paths) != len(slots):
        raise RuntimeError("审片抽帧不完整，请检查画布渲染")
    for i, (slot, fp) in enumerate(zip(slots, frame_paths)):
        img = _imread_unicode(fp)
        if img is None:
            raise RuntimeError(f"无法读取审片帧 {fp}")
        change_ratio: float | None = None
        if slot.get("phase"):
            # 排除底部字幕带。只描述实测差异，不从像素变化推断语义或留存。
            crop = cv2.resize(img[:int(img.shape[0] * 0.8)], (160, 72), interpolation=cv2.INTER_AREA)
            idx = slot["scene_index"]
            sc_ref = scenes[idx] if 0 <= idx < len(scenes) else {}
            st_entry = scene_motion_stats.setdefault(idx, {
                "scene_index": idx,
                "scene_id": str(sc_ref.get("id") or sc_ref.get("renderer") or f"s{idx + 1:02d}"),
                "opening": idx == 0,
                "has_attention": bool(isinstance(sc_ref.get("attention"), dict) and any((sc_ref.get("attention") or {}).values())),
                "pairs": [],
                "max_change_ratio": 0.0,
            })
            if idx in previous:
                prev_phase, prev_crop = previous[idx]
                diff = cv2.absdiff(prev_crop, crop)
                change_ratio = float(np.mean(diff.max(axis=2) > 12))
                st_entry["pairs"].append({
                    "from": prev_phase,
                    "to": slot["phase"],
                    "t": slot["t"],
                    "change_ratio": round(change_ratio, 4),
                })
                if change_ratio > st_entry["max_change_ratio"]:
                    st_entry["max_change_ratio"] = round(change_ratio, 4)
                slot["change_ratio"] = round(change_ratio, 4)
                slot["change"] = f"上部画面显著变化 {change_ratio:.1%}" if change_ratio >= 0.005 else f"近乎静止 ({change_ratio:.1%})，请检查是否为静态 PPT"
            previous[idx] = (slot["phase"], crop)
        thumb = cv2.resize(img, (tile_w, tile_h), interpolation=cv2.INTER_AREA)
        html_thumb = thumb if (tile_w == html_w and tile_h == html_h) else cv2.resize(img, (html_w, html_h), interpolation=cv2.INTER_AREA)
        r = i // cols
        c = i % cols
        x0 = pad + c * (tile_w + pad)
        y0 = pad + r * (tile_h + header_h + footer_h + pad)
        label = f"#{slot['idx']:02d} {slot['t']:.2f}s | {slot['template']}"
        max_lbl = 28 if is_portrait else (44 if compact else 56)
        font_scale = 0.39 if is_portrait else (0.43 if compact else 0.48)
        cv2.putText(sheet_img, label[:max_lbl], (x0 + 4, y0 + header_h - 9), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (240, 240, 240), 1, cv2.LINE_AA)
        sheet_img[y0 + header_h : y0 + header_h + tile_h, x0 : x0 + tile_w] = thumb

        # B-6：每格下方标注 layout / 人物 + 实测帧间像素变化徽章（区分“正常停稳阅读窗 HOLD”与真静止 PPT）
        media_info = slot["media_tags"][0].split(":")[0] if slot["media_tags"] else "canvas/1.00x"
        delta_tag = ""
        foot_color = (182, 194, 212)
        if change_ratio is not None:
            sc_idx_cur = slot.get("scene_index")
            sc_max_so_far = float((scene_motion_stats.get(sc_idx_cur) or {}).get("max_change_ratio", 0.0)) if sc_idx_cur is not None else 0.0
            if change_ratio < 0.005:
                if sc_max_so_far >= 0.015:
                    delta_tag = f" | HOLD {change_ratio:.1%}"
                    foot_color = (145, 225, 195)  # 正常停稳阅读窗，不误伤！
                else:
                    delta_tag = f" | STATIC {change_ratio:.1%}!"
                    foot_color = (90, 95, 255)  # BGR 亮红警示
            else:
                delta_tag = f" | d={change_ratio:.1%}"
                foot_color = (150, 240, 175)  # BGR 薄荷绿通过
        foot_lbl = f"{media_info} | {slot['person']}{delta_tag}"
        cv2.putText(
            sheet_img,
            foot_lbl[:max_lbl],
            (x0 + 4, y0 + header_h + tile_h + footer_h - 7),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.36 if is_portrait else 0.39,
            foot_color,
            1,
            cv2.LINE_AA,
        )

        if write_html:
            ok_enc, buf = cv2.imencode(".jpg", html_thumb, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
            b64 = base64.b64encode(buf.tobytes()).decode("ascii") if ok_enc else ""
            m_badges = "".join(f"<span class='tag media'>{html.escape(mt)}</span>" for mt in slot["media_tags"])
            html_rows.append(
                f"<li><img src='data:image/jpeg;base64,{b64}' alt=''>"
                f"<div><div class='meta'><span class='tc'>#{slot['idx']:02d} · {slot['start']:.1f}s–{slot['end']:.1f}s (@{slot['t']:.1f}s)</span>"
                f"<span class='tag'>{html.escape(slot['template'])}</span>"
                f"<span class='tag'>人像:{html.escape(slot['person'])}</span>{m_badges}</div>"
                f"<div>{html.escape(slot.get('change', ''))}</div>"
                f"<p class='said'>「{html.escape(slot['said'] or '（无字幕/过渡）')}」</p></div></li>"
            )

    sheet_jpg = out_jpg_path if out_jpg_path is not None else (out_dir / "contact_sheet.jpg")
    sheet_jpg.parent.mkdir(parents=True, exist_ok=True)
    ok_sheet, buf_sheet = cv2.imencode(".jpg", sheet_img, [int(cv2.IMWRITE_JPEG_QUALITY), 84 if compact else 90])
    if ok_sheet:
        sheet_jpg.write_bytes(buf_sheet.tobytes())

    sheet_html_str: str | None = None
    if write_html:
        qa_banner = ""
        for qname in (("qa_report.json",) if from_final else ("qa_preflight.json",)):
            qp = out_dir / qname
            if qp.is_file():
                qdata = json.loads(qp.read_text(encoding="utf-8"))
                st_cls = "pass" if qdata.get("status") == "pass" else "fail"
                qa_banner = f"<span class='badge {st_cls}'>QA {str(qdata.get('status')).upper()} · {qdata.get('score')}/100（阻断 {qdata.get('fail_count')} / 提醒 {qdata.get('warn_count')}）</span>"
                break

        p_pct = round(visual_mix["person_talking_ratio"] * 100, 1)
        v_pct = round(visual_mix["real_video_ratio"] * 100, 1)
        ph_pct = round(visual_mix["photo_or_receipt_ratio"] * 100, 1)
        c_pct = round(visual_mix["pure_code_ratio"] * 100, 1)
        mix_bar = (
            f"<section class='mix-panel'>"
            f"<div class='mix-legend'>"
            f"<span><i style='background:#38BDF8'></i>真人出镜 {p_pct}%</span>"
            f"<span><i style='background:#22C55E'></i>实拍视频 B-roll {v_pct}%</span>"
            f"<span><i style='background:#F59E0B'></i>摄影/网页证据 {ph_pct}%</span>"
            f"<span><i style='background:#A855F7'></i>纯代码动效 {c_pct}%</span>"
            f"</div>"
            f"<div class='mix-bar'>"
            f"<div style='width:{p_pct}%;background:#38BDF8'></div>"
            f"<div style='width:{v_pct}%;background:#22C55E'></div>"
            f"<div style='width:{ph_pct}%;background:#F59E0B'></div>"
            f"<div style='width:{c_pct}%;background:#A855F7'></div>"
            f"</div></section>"
        )

        sheet_html = out_dir / "contact_sheet.html"
        page_html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>审片接触表 · {html.escape(proj.name)}</title>
<style>
body{{margin:0;background:#101216;color:#F3F4F6;font:15px/1.55 "Microsoft YaHei",system-ui,sans-serif}}
header{{padding:22px 32px;border-bottom:1px solid #262A33;display:flex;align-items:center;justify-content:space-between;gap:16px}}
h1{{margin:0;font-size:20px}} .badge{{padding:6px 14px;border-radius:999px;font-weight:700;font-size:13px}}
.badge.pass{{background:#14532D;color:#86EFAC}} .badge.fail{{background:#7F1D1D;color:#FCA5A5}}
.mix-panel{{padding:14px 32px;background:#151821;border-bottom:1px solid #262A33}}
.mix-legend{{display:flex;flex-wrap:wrap;gap:18px;font-size:13px;color:#CBD5E1;margin-bottom:8px}}
.mix-legend i{{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:middle}}
.mix-bar{{height:10px;border-radius:999px;overflow:hidden;display:flex;background:#232836}}
ol{{list-style:none;margin:0;padding:0}}
li{{display:grid;grid-template-columns:480px 1fr;gap:24px;padding:18px 32px;border-bottom:1px solid #1E222B;align-items:center}}
img{{width:480px;border-radius:10px;border:1px solid #2A2F3A;display:block}}
.meta{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px}}
.tc{{font:700 14px Consolas,monospace;color:#F5C451;margin-right:6px}}
.tag{{background:#1E2430;color:#CBD5E1;padding:3px 10px;border-radius:6px;font-size:12px;font-weight:700}}
.tag.media{{background:#132A23;color:#6EE7B7;border:1px solid #1F4E3E}}
.said{{font-size:17px;color:#E5E7EB;margin:0}}
</style></head><body>
<header><h1>审片接触表 · {html.escape(proj.name)}（共 {len(slots)} 镜 · 时长 {duration:.1f}s）</h1>{qa_banner}</header>
{mix_bar}
<ol>{"".join(html_rows)}</ol></body></html>"""
        sheet_html.write_text(page_html, encoding="utf-8")
        sheet_html_str = str(sheet_html)

    motion_scenes = sorted(scene_motion_stats.values(), key=lambda x: x["scene_index"])
    frozen_scenes = [
        it["scene_id"]
        for it in motion_scenes
        if _is_frozen_motion(it)
    ]
    motion_audit = {
        "project": proj.name,
        "scenes": motion_scenes,
        "frozen_scenes": frozen_scenes,
        "visual_hash": compute_visual_hash(proj, storyboard),
    }
    motion_audit_path = out_dir / "motion_audit.json"
    if storyboard_override is None:
        motion_audit_path.write_text(json.dumps(motion_audit, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "contact_sheet_jpg": str(sheet_jpg),
        "contact_sheet_html": sheet_html_str,
        "slots_count": len(slots),
        "visual_mix": visual_mix,
        "motion_audit": motion_audit,
        "motion_audit_path": str(motion_audit_path) if storyboard_override is None else None,
    }
